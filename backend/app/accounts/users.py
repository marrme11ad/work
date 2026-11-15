"""Central account store: organizations, users, sessions, one-time tokens, consents, privacy requests.

Data minimisation: we keep only what the service needs. No IP addresses, user agents,
phone numbers or postal addresses are stored. Passwords are stored as scrypt hashes (see passwords.py)
and session/one-time tokens only as SHA-256 hashes.

Every query in this module is a fixed statement with ? placeholders for values. SQL text is never
built from pieces.

Who is a user. A row in `users` is 'invited' until the person proves the email address is theirs by
opening a link we emailed to it, and only then becomes 'active' (see activate_from_link). An address
signs in to one organization only, so it can be active once, but it may be waiting in other teams'
invitations at the same time. That is why inviting someone never reveals whether the address already
has an account somewhere else.
"""

import hashlib
import logging
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from ..config import RETENTION_DAYS, SESSION_DAYS, TOKEN_HOURS
from ..database import DATA_DIR, delete_org_files, org_files
from . import passwords

log = logging.getLogger("accounts")
CENTRAL_DB = DATA_DIR / "app.db"
ROLES = ("admin", "manager", "employee")
REPORT_CATEGORIES = ("shortage", "damage", "delay", "price", "other")
REPORT_STATUSES = ("open", "applied", "resolved", "rejected")

SCHEMA = """
CREATE TABLE IF NOT EXISTS organizations (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    data_source TEXT NOT NULL DEFAULT 'sample',
    plan TEXT,
    billing_interval TEXT,
    subscription_status TEXT NOT NULL DEFAULT 'none',
    subscription_started TEXT,
    current_period_end TEXT,
    cancel_at_period_end INTEGER NOT NULL DEFAULT 0
);

-- What the person told the import about a layout of columns, so the next file with the same columns needs no questions
CREATE TABLE IF NOT EXISTS import_memory (
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    signature TEXT NOT NULL,
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (org_id, signature)
);

-- Accepted imports. The most recent one can be undone for a while (see planning/import_session.py).
CREATE TABLE IF NOT EXISTS import_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id INTEGER,
    created_at TEXT NOT NULL,
    summary TEXT NOT NULL,
    previous_source TEXT NOT NULL,
    undone_at TEXT
);

-- AUTOINCREMENT: a user ID is never given to anyone else later, because organization data refers to
-- people by ID (who applied a signal, who created an adjustment).
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    email TEXT NOT NULL COLLATE NOCASE,
    name TEXT NOT NULL DEFAULT '',
    password_hash TEXT,
    role TEXT NOT NULL CHECK (role IN ('admin', 'manager', 'employee')),
    status TEXT NOT NULL CHECK (status IN ('active', 'invited')),
    created_at TEXT NOT NULL,
    email_alerts INTEGER NOT NULL DEFAULT 1,
    unsubscribe_token TEXT NOT NULL UNIQUE,
    last_digest_date TEXT
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tokens (
    token_hash TEXT PRIMARY KEY,
    purpose TEXT NOT NULL,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    ref_id INTEGER,
    expires_at TEXT NOT NULL
);

-- Proof of consent: what was agreed, which document version, when. No IP or device data.
CREATE TABLE IF NOT EXISTS consents (
    id INTEGER PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    subject TEXT,
    kind TEXT NOT NULL,
    version TEXT,
    granted INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

-- Stripe webhook events already processed (Stripe retries deliveries)
CREATE TABLE IF NOT EXISTS stripe_events (
    id TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    received_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS privacy_requests (
    id INTEGER PRIMARY KEY,
    email TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('access', 'deletion', 'correction', 'opt_out', 'other')),
    details TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK (status IN ('unverified', 'verified', 'completed', 'rejected')),
    created_at TEXT NOT NULL,
    verified_at TEXT,
    completed_at TEXT
);

-- Messages from members to the people who run the organization (a shortage, damage, a delay, a wrong price).
-- Kept here and not in the organization's own database, because an undone import or the sample data replaces
-- that whole file. The author's name is not copied: it is read from `users`, so it goes when the account does.
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    category TEXT NOT NULL CHECK (category IN ('shortage', 'damage', 'delay', 'price', 'other')),
    message TEXT NOT NULL,
    product_id INTEGER,
    location_id INTEGER,
    po_id INTEGER,
    subject TEXT NOT NULL DEFAULT '',
    proposed_on_hand INTEGER,
    on_hand_before INTEGER,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'applied', 'resolved', 'rejected')),
    reply TEXT NOT NULL DEFAULT '',
    decided_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    decided_at TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS reports_by_status ON reports(org_id, status, id);
"""


