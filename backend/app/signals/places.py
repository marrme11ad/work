"""Countries, regions and currencies for locations and supplier countries.

Supplier countries are free text ("USA", "Viet Nam", "PRC"...), so `country_code` maps common
names and aliases to ISO 3166-1 alpha-2 codes. Add a row below if a country you buy from is missing.

Accented letters in names are written as named Unicode escapes, so this file stays plain ASCII.
"""

import re
from datetime import date, timedelta

# ISO code -> (name, currency, extra aliases)
COUNTRIES: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "AE": ("United Arab Emirates", "AED", ("uae", "emirates")),
    "AR": ("Argentina", "ARS", ()),
    "AT": ("Austria", "EUR", ()),
    "AU": ("Australia", "AUD", ()),
    "BD": ("Bangladesh", "BDT", ()),
    "BE": ("Belgium", "EUR", ()),
    "BG": ("Bulgaria", "BGN", ()),
    "BR": ("Brazil", "BRL", ("brasil",)),
    "CA": ("Canada", "CAD", ()),
    "CH": ("Switzerland", "CHF", ()),
    "CL": ("Chile", "CLP", ()),
    "CN": ("China", "CNY", ("prc", "people's republic of china", "mainland china")),
    "CO": ("Colombia", "COP", ()),
    "CZ": ("Czechia", "CZK", ("czech republic",)),
    "DE": ("Germany", "EUR", ("deutschland",)),
    "DK": ("Denmark", "DKK", ()),
    "EG": ("Egypt", "EGP", ()),
    "ES": ("Spain", "EUR", ("espana", "espa\N{LATIN SMALL LETTER N WITH TILDE}a")),
    "FI": ("Finland", "EUR", ()),
    "FR": ("France", "EUR", ()),
    "GB": ("United Kingdom", "GBP", ("uk", "great britain", "britain", "england", "scotland", "wales")),
    "GR": ("Greece", "EUR", ()),
    "HK": ("Hong Kong", "HKD", ()),
    "HU": ("Hungary", "HUF", ()),
    "ID": ("Indonesia", "IDR", ()),
    "IE": ("Ireland", "EUR", ()),
    "IL": ("Israel", "ILS", ()),
    "IN": ("India", "INR", ()),
    "IT": ("Italy", "EUR", ("italia",)),
    "JP": ("Japan", "JPY", ()),
    "KH": ("Cambodia", "KHR", ()),
    "KR": ("South Korea", "KRW", ("korea", "republic of korea")),
    "LK": ("Sri Lanka", "LKR", ()),
    "MA": ("Morocco", "MAD", ()),
    "MX": ("Mexico", "MXN", ("m\N{LATIN SMALL LETTER E WITH ACUTE}xico",)),
    "MY": ("Malaysia", "MYR", ()),
    "NL": ("Netherlands", "EUR", ("holland", "the netherlands")),
    "NO": ("Norway", "NOK", ()),
    "NZ": ("New Zealand", "NZD", ()),
    "PE": ("Peru", "PEN", ()),
    "PH": ("Philippines", "PHP", ()),
    "PK": ("Pakistan", "PKR", ()),
    "PL": ("Poland", "PLN", ()),
    "PT": ("Portugal", "EUR", ()),
    "RO": ("Romania", "RON", ()),
    "SA": ("Saudi Arabia", "SAR", ()),
    "SE": ("Sweden", "SEK", ()),
    "SG": ("Singapore", "SGD", ()),
    "TH": ("Thailand", "THB", ()),
    "TR": ("T\N{LATIN SMALL LETTER U WITH DIAERESIS}rkiye", "TRY", ("turkey", "turkiye")),
    "TW": ("Taiwan", "TWD", ("republic of china", "chinese taipei")),
    "US": ("United States", "USD", ("usa", "u.s.", "u.s.a.", "united states of america", "america")),
    "VN": ("Vietnam", "VND", ("viet nam",)),
    "ZA": ("South Africa", "ZAR", ()),
}

