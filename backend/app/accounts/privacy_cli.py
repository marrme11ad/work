"""Operator command line for handling privacy requests. Run from the backend folder:

python -m app.accounts.privacy_cli privacy-requests       list verified requests waiting for you
python -m app.accounts.privacy_cli export-user EMAIL      print everything held about a person (access request)
python -m app.accounts.privacy_cli delete-user EMAIL      erase a person's account (deletion request)
python -m app.accounts.privacy_cli complete REQUEST_ID    mark a request as handled
"""

import json
import sys

from ..database import DATA_DIR, org_db_path
from ..security import storage
from . import billing, users
from .users import iso, now


def privacy_requests() -> None:
    for request in users.many("SELECT * FROM privacy_requests WHERE status='verified' ORDER BY created_at"):
        print(
            f"#{request['id']}  {request['kind']:<10} {request['email']:<35} received {request['created_at']}  "
            f"{request['details'][:60]}"
        )


def export_user(email: str) -> None:
    email = email.strip().lower()
    user = users.one(
        "SELECT id, org_id, email, name, role, status, created_at, email_alerts FROM users WHERE email=?", (email,)
    )
    consents = (
        users.many("SELECT kind, version, granted, created_at FROM consents WHERE user_id=?", (user["id"],))
        if user
        else []
    )
    requests = users.many("SELECT id, kind, status, created_at FROM privacy_requests WHERE email=?", (email,))
    print(json.dumps(dict(user=user, consents=consents, privacy_requests=requests), indent=2))


def delete_user(email: str) -> None:
    email = email.strip().lower()
    user = users.one("SELECT * FROM users WHERE email=?", (email,))
    if not user:
        print("No account with that email.")
        return
    others = users.many("SELECT id, role FROM users WHERE org_id=? AND id<>?", (user["org_id"], user["id"]))
    if not others:
        print("This is the only member of its organization. Deleting the organization and all its data.")
        billing.cancel_for_deletion(users.one("SELECT * FROM organizations WHERE id=?", (user["org_id"],)))
        with users.conn() as c:
            c.execute("DELETE FROM organizations WHERE id=?", (user["org_id"],))  # also deletes its users and sessions
        org_db_path(user["org_id"]).unlink(missing_ok=True)
    else:
        if user["role"] == "admin" and not any(other["role"] == "admin" for other in others):
            promoted = others[0]["id"]
            with users.conn() as c:
                c.execute("UPDATE users SET role='admin' WHERE id=?", (promoted,))
            print(f"Promoted user #{promoted} to admin so the organization keeps an admin.")
        with users.conn() as c:
            c.execute("DELETE FROM users WHERE id=?", (user["id"],))
    print(f"Deleted {email}.")


def complete(request_id: str) -> None:
    if not request_id.isdigit():
        print("REQUEST_ID is the number shown by the privacy-requests command.")
        return
    with users.conn() as c:
        c.execute(
            "UPDATE privacy_requests SET status='completed', completed_at=? WHERE id=?", (iso(now()), int(request_id))
        )
    print(f"Request #{request_id} marked completed.")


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
    storage.restrict_to_owner(DATA_DIR)
    users.init()
    command(*arguments[1:])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
