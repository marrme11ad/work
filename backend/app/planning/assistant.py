"""Rule-based supply chain assistant.

Parses the question into an intent and answers from live planning data. Each answer is
{"answer": str, "table": {"columns": [...], "rows": [[...]]} | None, "suggestions": [...]}.

To plug in an LLM later, keep these handlers as the model's tools and replace `answer()`.
"""

import re
from datetime import date, timedelta
from difflib import SequenceMatcher

from ..database import get_conn, rows
from . import forecasting, inventory, suppliers

MAX_QUESTION_LENGTH = 500  # longer questions are refused: matching product names in them gets slow
MAX_HORIZON_DAYS = 365

SUGGESTIONS = [
    "What will run out in the next 7 days?",
    "What should I order today?",
    "Which suppliers are the most reliable?",
    "Show overdue purchase orders",
    "Forecast for Wireless Earbuds",
    "What's overstocked?",
]


def _horizon(text: str, default: int = 14) -> int:
    """How many days ahead the question is about ("next 2 weeks" -> 14), between 1 and MAX_HORIZON_DAYS."""
    days = default
    if "tomorrow" in text:
        days = 1
    elif m := re.search(r"(\d{1,4})\s*day", text):
        days = int(m.group(1))
    elif m := re.search(r"(\d{1,4})\s*week", text):
        days = 7 * int(m.group(1))
    elif m := re.search(r"(\d{1,4})\s*month", text):
        days = 30 * int(m.group(1))
    elif "week" in text:
        days = 7
    elif "month" in text:
        days = 30
    return max(1, min(MAX_HORIZON_DAYS, days))


def _match_product(text: str) -> dict | None:
    with get_conn() as c:
        products = rows(c, "SELECT * FROM products")
    for p in products:
        if p["sku"].lower() in text:
            return p
    words = re.findall(r"[a-z0-9\-]+", text)
    best, best_score = None, 0.0
    for p in products:
        name = p["name"].lower()
        n = len(name.split())
        for size in {max(1, n - 1), n}:
            for i in range(0, max(1, len(words) - size + 1)):
                score = SequenceMatcher(None, name, " ".join(words[i : i + size])).ratio()
                if score > best_score:
                    best, best_score = p, score
    return best if best_score >= 0.72 else None


def _match_supplier(text: str) -> dict | None:
    for s in suppliers.supplier_scores().values():
        if s["name"].split()[0].lower() in text:
            return s
    return None


def _pct(v):
    return "n/a" if v is None else f"{v:.0%}"


def _money(v):
    return f"${v:,.0f}"


def _reply(answer, table=None, suggestions=None):
    return dict(answer=answer, table=table, suggestions=suggestions or [])


# ---------------------------------------------------------------- handlers


def runout(text):
    h = _horizon(text)
    cutoff = (forecasting.as_of() + timedelta(days=h)).isoformat()
    at_risk = [
        r
        for r in inventory.recommendations()
        if r["projected_stockout"] and r["projected_stockout"] <= cutoff and r["avg_daily_demand"] > 0
    ]
    at_risk.sort(key=lambda r: r["days_of_cover"] or 0)
    if not at_risk:
        return _reply(f"Nothing is projected to run out in the next {h} days.")
    uncovered = [r for r in at_risk if r["on_order"] == 0]
    msg = (
        f"**{len(at_risk)} item-locations** are projected to run out within {h} days. "
        f"{len(uncovered)} have nothing on order."
    )
    table = dict(
        columns=["SKU", "Product", "Location", "On hand", "On order", "Days left", "Runs out", "Status"],
        rows=[
            [
                r["sku"],
                r["name"],
                r["location"],
                r["on_hand"],
                r["on_order"],
                r["days_of_cover"],
                r["projected_stockout"],
                r["status"],
            ]
            for r in at_risk[:25]
        ],
    )
    return _reply(msg, table, ["What should I order today?"])


def reorder(text):
    pos = inventory.suggested_pos()
    if not pos:
        return _reply("Everything is above its reorder point. Nothing needs ordering right now.")
    total = sum(p["total"] for p in pos)
    lines = sum(len(p["lines"]) for p in pos)
    msg = (
        f"I recommend **{len(pos)} purchase orders** covering {lines} lines, for **{_money(total)}** in total. "
        "The most urgent are listed first. You can create them on the Purchase Orders page."
    )
    below = [p for p in pos if p["below_minimum"]]
    if below:
        msg += f" Note: {len(below)} are below the supplier's minimum order value."
    table = dict(
        columns=["Supplier", "Deliver to", "Lines", "Value", "Most urgent"],
        rows=[
            [
                p["supplier"],
                p["location"],
                len(p["lines"]),
                _money(p["total"]),
                min((line["status"] for line in p["lines"]), key=lambda s: inventory.STATUS_ORDER[s]),
            ]
            for p in pos
        ],
    )
    return _reply(msg, table, ["What will run out in the next 7 days?"])


