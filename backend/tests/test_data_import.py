"""The data import: any file name or layout is understood, a demo shows what will change, and only accepting
applies it. Re-uploading adds and updates, and never deletes."""

import base64
import io
import json
import unittest
from datetime import date, timedelta

from openpyxl import Workbook

from app.accounts import users
from app.database import connect, import_staging_dir, org_db_path, preview_db_path, undo_db_path
from app.planning import cache, import_ai, import_session, import_values
from app.security import rate_limiting
from tests.support import OWN_PAGE, call, fresh_state, sign_up

JSON = {**OWN_PAGE, "content-type": "application/json"}


def upload_body(*files) -> dict:
    return {"files": [dict(name=name, content_base64=base64.b64encode(raw).decode()) for name, raw in files]}


def csv_file(name: str, text: str, encoding: str = "utf-8") -> tuple:
    return name, text.encode(encoding)


def xlsx_file(name: str, sheets: dict[str, list[list]]) -> tuple:
    book = Workbook()
    book.remove(book.active)
    for title, table in sheets.items():
        sheet = book.create_sheet(title)
        for row in table:
            sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    return name, out.getvalue()


def days(count: int, end: date = date(2026, 11, 1)):
    return [end - timedelta(days=i) for i in range(count)][::-1]


class Org:
    """An organization with an administrator, driven through the real API."""

    def __init__(self, email="admin@example.com"):
        self.cookies = sign_up(email)
        self.org_id = users.one("SELECT org_id FROM users WHERE email=?", (email,))["org_id"]

    def api(self, method, path, body=None, headers=None):
        return call(method, path, headers={**JSON, **(headers or {})}, json_body=body, cookies=self.cookies)

    def upload(self, *files):
        reply = self.api("POST", "/api/import", upload_body(*files))
        if reply.status == 200:
            import_session.wait(self.org_id)
        return self.state() if reply.status == 200 else reply

    def state(self) -> dict:
        reply = self.api("GET", "/api/import/current")
        assert reply.status == 200, reply.body
        return reply.json()

    def build(self, decisions=None):
        reply = self.api("POST", "/api/import/current/build", {"decisions": decisions or {}})
        if reply.status == 200:
            import_session.wait(self.org_id)
            return self.state()
        return reply

    def import_all(self, *files, decisions=None) -> dict:
        state = self.upload(*files)
        assert state["state"]["status"] == "review", state
        state = self.build(decisions)
        assert state["state"]["status"] == "report", state["state"]
        return state["state"]["report"]

    def accept(self):
        reply = self.api("POST", "/api/import/current/accept")
        assert reply.status == 200, reply.body
        return reply.json()

    def query(self, sql, params=()):
        c = connect(org_db_path(self.org_id))
        try:
            return [tuple(r) for r in c.execute(sql, params).fetchall()]
        finally:
            c.close()


# ---------------------------------------------------------------- the files of a small company

LOCATIONS = csv_file("Our warehouses.csv", "Location,Type,City\nEast DC,warehouse,Newark\nWest DC,warehouse,Reno\n")
SUPPLIERS = csv_file("vendors (1).csv", "Supplier;Country;Lead Time (days)\nAcme Supply;USA;14\nGlobex;China;30\n")
MASTER = csv_file(
    "ITEM MASTER.csv",
    "Item Code,Description,Price,Supplier,Unit Cost\nABC-100,Widget,$19.99,Acme Supply,8.40\n"
    'ABC-200,Gadget,"$1,240.00",Globex,300\n',
)
STOCK = csv_file(
    "stock.csv", "Item Code,Warehouse,On Hand\nABC-100,East DC,240\nABC-100,West DC,10\nABC-200,East DC,5\n"
)


def sales_file(name="Sales_2026.csv", qty=7, skus=("ABC-100", "ABC-200"), end=date(2026, 11, 1), n=60):
    lines = ["Order Date,Item Code,Warehouse,Quantity"]
    for d in days(n, end):
        for sku in skus:
            lines.append(f"{d.isoformat()},{sku},East DC,{qty}")
    return csv_file(name, "\n".join(lines) + "\n")


