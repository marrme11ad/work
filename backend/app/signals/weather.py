"""Weather signals: US National Weather Service alerts, and Open-Meteo forecasts elsewhere."""

import re
from datetime import date, timedelta

from ..database import rows
from . import sources
from .common import SEVERITY_RANK, name_list, span

# NWS event name -> (weather type, severity)
NWS_EVENTS = [
    ("Hurricane Warning", "storm", "high"),
    ("Hurricane Watch", "storm", "medium"),
    ("Storm Surge Warning", "storm", "high"),
    ("Tropical Storm Warning", "storm", "medium"),
    ("Tropical Storm Watch", "storm", "low"),
    ("Tornado Warning", "storm", "medium"),
    ("Blizzard Warning", "winter", "high"),
    ("Ice Storm Warning", "winter", "high"),
    ("Winter Storm Warning", "winter", "medium"),
    ("Winter Storm Watch", "winter", "low"),
    ("Extreme Cold Warning", "cold", "medium"),
    ("Extreme Cold Watch", "cold", "low"),
    ("Cold Weather Advisory", "cold", "low"),
    ("Extreme Heat Warning", "heat", "medium"),
    ("Excessive Heat Warning", "heat", "medium"),
    ("Extreme Heat Watch", "heat", "low"),
    ("Heat Advisory", "heat", "low"),
    ("Flash Flood Warning", "flood", "medium"),
    ("Flood Warning", "flood", "low"),
    ("High Wind Warning", "wind", "low"),
    ("Red Flag Warning", "fire", "low"),
]
# weather type -> label, demand change for matching products, product-name pattern, extra inbound lead days
WEATHER = {
    "storm": (
        "Severe storm",
        35,
        r"lantern|headlamp|flashlight|torch|batter|power bank|generator|radio|tarp|candle|"
        r"water|dry bag|cooler",
        3,
    ),
    "winter": (
        "Winter storm",
        20,
        r"thermal|fleece|beanie|glove|mitten|scarf|wool|jacket|blanket|heater|kettle|"
        r"snow|boot|sock|lantern|power bank",
        2,
    ),
    "cold": (
        "Extreme cold",
        15,
        r"thermal|fleece|beanie|glove|mitten|scarf|wool|jacket|blanket|heater|kettle|boot|sock",
        0,
    ),
    "heat": (
        "Heat wave",
        20,
        r"\bfan|cooler|insulated|bottle|sunscreen|\bhat\b|\bcap\b|\btee\b|shorts|hammock|swim|"
        r"\bice\b|water",
        0,
    ),
    "flood": ("Flooding", 0, "", 2),
    "wind": ("High winds", 0, "", 1),
    "fire": ("Fire weather", 0, "", 0),
}
DEGREES_C = "\N{DEGREE SIGN}C"
WEATHER_SUPPLIES = {
    "storm": "storm supplies",
    "winter": "winter items",
    "cold": "cold-weather items",
    "heat": "hot-weather items",
}


def _matching_products(c, pattern: str) -> list[dict]:
    rx = re.compile(pattern, re.I)
    return [p for p in rows(c, "SELECT id, name, category FROM products ORDER BY name") if rx.search(p["name"])]


def _weather_signal(
    c, item: dict, wtype: str, severity: str, start: date, end: date, today: date, headline: str, link: str, extra: dict
) -> dict:
    label, pct, pattern, lead = WEATHER[wtype]
    adjustments = []
    if pct and pattern and item["type"] != "online":
        prods = _matching_products(c, pattern)
        if prods:
            prep_start = max(today, start - timedelta(days=2)) if wtype in ("storm", "winter") else max(today, start)
            prep_end = start if wtype == "storm" else end
            adjustments.append(
                dict(
                    kind="demand",
                    pct=pct,
                    location_id=item["location_id"],
                    product_ids=[p["id"] for p in prods],
                    subject=f"{WEATHER_SUPPLIES[wtype]} ({name_list([p['name'] for p in prods])})",
                    starts_on=prep_start.isoformat(),
                    ends_on=max(prep_start, prep_end).isoformat(),
                )
            )
    if lead:
        adjustments.append(
            dict(
                kind="lead_time",
                days=lead,
                location_id=item["location_id"],
                starts_on=today.isoformat(),
                ends_on=(end + timedelta(days=2)).isoformat(),
            )
        )
    effects = []
    if adjustments and adjustments[0]["kind"] == "demand":
        effects.append(f"Shoppers usually stock up on {WEATHER_SUPPLIES[wtype]}")
    if lead:
        effects.append(f"inbound deliveries to {item['name']} may run {lead} or more days late")
    sentence = "; ".join(effects)
    summary = headline + (f" {sentence[:1].upper()}{sentence[1:]}." if effects else "")
    return dict(
        base_key=f"weather:{item['location_id']}:{wtype}",
        kind="weather",
        topic=label,
        severity=severity,
        scope="location",
        location_id=item["location_id"],
        country_code=item["country_code"],
        title=f"{label}: {item['name']} ({item['city']}), {span(start, end)}",
        summary=summary,
        details=dict(link=link, **extra),
        suggestion=dict(adjustments=adjustments, review=None) if adjustments else None,
        ai=None,
        starts_on=today.isoformat(),
        ends_on=max(end, today).isoformat(),
    )


