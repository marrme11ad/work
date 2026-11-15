"""Runs every signal check for each organization (hourly in the background, or on demand) and emails
admins and buyers about new high-priority signals.
"""

import html
import json
import logging
import os
import threading
import time
from datetime import date, timedelta

from .. import deferred
from ..accounts import users
from ..config import site
from ..database import get_conn, org_db_path, row, rows, use_org
from ..notifications import mailer
from ..planning import cache
from ..security import log_safety
from . import source_cache
from .common import now_iso
from .holidays import closure_candidates, location_holiday_candidates
from .markets import fuel_candidates, fx_candidates
from .news import news_candidates, news_signal
from .sources import SourceError
from .store import recent_ai_reading, upsert
from .watch_list import resolve_places, watch_list
from .weather import weather_candidates

log = logging.getLogger("signals")

INTERVAL_MIN = int(os.environ.get("SIGNALS_INTERVAL_MIN", "60"))
ENABLED = os.environ.get("SCM_DISABLE_SIGNALS", "") != "1"
MAX_INSTANT_EMAILS = 3  # per organization per day
KEEP_DAYS = 90  # history kept after a signal or adjustment ends
# Organizations whose checks are running now (one run per organization at a time) or waiting to start
_lock = threading.Lock()
_running: set[int] = set()
_waiting: set[int] = set()
# Checks a person starts (a new demo, the "Check now" button) run on these threads; the hourly scheduler
# has its own. A check takes minutes, so only a few may wait: when the list is full the organization is
# simply checked at the next hourly run. This keeps a burst of visitors from starting a burst of threads.
_on_demand = deferred.Worker("signal-checks", threads=2, max_waiting=20)


def is_running(org_id: int) -> bool:
    """True if a check for this organization is running or about to start."""
    return org_id in _running or org_id in _waiting


def run_in_background(org_id: int) -> bool:
    """Start a check for one organization without waiting for it. False if too many are already waiting."""
    with _lock:
        if org_id in _running or org_id in _waiting:
            return True  # already on its way
        _waiting.add(org_id)
    if _on_demand.run_soon(_run_waiting, org_id):
        return True
    with _lock:
        _waiting.discard(org_id)
    return False


def _run_waiting(org_id: int) -> None:
    try:
        run_for_org(org_id)
    finally:
        with _lock:
            _waiting.discard(org_id)


def run_for_org(org_id: int) -> dict:
    """Run every check for one organization. Safe to call from any thread."""
    with _lock:
        if org_id in _running:
            return dict(skipped=True)
        _running.add(org_id)
    try:
        if not org_db_path(org_id).exists():  # deleted, or a sign-up that was never finished
            return dict(skipped=True)
        use_org(org_id)
        return _run(org_id)
    finally:
        with _lock:
            _running.discard(org_id)


def _run(org_id: int) -> dict:
    today = date.today()
    errors: list[str] = []
    counts = dict(created=0, updated=0, escalated=0)
    with get_conn() as c:
        run_id = c.execute("INSERT INTO signal_runs (started_at) VALUES (?)", (now_iso(),)).lastrowid
        resolve_places(c, errors)
        items = watch_list(c)

    def collect(label: str, fn, *args) -> list[dict]:
        try:
            return fn(*args)
        except SourceError as e:
            errors.append(f"{label}: {e}")
        except Exception as e:  # one broken source must not stop the others
            log.exception("Signal check failed: %s", log_safety.clean(label))  # labels hold customers' place names
            errors.append(f"{label}: unexpected error ({type(e).__name__})")
        return []

    candidates: list[dict] = []
    with get_conn() as c:
        for item in items:
            where = item["name"]
            if item["kind"] == "location":
                candidates += collect(f"Weather for {where}", weather_candidates, c, item, today)
                if item["country_code"]:
                    candidates += collect(f"Holidays for {where}", location_holiday_candidates, c, item, today)
            else:
                candidates += collect(f"Holidays in {where}", closure_candidates, item, today)
        countries = [i for i in items if i["kind"] == "country"]
        candidates += collect("Exchange rates", fx_candidates, countries, today)
        candidates += collect(
            "Fuel prices",
            fuel_candidates,
            any(i.get("country_code") == "US" for i in items if i["kind"] == "location"),
            today,
        )
        for s in candidates:
            counts[upsert(c, s, today)] += 1

    # News last: GDELT allows one request every few seconds, so this is the slow part.
    for item in items:
        news = collect(f"News for {item['name']}", news_candidates, item)
        with get_conn() as c:
            for cand in news:
                key = f"news:{item['key']}:{cand['topic']['effect']}"
                s = news_signal(cand, today, recent_ai_reading(c, key, today))
                counts[upsert(c, s, today)] += 1

    with get_conn() as c:
        c.execute("UPDATE signals SET status='expired' WHERE status='new' AND ends_on < ?", (today.isoformat(),))
        cutoff = (today - timedelta(days=KEEP_DAYS)).isoformat()
        c.execute("DELETE FROM signals WHERE ends_on < ?", (cutoff,))
        c.execute("DELETE FROM adjustments WHERE ends_on < ?", (cutoff,))
        c.execute(
            "UPDATE signal_runs SET finished_at=?, created=?, updated=?, errors=? WHERE id=?",
            (now_iso(), counts["created"] + counts["escalated"], counts["updated"], json.dumps(errors[:30]), run_id),
        )
        c.execute("DELETE FROM signal_runs WHERE id <= ?", (run_id - 50,))
    cache.invalidate_adjustments()
    try:
        notify(org_id)
    except Exception:
        log.exception("Instant signal email failed for org %s", org_id)
    return dict(**counts, errors=errors)