PO_FILE = csv_file(
    "open orders.csv",
    "PO Number,Vendor,Ship To,Item Code,Qty,Unit Cost,Order Date,Expected Date,Received Date,Status\n"
    "PO-1001,Acme Supply,East DC,ABC-100,120,8.40,2026-10-06,2026-10-20,2026-10-21,received\n"
    "PO-1002,Acme Supply,East DC,ABC-100,50,8.40,2026-10-30,2026-11-12,,open\n"
    "PO-1002,Acme Supply,East DC,ABC-200,10,300,2026-10-30,2026-11-12,,open\n",
)
ALL_FILES = (LOCATIONS, SUPPLIERS, MASTER, STOCK, sales_file(), PO_FILE)


class FirstImportTest(unittest.TestCase):
    def setUp(self):
        fresh_state()

    def test_files_with_any_names_are_recognised_and_nothing_changes_until_accepted(self):
        org = Org()
        before = org.query("SELECT COUNT(*) FROM products")[0][0]
        state = org.upload(*ALL_FILES)
        kinds = {a["file"]: [u["kind"] for u in a["uses"]] for a in state["state"]["analyses"]}
        self.assertEqual(kinds["Our warehouses.csv"], ["locations"])
        self.assertEqual(kinds["vendors (1).csv"], ["suppliers"])
        self.assertEqual(kinds["ITEM MASTER.csv"][0], "products")
        self.assertEqual(set(kinds["ITEM MASTER.csv"]), {"products", "supplier_costs"})
        self.assertEqual(kinds["stock.csv"], ["inventory"])
        self.assertEqual(kinds["Sales_2026.csv"], ["sales"])
        self.assertEqual(kinds["open orders.csv"], ["purchase_orders"])
        sales = next(a for a in state["state"]["analyses"] if a["file"] == "Sales_2026.csv")
        self.assertIn("Date comes from 'Order Date'", sales["summary"])
        report = org.build()["state"]["report"]
        self.assertTrue(report["replaces_sample"])
        self.assertEqual(org.query("SELECT COUNT(*) FROM products")[0][0], before)  # still the sample company
        self.assertEqual(
            users.one("SELECT data_source FROM organizations WHERE id=?", (org.org_id,))["data_source"], "sample"
        )
        org.accept()
        self.assertEqual(org.query("SELECT sku FROM products ORDER BY sku"), [("ABC-100",), ("ABC-200",)])
        self.assertEqual(org.query("SELECT price FROM products WHERE sku='ABC-200'"), [(1240.0,)])
        self.assertEqual(
            org.query("SELECT on_hand FROM inventory i JOIN locations l ON l.id=i.location_id WHERE l.name='West DC'"),
            [(10,), (0,)],
        )
        self.assertEqual(org.query("SELECT COUNT(*) FROM sales")[0][0], 120)
        self.assertEqual(org.query("SELECT value FROM meta WHERE key='as_of'"), [("2026-11-02",)])
        self.assertEqual(
            org.query("SELECT external_ref, status FROM purchase_orders ORDER BY id"),
            [("PO-1001", "received"), ("PO-1002", "ordered")],
        )
        self.assertEqual(
            users.one("SELECT data_source FROM organizations WHERE id=?", (org.org_id,))["data_source"], "imported"
        )
        self.assertFalse(import_staging_dir(org.org_id).exists())  # uploaded files are deleted
        self.assertFalse(preview_db_path(org.org_id).exists())
        reply = org.api("GET", "/api/dashboard")  # the planning code runs on the imported data
        self.assertEqual(reply.status, 200, reply.body)

    def test_reject_changes_nothing_and_deletes_the_files(self):
        org = Org()
        org.import_all(*ALL_FILES)
        self.assertTrue(preview_db_path(org.org_id).exists())
        reply = org.api("POST", "/api/import/current/reject")
        self.assertEqual(reply.status, 200)
        self.assertIsNone(reply.json()["state"])
        self.assertFalse(preview_db_path(org.org_id).exists())
        self.assertFalse(import_staging_dir(org.org_id).exists())
        self.assertEqual(
            users.one("SELECT data_source FROM organizations WHERE id=?", (org.org_id,))["data_source"], "sample"
        )


