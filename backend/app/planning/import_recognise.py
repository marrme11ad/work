"""Recognising: what does each sheet hold, and which column is which?

Nothing depends on a file name or on exact column titles. A column is matched to a field by the words in its
title ("Order Date", "order_date", "ORDERDATE" and "Date ordered" all read as the date of a sale), and its
values must fit: a column called "Date" that holds names is not a date. Title rows above the header are
skipped. The result is a suggestion that the person can change, and a change is remembered for the next file
with the same columns (see import_session).
"""

import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from . import import_values as v
from .import_reading import Sheet

# kind -> field -> (label, type, required, words, weak words)
# words: titles that mean this field. weak: titles that probably do, but could mean something else.
# type: text | int | num | date | email.
LOCATION_WORDS = ["location", "location name", "warehouse", "warehouse name", "store", "store name", "site",
                  "branch", "dc", "distribution center", "distribution centre", "plant", "outlet", "ship from",
                  "fulfillment center", "fulfilment centre", "loc", "depot", "shop", "wh", "warehouse code",
                  "store code", "location code", "site code"]  # fmt: skip
SUPPLIER_WORDS = ["supplier", "supplier name", "vendor", "vendor name", "preferred supplier", "main supplier",
                  "default supplier", "primary supplier", "supplier id", "vendor id", "supplier code", "vendor code",
                  "manufacturer", "seller"]  # fmt: skip
SKU_WORDS = ["sku", "item sku", "product sku", "item code", "item no", "item number", "item id", "product code",
             "product id", "product number", "product no", "part number", "part no", "part", "article",
             "article number", "article no", "material", "material number", "stock code", "stock keeping unit",
             "sku code", "variant sku", "upc", "ean", "gtin", "barcode", "code", "item", "sku number", "sku id",
             "article code", "part code", "style", "style code", "stock number"]  # fmt: skip
NAME_WORDS = ["product name", "item name", "item description", "product description", "description", "title",
              "article name", "article description", "name", "product title", "sku name", "sku description",
              "item desc", "desc"]  # fmt: skip
SALE_DATE_WORDS = ["date", "order date", "sale date", "sales date", "day", "invoice date", "transaction date",
                   "ordered at", "created at", "created", "posting date", "ship date", "date ordered", "period",
                   "timestamp", "datetime", "purchase date", "order created", "sold on", "doc date",
                   "document date", "shipped date", "date sold", "business date", "trans date", "txn date"]  # fmt: skip

