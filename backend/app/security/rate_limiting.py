"""Limits on how often something may be attempted, to slow down password guessing and flooding.

Each limiter counts attempts per key (an email address, a network address, an account) inside a moving
time window. Going over the limit raises TooManyAttempts, which the API turns into a "429 Too Many
Requests" response (see main.py).

Counts are kept in this process's memory, which is enough for one server process. Use a shared store
such as Redis when running several processes.

Limits per network address rely on the server seeing each visitor's real address. Behind a reverse proxy
or load balancer, start uvicorn with --proxy-headers and --forwarded-allow-ips set to the proxy's
address. Otherwise every visitor appears to come from the proxy and shares one limit.
"""

import os
import threading
import time
from collections import deque

from fastapi import Request

MINUTE = 60
HOUR = 60 * MINUTE
CLEAN_UP_EVERY = 1000  # attempts between sweeps that forget keys with no recent attempts
MAX_KEYS = 50_000  # per limiter; beyond this, new keys are refused until old ones expire


class TooManyAttempts(Exception):
    pass


class RateLimiter:
    """Allows `limit` attempts per `window_seconds` for each key."""

    def __init__(self, limit: int, window_seconds: int):
        self.limit = limit
        self.window_seconds = window_seconds
        self._attempts: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._checks_since_clean_up = 0

    def check(self, key: str) -> None:
        """Count one attempt for `key`, or raise TooManyAttempts if the limit is already used up."""
        now = time.monotonic()
        with self._lock:
            self._checks_since_clean_up += 1
            if self._checks_since_clean_up >= CLEAN_UP_EVERY:
                self._forget_idle_keys(now)
            key = key.strip().lower()
            if key not in self._attempts and len(self._attempts) >= MAX_KEYS:
                self._forget_idle_keys(now)
                if len(self._attempts) >= MAX_KEYS:  # under a flood, memory stays bounded and new keys wait
                    raise TooManyAttempts
            attempts = self._attempts.setdefault(key, deque())
            while attempts and now - attempts[0] > self.window_seconds:
                attempts.popleft()
            if len(attempts) >= self.limit:
                raise TooManyAttempts
            attempts.append(now)

    def reset(self) -> None:
        """Forget every attempt. Used by tests."""
        with self._lock:
            self._attempts.clear()

    def _forget_idle_keys(self, now: float) -> None:
        """Keep memory use bounded: drop keys whose attempts are all older than the window."""
        self._checks_since_clean_up = 0
        for key in [
            k for k, attempts in self._attempts.items() if not attempts or now - attempts[-1] > self.window_seconds
        ]:
            del self._attempts[key]


def client_address(request: Request) -> str:
    """The network address the request came from. Used only as a limiter key, never stored."""
    return request.client.host if request.client else "unknown"


# ---------------------------------------------------------------- the limits in force
# Signing in: guesses against one account, and guesses from one network address across accounts
login_per_account = RateLimiter(10, 15 * MINUTE)
login_per_address = RateLimiter(30, 15 * MINUTE)
# New accounts and demos each create a database, so they are limited per address (and demos overall)
signup_per_address = RateLimiter(10, HOUR)
demo_per_address = RateLimiter(10, HOUR)
demo_overall = RateLimiter(200, HOUR)
# Emails sent because someone asked: password resets, invitations, privacy confirmations, test digests
emails_per_recipient = RateLimiter(5, HOUR)
# Forms anyone can submit without signing in: reset requests, privacy requests, consent records
public_forms_per_address = RateLimiter(20, HOUR)
consent_records_per_address = RateLimiter(120, HOUR)
# Links from emails (reset, invitation, sign-up, unsubscribe, privacy confirmation): tries per address.
# The tokens are far too long to guess; this keeps even hopeless guessing from loading the server.
emailed_links_per_address = RateLimiter(30, 15 * MINUTE)
# Everything a signed-in person does, as a ceiling against runaway scripts
api_calls_per_user = RateLimiter(900, 5 * MINUTE)
# Requests that present a session cookie we don't recognise (expired, signed out, or made up)
unknown_sessions_per_address = RateLimiter(120, 5 * MINUTE)
# Signed-in actions that are heavy or call outside services
signal_refresh_per_organization = RateLimiter(4, HOUR)
place_search_per_user = RateLimiter(30, 10 * MINUTE)
billing_actions_per_organization = RateLimiter(20, HOUR)
data_loads_per_organization = RateLimiter(10, HOUR)
# Uploading files for an import, and accepting one. Each import takes a few steps, so this is looser than loading sample data.
imports_per_organization = RateLimiter(30, HOUR)
exports_per_user = RateLimiter(10, HOUR)
# Questions answered by the AI model per organization (planning/assistant_ai.py); past it the built-in rules answer
assistant_ai_per_organization = RateLimiter(int(os.environ.get("ASSISTANT_AI_PER_HOUR", "60")), HOUR)
# Messages members send to the organization's admins and managers, and the emails those messages cause
reports_per_user = RateLimiter(20, HOUR)
report_emails_per_organization = RateLimiter(30, HOUR)
# Messages members send to the organization's admins and managers, and the emails those messages cause
reports_per_user = RateLimiter(20, HOUR)
report_emails_per_organization = RateLimiter(30, HOUR)