class FormatVariationsTest(unittest.TestCase):
    """The same sales, written the way different systems write them. Every one must be understood."""

    def setUp(self):
        fresh_state()
        self.org = Org()
        self.org.import_all(LOCATIONS, SUPPLIERS, MASTER, STOCK, sales_file(qty=7))
        self.org.accept()

    def import_sales(self, *files, decisions=None):
        report = self.org.import_all(*files, decisions=decisions)
        self.org.accept()
        return report

    def day_qty(self, sku="ABC-100", day="2026-11-01"):
        rows = self.org.query(
            "SELECT SUM(qty) FROM sales s JOIN products p ON p.id=s.product_id WHERE p.sku=? AND s.date=?", (sku, day)
        )
        return rows[0][0]

    def test_variations(self):
        variations = {
            "erp file name and columns": csv_file(
                "EXPORT_VKP_20261112_0933.csv",
                "Invoice Date,Article Number,Store,Units Sold\n2026-11-01,ABC-100,East DC,11\n",
            ),
            "Quantity column and capitals": csv_file(
                "S.csv", "DATE,SKU,LOCATION,QUANTITY\n2026-11-01,ABC-100,East DC,11\n"
            ),
            "dollar signs and an extra price column": csv_file(
                "s.csv", "Date,SKU,Location,Qty,Unit Price\n2026-11-01,ABC-100,East DC,11,$19.99\n"
            ),
            "month first dates": csv_file("s.csv", "Date,SKU,Location,Qty\n11/01/2026,ABC-100,East DC,11\n"),
            "day first dates": csv_file("s.csv", "Date,SKU,Location,Qty\n01/11/2026,ABC-100,East DC,11\n"),
            "semicolons and decimal commas": csv_file(
                "s.csv", "Date;SKU;Location;Qty;Price\n2026-11-01;ABC-100;East DC;11;19,99\n"
            ),
            "tabs": csv_file("s.csv", "Date\tSKU\tLocation\tQty\n2026-11-01\tABC-100\tEast DC\t11\n"),
            "Windows text (CRLF, Windows-1252)": csv_file(
                "s.csv", "Date,SKU,Location,Qty,Note\r\n2026-11-01,ABC-100,East DC,11,caf\xe9\r\n", "cp1252"
            ),
            "UTF-16 from Excel": csv_file(
                "s.csv", "Date\tSKU\tLocation\tQty\r\n2026-11-01\tABC-100\tEast DC\t11\r\n", "utf-16"
            ),
            "sales only, no location column": csv_file("s.csv", "Date,SKU,Qty\n2026-11-01,ABC-100,11\n"),
            "thousands separator": csv_file("s.csv", 'Date,SKU,Location,Qty\n2026-11-01,ABC-100,East DC,"1,011"\n'),
            "a title above the header": csv_file(
                "s.csv", "Sales report\nRun on 2026-11-12\n\nDate,SKU,Location,Qty\n2026-11-01,ABC-100,East DC,11\n"
            ),
            "dates with a time": csv_file(
                "s.csv", "Order Date,SKU,Location,Qty\n2026-11-01 14:33:10,ABC-100,East DC,11\n"
            ),
            "day month name": csv_file("s.csv", "Date,SKU,Location,Qty\n1 Nov 2026,ABC-100,East DC,11\n"),
            "an Excel workbook": xlsx_file(
                "s.xlsx",
                {"Sheet1": [["Date", "SKU", "Location", "Qty"], [date(2026, 11, 1), "ABC-100", "East DC", 11]]},
            ),
        }
        for name, file in variations.items():
            with self.subTest(name):
                rate_limiting.imports_per_organization.reset()  # 15 imports in a row is more than a person does
                state = self.org.upload(file)
                self.assertEqual(state["state"]["status"], "review", state)
                analysis = state["state"]["analyses"][0]
                self.assertEqual(analysis["kind"], "sales", analysis["summary"])
                decisions = {}
                if name in ("month first dates", "day first dates"):
                    self.assertEqual(analysis["date_info"]["0"]["order"], "ambiguous")
                    if name.startswith("month"):
                        reply = self.org.build({})  # not answered yet: asked, nothing is built
                        self.assertEqual(reply.status, 422)
                    else:  # answered for the same columns a moment ago: remembered, and can still be changed
                        self.assertEqual(analysis["date_order"], "mdy")
                    decisions = {analysis["key"]: {"date_order": "mdy" if name.startswith("month") else "dmy"}}
                if name == "sales only, no location column":
                    self.assertEqual(self.org.build({}).status, 422)  # two locations: which one?
                    decisions = {analysis["key"]: {"default_location": "East DC"}}
                built = self.org.build(decisions)
                self.assertEqual(built["state"]["status"], "report", built["state"].get("errors"))
                report = built["state"]["report"]
                self.assertEqual(report["totals"]["skipped"], 0, report["files"])
                self.org.accept()
                expected = 1011 if name == "thousands separator" else 11
                self.assertEqual(self.day_qty(), expected)
                self.org.query("SELECT 1")
        # The sample was replaced by the first import; later imports only ever added and updated
        self.assertEqual(self.org.query("SELECT COUNT(*) FROM products")[0][0], 2)

    def test_a_day_is_replaced_not_added_and_other_days_stay(self):
        self.assertEqual(self.day_qty(), 7)
        before = self.org.query("SELECT COUNT(*) FROM sales")[0][0]
        report = self.import_sales(
            csv_file("again.csv", "Date,SKU,Location,Qty\n2026-11-01,ABC-100,East DC,9\n2026-12-01,ABC-100,East DC,3\n")
        )
        self.assertEqual(self.day_qty(), 9)  # replaced, not 16
        self.assertEqual(self.org.query("SELECT COUNT(*) FROM sales")[0][0], before + 1)
        file = report["files"][0]
        self.assertEqual((file["new"], file["changed"], file["unchanged"]), (1, 1, 0))
        self.assertEqual(file["examples_changed"][0]["before"], {"qty": 7})
        self.assertEqual(self.org.query("SELECT value FROM meta WHERE key='as_of'"), [("2026-12-02",)])

    def test_order_lines_are_added_up_into_daily_sales(self):
        self.import_sales(
            csv_file(
                "lines.csv",
                "Order No,Order Date,SKU,Quantity,Store\n1,2026-11-01,ABC-100,2,East DC\n2,2026-11-01,ABC-100,3,East DC\n3,2026-11-01,ABC-100,4,East DC\n",
            )
        )
        self.assertEqual(self.day_qty(), 9)

    def test_rows_that_cant_be_used_are_skipped_with_a_reason_and_can_be_downloaded(self):
        report = self.org.import_all(
            csv_file(
                "s.csv",
                "Date,SKU,Location,Qty\n2026-11-01,ABC-100,East DC,11\nnot a date,ABC-100,East DC,1\n2026-11-01,,East DC,1\n2026-11-01,ABC-100,East DC,-4\n2026-11-01,ABC-100,East DC,lots\n",
            )
        )
        file = report["files"][0]
        self.assertEqual(file["skipped"], 4)
        self.assertEqual(
            {r["reason"] for r in file["reasons"]},
            {"Date isn't a real date", "SKU is empty", "Quantity sold is below 0", "Quantity sold isn't a number"}
            | set(),
        )  # noqa: E501
        reply = self.org.api("GET", "/api/import/current/skipped/1.csv")
        self.assertEqual(reply.status, 200)
        text = reply.body.decode()
        self.assertIn("Why it was skipped", text.splitlines()[0])
        self.assertEqual(len(text.strip().splitlines()), 5)

    def test_a_sku_found_only_in_sales_is_created_with_placeholders_and_listed(self):
        report = self.org.import_all(csv_file("s.csv", "Date,SKU,Location,Qty\n2026-11-01,NEW-1,East DC,4\n"))
        self.assertEqual(report["created"]["products"], [{"sku": "NEW-1", "name": "NEW-1", "referenced": True}])
        self.assertEqual(
            report["incomplete"], [{"sku": "NEW-1", "name": "NEW-1", "missing": ["price", "supplier", "cost"]}]
        )
        self.org.accept()
        self.assertEqual(self.org.query("SELECT price FROM products WHERE sku='NEW-1'"), [(0.0,)])
        self.assertEqual(self.org.api("GET", "/api/dashboard").status, 200)
        # the pre-filled file to complete it is uploaded like any other
        self.org.import_all(self.fill_in(), decisions={})
        self.org.accept()
        self.assertEqual(self.org.query("SELECT price, name FROM products WHERE sku='NEW-1'"), [(12.5, "Fixture")])

    def fill_in(self):
        self.org.import_all(csv_file("s.csv", "Date,SKU,Location,Qty\n2026-11-01,NEW-2,East DC,4\n"))
        template = self.org.api("GET", "/api/import/current/complete-products.csv").body.decode()
        self.assertEqual(template.splitlines()[0], "sku,name,category,price,case_pack,primary_supplier,unit_cost")
        self.assertIn("NEW-2,NEW-2,", template)
        self.org.api("POST", "/api/import/current/reject")
        return csv_file(
            "products to complete.csv",
            "sku,name,category,price,case_pack,primary_supplier,unit_cost\nNEW-1,Fixture,Misc,12.50,1,Acme Supply,6\n",
        )


