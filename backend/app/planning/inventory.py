"""Reorder advice for every product at every location, and suggested purchase orders.

Reorder point = forecast demand over the best supplier's measured lead time + safety stock.
"""

import math
from datetime import timedelta

from ..database import get_conn, rows
from .adjustments import demand_multipliers, extra_lead_days
from .cache import cached
from .forecasting import as_of, forecasts, location_shares
from .suppliers import supplier_options, supplier_scores

SERVICE_LEVEL_Z = 1.65  # ~95% cycle service level
REVIEW_DAYS = 14  # order covers lead time + review period
OVERSTOCK_DAYS = 120
# Most urgent first; used to sort alerts and suggested orders
STATUS_ORDER = {"stockout": 0, "critical": 1, "reorder": 2, "on_order": 3, "overstock": 4, "ok": 5}


def recommendations() -> list[dict]:
    def build():
        fc = forecasts()
        shares = location_shares()
        today = as_of()
        with get_conn() as c:
            inv = rows(
                c,
                """
                SELECT i.product_id, i.location_id, i.on_hand, p.sku, p.name, p.category, p.price, p.case_pack,
                       l.name AS location
                FROM inventory i JOIN products p ON p.id=i.product_id JOIN locations l ON l.id=i.location_id
                ORDER BY p.id, l.id""",
            )
            on_order = {
                (r["product_id"], r["location_id"]): r["qty"]
                for r in rows(
                    c,
                    """
                SELECT l.product_id, po.location_id, SUM(l.qty) AS qty
                FROM po_lines l JOIN purchase_orders po ON po.id=l.po_id
                WHERE po.status IN ('draft', 'ordered') GROUP BY l.product_id, po.location_id""",
                )
            }
        best_supplier = {}
        out = []
        for it in inv:
            pid, lid = it["product_id"], it["location_id"]
            if pid not in best_supplier:
                best_supplier[pid] = supplier_options(pid)[0]
            sup = best_supplier[pid]
            f = fc[pid]
            share = shares[(pid, lid)]
            extra, lead_notes = extra_lead_days(sup["supplier_id"], lid)
            lead = max(1, math.ceil(sup["lead_days"] + extra))
            horizon = lead + REVIEW_DAYS
            mult, demand_notes = demand_multipliers(pid, it["category"], lid, horizon)
            # the forecast may be shorter than a very long lead time; demand beyond it is left out
            adjusted = [m * x for m, x in zip(f.mean[:horizon], mult, strict=False)]
            daily = sum(adjusted) / horizon * share
            lead_mult = sum(mult[:lead]) / lead
            sigma = f.sigma * math.sqrt(share) * lead_mult
            safety = SERVICE_LEVEL_Z * sigma * math.sqrt(lead)
            lead_demand = sum(adjusted[:lead]) * share
            rop = lead_demand + safety
            target = sum(adjusted) * share + safety
            incoming = on_order.get((pid, lid), 0)
            position = it["on_hand"] + incoming
            cover = it["on_hand"] / daily if daily > 0 else math.inf

            order_qty = 0
            if position <= rop:
                need = max(0, target - position)
                order_qty = int(math.ceil(need / it["case_pack"]) * it["case_pack"])

            if it["on_hand"] <= 0:
                status = "stockout"
            elif cover < lead and position <= rop:
                status = "critical"
            elif position <= rop:
                status = "reorder"
            elif cover < lead:
                status = "on_order"  # will dip, but inbound stock covers it
            elif cover > OVERSTOCK_DAYS:
                status = "overstock"
            else:
                status = "ok"

            runout = today + timedelta(days=int(cover)) if cover != math.inf else None
            out.append(
                dict(
                    **it,
                    on_order=incoming,
                    avg_daily_demand=round(daily, 2),
                    days_of_cover=round(cover, 1) if cover != math.inf else None,
                    safety_stock=round(safety, 1),
                    reorder_point=round(rop, 1),
                    order_qty=order_qty,
                    status=status,
                    projected_stockout=runout.isoformat() if runout else None,
                    supplier_id=sup["supplier_id"],
                    supplier=sup["supplier"],
                    unit_cost=sup["unit_cost"],
                    lead_days=lead,
                    order_value=round(order_qty * sup["unit_cost"], 2),
                    inventory_value=round(it["on_hand"] * sup["unit_cost"], 2),
                    signal_notes=lead_notes + demand_notes,
                )
            )
        return out

    return cached("recs", build)


def suggested_pos() -> list[dict]:
    groups: dict[tuple[int, int], dict] = {}
    for r in recommendations():
        if r["order_qty"] <= 0:
            continue
        key = (r["supplier_id"], r["location_id"])
        g = groups.setdefault(
            key,
            dict(
                supplier_id=r["supplier_id"],
                supplier=r["supplier"],
                location_id=r["location_id"],
                location=r["location"],
                lines=[],
                total=0.0,
                urgency=9,
            ),
        )
        g["lines"].append(
            dict(
                product_id=r["product_id"],
                sku=r["sku"],
                name=r["name"],
                qty=r["order_qty"],
                unit_cost=r["unit_cost"],
                status=r["status"],
                days_of_cover=r["days_of_cover"],
            )
        )
        g["total"] = round(g["total"] + r["order_value"], 2)
        g["urgency"] = min(g["urgency"], STATUS_ORDER[r["status"]])
    scores = supplier_scores()
    out = []
    for g in groups.values():
        g["key"] = f"{g['supplier_id']}-{g['location_id']}"
        g["min_order_value"] = scores[g["supplier_id"]]["min_order_value"]
        g["below_minimum"] = g["total"] < g["min_order_value"]
        out.append(g)
    out.sort(key=lambda g: (g["urgency"], -g["total"]))
    return out
