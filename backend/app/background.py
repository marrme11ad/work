"""Background jobs: hourly upkeep plus the daily digest, and the market & location signal checks."""

import logging
import threading
import time
from datetime import datetime

from .accounts import demo, users
from .config import DIGEST_HOUR
from .notifications import mailer, stock_digest
from .planning import import_session
from .signals import monitor

log = logging.getLogger("background")


def _upkeep_loop():
    """Every 10 minutes: retention clean-up, expired demos, and the daily digest once DIGEST_HOUR has passed."""
    while True:
        try:
            users.purge_expired()
            demo.purge_expired()
            mailer.purge_outbox()
            import_session.purge_expired()
            if datetime.now().hour >= DIGEST_HOUR:
                n = stock_digest.run_due_digests()
                if n:
                    log.info("Sent %d stock alert digests", n)
        except Exception:
            log.exception("Upkeep tick failed")
        time.sleep(600)


def start() -> None:
    threading.Thread(target=_upkeep_loop, name="upkeep", daemon=True).start()
    monitor.start_scheduler()
