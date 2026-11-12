"""Working out the changes, part 1: turn the rows of the recognised sheets into clean records.

The result is a "plan": every record the import wants to add or update, plus the rows that were skipped and why.
Nothing is written to the organization's data here (see import_apply for that). Sales, which can be millions
of rows, are kept in a small SQLite file next to the plan; everything else is in a JSON file.
"""

import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from . import import_values as v
from .import_reading import ImportErrors, Sheet, clean_text
from .import_recognise import KINDS, date_columns

MAX_SKIPPED_KEPT = 20_000  # rows listed per file for download; the counts are always complete
BATCH = 20_000

PO_STATUS_WORDS = {
    "received": {"received", "closed", "complete", "completed", "delivered", "fulfilled", "done", "receipted", "full",
                 "goods received", "fully received"},
    "ordered": {"ordered", "open", "placed", "sent", "confirmed", "issued", "released", "in transit", "shipped",
                "approved", "pending", "partial", "partially received", "partially delivered", "on order",
                "acknowledged", "in progress"},
    "cancelled": {"cancelled", "canceled", "void", "voided", "rejected"},
    "draft": {"draft", "new", "planned", "quote"},
}  # fmt: skip
ONLINE_WORDS = {"online", "ecommerce", "e-commerce", "web", "webstore", "web store", "website", "digital", "internet"}


def plan_files(directory: Path) -> tuple[Path, Path]:
    return directory / "plan.json", directory / "sales.db"


def resolve_uses(analyses: list[dict], decisions: dict, location_names: list[str] | None = None) -> list[dict]:
    """What to read from each sheet, after the person's choices. Raises ImportErrors if something is missing.
    location_names: the locations the organization has now, to know whether rows with no location are a problem."""
    uses, problems = [], []
    for sheet_i, a in enumerate(analyses):
        d = decisions.get(a["key"], {})
        if d.get("skip", a.get("skip")):
            continue
        chosen = d.get("uses", a["uses"])
        date_order = d.get("date_order") or a.get("date_order")
        for use in chosen:
            if not use.get("enabled", True):
                continue
            kind, mapping = use["kind"], {f: int(i) for f, i in use["mapping"].items() if i is not None}
            spec = KINDS.get(kind)
            if not spec:
                continue
            name = a["file"] + (f" ({a['sheet']})" if a["sheet"] else "")
            missing = [d[0] for f, d in spec["fields"].items() if d[2] and f not in mapping]
            if missing:
                problems.append(f"{name}: choose a column for {', '.join(missing)} ({spec['label'].lower()})")
                continue
            if any(i >= len(a["headers"]) for i in mapping.values()):
                problems.append(f"{name}: a chosen column doesn't exist")
                continue
            default_location = (d.get("default_location") or "").strip()
            if (
                kind in ("sales", "inventory", "purchase_orders")
                and "location" not in mapping
                and not default_location
                and location_names is not None
                and len(location_names) > 1
            ):
                problems.append(f"{name}: this file has no location column. Choose which location the rows belong to.")
                continue
            for column in date_columns(kind, mapping):
                info = a["date_info"].get(str(column))
                if info and info["order"] == "ambiguous" and date_order not in (v.DAY_FIRST, v.MONTH_FIRST):
                    example = info["examples"][0] if info["examples"] else "11/02/2026"
                    problems.append(f"{name}: is {example} day first or month first? Choose one.")
                    break
            uses.append(
                {
                    "index": len(uses),
                    "sheet_i": sheet_i,
                    "key": a["key"],
                    "file": a["file"],
                    "sheet": a["sheet"],
                    "label": name,
                    "kind": kind,
                    "mapping": mapping,
                    "date_order": date_order,
                    "default_location": default_location,
                    "header_row": a["header_row"],
                    "headers": a["headers"],
                }
            )
    if problems:
        raise ImportErrors(problems)
    return uses


