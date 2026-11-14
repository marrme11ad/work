"""Settings that are not secret: the site configuration file and environment variables.

API keys and passwords are not read here. They live in security/credentials.py.

- site_config.json: business details, prices, policy versions. Much of it is shown on public pages,
  so never put a key or password in it.
- Environment variables: the public address, the email server, feature switches and timings.
"""

import json
import os
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

CONFIG_PATH = Path(os.environ.get("SCM_SITE_CONFIG", Path(__file__).resolve().parent.parent / "site_config.json"))

SESSION_COOKIE = "scm_session"
SESSION_DAYS = 14
# How long each kind of emailed link works
TOKEN_HOURS = {"signup": 24, "invite": 72, "reset": 1, "privacy_verify": 48}
# "outbox" is the development-only folder of saved emails: kept no longer than the longest-lived link
RETENTION_DAYS = {"privacy_requests": 730, "unverified_privacy_requests": 30, "outbox": 3, "unfinished_signups": 2}
LOCAL_DEVELOPMENT_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})

# Email: set SMTP_HOST and friends in production (the password is the SMTP_PASSWORD secret).
# Without SMTP_HOST, and only in local development, emails are written to data/outbox/ instead of sent.
SMTP_HOST = os.environ.get("SMTP_HOST", "")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", "")
MAIL_FROM = os.environ.get("MAIL_FROM", "")

DIGEST_HOUR = int(os.environ.get("DIGEST_HOUR", "7"))
SCHEDULER_ENABLED = os.environ.get("SCM_DISABLE_SCHEDULER", "") != "1"
# Which pages this server sends: "web" (the website and the desktop app, frontend/dist) or "mobile" (the phone
# app, frontend/dist-mobile). app/mobile.py sets "mobile"; everything else about the two servers is the same.
FRONTEND = "mobile" if os.environ.get("SCM_FRONTEND") == "mobile" else "web"
# Largest data import an admin may upload, in megabytes (see security/request_guards.py)
MAX_IMPORT_MB = int(os.environ.get("MAX_IMPORT_MB", "100"))
# The same in a demo, where anyone can try an import without an account
DEMO_MAX_IMPORT_MB = int(os.environ.get("DEMO_MAX_IMPORT_MB", "20"))


@lru_cache
def site() -> dict:
    """The site configuration, with the public address and analytics domain taken from the environment if set."""
    with open(CONFIG_PATH, encoding="utf-8") as f:
        settings = json.load(f)
    settings.pop("_readme", None)
    settings["public_url"] = os.environ.get("PUBLIC_URL", settings["public_url"]).rstrip("/")
    analytics = settings["analytics"]
    if os.environ.get("PLAUSIBLE_DOMAIN"):
        analytics["domain"] = os.environ["PLAUSIBLE_DOMAIN"]
    # Page visits are reported by our own code to this address. No script from the analytics provider is
    # ever loaded, so the provider can never run code inside the application.
    if urlsplit(analytics.get("events_url", "")).scheme != "https":
        analytics["enabled"] = False
    return settings


def is_https() -> bool:
    return site()["public_url"].startswith("https://")


def is_local_development() -> bool:
    """True while the public address is this computer itself. A few conveniences exist only then:
    emails saved to a folder instead of sent, and trying a plan without a payment provider."""
    return urlsplit(site()["public_url"]).hostname in LOCAL_DEVELOPMENT_HOSTS


def mail_sender() -> str:
    return MAIL_FROM or f"{site()['product_name']} <no-reply@localhost>"
