"""Holiday signals: local public holidays (with last year's sales change) and supplier-country closures."""

import math
from datetime import date, timedelta

from ..database import row, rows
from ..planning import suppliers
from . import places, sources
from .common import name_list, short_date, span


def holiday_list(cc: str, region: str | None, start: date, end: date) -> list[tuple[date, str]]:
    out: dict[date, str] = {}
    for year in range(start.year, end.year + 1):
        for h in sources.holidays(year, cc):
            if "Public" not in (h.get("types") or ["Public"]):
                continue
            if not h.get("global") and not (region and f"{cc}-{region}" in (h.get("counties") or [])):
                continue
            d = date.fromisoformat(h["date"])
            if start <= d <= end and h["name"] not in out.get(d, ""):
                out[d] = f"{out[d]} / {h['name']}" if d in out else h["name"]
    return sorted(out.items())


def holiday_lift(c, location_id: int, cc: str, region: str | None, name: str, year: int) -> dict[str, float]:
    """How much each category's sales changed around the same holiday last year (only clear changes)."""
    last = [d for d, n in holiday_list(cc, region, date(year - 1, 1, 1), date(year - 1, 12, 31)) if n == name]
    if not last:
        return {}
    d0 = last[0]
    window = [d0 - timedelta(days=i) for i in range(3)]
    data = rows(
        c,
        "SELECT s.date, p.category, SUM(s.qty) AS qty FROM sales s JOIN products p ON p.id=s.product_id "
        "WHERE s.location_id=? AND s.date BETWEEN ? AND ? GROUP BY s.date, p.category",
        (location_id, (d0 - timedelta(days=31)).isoformat(), d0.isoformat()),
    )
    first = row(c, "SELECT MIN(date) AS d FROM sales WHERE location_id=?", (location_id,))["d"]
    # Compare with the same weekdays 1-4 weeks earlier, using only weeks the sales history covers
    weeks = [k for k in range(1, 5) if first and (window[-1] - timedelta(days=7 * k)).isoformat() >= first]
    if not data or len(weeks) < 3:
        return {}
    units: dict[tuple[str, str], float] = {(r["category"], r["date"]): r["qty"] for r in data}
    out = {}
    for cat in {r["category"] for r in data}:
        actual = sum(units.get((cat, d.isoformat()), 0) for d in window)
        expected = sum(
            sum(units.get((cat, (d - timedelta(days=7 * k)).isoformat()), 0) for k in weeks) / len(weeks)
            for d in window
        )
        if expected >= 30 and abs(actual - expected) >= 2.5 * math.sqrt(expected) and abs(actual / expected - 1) >= 0.2:
            out[cat] = round((actual / expected - 1) * 100 / 5) * 5
    return out


def location_holiday_candidates(c, item: dict, today: date) -> list[dict]:
    out = []
    for d, name in holiday_list(item["country_code"], item["region_code"], today, today + timedelta(days=14)):
        lifts = holiday_lift(c, item["location_id"], item["country_code"], item["region_code"], name, d.year)
        start = max(today, d - timedelta(days=2))
        adjustments = [
            dict(
                kind="demand",
                pct=p,
                location_id=item["location_id"],
                category=cat,
                subject=cat,
                starts_on=start.isoformat(),
                ends_on=d.isoformat(),
            )
            for cat, p in sorted(lifts.items())
        ]
        if adjustments:
            changes = "; ".join(f"{cat} {p:+.0f}%" for cat, p in sorted(lifts.items()))
            summary = (
                f"Public holiday on {d:%A}, {short_date(d)}. Around the same holiday last year, sales at {item['name']} "
                f"changed: {changes}. Suppliers and carriers may not deliver that day."
            )
        else:
            summary = (
                f"Public holiday on {d:%A}, {short_date(d)}. Suppliers and carriers may not deliver that day. "
                f"Last year's sales at {item['name']} showed no clear change around it."
            )
        out.append(
            dict(
                base_key=f"holiday:loc:{item['location_id']}:{d.isoformat()}",
                kind="holiday",
                topic="Public holiday",
                severity="medium" if adjustments else "low",
                scope="location",
                location_id=item["location_id"],
                country_code=item["country_code"],
                title=f"{name}: {item['name']} ({item['city']}), {short_date(d)}",
                summary=summary,
                details=dict(date=d.isoformat(), lifts=lifts, source="Nager.Date"),
                suggestion=dict(adjustments=adjustments, review=None) if adjustments else None,
                ai=None,
                starts_on=today.isoformat(),
                ends_on=d.isoformat(),
            )
        )
    return out