def now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


@contextmanager
def conn():
    CENTRAL_DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(CENTRAL_DB)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


# One account per email address, and one row per address in each organization (see the top of this file)
USER_INDEXES = """
CREATE UNIQUE INDEX IF NOT EXISTS users_one_account_per_email ON users(email) WHERE status='active';
CREATE UNIQUE INDEX IF NOT EXISTS users_once_per_organization ON users(org_id, email);
"""

# One-time upgrade for databases created before invitations could wait in several teams: their users
# table allowed each address only once overall and could reuse the ID of a deleted user. SQLite cannot
# change that in place, so the table is rebuilt with the same rows. The column list here is the one those
# databases have and must stay as it is; columns added to `users` in future are added after this step.
REBUILD_USERS_TABLE = """
BEGIN IMMEDIATE;
CREATE TABLE users_rebuilt (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    email TEXT NOT NULL COLLATE NOCASE,
    name TEXT NOT NULL DEFAULT '',
    password_hash TEXT,
    role TEXT NOT NULL CHECK (role IN ('admin', 'buyer', 'warehouse')),
    status TEXT NOT NULL CHECK (status IN ('active', 'invited')),
    created_at TEXT NOT NULL,
    email_alerts INTEGER NOT NULL DEFAULT 1,
    unsubscribe_token TEXT NOT NULL UNIQUE,
    last_digest_date TEXT
);
INSERT INTO users_rebuilt
    (id, org_id, email, name, password_hash, role, status, created_at, email_alerts, unsubscribe_token,
     last_digest_date)
    SELECT id, org_id, email, name, password_hash, role, status, created_at, email_alerts, unsubscribe_token,
           last_digest_date
    FROM users;
DROP TABLE users;
ALTER TABLE users_rebuilt RENAME TO users;
"""

# Columns added to the organizations table after the first release, as (column, statement that adds it).
# init() runs the statement for every column an existing database doesn't have yet.
ORGANIZATION_COLUMNS_ADDED_LATER = (
    ("stripe_customer_id", "ALTER TABLE organizations ADD COLUMN stripe_customer_id TEXT"),
    ("stripe_subscription_id", "ALTER TABLE organizations ADD COLUMN stripe_subscription_id TEXT"),
    ("first_payment_at", "ALTER TABLE organizations ADD COLUMN first_payment_at TEXT"),
    ("money_back_used", "ALTER TABLE organizations ADD COLUMN money_back_used INTEGER NOT NULL DEFAULT 0"),
    ("payment_status", "ALTER TABLE organizations ADD COLUMN payment_status TEXT"),
    ("ai_import_help", "ALTER TABLE organizations ADD COLUMN ai_import_help INTEGER NOT NULL DEFAULT 0"),
    ("ai_assistant", "ALTER TABLE organizations ADD COLUMN ai_assistant INTEGER NOT NULL DEFAULT 0"),
    ("is_demo", "ALTER TABLE organizations ADD COLUMN is_demo INTEGER NOT NULL DEFAULT 0"),
    ("demo_expires_at", "ALTER TABLE organizations ADD COLUMN demo_expires_at TEXT"),
)