KINDS: dict[str, dict] = {
    "locations": {
        "label": "Locations",
        "fields": {
            "name": ("Name", "text", True, ["location", "location name", "warehouse", "warehouse name", "store",
                                            "store name", "site", "site name", "branch", "name", "dc", "depot",
                                            "distribution center", "distribution centre", "outlet", "plant"], []),
            "type": ("Type", "text", False, ["location type", "type", "kind", "channel", "site type", "store type"], []),
            "city": ("City", "text", False, ["city", "town", "location city", "place", "address", "state city",
                                             "city state", "location address"], []),
        },
    },
    "suppliers": {
        "label": "Suppliers",
        "fields": {
            "name": ("Name", "text", True, ["supplier", "supplier name", "vendor", "vendor name", "name", "company",
                                            "company name", "seller", "manufacturer"], []),
            "country": ("Country", "text", False, ["country", "supplier country", "country of origin", "origin",
                                                   "vendor country", "country code"], []),
            "quoted_lead_days": ("Lead time (days)", "int", False,
                                 ["lead time", "lead days", "lead time days", "quoted lead days", "leadtime",
                                  "delivery days", "lead time in days", "days lead", "lt days", "transit days",
                                  "quoted lead time", "delivery time"], []),
            "min_order_value": ("Minimum order value", "num", False,
                                ["min order value", "minimum order value", "minimum order", "min order",
                                 "min order amount", "minimum order amount", "moq value", "order minimum"], []),
            "contact_email": ("Contact email", "email", False,
                              ["email", "contact email", "e mail", "email address", "supplier email",
                               "vendor email", "contact e mail", "mail"], ["contact"]),
        },
    },
    "products": {
        "label": "Products",
        "fields": {
            "sku": ("SKU", "text", True, SKU_WORDS, ["product", "id", "item", "reference"]),
            "name": ("Name", "text", False, NAME_WORDS, ["product"]),
            "category": ("Category", "text", False, ["category", "product category", "product group", "group",
                                                     "department", "class", "family", "product family",
                                                     "product type", "collection", "category name", "item group",
                                                     "item category", "merchandise group", "dept"], ["type"]),
            "price": ("Selling price", "num", False, ["price", "unit price", "selling price", "sale price",
                                                      "retail price", "list price", "rrp", "msrp", "sell price",
                                                      "price each", "price per unit", "unit sale price",
                                                      "sales price", "retail", "unit retail", "price usd"], []),
            "case_pack": ("Case pack", "int", False, ["case pack", "case size", "pack size", "pack qty",
                                                      "units per case", "case qty", "qty per case", "order multiple",
                                                      "case quantity", "pack quantity", "units case", "casepack",
                                                      "inner pack", "carton qty", "pack"], []),
            "primary_supplier": ("Main supplier", "text", False, SUPPLIER_WORDS, []),
        },
    },
    "supplier_costs": {
        "label": "Supplier costs",
        "fields": {
            "supplier": ("Supplier", "text", True, SUPPLIER_WORDS, []),
            "sku": ("SKU", "text", True, SKU_WORDS, ["product", "id"]),
            "unit_cost": ("Unit cost", "num", True, ["unit cost", "cost", "cost price", "purchase price", "buy price",
                                                     "standard cost", "supplier price", "net price", "buying price",
                                                     "cost each", "cost per unit", "unit purchase price",
                                                     "purchase cost", "vendor price"], ["unit price", "price"]),
        },
    },
    "inventory": {
        "label": "Stock on hand",
        "fields": {
            "sku": ("SKU", "text", True, SKU_WORDS, ["product", "id"]),
            "location": ("Location", "text", False, LOCATION_WORDS, []),
            "on_hand": ("On hand", "int", True, ["on hand", "onhand", "qty on hand", "quantity on hand",
                                                 "stock on hand", "soh", "stock level", "current stock", "stock",
                                                 "inventory", "available", "quantity available", "qty available",
                                                 "in stock", "on hand qty", "on hand quantity", "stock qty",
                                                 "stock quantity", "inventory level", "inventory on hand",
                                                 "closing stock", "balance", "units on hand", "available qty"],
                         ["quantity", "qty", "units", "count"]),
        },
    },
    "sales": {
        "label": "Sales",
        "fields": {
            "date": ("Date", "date", True, SALE_DATE_WORDS, []),
            "sku": ("SKU", "text", True, SKU_WORDS, ["product", "id"]),
            "location": ("Location", "text", False, LOCATION_WORDS, ["channel", "sales channel"]),
            "qty": ("Quantity sold", "int", True, ["qty", "quantity", "units", "units sold", "qty sold",
                                                   "quantity sold", "sold", "sales qty", "sales quantity",
                                                   "order quantity", "qty ordered", "quantity ordered", "volume",
                                                   "pieces", "pcs", "order qty", "units ordered", "line quantity",
                                                   "qty shipped", "quantity shipped", "shipped qty", "sold qty",
                                                   "number of units", "sales units"], ["count", "amount"]),
        },
    },
    "purchase_orders": {
        "label": "Purchase orders",
        "fields": {
            "po_ref": ("PO reference", "text", True, ["po", "po number", "po no", "po ref", "po reference", "po id",
                                                      "purchase order", "purchase order number",
                                                      "purchase order no", "purchase order id", "po num",
                                                      "po nr", "purchase order reference", "po #"],
                       ["order number", "order no", "order id", "reference", "ref", "document number", "doc no",
                        "order", "document"]),
            "supplier": ("Supplier", "text", False, SUPPLIER_WORDS, []),
            "location": ("Deliver to", "text", False, LOCATION_WORDS + ["ship to", "deliver to", "destination",
                                                                       "receiving location", "receiving warehouse",
                                                                       "ship to location"], []),
            "status": ("Status", "text", False, ["status", "po status", "order status", "state", "po state",
                                                 "document status", "line status"], []),
            "ordered_date": ("Order date", "date", False, ["ordered date", "order date", "po date", "date ordered",
                                                           "created date", "issue date", "ordered on", "date placed",
                                                           "placed date", "placed on", "creation date",
                                                           "document date", "order placed"], ["date"]),
            "expected_date": ("Expected date", "date", False, ["expected date", "expected delivery", "eta",
                                                               "due date", "delivery date", "promised date",
                                                               "expected arrival", "requested delivery date",
                                                               "expected delivery date", "date expected",
                                                               "promise date", "scheduled date", "arrival date due",
                                                               "required date", "need by date", "due"], []),
            "received_date": ("Received date", "date", False, ["received date", "date received", "receipt date",
                                                               "actual delivery date", "delivered date",
                                                               "arrival date", "received on", "goods receipt date",
                                                               "actual arrival", "delivered on", "date delivered",
                                                               "receiving date", "grn date"], []),
            "sku": ("SKU", "text", True, SKU_WORDS, ["product", "id"]),
            "qty": ("Quantity ordered", "int", True, ["qty", "quantity", "order qty", "qty ordered",
                                                      "quantity ordered", "ordered qty", "ordered quantity",
                                                      "order quantity", "units", "units ordered", "line quantity",
                                                      "qty ord"], []),
            "unit_cost": ("Unit cost", "num", False, ["unit cost", "cost", "unit price", "price", "cost price",
                                                      "purchase price", "net price", "cost each", "buy price",
                                                      "po price", "po unit price", "unit purchase price",
                                                      "price each", "cost per unit"], []),
            "received_qty": ("Quantity received", "int", False, ["received qty", "qty received", "quantity received",
                                                                 "received quantity", "receipt qty", "qty rec",
                                                                 "receipt quantity", "received units",
                                                                 "units received", "grn qty", "delivered qty",
                                                                 "delivered quantity"], []),
            "defect_qty": ("Defective quantity", "int", False, ["defect qty", "defects", "damaged", "rejected",
                                                                "defect quantity", "qty rejected", "qty damaged",
                                                                "defective", "defective qty", "damaged qty",
                                                                "rejected qty", "quantity rejected",
                                                                "quantity damaged", "defective quantity",
                                                                "reject qty", "reject quantity"], []),
        },
    },
}  # fmt: skip

