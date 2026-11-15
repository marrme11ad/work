"""The import workflow: upload -> analyse -> choose -> demo -> accept or reject (and undo).

One import can be in progress for an organization at a time. Its files wait in a staging folder
(database.import_staging_dir) next to a small state file; they are deleted on accept, on reject, and after
24 hours if abandoned. Long steps (reading and analysing, building the demo) run in a background thread and
report their progress in the state file, which the page polls.

The demo is a copy of the organization's database with the plan applied (database.preview_db_path). Other
people keep seeing the live data. Accepting applies the same plan to the live data; rejecting deletes the copy.
The first real import replaces the sample company instead of merging with it.
"""

import json
import logging
import shutil
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from .. import file_replace
from ..accounts import users
from ..accounts.users import iso, now
from ..database import (
    DATA_DIR,
    connect,
    import_staging_dir,
    init_schema,
    org_db_path,
    preview_db_path,
    undo_db_path,
    use_path,
)
from . import cache, import_advice, import_apply, import_plan, import_reading, import_recognise
from .import_reading import ImportErrors

log = logging.getLogger("import")

STAGING_HOURS = 24
UNDO_DAYS = 14
HISTORY_SHOWN = 10
_locks: dict[int, threading.Lock] = {}  # one accept, reject or undo at a time
_state_locks: dict[int, threading.RLock] = {}  # one reader or writer of the state file at a time
_threads: dict[int, threading.Thread] = {}
_sheets_in_memory: dict[int, list] = {}  # re-read from the staged files if the server restarted


class Busy(Exception):
    pass


def _lock(org_id: int) -> threading.Lock:
    return _locks.setdefault(org_id, threading.Lock())


# ---------------------------------------------------------------- state file
# The page polls the state while a background step writes its progress into it. Every read and write holds the
# organization's state lock, so an update never overwrites another one it didn't see, and on Windows a write never
# meets the file still open for reading (Windows can't replace a file that is open).


def _state_lock(org_id: int) -> threading.RLock:
    return _state_locks.setdefault(org_id, threading.RLock())


def _state_path(org_id: int) -> Path:
    return import_staging_dir(org_id) / "state.json"


def load_state(org_id: int) -> dict | None:
    with _state_lock(org_id):
        try:
            state = json.loads(_state_path(org_id).read_text(encoding="utf-8"))
            started = datetime.fromisoformat(state["created_at"])
        except (OSError, ValueError, KeyError, TypeError):
            return None
        if now() - started > timedelta(hours=STAGING_HOURS) and state["status"] not in ("analysing", "building"):
            discard(org_id)
            return None
        return state


def save_state(org_id: int, state: dict) -> None:
    with _state_lock(org_id):
        folder = import_staging_dir(org_id)
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / "state.json.tmp"
        tmp.write_text(json.dumps(state), encoding="utf-8")
        file_replace.replace(tmp, folder / "state.json")


def _update(org_id: int, **fields) -> dict:
    """Change some fields of the state. Does nothing if the import was rejected or expired in the meantime."""
    with _state_lock(org_id):
        state = load_state(org_id)
        if state is None:
            return {}
        state.update(fields)
        save_state(org_id, state)
        return state


def discard(org_id: int) -> None:
    """Delete everything an import in progress left behind: its files, the demo copy and the plan."""
    with _state_lock(org_id):
        _sheets_in_memory.pop(org_id, None)
        shutil.rmtree(import_staging_dir(org_id), ignore_errors=True)
        preview = preview_db_path(org_id)
        cache.invalidate_path(preview)
        for suffix in ("", "-journal", "-wal", "-shm"):
            Path(str(preview) + suffix).unlink(missing_ok=True)


# ---------------------------------------------------------------- remembered choices


def _memory(org_id: int) -> dict:
    with users.conn() as c:
        found = c.execute("SELECT signature, payload FROM import_memory WHERE org_id=?", (org_id,)).fetchall()
    return {r["signature"]: json.loads(r["payload"]) for r in found}


def _remember(org_id: int, analyses: list[dict], decisions: dict) -> None:
    with users.conn() as c:
        for a in analyses:
            d = decisions.get(a["key"])
            if d is None or not a.get("signature"):
                continue
            uses = [
                {
                    "kind": u["kind"],
                    "mapping": {f: a["headers"][int(i)] for f, i in u["mapping"].items() if i is not None},
                    "enabled": u.get("enabled", True),
                }
                for u in d.get("uses", a["uses"])
            ]
            payload = {"uses": uses, "date_order": d.get("date_order"), "skip": bool(d.get("skip"))}
            c.execute(
                "INSERT INTO import_memory (org_id, signature, payload, updated_at) VALUES (?,?,?,?) "
                "ON CONFLICT (org_id, signature) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at",
                (org_id, a["signature"], json.dumps(payload), iso(now())),
            )


