"""Planning endpoints: dashboard, inventory, forecasts, suppliers, purchase orders and the assistant.

Every endpoint needs a signed-in user and works on that user's organization database.
Every query is a fixed statement with ? placeholders for values; SQL text is never built from pieces.
"""

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ..database import get_conn, row, rows
from ..planning import adjustments, assistant, assistant_ai, cache, forecasting, inventory, suppliers
from .dependencies import RowId, current_user, require

router = APIRouter(prefix="/api", dependencies=[Depends(current_user)])
buyers = [Depends(require("admin", "buyer"))]
receivers = [Depends(require("admin", "warehouse", "buyer"))]

PO_STATUSES = ("draft", "ordered", "received", "cancelled")
# Longest periods a forecast chart may ask for: days of sales history before today, and days of forecast after it
MAX_HISTORY_DAYS = 730
MAX_HORIZON_DAYS = 90
# An optional location filter: a row ID in the query string, or nothing for all locations
LocationFilter = Annotated[int | None, Query(ge=1, le=2_147_483_647)]


# ---------------------------------------------------------------- reference data


@router.get("/meta")
def reference_data():
    with get_conn() as c:
        return dict(
            as_of=forecasting.as_of().isoformat(),
            locations=rows(c, "SELECT * FROM locations"),
            categories=[r["category"] for r in rows(c, "SELECT DISTINCT category FROM products")],
        )


@router.get("/products")
def list_products():
    fc = forecasting.forecasts()
    recs = inventory.recommendations()
    with get_conn() as c:
        prods = rows(
            c,
            "SELECT p.*, s.name AS primary_supplier FROM products p "
            "JOIN suppliers s ON s.id=p.primary_supplier_id ORDER BY p.id",
        )
    for p in prods:
        mine = [r for r in recs if r["product_id"] == p["id"]]
        f = fc[p["id"]]
        p.update(
            on_hand=sum(r["on_hand"] for r in mine),
            on_order=sum(r["on_order"] for r in mine),
            forecast_30d=round(f.total(30)),
            last_30d=round(sum(f.history[-30:])),
            wape=round(f.wape, 3),
            model=f.model,
            mae=round(f.metrics.get(f.model, {}).get("mae", 0.0), 2),
            rmse=round(f.metrics.get(f.model, {}).get("rmse", 0.0), 2),
            worst_status=min((r["status"] for r in mine), key=lambda s: inventory.STATUS_ORDER[s]),
        )
    return prods


# ---------------------------------------------------------------- dashboard


@router.get("/dashboard")
def dashboard():
    today = forecasting.as_of()
    recs = inventory.recommendations()
    fc = forecasting.forecasts()
    sups = suppliers.supplier_scores()
    with get_conn() as c:
        prices = {r["id"]: r["price"] for r in rows(c, "SELECT id, price FROM products")}
        weekly = rows(
            c,
            """
            SELECT CAST((julianday(?) - julianday(s.date) - 1) / 7 AS INTEGER) AS weeks_ago,
                   SUM(s.qty * p.price) AS revenue, SUM(s.qty) AS units
            FROM sales s JOIN products p ON p.id=s.product_id
            WHERE s.date >= date(?, '-182 days') GROUP BY weeks_ago""",
            (today.isoformat(), today.isoformat()),
        )
        open_pos = rows(
            c,
            """
            SELECT po.id, po.expected_date, SUM(l.qty * l.unit_cost) AS value
            FROM purchase_orders po JOIN po_lines l ON l.po_id=po.id
            WHERE po.status='ordered' GROUP BY po.id""",
        )

    series = []
    for w in sorted(weekly, key=lambda r: -r["weeks_ago"]):
        start = today - timedelta(days=7 * (w["weeks_ago"] + 1))
        series.append(dict(week=start.isoformat(), actual=round(w["revenue"]), forecast=None))
    for i in range(8):
        seg = slice(i * 7, i * 7 + 7)
        rev = sum(sum(f.mean[seg]) * prices[pid] for pid, f in fc.items())
        series.append(dict(week=(today + timedelta(days=7 * i)).isoformat(), actual=None, forecast=round(rev)))

    counts: dict[str, int] = {}
    for r in recs:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    alerts = sorted(
        (r for r in recs if r["status"] in ("stockout", "critical", "reorder")),
        key=lambda r: (inventory.STATUS_ORDER[r["status"]], r["days_of_cover"] or 0),
    )
    on_time = [s["on_time_rate"] for s in sups.values() if s["on_time_rate"] is not None]
    return dict(
        as_of=today.isoformat(),
        kpis=dict(
            inventory_value=round(sum(r["inventory_value"] for r in recs)),
            revenue_last_30=round(sum(sum(f.history[-30:]) * prices[p] for p, f in fc.items())),
            revenue_next_30=round(sum(f.total(30) * prices[p] for p, f in fc.items())),
            stockouts=counts.get("stockout", 0),
            at_risk=counts.get("critical", 0) + counts.get("reorder", 0),
            overstock=counts.get("overstock", 0),
            open_po_value=round(sum(p["value"] for p in open_pos)),
            open_pos=len(open_pos),
            overdue_pos=sum(1 for p in open_pos if p["expected_date"] < today.isoformat()),
            supplier_on_time=round(sum(on_time) / len(on_time), 3) if on_time else None,
            suggested_order_value=round(sum(p["total"] for p in inventory.suggested_pos())),
        ),
        status_counts=counts,
        revenue_series=series,
        alerts=alerts[:10],
    )