# A sheet can also feed these kinds, from columns the main kind does not use: a product list with stock
# counts is products and stock; a stock file with names and prices also updates the products.
ALSO = {
    "products": {"supplier_costs": None, "inventory": None},
    "inventory": {"products": None, "supplier_costs": None},
    "supplier_costs": {"products": None, "inventory": None},
    "sales": {"products": {"sku", "name", "category"}},
}
# fields in different kinds that hold the same thing, so one column can serve both
IDENTITY_GROUPS = (("sku",), ("location",), ("supplier", "primary_supplier"))
FILE_NAME_HINTS = {
    "locations": ("location", "warehouse", "store", "site"),
    "suppliers": ("supplier", "vendor"),
    "products": ("product", "item", "catalog", "catalogue", "article", "sku", "master"),
    "supplier_costs": ("cost", "price list", "pricelist"),
    "inventory": ("inventory", "stock", "on hand", "onhand", "soh"),
    "sales": ("sale", "sold", "invoice", "transaction", "orders"),
    "purchase_orders": ("purchase", "po", "procurement", "receipt"),
}
TYPE_NEEDS = {"int": "numeric", "num": "numeric", "date": "date", "email": "email", "text": None}


def normalise(title: str) -> str:
    """'Order_Date', 'orderDate' and 'ORDER DATE (UTC)' -> 'order date' (the words only)."""
    t = unicodedata.normalize("NFKD", title)
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    t = re.sub(r"\(.*?\)", " ", t)  # (UTC), (days)
    t = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", t)  # orderDate
    t = re.sub(r"[^a-zA-Z0-9]+", " ", t.replace("#", " number ").replace("\N{NUMERO SIGN}", " number "))
    t = re.sub(r"\bno\b", "no", t.lower())
    return " ".join(t.split())


