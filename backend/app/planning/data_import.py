"""Import an organization's real data from CSV files or one Excel workbook.

The import is all-or-nothing: every file is validated first, then a fresh database is
built and swapped in. On any error nothing changes and the errors are returned.

Uploaded files are untrusted, so before anything is parsed:
- the number of files, the size of each file and the number of rows are limited;
- an .xlsx file (a zip archive) is refused if it would unpack to more than MAX_UNPACKED_BYTES;
- spreadsheet XML is read with defusedxml, which refuses XML tricks that exhaust memory;
- every text value has a maximum length and may not contain line breaks or control characters.
Values are only ever passed to the database as ? parameters.
"""

import base64
import binascii
import csv
import io
import os
import sqlite3
import unicodedata
import zipfile
from collections import defaultdict
from datetime import date, timedelta

import defusedxml  # noqa: F401  openpyxl switches to it automatically when it is installed
from openpyxl import load_workbook

from ..database import init_schema, org_db_path

TEMPLATES = {
    "locations": (
        ["name", "type", "city"],
        [["East DC", "warehouse", "Newark, NJ"], ["Online Store", "online", "Columbus, OH"]],
    ),
    "suppliers": (
        ["name", "country", "quoted_lead_days", "min_order_value", "contact_email"],
        [["Acme Supply", "USA", "14", "1000", ""]],
    ),
    "products": (
        ["sku", "name", "category", "price", "case_pack", "primary_supplier"],
        [["ABC-100", "Widget", "Hardware", "19.99", "12", "Acme Supply"]],
    ),
    "supplier_costs": (["supplier", "sku", "unit_cost"], [["Acme Supply", "ABC-100", "8.40"]]),
    "inventory": (["sku", "location", "on_hand"], [["ABC-100", "East DC", "240"]]),
    "sales": (["date", "sku", "location", "qty"], [["2026-11-02", "ABC-100", "East DC", "7"]]),
    "purchase_orders": (
        [
            "po_ref",
            "supplier",
            "location",
            "status",
            "ordered_date",
            "expected_date",
            "received_date",
            "sku",
            "qty",
            "unit_cost",
            "received_qty",
            "defect_qty",
        ],
        [
            [
                "PO-1001",
                "Acme Supply",
                "East DC",
                "received",
                "2026-10-06",
                "2026-10-20",
                "2026-10-21",
                "ABC-100",
                "120",
                "8.40",
                "120",
                "0",
            ]
        ],
    ),
}
REQUIRED = ["locations", "suppliers", "products", "supplier_costs", "inventory", "sales"]
OPTIONAL_COLUMNS = ("contact_email", "received_qty", "defect_qty", "received_date", "expected_date")
MAX_ERRORS = 50

MEGABYTE = 1024 * 1024
MAX_FILES = 10
MAX_FILE_BYTES = 75 * MEGABYTE  # one uploaded file
MAX_UNPACKED_BYTES = 400 * MEGABYTE  # everything inside one .xlsx once unpacked
MAX_ARCHIVE_ENTRIES = 2000
MAX_ROWS_PER_TABLE = 3_000_000
MAX_TEXT_LENGTH = 200  # any single value: a name, an SKU, a city...


def template_csv(name: str) -> str:
    header, example = TEMPLATES[name]
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(header)
    w.writerows(example)
    return out.getvalue()


class ImportErrors(Exception):
    """Problems found in the uploaded files, as messages for the person importing."""

    def __init__(self, errors: list[str]):
        super().__init__(f"{len(errors)} problem(s) found")
        self.errors = errors


# ---------------------------------------------------------------- reading the files


def _decode(file: dict) -> bytes:
    try:
        raw = base64.b64decode(file["content_base64"], validate=True)
    except (binascii.Error, ValueError):
        raise ImportErrors([f"{file['name']}: the file didn't upload correctly. Please try again."]) from None
    if len(raw) > MAX_FILE_BYTES:
        raise ImportErrors([f"{file['name']}: files can be at most {MAX_FILE_BYTES // MEGABYTE} MB"])
    return raw


def _check_archive(name: str, raw: bytes) -> None:
    """An .xlsx file is a zip archive. Refuse one that is damaged or would unpack to an enormous size."""
    try:
        entries = zipfile.ZipFile(io.BytesIO(raw)).infolist()
    except zipfile.BadZipFile:
        raise ImportErrors([f"{name}: this isn't a valid .xlsx file"]) from None
    if len(entries) > MAX_ARCHIVE_ENTRIES or sum(entry.file_size for entry in entries) > MAX_UNPACKED_BYTES:
        raise ImportErrors([f"{name}: the workbook is too large to import. Use CSV files instead."])


