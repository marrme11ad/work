"""Outbound HTTPS requests, restricted to an allow-list of hosts.

This is the only module that opens connections to other services (Stripe, and the public data sources
behind market & location signals). Sending every request through it protects against server-side request
forgery (SSRF): making the server fetch an address an attacker chose, such as a service on the internal
network or a cloud provider's metadata endpoint.

A request is sent only when all of these hold:

1. The host is in ALLOWED_HOSTS. Nothing typed by a user, stored in a database or returned by another
   service can add a host.
2. It is HTTPS on port 443 with certificate checks. There is no way to ask for http://, file:// or
   another port.
3. The host name resolves only to public internet addresses, and the connection goes to exactly the
   address that was checked, so a DNS answer cannot change between the check and the connection.
4. Redirects are never followed. A redirect comes back to the caller as an ordinary response.
5. Every network step and the response as a whole have a time limit, and the response has a size limit.

Callers never pass a URL. They pass a host, a list of path segments and query parameters. Each piece is
percent-encoded here, so a value such as "../admin" or "a?b=c#d" cannot change the path, query or host.
Proxy settings from the environment are ignored on purpose.
"""

import http.client
import ipaddress
import socket
import ssl
import time
import urllib.parse
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

# Every host this server may contact. To add a service, add its exact host name here.
ALLOWED_HOSTS = frozenset(
    {
        "api.stripe.com",  # payments
        "api.gdeltproject.org",  # news
        "api.weather.gov",  # US weather alerts
        "api.open-meteo.com",  # weather forecasts (free plan)
        "customer-api.open-meteo.com",  # weather forecasts (commercial plan)
        "geocoding-api.open-meteo.com",  # city search (free plan)
        "customer-geocoding-api.open-meteo.com",  # city search (commercial plan)
        "date.nager.at",  # public holidays
        "api.frankfurter.dev",  # exchange rates
        "fred.stlouisfed.org",  # fuel prices
    }
)
ALLOWED_METHODS = frozenset({"GET", "POST", "DELETE"})
HTTPS_PORT = 443
DEFAULT_TIMEOUT_SECONDS = 25.0
DEFAULT_MAX_RESPONSE_BYTES = 5 * 1024 * 1024
READ_CHUNK_BYTES = 64 * 1024

QueryParams = Mapping[str, object] | Iterable[tuple[str, object]]

_tls = ssl.create_default_context()  # verifies the certificate chain and the host name
_tls.minimum_version = ssl.TLSVersion.TLSv1_2


class OutboundRequestBlocked(Exception):
    """The request broke one of the rules above and was not sent."""


class OutboundRequestFailed(Exception):
    """The request was allowed but did not complete: network problem, timeout or oversized response."""


@dataclass(frozen=True)
class Response:
    status: int
    body: bytes


# ---------------------------------------------------------------- building the address


def _checked_host(host: str) -> str:
    if host not in ALLOWED_HOSTS:
        raise OutboundRequestBlocked(f"Host is not on the allow-list: {host!r}")
    return host


def _path(segments: Sequence[object]) -> str:
    encoded = []
    for segment in segments:
        text = str(segment)
        if text in ("", ".", ".."):
            raise OutboundRequestBlocked("Empty or relative path segments are not allowed")
        encoded.append(urllib.parse.quote(text, safe=""))  # also encodes "/", "?" and "#"
    return "/" + "/".join(encoded)


def _query(params: QueryParams | None) -> str:
    if not params:
        return ""
    pairs = list(params.items()) if isinstance(params, Mapping) else list(params)
    return "?" + urllib.parse.urlencode([(str(k), str(v)) for k, v in pairs], quote_via=urllib.parse.quote)


def build_url(host: str, path_segments: Sequence[object], query: QueryParams | None = None) -> str:
    """The full address `request` would call. Useful as a cache key or in tests; never needed to send."""
    return f"https://{_checked_host(host)}{_path(path_segments)}{_query(query)}"


# ---------------------------------------------------------------- choosing where to connect