def run_all() -> None:
    for org in users.many("SELECT id FROM organizations"):
        if org_db_path(org["id"]).exists():
            try:
                run_for_org(org["id"])
            except Exception:
                log.exception("Signals run failed for org %s", org["id"])
    source_cache.purge()


def _loop():
    time.sleep(30)  # let the app finish starting
    while True:
        started = time.time()
        try:
            run_all()
        except Exception:
            log.exception("Signals scheduler tick failed")
        time.sleep(max(60, INTERVAL_MIN * 60 - (time.time() - started)))


def start_scheduler() -> None:
    if ENABLED:
        threading.Thread(target=_loop, name="signals-scheduler", daemon=True).start()


REASON = (
    "You're receiving this because stock alert emails are turned on for your account and a high-priority "
    "market or location signal came up. Turn them off with the unsubscribe link or in Settings."
)


def notify(org_id: int) -> int:
    """Email admins and managers about new high-severity signals, at most MAX_INSTANT_EMAILS times a day."""
    today = date.today().isoformat()
    with get_conn() as c:
        pending = rows(c, "SELECT * FROM signals WHERE severity='high' AND status='new' AND notified=0 ORDER BY id")
        if not pending:
            return 0
        sent = row(c, "SELECT value FROM meta WHERE key='signal_emails'")
        day, count = (sent["value"].split(":") + ["0"])[:2] if sent else (today, "0")
        count = int(count) if day == today else 0
        if count >= MAX_INSTANT_EMAILS:
            return 0
        c.execute("INSERT OR REPLACE INTO meta VALUES ('signal_emails', ?)", (f"{today}:{count + 1}",))
        c.executemany("UPDATE signals SET notified=1 WHERE id=?", [(s["id"],) for s in pending])
    recipients = users.many(
        "SELECT u.*, o.name AS org_name FROM users u JOIN organizations o ON o.id=u.org_id "
        "WHERE u.org_id=? AND u.status='active' AND u.email_alerts=1 AND u.role IN ('admin', 'manager')",
        (org_id,),
    )
    name, url = site()["product_name"], site()["public_url"]
    subject = (
        f"{name}: {pending[0]['title']}"
        if len(pending) == 1
        else f"{name}: {len(pending)} high-priority market & location signals"
    )
    text_items, html_items = [], []
    for s in pending:
        sug = json.loads(s["suggestion"]) if s["suggestion"] else None
        labels = [a["label"] for a in sug["adjustments"]] if sug else []
        if sug and sug.get("review"):
            labels.append(sug["review"])
        text_items.append(f"- {s['title']}\n  {s['summary']}" + "".join(f"\n  Suggested: {label}" for label in labels))
        html_items.append(
            f"<li style='margin-bottom:10px'><b>{html.escape(s['title'])}</b><br>{html.escape(s['summary'])}"
            + "".join(f"<br><span style='color:#555'>Suggested: {html.escape(label)}</span>" for label in labels)
            + "</li>"
        )
    text = (
        "New high-priority signals:\n\n"
        + "\n\n".join(text_items)
        + f"\n\nNothing changes until someone applies a suggestion: {url}/app/#/signals"
    )
    body = (
        f"<h2 style='font-size:18px'>High-priority market & location signals</h2><ul style='padding-left:18px'>"
        f"{''.join(html_items)}</ul><p>Nothing changes until someone applies a suggestion. "
        f"<a href='{url}/app/#/signals'>Review signals</a></p>"
    )
    for u in recipients:
        try:
            mailer.send(u["email"], subject, text, body, reason=REASON, unsubscribe_token=u["unsubscribe_token"])
        except Exception:
            log.exception("Signal email to user %s failed", u["id"])
    return len(recipients)
