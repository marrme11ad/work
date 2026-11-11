"""News signals: GDELT headlines sorted into supply-chain topics, with a coverage-spike test.

When AI news analysis is on (news_ai.py), it reads the headlines behind medium and high signals.
"""

import math
import re
from datetime import date, datetime, timedelta, timezone
from statistics import median

from . import news_ai, sources
from .common import SEVERITY_RANK, name_list, now_iso
from .sources import SourceError

# Headline topics: each pattern sorts a headline into a topic; `effect` says what it means for a buyer.
SPORTS = re.compile(
    r"\b(cricket|baseball|football|soccer|nba|nfl|mlb|nhl|striker|wicket|innings|bowler|batting|"
    r"pitcher|goalkeeper|league|match|ufc|boxing)\b",
    re.I,
)
TOPICS = [
    dict(
        id="strike",
        label="Labor strike",
        effect="supply",
        lead_days=7,
        exclude=SPORTS,
        pattern=r"\b(strikes?|striking|strikers|walk-?outs?|picket\w*|lockouts?|work stoppages?|industrial action)\b",
    ),
    dict(
        id="port",
        label="Port & shipping disruption",
        effect="supply",
        lead_days=7,
        pattern=r"\b(ports?|shipping|containers?|freight|vessels?|canal|cargo|terminals?)\b.{0,60}\b(delay\w*|clos\w*|"
        r"congest\w*|halt\w*|suspend\w*|disrupt\w*|backlog\w*|surcharge\w*|blocked|shut\w*)\b|\b(delay\w*|clos\w*|"
        r"congest\w*|halt\w*|suspend\w*|disrupt\w*|backlog\w*|blocked|shut\w*)\b.{0,60}\b(ports?|shipping|"
        r"containers?|freight|cargo|terminals?)\b",
    ),
    dict(
        id="disaster",
        label="Natural disaster",
        effect="supply",
        lead_days=5,
        pattern=r"\b(earthquakes?|quake|typhoons?|hurricanes?|cyclones?|floods?|flooding|wildfires?|tsunami|"
        r"landslides?|tornado(es)?|volcan\w*)\b",
    ),
    dict(
        id="industrial",
        label="Factory & power problems",
        effect="supply",
        lead_days=5,
        pattern=r"\b(factory|factories|plant|warehouse|refinery|mill)\b.{0,60}\b(fire|blaze|explosion|blast|shut\w*|"
        r"closure|closed|halt\w*)\b|\b(power (outages?|cuts?|rationing|shortages?)|blackouts?|rolling outages)\b",
    ),
    dict(
        id="trade",
        label="Tariffs & trade policy",
        effect="cost",
        lead_days=0,
        pattern=r"\b(tariffs?|sanctions?|export (bans?|controls?|curbs?|restrictions?)|import (bans?|duties|duty)|"
        r"embargo\w*|anti-dumping|trade war|customs (delays?|holds?|crackdown))\b",
    ),
    dict(
        id="shortage",
        label="Shortages & price spikes",
        effect="cost",
        lead_days=0,
        pattern=r"\b(shortages?|price (hikes?|surges?|spikes?|jumps?|increases?)|prices? (soar\w*|jump\w*|surg\w*|"
        r"spik\w*|ris(e|es|ing))|rationing|panic buying)\b",
    ),
    dict(
        id="unrest",
        label="Unrest & security",
        effect="supply",
        lead_days=3,
        pattern=r"\b(protests?|protesters|riots?|curfews?|unrest|coup|clashes|martial law|state of emergency|blockades?)\b",
    ),
    dict(
        id="recall",
        label="Product recalls & safety",
        effect="review",
        lead_days=0,
        pattern=r"\b(recalls?|recalled|contaminat\w*|safety (warning|alert)s?)\b",
    ),
    dict(
        id="event",
        label="Big local event",
        effect="demand_up",
        lead_days=0,
        location_only=True,
        pattern=r"\b(festival|concert|marathon|convention|expo|tournament|championship|parade)\b",
    ),
]
for _t in TOPICS:
    _t["re"] = re.compile(_t["pattern"], re.I)
