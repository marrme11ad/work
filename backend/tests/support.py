"""Test helpers: call the application directly (no network server) and reset shared state between tests."""

import asyncio
import json
import secrets
from dataclasses import dataclass, field

OWN_PAGE = {"X-Requested-With": "fetch"}  # the header our own pages add to every request

# ---------------------------------------------------------------- made-up values
# Nothing here is a real password, key or token. The tests use these for throw-away accounts in a
# throw-away data folder (see tests/__init__.py). Each value is put together from pieces when the
# tests run, so tools that search code for leaked secrets find nothing they could mistake for a real
# one. Take made-up values from here instead of typing new ones into a test
# (tests/test_no_secrets_in_source.py checks this).
PASSWORD = "-".join(("Correct", "Horse", "9"))
OTHER_PASSWORD = "-".join(("Another", "Horse", "10"))
WRONG_PASSWORD = "-".join(("Wrong", "Password", "1"))
WEAK_PASSWORD = "".join(("all", "lowercase", "1"))  # breaks the password rules: no upper-case letter
STRIPE_TEST_KEY = "_".join(("sk", "test", "0123456789abcdefghij"))
STRIPE_LIVE_KEY = "_".join(("sk", "live", "x" * 24))
STRIPE_WEBHOOK_SECRET = "_".join(("whsec", "test", "0123456789abcdef"))
OTHER_WEBHOOK_SECRET = "_".join(("whsec", "someone", "elses"))
API_KEY = "-".join(("made", "up", "api", "key", "123456"))
OTHER_API_KEY = "-".join(("another", "made", "up", "api", "key"))


def made_up_token() -> str:
    """A random token shaped like the ones in emailed links. New on every call."""
    return secrets.token_urlsafe(32)


@dataclass
class Reply:
    status: int
    headers: dict[str, str]
    body: bytes
    cookies: dict[str, str] = field(default_factory=dict)

    def json(self):
        return json.loads(self.body)


async def _run(app, scope: dict, chunks: list[bytes]) -> Reply:
    pending = list(chunks) or [b""]
    sent = []

    async def receive():
        if pending:
            chunk = pending.pop(0)
            return {"type": "http.request", "body": chunk, "more_body": bool(pending)}
        await asyncio.sleep(3600)  # the "browser" stays connected until the reply is complete
        return {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)

    await app(scope, receive, send)
    start = next(m for m in sent if m["type"] == "http.response.start")
    headers, cookies = {}, {}
    for name, value in start["headers"]:
        name, value = name.decode().lower(), value.decode()
        if name == "set-cookie":
            cookie_name, _, rest = value.partition("=")
            cookies[cookie_name] = rest.split(";")[0]
        headers[name] = value
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return Reply(start["status"], headers, body, cookies)


def call(
    method: str,
    path: str,
    *,
    headers: dict | None = None,
    json_body=None,
    body: bytes | None = None,
    chunks: list[bytes] | None = None,
    cookies: dict | None = None,
    client: str = "203.0.113.10",
) -> Reply:
    """Send one request to the application. `chunks` sends a body in pieces without declaring its length."""
    from app.main import app

    path, _, query = path.partition("?")
    all_headers = {"host": "testserver", **{k.lower(): v for k, v in (headers or {}).items()}}
    if json_body is not None:
        body = json.dumps(json_body).encode()
        all_headers.setdefault("content-type", "application/json")
    if body is not None:
        all_headers["content-length"] = str(len(body))
    if cookies:
        all_headers["cookie"] = "; ".join(f"{k}={v}" for k, v in cookies.items())
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": query.encode(),
        "root_path": "",
        "headers": [(k.encode(), v.encode()) for k, v in all_headers.items()],
        "client": (client, 50000),
        "server": ("testserver", 80),
    }
    return asyncio.run(_run(app, scope, chunks if chunks is not None else [body or b""]))


def settle() -> None:
    """Wait until the work that requests leave for the background (looking up accounts, emails) is done."""
    from app.api import auth, reports

    auth.after_answering.wait_until_idle()
    reports.after_answering.wait_until_idle()


def fresh_state() -> None:
    """Start a test from a clean slate: no accounts, no organization data, no emails, no rate limit used up."""
    from app.accounts import users
    from app.database import org_files
    from app.notifications import mailer
    from app.security import rate_limiting

    settle()
    users.init()
    with users.conn() as c:
        c.execute("DELETE FROM organizations")  # also deletes users, sessions and tokens
        c.execute("DELETE FROM consents")
        c.execute("DELETE FROM privacy_requests")
        c.execute("DELETE FROM stripe_events")
    for _, data_file in org_files():
        data_file.unlink()
    if mailer.OUTBOX.exists():
        for saved_email in mailer.OUTBOX.glob("*.eml"):
            saved_email.unlink()
    for limiter in vars(rate_limiting).values():
        if isinstance(limiter, rate_limiting.RateLimiter):
            limiter.reset()


def emails_to(address: str) -> list[dict]:
    """The emails "sent" to an address (tests save them to a folder instead), newest first."""
    from app.notifications import outbox

    settle()
    return [saved for saved in outbox.newest(50) if saved["to"] == address]


def emailed_token(address: str, page: str) -> str:
    """The token in the newest email to `address` whose link opens `page`, for example "finish-signup"."""
    for saved in emails_to(address):
        for link in saved["links"]:
            if f"/#/{page}/" in link:
                return link.rsplit("/", 1)[1]
    raise AssertionError(f"No email with a {page} link was sent to {address}")


def sign_up(email: str = "owner@example.com", password: str = PASSWORD, company: str = "Test Company") -> dict:
    """Create an account the way a person does (ask, open the emailed link, choose a password).
    Returns its session cookie."""
    asked = call(
        "POST", "/api/auth/signup", headers=OWN_PAGE, json_body=dict(company=company, name="Test Owner", email=email)
    )
    assert asked.status == 200, asked.body
    finished = call(
        "POST",
        "/api/auth/finish-signup",
        headers=OWN_PAGE,
        json_body=dict(
            token=emailed_token(email, "finish-signup"), password=password, accept_terms=True, confirm_age=True
        ),
    )
    assert finished.status == 200, finished.body
    return finished.cookies
