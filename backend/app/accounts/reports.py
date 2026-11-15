"""Messages from members to the admins and managers of their organization (a shortage, damage, a delay...).

They live in the central database (see the `reports` table in users.py), not in the organization's own file,
because an undone import or the sample data replaces that whole file. Every query filters on `org_id`, so one
organization can never see or change another's messages, and every statement is fixed text with ? placeholders.
The author's name is read from `users` when listing, so it disappears with the account.
"""

from . import users
from .users import iso, now

# Every statement is written out in full: SQL text is never put together from pieces.
ONE = (
    "SELECT r.*, a.name AS author_name, a.email AS author_email, d.name AS decided_by_name, "
    "d.email AS decided_by_email FROM reports r "
    "LEFT JOIN users a ON a.id=r.created_by LEFT JOIN users d ON d.id=r.decided_by "
    "WHERE r.org_id=? AND r.id=?"
)
# One statement per filter: whose messages, and which statuses
LISTS = {
    (False, "open"): (
        "SELECT r.*, a.name AS author_name, a.email AS author_email, d.name AS decided_by_name, "
        "d.email AS decided_by_email FROM reports r "
        "LEFT JOIN users a ON a.id=r.created_by LEFT JOIN users d ON d.id=r.decided_by WHERE r.org_id=? "
        "AND r.status='open' ORDER BY r.id DESC LIMIT 500"
    ),
    (False, "closed"): (
        "SELECT r.*, a.name AS author_name, a.email AS author_email, d.name AS decided_by_name, "
        "d.email AS decided_by_email FROM reports r "
        "LEFT JOIN users a ON a.id=r.created_by LEFT JOIN users d ON d.id=r.decided_by WHERE r.org_id=? "
        "AND r.status<>'open' ORDER BY r.id DESC LIMIT 500"
    ),
    (False, "all"): (
        "SELECT r.*, a.name AS author_name, a.email AS author_email, d.name AS decided_by_name, "
        "d.email AS decided_by_email FROM reports r "
        "LEFT JOIN users a ON a.id=r.created_by LEFT JOIN users d ON d.id=r.decided_by WHERE r.org_id=? "
        " ORDER BY r.id DESC LIMIT 500"
    ),
    (True, "open"): (
        "SELECT r.*, a.name AS author_name, a.email AS author_email, d.name AS decided_by_name, "
        "d.email AS decided_by_email FROM reports r "
        "LEFT JOIN users a ON a.id=r.created_by LEFT JOIN users d ON d.id=r.decided_by WHERE r.org_id=? "
        "AND r.created_by=? AND r.status='open' ORDER BY r.id DESC LIMIT 500"
    ),
    (True, "closed"): (
        "SELECT r.*, a.name AS author_name, a.email AS author_email, d.name AS decided_by_name, "
        "d.email AS decided_by_email FROM reports r "
        "LEFT JOIN users a ON a.id=r.created_by LEFT JOIN users d ON d.id=r.decided_by WHERE r.org_id=? "
        "AND r.created_by=? AND r.status<>'open' ORDER BY r.id DESC LIMIT 500"
    ),
    (True, "all"): (
        "SELECT r.*, a.name AS author_name, a.email AS author_email, d.name AS decided_by_name, "
        "d.email AS decided_by_email FROM reports r "
        "LEFT JOIN users a ON a.id=r.created_by LEFT JOIN users d ON d.id=r.decided_by WHERE r.org_id=? "
        "AND r.created_by=? ORDER BY r.id DESC LIMIT 500"
    ),
}


class NotFound(Exception):
    pass


class NotOpen(Exception):
    """The message was already handled by someone else."""


def _present(found: dict) -> dict:
    r = dict(found)
    r["author"] = (r.pop("author_name") or r["author_email"]) if r["created_by"] else ""
    r["decided_by_name"] = (r.pop("decided_by_name") or r["decided_by_email"]) if r["decided_by"] else None
    r.pop("author_email")
    r.pop("decided_by_email")
    return r


def create(
    org_id: int,
    user_id: int,
    category: str,
    message: str,
    *,
    product_id: int | None,
    location_id: int | None,
    po_id: int | None,
    subject: str,
    proposed_on_hand: int | None,
    on_hand_before: int | None,
) -> dict:
    with users.conn() as c:
        new_id = c.execute(
            "INSERT INTO reports (org_id, created_by, category, message, product_id, location_id, po_id, subject, "
            "proposed_on_hand, on_hand_before, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                org_id,
                user_id,
                category,
                message,
                product_id,
                location_id,
                po_id,
                subject,
                proposed_on_hand,
                on_hand_before,
                iso(now()),
            ),
        ).lastrowid
    return get(org_id, new_id)


def get(org_id: int, report_id: int) -> dict:
    found = users.one(ONE, (org_id, report_id))
    if not found:
        raise NotFound
    return _present(found)


def listing(org_id: int, status: str, only_user: int | None = None) -> list[dict]:
    params = (org_id, only_user) if only_user is not None else (org_id,)
    wanted = (only_user is not None, status)
    # Picks the one fixed statement for this filter; the statement text itself is never built
    return [_present(r) for key, query in LISTS.items() if key == wanted for r in users.many(query, params)]


def count_open(org_id: int) -> int:
    return users.one("SELECT COUNT(*) AS n FROM reports WHERE org_id=? AND status='open'", (org_id,))["n"]


def claim(org_id: int, report_id: int, new_status: str, reply: str, decided_by: int) -> dict:
    """Take an open message and give it its final status, in one write transaction, so two people can't both
    handle it. Returns the message as it was before."""
    with users.conn() as c:
        c.execute("BEGIN IMMEDIATE")
        found = c.execute("SELECT * FROM reports WHERE id=? AND org_id=?", (report_id, org_id)).fetchone()
        if not found:
            raise NotFound
        if found["status"] != "open":
            raise NotOpen
        c.execute(
            "UPDATE reports SET status=?, reply=?, decided_by=?, decided_at=? "
            "WHERE id=? AND org_id=? AND status='open'",
            (new_status, reply, decided_by, iso(now()), report_id, org_id),
        )
        return dict(found)


def reopen(org_id: int, report_id: int) -> None:
    """Undo a claim, when what it was for could not be done."""
    with users.conn() as c:
        c.execute(
            "UPDATE reports SET status='open', reply='', decided_by=NULL, decided_at=NULL WHERE id=? AND org_id=?",
            (report_id, org_id),
        )