TOPIC_BY_ID = {t["id"]: t for t in TOPICS}
# GDELT search terms (the topic rules above then sort the headlines)
COUNTRY_TERMS = (
    "strike OR port OR shipping OR freight OR tariff OR sanctions OR embargo OR earthquake OR typhoon "
    "OR flood OR factory OR blackout OR protest OR shortage OR recall"
)
LOCATION_TERMS = (
    "strike OR port OR flood OR hurricane OR storm OR blizzard OR wildfire OR blackout OR protest "
    "OR festival OR marathon OR shortage OR closure"
)
TIMES = "\N{MULTIPLICATION SIGN}"  # "6.5x the usual coverage", with a proper multiplication sign
MIN_ARTICLES = 6  # a topic needs this many headlines in 24 h, or a coverage spike


def coverage_spike(volume: list[tuple[str, int]]) -> dict | None:
    """Compare the last 24 hours of coverage with the median day of the previous ~12 days."""
    if len(volume) < 7:
        return None
    now = datetime.now(timezone.utc)
    by_day = dict(volume)
    today, yesterday = now.date().isoformat(), (now.date() - timedelta(days=1)).isoformat()
    frac = (now.hour * 60 + now.minute) / 1440
    recent = by_day.get(today, 0) + by_day.get(yesterday, 0) * (1 - frac)
    baseline = [v for d, v in volume if d < yesterday]
    if len(baseline) < 5:
        return None
    normal = median(baseline)
    mad = median(abs(v - normal) for v in baseline)
    ratio = recent / max(normal, 1.0)
    z = (recent - normal) / (1.4826 * mad + math.sqrt(normal) + 1)
    return dict(
        recent=round(recent),
        normal=round(normal, 1),
        ratio=round(ratio, 1),
        spike=recent >= 8 and ratio >= 2.5 and z >= 3,
    )


def _dedupe(articles: list[dict]) -> list[dict]:
    seen, out = set(), []
    for a in articles:
        k = re.sub(r"\W+", " ", a["title"].lower()).strip()[:90]
        if k and k not in seen:
            seen.add(k)
            out.append(a)
    return out


def news_candidates(item: dict) -> list[dict]:
    articles = _dedupe(sources.gdelt_articles(item["query"]))
    try:
        spike = coverage_spike(sources.gdelt_daily_volume(item["query"]))
    except SourceError:
        spike = None
    by_topic: dict[str, list[dict]] = {}
    for a in articles:
        for t in TOPICS:
            if t.get("location_only") and item["kind"] != "location":
                continue
            if t["re"].search(a["title"]) and not (t.get("exclude") and t["exclude"].search(a["title"])):
                by_topic.setdefault(t["id"], []).append(a)
    out = []
    for tid, arts in by_topic.items():
        t, n = TOPIC_BY_ID[tid], len(arts)
        is_spike = bool(spike and spike["spike"] and n / max(1, len(articles)) >= 0.2)
        if not is_spike and n < MIN_ARTICLES:
            continue
        severity = (
            "high"
            if is_spike and n >= 10 and t["effect"] in ("supply", "cost")
            else "medium"
            if is_spike or n >= 10
            else "low"
        )
        out.append(dict(item=item, topic=t, articles=arts, spike=spike if is_spike else None, severity=severity))
    # One signal per place and effect: a port strike matches both "strike" and "port", and two signals would
    # suggest the same extra lead time twice.
    merged: dict[str, dict] = {}
    for cand in sorted(out, key=lambda x: -len(x["articles"])):
        host = merged.get(cand["topic"]["effect"])
        if not host:
            merged[cand["topic"]["effect"]] = dict(cand, topics=[(cand["topic"]["label"], len(cand["articles"]))])
            continue
        urls = {a["url"] for a in host["articles"]}
        host["articles"] = host["articles"] + [a for a in cand["articles"] if a["url"] not in urls]
        host["topics"].append((cand["topic"]["label"], len(cand["articles"])))
        host["spike"] = host["spike"] or cand["spike"]
        if SEVERITY_RANK[cand["severity"]] > SEVERITY_RANK[host["severity"]]:
            host["severity"] = cand["severity"]
    return list(merged.values())