def _local_date(iso: str | None, fallback: date) -> date:
    if not iso:
        return fallback
    try:
        return date.fromisoformat(iso[:10])
    except ValueError:
        return fallback


def weather_candidates(c, item: dict, today: date) -> list[dict]:
    if item["country_code"] == "US":
        found: dict[str, dict] = {}
        for a in sources.nws_alerts(item["lat"], item["lon"]):
            event = a.get("event", "")
            match = next(((w, s) for name, w, s in NWS_EVENTS if name.lower() in event.lower()), None)
            if not match:
                continue
            wtype, sev = match
            start = _local_date(a.get("onset") or a.get("effective"), today)
            end = _local_date(a.get("ends") or a.get("expires"), start)
            g = found.setdefault(wtype, dict(severity=sev, start=start, end=end, events=[], headline=""))
            if SEVERITY_RANK[sev] > SEVERITY_RANK[g["severity"]]:
                g["severity"] = sev
            g["start"], g["end"] = min(g["start"], start), max(g["end"], end)
            g["events"].append(
                dict(
                    event=event,
                    headline=a.get("headline") or event,
                    onset=a.get("onset"),
                    ends=a.get("ends") or a.get("expires"),
                )
            )
            g["headline"] = g["headline"] or (a.get("headline") or event).rstrip(".") + "."
        link = f"https://forecast.weather.gov/MapClick.php?lat={item['lat']:.4f}&lon={item['lon']:.4f}"
        return [
            _weather_signal(
                c,
                item,
                w,
                g["severity"],
                g["start"],
                g["end"],
                today,
                f"NWS: {g['headline']}",
                link,
                dict(source="US National Weather Service", events=g["events"]),
            )
            for w, g in found.items()
        ]

    d = sources.open_meteo_daily(item["lat"], item["lon"])
    days = [date.fromisoformat(t) for t in d.get("time", [])]
    col = lambda k: [v if v is not None else 0 for v in d.get(k, [0] * len(days))]  # noqa: E731
    tmax, tmin, rain = col("temperature_2m_max"), col("temperature_2m_min"), col("precipitation_sum")
    snow, gust = col("snowfall_sum"), col("wind_gusts_10m_max")
    checks = [  # type, day test, severity test, description
        (
            "heat",
            lambda i: tmax[i] >= 35,
            lambda xs: "medium" if max(tmax[i] for i in xs) >= 38 else "low",
            lambda xs: f"Highs up to {max(tmax[i] for i in xs):.0f}{DEGREES_C} forecast.",
        ),
        (
            "cold",
            lambda i: tmin[i] <= -15,
            lambda xs: "medium" if min(tmin[i] for i in xs) <= -25 else "low",
            lambda xs: f"Lows down to {min(tmin[i] for i in xs):.0f}{DEGREES_C} forecast.",
        ),
        (
            "winter",
            lambda i: snow[i] >= 15,
            lambda xs: "high" if max(snow[i] for i in xs) >= 30 else "medium",
            lambda xs: f"Up to {max(snow[i] for i in xs):.0f} cm of snow a day forecast.",
        ),
        (
            "flood",
            lambda i: rain[i] >= 60,
            lambda xs: "high" if max(rain[i] for i in xs) >= 120 else "medium",
            lambda xs: f"Up to {max(rain[i] for i in xs):.0f} mm of rain a day forecast.",
        ),
        (
            "storm",
            lambda i: gust[i] >= 100,
            lambda xs: "medium" if max(gust[i] for i in xs) >= 120 else "low",
            lambda xs: f"Wind gusts up to {max(gust[i] for i in xs):.0f} km/h forecast.",
        ),
    ]
    out = []
    for wtype, test, sev, text in checks:
        hits = [i for i in range(len(days)) if test(i)]
        if not hits or (wtype == "heat" and len(hits) < 2):
            continue
        out.append(
            _weather_signal(
                c,
                item,
                wtype,
                sev(hits),
                days[hits[0]],
                days[hits[-1]],
                today,
                f"Open-Meteo: {text(hits)}",
                f"https://open-meteo.com/en/docs#latitude={item['lat']:.3f}&longitude={item['lon']:.3f}",
                dict(source="Open-Meteo"),
            )
        )
    return out