# ---------------------------------------------------------------- inventory & forecasts


@router.get("/inventory")
def inventory_status(status: Annotated[str | None, Query(max_length=100)] = None, location_id: LocationFilter = None):
    recs = inventory.recommendations()
    if status:
        wanted = set(status.split(","))
        recs = [r for r in recs if r["status"] in wanted]
    if location_id:
        recs = [r for r in recs if r["location_id"] == location_id]
    return sorted(recs, key=lambda r: (inventory.STATUS_ORDER[r["status"]], r["days_of_cover"] or 0))


# Daily units sold of one product since a date, for one location or (when :location_id is NULL) for all
SALES_HISTORY_SQL = """
    SELECT date, SUM(qty) AS qty FROM sales
    WHERE product_id = :product_id AND date >= :since AND (:location_id IS NULL OR location_id = :location_id)
    GROUP BY date"""


@router.get("/forecast/{product_id}")
def product_forecast(
    product_id: RowId,
    location_id: LocationFilter = None,
    history_days: Annotated[int, Query(ge=1, le=MAX_HISTORY_DAYS)] = 120,
    horizon: Annotated[int, Query(ge=1, le=MAX_HORIZON_DAYS)] = 60,
):
    # FastAPI already refuses longer periods in a request. Capping them here as well keeps the loops below short
    # however this function is called.
    history_days = min(history_days, MAX_HISTORY_DAYS)
    horizon = min(horizon, MAX_HORIZON_DAYS)
    fc = forecasting.forecasts().get(product_id)
    if not fc:
        raise HTTPException(404, "Product not found")
    share = 1.0
    if location_id:
        share = forecasting.location_shares().get((product_id, location_id))
        if share is None:
            raise HTTPException(404, "Location not found")
    today = forecasting.as_of()
    with get_conn() as c:
        product = row(c, "SELECT * FROM products WHERE id=?", (product_id,))
        hist_rows = rows(
            c,
            SALES_HISTORY_SQL,
            dict(
                product_id=product_id, location_id=location_id, since=(today - timedelta(days=history_days)).isoformat()
            ),
        )
    hist = {r["date"]: r["qty"] for r in hist_rows}
    mult, notes = adjustments.demand_multipliers(
        product_id, product["category"], location_id, min(horizon, len(fc.mean))
    )
    points = [
        dict(date=(today - timedelta(days=i)).isoformat(), actual=hist.get((today - timedelta(days=i)).isoformat(), 0))
        for i in range(history_days, 0, -1)
    ]
    for i in range(min(horizon, len(fc.mean))):
        points.append(
            dict(
                date=(today + timedelta(days=i)).isoformat(),
                forecast=round(fc.mean[i] * share, 2),
                lower=round(fc.lower[i] * share, 2),
                upper=round(fc.upper[i] * share, 2),
                **({"adjusted": round(fc.mean[i] * share * mult[i], 2)} if notes else {}),
            )
        )
    return dict(
        product=product,
        location_id=location_id,
        points=points,
        params=fc.params,
        wape=fc.wape,
        naive_wape=fc.naive_wape,
        model=fc.model,
        metrics=fc.metrics,
        adjustments=notes,
        adjusted_next_30=round(sum(m * x for m, x in zip(mult[:30], fc.mean[:30], strict=False)) * share)
        if notes
        else None,
        next_30=round(fc.total(30) * share),
        last_30=round(sum(fc.history[-30:]) * share),
        suppliers=suppliers.supplier_options(product_id),
    )