# Second upgrade: the roles were admin / buyer / warehouse and became admin / manager / employee.
# Buyers become managers and warehouse staff become employees. Same rebuild, same care.
REBUILD_USERS_TABLE_NEW_ROLES = """
BEGIN IMMEDIATE;
CREATE TABLE users_rebuilt (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    email TEXT NOT NULL COLLATE NOCASE,
    name TEXT NOT NULL DEFAULT '',
    password_hash TEXT,
    role TEXT NOT NULL CHECK (role IN ('admin', 'manager', 'employee')),
    status TEXT NOT NULL CHECK (status IN ('active', 'invited')),
    created_at TEXT NOT NULL,
    email_alerts INTEGER NOT NULL DEFAULT 1,
    unsubscribe_token TEXT NOT NULL UNIQUE,
    last_digest_date TEXT
);
INSERT INTO users_rebuilt
    (id, org_id, email, name, password_hash, role, status, created_at, email_alerts, unsubscribe_token,
     last_digest_date)
    SELECT id, org_id, email, name, password_hash,
           CASE role WHEN 'buyer' THEN 'manager' WHEN 'warehouse' THEN 'employee' ELSE role END,
           status, created_at, email_alerts, unsubscribe_token, last_digest_date
    FROM users;
DROP TABLE users;
ALTER TABLE users_rebuilt RENAME TO users;
"""


def _rebuild_users_table(run_script, is_needed, what: str) -> None:
    """Run one of the rebuild scripts above (`run_script(connection)`) if `is_needed(sql of the users table)` says the table is out of date."""
    c = sqlite3.connect(CENTRAL_DB, isolation_level=None)  # we start and end the transaction ourselves
    try:
        table = c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='users'").fetchone()
        if table is None or not is_needed(table[0]):
            return
        # Sessions, links and consents point at users. With the links between tables enforced, dropping
        # the old table would delete them all, so enforcement is paused for this one connection and the
        # links are checked again before anything is saved.
        c.execute("PRAGMA foreign_keys = OFF")
        if c.execute("PRAGMA foreign_keys").fetchone()[0] != 0:
            raise RuntimeError(f"Could not prepare the {what}")
        try:
            run_script(c)
            if c.execute("PRAGMA foreign_key_check").fetchall():
                raise RuntimeError(f"The {what} would break links between tables")
            c.execute("COMMIT")
        except Exception:
            if c.in_transaction:
                c.execute("ROLLBACK")  # the database is left exactly as it was
            raise
        log.info("Ran the %s", what)
    finally:
        c.close()


def _rebuild_users_tables_if_old() -> None:
    """Bring the users table up to date, one upgrade after the other."""
    _rebuild_users_table(
        lambda c: c.executescript(REBUILD_USERS_TABLE), lambda sql: "AUTOINCREMENT" not in sql, "users table upgrade"
    )
    _rebuild_users_table(
        lambda c: c.executescript(REBUILD_USERS_TABLE_NEW_ROLES),
        lambda sql: "'buyer'" in sql,
        "users table role upgrade",
    )


def init() -> None:
    """Create the account tables if they don't exist and bring an older database up to date."""
    with conn() as c:
        c.executescript(SCHEMA)
        existing = {r["name"] for r in c.execute("SELECT name FROM pragma_table_info('organizations')")}
        for column, add_column in ORGANIZATION_COLUMNS_ADDED_LATER:
            if column not in existing:
                c.execute(add_column)
    _rebuild_users_tables_if_old()
    with conn() as c:
        c.executescript(USER_INDEXES)


def one(sql, params=()) -> dict | None:
    with conn() as c:
        r = c.execute(sql, params).fetchone()
        return dict(r) if r else None


def many(sql, params=()) -> list[dict]:
    with conn() as c:
        return [dict(r) for r in c.execute(sql, params).fetchall()]


# ---------------------------------------------------------------- one-time tokens


def _hash_token(token: str) -> str:
    """Tokens are long random strings, so a plain SHA-256 hash is enough to keep them useless if the database leaks."""
    return hashlib.sha256(token.encode()).hexdigest()


def create_token(purpose: str, user_id: int | None = None, ref_id: int | None = None) -> str:
    token = secrets.token_urlsafe(32)
    expires = now() + timedelta(hours=TOKEN_HOURS[purpose])
    with conn() as c:
        c.execute("INSERT INTO tokens VALUES (?,?,?,?,?)", (_hash_token(token), purpose, user_id, ref_id, iso(expires)))
    return token


def use_token(token: str, purpose: str) -> dict | None:
    """Use up a one-time token. Returns its row if it was valid, else None.

    Finding and deleting happen in one write transaction, so a link opened twice at the same moment
    still works only once."""
    h = _hash_token(token)
    with conn() as c:
        c.execute("BEGIN IMMEDIATE")
        r = c.execute("SELECT * FROM tokens WHERE token_hash=? AND purpose=?", (h, purpose)).fetchone()
        if not r:
            return None
        c.execute("DELETE FROM tokens WHERE token_hash=?", (h,))
        return dict(r) if r["expires_at"] >= iso(now()) else None


