"""Try-it-now demo: anyone can explore the app without signing up.

Each visitor gets a private organization with freshly generated sample data and a session that lasts
DEMO_HOURS. The organization is deleted when the visitor ends the demo or the time runs out, so one
visitor's changes never reach another. Features that email people, take payment, invite members or upload
files are switched off (api.dependencies.no_demo). Nothing about the visitor is stored: the demo user has a random
placeholder address, no password and email alerts off.
"""

import logging
import os
import secrets
import threading
import time
from datetime import timedelta

from ..database import connect, org_db_path
from ..planning import cache, sample_data
from ..signals import monitor
from . import users
from .users import iso, now

log = logging.getLogger("demo")
DEMO_HOURS = 24
ENABLED = os.environ.get("SCM_DISABLE_DEMO", "") != "1"
MAX_ACTIVE = int(os.environ.get("DEMO_MAX_ACTIVE", "300"))  # disk guard: each demo is about 4 MB


class DemoUnavailable(Exception):
    pass


def start() -> str:
    """Create a demo organization and return a session token for its visitor."""
    purge_expired()
    if users.one("SELECT COUNT(*) AS n FROM organizations WHERE is_demo=1")["n"] >= MAX_ACTIVE:
        raise DemoUnavailable("The demo is busy right now. Please try again in a few minutes.")
    org_id = users.create_org("Demo Company")
    user_id = users.create_user(org_id, f"demo-{secrets.token_hex(8)}@demo.invalid", "admin", "Demo visitor")
    with users.conn() as c:
        c.execute(
            "UPDATE organizations SET is_demo=1, demo_expires_at=? WHERE id=?",
            (iso(now() + timedelta(hours=DEMO_HOURS)), org_id),
        )
        c.execute("UPDATE users SET status='active', email_alerts=0 WHERE id=?", (user_id,))
    org_db_path(org_id).unlink(missing_ok=True)  # never start from a leftover file
    c = connect(org_db_path(org_id))
    sample_data.load(c)
    c.close()
    if monitor.ENABLED:  # fill the Signals page straight away instead of at the next hourly check
        threading.Thread(target=monitor.run_for_org, args=(org_id,), daemon=True).start()
    return users.create_session(user_id, hours=DEMO_HOURS)


def end(org_id: int) -> None:
    """Delete a demo organization and its data. Does nothing for real organizations."""
    with users.conn() as c:
        if not c.execute("DELETE FROM organizations WHERE id=? AND is_demo=1", (org_id,)).rowcount:
            return  # cascades to the demo user and its sessions
    path = org_db_path(org_id)

    def remove():
        for _ in range(120):  # a signal check may still be writing to it
            if not monitor.is_running(org_id):
                break
            time.sleep(1)
        path.unlink(missing_ok=True)
        cache.invalidate_path(path)

    if monitor.is_running(org_id):
        threading.Thread(target=remove, daemon=True).start()
    else:
        remove()


def purge_expired() -> int:
    expired = users.many("SELECT id FROM organizations WHERE is_demo=1 AND demo_expires_at < ?", (iso(now()),))
    for org in expired:
        try:
            end(org["id"])
        except Exception:
            log.exception("Couldn't delete expired demo organization %s", org["id"])
    return len(expired)
