"""Checks applied to every HTTP request and security headers added to every response.

Forged requests (CSRF). A page on another website could make a visitor's browser send a request here with
the visitor's session cookie attached. Two checks stop that for every request that changes something:
our own pages add a header that other sites cannot add, and the browser's Origin header, when present,
must name this site.

Oversized requests. A request body is refused before it is read into memory if it is larger than the
limit. Only people allowed to import data may send large uploads.

Browser protections. Response headers tell the browser to run only our own scripts (no script from any
other site, not even an analytics provider's), never show the app inside another site's frame, never
guess file types and, on HTTPS, always come back over HTTPS.
"""

from collections.abc import Callable
from urllib.parse import urlsplit

from fastapi import Request, Response

from ..config import FRONTEND, LOCAL_DEVELOPMENT_HOSTS, is_https, site

STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
# Called by other systems instead of by our own pages, and verified in another way: a mail program's
# one-click unsubscribe (RFC 8058) carries an unguessable token, and Stripe signs its webhooks.
CSRF_EXEMPT_PATHS = ("/api/email/one-click/", "/api/billing/webhook")
OWN_PAGES_HEADER = "x-requested-with"
OWN_PAGES_HEADER_VALUE = "fetch"

DEFAULT_MAX_REQUEST_BYTES = 1024 * 1024


# ---------------------------------------------------------------- forged requests


def _origin_host(origin: str) -> str | None:
    """The host name in an Origin header, or None if the header is not a well-formed web origin."""
    parts = urlsplit(origin)
    try:
        port_is_a_number = parts.port is None or parts.port > 0  # reading .port raises ValueError if it isn't
    except ValueError:
        return None
    well_formed = parts.scheme in ("http", "https") and not (
        parts.username or parts.path or parts.query or parts.fragment
    )
    return parts.hostname if well_formed and port_is_a_number else None


def _is_own_origin(origin: str, request: Request) -> bool:
    """True if the browser's Origin header names this site."""
    sent, own = urlsplit(origin), urlsplit(site()["public_url"])
    if (sent.scheme, sent.netloc) == (own.scheme, own.netloc):
        return True
    if sent.netloc and sent.netloc == request.headers.get("host", ""):
        return True
    # Local development only: the live-reload server runs on another port of this computer and forwards
    # requests here. This never applies to a site whose public address is a real host name.
    return own.hostname in LOCAL_DEVELOPMENT_HOSTS and _origin_host(origin) in LOCAL_DEVELOPMENT_HOSTS


def forgery_problem(request: Request) -> str | None:
    """Why a request looks like it was sent by another website, or None if it is fine."""
    path = request.url.path
    if (
        request.method not in STATE_CHANGING_METHODS
        or not path.startswith("/api/")
        or path.startswith(CSRF_EXEMPT_PATHS)
    ):
        return None
    if request.headers.get(OWN_PAGES_HEADER) != OWN_PAGES_HEADER_VALUE:
        return "Missing request header"
    origin = request.headers.get("origin")
    if origin and not _is_own_origin(origin, request):
        return "This request came from another website"
    return None


# ---------------------------------------------------------------- response headers


# No other site may show these pages in a frame. The phone app may frame itself: on a wide screen it shows itself
# inside a phone-sized frame (frontend/src/mobile/PhoneFrame.tsx).
FRAME_ANCESTORS = "'self'" if FRONTEND == "mobile" else "'none'"
FRAME_OPTIONS = "SAMEORIGIN" if FRONTEND == "mobile" else "DENY"


def _content_security_policy() -> str:
    """Only our own files may load and only our own scripts may run.

    The one outside address a page may contact is the analytics provider's, and only to send it a page
    name after the visitor agreed (see frontend/src/utils/analytics.ts). Nothing is ever loaded from it."""
    analytics = site()["analytics"]
    analytics_origin = ""
    if analytics["enabled"]:
        events = urlsplit(analytics["events_url"])
        analytics_origin = f" {events.scheme}://{events.netloc}"
    return (
        f"default-src 'self'; script-src 'self'; connect-src 'self'{analytics_origin}; "
        "img-src 'self' data:; style-src 'self' 'unsafe-inline'; font-src 'self'; object-src 'none'; "
        f"frame-ancestors {FRAME_ANCESTORS}; base-uri 'self'; form-action 'self'"
    )


def add_security_headers(request: Request, response: Response) -> None:
    headers = response.headers
    headers["Content-Security-Policy"] = _content_security_policy()
    headers["X-Content-Type-Options"] = "nosniff"
    headers["X-Frame-Options"] = FRAME_OPTIONS
    headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    headers["Cross-Origin-Opener-Policy"] = "same-origin"
    headers["Cross-Origin-Resource-Policy"] = "same-origin"
    if is_https():
        headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if request.url.path.startswith("/api/"):
        headers["Cache-Control"] = "no-store"  # API answers hold private data: never keep copies


# ---------------------------------------------------------------- oversized requests


class RequestSizeLimit:
    """ASGI middleware that refuses request bodies over a size limit before they fill the server's memory.

    `large_upload_paths` maps a path to a bigger limit. The bigger limit applies only when
    `may_upload(scope)` says the sender is allowed to use it, so an anonymous visitor can never make the
    server hold a large upload. `may_upload` may also answer with a number of bytes: a smaller ceiling for
    that sender (the demo uses this).
    """

    def __init__(
        self,
        app,
        *,
        default_limit: int = DEFAULT_MAX_REQUEST_BYTES,
        large_upload_paths: dict[str, int] | None = None,
        may_upload: Callable[[dict], bool | int] = lambda scope: False,
    ):
        self.app = app
        self.default_limit = default_limit
        self.large_upload_paths = large_upload_paths or {}
        self.may_upload = may_upload

    def _limit_for(self, scope: dict) -> int:
        larger = self.large_upload_paths.get(scope["path"])
        if not larger:
            return self.default_limit
        allowed = self.may_upload(scope)
        if allowed is True:
            return larger
        if allowed and isinstance(allowed, int):
            return max(self.default_limit, min(larger, allowed))
        return self.default_limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = self._limit_for(scope)
        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > limit:
            await _send_too_large(send)
            return

        # The declared length can be missing or wrong, so the bytes that actually arrive are counted too.
        # Past the limit the application is told the sender went away, which makes it stop reading, and
        # whatever it then tries to answer is replaced with "413 Request Too Large".
        received = 0
        over_limit = False
        reply_started = False

        async def counting_receive():
            nonlocal received, over_limit
            if over_limit:
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    over_limit = True
                    return {"type": "http.disconnect"}
            return message

        async def guarded_send(message):
            nonlocal reply_started
            if over_limit and not reply_started:
                return
            reply_started = reply_started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, counting_receive, guarded_send)
        except Exception:
            if not over_limit:
                raise
        if over_limit and not reply_started:
            await _send_too_large(send)


async def _send_too_large(send) -> None:
    body = b'{"detail":"The request is too large"}'
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                (b"connection", b"close"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
