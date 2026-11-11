"""External data sources for market & location signals: one function per public API.

| Source                      | What                                        | Key and limits                                    |
|-----------------------------|---------------------------------------------|---------------------------------------------------|
| GDELT DOC 2.0               | Worldwide news articles and coverage volume | Free, no key. At most one request every 5 s.      |
| US National Weather Service | Weather alerts for US sites                 | Free, public domain. Needs a contact User-Agent.  |
| Open-Meteo                  | Forecasts and city search outside the US    | Free for non-commercial use. Commercial use needs |
|                             |                                             | the OPEN_METEO_API_KEY secret.                    |
| Nager.Date                  | Public holidays per country and region      | Free, no key.                                     |
| Frankfurter (ECB rates)     | Exchange rates                              | Free, no key. About 30 major currencies.          |
| FRED (St. Louis Fed)        | US diesel and Brent crude prices (EIA data) | Free CSV download, no key.                        |

Security: every request goes through security/outbound_http.py, which only connects to its allow-listed
hosts. The functions here build each request from a fixed host and path. Values that come from users or
from other services (city names, coordinates, country codes) are validated and then sent only as encoded
query parameters or path segments, so they cannot redirect a request.

Responses are cached in signals/source_cache.py and shared by every organization, so no source is
called more than about once an hour for the same question.
"""

import json
import math
import re
import threading
import time
from datetime import date, datetime, timedelta, timezone
from typing import NoReturn

from ..config import site
from ..security import credentials, outbound_http
from . import source_cache

MINUTE = 60
HOUR = 60 * MINUTE
DAY = 24 * HOUR