def _limited(name: str, table_rows) -> list[dict]:
    """Collect rows, stopping with an error instead of filling memory if there are too many."""
    collected = []
    for table_row in table_rows:
        if len(collected) >= MAX_ROWS_PER_TABLE:
            raise ImportErrors([f"{name}: more than {MAX_ROWS_PER_TABLE:,} rows. Split the data into several imports."])
        collected.append(table_row)
    return collected


def _cell_text(value) -> str:
    if value is None:
        return ""
    return (value.isoformat()[:10] if hasattr(value, "isoformat") else str(value)).strip()


def _read_workbook(name: str, raw: bytes) -> dict[str, list[dict]]:
    """Sheets named after a template (locations, products...) -> rows as dicts with lower-case keys."""
    _check_archive(name, raw)
    tables = {}
    workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    for sheet in workbook.worksheets:
        table = sheet.title.strip().lower().replace(" ", "_")
        if table not in TEMPLATES:
            continue
        sheet_rows = sheet.iter_rows(values_only=True)
        header = [_cell_text(h).lower() for h in next(sheet_rows, [])]
        tables[table] = _limited(
            f"{name} ({sheet.title})",
            (
                {header[i]: _cell_text(value) for i, value in enumerate(cells) if i < len(header)}
                for cells in sheet_rows
                if any(value not in (None, "") for value in cells)
            ),
        )
    return tables


def _read_csv(name: str, raw: bytes) -> dict[str, list[dict]]:
    """A file named after a template (locations.csv, products.csv...) -> rows as dicts with lower-case keys."""
    table = os.path.splitext(os.path.basename(name.lower()))[0].strip().replace(" ", "_")
    if table not in TEMPLATES:
        raise ImportErrors([f"{name}: unknown file name. Use one of: " + ", ".join(f"{t}.csv" for t in TEMPLATES)])
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ImportErrors([f"{name}: save the file as UTF-8 text and try again"]) from None
    reader = csv.DictReader(io.StringIO(text))
    try:
        return {
            table: _limited(
                name,
                (
                    {
                        (key or "").strip().lower(): (value or "").strip()
                        for key, value in line.items()
                        if isinstance(value, str) or value is None
                    }
                    for line in reader
                    if any((value or "").strip() for value in line.values() if isinstance(value, str))
                ),
            )
        }
    except csv.Error:  # for example one enormous "value" that is really a damaged or non-CSV file
        raise ImportErrors([f"{name}: this isn't a valid CSV file"]) from None


def _check_text(tables: dict[str, list[dict]]) -> None:
    """Every value must be a short, single line of ordinary text."""
    errors = []
    for table, table_rows in tables.items():
        for i, table_row in enumerate(table_rows):
            for column, value in table_row.items():
                if len(value) > MAX_TEXT_LENGTH:
                    errors.append(f"{table} row {i + 2}: '{column}' is longer than {MAX_TEXT_LENGTH} characters")
                elif any(unicodedata.category(ch) in ("Cc", "Zl", "Zp") for ch in value):
                    errors.append(f"{table} row {i + 2}: '{column}' contains a line break or control character")
                if len(errors) >= MAX_ERRORS:
                    raise ImportErrors(errors)
    if errors:
        raise ImportErrors(errors)


def _read_files(files: list[dict]) -> dict[str, list[dict]]:
    """files: [{name, content_base64}] -> {table: [row dicts with lower-case keys]}."""
    if len(files) > MAX_FILES:
        raise ImportErrors([f"Upload at most {MAX_FILES} files at once"])
    tables: dict[str, list[dict]] = {}
    for file in files:
        raw = _decode(file)
        name = file["name"]
        if name.lower().endswith(".xlsx"):
            tables.update(_read_workbook(name, raw))
        elif name.lower().endswith(".csv"):
            tables.update(_read_csv(name, raw))
        else:
            raise ImportErrors([f"{name}: only .csv and .xlsx files are supported"])
    _check_text(tables)
    return tables


def _num(v, kind=float, minimum=None):
    x = kind(float(v)) if kind is int else float(v)
    if minimum is not None and x < minimum:
        raise ValueError(f"must be at least {minimum}")
    return x