def peek_token(token: str, purpose: str) -> dict | None:
    """Look at a one-time token without using it up. Returns its row if valid, else None."""
    r = one("SELECT * FROM tokens WHERE token_hash=? AND purpose=?", (_hash_token(token), purpose))
    return r if r and r["expires_at"] >= iso(now()) else None


def revoke_tokens(purpose: str, user_id: int) -> None:
    """Cancel every unused link of one kind for one person, so an older email can't be used later."""
    with conn() as c:
        c.execute("DELETE FROM tokens WHERE purpose=? AND user_id=?", (purpose, user_id))


# ---------------------------------------------------------------- sessions


def create_session(user_id: int, hours: int | None = None) -> str:
    token = secrets.token_urlsafe(32)
    expires = now() + (timedelta(hours=hours) if hours else timedelta(days=SESSION_DAYS))
    with conn() as c:
        c.execute("INSERT INTO sessions VALUES (?,?,?)", (_hash_token(token), user_id, iso(expires)))
    return token


def user_for_session(token: str) -> dict | None:
    return one(
        """
        SELECT u.*, o.name AS org_name, o.data_source, o.is_demo, o.ai_assistant FROM sessions s
        JOIN users u ON u.id=s.user_id JOIN organizations o ON o.id=u.org_id
        WHERE s.token_hash=? AND s.expires_at > ? AND u.status='active'""",
        (_hash_token(token), iso(now())),
    )


def end_session(token: str) -> None:
    with conn() as c:
        c.execute("DELETE FROM sessions WHERE token_hash=?", (_hash_token(token),))


def end_all_sessions(user_id: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))


# ---------------------------------------------------------------- users & orgs


def public_user(u: dict) -> dict:
    keep = (
        "id",
        "org_id",
        "email",
        "name",
        "role",
        "status",
        "created_at",
        "email_alerts",
        "org_name",
        "data_source",
        "is_demo",
        "ai_assistant",
    )
    return {k: u[k] for k in keep if k in u}


def _insert_org(c: sqlite3.Connection, name: str) -> int:
    """Add an organization inside the caller's write transaction.

    IDs are never reused: an organization's database file is named after its ID, and a deleted
    organization's file (or a cache entry for it) must never be mistaken for a new one's."""
    last = c.execute("SELECT value FROM app_settings WHERE key='last_org_id'").fetchone()
    top = c.execute("SELECT COALESCE(MAX(id), 0) FROM organizations").fetchone()[0]
    org_id = max(int(last["value"]) if last else 0, top) + 1
    c.execute("INSERT INTO organizations (id, name, created_at) VALUES (?,?,?)", (org_id, name, iso(now())))
    c.execute("INSERT OR REPLACE INTO app_settings VALUES ('last_org_id', ?)", (str(org_id),))
    return org_id


def _insert_user(
    c: sqlite3.Connection, org_id: int, email: str, role: str, name: str, password_hash: str | None
) -> int:
    """Add a person inside the caller's transaction: 'active' with a password, otherwise 'invited'."""
    return c.execute(
        "INSERT INTO users (org_id, email, name, password_hash, role, status, created_at, unsubscribe_token) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (
            org_id,
            email.strip().lower(),
            name.strip(),
            password_hash,
            role,
            "active" if password_hash else "invited",
            iso(now()),
            secrets.token_urlsafe(24),
        ),
    ).lastrowid


def create_org(name: str) -> int:
    with conn() as c:
        c.execute("BEGIN IMMEDIATE")
        return _insert_org(c, name)


def create_user(org_id: int, email: str, role: str, name: str = "", password: str | None = None) -> int:
    """Add a person to an organization. Raises sqlite3.IntegrityError if the address is already in it."""
    password_hash = passwords.hash_password(password) if password else None  # slow on purpose: before the transaction
    with conn() as c:
        return _insert_user(c, org_id, email, role, name, password_hash)


