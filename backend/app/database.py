"""Per-organization SQLite databases.

Each organization's planning data lives in its own file (data/orgs/org_<id>.db), so one
customer's data can never leak into another's queries and deleting an organization is a
single file removal. The active organization is held in a context variable that the API
sets per request after authentication.
"""

import contextvars
import os
import re
import shutil
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DATA_DIR = Path(os.environ.get("SCM_DATA_DIR", Path(__file__).resolve().parent.parent / "data"))
_current_db: contextvars.ContextVar[Path | None] = contextvars.ContextVar("current_db", default=None)


def org_db_path(org_id: int) -> Path:
    return DATA_DIR / "orgs" / f"org_{org_id}.db"


def preview_db_path(org_id: int) -> Path:
    """The copy of an organization's data with an import applied, shown read-only until it is accepted."""
    return DATA_DIR / "orgs" / f"org_{org_id}.preview.db"


def undo_db_path(org_id: int) -> Path:
    """The organization's data as it was just before its most recent import."""
    return DATA_DIR / "orgs" / f"org_{org_id}.undo.db"


def import_staging_dir(org_id: int) -> Path:
    """Where the files of an import in progress wait. Removed on accept, on reject and after a day."""
    return DATA_DIR / "imports" / f"org_{org_id}"


def delete_org_files(org_id: int) -> None:
    """Remove an organization's database and anything SQLite or an interrupted import left beside it."""
    database = org_db_path(org_id)
    for base in (database, database.with_suffix(".importing"), preview_db_path(org_id), undo_db_path(org_id)):
        for suffix in ("", "-journal", "-wal", "-shm"):
            Path(str(base) + suffix).unlink(missing_ok=True)
    shutil.rmtree(import_staging_dir(org_id), ignore_errors=True)
    for path in (database, preview_db_path(org_id), undo_db_path(org_id)):
        _migrated.discard(str(path))


ORG_FILE_NAME = re.compile(r"^org_(\d+)\.(?:db|importing|preview\.db|undo\.db)(?:-journal|-wal|-shm)?$")


def org_files() -> list[tuple[int, Path]]:
    """Every file in the organizations folder, as (organization ID, path)."""
    folder = DATA_DIR / "orgs"
    found = []
    if folder.exists():
        for path in folder.iterdir():
            if named := ORG_FILE_NAME.match(path.name):
                found.append((int(named.group(1)), path))
    return found


def use_org(org_id: int) -> None:
    _current_db.set(org_db_path(org_id))


def use_path(path: Path) -> None:
    """Point the rest of this request at another database file (the read-only preview of an import)."""
    _current_db.set(path)


def current_db_path() -> Path:
    path = _current_db.get()
    if path is None:
        raise RuntimeError("No organization selected for this request")
    return path


SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS locations (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT NOT NULL CHECK (type IN ('warehouse', 'online')),
    city TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS suppliers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    country TEXT NOT NULL,
    contact_email TEXT NOT NULL,
    quoted_lead_days INTEGER NOT NULL,
    min_order_value REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY,
    sku TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    price REAL NOT NULL,
    case_pack INTEGER NOT NULL DEFAULT 1,
    primary_supplier_id INTEGER NOT NULL REFERENCES suppliers(id)
);

CREATE TABLE IF NOT EXISTS supplier_products (
    supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    unit_cost REAL NOT NULL,
    PRIMARY KEY (supplier_id, product_id)
);

CREATE TABLE IF NOT EXISTS inventory (
    product_id INTEGER NOT NULL REFERENCES products(id),
    location_id INTEGER NOT NULL REFERENCES locations(id),
    on_hand INTEGER NOT NULL,
    PRIMARY KEY (product_id, location_id)
);

CREATE TABLE IF NOT EXISTS sales (
    date TEXT NOT NULL,
    product_id INTEGER NOT NULL REFERENCES products(id),
    location_id INTEGER NOT NULL REFERENCES locations(id),
    qty INTEGER NOT NULL,
    PRIMARY KEY (date, product_id, location_id)
);
CREATE INDEX IF NOT EXISTS idx_sales_product ON sales(product_id, date);

