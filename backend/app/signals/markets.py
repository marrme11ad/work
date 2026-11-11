"""Market signals: supplier-currency exchange rates and fuel prices."""

from datetime import date, timedelta

from ..config import site
from . import places, sources
from .common import name_list, short_date


def fx_candidates(countries: list[dict], today: date) -> list[dict]:
    base = site()["billing"]["currency"]
    by_cur: dict[str, list[dict]] = {}
    for item in countries:
        cur = places.currency(item["country_code"])
        if cur and cur != base:
            by_cur.setdefault(cur, []).append(item)
    out = []
    for cur, pts in sources.fx_series(base, list(by_cur)).items():
        if len(pts) < 10 or cur not in by_cur:
            continue
        cutoff = (today - timedelta(days=30)).isoformat()
        ref = next((v for d, v in pts if d >= cutoff), pts[0][1])
        last = pts[-1][1]
        cost = ref / last - 1  # change in our cost for goods priced in that currency
        day_move = pts[-2][1] / last - 1
        if abs(cost) < 0.03 and abs(day_move) < 0.02:
            continue
        severity = "high" if abs(cost) >= 0.08 else "medium" if abs(cost) >= 0.05 or abs(day_move) >= 0.02 else "low"
        sups = [s for item in by_cur[cur] for s in item["suppliers"]]
        names = name_list([s["name"] for s in sups])
        if cost > 0:
            summary = (
                f"Goods priced in {cur} cost about {cost:.1%} more in {base} than 30 days ago"
                f"{f' (and {day_move:+.1%} in the last day)' if abs(day_move) >= 0.02 else ''}. "
                f"Affects {names} if they invoice in {cur}."
            )
            review = f"Consider placing upcoming orders with {names} sooner, or agreeing prices in {base}."
        else:
            summary = (
                f"Goods priced in {cur} cost about {-cost:.1%} less in {base} than 30 days ago. "
                f"Affects {names} if they invoice in {cur}."
            )
            review = f"A good moment to negotiate prices with {names}."
        out.append(
            dict(
                base_key=f"fx:{cur}",
                kind="fx",
                topic="Exchange rate",
                severity=severity,
                scope="country",
                location_id=None,
                country_code=by_cur[cur][0]["country_code"],
                title=f"{cur} {'up' if cost > 0 else 'down'} {abs(cost):.1%} against {base} in 30 days",
                summary=summary,
                details=dict(
                    series=[(d, round(1 / v, 6)) for d, v in pts[-31:]],
                    unit=f"{base} per {cur}",
                    source="ECB reference rates via Frankfurter",
                ),
                suggestion=dict(adjustments=[], review=review),
                ai=None,
                starts_on=today.isoformat(),
                ends_on=(today + timedelta(days=7)).isoformat(),
            )
        )
    return out


def fuel_candidates(has_us_sites: bool, today: date) -> list[dict]:
    out = []
    # series, days to look back, change that makes a medium signal, change that makes a high one, name, unit
    checks = [(sources.FRED_BRENT_CRUDE, 7, 0.10, 0.20, "Brent crude", "$/barrel")]
    if has_us_sites:
        checks.insert(0, (sources.FRED_US_DIESEL, 28, 0.08, 0.15, "US diesel", "$/gallon"))
    for series, days, medium, high, name, unit in checks:
        pts = sources.fred_series(series)
        if len(pts) < 2:
            continue
        last_day, last = pts[-1]
        cutoff = (date.fromisoformat(last_day) - timedelta(days=days)).isoformat()
        ref = next((v for d, v in reversed(pts) if d <= cutoff), None)
        if not ref:
            continue
        change = last / ref - 1
        if abs(change) < medium:
            continue
        severity = "high" if change >= high else "medium" if change > 0 else "low"
        period = "4 weeks" if days == 28 else "a week"
        summary = (
            f"{name} was {last:,.2f} {unit} on {short_date(date.fromisoformat(last_day))}, "
            f"{'up' if change > 0 else 'down'} {abs(change):.0%} in {period}. "
        )
        summary += (
            "Carriers usually pass this on as fuel surcharges within weeks."
            if change > 0
            else "Freight surcharges should ease; worth checking your rates."
        )
        out.append(
            dict(
                base_key=f"fuel:{series}",
                kind="fuel",
                topic="Fuel prices",
                severity=severity,
                scope="market",
                location_id=None,
                country_code=None,
                title=f"{name} {'up' if change > 0 else 'down'} {abs(change):.0%} in {period}",
                summary=summary,
                details=dict(series=pts[-12:] if days == 28 else pts[-20:], unit=unit, source="FRED (EIA data)"),
                suggestion=dict(adjustments=[], review="Check freight quotes and fuel surcharges with your carriers.")
                if change > 0
                else None,
                ai=None,
                starts_on=today.isoformat(),
                ends_on=(today + timedelta(days=7)).isoformat(),
            )
        )
    return out