def news_signal(cand: dict, today: date, prior_ai: dict | None) -> dict:
    item, t, arts = cand["item"], cand["topic"], cand["articles"]
    is_loc = item["kind"] == "location"
    where = f"{item['name']} ({item['city']})" if is_loc else item["name"]
    severity, duration = cand["severity"], 14 if t["effect"] == "supply" else 7

    reading = prior_ai
    if reading is None and SEVERITY_RANK[severity] >= 1:
        reading = news_ai.explain(" / ".join(label for label, _ in cand["topics"]), item["label"], arts)
        if reading:
            reading["at"] = now_iso()
    if reading:
        severity = reading["severity"] if reading["relevant"] else "low"
        duration = reading["expected_duration_days"]

    parts = [f"{len(arts)} matching news articles in the last 24 hours"]
    if cand["spike"]:
        s = cand["spike"]
        parts[0] += f", {s['ratio']}{TIMES} the usual coverage (about {s['recent']} vs {s['normal']} a day)"
    sup_names = [s["name"] for s in item.get("suppliers", [])]
    effect = {
        ("supply", False): f"Could delay orders from {name_list(sup_names)}.",
        ("supply", True): f"Could delay deliveries into {item['name']}.",
        ("cost", False): f"Could raise prices from {name_list(sup_names)}.",
        ("cost", True): "Could raise local costs.",
        ("demand_up", True): "Could lift local demand for a few days.",
        ("review", False): "Check whether any of your products are affected.",
        ("review", True): "Check whether any of your products are affected.",
    }.get((t["effect"], is_loc), "")
    summary = f"{parts[0]}. {effect}"
    if len(cand["topics"]) > 1:
        summary += " Topics: " + ", ".join(f"{label} ({n})" for label, n in cand["topics"]) + "."

    adjustments = []
    end = today + timedelta(days=duration)
    if reading and (not reading["relevant"] or reading["direction"] == "none"):
        pass
    elif t["effect"] == "supply" and not is_loc and item.get("suppliers"):
        days = math.ceil(t["lead_days"] * (1.5 if severity == "high" else 1))
        adjustments.append(
            dict(
                kind="lead_time",
                days=days,
                supplier_ids=[s["id"] for s in item["suppliers"]],
                starts_on=today.isoformat(),
                ends_on=end.isoformat(),
            )
        )
    elif t["effect"] == "supply" and is_loc:
        adjustments.append(
            dict(
                kind="lead_time",
                days=5 if severity == "high" else 3,
                location_id=item["location_id"],
                starts_on=today.isoformat(),
                ends_on=min(end, today + timedelta(days=7)).isoformat(),
            )
        )
    elif t["effect"] == "demand_up" and is_loc and item["type"] != "online":
        adjustments.append(
            dict(
                kind="demand",
                pct=10,
                location_id=item["location_id"],
                subject="all products",
                starts_on=today.isoformat(),
                ends_on=(today + timedelta(days=3)).isoformat(),
            )
        )
    review = {
        "cost": "Check upcoming prices with these suppliers and consider ordering ahead.",
        "review": "Check whether any recalled or restricted products are in your range.",
    }.get(t["effect"])

    return dict(
        base_key=f"news:{item['key']}:{t['effect']}",
        kind="news",
        topic=t["label"],
        severity=severity,
        scope="location" if is_loc else "country",
        location_id=item.get("location_id"),
        country_code=item.get("country_code"),
        title=f"{t['label']}: {where}",
        summary=summary,
        details=dict(
            articles=arts[:12],
            spike=cand["spike"],
            query=item["query"],
            suppliers=sup_names,
            article_count=len(arts),
            source="GDELT Project news search",
            link="https://www.gdeltproject.org/",
        ),
        suggestion=dict(adjustments=adjustments, review=None if adjustments else review)
        if (adjustments or review)
        else None,
        ai=reading,
        starts_on=today.isoformat(),
        ends_on=(today + timedelta(days=2)).isoformat(),
    )
