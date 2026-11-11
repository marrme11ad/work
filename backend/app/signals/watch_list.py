"""What each organization watches: its locations' cities (geocoded once) and its suppliers' countries."""

import re

from ..database import row, rows
from . import places, sources
from .common import now_iso
from .news import COUNTRY_TERMS, LOCATION_TERMS
from .sources import SourceError

PLACE_LABEL_MAX_LENGTH = 120


def _choose(results: list[dict], hint: str | None) -> dict | None:
    if not results:
        return None
    if hint:
        state = places.us_state_code(hint)
        cc = places.country_code(hint)
        for r in results:
            if state and r["country_code"] == "US" and places.us_state_code(r["admin1"]) == state:
                return r
            if cc and r["country_code"] == cc:
                return r
    return results[0]


def place_from_result(r: dict) -> dict:
    """Turn one place-search result into the place we store. The result comes from an outside service, so
    its fields are checked instead of trusted: a two-letter country code, numeric coordinates, a short label."""
    cc = str(r.get("country_code") or "").upper()
    cc = cc if re.fullmatch(r"[A-Z]{2}", cc) else None
    region = places.us_state_code(r["admin1"]) if cc == "US" else None
    label = ", ".join(str(part) for part in (r["name"], r["admin1"], r["country"]) if part)[:PLACE_LABEL_MAX_LENGTH]
    return dict(
        label=label,
        country_code=cc,
        region_code=region,
        lat=float(r["lat"]),
        lon=float(r["lon"]),
        timezone=str(r.get("timezone") or "")[:60],
    )


def save_place(
    c, location_id: int, p: dict, source: str, resolved_from: str = "", news_terms: str | None = None
) -> None:
    old = row(c, "SELECT news_terms FROM location_places WHERE location_id=?", (location_id,))
    terms = news_terms if news_terms is not None else (old["news_terms"] if old else "")
    c.execute(
        "INSERT OR REPLACE INTO location_places (location_id, label, country_code, region_code, lat, lon, timezone, "
        "news_terms, resolved_from, source, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            location_id,
            p["label"],
            p["country_code"],
            p["region_code"],
            p["lat"],
            p["lon"],
            p.get("timezone") or "",
            terms,
            resolved_from,
            source,
            now_iso(),
        ),
    )


def resolve_places(c, errors: list[str]) -> None:
    """Geocode locations that have no place yet (or whose city text changed since it was resolved automatically)."""
    have = {p["location_id"]: p for p in rows(c, "SELECT * FROM location_places")}
    for loc in rows(c, "SELECT * FROM locations"):
        p = have.get(loc["id"])
        if p and (p["source"] == "manual" or p["resolved_from"] == loc["city"]):
            continue
        name, hint = places.split_city(loc["city"])
        if not name:
            continue
        try:
            pick = _choose(sources.geocode(name), hint)
        except SourceError as e:
            errors.append(f"Couldn't look up {loc['city']}: {e}")
            continue
        if pick:
            save_place(c, loc["id"], place_from_result(pick), "auto", loc["city"])
        else:
            errors.append(f"No place found for '{loc['city']}' ({loc['name']}). Set it in Settings > Locations.")


def news_query(place: dict) -> str:
    terms = (place.get("news_terms") or "").strip()
    if terms:
        base = f"({terms})" if re.search(r"\bOR\b", terms) else terms
    else:
        city = place["label"].split(",")[0].strip()
        region = (
            places.US_STATES.get(place["region_code"] or "")
            if place["country_code"] == "US"
            else places.country_name(place["country_code"])
        )
        base = f'"{city}"' + (f' "{region}"' if region and region != city else "")
    return f"{base} ({LOCATION_TERMS}) sourcelang:english"


def watch_list(c) -> list[dict]:
    plcs = {p["location_id"]: p for p in rows(c, "SELECT * FROM location_places")}
    items = []
    for loc in rows(c, "SELECT * FROM locations ORDER BY id"):
        p = plcs.get(loc["id"])
        if not p or p["lat"] is None:
            continue
        items.append(
            dict(
                key=f"loc:{loc['id']}",
                kind="location",
                location_id=loc["id"],
                name=loc["name"],
                type=loc["type"],
                label=p["label"],
                city=p["label"].split(",")[0],
                country_code=p["country_code"],
                region_code=p["region_code"],
                lat=p["lat"],
                lon=p["lon"],
                query=news_query(p),
            )
        )
    by_cc: dict[str, list[dict]] = {}
    for s in rows(c, "SELECT id, name, country FROM suppliers ORDER BY name"):
        cc = places.country_code(s["country"])
        if cc:
            by_cc.setdefault(cc, []).append(s)
    for cc, sups in sorted(by_cc.items()):
        name = places.country_name(cc)
        items.append(
            dict(
                key=f"cc:{cc}",
                kind="country",
                country_code=cc,
                name=name,
                label=name,
                suppliers=sups,
                query=f'"{name}" ({COUNTRY_TERMS}) sourcelang:english',
            )
        )
    return items