def _title_score(title: str, words: list[str], weak: list[str]) -> float:
    """How well a normalised title matches the words for a field, 0 to 1."""
    if not title:
        return 0.0
    tokens = set(title.split())
    best = 0.0
    for group, ceiling in ((words, 1.0), (weak, 0.62)):
        for word in group:
            word_tokens = set(word.split())
            if title == word:
                score = ceiling
            elif word_tokens <= tokens and len(word_tokens) >= 1:
                # the title says more than the phrase ("unit price usd"); a longer phrase is a better match
                score = ceiling * (0.78 + 0.04 * len(word_tokens)) * (len(word_tokens) / len(tokens)) ** 0.15
            elif len(title) > 3 and SequenceMatcher(None, title, word).ratio() >= 0.88:
                score = ceiling * 0.8
            else:
                continue
            best = max(best, score)
    return best


def _nonempty(values: list[str]) -> list[str]:
    return [x for x in values if x.strip()]


def _fits(kind_type: str, values: list[str]) -> float:
    """How well the values suit a field type: 1 fine, lower if they clearly do not fit."""
    seen = _nonempty(values)
    if not seen:
        return 0.5
    if kind_type in ("int", "num"):
        return 1.0 if sum(v.looks_numeric(x) for x in seen) >= 0.7 * len(seen) else 0.25
    if kind_type == "date":
        return 1.0 if v.detect_dates(seen) else 0.2
    if kind_type == "email":
        return 1.0 if sum("@" in x for x in seen) >= 0.5 * len(seen) else 0.3
    if kind_type == "text" and v.detect_dates(seen[:200]):
        return 0.4  # a column of dates is rarely a name
    return 1.0


@dataclass
class Column:
    index: int
    title: str
    norm: str
    values: list[str] = field(default_factory=list)  # a spread of the column's values


def assign(kind: str, columns: list[Column], only: set[str] | None = None, avoid: set[int] | None = None) -> dict:
    """Which column is which field of `kind`: {field: (column index, score)}, each column used once."""
    spec = KINDS[kind]["fields"]
    candidates = []
    for name, (_label, ftype, required, words, weak) in spec.items():
        if only is not None and name not in only:
            continue
        for column in columns:
            if avoid and column.index in avoid:
                continue
            score = _title_score(column.norm, words, weak)
            if score >= 0.45:
                candidates.append((score * _fits(ftype, column.values), required, name, column.index))
    candidates.sort(key=lambda c: (-c[0], not c[1]))
    chosen: dict[str, tuple[int, float]] = {}
    used: set[int] = set()
    for score, _required, name, index in candidates:
        if score < 0.4 or name in chosen or index in used:
            continue
        chosen[name] = (index, score)
        used.add(index)
    return chosen


def find_header_row(grid: list[list[str]]) -> int:
    """The first row that looks like column titles. Rows above it (a report title, a date range) are skipped."""
    all_words = [w for k in KINDS.values() for f in k["fields"].values() for w in f[3]]
    best_row, best_hits = 0, 0
    for r, cells in enumerate(grid[:30]):
        titles = [normalise(c) for c in cells if c.strip()]
        if len(titles) < 2:
            continue
        hits = sum(1 for t in titles if t in all_words or any(_title_score(t, [w], []) >= 0.78 for w in all_words))
        # a data row ("ABC-100", "Widget", "19.99") has few hits; a header row has many
        if hits > best_hits:
            best_row, best_hits = r, hits
    return best_row if best_hits >= 2 else 0


