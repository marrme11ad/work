"""Turning the text found in a file into numbers and dates: "$19.99", "1,240", "1.240,50", "11/02/2026",
"2 Nov 2026", "20261102" and Excel's own date numbers."""

import re
from collections import Counter
from datetime import date, timedelta
from typing import NamedTuple

DAY_FIRST, MONTH_FIRST, YEAR_FIRST = "dmy", "mdy", "ymd"

# Currency signs and codes around a number. The signs are written by name (re reads \N{...}), so the file stays ASCII.
_CURRENCY = re.compile(
    r"[$\N{EURO SIGN}\N{POUND SIGN}\N{YEN SIGN}\N{INDIAN RUPEE SIGN}\N{RUBLE SIGN}\N{WON SIGN}"
    r"\N{TURKISH LIRA SIGN}\N{NEW SHEQEL SIGN}\N{THAI CURRENCY SYMBOL BAHT}]"
    r"|(?<![A-Za-z])(?:USD|EUR|GBP|CAD|AUD|JPY|CNY|CHF|SEK|NOK|DKK|PLN|MXN|INR|BRL)(?![A-Za-z])",
    re.I,
)
# Spaces people put between the thousands of a number, and the apostrophe some countries use there (1'240)
_SPACES = re.compile(r"[\s\N{NO-BREAK SPACE}\N{NARROW NO-BREAK SPACE}\N{THIN SPACE}']")
_THOUSANDS_COMMA = re.compile(r"^\d{1,3}(,\d{3})+$")
_THOUSANDS_DOT = re.compile(r"^\d{1,3}(\.\d{3}){2,}$")


def parse_number(text: str) -> float:
    """A number as people write it. Raises ValueError for anything else."""
    t = _SPACES.sub("", _CURRENCY.sub("", text.strip()))
    if not t:
        raise ValueError("is empty")
    negative = False
    if t.startswith("(") and t.endswith(")"):
        negative, t = True, t[1:-1]
    if t.endswith("-") and t[:-1].replace(".", "").replace(",", "").isdigit():
        negative, t = True, t[:-1]
    if t.startswith("-"):
        negative, t = True, t[1:]
    elif t.startswith("+"):
        t = t[1:]
    if "," in t and "." in t:
        decimal = "," if t.rfind(",") > t.rfind(".") else "."
        thousands = "." if decimal == "," else ","
        t = t.replace(thousands, "").replace(decimal, ".")
    elif "," in t:
        t = t.replace(",", "") if _THOUSANDS_COMMA.match(t) else t.replace(",", ".")
    elif _THOUSANDS_DOT.match(t):
        t = t.replace(".", "")
    if not re.fullmatch(r"\d+(\.\d+)?|\.\d+", t):
        raise ValueError(f"'{text.strip()}' is not a number")
    value = float(t)
    return -value if negative else value


def parse_int(text: str) -> int:
    return int(round(parse_number(text)))


def looks_numeric(text: str) -> bool:
    try:
        parse_number(text)
        return True
    except ValueError:
        return False


# ---------------------------------------------------------------- dates

MONTHS = {
    name: number
    for number, names in enumerate(
        (
            ("jan", "january"),
            ("feb", "february"),
            ("mar", "march"),
            ("apr", "april"),
            ("may",),
            ("jun", "june"),
            ("jul", "july"),
            ("aug", "august"),
            ("sep", "sept", "september"),
            ("oct", "october"),
            ("nov", "november"),
            ("dec", "december"),
        ),
        start=1,
    )
    for name in names
}
_YEAR_FIRST = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)")
_COMPACT = re.compile(r"^(\d{4})(\d{2})(\d{2})(?:[ T]\d.*)?$")
_NUMERIC = re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})(?!\d)")
_DAY_MONTH_NAME = re.compile(r"^(\d{1,2})(?:st|nd|rd|th)?[ .\-/]+([A-Za-z]{3,9})\.?,?[ .\-/]+(\d{4}|\d{2})(?!\d)")
_MONTH_NAME_DAY = re.compile(r"^([A-Za-z]{3,9})\.?[ .\-/]+(\d{1,2})(?:st|nd|rd|th)?,?[ .\-/]+(\d{4}|\d{2})(?!\d)")
_SERIAL = re.compile(r"^(\d{5})(\.\d+)?$")