class _Row:
    """One data row seen through a sheet's column mapping."""

    def __init__(self, use: dict, cells: list[str]):
        self.use, self.cells = use, cells

    def get(self, field: str) -> str:
        i = self.use["mapping"].get(field)
        return self.cells[i].strip() if i is not None and i < len(self.cells) else ""

    def location(self) -> str:
        """The row's location, or the one chosen for the whole file."""
        return self.text("location") or self.use.get("default_location", "")

    def label(self, field: str) -> str:
        return KINDS[self.use["kind"]]["fields"][field][0]

    def text(self, field: str, required: bool = False) -> str:
        value = self.get(field)
        if not value:
            if required:
                raise ValueError(f"{self.label(field)} is empty")
            return ""
        try:
            return clean_text(value)
        except ValueError as e:
            raise ValueError(f"{self.label(field)} {e}") from None

    def number(self, field: str, whole: bool = False, minimum: float = 0, required: bool = False):
        value = self.get(field)
        if not value:
            if required:
                raise ValueError(f"{self.label(field)} is empty")
            return None
        try:
            n = v.parse_int(value) if whole else v.parse_number(value)
        except ValueError:
            raise ValueError(f"{self.label(field)} isn't a number") from None
        if n < minimum:
            raise ValueError(f"{self.label(field)} is below {minimum:g}")
        return n

    def date(self, field: str, required: bool = False) -> str | None:
        value = self.get(field)
        if not value:
            if required:
                raise ValueError(f"{self.label(field)} is empty")
            return None
        try:
            return v.parse_date(value, self.use["date_order"]).isoformat()
        except ValueError as e:
            if "could be" in str(e):
                raise ValueError(f"{self.label(field)} could be day first or month first") from None
            raise ValueError(f"{self.label(field)} isn't a real date") from None


def _drop_empty(record: dict) -> dict:
    return {k: x for k, x in record.items() if x is not None and x != ""}


def _location_type(text: str) -> str | None:
    t = text.strip().lower()
    if not t:
        return None
    return "online" if t in ONLINE_WORDS else "warehouse"


def _po_status(text: str) -> str | None:
    t = " ".join(text.lower().replace("_", " ").replace("-", " ").split())
    for status, words in PO_STATUS_WORDS.items():
        if t in words:
            return status
    return None


def convert(row: _Row) -> dict:
    """One row -> one record for its kind. Raises ValueError with the reason if the row can't be used."""
    kind = row.use["kind"]
    if kind == "locations":
        return _drop_empty(
            {"name": row.text("name", True), "type": _location_type(row.text("type")), "city": row.text("city")}
        )
    if kind == "suppliers":
        email = row.text("contact_email")
        if email and "@" not in email:
            raise ValueError("Contact email isn't an email address")
        return _drop_empty(
            {
                "name": row.text("name", True),
                "country": row.text("country"),
                "contact_email": email,
                "quoted_lead_days": row.number("quoted_lead_days", True, 1),
                "min_order_value": row.number("min_order_value"),
            }
        )
    if kind == "products":
        return _drop_empty(
            {
                "sku": row.text("sku", True),
                "name": row.text("name"),
                "category": row.text("category"),
                "price": row.number("price"),
                "case_pack": row.number("case_pack", True, 1),
                "supplier": row.text("primary_supplier"),
            }
        )
    if kind == "supplier_costs":
        return {
            "supplier": row.text("supplier", True),
            "sku": row.text("sku", True),
            "unit_cost": row.number("unit_cost", required=True),
        }
    if kind == "inventory":
        return _drop_empty(
            {
                "sku": row.text("sku", True),
                "location": row.location(),
                "on_hand": row.number("on_hand", True, 0, required=True),
            }
        )
    if kind == "sales":
        qty = row.number("qty", True, 0, required=True)
        return _drop_empty(
            {"date": row.date("date", True), "sku": row.text("sku", True), "location": row.location(), "qty": qty}
        )
    if kind == "purchase_orders":
        ordered, expected, received = row.date("ordered_date"), row.date("expected_date"), row.date("received_date")
        status = _po_status(row.text("status"))
        if status is None:
            status = "received" if received else "ordered"
        if status == "received" and not received:
            raise ValueError("Received date is empty for a received order")
        if not (ordered or expected or received):
            raise ValueError("Order date is empty")
        return _drop_empty(
            {
                "po_ref": row.text("po_ref", True),
                "supplier": row.text("supplier"),
                "location": row.location(),
                "status": status,
                "ordered_date": ordered,
                "expected_date": expected,
                "received_date": received,
                "sku": row.text("sku", True),
                "qty": row.number("qty", True, 1, required=True),
                "unit_cost": row.number("unit_cost"),
                "received_qty": row.number("received_qty", True),
                "defect_qty": row.number("defect_qty", True),
            }
        )
    raise ValueError("Unknown kind")


