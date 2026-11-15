"""The phone app's server: the same API and data as the website, serving the phone app's pages instead.

Run with:  npm run start:mobile   (http://localhost:8001; the website stays on http://localhost:8000)

Both servers use the same data folder, accounts and sessions, so signing in on one signs you in on the other on
this computer. Background jobs (digests, signal checks, clean-up) run only in the website's server, so they never
run twice.
"""

import os

os.environ["SCM_FRONTEND"] = "mobile"
os.environ.setdefault("SCM_DISABLE_SCHEDULER", "1")

from .main import app  # noqa: E402  (the settings above must be in place before the app is built)

__all__ = ["app"]