def _is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    # is_global excludes private, loopback, link-local and other special ranges (including the cloud
    # metadata address 169.254.169.254). Multicast and reserved ranges are checked separately.
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


def _public_addresses(host: str) -> list[str]:
    """The addresses `host` resolves to. Refuses the host if any of them is not a public address."""
    try:
        found = socket.getaddrinfo(host, HTTPS_PORT, type=socket.SOCK_STREAM)
    except OSError:
        raise OutboundRequestFailed(f"Couldn't look up {host}") from None
    addresses = list(dict.fromkeys(info[4][0] for info in found))
    if not addresses:
        raise OutboundRequestFailed(f"Couldn't look up {host}")
    if not all(_is_public(address) for address in addresses):
        raise OutboundRequestBlocked(f"{host} resolves to an address that isn't public")
    return addresses


class _PinnedConnection(http.client.HTTPSConnection):
    """HTTPS connection to one already-checked IP address. The certificate must still match the host name."""

    def __init__(self, host: str, address: str, timeout: float):
        super().__init__(host, HTTPS_PORT, timeout=timeout, context=_tls)
        self._address = address

    def connect(self) -> None:
        plain = socket.create_connection((self._address, HTTPS_PORT), timeout=self.timeout)
        try:
            self.sock = _tls.wrap_socket(plain, server_hostname=self.host)
        except BaseException:
            plain.close()
            raise


def _connect(host: str, timeout: float) -> _PinnedConnection:
    last_error: Exception | None = None
    for address in _public_addresses(host):
        connection = _PinnedConnection(host, address, timeout)
        try:
            connection.connect()
            return connection
        except (OSError, http.client.HTTPException) as error:  # ssl.SSLError and timeouts are OSError
            connection.close()
            last_error = error
    raise OutboundRequestFailed(f"Couldn't connect to {host} ({type(last_error).__name__})")


# ---------------------------------------------------------------- sending


def _checked_headers(headers: Mapping[str, str] | None) -> dict[str, str]:
    checked = {}
    for name, value in (headers or {}).items():
        if not isinstance(value, str) or any(ord(ch) < 32 or ord(ch) == 127 for ch in name + value):
            raise OutboundRequestBlocked(f"Header {name!r} has a value that isn't plain text")
        checked[name] = value
    return checked


def _read_limited(response: http.client.HTTPResponse, max_bytes: int, deadline: float) -> bytes:
    """Read the body in pieces, stopping if it grows past `max_bytes` or runs past `deadline`."""
    chunks, size = [], 0
    while True:
        if time.monotonic() > deadline:
            raise OutboundRequestFailed("The response took too long")
        chunk = response.read1(READ_CHUNK_BYTES)  # at most one network read, so the deadline is checked often
        if not chunk:
            return b"".join(chunks)
        size += len(chunk)
        if size > max_bytes:
            raise OutboundRequestFailed("The response was larger than allowed")
        chunks.append(chunk)


def request(
    method: str,
    host: str,
    path_segments: Sequence[object],
    *,
    query: QueryParams | None = None,
    headers: Mapping[str, str] | None = None,
    body: bytes | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    max_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
) -> Response:
    """Send one request to an allow-listed host and return its status and body (any status, no redirects).

    Raises OutboundRequestBlocked if the request isn't allowed and OutboundRequestFailed if it couldn't
    be completed. Neither message ever contains the query string, headers or body.
    """
    if method not in ALLOWED_METHODS:
        raise OutboundRequestBlocked(f"Method is not allowed: {method!r}")
    host = _checked_host(host)
    target = _path(path_segments) + _query(query)
    checked_headers = _checked_headers(headers)
    deadline = time.monotonic() + timeout

    connection = _connect(host, timeout)
    try:
        connection.request(method, target, body=body, headers=checked_headers)
        response = connection.getresponse()
        return Response(response.status, _read_limited(response, max_bytes, deadline))
    except (OSError, http.client.HTTPException) as error:
        raise OutboundRequestFailed(f"The request to {host} didn't complete ({type(error).__name__})") from None
    finally:
        connection.close()
