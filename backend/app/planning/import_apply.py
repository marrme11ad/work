"""Working out the changes, part 2: add and update, with a report of exactly what happened.

Add-and-update rules (nothing is ever deleted):

    Locations, suppliers   matched by name              details updated
    Products               matched by SKU               details updated
    Supplier costs         matched by supplier + SKU    cost updated
    Stock                  matched by SKU + location    on-hand replaced by the file's count
    Sales                  matched by day + SKU + loc.  that day's quantity replaced
    Purchase orders        matched by PO reference      updated (lines matched by SKU, new lines added)

Anything without a match is added. A SKU, location or supplier that is mentioned but doesn't exist yet is
created, and the report lists it. Products created this way have placeholders (no price, no supplier, no
cost) and are listed as incomplete. Purchase orders, signals and adjustments made in the app are left alone.

apply_plan changes whatever database it is given in one transaction. The "demo" runs it on a copy of the
organization's data; accepting runs the same function on the real data, so the result is the same.
"""

import sqlite3
from datetime import date, timedelta
from pathlib import Path

PLACEHOLDER_SUPPLIER = "Unassigned supplier (to complete)"
DEFAULT_LEAD_DAYS = 14
MAIN_LOCATION = "Main location"
MAX_EXAMPLES_CHANGED = 5
MAX_EXAMPLES_NEW = 3
MAX_LISTED = 200  # created items listed in the report; the counts are complete
MAX_EXTRA_SKIPPED = 20_000
DOT = " \N{MIDDLE DOT} "  # joins the parts of a row's name in the report: "2026-11-01 . ABC-100 . East DC"


SALES_OUTCOMES = (
    "SELECT use, what, COUNT(*) FROM (SELECT i.use AS use, CASE WHEN s.qty IS NULL THEN CASE WHEN i.qty=0 THEN 'unchanged' "
    "ELSE 'new' END WHEN s.qty=i.qty THEN 'unchanged' ELSE 'changed' END AS what "
    "FROM incoming i LEFT JOIN main.sales s ON s.date=i.date AND s.product_id=i.product_id AND s.location_id=i.location_id) "
    "GROUP BY use, what"
)
SALES_EXAMPLES_NEW = (
    "SELECT i.date, p.sku, l.name, i.qty, s.qty FROM incoming i JOIN products p ON p.id=i.product_id "
    "JOIN locations l ON l.id=i.location_id LEFT JOIN main.sales s ON s.date=i.date AND s.product_id=i.product_id "
    "AND s.location_id=i.location_id WHERE i.use=? AND s.qty IS NULL AND i.qty>0 ORDER BY i.date DESC LIMIT ?"
)
SALES_EXAMPLES_CHANGED = (
    "SELECT i.date, p.sku, l.name, i.qty, s.qty FROM incoming i JOIN products p ON p.id=i.product_id "
    "JOIN locations l ON l.id=i.location_id LEFT JOIN main.sales s ON s.date=i.date AND s.product_id=i.product_id "
    "AND s.location_id=i.location_id WHERE i.use=? AND s.qty IS NOT NULL AND s.qty!=i.qty ORDER BY i.date DESC LIMIT ?"
)


