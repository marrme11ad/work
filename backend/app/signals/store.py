"""Saved signals and adjustments: storing check results, listing them, and applying or dismissing them.

Every query is a fixed statement with placeholders for values; SQL text is never built from pieces.
"""

import json
from datetime import date, datetime, timedelta, timezone

from ..accounts import users
from ..database import get_conn, row, rows
from ..planning import cache
from . import news_ai, places, source_cache, sources
from .common import SEVERITY_RANK, describe_adjustment, lookups, now_iso
from .watch_list import watch_list


def _label_suggestion(c, s: dict) -> None:
    if not s.get("suggestion"):
        return
    locs, sups = lookups(c)
    for a in s["suggestion"]["adjustments"]:
        a["label"] = describe_adjustment(a, locs, sups)


def upsert(c, s: dict, today: date) -> str:
    """Insert a new signal or refresh the open one with the same key. Returns created/escalated/updated."""
    _label_suggestion(c, s)
    ex = row(
        c,
        "SELECT * FROM signals WHERE base_key=? AND ends_on >= ? ORDER BY id DESC LIMIT 1",
        (s["base_key"], today.isoformat()),
    )
    j = lambda v: json.dumps(v) if v is not None else None  # noqa: E731
    now = now_iso()
    if not ex:
        c.execute(
            "INSERT INTO signals (base_key, kind, topic, severity, scope, location_id, country_code, title, summary, "
            "details, suggestion, ai, status, starts_on, ends_on, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'new',?,?,?,?)",
            (
                s["base_key"],
                s["kind"],
                s["topic"],
                s["severity"],
                s["scope"],
                s["location_id"],
                s["country_code"],
                s["title"],
                s["summary"],
                json.dumps(s["details"]),
                j(s["suggestion"]),
                j(s["ai"]),
                s["starts_on"],
                s["ends_on"],
                now,
                now,
            ),
        )
        return "created"
    escalated = SEVERITY_RANK[s["severity"]] > SEVERITY_RANK[ex["severity"]]
    status = "new" if escalated and ex["status"] == "dismissed" else ex["status"]
    suggestion = j(s["suggestion"]) if status == "new" else ex["suggestion"]
    c.execute(
        "UPDATE signals SET title=?, summary=?, severity=?, details=?, suggestion=?, ai=?, status=?, ends_on=?, "
        "updated_at=?, notified=? WHERE id=?",
        (
            s["title"],
            s["summary"],
            s["severity"],
            json.dumps(s["details"]),
            suggestion,
            j(s["ai"]) or ex["ai"],
            status,
            max(ex["ends_on"], s["ends_on"]),
            now,
            0 if escalated else ex["notified"],
            ex["id"],
        ),
    )
    return "escalated" if escalated else "updated"


def recent_ai_reading(c, base_key: str, today: date) -> dict | None:
    """Reuse the AI reading of the same signal for 6 hours instead of paying for it every hourly check."""
    ex = row(
        c,
        "SELECT ai FROM signals WHERE base_key=? AND ends_on >= ? ORDER BY id DESC LIMIT 1",
        (base_key, today.isoformat()),
    )
    if ex and ex["ai"]:
        prior = json.loads(ex["ai"])
        if prior.get("at", "") >= (datetime.now(timezone.utc) - timedelta(hours=6)).isoformat():
            return prior
    return None


def _decode(s: dict, locs: dict, names: dict) -> dict:
    for k in ("details", "suggestion", "ai"):
        s[k] = json.loads(s[k]) if s[k] else None
    s["location"] = locs.get(s["location_id"])
    s["place"] = s["location"] or (places.country_name(s["country_code"]) if s["country_code"] else "Market-wide")
    s["decided_by_name"] = names.get(s["decided_by"])
    return s


def _member_names(org_id: int) -> dict:
    return {
        u["id"]: u["name"] or u["email"]
        for u in users.many("SELECT id, name, email FROM users WHERE org_id=?", (org_id,))
    }


