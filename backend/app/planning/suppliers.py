"""Supplier scorecards from purchase-order history, and the best supplier for each product."""

import math
from datetime import date
from statistics import mean

from ..database import get_conn, rows
from .cache import cached
from .forecasting import as_of


def supplier_scores() -> dict[int, dict]:
    def build():
        with get_conn() as c:
            sups = rows(c, "SELECT * FROM suppliers")
            pos = rows(c, "SELECT * FROM purchase_orders WHERE status='received'")
            lines = rows(
                c,
                "SELECT l.*, po.supplier_id FROM po_lines l JOIN purchase_orders po ON po.id=l.po_id "
                "WHERE po.status='received'",
            )
            costs = rows(c, "SELECT * FROM supplier_products")
            open_pos = rows(c, "SELECT * FROM purchase_orders WHERE status='ordered'")
        # A cost of 0 means "not known yet" (a product created by an import with placeholders): it is left out
        # of cost comparisons instead of making every other supplier look infinitely expensive.
        min_cost: dict[int, float] = {}
        for sp in costs:
            if sp["unit_cost"] > 0:
                min_cost[sp["product_id"]] = min(min_cost.get(sp["product_id"], math.inf), sp["unit_cost"])
        today = as_of()
        out = {}
        for s in sups:
            sid = s["id"]
            my_pos = [p for p in pos if p["supplier_id"] == sid]
            my_lines = [line for line in lines if line["supplier_id"] == sid]
            my_costs = [sp for sp in costs if sp["supplier_id"] == sid and sp["unit_cost"] > 0]
            delays = [
                (date.fromisoformat(p["received_date"]) - date.fromisoformat(p["expected_date"])).days for p in my_pos
            ]
            leads = [
                (date.fromisoformat(p["received_date"]) - date.fromisoformat(p["ordered_date"])).days for p in my_pos
            ]
            ordered = sum(line["qty"] for line in my_lines)
            received = sum(line["received_qty"] or 0 for line in my_lines)
            defects = sum(line["defect_qty"] or 0 for line in my_lines)
            on_time = sum(1 for d in delays if d <= 1) / len(delays) if delays else None
            fill = received / ordered if ordered else None
            quality = 1 - defects / received if received else None
            cost_index = mean(sp["unit_cost"] / min_cost[sp["product_id"]] for sp in my_costs) if my_costs else 1.0
            actual_lead = mean(leads) if leads else s["quoted_lead_days"]
            overdue = sum(1 for p in open_pos if p["supplier_id"] == sid and p["expected_date"] < today.isoformat())

            cost_score = max(0.0, 1 - (cost_index - 1) * 4)  # 25% premium -> 0
            lead_score = max(0.0, min(1.0, 1 - (actual_lead - 5) / 35))
            score = 100 * (
                0.35 * (on_time if on_time is not None else 0.7)
                + 0.20 * (fill if fill is not None else 0.9)
                + 0.20 * (max(0.0, (quality - 0.95) / 0.05) if quality is not None else 0.6)
                + 0.15 * cost_score
                + 0.10 * lead_score
            )
            risks = []
            if on_time is not None and on_time < 0.75:
                risks.append(f"Only {on_time:.0%} of orders on time")
            if actual_lead - s["quoted_lead_days"] >= 3:
                risks.append(f"Delivers {actual_lead - s['quoted_lead_days']:.0f} days slower than quoted on average")
            if quality is not None and quality < 0.98:
                risks.append(f"Defect rate {1 - quality:.1%}")
            if fill is not None and fill < 0.95:
                risks.append(f"Fill rate {fill:.0%} (short shipments)")
            if overdue:
                risks.append(f"{overdue} open PO(s) overdue")
            out[sid] = dict(
                **s,
                orders=len(my_pos),
                on_time_rate=on_time,
                avg_delay_days=mean(delays) if delays else None,
                actual_lead_days=round(actual_lead, 1),
                fill_rate=fill,
                quality_rate=quality,
                cost_index=round(cost_index, 3),
                products_supplied=len(my_costs),
                overdue_orders=overdue,
                score=round(max(0.0, min(100.0, score)), 1),
                risks=risks,
            )
        return out

    return cached("suppliers", build)


def supplier_options(product_id: int) -> list[dict]:
    scores = supplier_scores()
    with get_conn() as c:
        opts = rows(c, "SELECT * FROM supplier_products WHERE product_id=?", (product_id,))
    if not opts:
        return []
    known = [o["unit_cost"] for o in opts if o["unit_cost"] > 0]
    cheapest = min(known) if known else 0.0
    ranked = []
    for o in opts:
        s = scores[o["supplier_id"]]
        premium = o["unit_cost"] / cheapest - 1 if cheapest and o["unit_cost"] > 0 else 0.0
        value = s["score"] - premium * 80 - s["actual_lead_days"] * 0.3
        ranked.append(
            dict(
                supplier_id=o["supplier_id"],
                supplier=s["name"],
                unit_cost=o["unit_cost"],
                cost_premium=round(premium, 3),
                lead_days=s["actual_lead_days"],
                supplier_score=s["score"],
                on_time_rate=s["on_time_rate"],
                value_score=round(value, 1),
            )
        )
    ranked.sort(key=lambda r: -r["value_score"])
    ranked[0]["recommended"] = True
    return ranked