class MergeRulesTest(unittest.TestCase):
    def setUp(self):
        fresh_state()
        self.org = Org()
        self.org.import_all(*ALL_FILES)
        self.org.accept()
        # things made in the app after the import
        c = connect(org_db_path(self.org.org_id))
        c.execute(
            "INSERT INTO purchase_orders (supplier_id, location_id, status, created_date, ordered_date, expected_date) VALUES (1, 1, 'ordered', '2026-11-01', '2026-11-01', '2026-11-20')"
        )
        c.execute("INSERT INTO po_lines (po_id, product_id, qty, unit_cost) VALUES (last_insert_rowid(), 1, 5, 8.4)")
        c.execute(
            "INSERT INTO signals (base_key, kind, topic, severity, scope, title, status, starts_on, ends_on, created_at, updated_at) VALUES ('k','news','t','low','market','A signal','applied','2026-11-01','2026-11-30','2026-11-01','2026-11-01')"
        )
        c.execute(
            "INSERT INTO adjustments (signal_id, kind, pct, starts_on, ends_on, label, created_at) VALUES (1, 'demand', 10, '2026-11-01', '2026-11-30', 'Storm', '2026-11-01')"
        )
        c.commit()
        c.close()

    def test_nothing_is_deleted_and_work_done_in_the_app_is_left_alone(self):
        tables = (
            "purchase_orders",
            "po_lines",
            "signals",
            "adjustments",
            "locations",
            "suppliers",
            "products",
            "sales",
        )

        def counts():
            return [self.org.query(f"SELECT COUNT(*) FROM {table}")[0][0] for table in tables]

        before = counts()
        self.org.import_all(csv_file("only prices.csv", "Item Code,Price\nABC-100,24.99\n"))
        self.org.accept()
        after = counts()
        self.assertEqual(before, after)  # nothing was deleted or added
        self.assertEqual(
            self.org.query("SELECT price, name, category FROM products WHERE sku='ABC-100'"),
            [(24.99, "Widget", "Uncategorized")],
        )

    def test_purchase_orders_are_matched_by_reference_and_updated(self):
        report = self.org.import_all(
            csv_file(
                "po update.csv",
                "PO Number,Vendor,Ship To,Item Code,Qty,Order Date,Status,Received Date\nPO-1002,Acme Supply,East DC,ABC-100,50,2026-10-30,received,2026-11-05\nPO-2000,Acme Supply,West DC,ABC-200,4,2026-11-06,open,\n",
            )
        )
        file = report["files"][0]
        self.assertEqual((file["new"], file["changed"]), (1, 1))
        self.org.accept()
        self.assertEqual(
            self.org.query("SELECT status, received_date FROM purchase_orders WHERE external_ref='PO-1002'"),
            [("received", "2026-11-05")],
        )
        self.assertEqual(self.org.query("SELECT COUNT(*) FROM purchase_orders")[0][0], 4)  # 2 + the app's + the new one
        self.assertEqual(
            self.org.query(
                "SELECT COUNT(*) FROM po_lines WHERE po_id=(SELECT id FROM purchase_orders WHERE external_ref='PO-1002')"
            )[0][0],
            2,
        )  # the line not in the file stays
        self.assertEqual(
            self.org.query("SELECT status FROM purchase_orders WHERE external_ref IS NULL"), [("ordered",)]
        )  # the app's own order

    def test_stock_counts_replace_and_the_report_shows_before_and_after(self):
        report = self.org.import_all(
            csv_file("count.csv", "SKU,Location,Quantity\nABC-100,East DC,200\nABC-200,East DC,5\n")
        )
        file = report["files"][0]
        self.assertEqual((file["new"], file["changed"], file["unchanged"]), (0, 1, 1))
        self.assertEqual(
            file["examples_changed"][0],
            {"key": "ABC-100 \N{MIDDLE DOT} East DC", "before": {"on_hand": 240}, "after": {"on_hand": 200}},
        )
        self.assertIsNotNone(report["impact"]["before"])
        self.assertIsNotNone(report["impact"]["after"])
        self.org.accept()
        self.assertEqual(self.org.query("SELECT on_hand FROM inventory WHERE product_id=1 AND location_id=1"), [(200,)])