# ---------------------------------------------------------------- suppliers


@router.get("/suppliers")
def list_suppliers():
    return sorted(suppliers.supplier_scores().values(), key=lambda s: -s["score"])


@router.get("/suppliers/{supplier_id}")
def supplier_detail(supplier_id: RowId):
    s = suppliers.supplier_scores().get(supplier_id)
    if not s:
        raise HTTPException(404, "Supplier not found")
    with get_conn() as c:
        prods = rows(
            c,
            "SELECT p.id, p.sku, p.name, p.category, sp.unit_cost FROM supplier_products sp "
            "JOIN products p ON p.id=sp.product_id WHERE sp.supplier_id=? ORDER BY p.name",
            (supplier_id,),
        )
        history = rows(
            c,
            "SELECT id, status, ordered_date, expected_date, received_date FROM purchase_orders "
            "WHERE supplier_id=? ORDER BY ordered_date DESC",
            (supplier_id,),
        )
    return dict(**s, products=prods, orders_history=history)


# ---------------------------------------------------------------- purchase orders

# Purchase orders with their supplier, destination, total value and number of lines.
# One order when :po_id is given, otherwise all of them, newest first.
PURCHASE_ORDERS_SQL = """
    SELECT po.*, s.name AS supplier, l.name AS location,
           (SELECT COALESCE(SUM(qty * unit_cost), 0) FROM po_lines WHERE po_id=po.id) AS value,
           (SELECT COUNT(*) FROM po_lines WHERE po_id=po.id) AS line_count
    FROM purchase_orders po JOIN suppliers s ON s.id=po.supplier_id JOIN locations l ON l.id=po.location_id
    WHERE :po_id IS NULL OR po.id = :po_id
    ORDER BY po.id DESC"""


@router.get("/purchase-orders")
def list_pos(status: Annotated[str | None, Query(max_length=100)] = None):
    """All purchase orders, or only those in the comma-separated `status` list (for example "draft,ordered")."""
    with get_conn() as c:
        orders = rows(c, PURCHASE_ORDERS_SQL, {"po_id": None})
    if status:
        wanted = set(status.split(",")) & set(PO_STATUSES)
        orders = [order for order in orders if order["status"] in wanted]
    return orders


@router.get("/purchase-orders/suggested")
def suggested():
    return inventory.suggested_pos()


@router.get("/purchase-orders/{po_id}")
def get_po(po_id: RowId):
    with get_conn() as c:
        po = row(c, PURCHASE_ORDERS_SQL, {"po_id": po_id})
        if not po:
            raise HTTPException(404, "PO not found")
        po["lines"] = rows(
            c,
            "SELECT l.*, p.sku, p.name FROM po_lines l JOIN products p ON p.id=l.product_id WHERE l.po_id=?",
            (po_id,),
        )
    return po


class SuggestionKeys(BaseModel):
    keys: list[Annotated[str, Field(max_length=40)]] = Field(max_length=500)


@router.post("/purchase-orders/from-suggestions", dependencies=buyers)
def create_from_suggestions(body: SuggestionKeys):
    today = forecasting.as_of().isoformat()
    wanted = {s["key"]: s for s in inventory.suggested_pos() if s["key"] in body.keys}
    if not wanted:
        raise HTTPException(400, "No matching suggestions (they may already have been created)")
    created = []
    with get_conn() as c:
        for s in wanted.values():
            cur = c.execute(
                "INSERT INTO purchase_orders (supplier_id, location_id, status, created_date, note) VALUES (?,?,?,?,?)",
                (s["supplier_id"], s["location_id"], "draft", today, "Created from reorder recommendation"),
            )
            for line in s["lines"]:
                c.execute(
                    "INSERT INTO po_lines (po_id, product_id, qty, unit_cost) VALUES (?,?,?,?)",
                    (cur.lastrowid, line["product_id"], line["qty"], line["unit_cost"]),
                )
            created.append(cur.lastrowid)
    cache.invalidate()
    return dict(created=created)


