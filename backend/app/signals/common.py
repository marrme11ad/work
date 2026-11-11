"""Helpers shared by the signal checks: dates, names and adjustment labels."""

from datetime import date, datetime, timezone

from ..database import rows

SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2}
EN_DASH = "\N{EN DASH}"  # joins the two ends of a date range: "Oct 30-31" with a proper dash


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def short_date(d: date) -> str:
    return f"{d:%b} {d.day}"


def span(a: date, b: date) -> str:
    """A date range in words: "Oct 30", "Oct 30-31" or "Oct 30-Nov 2"."""
    if a == b:
        return short_date(a)
    if a.month == b.month and a.year == b.year:
        return f"{short_date(a)}{EN_DASH}{b.day}"
    return f"{short_date(a)}{EN_DASH}{short_date(b)}"


def name_list(names: list[str], limit: int = 3) -> str:
    return ", ".join(names[:limit]) + (f" and {len(names) - limit} more" if len(names) > limit else "")


def describe_adjustment(a: dict, loc_names: dict, sup_names: dict) -> str:
    """Plain-language label for one adjustment."""
    start, end = date.fromisoformat(a["starts_on"]), date.fromisoformat(a["ends_on"])
    if a["kind"] == "demand":
        what = a.get("subject") or a.get("category") or "all products"
        where = f" at {loc_names.get(a['location_id'], 'this location')}" if a.get("location_id") else ""
        return f"{a['pct']:+.0f}% demand for {what}{where}, {span(start, end)}"
    who = (
        name_list([sup_names.get(s, f"supplier {s}") for s in a["supplier_ids"]])
        if a.get("supplier_ids")
        else "all suppliers"
    )
    to = f" delivering to {loc_names.get(a['location_id'], 'this location')}" if a.get("location_id") else ""
    return f"+{a['days']} days lead time for {who}{to}, on orders placed {span(start, end)}"


def lookups(c) -> tuple[dict, dict]:
    locs = {r["id"]: r["name"] for r in rows(c, "SELECT id, name FROM locations")}
    sups = {r["id"]: r["name"] for r in rows(c, "SELECT id, name FROM suppliers")}
    return locs, sups
