"""Protection against SQL injection: every statement the application runs is fixed text.

Values reach the database only through ? or :name placeholders. This test reads the source code of the
whole application and fails if any database call is given SQL that is assembled at run time (an
f-string, text joined with +, % or .format, or the result of a function call).
"""

import ast
import sqlite3
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
# Functions and methods that take SQL text
SQL_CALLS = {"execute", "executemany", "executescript", "rows", "row", "one", "many"}
# The application's own query helpers. They pass their `sql` argument straight to the database, which is
# fine because every call to them is checked here too.
QUERY_HELPERS = {"rows", "row", "one", "many"}


def _is_fixed_text(node: ast.AST, constants: dict[str, ast.AST]) -> bool:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return True
    if isinstance(node, ast.Name):  # a module-level constant such as PURCHASE_ORDERS_SQL
        return node.id in constants and _is_fixed_text(constants[node.id], constants)
    return False


def _assembled_sql(path: Path) -> list[str]:
    """Places in one source file where a database call gets SQL that isn't fixed text."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    inside_helper = {
        id(call)
        for function in ast.walk(tree)
        if isinstance(function, ast.FunctionDef) and function.name in QUERY_HELPERS
        for call in ast.walk(function)
        if isinstance(call, ast.Call)
    }
    constants = {
        target.id: statement.value
        for statement in tree.body
        if isinstance(statement, ast.Assign)
        for target in statement.targets
        if isinstance(target, ast.Name)
    }
    loop_values = set()  # "for table, query in FIXED_QUERIES.items()": query is one of the fixed texts
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.comprehension)
            and isinstance(node.iter, ast.Call)
            and isinstance(node.iter.func, ast.Attribute)
            and node.iter.func.attr in ("items", "values")
            and isinstance(node.iter.func.value, ast.Name)
            and isinstance(constants.get(node.iter.func.value.id), ast.Dict)
            and all(_is_fixed_text(v, constants) for v in constants[node.iter.func.value.id].values)
        ):
            loop_values |= {n.id for n in ast.walk(node.target) if isinstance(n, ast.Name)}
        if (
            isinstance(node, ast.For)
            and isinstance(node.iter, ast.Name)
            and isinstance(constants.get(node.iter.id), ast.Tuple)
            and all(
                isinstance(e, ast.Tuple) and all(_is_fixed_text(x, constants) for x in e.elts)
                for e in constants[node.iter.id].elts
            )
        ):
            loop_values |= {n.id for n in ast.walk(node.target) if isinstance(n, ast.Name)}
    problems = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
        if name not in SQL_CALLS:
            continue
        sql = node.args[1] if name in ("rows", "row") and len(node.args) > 1 else node.args[0]
        if _is_fixed_text(sql, constants) or (isinstance(sql, ast.Name) and sql.id in loop_values):
            continue
        if id(node) in inside_helper and isinstance(sql, ast.Name) and sql.id == "sql":
            continue
        problems.append(f"{path.name}:{node.lineno} passes assembled SQL to {name}()")
    return problems


class FixedSqlTest(unittest.TestCase):
    def test_no_sql_is_assembled_at_run_time(self):
        problems = [p for path in sorted(APP.rglob("*.py")) for p in _assembled_sql(path)]
        self.assertEqual(problems, [], "\n" + "\n".join(problems))

    def test_the_check_itself_catches_assembled_sql(self):
        bad = Path(__file__).with_name("_assembled_sql_example.py")
        bad.write_text(
            "def f(c, table, ids):\n"
            '    c.execute(f"SELECT * FROM {table}")\n'
            '    c.execute("SELECT * FROM t WHERE id IN (" + ",".join(ids) + ")")\n'
            '    c.execute("SELECT * FROM %s" % table)\n'
            '    c.execute("SELECT * FROM {}".format(table))\n'
        )
        try:
            self.assertEqual(len(_assembled_sql(bad)), 4)
        finally:
            bad.unlink()


class ExportTest(unittest.TestCase):
    def test_the_data_export_lists_every_table_of_an_organization_database(self):
        from app import database
        from app.api.settings import EXPORT_QUERIES

        c = sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        database.init_schema(c)
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertEqual(tables, set(EXPORT_QUERIES), "add a query for each new table to EXPORT_QUERIES")
        for table, query in EXPORT_QUERIES.items():
            self.assertEqual(query, f"SELECT * FROM {table}")
            c.execute(query)


if __name__ == "__main__":
    unittest.main()