def _ai_enabled(org_id: int) -> bool:
    row = users.one("SELECT ai_import_help FROM organizations WHERE id=?", (org_id,))
    return bool(row and row["ai_import_help"])


# ---------------------------------------------------------------- 1. upload and analyse


def start_analysis(org_id: int, user_id: int, files: list[dict]) -> dict:
    """Store the uploaded files and start reading them. Raises ImportErrors for files that can't be used at all."""
    if (state := load_state(org_id)) and state["status"] in ("analysing", "building"):
        raise Busy("Another import step is still running. Wait for it to finish.")
    import_reading.check_upload_names(files)
    raws = [(f["name"], import_reading.decode_upload(f)) for f in files]
    for name, raw in raws:
        import_reading.precheck_upload(name, raw)
    discard(org_id)
    folder = import_staging_dir(org_id)
    folder.mkdir(parents=True, exist_ok=True)
    for n, (_, raw) in enumerate(raws):
        (folder / f"upload_{n}.bin").write_bytes(raw)
    state = {
        "status": "analysing",
        "progress": 0.0,
        "message": "Starting",
        "created_at": iso(now()),
        "user_id": user_id,
        "files": [{"name": name, "bytes": len(raw)} for name, raw in raws],
        "analyses": [],
        "decisions": {},
        "report": None,
        "error": None,
        "errors": [],
    }
    save_state(org_id, state)
    _run(org_id, _analyse)
    return state


def _run(org_id: int, target) -> None:
    thread = threading.Thread(target=_guarded, args=(org_id, target), name=f"import-{org_id}", daemon=True)
    _threads[org_id] = thread
    thread.start()


def wait(org_id: int, timeout: float = 60.0) -> None:
    """For tests: wait until the background step has finished."""
    if thread := _threads.get(org_id):
        thread.join(timeout)


def _guarded(org_id: int, target) -> None:
    try:
        target(org_id)
    except ImportErrors as problems:
        _update(org_id, status="error", error="The files can't be imported.", errors=problems.errors)
    except Exception:
        log.exception("Import step failed for organization %s", org_id)  # details stay in the server log
        _update(
            org_id,
            status="error",
            error="Couldn't read the file(s). Check that they are valid .csv or .xlsx files and try again.",
            errors=[],
        )


def _progress(org_id: int, low: float, high: float):
    last = [0.0]

    def report(fraction: float, message: str) -> None:
        if time.monotonic() - last[0] > 0.4:
            last[0] = time.monotonic()
            _update(org_id, progress=round(low + (high - low) * min(1.0, fraction), 3), message=message)

    return report


def _staged_sheets(org_id: int, progress=None) -> list:
    if org_id in _sheets_in_memory:
        return _sheets_in_memory[org_id]
    state = load_state(org_id)
    sheets = []
    for n, file in enumerate(state["files"]):
        raw = (import_staging_dir(org_id) / f"upload_{n}.bin").read_bytes()
        if progress:
            progress(n / len(state["files"]), f"Reading {file['name']}")
        sheets.extend(import_reading.read_bytes(file["name"], raw))
    _sheets_in_memory[org_id] = sheets
    return sheets


def _analyse(org_id: int) -> None:
    use_path(org_db_path(org_id))
    sheets = _staged_sheets(org_id, _progress(org_id, 0.0, 0.5))
    memory = _memory(org_id)
    analyses = []
    for n, sheet in enumerate(sheets):
        _update(org_id, progress=0.5 + 0.5 * n / max(1, len(sheets)), message=f"Working out {sheet.label}")
        analysis = import_recognise.analyse_sheet(sheet, str(n), memory)
        analysis["summary"] = import_recognise.describe(analysis)
        analyses.append(analysis)
    if _ai_enabled(org_id):
        from . import import_ai

        import_ai.improve(org_id, sheets, analyses)
        for a in analyses:
            a["summary"] = import_recognise.describe(a)
    _update(org_id, status="review", progress=1.0, message="Ready", analyses=analyses)


# ---------------------------------------------------------------- 2. choose, then build the demo


def _is_first_real_import(org_id: int) -> bool:
    """The sample company is replaced by the first real import instead of being merged with it."""
    row = users.one("SELECT data_source FROM organizations WHERE id=?", (org_id,))
    return bool(row and row["data_source"] == "sample")


