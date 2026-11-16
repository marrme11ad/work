"""A shared test account, for looking around the app without signing up. Off unless SCM_TEST_ACCOUNT=1.

Unlike the demo (accounts/demo.py), this is an ordinary organization with every feature switched on, the
way a signed-up customer sees it. It skips the emailed confirmation link, so it is only for a site that has
no real customers yet: everyone who uses it shares the same account and sees each other's changes.

Sign in with the "Skip sign-in" button on the sign-in page, or type the login "test" and the password "this".
The account is made, with sample data, the first time someone signs in to it, and made again after it is
deleted (Settings > Privacy) or the data folder is emptied.
"""

import os
import threading

from ..database import connect, delete_org_files, org_db_path
from ..planning import sample_data
from . import users

ENABLED = os.environ.get("SCM_TEST_ACCOUNT", "") == "1"
LOGIN = "test"
PASSWORD = "this"  # not a secret: anyone may use this account, and the sign-in page says so
COMPANY = "Test Company"
NAME = "Test user"

_creating = threading.Lock()  # two first clicks at once must not make two accounts


def ensure() -> int:
    """The test account's user id, creating the account (with sample data) if it doesn't exist."""
    with _creating:
        user = users.one("SELECT id FROM users WHERE email=? AND status='active'", (LOGIN,))
        if user:
            return user["id"]
        org_id = users.create_org(COMPANY)
        user_id = users.create_user(org_id, LOGIN, "admin", NAME, password=PASSWORD)
        with users.conn() as c:
            c.execute("UPDATE users SET email_alerts=0 WHERE id=?", (user_id,))  # "test" is not an email address
        delete_org_files(org_id)  # never start from a leftover file
        c = connect(org_db_path(org_id))
        sample_data.load(c)
        c.close()
        return user_id