class Applier:
    def __init__(self, conn: sqlite3.Connection, plan: dict, uses: list[dict]):
        self.c, self.plan, self.uses = conn, plan, uses
        self.stats = {
            u["index"]: {"new": 0, "changed": 0, "unchanged": 0, "ex_new": [], "ex_changed": [], "extra": [], "skipped": 0, "reasons": {}}
            for u in uses
        }  # fmt: skip
        self.created = {"locations": [], "suppliers": [], "products": {}}
        self.new_products: set[int] = set()
        self.touched_products: set[int] = set()
        self.locations = {
            r[1].lower(): dict(id=r[0], name=r[1], type=r[2], city=r[3])
            for r in conn.execute("SELECT id, name, type, city FROM locations")
        }
        self.suppliers = {
            r[1].lower(): dict(id=r[0], name=r[1], country=r[2], contact_email=r[3], quoted_lead_days=r[4], min_order_value=r[5])
            for r in conn.execute("SELECT id, name, country, contact_email, quoted_lead_days, min_order_value FROM suppliers")
        }  # fmt: skip
        self.products = {
            r[1].lower(): dict(id=r[0], sku=r[1], name=r[2], category=r[3], price=r[4], case_pack=r[5], primary_supplier_id=r[6])
            for r in conn.execute("SELECT id, sku, name, category, price, case_pack, primary_supplier_id FROM products")
        }  # fmt: skip
        self.supplier_names = {s["id"]: s["name"] for s in self.suppliers.values()}
        self.supplier_lead = {s["id"]: s["quoted_lead_days"] for s in self.suppliers.values()}
        self.product_by_id = {p["id"]: p for p in self.products.values()}
        self.location_names = {loc["id"]: loc["name"] for loc in self.locations.values()}
        self.costs = {
            (r[0], r[1]): r[2] for r in conn.execute("SELECT supplier_id, product_id, unit_cost FROM supplier_products")
        }

    # ------------------------------------------------------------ bookkeeping

    def outcome(self, use: int, what: str, key: str, before: dict | None = None, after: dict | None = None) -> None:
        s = self.stats[use]
        s[what] += 1
        if what == "new" and len(s["ex_new"]) < MAX_EXAMPLES_NEW:
            s["ex_new"].append({"key": key, "after": after or {}})
        elif what == "changed" and len(s["ex_changed"]) < MAX_EXAMPLES_CHANGED:
            s["ex_changed"].append({"key": key, "before": before or {}, "after": after or {}})

    def skip(self, use: int, row: int, reason: str, cells: list) -> None:
        s = self.stats[use]
        s["skipped"] += 1
        s["reasons"][reason] = s["reasons"].get(reason, 0) + 1
        if len(s["extra"]) < MAX_EXTRA_SKIPPED:
            s["extra"].append([row, reason, *[str(x) for x in cells]])

    # ------------------------------------------------------------ things that may have to be created

    def ensure_location(self, name: str) -> int:
        if existing := self.locations.get(name.lower()):
            return existing["id"]
        cur = self.c.execute("INSERT INTO locations (name, type, city) VALUES (?,?,?)", (name, "warehouse", ""))
        self.locations[name.lower()] = dict(id=cur.lastrowid, name=name, type="warehouse", city="")
        self.location_names[cur.lastrowid] = name
        self.created["locations"].append(name)
        return cur.lastrowid

    def default_location(self) -> int | None:
        """Where a row with no location goes: the one location, or a new "Main location" if there is none."""
        if len(self.locations) == 1:
            return next(iter(self.locations.values()))["id"]
        if not self.locations:
            return self.ensure_location(MAIN_LOCATION)
        return None

    def _new_supplier(self, name: str, lead_days: int = DEFAULT_LEAD_DAYS) -> int:
        cur = self.c.execute(
            "INSERT INTO suppliers (name, country, contact_email, quoted_lead_days, min_order_value) VALUES (?,?,?,?,?)",
            (name, "", "", lead_days, 0),
        )
        self.suppliers[name.lower()] = dict(id=cur.lastrowid, name=name, country="", contact_email="", quoted_lead_days=lead_days, min_order_value=0.0)  # fmt: skip
        self.supplier_names[cur.lastrowid] = name
        self.supplier_lead[cur.lastrowid] = lead_days
        return cur.lastrowid

    def ensure_supplier(self, name: str) -> int:
        if existing := self.suppliers.get(name.lower()):
            return existing["id"]
        self.created["suppliers"].append(name)
        return self._new_supplier(name)

    def placeholder_supplier(self) -> int:
        if existing := self.suppliers.get(PLACEHOLDER_SUPPLIER.lower()):
            return existing["id"]
        return self._new_supplier(PLACEHOLDER_SUPPLIER)

    def _insert_product(
        self, sku: str, name: str, category: str, price: float, case_pack: int, supplier_id: int
    ) -> dict:
        cur = self.c.execute(
            "INSERT INTO products (sku, name, category, price, case_pack, primary_supplier_id) VALUES (?,?,?,?,?,?)",
            (sku, name, category, price, case_pack, supplier_id),
        )
        product = dict(id=cur.lastrowid, sku=sku, name=name, category=category, price=price, case_pack=case_pack, primary_supplier_id=supplier_id)  # fmt: skip
        self.products[sku.lower()] = product
        self.product_by_id[cur.lastrowid] = product
        self.new_products.add(cur.lastrowid)
        self.touched_products.add(cur.lastrowid)
        return product

    def ensure_product(self, sku: str) -> int:
        if existing := self.products.get(sku.lower()):
            return existing["id"]
        return self._insert_product(sku, sku, "Uncategorized", 0.0, 1, self.placeholder_supplier())["id"]

    # ------------------------------------------------------------ the kinds, in dependency order

    def locations_(self) -> None:
        for r in self.plan["locations"]:
            ex = self.locations.get(r["name"].lower())
            if ex is None:
                values = {"type": r.get("type", "warehouse"), "city": r.get("city", "")}
                cur = self.c.execute(
                    "INSERT INTO locations (name, type, city) VALUES (?,?,?)",
                    (r["name"], values["type"], values["city"]),
                )
                self.locations[r["name"].lower()] = dict(id=cur.lastrowid, name=r["name"], **values)
                self.location_names[cur.lastrowid] = r["name"]
                self.outcome(r["use"], "new", r["name"], after=values)
                continue
            diff = {f: r[f] for f in ("type", "city") if f in r and r[f] != ex[f]}
            if diff:
                self.c.execute(
                    "UPDATE locations SET type=?, city=? WHERE id=?",
                    (diff.get("type", ex["type"]), diff.get("city", ex["city"]), ex["id"]),
                )
                self.outcome(r["use"], "changed", ex["name"], {f: ex[f] for f in diff}, diff)
                ex.update(diff)
            else:
                self.outcome(r["use"], "unchanged", ex["name"])

    def suppliers_(self) -> None:
        fields = ("country", "contact_email", "quoted_lead_days", "min_order_value")
        for r in self.plan["suppliers"]:
            ex = self.suppliers.get(r["name"].lower())
            if ex is None:
                sid = self._new_supplier(r["name"], r.get("quoted_lead_days", DEFAULT_LEAD_DAYS))
                ex = self.suppliers[r["name"].lower()]
                given = {f: r[f] for f in ("country", "contact_email", "min_order_value") if f in r}
                if given:
                    self.c.execute(
                        "UPDATE suppliers SET country=?, contact_email=?, min_order_value=? WHERE id=?",
                        (r.get("country", ""), r.get("contact_email", ""), r.get("min_order_value", 0), sid),
                    )
                    ex.update(given)
                self.outcome(r["use"], "new", r["name"], after={f: ex[f] for f in fields if f in r})
                continue
            diff = {f: r[f] for f in fields if f in r and r[f] != ex[f]}
            if diff:
                merged = {**ex, **diff}
                self.c.execute(
                    "UPDATE suppliers SET country=?, contact_email=?, quoted_lead_days=?, min_order_value=? WHERE id=?",
                    (
                        merged["country"],
                        merged["contact_email"],
                        merged["quoted_lead_days"],
                        merged["min_order_value"],
                        ex["id"],
                    ),
                )
                self.outcome(r["use"], "changed", ex["name"], {f: ex[f] for f in diff}, diff)
                ex.update(diff)
            else:
                self.outcome(r["use"], "unchanged", ex["name"])

    def products_(self) -> None:
        for r in self.plan["products"]:
            supplier_id = self.ensure_supplier(r["supplier"]) if r.get("supplier") else None
            ex = self.products.get(r["sku"].lower())
            if ex is None:
                product = self._insert_product(r["sku"], r.get("name", r["sku"]), r.get("category", "Uncategorized"), r.get("price", 0.0), r.get("case_pack", 1), supplier_id or self.placeholder_supplier())  # fmt: skip
                self.outcome(
                    r["use"],
                    "new",
                    r["sku"],
                    after={f: r[f] for f in ("name", "category", "price", "case_pack", "supplier") if f in r},
                )
                self.created["products"][r["sku"]] = {"name": product["name"], "referenced": False}
                continue
            diff = {f: r[f] for f in ("name", "category", "price", "case_pack") if f in r and r[f] != ex[f]}
            if supplier_id and supplier_id != ex["primary_supplier_id"]:
                diff["primary_supplier_id"] = supplier_id
            if diff:
                merged = {**ex, **diff}
                self.c.execute(
                    "UPDATE products SET name=?, category=?, price=?, case_pack=?, primary_supplier_id=? WHERE id=?",
                    (
                        merged["name"],
                        merged["category"],
                        merged["price"],
                        merged["case_pack"],
                        merged["primary_supplier_id"],
                        ex["id"],
                    ),
                )
                shown_before = {
                    ("supplier" if f == "primary_supplier_id" else f): (
                        self.supplier_names.get(ex[f]) if f == "primary_supplier_id" else ex[f]
                    )
                    for f in diff
                }
                shown_after = {
                    ("supplier" if f == "primary_supplier_id" else f): (
                        r["supplier"] if f == "primary_supplier_id" else diff[f]
                    )
                    for f in diff
                }
                self.outcome(r["use"], "changed", ex["sku"], shown_before, shown_after)
                ex.update(diff)
                self.touched_products.add(ex["id"])
            else:
                self.outcome(r["use"], "unchanged", ex["sku"])

    def supplier_costs_(self) -> None:
        for r in self.plan["supplier_costs"]:
            sid, pid = self.ensure_supplier(r["supplier"]), self.ensure_product(r["sku"])
            before = self.costs.get((sid, pid))
            key = f"{r['supplier']}{DOT}{r['sku']}"
            if before is None:
                self.c.execute(
                    "INSERT INTO supplier_products (supplier_id, product_id, unit_cost) VALUES (?,?,?)",
                    (sid, pid, r["unit_cost"]),
                )
                self.outcome(r["use"], "new", key, after={"unit_cost": r["unit_cost"]})
            elif abs(before - r["unit_cost"]) > 1e-9:
                self.c.execute(
                    "UPDATE supplier_products SET unit_cost=? WHERE supplier_id=? AND product_id=?",
                    (r["unit_cost"], sid, pid),
                )
                self.outcome(r["use"], "changed", key, {"unit_cost": before}, {"unit_cost": r["unit_cost"]})
            else:
                self.outcome(r["use"], "unchanged", key)
            self.costs[(sid, pid)] = r["unit_cost"]

    def _location_for(self, r: dict) -> int | None:
        if r.get("location"):
            return self.ensure_location(r["location"])
        return self.default_location()

    def inventory_(self) -> None:
        for r in self.plan["inventory"]:
            lid = self._location_for(r)
            if lid is None:
                self.skip(
                    r["use"],
                    r["row"],
                    "Location is empty and there is more than one location",
                    [r["sku"], r["on_hand"]],
                )
                continue
            pid = self.ensure_product(r["sku"])
            key = f"{r['sku']}{DOT}{self.location_names[lid]}"
            ex = self.c.execute(
                "SELECT on_hand FROM inventory WHERE product_id=? AND location_id=?", (pid, lid)
            ).fetchone()
            if ex is None:
                self.c.execute(
                    "INSERT INTO inventory (product_id, location_id, on_hand) VALUES (?,?,?)", (pid, lid, r["on_hand"])
                )
                self.outcome(r["use"], "new", key, after={"on_hand": r["on_hand"]})
            elif ex[0] != r["on_hand"]:
                self.c.execute(
                    "UPDATE inventory SET on_hand=? WHERE product_id=? AND location_id=?", (r["on_hand"], pid, lid)
                )
                self.outcome(r["use"], "changed", key, {"on_hand": ex[0]}, {"on_hand": r["on_hand"]})
            else:
                self.outcome(r["use"], "unchanged", key)

    def sales_(self, sales_path: Path) -> None:
        c = self.c
        if not sales_path.exists():
            return
        c.execute("CREATE TEMP TABLE skumap (sku_l TEXT PRIMARY KEY, pid INTEGER)")
        c.execute("CREATE TEMP TABLE locmap (loc_l TEXT PRIMARY KEY, lid INTEGER)")
        c.execute("CREATE TEMP TABLE incoming (date TEXT, product_id INTEGER, location_id INTEGER, qty INTEGER, use INTEGER, row INTEGER, PRIMARY KEY (date, product_id, location_id))")  # fmt: skip
        c.executemany("INSERT INTO skumap VALUES (?,?)", [(sku_l, self.ensure_product(sku)) for sku_l, sku in c.execute("SELECT sku_l, MIN(sku) FROM stg.sales_agg GROUP BY sku_l").fetchall()])  # fmt: skip
        c.executemany("INSERT INTO locmap VALUES (?,?)", [(loc_l, self.ensure_location(loc)) for loc_l, loc in c.execute("SELECT loc_l, MIN(loc) FROM stg.sales_agg WHERE loc_l IS NOT NULL GROUP BY loc_l").fetchall()])  # fmt: skip
        default = None
        if c.execute("SELECT 1 FROM stg.sales_agg WHERE loc_l IS NULL LIMIT 1").fetchone():
            default = self.default_location()
            if default is None:
                for use, row, sku in c.execute(
                    "SELECT use, row, sku FROM stg.sales_agg WHERE loc_l IS NULL"
                ).fetchall():
                    self.skip(use, row, "Location is empty and there is more than one location", [sku])
        c.execute(
            "INSERT OR REPLACE INTO incoming SELECT a.date, sm.pid, COALESCE(lm.lid, ?), a.qty, a.use, a.row "
            "FROM stg.sales_agg a JOIN skumap sm ON sm.sku_l=a.sku_l LEFT JOIN locmap lm ON lm.loc_l=a.loc_l "
            "WHERE COALESCE(lm.lid, ?) IS NOT NULL ORDER BY a.use",
            (default, default),
        )
        for use, what, n in c.execute(SALES_OUTCOMES).fetchall():
            self.stats[use][what] += n
        for use in self.stats:
            for day, sku, loc, new_qty, _old in c.execute(SALES_EXAMPLES_NEW, (use, MAX_EXAMPLES_NEW)).fetchall():
                self.stats[use]["ex_new"].append({"key": f"{day}{DOT}{sku}{DOT}{loc}", "after": {"qty": new_qty}})
            for day, sku, loc, new_qty, old_qty in c.execute(
                SALES_EXAMPLES_CHANGED, (use, MAX_EXAMPLES_CHANGED)
            ).fetchall():
                self.stats[use]["ex_changed"].append(
                    {"key": f"{day}{DOT}{sku}{DOT}{loc}", "before": {"qty": old_qty}, "after": {"qty": new_qty}}
                )
        c.execute(
            "INSERT INTO main.sales (date, product_id, location_id, qty) SELECT i.date, i.product_id, i.location_id, i.qty "
            "FROM incoming i WHERE (i.qty > 0 OR EXISTS (SELECT 1 FROM main.sales s WHERE s.date=i.date AND "
            "s.product_id=i.product_id AND s.location_id=i.location_id)) "
            "ON CONFLICT (date, product_id, location_id) DO UPDATE SET qty=excluded.qty WHERE main.sales.qty != excluded.qty"
        )

    def purchase_orders_(self) -> None:
        c = self.c
        by_ref = {
            r[0].lower(): r[1]
            for r in c.execute("SELECT external_ref, id FROM purchase_orders WHERE external_ref IS NOT NULL")
        }
        for r in self.plan["purchase_orders"]:
            use, row = r["use"], r["row"]
            lid = self._location_for(r)
            if lid is None:
                self.skip(use, row, "Deliver to is empty and there is more than one location", [r["po_ref"]])
                continue
            pids = [self.ensure_product(line["sku"]) for line in r["lines"]]
            supplier_id = (
                self.ensure_supplier(r["supplier"])
                if r.get("supplier")
                else self.product_by_id[pids[0]]["primary_supplier_id"]
            )
            lead = self.supplier_lead.get(supplier_id, DEFAULT_LEAD_DAYS)
            ordered = r.get("ordered_date") or r.get("received_date") or r.get("expected_date")
            expected = r.get("expected_date") or (date.fromisoformat(ordered) + timedelta(days=lead)).isoformat()
            header = dict(supplier_id=supplier_id, location_id=lid, status=r["status"], ordered_date=ordered, expected_date=expected, received_date=r.get("received_date"))  # fmt: skip
            existing_id = by_ref.get(r["po_ref"].lower())
            if existing_id is None:
                cur = c.execute("INSERT INTO purchase_orders (supplier_id, location_id, status, created_date, ordered_date, expected_date, received_date, external_ref) VALUES (?,?,?,?,?,?,?,?)", (supplier_id, lid, r["status"], ordered, ordered, expected, header["received_date"], r["po_ref"]))  # fmt: skip
                by_ref[r["po_ref"].lower()] = cur.lastrowid
                for line, pid in zip(r["lines"], pids, strict=True):
                    self._insert_line(cur.lastrowid, line, pid, r["status"], supplier_id)
                self.outcome(
                    use,
                    "new",
                    r["po_ref"],
                    after={"status": r["status"], "lines": len(r["lines"]), "expected": expected},
                )
                continue
            old = dict(zip(header, c.execute("SELECT supplier_id, location_id, status, ordered_date, expected_date, received_date FROM purchase_orders WHERE id=?", (existing_id,)).fetchone(), strict=True))  # fmt: skip
            given = {k: header[k] for k in header if k in ("status",) or (k == "supplier_id" and r.get("supplier")) or (k == "location_id" and r.get("location")) or (k in r and r[k])}  # fmt: skip
            new = {**old, **given}
            before_after = {k: (old[k], new[k]) for k in header if old[k] != new[k]}
            line_changes = 0
            for line, pid in zip(r["lines"], pids, strict=True):
                line_changes += self._update_line(existing_id, line, pid, new["status"], supplier_id)
            if before_after:
                c.execute("UPDATE purchase_orders SET supplier_id=?, location_id=?, status=?, ordered_date=?, expected_date=?, received_date=? WHERE id=?", (*[new[k] for k in header], existing_id))  # fmt: skip
            if before_after or line_changes:
                names = {"supplier_id": "supplier", "location_id": "deliver to"}

                def show(field, value):  # a supplier or location by its name, not its ID
                    if field == "supplier_id":
                        return self.supplier_names.get(value)
                    return self.location_names.get(value) if field == "location_id" else value

                before = {names.get(k, k): show(k, b) for k, (b, _a) in before_after.items()}
                after = {names.get(k, k): show(k, a) for k, (_b, a) in before_after.items()}
                if line_changes:
                    after["lines changed"] = line_changes
                self.outcome(use, "changed", r["po_ref"], before, after)
            else:
                self.outcome(use, "unchanged", r["po_ref"])

    def _line_values(self, line: dict, pid: int, status: str, supplier_id: int) -> tuple:
        cost = line.get("unit_cost")
        if cost is None:
            cost = self.costs.get((supplier_id, pid), 0.0)
        received = line.get("received_qty", line["qty"] if status == "received" else None)
        defects = line.get("defect_qty", 0 if status == "received" else None)
        return line["qty"], cost, received, defects

    def _insert_line(self, po_id: int, line: dict, pid: int, status: str, supplier_id: int) -> None:
        self.c.execute("INSERT INTO po_lines (po_id, product_id, qty, unit_cost, received_qty, defect_qty) VALUES (?,?,?,?,?,?)", (po_id, pid, *self._line_values(line, pid, status, supplier_id)))  # fmt: skip

    def _update_line(self, po_id: int, line: dict, pid: int, status: str, supplier_id: int) -> int:
        ex = self.c.execute("SELECT id, qty, unit_cost, received_qty, defect_qty FROM po_lines WHERE po_id=? AND product_id=? ORDER BY id LIMIT 1", (po_id, pid)).fetchone()  # fmt: skip
        if ex is None:
            self._insert_line(po_id, line, pid, status, supplier_id)
            return 1
        qty, cost, received, defects = ex[1], ex[2], ex[3], ex[4]
        new = (
            line["qty"],
            line.get("unit_cost", cost),
            line.get("received_qty", received),
            line.get("defect_qty", defects),
        )
        if new == (qty, cost, received, defects):
            return 0
        self.c.execute("UPDATE po_lines SET qty=?, unit_cost=?, received_qty=?, defect_qty=? WHERE id=?", (*new, ex[0]))
        return 1

    # ------------------------------------------------------------ afterwards

    def finish(self) -> list[dict]:
        c = self.c
        for pid in self.touched_products:  # a product with no cost at all gets its main supplier with cost 0
            p = self.product_by_id[pid]
            if not c.execute("SELECT 1 FROM supplier_products WHERE product_id=?", (pid,)).fetchone():
                c.execute(
                    "INSERT INTO supplier_products (supplier_id, product_id, unit_cost) VALUES (?,?,0)",
                    (p["primary_supplier_id"], pid),
                )
                self.costs[(p["primary_supplier_id"], pid)] = 0.0
        c.execute("INSERT OR IGNORE INTO inventory (product_id, location_id, on_hand) SELECT p.id, l.id, 0 FROM products p CROSS JOIN locations l")  # fmt: skip
        placeholder = self.suppliers.get(PLACEHOLDER_SUPPLIER.lower())
        incomplete = []
        for pid in sorted(self.new_products):
            p = self.product_by_id[pid]
            missing = []
            if not p["price"]:
                missing.append("price")
            if placeholder and p["primary_supplier_id"] == placeholder["id"]:
                missing.append("supplier")
            if not self.costs.get((p["primary_supplier_id"], pid)):
                missing.append("cost")
            if missing:
                incomplete.append({"sku": p["sku"], "name": p["name"], "missing": missing})
            if p["sku"] not in self.created["products"]:
                self.created["products"][p["sku"]] = {"name": p["name"], "referenced": True}
        return incomplete