def digest_items(limit: int = 5) -> list[dict]:
    """Open signals for the daily digest: medium and high first, then anything new in the last day."""
    since = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(timespec="seconds")
    with get_conn() as c:
        items = rows(
            c,
            "SELECT * FROM signals WHERE status='new' AND ends_on >= ? AND (severity != 'low' OR created_at >= ?) "
            "ORDER BY CASE severity WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END, id DESC",
            (date.today().isoformat(), since),
        )
    return items[:limit]


STATUS_FILTERS = ("open", "applied", "dismissed", "all")
# Signals for one of the filters above, most severe and most recently updated first.
# "open" means not yet decided and not yet over.
SIGNALS_SQL = """
    SELECT * FROM signals
    WHERE :filter = 'all'
       OR (:filter = 'open' AND status = 'new' AND ends_on >= :today)
       OR (:filter IN ('applied', 'dismissed') AND status = :filter)
    ORDER BY CASE severity WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END, updated_at DESC
    LIMIT 300"""


def overview(org_id: int, status: str) -> dict:
    """Everything the Signals page shows. `status` is one of STATUS_FILTERS."""
    today = date.today().isoformat()
    names = _member_names(org_id)
    with get_conn() as c:
        locs, sups = lookups(c)
        sigs = rows(c, SIGNALS_SQL, {"filter": status if status in STATUS_FILTERS else "open", "today": today})
        adjs = rows(
            c,
            "SELECT a.*, s.title AS signal_title FROM adjustments a LEFT JOIN signals s ON s.id=a.signal_id "
            "WHERE a.ends_on >= ? ORDER BY a.starts_on",
            (today,),
        )
        counts = {
            r["status"]: r["n"]
            for r in rows(
                c,
                "SELECT status, COUNT(*) AS n FROM signals WHERE ends_on >= ? OR status != 'new' GROUP BY status",
                (today,),
            )
        }
        last = row(c, "SELECT * FROM signal_runs WHERE finished_at IS NOT NULL ORDER BY id DESC LIMIT 1")
        items = watch_list(c)
    for a in adjs:
        a["created_by_name"] = names.get(a["created_by"])
    if last:
        last["errors"] = json.loads(last["errors"])
    return dict(
        signals=[_decode(s, locs, names) for s in sigs],
        adjustments=adjs,
        counts=counts,
        last_run=last,
        sources=source_cache.status(),
        ai=dict(
            enabled=news_ai.enabled(),
            model=news_ai.MODEL,
            calls_today=news_ai.calls_today(),
            daily_limit=news_ai.DAILY_LIMIT,
        ),
        watching=[
            dict(
                kind=i["kind"], name=i["name"], label=i["label"], suppliers=[s["name"] for s in i.get("suppliers", [])]
            )
            for i in items
        ],
        supplier_names=sups,
    )


def open_count() -> dict:
    with get_conn() as c:
        r = rows(
            c,
            "SELECT severity, COUNT(*) AS n FROM signals WHERE status='new' AND ends_on >= ? GROUP BY severity",
            (date.today().isoformat(),),
        )
    by = {x["severity"]: x["n"] for x in r}
    return dict(high=by.get("high", 0), medium=by.get("medium", 0), low=by.get("low", 0), total=sum(by.values()))


class ActionError(Exception):
    pass


class NotFound(ActionError):
    pass


