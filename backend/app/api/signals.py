"""Market & location signals, their suggested adjustments, and where each location is (Settings > Locations)."""

import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ..database import get_conn, row
from ..planning import cache
from ..security import rate_limiting
from ..signals import monitor, places, sources, store, watch_list
from .dependencies import RowId, current_user, require

router = APIRouter(prefix="/api", dependencies=[Depends(current_user)])
appliers = require("admin", "manager")
admin = require("admin")


@router.get("/signals")
def list_signals(status: Annotated[str, Query(max_length=20)] = "open", user: dict = Depends(current_user)):
    if status not in store.STATUS_FILTERS:
        status = "open"
    return dict(
        **store.overview(user["org_id"], status),
        running=monitor.is_running(user["org_id"]),
        interval_min=monitor.INTERVAL_MIN,
        enabled=monitor.ENABLED,
    )


@router.get("/signals/count")
def signal_count():
    return store.open_count()


class AdjustmentEdit(BaseModel):
    """A change to one suggested adjustment before it is applied. The allowed ranges are checked in store.apply."""

    index: int = Field(ge=0, le=100)
    pct: float | None = Field(default=None, ge=-1000, le=1000)
    days: int | None = Field(default=None, ge=-1000, le=1000)
    ends_on: str | None = Field(default=None, max_length=10)
    skip: bool = False


class ApplyBody(BaseModel):
    adjustments: list[AdjustmentEdit] = Field(default=[], max_length=100)


@router.post("/signals/{signal_id}/apply")
def apply_signal(signal_id: RowId, body: ApplyBody, user: dict = Depends(appliers)):
    try:
        return store.apply(signal_id, [edit.model_dump() for edit in body.adjustments], user)
    except store.NotFound as problem:
        raise HTTPException(404, str(problem)) from None
    except store.ActionError as problem:
        raise HTTPException(409, str(problem)) from None


@router.post("/signals/{signal_id}/dismiss")
def dismiss_signal(signal_id: RowId, user: dict = Depends(appliers)):
    try:
        store.dismiss(signal_id, user)
    except store.NotFound as problem:
        raise HTTPException(404, str(problem)) from None
    except store.ActionError as problem:
        raise HTTPException(409, str(problem)) from None
    return {"ok": True}


@router.delete("/adjustments/{adjustment_id}", dependencies=[Depends(appliers)])
def remove_adjustment(adjustment_id: RowId):
    try:
        store.remove_adjustment(adjustment_id)
    except store.ActionError as problem:
        raise HTTPException(404, str(problem)) from None
    return {"ok": True}


@router.post("/signals/refresh")
def refresh(user: dict = Depends(admin)):
    if not monitor.ENABLED:
        raise HTTPException(409, "Signal checks are turned off on this server (SCM_DISABLE_SIGNALS)")
    if monitor.is_running(user["org_id"]):
        return {"started": False, "running": True}
    rate_limiting.signal_refresh_per_organization.check(str(user["org_id"]))
    if not monitor.run_in_background(user["org_id"]):
        raise HTTPException(503, "Signal checks are busy right now. Please try again in a few minutes.")
    return {"started": True, "running": True}


# ---------------------------------------------------------------- locations


@router.get("/locations")
def locations():
    return store.locations_view()


@router.get("/locations/search")
def search_places(
    q: Annotated[str, Query(max_length=sources.PLACE_NAME_MAX_LENGTH)],
    country: Annotated[str | None, Query(max_length=60)] = None,
    user: dict = Depends(admin),
):
    """Find places by name, for choosing where a location is. The text is only ever sent to the place-search
    service as a search term; it cannot change which service is called."""
    q = q.strip()
    if len(q) < 2:
        return []
    rate_limiting.place_search_per_user.check(str(user["id"]))
    name, hint = places.split_city(q)
    cc = places.country_code(country) or (places.country_code(hint) if hint else None)
    try:
        results = sources.geocode(name or q, cc)
    except sources.SourceError as problem:
        raise HTTPException(502, str(problem)) from None
    state = places.us_state_code(hint) if hint else None
    if state:  # "Newark, NJ": put the New Jersey match first
        results.sort(key=lambda r: places.us_state_code(r["admin1"]) != state)
    return [dict(**r, place=watch_list.place_from_result(r)) for r in results]


# News keywords become part of a news search, so only words, spaces and a little punctuation are allowed
NEWS_TERMS = re.compile(r"^[\w\s\"'(),.&-]*$")


class PlaceBody(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    country_code: str = Field(min_length=2, max_length=2)
    region_code: str | None = Field(default=None, max_length=10)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    timezone: str | None = Field(default=None, max_length=60)
    news_terms: str = Field(default="", max_length=200)


@router.put("/locations/{location_id}/place", dependencies=[Depends(admin)])
def set_place(location_id: RowId, body: PlaceBody):
    cc = body.country_code.upper()
    if cc not in places.COUNTRIES:
        raise HTTPException(422, "Unknown country")
    if not NEWS_TERMS.match(body.news_terms):
        raise HTTPException(422, "News keywords can use letters, numbers, spaces, quotes, brackets, commas and OR")
    region = (body.region_code or "").upper() or None
    if cc == "US" and region and region not in places.US_STATES:
        raise HTTPException(422, "Unknown US state")
    with get_conn() as c:
        if not row(c, "SELECT id FROM locations WHERE id=?", (location_id,)):
            raise HTTPException(404, "Location not found")
        watch_list.save_place(
            c,
            location_id,
            dict(
                label=body.label.strip(),
                country_code=cc,
                region_code=region,
                lat=body.lat,
                lon=body.lon,
                timezone=body.timezone,
            ),
            "manual",
            news_terms=body.news_terms.strip(),
        )
    return store.locations_view()


@router.delete("/locations/{location_id}/place", dependencies=[Depends(admin)])
def reset_place(location_id: RowId):
    """Forget the chosen place and find it again from the location's city."""
    with get_conn() as c:
        c.execute("DELETE FROM location_places WHERE location_id=?", (location_id,))
        watch_list.resolve_places(c, [])
    return store.locations_view()


class SupplierCountry(BaseModel):
    country_code: str = Field(min_length=2, max_length=2)


@router.put("/suppliers/{supplier_id}/country", dependencies=[Depends(admin)])
def set_supplier_country(supplier_id: RowId, body: SupplierCountry):
    cc = body.country_code.upper()
    if cc not in places.COUNTRIES:
        raise HTTPException(422, "Unknown country")
    with get_conn() as c:
        if not c.execute("UPDATE suppliers SET country=? WHERE id=?", (places.country_name(cc), supplier_id)).rowcount:
            raise HTTPException(404, "Supplier not found")
    cache.invalidate()
    return store.locations_view()