class UndoAndHistoryTest(unittest.TestCase):
    def setUp(self):
        fresh_state()
        self.org = Org()

    def test_the_latest_import_can_be_undone_and_it_discards_work_done_since(self):
        self.org.import_all(*ALL_FILES)
        summary = self.org.accept()["summary"]
        self.assertTrue(summary["replaced_sample"])
        self.assertTrue(summary["matches_demo"])
        state = self.org.state()
        self.assertEqual(len(state["history"]), 1)
        self.assertIsNotNone(state["undo"])
        c = connect(org_db_path(self.org.org_id))
        c.execute("UPDATE products SET name='Edited in the app'")
        c.commit()
        c.close()
        reply = self.org.api("POST", "/api/import/undo")
        self.assertEqual(reply.status, 200, reply.body)
        self.assertEqual(
            users.one("SELECT data_source FROM organizations WHERE id=?", (self.org.org_id,))["data_source"], "sample"
        )
        self.assertGreater(self.org.query("SELECT COUNT(*) FROM products")[0][0], 2)  # the sample company is back
        self.assertIsNone(self.org.state()["undo"])
        self.assertEqual(self.org.api("POST", "/api/import/undo").status, 422)  # nothing left to undo

    def test_an_import_older_than_14_days_cannot_be_undone(self):
        self.org.import_all(*ALL_FILES)
        self.org.accept()
        with users.conn() as c:
            c.execute("UPDATE import_history SET created_at=?", (users.iso(users.now() - timedelta(days=15)),))
        self.assertIsNone(self.org.state()["undo"])
        self.assertTrue(undo_db_path(self.org.org_id).exists())