def signature(titles: list[str]) -> str:
    """Identifies a layout: the same columns in any order give the same signature."""
    return "|".join(sorted(t for t in (normalise(x) for x in titles) if t))


@dataclass
class SheetAnalysis:
    data: dict


def _hint_bonus(kind: str, label: str) -> float:
    words = " ".join(normalise(label).split())
    return 1.0 if any(h in words for h in FILE_NAME_HINTS.get(kind, ())) else 0.0


def choose_kind(columns: list[Column], label: str) -> tuple[str, dict, list[tuple[str, float, int]]]:
    """The best kind for a sheet, its field-to-column mapping, and every kind that fits with its score."""
    options = []
    mappings = {}
    for kind, spec in KINDS.items():
        mapping = assign(kind, columns)
        mappings[kind] = mapping
        required = [f for f, d in spec["fields"].items() if d[2]]
        if not all(f in mapping for f in required):
            continue
        extras = [f for f in spec["fields"] if f not in required and f in mapping]
        hint = _hint_bonus(kind, label)
        if kind == "purchase_orders":
            # an order number alone could be a sale's order number: it needs a supplier, a status or a PO file name
            strong = mapping["po_ref"][1] >= 0.9
            if not (strong or "supplier" in mapping or "status" in mapping or hint):
                continue
        if kind == "locations" and not ({"type", "city"} & set(mapping) or hint):
            continue
        if kind == "suppliers" and not (set(mapping) - {"name"} or hint):
            continue
        score = sum(mapping[f][1] for f in required) + 0.5 * sum(mapping[f][1] for f in extras) + hint
        if kind == "purchase_orders":
            score += 1.5 if mapping["po_ref"][1] >= 0.9 else 0
            score += 0.8 if "supplier" in mapping else 0
        if kind == "products" and not extras:
            score -= 1.0  # a lone SKU column fits many sheets
        options.append((kind, round(score, 3), len(mapping)))
    options.sort(key=lambda o: (-o[2], -o[1]))  # the kind that explains the most columns, then the best fit
    if not options:
        return "unknown", {}, []
    return options[0][0], mappings[options[0][0]], options