# ---------------------------------------------------------------- becoming a user
# Sign-ups and invitations both wait as an 'invited' row until the emailed link is used.

UNFINISHED_SIGNUP_SQL = """
    SELECT u.id, u.org_id FROM users u
    WHERE u.email=? AND u.status='invited'
      AND NOT EXISTS (SELECT 1 FROM users member WHERE member.org_id=u.org_id AND member.status='active')"""


class LinkInvalid(Exception):
    """The emailed link is unknown, expired or already used, or nothing is waiting for it any more."""


class AddressHasAccount(Exception):
    """The email address already signs in to an organization, so it cannot become active in another."""


def has_account(email: str) -> bool:
    return one("SELECT 1 AS yes FROM users WHERE email=? AND status='active'", (email,)) is not None


def start_signup(company: str, name: str, email: str) -> int:
    """Remember a sign-up that waits for its emailed link to be used, and return the waiting user's ID.

    A new organization with no active member is exactly that: an unfinished sign-up. Nobody has proven
    the address is theirs yet, so when the same address signs up again the newest details replace the
    earlier ones instead of piling up."""
    with conn() as c:
        c.execute("BEGIN IMMEDIATE")
        waiting = c.execute(UNFINISHED_SIGNUP_SQL, (email,)).fetchone()
        if waiting is None:
            return _insert_user(c, _insert_org(c, company), email, "admin", name, None)
        c.execute("UPDATE organizations SET name=?, created_at=? WHERE id=?", (company, iso(now()), waiting["org_id"]))
        c.execute("UPDATE users SET name=? WHERE id=?", (name, waiting["id"]))
        return waiting["id"]


def activate_from_link(token: str, purpose: str, password_hash: str, name: str | None = None) -> dict:
    """Make the invited person an emailed link belongs to an active user, and use the link up.

    Checking the link, checking the address is still free, activating and deleting the link all happen in
    one write transaction: either the account becomes active and the link stops working, or nothing changes.
    Returns the user's id, org_id and email."""
    with conn() as c:
        c.execute("BEGIN IMMEDIATE")
        link = c.execute(
            "SELECT user_id, expires_at FROM tokens WHERE token_hash=? AND purpose=?", (_hash_token(token), purpose)
        ).fetchone()
        person = (
            link and c.execute("SELECT id, org_id, email, status FROM users WHERE id=?", (link["user_id"],)).fetchone()
        )
        if not person or person["status"] != "invited" or link["expires_at"] < iso(now()):
            raise LinkInvalid
        if c.execute("SELECT 1 FROM users WHERE email=? AND status='active'", (person["email"],)).fetchone():
            raise AddressHasAccount  # the link stays usable, in case the person deletes the other account
        if name is not None:
            c.execute("UPDATE users SET name=? WHERE id=?", (name, person["id"]))
        c.execute("UPDATE users SET password_hash=?, status='active' WHERE id=?", (password_hash, person["id"]))
        c.execute("DELETE FROM tokens WHERE user_id=? AND purpose=?", (person["id"], purpose))
        return dict(person)


# ---------------------------------------------------------------- team rules
# Each rule is checked and applied inside one write transaction ("BEGIN IMMEDIATE"), so two requests
# arriving at the same moment cannot both pass the check and leave an organization without an admin.


class RuleBroken(Exception):
    """A team change was refused. The message is written for the person who asked for it."""


class NotFound(RuleBroken):
    pass


def _active_admins(c, org_id: int) -> int:
    counted = c.execute(
        "SELECT COUNT(*) AS n FROM users WHERE org_id=? AND role='admin' AND status='active'", (org_id,)
    ).fetchone()
    return counted["n"]


def change_role(org_id: int, user_id: int, new_role: str) -> None:
    with conn() as c:
        c.execute("BEGIN IMMEDIATE")
        member = c.execute("SELECT role, status FROM users WHERE id=? AND org_id=?", (user_id, org_id)).fetchone()
        if not member:
            raise NotFound("User not found")
        losing_an_admin = member["role"] == "admin" and member["status"] == "active" and new_role != "admin"
        if losing_an_admin and _active_admins(c, org_id) <= 1:
            raise RuleBroken("There must be at least one admin")
        c.execute("UPDATE users SET role=? WHERE id=?", (new_role, user_id))