def overstock(text):
    items = sorted(
        (r for r in inventory.recommendations() if r["status"] == "overstock"), key=lambda r: -r["inventory_value"]
    )
    if not items:
        return _reply("No overstocked items right now.")
    value = sum(r["inventory_value"] for r in items)
    msg = (
        f"**{len(items)} item-locations** hold more than {inventory.OVERSTOCK_DAYS} days of stock, tying up "
        f"**{_money(value)}**. Consider transferring stock to locations that are running low, or running promotions."
    )
    table = dict(
        columns=["SKU", "Product", "Location", "On hand", "Days of cover", "Value"],
        rows=[
            [r["sku"], r["name"], r["location"], r["on_hand"], r["days_of_cover"], _money(r["inventory_value"])]
            for r in items[:20]
        ],
    )
    return _reply(msg, table)


def suppliers_rank(text):
    ranked = sorted(suppliers.supplier_scores().values(), key=lambda s: -s["score"])
    if any(w in text for w in ["worst", "risk", "unreliable", "late", "problem", "bad"]):
        ranked = list(reversed(ranked))
        lead = "Suppliers ranked from the **highest risk** down:"
    else:
        lead = "Suppliers ranked by **overall score** (on-time 35%, fill 20%, quality 20%, cost 15%, lead time 10%):"
    table = dict(
        columns=["Supplier", "Score", "On-time", "Fill rate", "Avg lead (d)", "Cost index", "Risks"],
        rows=[
            [
                s["name"],
                s["score"],
                _pct(s["on_time_rate"]),
                _pct(s["fill_rate"]),
                s["actual_lead_days"],
                s["cost_index"],
                "; ".join(s["risks"]) or "-",
            ]
            for s in ranked
        ],
    )
    return _reply(lead, table)


def supplier_profile(s):
    msg = (
        f"**{s['name']}** ({s['country']}) has a score of **{s['score']}/100**. "
        f"On-time {_pct(s['on_time_rate'])}, fill rate {_pct(s['fill_rate'])}, "
        f"quality {_pct(s['quality_rate'])}. Actual lead time is {s['actual_lead_days']} days "
        f"(quoted {s['quoted_lead_days']}), and it supplies {s['products_supplied']} products."
    )
    if s["risks"]:
        msg += " Risks: " + "; ".join(s["risks"]) + "."
    return _reply(msg)


def product_suppliers(p):
    opts = suppliers.supplier_options(p["id"])
    best = opts[0]
    msg = (
        f"For **{p['name']}** I recommend **{best['supplier']}**: ${best['unit_cost']:.2f}/unit, "
        f"about {best['lead_days']} days lead time, supplier score {best['supplier_score']}."
    )
    if len(opts) > 1:
        alt = opts[1]
        msg += (
            f" The alternative is {alt['supplier']} at ${alt['unit_cost']:.2f}, "
            f"{alt['cost_premium'] - best['cost_premium']:+.0%} cost difference."
        )
    table = dict(
        columns=["Supplier", "Unit cost", "Lead (d)", "On-time", "Supplier score", "Value score"],
        rows=[
            [
                o["supplier"],
                f"${o['unit_cost']:.2f}",
                o["lead_days"],
                _pct(o["on_time_rate"]),
                o["supplier_score"],
                o["value_score"],
            ]
            for o in opts
        ],
    )
    return _reply(msg, table)