def location_names(org_id: int) -> list[str]:
    """The locations of the organization's real data (none if it still has the sample company, which is replaced)."""
    if _is_first_real_import(org_id):
        return []
    c = sqlite3.connect(org_db_path(org_id))
    try:
        return [r[0] for r in c.execute("SELECT name FROM locations ORDER BY id")]
    except sqlite3.Error:
        return []
    finally:
        c.close()


def start_build(org_id: int, decisions: dict, lang: str = "en") -> dict:
    """The person's choices are checked, remembered, and the demo is built in the background."""
    state = load_state(org_id)
    if not state or state["status"] not in ("review", "report", "error") or not state["analyses"]:
        raise ImportErrors(["There is no import waiting for your choices. Upload the files again."])
    uses = import_plan.resolve_uses(state["analyses"], decisions, location_names(org_id))  # raises ImportErrors
    if not uses:
        raise ImportErrors(["Nothing to import: no file was matched to the kind of data it holds."])
    _remember(org_id, state["analyses"], decisions)
    state = _update(
        org_id,
        status="building",
        progress=0.0,
        message="Starting",
        decisions=decisions,
        lang=lang,
        report=None,
        error=None,
        errors=[],
    )
    _run(org_id, _build)
    return state


def _fresh_preview_database(path: Path) -> None:
    path.unlink(missing_ok=True)
    c = sqlite3.connect(path)
    try:
        init_schema(c)
        c.commit()
    finally:
        c.close()


def _copy_database(source: Path, target: Path) -> None:
    """A consistent copy of a database that may be in use."""
    for suffix in ("", "-journal", "-wal", "-shm"):
        Path(str(target) + suffix).unlink(missing_ok=True)
    connect(source).close()  # brings an older database up to date first
    src, dst = sqlite3.connect(source), sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def _open_for_import(path: Path) -> sqlite3.Connection:
    c = sqlite3.connect(path, isolation_level=None, timeout=30)
    c.execute("PRAGMA foreign_keys = ON")
    return c


def snapshot(path: Path) -> dict | None:
    """The headline figures of the plan for a database: what the person will see change."""
    from . import forecasting, inventory

    use_path(path)
    cache.invalidate_path(path)
    try:
        recs = inventory.recommendations()
        counts: dict[str, int] = {}
        for r in recs:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
        c = sqlite3.connect(path)
        try:
            products = c.execute("SELECT COUNT(*) FROM products").fetchone()[0]
            locations = c.execute("SELECT COUNT(*) FROM locations").fetchone()[0]
        finally:
            c.close()
        return {
            "as_of": forecasting.as_of().isoformat(),
            "products": products,
            "locations": locations,
            "inventory_value": round(sum(r["inventory_value"] for r in recs)),
            "stockouts": counts.get("stockout", 0),
            "reorder_alerts": sum(counts.get(s, 0) for s in ("stockout", "critical", "reorder")),
            "suggested_order_value": round(sum(p["total"] for p in inventory.suggested_pos())),
        }
    except Exception:
        log.exception("Couldn't work out the plan figures for %s", path.name)
        return None
    finally:
        cache.invalidate_path(path)


def _build(org_id: int) -> None:
    state = load_state(org_id)
    folder = import_staging_dir(org_id)
    live, preview = org_db_path(org_id), preview_db_path(org_id)
    progress = _progress(org_id, 0.0, 0.5)
    sheets = _staged_sheets(org_id, progress)
    uses = import_plan.resolve_uses(state["analyses"], state["decisions"], None)
    plan = import_plan.build_plan(sheets, uses, folder, progress)
    fresh = _is_first_real_import(org_id)
    _update(org_id, progress=0.55, message="Applying the changes to a copy of your data")
    if fresh:
        _fresh_preview_database(preview)
    else:
        _copy_database(live, preview)
    c = _open_for_import(preview)
    try:
        report = import_apply.apply_plan(c, plan, import_plan.plan_files(folder)[1], uses)
    finally:
        c.close()
    extra = {
        "skipped": {str(f["use"]): f.pop("extra_skipped") for f in report["files"]},
        "incomplete": report["incomplete"],
    }
    report["uses"] = [{k: u[k] for k in ("index", "label", "kind", "headers", "header_row")} for u in uses]
    (folder / "extra.json").write_text(json.dumps(extra), encoding="utf-8")
    _update(org_id, progress=0.7, message="Working out what changes in your plan")
    before = snapshot(live)
    after = snapshot(preview)
    report["impact"] = {"before": before, "after": after}
    report["replaces_sample"] = fresh
    _update(org_id, progress=0.85, message="Checking what your data still needs")
    report["advice"] = import_advice.advice(
        preview, report["created"]["suppliers_count"], _ai_enabled(org_id), state.get("lang", "en")
    )
    _update(org_id, status="report", progress=1.0, message="Ready", report=report)