def _places_to_keep(path, locations: dict) -> list[tuple]:
    """Places chosen in Settings > Locations carry over to re-imported locations with the same name."""
    if not path.exists():
        return []
    old = sqlite3.connect(path)
    try:
        prev = {
            r[0].lower(): r[1:]
            for r in old.execute(
                "SELECT l.name, p.label, p.country_code, p.region_code, p.lat, p.lon, p.timezone, p.news_terms, "
                "p.resolved_from, p.source, p.updated_at FROM location_places p JOIN locations l ON l.id=p.location_id"
            )
        }
    except sqlite3.Error:
        return []
    finally:
        old.close()
    return [(loc[0], *prev[key]) for key, loc in locations.items() if key in prev]


def import_files(org_id: int, files: list[dict]) -> dict:
    """Validate the uploaded files and, if everything is correct, replace the organization's data with them.
    Raises ImportErrors (and changes nothing) if any problem is found."""
    tables = _read_files(files)
    errors: list[str] = []

    def err(table, i, msg):
        if len(errors) < MAX_ERRORS:
            errors.append(f"{table} row {i + 2}: {msg}")

    for t in REQUIRED:
        if not tables.get(t):
            errors.append(f"Missing or empty: {t}")
    for t, data in tables.items():
        if data:
            missing = [c for c in TEMPLATES[t][0] if c not in data[0] and c not in OPTIONAL_COLUMNS]
            if missing:
                errors.append(f"{t}: missing column(s) {', '.join(missing)}")
    if errors:
        raise ImportErrors(errors)

    locations, suppliers, products = {}, {}, {}
    for i, r in enumerate(tables["locations"]):
        if not r.get("name"):
            err("locations", i, "name is required")
        elif r["name"].lower() in locations:
            err("locations", i, f"duplicate location '{r['name']}'")
        elif r.get("type") not in ("warehouse", "online"):
            err("locations", i, "type must be 'warehouse' or 'online'")
        else:
            locations[r["name"].lower()] = (len(locations) + 1, r["name"], r["type"], r.get("city", ""))

    for i, r in enumerate(tables["suppliers"]):
        try:
            if not r.get("name"):
                raise ValueError("name is required")
            if r["name"].lower() in suppliers:
                raise ValueError(f"duplicate supplier '{r['name']}'")
            suppliers[r["name"].lower()] = (
                len(suppliers) + 1,
                r["name"],
                r.get("country", ""),
                r.get("contact_email", ""),
                _num(r["quoted_lead_days"], int, 1),
                _num(r.get("min_order_value") or 0, float, 0),
            )
        except (ValueError, KeyError) as e:
            err("suppliers", i, str(e))

    for i, r in enumerate(tables["products"]):
        try:
            sku = r.get("sku", "")
            if not sku:
                raise ValueError("sku is required")
            if sku.lower() in products:
                raise ValueError(f"duplicate sku '{sku}'")
            sup = suppliers.get(r.get("primary_supplier", "").lower())
            if not sup:
                raise ValueError(f"unknown primary_supplier '{r.get('primary_supplier')}'")
            products[sku.lower()] = (
                len(products) + 1,
                sku,
                r.get("name") or sku,
                r.get("category") or "Uncategorized",
                _num(r["price"], float, 0),
                _num(r.get("case_pack") or 1, int, 1),
                sup[0],
            )
        except (ValueError, KeyError) as e:
            err("products", i, str(e))

    costs = {}
    for i, r in enumerate(tables["supplier_costs"]):
        sup, prod = suppliers.get(r.get("supplier", "").lower()), products.get(r.get("sku", "").lower())
        try:
            if not sup or not prod:
                raise ValueError(f"unknown supplier '{r.get('supplier')}' or sku '{r.get('sku')}'")
            costs[(sup[0], prod[0])] = _num(r["unit_cost"], float, 0)
        except (ValueError, KeyError) as e:
            err("supplier_costs", i, str(e))
    for p in products.values():
        if (p[6], p[0]) not in costs:
            errors.append(f"supplier_costs: no unit_cost for {p[1]} from its primary supplier")

    inventory = {}
    for i, r in enumerate(tables["inventory"]):
        prod, loc = products.get(r.get("sku", "").lower()), locations.get(r.get("location", "").lower())
        try:
            if not prod or not loc:
                raise ValueError(f"unknown sku '{r.get('sku')}' or location '{r.get('location')}'")
            inventory[(prod[0], loc[0])] = _num(r["on_hand"], int, 0)
        except (ValueError, KeyError) as e:
            err("inventory", i, str(e))

    sales = defaultdict(int)
    for i, r in enumerate(tables["sales"]):
        prod, loc = products.get(r.get("sku", "").lower()), locations.get(r.get("location", "").lower())
        try:
            if not prod or not loc:
                raise ValueError(f"unknown sku '{r.get('sku')}' or location '{r.get('location')}'")
            d = date.fromisoformat(r["date"][:10]).isoformat()
            sales[(d, prod[0], loc[0])] += _num(r["qty"], int, 0)
        except (ValueError, KeyError) as e:
            err("sales", i, str(e) if "Invalid isoformat" not in str(e) else "date must be YYYY-MM-DD")

    pos: dict[str, dict] = {}
    for i, r in enumerate(tables.get("purchase_orders", [])):
        try:
            sup, loc, prod = (
                suppliers.get(r.get("supplier", "").lower()),
                locations.get(r.get("location", "").lower()),
                products.get(r.get("sku", "").lower()),
            )
            if not (sup and loc and prod):
                raise ValueError("unknown supplier, location or sku")
            if r.get("status") not in ("ordered", "received"):
                raise ValueError("status must be 'ordered' or 'received'")
            ordered = date.fromisoformat(r["ordered_date"]).isoformat()
            expected = (
                date.fromisoformat(r["expected_date"]).isoformat()
                if r.get("expected_date")
                else (date.fromisoformat(ordered) + timedelta(days=sup[4])).isoformat()
            )
            received = date.fromisoformat(r["received_date"]).isoformat() if r.get("received_date") else None
            if r["status"] == "received" and not received:
                raise ValueError("received_date is required for received orders")
            po = pos.setdefault(
                r.get("po_ref") or f"row{i}",
                dict(
                    sup=sup[0],
                    loc=loc[0],
                    status=r["status"],
                    ordered=ordered,
                    expected=expected,
                    received=received,
                    lines=[],
                ),
            )
            qty = _num(r["qty"], int, 1)
            rq = (
                _num(r["received_qty"], int, 0)
                if r.get("received_qty")
                else (qty if r["status"] == "received" else None)
            )
            dq = _num(r["defect_qty"], int, 0) if r.get("defect_qty") else (0 if r["status"] == "received" else None)
            po["lines"].append((prod[0], qty, _num(r["unit_cost"], float, 0), rq, dq))
        except (ValueError, KeyError) as e:
            err("purchase_orders", i, str(e))

    if errors:
        raise ImportErrors(errors)

    last_sale = max(d for d, _, _ in sales)
    as_of = date.fromisoformat(last_sale) + timedelta(days=1)

    final = org_db_path(org_id)
    tmp = final.with_suffix(".importing")
    tmp.unlink(missing_ok=True)
    kept_places = _places_to_keep(final, locations)
    c = sqlite3.connect(tmp)
    try:
        init_schema(c)
        c.execute("INSERT INTO meta VALUES ('as_of', ?)", (as_of.isoformat(),))
        c.executemany("INSERT INTO locations VALUES (?,?,?,?)", locations.values())
        c.executemany("INSERT INTO location_places VALUES (?,?,?,?,?,?,?,?,?,?,?)", kept_places)
        c.executemany(
            "INSERT INTO suppliers VALUES (?,?,?,?,?,?)",
            [(s[0], s[1], s[2], s[3], s[4], s[5]) for s in suppliers.values()],
        )
        c.executemany("INSERT INTO products VALUES (?,?,?,?,?,?,?)", products.values())
        c.executemany("INSERT INTO supplier_products VALUES (?,?,?)", [(s, p, v) for (s, p), v in costs.items()])
        c.executemany(
            "INSERT INTO inventory VALUES (?,?,?)",
            [
                (product[0], location[0], inventory.get((product[0], location[0]), 0))
                for product in products.values()
                for location in locations.values()
            ],
        )
        c.executemany(
            "INSERT INTO sales VALUES (?,?,?,?)",
            [(day, product, location, qty) for (day, product, location), qty in sales.items() if qty],
        )
        for po in pos.values():
            cur = c.execute(
                "INSERT INTO purchase_orders (supplier_id, location_id, status, created_date, ordered_date, "
                "expected_date, received_date) VALUES (?,?,?,?,?,?,?)",
                (po["sup"], po["loc"], po["status"], po["ordered"], po["ordered"], po["expected"], po["received"]),
            )
            c.executemany(
                "INSERT INTO po_lines (po_id, product_id, qty, unit_cost, received_qty, defect_qty) VALUES (?,?,?,?,?,?)",
                [(cur.lastrowid, *line) for line in po["lines"]],
            )
        c.commit()
    finally:
        c.close()
    os.replace(tmp, final)
    return dict(
        locations=len(locations),
        suppliers=len(suppliers),
        products=len(products),
        sales_rows=len(sales),
        purchase_orders=len(pos),
        as_of=as_of.isoformat(),
    )