class SourceError(Exception):
    """A data source could not be read. `status` is the HTTP status if the source answered with an error."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


# ---------------------------------------------------------------- shared request helpers


def user_agent() -> str:
    """Identifies this app to the data sources, with a contact address when one is configured."""
    settings = site()
    contact = settings["business"].get("support_email", "")
    contact = "" if "[FILL IN" in contact else f"; {contact}"
    text = f"{settings['product_name'].replace(' ', '')}/1.0 (+{settings['public_url']}{contact})"
    return text.encode("ascii", "ignore").decode()


def _fail(source: str, message: str, status: int | None = None) -> NoReturn:
    """Record the failure for the status panel, then raise it."""
    source_cache.mark_failed(source, message)
    raise SourceError(message, status)


def _download(
    source: str,
    host: str,
    path: tuple,
    query: dict,
    *,
    secret_query: dict | None = None,
    accept: str = "application/json",
    timeout: float = 25.0,
) -> bytes:
    """Fetch from one allow-listed host and cache the answer. `secret_query` (an API key) is sent but never cached."""
    try:
        response = outbound_http.request(
            "GET",
            host,
            path,
            query={**query, **(secret_query or {})},
            headers={"User-Agent": user_agent(), "Accept": accept},
            timeout=timeout,
        )
    except outbound_http.OutboundRequestBlocked as problem:
        _fail(source, f"Request to {host} was blocked: {problem}")
    except outbound_http.OutboundRequestFailed as problem:
        _fail(source, f"Couldn't reach {host}: {problem}")
    if response.status == 204:
        body = b""
    elif response.status == 200:
        body = response.body
    else:
        _fail(source, f"HTTP {response.status} from {host}", response.status)
    source_cache.write(outbound_http.build_url(host, path, query), body)
    source_cache.mark_ok(source)
    return body


def _get(source: str, host: str, path: tuple, query: dict, *, max_age_seconds: int, **options) -> bytes:
    """The cached answer if it is fresh enough, otherwise a new download."""
    cached = source_cache.read(outbound_http.build_url(host, path, query), max_age_seconds)
    return cached if cached is not None else _download(source, host, path, query, **options)


def _json(body: bytes):
    return json.loads(body) if body else {}


def _coordinates(lat: float, lon: float, decimals: int) -> tuple[str, str]:
    if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        raise SourceError("Coordinates are out of range")
    return f"{lat:.{decimals}f}", f"{lon:.{decimals}f}"


# ---------------------------------------------------------------- GDELT news

GDELT_HOST = "api.gdeltproject.org"
GDELT_PATH = ("api", "v2", "doc", "doc")
GDELT_MAX_AGE = 55 * MINUTE
GDELT_SECONDS_BETWEEN_REQUESTS = 6.0  # GDELT asks for at most one request every 5 seconds
GDELT_COOLDOWN = 15 * MINUTE  # after "too many requests", leave it alone for a while
GDELT_QUERY_MAX_LENGTH = 600
HTTP_TOO_MANY_REQUESTS = 429
_gdelt_lock = threading.Lock()
_gdelt_last_request = 0.0
_gdelt_blocked_until = 0.0


def _gdelt_download(query: dict) -> bytes:
    """One request at a time, spaced out as GDELT asks."""
    global _gdelt_last_request, _gdelt_blocked_until
    with _gdelt_lock:
        if time.time() < _gdelt_blocked_until:
            raise SourceError("GDELT is rate-limiting us; trying again later")
        wait = _gdelt_last_request + GDELT_SECONDS_BETWEEN_REQUESTS - time.time()
        if wait > 0:
            time.sleep(wait)
        try:
            return _download("gdelt", GDELT_HOST, GDELT_PATH, query, timeout=40.0)
        except SourceError as problem:
            if problem.status == HTTP_TOO_MANY_REQUESTS:
                _gdelt_blocked_until = time.time() + GDELT_COOLDOWN
            raise
        finally:
            _gdelt_last_request = time.time()


def _gdelt(params: dict) -> dict:
    if len(params["query"]) > GDELT_QUERY_MAX_LENGTH:
        raise SourceError("The news search is too long")
    query = {**params, "format": "json"}
    cache_key = outbound_http.build_url(GDELT_HOST, GDELT_PATH, query)
    body = source_cache.read(cache_key, GDELT_MAX_AGE)
    if body is None:
        body = _gdelt_download(query)
    text = body.decode("utf-8", "replace").strip()
    if not text:
        return {}
    try:
        return json.loads(text, strict=False)
    except json.JSONDecodeError:
        # GDELT reports a problem with the search in plain text ("keyword too short" and so on)
        source_cache.forget(cache_key)
        _fail("gdelt", f"GDELT: {text[:200]}")


def gdelt_articles(query: str, max_records: int = 75) -> list[dict]:
    """Articles from the last 24 hours that match `query`, newest first."""
    data = _gdelt(
        dict(query=query, mode="artlist", maxrecords=max(1, min(250, max_records)), timespan="24h", sort="datedesc")
    )
    articles = []
    for a in data.get("articles", []):
        if not str(a.get("url", "")).startswith(("https://", "http://")):
            continue  # only ordinary web links are ever shown as links
        seen = a.get("seendate", "")
        try:
            seen = datetime.strptime(seen, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).isoformat(timespec="minutes")
        except ValueError:
            pass
        articles.append(
            dict(
                title=(a.get("title") or "").strip(),
                url=a.get("url", ""),
                domain=a.get("domain", ""),
                seen=seen,
                country=a.get("sourcecountry", ""),
                language=a.get("language", ""),
            )
        )
    return articles


def gdelt_daily_volume(query: str, days: int = 14) -> list[tuple[str, int]]:
    """Matching articles per day (UTC) over the last `days` days, oldest first."""
    data = _gdelt(dict(query=query, mode="timelinevolraw", timespan=f"{max(1, min(90, days))}d"))
    per_day: dict[str, int] = {}
    for series in data.get("timeline", []):
        for point in series.get("data", []):
            day = str(point.get("date", ""))[:8]
            if len(day) == 8:
                per_day[day] = per_day.get(day, 0) + int(point.get("value") or 0)
    return sorted((f"{d[:4]}-{d[4:6]}-{d[6:]}", count) for d, count in per_day.items())


# ---------------------------------------------------------------- weather and city search

NWS_HOST = "api.weather.gov"
PLACE_NAME_MAX_LENGTH = 100
_COUNTRY_CODE = re.compile(r"[A-Z]{2}")


def nws_alerts(lat: float, lon: float) -> list[dict]:
    """Active US National Weather Service alerts at a point."""
    latitude, longitude = _coordinates(lat, lon, decimals=4)
    body = _get(
        "nws",
        NWS_HOST,
        ("alerts", "active"),
        {"point": f"{latitude},{longitude}"},
        accept="application/geo+json",
        max_age_seconds=20 * MINUTE,
    )
    return [feature["properties"] for feature in _json(body).get("features", [])]


def _open_meteo(service: str) -> tuple[str, dict]:
    """Host for an Open-Meteo service ("api" or "geocoding-api") and the key parameter, if a key is set.

    The commercial plan has its own hosts and wants the key as a query parameter. The key is passed to
    `_download` as `secret_query`, which keeps it out of the cache."""
    key = credentials.get("OPEN_METEO_API_KEY")
    if key:
        return f"customer-{service}.open-meteo.com", {"apikey": key.reveal()}
    return f"{service}.open-meteo.com", {}


def open_meteo_daily(lat: float, lon: float) -> dict:
    """Seven-day daily forecast: temperature range, rain, snow and wind gusts."""
    latitude, longitude = _coordinates(lat, lon, decimals=3)
    host, key_parameter = _open_meteo("api")
    query = dict(
        latitude=latitude,
        longitude=longitude,
        forecast_days=7,
        timezone="auto",
        daily="temperature_2m_max,temperature_2m_min,precipitation_sum,snowfall_sum,wind_gusts_10m_max",
    )
    body = _get("open_meteo", host, ("v1", "forecast"), query, secret_query=key_parameter, max_age_seconds=3 * HOUR)
    return _json(body).get("daily", {})


def geocode(name: str, country: str | None = None, count: int = 8) -> list[dict]:
    """Places called `name`, most likely first. `country` is an optional two-letter country code."""
    name = " ".join(name.split())[:PLACE_NAME_MAX_LENGTH]
    if len(name) < 2:
        return []
    query = dict(name=name, count=max(1, min(20, count)), language="en", format="json")
    if country and _COUNTRY_CODE.fullmatch(country):
        query["countryCode"] = country
    host, key_parameter = _open_meteo("geocoding-api")
    body = _get("open_meteo", host, ("v1", "search"), query, secret_query=key_parameter, max_age_seconds=30 * DAY)
    return [
        dict(
            name=r.get("name", ""),
            admin1=r.get("admin1", ""),
            country=r.get("country", ""),
            country_code=r.get("country_code", ""),
            lat=r.get("latitude"),
            lon=r.get("longitude"),
            timezone=r.get("timezone", ""),
            population=r.get("population"),
        )
        for r in _json(body).get("results", [])
        if r.get("latitude") is not None
    ]


# ---------------------------------------------------------------- holidays, currencies, fuel

HTTP_NOT_FOUND = 404
FX_COVERED = frozenset(
    {
        "AUD",
        "BGN",
        "BRL",
        "CAD",
        "CHF",
        "CNY",
        "CZK",
        "DKK",
        "EUR",
        "GBP",
        "HKD",
        "HUF",
        "IDR",
        "ILS",
        "INR",
        "ISK",
        "JPY",
        "KRW",
        "MXN",
        "MYR",
        "NOK",
        "NZD",
        "PHP",
        "PLN",
        "RON",
        "SEK",
        "SGD",
        "THB",
        "TRY",
        "USD",
        "ZAR",
    }
)
FRED_US_DIESEL = "GASDESW"  # US retail diesel, dollars per gallon, weekly
FRED_BRENT_CRUDE = "DCOILBRENTEU"  # Brent crude oil, dollars per barrel, daily
FRED_SERIES = frozenset({FRED_US_DIESEL, FRED_BRENT_CRUDE})


def holidays(year: int, country: str) -> list[dict]:
    """Public holidays of one country (two-letter code) in one year. Empty for countries the source lacks."""
    if not _COUNTRY_CODE.fullmatch(country or "") or not 2000 <= year <= 2100:
        return []
    try:
        body = _get(
            "holidays", "date.nager.at", ("api", "v3", "PublicHolidays", year, country), {}, max_age_seconds=7 * DAY
        )
    except SourceError as problem:
        if problem.status == HTTP_NOT_FOUND:  # the source doesn't cover this country
            return []
        raise
    return _json(body) or []


def fx_series(base: str, symbols: list[str], days: int = 45) -> dict[str, list[tuple[str, float]]]:
    """Daily ECB reference rates: units of each currency per 1 `base`, oldest first."""
    symbols = sorted(s for s in set(symbols) if s in FX_COVERED and s != base)
    if not symbols or base not in FX_COVERED:
        return {}
    start = (date.today() - timedelta(days=days)).isoformat()
    body = _get(
        "fx",
        "api.frankfurter.dev",
        ("v1", f"{start}.."),
        {"base": base, "symbols": ",".join(symbols)},
        max_age_seconds=6 * HOUR,
    )
    series: dict[str, list[tuple[str, float]]] = {s: [] for s in symbols}
    for day, rates in sorted(_json(body).get("rates", {}).items()):
        for symbol, rate in rates.items():
            series.setdefault(symbol, []).append((day, float(rate)))
    return series


def fred_series(series_id: str) -> list[tuple[str, float]]:
    """A FRED price series as (date, value) pairs, oldest first."""
    if series_id not in FRED_SERIES:
        raise SourceError("Unknown price series")
    body = _get(
        "fred",
        "fred.stlouisfed.org",
        ("graph", "fredgraph.csv"),
        {"id": series_id},
        accept="text/csv",
        max_age_seconds=12 * HOUR,
    )
    points = []
    for line in body.decode("utf-8", "replace").splitlines()[1:]:
        day, _, value = line.partition(",")
        try:
            points.append((day, float(value)))
        except ValueError:
            continue  # the source marks missing days with "."
    return points
