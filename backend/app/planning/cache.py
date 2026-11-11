"""Per-organization cache of planning results (forecasts, supplier scores, reorder advice).

Results are rebuilt only when that organization's data changes. The cache keeps the most recently used
organizations and forgets the rest, so its memory use stays bounded however many organizations exist.
"""

from collections import OrderedDict

from ..database import current_db_path

MAX_CACHED_ORGANIZATIONS = 200
_cache: OrderedDict[str, dict] = OrderedDict()  # org database path -> cached results, least recently used first


def _org_cache() -> dict:
    key = str(current_db_path())
    org_cache = _cache.setdefault(key, {})
    _cache.move_to_end(key)
    while len(_cache) > MAX_CACHED_ORGANIZATIONS:
        _cache.popitem(last=False)
    return org_cache


def invalidate() -> None:
    """Drop cached results for the current organization."""
    _cache.pop(str(current_db_path()), None)


def invalidate_path(path) -> None:
    _cache.pop(str(path), None)


def invalidate_adjustments() -> None:
    """Signal adjustments changed: recompute reorder advice but keep the (slow) forecasts."""
    org_cache = _cache.get(str(current_db_path()), {})
    for key in ("adjustments", "recs"):
        org_cache.pop(key, None)


def cached(key, fn):
    org_cache = _org_cache()
    if key not in org_cache:
        org_cache[key] = fn()
    return org_cache[key]