class PlanBuilder:
    """Collects records, merging rows that are about the same thing."""

    def __init__(self, directory: Path):
        self.plan_path, self.sales_path = plan_files(directory)
        self.sales_path.unlink(missing_ok=True)
        self.sales = sqlite3.connect(self.sales_path)
        self.sales.execute(
            "CREATE TABLE raw (date TEXT, sku_l TEXT, sku TEXT, loc_l TEXT, loc TEXT, qty INTEGER, use INTEGER, row INTEGER)"
        )
        self.sales_buffer: list[tuple] = []
        self.keyed: dict[str, dict] = {k: {} for k in ("locations", "suppliers", "products", "supplier_costs")}
        self.inventory: dict[tuple, dict] = {}
        self.orders: dict[str, dict] = {}
        self.skipped: dict[int, list] = defaultdict(list)
        self.stats: dict[int, dict] = {}

    def skip(self, use: dict, number: int, reason: str, cells: list[str]) -> None:
        stat = self.stats[use["index"]]
        stat["skipped"] += 1
        stat["reasons"][reason] += 1
        kept = self.skipped[use["index"]]
        if len(kept) < MAX_SKIPPED_KEPT:
            kept.append([number, reason, *cells])

    def add(self, use: dict, number: int, r: dict) -> None:
        kind, i = use["kind"], use["index"]
        stamp = {"use": i, "row": number}
        if kind in ("locations", "suppliers"):
            key = r["name"].lower()
            self._merge(self.keyed[kind], key, r, stamp)
        elif kind == "products":
            self._merge(self.keyed[kind], r["sku"].lower(), r, stamp)
        elif kind == "supplier_costs":
            self.keyed[kind][(r["supplier"].lower(), r["sku"].lower())] = {**r, **stamp}
        elif kind == "inventory":
            key = (r["sku"].lower(), r.get("location", "").lower())
            if key in self.inventory:  # more than one row for a SKU and location (bins, lots): add them up
                self.inventory[key]["on_hand"] += r["on_hand"]
                self.stats[i]["combined"] += 1
            else:
                self.inventory[key] = {**r, **stamp}
        elif kind == "sales":
            self.sales_buffer.append(
                (r["date"], r["sku"].lower(), r["sku"], r.get("location", "").lower() or None, r.get("location"),
                 r["qty"], i, number)
            )  # fmt: skip
            if len(self.sales_buffer) >= BATCH:
                self._flush_sales()
        elif kind == "purchase_orders":
            po = self.orders.setdefault(r["po_ref"].lower(), {"po_ref": r["po_ref"], "lines": {}, **stamp})
            for f in ("supplier", "location", "status", "ordered_date", "expected_date", "received_date"):
                if f in r:
                    po[f] = r[f]
            line = po["lines"].setdefault(r["sku"].lower(), {"sku": r["sku"], "qty": 0, "row": number})
            if line["qty"]:
                self.stats[i]["combined"] += 1
            line["qty"] += r["qty"]
            for f in ("unit_cost", "received_qty", "defect_qty"):
                if f in r:
                    line[f] = r[f]

    def _merge(self, table: dict, key, record: dict, stamp: dict) -> None:
        if key in table:
            table[key].update(record)
            self.stats[stamp["use"]]["combined"] += 1
        else:
            table[key] = {**record, **stamp}

    def _flush_sales(self) -> None:
        self.sales.executemany("INSERT INTO raw VALUES (?,?,?,?,?,?,?,?)", self.sales_buffer)
        self.sales_buffer.clear()

    def finish(self) -> dict:
        self._flush_sales()
        # One figure per day, SKU and location: rows for the same one (order lines) are added up
        self.sales.executescript(
            """
            CREATE TABLE sales_agg AS
              SELECT date, sku_l, MIN(sku) AS sku, loc_l, MIN(loc) AS loc, SUM(qty) AS qty,
                     MIN(use) AS use, MIN(row) AS row, COUNT(*) AS lines
              FROM raw GROUP BY date, sku_l, loc_l;
            DROP TABLE raw;
            CREATE INDEX agg_use ON sales_agg(use);
            """
        )
        sales_stats = {
            use: (n, lines)
            for use, n, lines in self.sales.execute("SELECT use, COUNT(*), SUM(lines) FROM sales_agg GROUP BY use")
        }
        last_sale = self.sales.execute("SELECT MAX(date) FROM sales_agg").fetchone()[0]
        self.sales.commit()
        self.sales.close()
        for i, (n, lines) in sales_stats.items():
            self.stats[i]["records"] = n
            self.stats[i]["combined"] += lines - n
        plan = {
            "locations": list(self.keyed["locations"].values()),
            "suppliers": list(self.keyed["suppliers"].values()),
            "products": list(self.keyed["products"].values()),
            "supplier_costs": list(self.keyed["supplier_costs"].values()),
            "inventory": list(self.inventory.values()),
            "purchase_orders": [{**po, "lines": list(po["lines"].values())} for po in self.orders.values()],
            "last_sale": last_sale,
            "skipped": {str(i): rows for i, rows in self.skipped.items()},
            "stats": {
                str(i): {**s, "reasons": dict(s["reasons"].most_common())} for i, s in sorted(self.stats.items())
            },
        }
        counts = Counter()
        for kind in ("locations", "suppliers", "products", "supplier_costs", "inventory", "purchase_orders"):
            for rec in plan[kind]:
                counts[rec["use"]] += 1
        for i, n in counts.items():
            plan["stats"][str(i)]["records"] = n
        self.plan_path.write_text(json.dumps(plan), encoding="utf-8")
        return plan


def build_plan(sheets: list[Sheet], uses: list[dict], directory: Path, progress=None) -> dict:
    """Read every row of every chosen sheet. Rows that can't be used are skipped with a reason, never fatal."""
    builder = PlanBuilder(directory)
    for use in uses:
        builder.stats[use["index"]] = {
            "rows": 0,
            "skipped": 0,
            "records": 0,
            "combined": 0,
            "reasons": Counter(),
            "kind": use["kind"],
        }
    for n, use in enumerate(uses):
        sheet = sheets[use["sheet_i"]]
        start = use["header_row"] + 1
        total = max(1, len(sheet.grid) - start)
        stat = builder.stats[use["index"]]
        for offset, cells in enumerate(sheet.grid[start:]):
            number = sheet.numbers[start + offset]
            stat["rows"] += 1
            try:
                builder.add(use, number, convert(_Row(use, cells)))
            except ValueError as problem:
                builder.skip(use, number, str(problem), cells)
            if progress and offset % 5000 == 0:
                progress((n + offset / total) / len(uses), f"Reading {use['label']}")
    return builder.finish()


def load_plan(directory: Path) -> dict:
    return json.loads(plan_files(directory)[0].read_text(encoding="utf-8"))