CREATE TABLE IF NOT EXISTS purchase_orders (
    id INTEGER PRIMARY KEY,
    supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
    location_id INTEGER NOT NULL REFERENCES locations(id),
    status TEXT NOT NULL CHECK (status IN ('draft', 'ordered', 'received', 'cancelled')),
    created_date TEXT NOT NULL,
    ordered_date TEXT,
    expected_date TEXT,
    received_date TEXT,
    note TEXT,
    external_ref TEXT
);

CREATE TABLE IF NOT EXISTS po_lines (
    id INTEGER PRIMARY KEY,
    po_id INTEGER NOT NULL REFERENCES purchase_orders(id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id),
    qty INTEGER NOT NULL,
    unit_cost REAL NOT NULL,
    received_qty INTEGER,
    defect_qty INTEGER
);
"""

# Market & location signals (signals/). Kept separate so databases created before these tables existed
# get them on first connect (see `connect`).
SIGNALS_SCHEMA = """
CREATE TABLE IF NOT EXISTS location_places (
    location_id INTEGER PRIMARY KEY,
    label TEXT NOT NULL,
    country_code TEXT,
    region_code TEXT,
    lat REAL,
    lon REAL,
    timezone TEXT,
    news_terms TEXT NOT NULL DEFAULT '',
    resolved_from TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'auto' CHECK (source IN ('auto', 'manual')),
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS signals (
    id INTEGER PRIMARY KEY,
    base_key TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('news', 'weather', 'holiday', 'fx', 'fuel')),
    topic TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('low', 'medium', 'high')),
    scope TEXT NOT NULL CHECK (scope IN ('location', 'country', 'market')),
    location_id INTEGER,
    country_code TEXT,
    title TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    details TEXT NOT NULL DEFAULT '{}',
    suggestion TEXT,
    ai TEXT,
    status TEXT NOT NULL CHECK (status IN ('new', 'applied', 'dismissed', 'expired')),
    starts_on TEXT NOT NULL,
    ends_on TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    decided_by INTEGER,
    decided_at TEXT,
    notified INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_signals_key ON signals(base_key, ends_on);

CREATE TABLE IF NOT EXISTS adjustments (
    id INTEGER PRIMARY KEY,
    signal_id INTEGER,
    kind TEXT NOT NULL CHECK (kind IN ('demand', 'lead_time')),
    pct REAL NOT NULL DEFAULT 0,
    days INTEGER NOT NULL DEFAULT 0,
    location_id INTEGER,
    category TEXT,
    product_ids TEXT,
    supplier_ids TEXT,
    starts_on TEXT NOT NULL,
    ends_on TEXT NOT NULL,
    label TEXT NOT NULL,
    created_by INTEGER,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS signal_runs (
    id INTEGER PRIMARY KEY,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    created INTEGER NOT NULL DEFAULT 0,
    updated INTEGER NOT NULL DEFAULT 0,
    errors TEXT NOT NULL DEFAULT '[]'
);
"""
SCHEMA += SIGNALS_SCHEMA
_migrated: set[str] = set()


def _upgrade(conn: sqlite3.Connection) -> None:
    """Bring a database created by an older version up to date."""
    columns = {r[1] for r in conn.execute("PRAGMA table_info(purchase_orders)")}
    if columns and "external_ref" not in columns:  # the reference from the file a purchase order was imported from
        conn.execute("ALTER TABLE purchase_orders ADD COLUMN external_ref TEXT")
    if columns:
        conn.execute("CREATE INDEX IF NOT EXISTS idx_po_ref ON purchase_orders(external_ref)")
    conn.commit()


def connect(path: Path | None = None) -> sqlite3.Connection:
    path = path or current_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if str(path) not in _migrated:
        conn.executescript(SIGNALS_SCHEMA)
        _upgrade(conn)
        _migrated.add(str(path))
    return conn


@contextmanager
def get_conn(path: Path | None = None):
    conn = connect(path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)


def rows(conn: sqlite3.Connection, sql: str, params=()) -> list[dict]:
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def row(conn: sqlite3.Connection, sql: str, params=()) -> dict | None:
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None