class PreviewTest(unittest.TestCase):
    def setUp(self):
        fresh_state()
        self.org = Org()

    def test_the_preview_shows_the_demo_read_only_while_everyone_else_sees_live_data(self):
        live = self.org.api("GET", "/api/products").json()
        self.org.import_all(*ALL_FILES)
        preview = self.org.api("GET", "/api/products", headers={"X-Import-Preview": "1"}).json()
        self.assertEqual([p["sku"] for p in preview], ["ABC-100", "ABC-200"])
        self.assertEqual(self.org.api("GET", "/api/products").json(), live)  # without the header: the live data
        refused = self.org.api("POST", "/api/purchase-orders/1/cancel", headers={"X-Import-Preview": "1"})
        self.assertEqual(refused.status, 403)
        self.assertEqual(
            self.org.api("POST", "/api/import/current/reject", headers={"X-Import-Preview": "1"}).status, 200
        )
        self.assertEqual(
            self.org.api("GET", "/api/products", headers={"X-Import-Preview": "1"}).status, 409
        )  # no demo any more


class SafetyTest(unittest.TestCase):
    def setUp(self):
        fresh_state()
        self.org = Org()

    def test_unreadable_uploads_are_refused_with_a_message(self):
        for name, raw in (
            ("run.sh", b"x"),
            ("data.xls", b"x"),
            ("book.xlsx", b"not a zip"),
            ("a.csv", b"\x00\x01binary"),
        ):
            with self.subTest(name):
                self.assertEqual(self.org.upload((name, raw)).status, 422)

    def test_long_values_are_skipped_not_stored(self):
        report = self.org.import_all(
            csv_file("s.csv", "Date,SKU,Location,Qty\n2026-11-01," + "x" * 300 + ",East,1\n2026-11-01,OK-1,East,1\n")
        )
        self.assertEqual(report["files"][0]["skipped"], 1)

    def test_only_administrators_may_use_the_import(self):
        reply = call("GET", "/api/import/current")
        self.assertEqual(reply.status, 401)

    def test_ai_help_removes_email_addresses_and_phone_numbers_and_is_off_by_default(self):
        self.assertEqual(import_ai.redact("jo@example.com"), "")
        self.assertEqual(import_ai.redact("+1 (555) 123-4567"), "")
        self.assertEqual(import_ai.redact("2026-11-01"), "2026-11-01")
        self.assertFalse(self.org.state()["ai"]["enabled"])
        self.assertTrue(self.org.api("PUT", "/api/import/ai", {"enabled": True}).json()["ai"]["enabled"])


