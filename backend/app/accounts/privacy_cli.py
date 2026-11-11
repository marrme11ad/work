"""Operator command line for handling privacy requests. Run from the backend folder:

python -m app.accounts.privacy_cli privacy-requests       list verified requests waiting for you
python -m app.accounts.privacy_cli export-user EMAIL      print everything held about a person (access request)
python -m app.accounts.privacy_cli delete-user EMAIL      erase a person everywhere (deletion request)
python -m app.accounts.privacy_cli complete REQUEST_ID    mark a request as handled

Who can run it. This tool has no sign-in of its own. It works directly on the data folder, so the
computer's file permissions decide who can use it: the folder is readable only by the account that runs
the server (see security/storage.py). The tool also refuses to run as any other account, an administrator
account included, so its actions always belong to that one operating-system user.

delete-user first shows exactly what will be erased and asks you to type the address again. Nothing is
deleted before that.

Text that came from outside (what a person typed into the privacy form, names, addresses) is cleaned
before it is printed, so it cannot fake extra lines or send control codes to your terminal.
"""

import json
import os
import sys
from collections.abc import Callable

from ..database import DATA_DIR, delete_org_files
from ..security import log_safety, storage
from . import billing, users
from .users import iso, now

DETAILS_SHOWN = 60  # characters of a request's free text shown in the list


def _check_operator() -> None:
    """Stop unless the person running this is the account that owns the data folder."""
    if hasattr(os, "getuid") and DATA_DIR.exists() and DATA_DIR.stat().st_uid != os.getuid():
        raise SystemExit("Run this as the account that owns the data folder (the one that runs the server).")


def privacy_requests() -> None:
    for request in users.many("SELECT * FROM privacy_requests WHERE status='verified' ORDER BY created_at"):
        details = log_safety.clean(request["details"], max_length=DETAILS_SHOWN)
        print(
            f"#{request['id']}  {request['kind']:<10} {log_safety.clean(request['email']):<35} "
            f"received {request['created_at']}  {details}"
        )


def _places(email: str) -> list[dict]:
    """Every place the address appears: its account, and invitations or sign-ups still waiting."""
    return users.many(
        "SELECT u.id, u.org_id, u.email, u.name, u.role, u.status, u.created_at, u.email_alerts, "
        "o.name AS organization FROM users u JOIN organizations o ON o.id=u.org_id WHERE u.email=? ORDER BY u.id",
        (email,),
    )


def export_user(email: str) -> None:
    """Print what is held about a person as JSON (which also keeps control characters out of the terminal)."""
    email = email.strip().lower()
    places = _places(email)
    for place in places:
        place["consents"] = users.many(
            "SELECT kind, version, granted, created_at FROM consents WHERE user_id=? ORDER BY id", (place["id"],)
        )
    requests = users.many("SELECT id, kind, status, created_at FROM privacy_requests WHERE email=?", (email,))
    print(json.dumps(dict(accounts_and_invitations=places, privacy_requests=requests), indent=2))


def _other_active_members(place: dict) -> list[dict]:
    return users.many(
        "SELECT id, role FROM users WHERE org_id=? AND id<>? AND status='active' ORDER BY id",
        (place["org_id"], place["id"]),
    )


def _describe(place: dict) -> str:
    organization = log_safety.clean(place["organization"])
    if _other_active_members(place):
        what = "their account in" if place["status"] == "active" else "the invitation waiting in"
        return f"- {what} {organization} (the organization and its other members stay)"
    if place["status"] == "active":
        return f"- {organization} and ALL its data: this person is its only member"
    return f"- the unfinished sign-up for {organization}"


def _erase(place: dict) -> None:
    others = _other_active_members(place)
    if not others:
        # Nobody else is left to own the organization's data, so it goes too. Billing stops first:
        # if the payment provider can't be reached this raises, and nothing is deleted.
        billing.cancel_for_deletion(users.one("SELECT * FROM organizations WHERE id=?", (place["org_id"],)))
        with users.conn() as c:
            c.execute("DELETE FROM organizations WHERE id=?", (place["org_id"],))  # also its users, sessions, links
        delete_org_files(place["org_id"])
        return
    with users.conn() as c:
        c.execute("BEGIN IMMEDIATE")
        was_only_admin = place["role"] == "admin" and not any(other["role"] == "admin" for other in others)
        if place["status"] == "active" and was_only_admin:
            c.execute("UPDATE users SET role='admin' WHERE id=?", (others[0]["id"],))
            print(f"Made user #{others[0]['id']} an admin so the organization keeps one.")
        c.execute("DELETE FROM users WHERE id=?", (place["id"],))  # also their sessions and unused links


def delete_user(email: str, ask: Callable[[str], str] = input) -> None:
    email = email.strip().lower()
    places = _places(email)
    if not places:
        print("Nothing is held under that address.")
        return
    print(f"This will permanently erase, for {log_safety.clean(email)}:")
    for place in places:
        print(_describe(place))
    try:
        typed = ask("Type the email address again to go ahead: ")
    except EOFError:
        typed = ""
    if typed.strip().lower() != email:
        print("Not confirmed. Nothing was deleted.")
        return
    for place in places:
        _erase(place)
    print(f"Erased {log_safety.clean(email)}.")


def complete(request_id: str) -> None:
    if not request_id.isdigit():
        print("REQUEST_ID is the number shown by the privacy-requests command.")
        return
    with users.conn() as c:
        marked = c.execute(
            "UPDATE privacy_requests SET status='completed', completed_at=? WHERE id=? AND status='verified'",
            (iso(now()), int(request_id)),
        ).rowcount
    print(f"Request #{request_id} marked completed." if marked else f"No verified request #{request_id}.")


COMMANDS = {
    "privacy-requests": (privacy_requests, 0),
    "export-user": (export_user, 1),
    "delete-user": (delete_user, 1),
    "complete": (complete, 1),
}  # name -> (function, number of arguments)


def main(arguments: list[str]) -> int:
    command, expected = COMMANDS.get(arguments[0] if arguments else "", (None, 0))
    if not command or len(arguments) - 1 != expected:
        print(__doc__)
        return 1
    _check_operator()
    storage.restrict_to_owner(DATA_DIR)
    users.init()
    command(*arguments[1:])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