def remove_member(org_id: int, user_id: int, by_role: str = "admin") -> None:
    """Remove someone else from the organization. Their sessions and unused links go with them.

    A manager may only remove employees; the check is inside the transaction with the others."""
    with conn() as c:
        c.execute("BEGIN IMMEDIATE")
        member = c.execute("SELECT role, status FROM users WHERE id=? AND org_id=?", (user_id, org_id)).fetchone()
        if not member:
            raise NotFound("User not found")
        if by_role != "admin" and member["role"] != "employee":
            raise RuleBroken("Managers can only remove employees")
        if member["role"] == "admin" and member["status"] == "active" and _active_admins(c, org_id) <= 1:
            raise RuleBroken("There must be at least one admin")
        c.execute("DELETE FROM users WHERE id=?", (user_id,))


def delete_own_account(user: dict) -> None:
    """Delete the signed-in person's account, unless that would leave the organization empty or without an admin."""
    with conn() as c:
        c.execute("BEGIN IMMEDIATE")
        others = c.execute(
            "SELECT COUNT(*) AS n FROM users WHERE org_id=? AND id<>? AND status='active'", (user["org_id"], user["id"])
        ).fetchone()["n"]
        if not others:
            raise RuleBroken(
                "You're the only member of this organization. Delete the organization instead "
                "(Settings > Organization); that removes your account and all its data."
            )
        if user["role"] == "admin" and _active_admins(c, user["org_id"]) <= 1:
            raise RuleBroken("You're the only admin. Make another member an admin first.")
        c.execute("DELETE FROM users WHERE id=?", (user["id"],))


def record_consent(
    kind: str, granted: bool, version: str | None = None, user_id: int | None = None, subject: str | None = None
) -> None:
    with conn() as c:
        c.execute(
            "INSERT INTO consents (user_id, subject, kind, version, granted, created_at) VALUES (?,?,?,?,?,?)",
            (user_id, subject, kind, version, int(granted), iso(now())),
        )


def purge_expired() -> None:
    """Retention clean-up: expired sessions and links, old privacy requests, sign-ups that were never finished."""
    t = iso(now())
    unfinished_before = iso(now() - timedelta(days=RETENTION_DAYS["unfinished_signups"]))
    with conn() as c:
        # A sign-up becomes a real organization when its emailed link is used. Until then it has no
        # active member and no data, and after a couple of days it is forgotten.
        unfinished = [
            r["id"]
            for r in c.execute(
                "SELECT id FROM organizations WHERE is_demo=0 AND created_at < ? "
                "AND id NOT IN (SELECT org_id FROM users WHERE status='active')",
                (unfinished_before,),
            )
        ]
        c.executemany("DELETE FROM organizations WHERE id=?", [(org_id,) for org_id in unfinished])
        c.execute("DELETE FROM sessions WHERE expires_at < ?", (t,))
        c.execute("DELETE FROM tokens WHERE expires_at < ?", (t,))
        c.execute(
            "DELETE FROM privacy_requests WHERE status='unverified' AND created_at < ?",
            (iso(now() - timedelta(days=RETENTION_DAYS["unverified_privacy_requests"])),),
        )
        c.execute(
            "DELETE FROM privacy_requests WHERE status IN ('completed', 'rejected') AND completed_at < ?",
            (iso(now() - timedelta(days=RETENTION_DAYS["privacy_requests"])),),
        )
    for org_id in unfinished:
        delete_org_files(org_id)
    delete_leftover_org_files()


def delete_leftover_org_files() -> int:
    """Remove data files that belong to no organization. Returns how many were removed.

    Deleting an organization removes its files at once. This sweep is the safety net behind that: a
    request or a background check that was still running at that moment could have created a file again.
    An organization's row always exists before its files and its ID is never reused, so a file whose
    organization cannot be found (checked again for each file, just before deleting) is always a leftover."""
    removed = 0
    for org_id, path in org_files():
        if one("SELECT 1 AS yes FROM organizations WHERE id=?", (org_id,)) is None:
            path.unlink(missing_ok=True)
            removed += 1
    if removed:
        log.info("Removed %d leftover data files of deleted organizations", removed)
    return removed