US_STATES = {
    "AL": "Alabama",
    "AK": "Alaska",
    "AZ": "Arizona",
    "AR": "Arkansas",
    "CA": "California",
    "CO": "Colorado",
    "CT": "Connecticut",
    "DE": "Delaware",
    "DC": "District of Columbia",
    "FL": "Florida",
    "GA": "Georgia",
    "HI": "Hawaii",
    "ID": "Idaho",
    "IL": "Illinois",
    "IN": "Indiana",
    "IA": "Iowa",
    "KS": "Kansas",
    "KY": "Kentucky",
    "LA": "Louisiana",
    "ME": "Maine",
    "MD": "Maryland",
    "MA": "Massachusetts",
    "MI": "Michigan",
    "MN": "Minnesota",
    "MS": "Mississippi",
    "MO": "Missouri",
    "MT": "Montana",
    "NE": "Nebraska",
    "NV": "Nevada",
    "NH": "New Hampshire",
    "NJ": "New Jersey",
    "NM": "New Mexico",
    "NY": "New York",
    "NC": "North Carolina",
    "ND": "North Dakota",
    "OH": "Ohio",
    "OK": "Oklahoma",
    "OR": "Oregon",
    "PA": "Pennsylvania",
    "RI": "Rhode Island",
    "SC": "South Carolina",
    "SD": "South Dakota",
    "TN": "Tennessee",
    "TX": "Texas",
    "UT": "Utah",
    "VT": "Vermont",
    "VA": "Virginia",
    "WA": "Washington",
    "WV": "West Virginia",
    "WI": "Wisconsin",
    "WY": "Wyoming",
}

# Lunar New Year: factories in these countries typically close for 1-3 weeks around it, and public
# holiday data for some of them (Taiwan, Vietnam's Tet) is missing from the free holiday API.
LUNAR_NEW_YEAR = {
    2026: "2026-02-17",
    2027: "2027-02-06",
    2028: "2028-01-26",
    2029: "2029-02-13",
    2030: "2030-02-03",
    2031: "2031-01-23",
}
LUNAR_NEW_YEAR_COUNTRIES = ("CN", "TW", "VN", "HK")


def known_closures(year: int) -> list[dict]:
    """Multi-day factory shutdowns that single-day public-holiday data understates."""
    out = []
    if year in LUNAR_NEW_YEAR:
        d = date.fromisoformat(LUNAR_NEW_YEAR[year])
        out += [
            dict(
                country=cc,
                name="Lunar New Year factory closures",
                start=d - timedelta(days=3),
                end=d + timedelta(days=11),
                extra_days=14,
            )
            for cc in LUNAR_NEW_YEAR_COUNTRIES
        ]
    out.append(
        dict(
            country="CN",
            name="Golden Week (National Day)",
            start=date(year, 10, 1),
            end=date(year, 10, 7),
            extra_days=7,
        )
    )
    out.append(
        dict(country="CN", name="Labour Day holiday", start=date(year, 5, 1), end=date(year, 5, 5), extra_days=5)
    )
    return out


_ALIASES = {}
for _code, (_name, _cur, _extra) in COUNTRIES.items():
    for _alias in (_code, _name, *_extra):
        _ALIASES[_alias.lower()] = _code
_STATE_BY_NAME = {v.lower(): k for k, v in US_STATES.items()}


def country_code(text: str | None) -> str | None:
    """ISO code for a country name, alias or code; None if not recognised."""
    if not text:
        return None
    t = re.sub(r"\s+", " ", text.strip().lower())
    return _ALIASES.get(t) or _ALIASES.get(t.removeprefix("the "))


def country_name(code: str | None) -> str:
    return COUNTRIES[code][0] if code in COUNTRIES else (code or "")


def currency(code: str | None) -> str | None:
    return COUNTRIES[code][1] if code in COUNTRIES else None


def us_state_code(name_or_code: str | None) -> str | None:
    if not name_or_code:
        return None
    t = name_or_code.strip()
    return t.upper() if t.upper() in US_STATES else _STATE_BY_NAME.get(t.lower())


def split_city(city: str) -> tuple[str, str | None]:
    """'Newark, NJ' -> ('Newark', 'NJ'); 'Columbus, OH (e-com FC)' -> ('Columbus', 'OH')."""
    clean = re.sub(r"\([^()]*\)", "", city).strip()  # drop notes in brackets; this pattern cannot backtrack
    parts = [p.strip() for p in clean.split(",") if p.strip()]
    if not parts:
        return "", None
    return parts[0], (parts[1] if len(parts) > 1 else None)
