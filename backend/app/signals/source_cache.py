"""Shared store for the signal checks.

One SQLite file (data/signals_cache.db) used by every organization. It holds only public data:

- responses from the data sources, so ten customers watching "China" cost one request;
- when each source last worked or failed, for the status panel on the Signals page;
- AI readings of news spikes and how many AI calls were made today.

Cache keys are request addresses without any API key (see sources.py), so no secret is ever stored here.
"""

import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

from ..database import DATA_DIR

CACHE_DB = DATA_DIR / "signals_cache.db"
RESPONSE_KEEP_DAYS = 3
AI_READING_KEEP_DAYS = 30
ERROR_MAX_LENGTH = 300

SCHEMA = """
CREATE TABLE IF NOT EXISTS http_cache (url TEXT PRIMARY KEY, fetched_at REAL NOT NULL, body BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS source_status (name TEXT PRIMARY KEY, ok_at TEXT, error_at TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS ai_cache (key TEXT PRIMARY KEY, created_at TEXT NOT NULL, result TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ai_usage (day TEXT PRIMARY KEY, calls INTEGER NOT NULL);
-- Earlier versions used the full request address as the cache key, which could include an API key
DELETE FROM http_cache WHERE url LIKE '%apikey=%';
"""
# Source id -> the name shown on the Signals page
SOURCE_NAMES = {
    "gdelt": "GDELT news",
    "nws": "US National Weather Service",
    "open_meteo": "Open-Meteo weather",
    "holidays": "Nager.Date public holidays",
    "fx": "ECB exchange rates (Frankfurter)",
    "fred": "FRED fuel prices",
    "ai": "AI news analysis",
}

_schema_lock = threading.Lock()
_schema_ready = False


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connection():
    global _schema_ready
    CACHE_DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(CACHE_DB, timeout=30)
    c.row_factory = sqlite3.Row
    try:
        with _schema_lock:
            if not _schema_ready:
                c.executescript(SCHEMA)
                _schema_ready = True
        yield c
        c.commit()
    finally:
        c.close()


# ---------------------------------------------------------------- cached responses


def read(key: str, max_age_seconds: int) -> bytes | None:
    """The cached response for `key`, or None if there is none or it is older than `max_age_seconds`."""
    with connection() as c:
        hit = c.execute("SELECT fetched_at, body FROM http_cache WHERE url=?", (key,)).fetchone()
    return hit["body"] if hit and time.time() - hit["fetched_at"] < max_age_seconds else None


def write(key: str, body: bytes) -> None:
    with connection() as c:
        c.execute("INSERT OR REPLACE INTO http_cache VALUES (?,?,?)", (key, time.time(), body))


def forget(key: str) -> None:
    with connection() as c:
        c.execute("DELETE FROM http_cache WHERE url=?", (key,))


def purge() -> None:
    """Delete cached responses and AI readings that are too old to be used again."""
    ai_cutoff = (datetime.now(timezone.utc) - timedelta(days=AI_READING_KEEP_DAYS)).isoformat()
    with connection() as c:
        c.execute("DELETE FROM http_cache WHERE fetched_at < ?", (time.time() - RESPONSE_KEEP_DAYS * 86400,))
        c.execute("DELETE FROM ai_cache WHERE created_at < ?", (ai_cutoff,))


# ---------------------------------------------------------------- source status


def mark_ok(source: str) -> None:
    with connection() as c:
        c.execute(
            "INSERT INTO source_status (name, ok_at) VALUES (?,?) ON CONFLICT(name) DO UPDATE SET ok_at=excluded.ok_at",
            (source, _now_iso()),
        )


def mark_failed(source: str, error: str) -> None:
    with connection() as c:
        c.execute(
            "INSERT INTO source_status (name, error_at, error) VALUES (?,?,?) ON CONFLICT(name) DO UPDATE "
            "SET error_at=excluded.error_at, error=excluded.error",
            (source, _now_iso(), error[:ERROR_MAX_LENGTH]),
        )


def status() -> list[dict]:
    """Last success and last failure of every source, in display order."""
    with connection() as c:
        recorded = {r["name"]: dict(r) for r in c.execute("SELECT * FROM source_status")}
    return [
        dict(
            id=source,
            name=name,
            ok_at=recorded.get(source, {}).get("ok_at"),
            error_at=recorded.get(source, {}).get("error_at"),
            error=recorded.get(source, {}).get("error"),
        )
        for source, name in SOURCE_NAMES.items()
    ]


# ---------------------------------------------------------------- AI readings


def ai_reading(key: str) -> dict | None:
    with connection() as c:
        hit = c.execute("SELECT result FROM ai_cache WHERE key=?", (key,)).fetchone()
    return json.loads(hit["result"]) if hit else None


def save_ai_reading(key: str, result: dict) -> None:
    with connection() as c:
        c.execute("INSERT OR REPLACE INTO ai_cache VALUES (?,?,?)", (key, _now_iso(), json.dumps(result)))


def ai_calls_today() -> int:
    with connection() as c:
        counted = c.execute("SELECT calls FROM ai_usage WHERE day=?", (date.today().isoformat(),)).fetchone()
    return counted["calls"] if counted else 0


def count_ai_call() -> None:
    with connection() as c:
        c.execute(
            "INSERT INTO ai_usage VALUES (?, 1) ON CONFLICT(day) DO UPDATE SET calls = calls + 1",
            (date.today().isoformat(),),
        )