def apply_plan(conn: sqlite3.Connection, plan: dict, sales_path: Path, uses: list[dict]) -> dict:
    """Merge the plan into the database in one transaction and return the report. The connection must be in
    autocommit mode (isolation_level=None). On any error nothing is changed."""
    if sales_path.exists():
        conn.execute("ATTACH DATABASE ? AS stg", (str(sales_path),))
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute("SELECT value FROM meta WHERE key='as_of'").fetchone()
            as_before = row[0] if row else None
            a = Applier(conn, plan, uses)
            a.locations_()
            a.suppliers_()
            a.products_()
            a.supplier_costs_()
            a.inventory_()
            a.sales_(sales_path)
            a.purchase_orders_()
            incomplete = a.finish()
            last = conn.execute("SELECT MAX(date) FROM sales").fetchone()[0]
            as_after = as_before
            if last:
                candidate = (date.fromisoformat(last) + timedelta(days=1)).isoformat()
                as_after = max(candidate, as_before) if as_before else candidate
            elif not as_before:
                as_after = date.today().isoformat()
            if as_after and as_after != as_before:
                conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('as_of', ?)", (as_after,))
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
    finally:
        if sales_path.exists():
            conn.execute("DETACH DATABASE stg")
    return _report(a, plan, uses, incomplete, as_before, as_after)