# ---------------------------------------------------------------- 3. accept, reject, undo


def reject(org_id: int) -> None:
    with _lock(org_id):
        discard(org_id)


def _backup(source: Path, target: Path) -> None:
    for suffix in ("", "-journal", "-wal", "-shm"):
        Path(str(target) + suffix).unlink(missing_ok=True)
    src, dst = sqlite3.connect(source), sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def _places_to_keep(path: Path, locations: dict) -> list[tuple]:
    """Places chosen in Settings > Locations carry over to a location with the same name after a fresh start."""
    if not path.exists():
        return []
    old = sqlite3.connect(path)
    try:
        previous = {
            r[0].lower(): r[1:]
            for r in old.execute(
                "SELECT l.name, p.label, p.country_code, p.region_code, p.lat, p.lon, p.timezone, p.news_terms, "
                "p.resolved_from, p.source, p.updated_at FROM location_places p JOIN locations l ON l.id=p.location_id"
            )
        }
    except sqlite3.Error:
        return []
    finally:
        old.close()
    return [(loc_id, *previous[name.lower()]) for name, loc_id in locations.items() if name.lower() in previous]


def accept(org_id: int, user_id: int) -> dict:
    """Apply exactly what the demo showed to the real data. All or nothing."""
    if not _lock(org_id).acquire(blocking=False):
        raise Busy("This import is already being accepted.")
    try:
        state = load_state(org_id)
        if not state or state["status"] != "report":
            raise ImportErrors(["There is no demo to accept. Upload the files again."])
        folder = import_staging_dir(org_id)
        live = org_db_path(org_id)
        fresh = _is_first_real_import(org_id)
        if fresh != state["report"]["replaces_sample"]:
            raise ImportErrors(["Your data changed while you were looking at the demo. Check the changes again."])
        plan = import_plan.load_plan(folder)
        uses = import_plan.resolve_uses(state["analyses"], state["decisions"], None)
        sales_path = import_plan.plan_files(folder)[1]
        previous_source = (users.one("SELECT data_source FROM organizations WHERE id=?", (org_id,)) or {})[
            "data_source"
        ]
        connect(live).close()
        _backup(live, undo_db_path(org_id))  # the way back
        if fresh:
            tmp = live.with_suffix(".importing")
            _fresh_preview_database(tmp)
            c = _open_for_import(tmp)
            try:
                report = import_apply.apply_plan(c, plan, sales_path, uses)
                places = _places_to_keep(live, {r[1]: r[0] for r in c.execute("SELECT id, name FROM locations")})
                c.execute("BEGIN")
                c.executemany("INSERT INTO location_places VALUES (?,?,?,?,?,?,?,?,?,?,?)", places)
                c.execute("COMMIT")
            finally:
                c.close()
            for suffix in ("-journal", "-wal", "-shm"):
                Path(str(live) + suffix).unlink(missing_ok=True)
            file_replace.replace(tmp, live)
        else:
            c = _open_for_import(live)
            try:
                report = import_apply.apply_plan(c, plan, sales_path, uses)
            finally:
                c.close()
        summary = _summary(report, state)
        with users.conn() as central:
            central.execute("UPDATE organizations SET data_source='imported' WHERE id=?", (org_id,))
            central.execute(
                "INSERT INTO import_history (org_id, user_id, created_at, summary, previous_source) VALUES (?,?,?,?,?)",
                (org_id, user_id, iso(now()), json.dumps(summary), previous_source),
            )
        cache.invalidate_path(live)
        discard(org_id)
        previous = state["report"]["totals"]
        summary["matches_demo"] = all(report["totals"][k] == previous[k] for k in previous)
        return summary
    finally:
        _lock(org_id).release()


def _summary(report: dict, state: dict) -> dict:
    return {
        "files": [f["name"] for f in state["files"]],
        "totals": report["totals"],
        "by_file": [
            {k: f[k] for k in ("label", "kind", "new", "changed", "unchanged", "skipped")} for f in report["files"]
        ],
        "created_products": report["created"]["products_count"],
        "incomplete": report["incomplete_count"],
        "as_of": report["as_of"]["after"],
        "replaced_sample": bool(state["report"] and state["report"].get("replaces_sample")),
    }