def _year(text: str) -> int:
    y = int(text)
    return y if len(text) == 4 else (2000 + y if y < 70 else 1900 + y)


def _make(y: int, m: int, d: int) -> date:
    try:
        return date(y, m, d)
    except ValueError:
        raise ValueError("not a real date") from None


class NumericDate(NamedTuple):
    """A date written like 11/02/2026: `a` and `b` are its first two numbers, one the day and the other the month,
    and which is which is not part of the text."""

    a: int
    b: int
    year: int


def date_parts(text: str) -> date | NumericDate | None:
    """What kind of date this is: the date itself when only one reading is possible, a NumericDate for
    11/02/2026, or None if it is not a date."""
    t = text.strip()
    if m := _YEAR_FIRST.match(t):
        return _make(int(m[1]), int(m[2]), int(m[3]))
    if m := _COMPACT.match(t):
        return _make(int(m[1]), int(m[2]), int(m[3]))
    if m := _NUMERIC.match(t):
        return NumericDate(int(m[1]), int(m[2]), _year(m[3]))
    if (m := _DAY_MONTH_NAME.match(t)) and m[2].lower() in MONTHS:
        return _make(_year(m[3]), MONTHS[m[2].lower()], int(m[1]))
    if (m := _MONTH_NAME_DAY.match(t)) and m[1].lower() in MONTHS:
        return _make(_year(m[3]), MONTHS[m[1].lower()], int(m[2]))
    if m := _SERIAL.match(t):  # a date number from Excel
        serial = int(m[1])
        if 20000 <= serial <= 80000:
            return date(1899, 12, 30) + timedelta(days=serial)
    return None


def parse_date(text: str, order: str | None) -> date:
    """Raises ValueError. `order` says whether 11/02/2026 is day first or month first."""
    try:
        parts = date_parts(text)
    except ValueError:
        raise ValueError(f"'{text.strip()}' is not a real date") from None
    if parts is None:
        raise ValueError(f"'{text.strip()}' is not a date")
    if isinstance(parts, date):
        return parts
    a, b, y = parts
    if order == DAY_FIRST:
        return _make(y, b, a)
    if order == MONTH_FIRST:
        return _make(y, a, b)
    if a > 12 >= b:
        return _make(y, b, a)
    if b > 12 >= a:
        return _make(y, a, b)
    if a == b:
        return _make(y, a, b)
    raise ValueError(f"'{text.strip()}' could be day first or month first")


def detect_dates(values: list[str]) -> dict | None:
    """Is this column a date column and, if it is written as 11/02/2026, is the order known?

    Returns None if fewer than 80% of the values are dates. Otherwise {"order": "ymd" | "dmy" | "mdy" |
    "ambiguous", "examples": [...]}; examples are the values that could be read both ways."""
    seen = [v for v in values if v.strip()]
    if not seen:
        return None
    fixed = day_first = month_first = unclear = 0
    examples: list[str] = []
    for v in seen:
        try:
            parts = date_parts(v)
        except ValueError:
            continue
        if parts is None:
            continue
        if isinstance(parts, date):
            fixed += 1
            continue
        a, b, _y = parts
        if a > 12 >= b:
            day_first += 1
        elif b > 12 >= a:
            month_first += 1
        elif a == b:
            fixed += 1
        elif a <= 12 and b <= 12:
            unclear += 1
            if len(examples) < 3 and v not in examples:
                examples.append(v)
    if (fixed + day_first + month_first + unclear) < 0.8 * len(seen):
        return None
    if day_first and day_first >= month_first:
        order = DAY_FIRST
    elif month_first:
        order = MONTH_FIRST
    elif unclear:
        order = "ambiguous"
    else:
        order = YEAR_FIRST
    return {"order": order, "examples": examples}


def sample_values(values: list[str], limit: int = 3000) -> list[str]:
    """Up to `limit` values spread over the whole column, for judging what the column holds."""
    if len(values) <= limit:
        return values
    step = len(values) / limit
    return [values[int(i * step)] for i in range(limit)]


def most_common(values: list[str]) -> str:
    return Counter(values).most_common(1)[0][0] if values else ""