def product_forecast(p, text):
    h = _horizon(text, 30)
    f = forecasting.forecasts()[p["id"]]
    total = f.total(min(h, len(f.mean)))
    last = sum(f.history[-h:])
    change = (total / last - 1) if last else 0
    msg = (
        f"**{p['name']}** ({p['sku']}): forecast **{total:,.0f} units** over the next {h} days "
        f"({change:+.0%} vs the previous {h} days), about {f.avg_daily(h):.1f} per day. "
        f"Backtest error (WAPE) is {f.wape:.0%}, vs {f.naive_wape:.0%} for a seasonal-naive baseline."
    )
    weeks = []
    for w in range(min(8, h // 7 or 1)):
        seg = slice(w * 7, w * 7 + 7)
        start = forecasting.as_of() + timedelta(days=w * 7)
        weeks.append(
            [
                f"Week of {start.strftime('%b %d')}",
                round(sum(f.mean[seg])),
                f"{round(sum(f.lower[seg]))} - {round(sum(f.upper[seg]))}",
            ]
        )
    table = dict(columns=["Period", "Forecast units", "80% range"], rows=weeks)
    return _reply(msg, table, [f"Who should supply {p['name']}?", f"How much {p['name']} do we have?"])


def product_stock(p):
    recs = [r for r in inventory.recommendations() if r["product_id"] == p["id"]]
    total = sum(r["on_hand"] for r in recs)
    msg = f"**{p['name']}** ({p['sku']}): {total:,} units on hand across {len(recs)} locations."
    flagged = [r for r in recs if r["status"] in ("stockout", "critical", "reorder")]
    if flagged:
        msg += " Needs attention at: " + ", ".join(f"{r['location']} ({r['status']})" for r in flagged) + "."
    table = dict(
        columns=[
            "Location",
            "On hand",
            "On order",
            "Daily demand",
            "Days of cover",
            "Reorder point",
            "Suggested order",
            "Status",
        ],
        rows=[
            [
                r["location"],
                r["on_hand"],
                r["on_order"],
                r["avg_daily_demand"],
                r["days_of_cover"],
                r["reorder_point"],
                r["order_qty"],
                r["status"],
            ]
            for r in recs
        ],
    )
    return _reply(msg, table, [f"Forecast for {p['name']}"])


def overdue_pos(text):
    today = forecasting.as_of().isoformat()
    with get_conn() as c:
        pos = rows(
            c,
            """
            SELECT po.*, s.name AS supplier, l.name AS location,
                   (SELECT SUM(qty*unit_cost) FROM po_lines WHERE po_id=po.id) AS value
            FROM purchase_orders po JOIN suppliers s ON s.id=po.supplier_id JOIN locations l ON l.id=po.location_id
            WHERE po.status='ordered' ORDER BY po.expected_date""",
        )
    overdue = [p for p in pos if p["expected_date"] < today]
    msg = f"There are **{len(pos)} open POs**, and **{len(overdue)} are overdue**."
    if overdue:
        worst = overdue[0]
        days = (forecasting.as_of() - date.fromisoformat(worst["expected_date"])).days
        msg += f" The most overdue is PO-{worst['id']} from {worst['supplier']}, {days} days late."
    table = dict(
        columns=["PO", "Supplier", "Deliver to", "Expected", "Value", "Overdue"],
        rows=[
            [
                f"PO-{p['id']}",
                p["supplier"],
                p["location"],
                p["expected_date"],
                _money(p["value"] or 0),
                "yes" if p["expected_date"] < today else "",
            ]
            for p in pos
        ],
    )
    return _reply(msg, table)


def category_outlook(text):
    fc = forecasting.forecasts()
    with get_conn() as c:
        prods = rows(c, "SELECT id, category, price FROM products")
    cats: dict[str, list] = {}
    for p in prods:
        f = fc[p["id"]]
        nxt, prev = f.total(30), sum(f.history[-30:])
        c_ = cats.setdefault(p["category"], [0, 0, 0])
        c_[0] += nxt
        c_[1] += prev
        c_[2] += nxt * p["price"]
    table = dict(
        columns=["Category", "Next 30d units", "Last 30d units", "Change", "Forecast revenue"],
        rows=[
            [k, round(v[0]), round(v[1]), f"{(v[0] / v[1] - 1) if v[1] else 0:+.0%}", _money(v[2])]
            for k, v in sorted(cats.items(), key=lambda kv: -kv[1][2])
        ],
    )
    return _reply("Demand outlook by category for the next 30 days:", table)


def help_reply():
    return _reply(
        "I'm a rule-based assistant. I recognise common supply chain questions and answer them from your "
        "live data: what's about to run out, what to order and from whom, how suppliers are performing, "
        "demand forecasts for any product, and which orders are late. Try one of these:",
        None,
        SUGGESTIONS,
    )


def is_greeting(message: str) -> bool:
    text = message[:MAX_QUESTION_LENGTH].lower().strip()
    return not text or bool(re.fullmatch(r"(hi|hello|hey|help|\?)[!. ]*", text))


def answer(message: str) -> dict:
    text = message[:MAX_QUESTION_LENGTH].lower().strip()
    if is_greeting(message):
        return help_reply()

    product = _match_product(text)
    supplier = _match_supplier(text)

    if product and any(w in text for w in ["forecast", "predict", "demand", "expect", "sell"]):
        return product_forecast(product, text)
    if product and any(w in text for w in ["supplier", "supply", "source", "buy from", "vendor"]):
        return product_suppliers(product)
    if any(
        w in text
        for w in ["overdue", "late order", "delayed", "open po", "open order", "purchase orders", "inbound", "incoming"]
    ):
        return overdue_pos(text)
    if supplier:
        return supplier_profile(supplier)
    if any(w in text for w in ["supplier", "vendor"]):
        return suppliers_rank(text)
    if any(
        w in text
        for w in [
            "run out",
            "runout",
            "stockout",
            "stock out",
            "out of stock",
            "at risk",
            "low stock",
            "running low",
            "critical",
        ]
    ):
        return runout(text)
    if any(w in text for w in ["overstock", "excess", "too much", "slow mov", "dead stock"]):
        return overstock(text)
    if any(w in text for w in ["order", "reorder", "replenish", "buy", "purchase"]):
        return reorder(text)
    if product:
        return product_stock(product)
    if any(w in text for w in ["category", "categories", "outlook", "trend", "forecast", "demand"]):
        return category_outlook(text)
    return help_reply()