def closure_blocks(cc: str, start: date, end: date) -> list[dict]:
    """Runs of public holidays (bridged across weekends) plus known multi-day factory closures."""
    blocks: list[dict] = []
    for d, name in holiday_list(cc, None, start - timedelta(days=10), end):
        if blocks and all(
            (blocks[-1]["end"] + timedelta(days=k)).weekday() >= 5 for k in range(1, (d - blocks[-1]["end"]).days)
        ):
            blocks[-1]["end"] = d
            if name not in blocks[-1]["name"]:
                blocks[-1]["name"] += f" / {name}"
        else:
            blocks.append(dict(start=d, end=d, name=name, extra_days=0))
    for b in blocks:  # weekends either side are days off too
        while (b["start"] - timedelta(days=1)).weekday() >= 5:
            b["start"] -= timedelta(days=1)
        while (b["end"] + timedelta(days=1)).weekday() >= 5:
            b["end"] += timedelta(days=1)
        b["extra_days"] = sum(
            1 for k in range((b["end"] - b["start"]).days + 1) if (b["start"] + timedelta(days=k)).weekday() < 5
        )
    for year in range(start.year, end.year + 1):
        for k in places.known_closures(year):
            if k["country"] != cc:
                continue
            overlap = next((b for b in blocks if b["start"] <= k["end"] and k["start"] <= b["end"]), None)
            if overlap:
                overlap.update(
                    start=min(overlap["start"], k["start"]),
                    end=max(overlap["end"], k["end"]),
                    name=k["name"],
                    extra_days=max(overlap["extra_days"], k["extra_days"]),
                )
            else:
                blocks.append(dict(start=k["start"], end=k["end"], name=k["name"], extra_days=k["extra_days"]))
    # an ordinary long weekend (one weekday off) isn't worth a signal
    return [b for b in blocks if b["extra_days"] >= 2 and b["end"] >= start and b["start"] <= end]


def closure_candidates(item: dict, today: date) -> list[dict]:
    scores = suppliers.supplier_scores()
    sups = item["suppliers"]
    max_lead = max(math.ceil(scores[s["id"]]["actual_lead_days"]) if s["id"] in scores else 30 for s in sups)
    out = []
    for b in closure_blocks(item["country_code"], today, today + timedelta(days=75)):
        window_start = b["start"] - timedelta(days=max_lead)
        if today < window_start - timedelta(days=14):
            continue
        in_window = today >= window_start
        severity = (
            "high" if b["extra_days"] >= 7 and in_window else "medium" if b["extra_days"] >= 5 or in_window else "low"
        )
        adj = dict(
            kind="lead_time",
            days=b["extra_days"],
            supplier_ids=[s["id"] for s in sups],
            starts_on=max(today, window_start).isoformat(),
            ends_on=b["end"].isoformat(),
        )
        summary = (
            f"Factories, ports and offices in {item['name']} are likely closed or slow {span(b['start'], b['end'])}. "
            f"Orders placed before then can arrive about {b['extra_days']} days later than usual. "
            f"Affects {name_list([s['name'] for s in sups])}."
        )
        out.append(
            dict(
                base_key=f"holiday:cc:{item['country_code']}:{b['start'].isoformat()}",
                kind="holiday",
                topic="Supplier holidays",
                severity=severity,
                scope="country",
                location_id=None,
                country_code=item["country_code"],
                title=f"{b['name']}: {item['name']}, {span(b['start'], b['end'])}",
                summary=summary,
                details=dict(
                    start=b["start"].isoformat(),
                    end=b["end"].isoformat(),
                    max_lead_days=max_lead,
                    source="Nager.Date + known factory closures",
                ),
                suggestion=dict(adjustments=[adj], review=None),
                ai=None,
                starts_on=today.isoformat(),
                ends_on=b["end"].isoformat(),
            )
        )
    return out
