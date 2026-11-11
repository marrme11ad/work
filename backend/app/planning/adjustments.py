"""Applied market & location signal adjustments: extra demand and extra lead time (see signals/)."""

import json
from datetime import date, timedelta

from ..database import get_conn, rows
from .cache import cached
from .forecasting import as_of, location_shares


def adjustments() -> list[dict]:
    """Applied signal adjustments that haven't ended yet."""

    def build():
        since = min(as_of(), date.today()).isoformat()
        with get_conn() as c:
            adj = rows(c, "SELECT * FROM adjustments WHERE ends_on >= ? ORDER BY id", (since,))
        for a in adj:
            a["product_ids"] = json.loads(a["product_ids"]) if a["product_ids"] else None
            a["supplier_ids"] = json.loads(a["supplier_ids"]) if a["supplier_ids"] else None
        return adj

    return cached("adjustments", build)


def _location_multipliers(product_id: int, category: str, location_id: int, start: date, days: int):
    mult, notes = [1.0] * days, []
    for a in adjustments():
        if (
            a["kind"] != "demand"
            or (a["location_id"] and a["location_id"] != location_id)
            or (a["category"] and a["category"] != category)
            or (a["product_ids"] and product_id not in a["product_ids"])
        ):
            continue
        s, e = date.fromisoformat(a["starts_on"]), date.fromisoformat(a["ends_on"])
        hit = False
        for i in range(days):
            if s <= start + timedelta(days=i) <= e:
                mult[i] *= 1 + a["pct"] / 100
                hit = True
        if hit:
            notes.append(a["label"])
    return mult, notes


def demand_multipliers(product_id: int, category: str, location_id: int | None, days: int):
    """Per-day demand multipliers starting at as_of(), plus labels of the adjustments behind them.
    Without a location, each location's multipliers are weighted by its share of the product's sales."""
    start = as_of()
    if location_id:
        return _location_multipliers(product_id, category, location_id, start, days)
    shares = location_shares()
    total, notes = [0.0] * days, []
    for (pid, lid), share in shares.items():
        if pid != product_id:
            continue
        m, n = _location_multipliers(product_id, category, lid, start, days)
        total = [t + share * x for t, x in zip(total, m, strict=True)]
        notes += [x for x in n if x not in notes]
    return (total if any(total) else [1.0] * days), notes


def extra_lead_days(supplier_id: int, location_id: int) -> tuple[int, list[str]]:
    """Extra lead time for an order placed now with this supplier for this location."""
    order_date = max(as_of(), date.today()).isoformat()
    extra, notes = 0, []
    for a in adjustments():
        if (
            a["kind"] != "lead_time"
            or not a["starts_on"] <= order_date <= a["ends_on"]
            or (a["supplier_ids"] and supplier_id not in a["supplier_ids"])
            or (a["location_id"] and a["location_id"] != location_id)
        ):
            continue
        extra += a["days"]
        notes.append(a["label"])
    return extra, notes