def apply(signal_id: int, edits: list[dict], user: dict) -> dict:
    """Turn a signal's suggestion into active adjustments. `edits` may change pct/days/ends_on per adjustment."""
    today = date.today()
    with get_conn() as c:
        c.execute("BEGIN IMMEDIATE")  # one writer at a time, so the same signal can't be applied twice
        s = row(c, "SELECT * FROM signals WHERE id=?", (signal_id,))
        if not s:
            raise NotFound("Signal not found")
        if s["status"] != "new":
            raise ActionError(f"This signal is already {s['status']}")
        sug = json.loads(s["suggestion"]) if s["suggestion"] else dict(adjustments=[])
        locs, sups = lookups(c)
        created = []
        for i, a in enumerate(sug["adjustments"]):
            e = next((x for x in edits if x.get("index") == i), {})
            if e.get("skip"):
                continue
            a = dict(a)
            if a["kind"] == "demand" and e.get("pct") is not None:
                a["pct"] = float(e["pct"])
                if not -90 <= a["pct"] <= 300 or a["pct"] == 0:
                    raise ActionError("Demand change must be between -90% and +300%, and not zero")
            if a["kind"] == "lead_time" and e.get("days") is not None:
                a["days"] = int(e["days"])
                if not 1 <= a["days"] <= 90:
                    raise ActionError("Extra lead time must be between 1 and 90 days")
            if e.get("ends_on"):
                try:
                    end = date.fromisoformat(e["ends_on"])
                except ValueError:
                    raise ActionError("End date isn't a valid date") from None
                if end < date.fromisoformat(a["starts_on"]) or end > today + timedelta(days=180):
                    raise ActionError("End date must be after the start and within 6 months")
                a["ends_on"] = end.isoformat()
            label = describe_adjustment(a, locs, sups)
            cur = c.execute(
                "INSERT INTO adjustments (signal_id, kind, pct, days, location_id, category, product_ids, "
                "supplier_ids, starts_on, ends_on, label, created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    signal_id,
                    a["kind"],
                    a.get("pct", 0),
                    a.get("days", 0),
                    a.get("location_id"),
                    a.get("category"),
                    json.dumps(a["product_ids"]) if a.get("product_ids") else None,
                    json.dumps(a["supplier_ids"]) if a.get("supplier_ids") else None,
                    a["starts_on"],
                    a["ends_on"],
                    label,
                    user["id"],
                    now_iso(),
                ),
            )
            created.append(cur.lastrowid)
        c.execute(
            "UPDATE signals SET status='applied', decided_by=?, decided_at=? WHERE id=?",
            (user["id"], now_iso(), signal_id),
        )
    cache.invalidate_adjustments()
    return dict(created=created)


def dismiss(signal_id: int, user: dict) -> None:
    with get_conn() as c:
        s = row(c, "SELECT status FROM signals WHERE id=?", (signal_id,))
        if not s:
            raise NotFound("Signal not found")
        if s["status"] != "new":
            raise ActionError(f"This signal is already {s['status']}")
        c.execute(
            "UPDATE signals SET status='dismissed', decided_by=?, decided_at=? WHERE id=?",
            (user["id"], now_iso(), signal_id),
        )


def remove_adjustment(adjustment_id: int) -> None:
    with get_conn() as c:
        if not c.execute("DELETE FROM adjustments WHERE id=?", (adjustment_id,)).rowcount:
            raise NotFound("Adjustment not found")
    cache.invalidate_adjustments()


def locations_view() -> dict:
    with get_conn() as c:
        locs = rows(c, "SELECT * FROM locations ORDER BY id")
        plcs = {p["location_id"]: p for p in rows(c, "SELECT * FROM location_places")}
        sups = rows(c, "SELECT id, name, country FROM suppliers ORDER BY name")
    for s in sups:
        cc = places.country_code(s["country"])
        cur = places.currency(cc)
        s.update(
            country_code=cc,
            country_name=places.country_name(cc) if cc else None,
            currency=cur,
            fx_covered=bool(cur and cur in sources.FX_COVERED),
        )
    return dict(
        locations=[dict(**location, place=plcs.get(location["id"])) for location in locs],
        suppliers=sups,
        countries=sorted(({"code": k, "name": v[0]} for k, v in places.COUNTRIES.items()), key=lambda x: x["name"]),
        us_states=places.US_STATES,
    )