def _locked_po(c, po_id: int, allowed_from: set[str]) -> dict:
    """The purchase order, read inside a write transaction so two requests can't change it at the same
    moment (for example receiving the same order twice and adding its stock twice)."""
    c.execute("BEGIN IMMEDIATE")
    po = row(c, "SELECT * FROM purchase_orders WHERE id=?", (po_id,))
    if not po:
        raise HTTPException(404, "PO not found")
    if po["status"] not in allowed_from:
        raise HTTPException(409, f"PO is {po['status']}")
    return po


@router.post("/purchase-orders/{po_id}/place", dependencies=buyers)
def place_po(po_id: RowId):
    today = forecasting.as_of()
    with get_conn() as c:
        _locked_po(c, po_id, {"draft"})
        lead = row(
            c,
            "SELECT s.quoted_lead_days FROM purchase_orders po JOIN suppliers s ON s.id=po.supplier_id WHERE po.id=?",
            (po_id,),
        )["quoted_lead_days"]
        c.execute(
            "UPDATE purchase_orders SET status='ordered', ordered_date=?, expected_date=? WHERE id=?",
            (today.isoformat(), (today + timedelta(days=lead)).isoformat(), po_id),
        )
    cache.invalidate()
    return get_po(po_id)


@router.post("/purchase-orders/{po_id}/receive", dependencies=receivers)
def receive_po(po_id: RowId):
    received_on = forecasting.as_of().isoformat()
    with get_conn() as c:
        po = _locked_po(c, po_id, {"ordered"})
        for line in rows(c, "SELECT * FROM po_lines WHERE po_id=?", (po_id,)):
            c.execute("UPDATE po_lines SET received_qty=?, defect_qty=0 WHERE id=?", (line["qty"], line["id"]))
            c.execute(
                "UPDATE inventory SET on_hand = on_hand + ? WHERE product_id=? AND location_id=?",
                (line["qty"], line["product_id"], po["location_id"]),
            )
        c.execute("UPDATE purchase_orders SET status='received', received_date=? WHERE id=?", (received_on, po_id))
    cache.invalidate()
    return get_po(po_id)


@router.post("/purchase-orders/{po_id}/cancel", dependencies=buyers)
def cancel_po(po_id: RowId):
    with get_conn() as c:
        _locked_po(c, po_id, {"draft", "ordered"})
        c.execute("UPDATE purchase_orders SET status='cancelled' WHERE id=?", (po_id,))
    cache.invalidate()
    return get_po(po_id)


# ---------------------------------------------------------------- assistant


class ChatTurn(BaseModel):
    role: str = Field(max_length=10)
    text: str = Field(max_length=4000)


class ChatMessage(BaseModel):
    message: str = Field(max_length=assistant.MAX_QUESTION_LENGTH)
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)
    lang: str = Field(default="en", pattern="^(en|ru|es)$")  # the interface language, for AI answers


@router.get("/assistant/status")
def assistant_status(user: dict = Depends(current_user)):
    """Whether questions are answered by the AI model, and whether this person could turn it on."""
    return {
        "ai": assistant_ai.enabled_for(user),
        "available": assistant_ai.available(),
        "can_enable": user["role"] == "admin" and not user["is_demo"],
    }


@router.post("/assistant")
def ask_assistant(body: ChatMessage, user: dict = Depends(current_user)):
    """Any question about the organization's data. The AI model answers when it is turned on and reachable;
    otherwise, and for a greeting, the built-in rules do."""
    greeting = assistant.is_greeting(body.message)
    if not greeting and assistant_ai.enabled_for(user):
        reply = assistant_ai.answer(user["org_id"], body.message, [t.model_dump() for t in body.history], body.lang)
        if reply:
            return reply
    return {**assistant.answer(body.message), "source": "rules"}