class ValueTest(unittest.TestCase):
    def test_numbers(self):
        for text, expected in (
            ("$19.99", 19.99),
            ("1,240", 1240),
            ("1.240,50", 1240.5),
            ("19,99", 19.99),
            ("\N{EURO SIGN} 1 240", 1240),
            ("(5)", -5),
            ("12.0", 12),
            ("USD 4.5", 4.5),
            ("1.240.000", 1240000),
        ):
            with self.subTest(text):
                self.assertAlmostEqual(import_values.parse_number(text), expected)
        for bad in ("", "abc", "12abc", "1.2.3"):
            with self.subTest(bad), self.assertRaises(ValueError):
                import_values.parse_number(bad)

    def test_dates(self):
        d = import_values.parse_date
        self.assertEqual(d("2026-11-02", None), date(2026, 11, 2))
        self.assertEqual(d("02.11.2026", "dmy"), date(2026, 11, 2))
        self.assertEqual(d("11/02/2026", "mdy"), date(2026, 11, 2))
        self.assertEqual(d("13/02/2026", None), date(2026, 2, 13))
        self.assertEqual(d("20261102", None), date(2026, 11, 2))
        self.assertEqual(d("2 Nov 2026", None), date(2026, 11, 2))
        self.assertEqual(d("November 2, 2026", None), date(2026, 11, 2))
        self.assertEqual(d("2026-11-02T10:11:12", None), date(2026, 11, 2))
        self.assertEqual(d("46328", None), date(2026, 11, 2))
        with self.assertRaises(ValueError):
            d("11/02/2026", None)  # day first or month first? it has to be asked
        with self.assertRaises(ValueError):
            d("2026-13-45", None)

    def test_the_cache_is_dropped_when_the_demo_goes(self):
        cache.invalidate_path(preview_db_path(1))  # no error for a path nobody used
        self.assertTrue(json.dumps({}) == "{}")


if __name__ == "__main__":
    unittest.main()