def _report(a: Applier, plan: dict, uses: list[dict], incomplete: list[dict], as_before, as_after) -> dict:
    files = []
    for u in uses:
        s, p = a.stats[u["index"]], plan["stats"].get(str(u["index"]), {})
        reasons = dict(p.get("reasons", {}))
        for reason, n in s["reasons"].items():
            reasons[reason] = reasons.get(reason, 0) + n
        files.append(
            {
                "use": u["index"],
                "label": u["label"],
                "kind": u["kind"],
                "rows": p.get("rows", 0),
                "records": p.get("records", 0),
                "combined": p.get("combined", 0),
                "new": s["new"],
                "changed": s["changed"],
                "unchanged": s["unchanged"],
                "skipped": p.get("skipped", 0) + s["skipped"],
                "reasons": [{"reason": k, "count": n} for k, n in sorted(reasons.items(), key=lambda kv: -kv[1])],
                "examples_changed": s["ex_changed"],
                "examples_new": s["ex_new"],
                "extra_skipped": s["extra"],
            }
        )
    products = [{"sku": sku, **info} for sku, info in a.created["products"].items()]
    return {
        "files": files,
        "created": {
            "locations": a.created["locations"][:MAX_LISTED],
            "locations_count": len(a.created["locations"]),
            "suppliers": a.created["suppliers"][:MAX_LISTED],
            "suppliers_count": len(a.created["suppliers"]),
            "products": products[:MAX_LISTED],
            "products_count": len(products),
        },
        "incomplete": incomplete[:MAX_LISTED],
        "incomplete_count": len(incomplete),
        "as_of": {"before": as_before, "after": as_after},
        "totals": {k: sum(f[k] for f in files) for k in ("new", "changed", "unchanged", "skipped")},
    }