def analyse_sheet(sheet: Sheet, key: str, memory: dict | None = None) -> dict:
    """Everything the matching screen needs to know about one sheet."""
    grid = sheet.grid
    header_row = find_header_row(grid)
    titles = [c or f"Column {i + 1}" for i, c in enumerate(grid[header_row])] if grid else []
    width = max((len(r) for r in grid[header_row:]), default=0)
    titles += [f"Column {i + 1}" for i in range(len(titles), width)]
    body = grid[header_row + 1 :]
    columns = []
    date_info = {}
    for i, title in enumerate(titles):
        values = v.sample_values([r[i] if i < len(r) else "" for r in body])
        columns.append(Column(i, title, normalise(title), values))
        if (info := v.detect_dates(values[:2000])) is not None and len(_nonempty(values)) > 0:
            date_info[i] = info
    label = f"{sheet.file} {sheet.sheet}"
    kind, mapping, options = choose_kind(columns, label)
    uses = []
    notes: list[str] = []
    remembered = False
    sig = signature(titles)
    saved = (memory or {}).get(sig)
    if saved:
        by_title = {c.norm: c.index for c in columns}
        rebuilt = []
        for use in saved.get("uses", []):
            mapped = {f: by_title.get(normalise(t)) for f, t in use["mapping"].items()}
            if use["kind"] in KINDS and all(i is not None for i in mapped.values()):
                rebuilt.append({"kind": use["kind"], "mapping": mapped, "enabled": use.get("enabled", True)})
        if rebuilt or saved.get("skip"):
            uses, remembered = rebuilt, True
            kind = rebuilt[0]["kind"] if rebuilt else "unknown"
            if saved.get("skip"):
                notes.append("You told us to ignore this layout last time.")
    if not uses and kind != "unknown":
        uses.append({"kind": kind, "mapping": {f: i for f, (i, _s) in mapping.items()}, "enabled": True})
        used = {i for i, _ in mapping.values()}
        shared = {}
        for group in IDENTITY_GROUPS:
            for f in group:
                if f in mapping:
                    shared.update({g: mapping[f] for g in group})
        for other, only in ALSO.get(kind, {}).items():
            spec = KINDS[other]["fields"]
            wanted = set(spec) if only is None else set(only)
            extra = assign(other, columns, only=wanted - set(shared), avoid=used)
            for f in wanted & set(spec) & set(shared):
                extra[f] = shared[f]
            required = [f for f, d in spec.items() if d[2]]
            own = set(extra) - set(shared)  # columns that only this kind uses
            if all(f in extra for f in required) and own:
                uses.append({"kind": other, "mapping": {f: i for f, (i, _s) in extra.items()}, "enabled": True})
    confidence = "none"
    if uses and not remembered:
        required_scores = [s for f, (i, s) in mapping.items() if KINDS[kind]["fields"][f][2]]
        margin = options[0][1] - options[1][1] if len(options) > 1 else 9
        confidence = "high" if min(required_scores) >= 0.85 and margin >= 0.8 else "medium"
        if margin < 0.3 and len(options) > 1:
            notes.append(f"This could also be {KINDS[options[1][0]]['label'].lower()}.")
    elif remembered:
        confidence = "high"
    suggested = None
    for use in uses:
        for f in use["mapping"]:
            if KINDS[use["kind"]]["fields"][f][1] == "date":
                info = date_info.get(use["mapping"][f])
                if info and info["order"] in ("dmy", "mdy"):
                    suggested = info["order"]
    if saved and saved.get("date_order"):
        suggested = saved["date_order"]
    used_columns = {i for u in uses for i in u["mapping"].values()}
    return {
        "key": key,
        "file": sheet.file,
        "sheet": sheet.sheet,
        "signature": sig,
        "rows": len(body),
        "header_row": header_row,
        "headers": titles,
        "samples": [[x for x in c.values if x.strip()][:3] for c in columns],
        "date_info": {str(i): info for i, info in date_info.items()},
        "kind": kind,
        "confidence": confidence,
        "uses": uses,
        "skip": bool(saved and saved.get("skip")),
        "ignored": [t for i, t in enumerate(titles) if i not in used_columns],
        "remembered": remembered,
        "date_order": suggested,
        "notes": notes,
    }


def catalog() -> dict:
    """The kinds and fields people can choose from in the matching screen."""
    return {
        kind: {
            "label": spec["label"],
            "fields": [
                {"field": name, "label": d[0], "required": d[2], "type": d[1]} for name, d in spec["fields"].items()
            ],
        }
        for kind, spec in KINDS.items()
    }


def date_columns(kind: str, mapping: dict) -> list[int]:
    return [i for f, i in mapping.items() if KINDS[kind]["fields"][f][1] == "date"]


def describe(analysis: dict) -> str:
    """The sheet in plain words, e.g. "Sales_2026.csv is sales, 12,480 rows. Date comes from 'Order Date'..."."""
    name = analysis["file"] + (f" ({analysis['sheet']})" if analysis["sheet"] else "")
    if analysis.get("skip") or not [u for u in analysis["uses"] if u["enabled"]]:
        return f"{name} isn't recognised and will be left out."
    kinds = [KINDS[u["kind"]]["label"].lower() for u in analysis["uses"] if u["enabled"]]
    text = f"{name} is {' and '.join(kinds)}, {analysis['rows']:,} rows."
    first = analysis["uses"][0]
    parts = []
    for f in ("date", "sku", "qty", "name", "po_ref"):
        if f in first["mapping"]:
            label = KINDS[first["kind"]]["fields"][f][0]
            parts.append(f"{label} comes from '{analysis['headers'][first['mapping'][f]]}'")
    if parts:
        text += " " + ", ".join(parts[:3]) + "."
    if analysis["ignored"]:
        n = len(analysis["ignored"])
        text += f" {n} column{'s' if n != 1 else ''} ignored."
    return text