def history(org_id: int) -> list[dict]:
    with users.conn() as c:
        found = c.execute(
            "SELECT id, created_at, summary, undone_at FROM import_history WHERE org_id=? ORDER BY id DESC LIMIT ?",
            (org_id, HISTORY_SHOWN),
        ).fetchall()
    return [
        {"id": r["id"], "created_at": r["created_at"], "undone_at": r["undone_at"], **json.loads(r["summary"])}
        for r in found
    ]


def undo_available(org_id: int) -> dict | None:
    """The most recent import, if it can still be undone: not yet undone, less than 14 days old."""
    with users.conn() as c:
        last = c.execute(
            "SELECT id, created_at, undone_at FROM import_history WHERE org_id=? ORDER BY id DESC LIMIT 1", (org_id,)
        ).fetchone()
    if not last or last["undone_at"] or not undo_db_path(org_id).exists():
        return None
    created = datetime.fromisoformat(last["created_at"])
    if now() - created > timedelta(days=UNDO_DAYS):
        return None
    return {"id": last["id"], "created_at": last["created_at"], "until": iso(created + timedelta(days=UNDO_DAYS))}


def undo(org_id: int) -> dict:
    """Put the data back as it was just before the most recent import. Work done in the app since is lost."""
    with _lock(org_id):
        if (state := load_state(org_id)) and state["status"] in ("analysing", "building"):
            raise Busy("An import step is running. Wait for it to finish.")
        available = undo_available(org_id)
        if not available:
            raise ImportErrors(["There is nothing to undo. Only the latest import can be undone, for 14 days."])
        live, backup = org_db_path(org_id), undo_db_path(org_id)
        for suffix in ("-journal", "-wal", "-shm"):
            Path(str(live) + suffix).unlink(missing_ok=True)
        file_replace.replace(backup, live)
        with users.conn() as c:
            row = c.execute("SELECT previous_source FROM import_history WHERE id=?", (available["id"],)).fetchone()
            c.execute("UPDATE organizations SET data_source=? WHERE id=?", (row["previous_source"], org_id))
            c.execute("UPDATE import_history SET undone_at=? WHERE id=?", (iso(now()), available["id"]))
        cache.invalidate_path(live)
        discard(org_id)
        return {"undone": available["id"]}


# ---------------------------------------------------------------- downloads for the report


def skipped_rows(org_id: int, use_index: int) -> tuple[list[str], list[list]]:
    """Header and rows of the rows of one file that were skipped, with the reason."""
    state = load_state(org_id)
    if not state or not state["report"]:
        raise ImportErrors(["There is no report."])
    use = next((u for u in state["report"]["uses"] if u["index"] == use_index), None)
    if use is None:
        raise ImportErrors(["Unknown file."])
    folder = import_staging_dir(org_id)
    plan = import_plan.load_plan(folder)
    extra = json.loads((folder / "extra.json").read_text(encoding="utf-8"))
    rows = plan["skipped"].get(str(use_index), []) + extra["skipped"].get(str(use_index), [])
    return ["Row in the file", "Why it was skipped", *use["headers"]], rows


def incomplete_products(org_id: int) -> list[dict]:
    state = load_state(org_id)
    if not state or not state["report"]:
        raise ImportErrors(["There is no report."])
    return json.loads((import_staging_dir(org_id) / "extra.json").read_text(encoding="utf-8"))["incomplete"]


# ---------------------------------------------------------------- clean-up


def purge_expired() -> None:
    """Abandoned imports (a day old, or the organization is gone) and undo copies older than 14 days."""
    root = DATA_DIR / "imports"
    if root.exists():
        for folder in root.iterdir():
            if not folder.name.startswith("org_") or not folder.name[4:].isdigit():
                continue
            org_id = int(folder.name[4:])
            if users.one("SELECT 1 AS yes FROM organizations WHERE id=?", (org_id,)) is None:
                discard(org_id)
            else:
                load_state(org_id)  # discards it if it is too old
    orgs = DATA_DIR / "orgs"
    if orgs.exists():
        for path in orgs.glob("org_*.undo.db"):
            if time.time() - path.stat().st_mtime > UNDO_DAYS * 86400:
                path.unlink(missing_ok=True)
        for path in orgs.glob("org_*.preview.db"):
            org_id = int(path.name.split(".")[0][4:])
            if load_state(org_id) is None:
                path.unlink(missing_ok=True)
