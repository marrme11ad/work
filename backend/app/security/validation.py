"""Checks for text that people type in: email addresses and names.

Each function returns the cleaned value or raises InvalidInput with a message that is safe to show to
the person. The API turns InvalidInput into a "422 Unprocessable" response (see main.py).

Text is checked on the way in so it is safe to place in email headers and stored records. It is still
escaped on the way out wherever it is put into HTML.
"""

import re
import unicodedata

EMAIL_MAX_LENGTH = 254
EMAIL_NAME_MAX_LENGTH = 64  # the part before the @
NAME_MAX_LENGTH = 120

# Letters, digits and the punctuation allowed in ordinary addresses, then a domain made of dot-separated
# labels. Spaces, commas, brackets and quotes are refused, so one value can never name two recipients
# or add an email header.
_EMAIL = re.compile(
    r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+"
)
# Invisible characters that reorder text on screen and can disguise what a name really says.
# They are listed by Unicode code point so that this file itself contains none of them.
_TEXT_DIRECTION_MARKS = frozenset(
    map(
        chr,
        (
            0x061C,  # Arabic letter mark
            0x200E,
            0x200F,  # left-to-right and right-to-left marks
            0x202A,
            0x202B,
            0x202C,
            0x202D,
            0x202E,  # direction embeddings and overrides
            0x2066,
            0x2067,
            0x2068,
            0x2069,  # direction isolates
        ),
    )
)
_UNSAFE_CATEGORIES = {"Cc", "Cs", "Co", "Cn", "Zl", "Zp"}  # control, surrogate, private-use, unassigned, line breaks


class InvalidInput(ValueError):
    """The input was refused. The message is written for the person who sent it."""


def email(value: str) -> str:
    """A single, lower-case email address."""
    address = value.strip().lower()
    name, _, _ = address.partition("@")
    if len(address) > EMAIL_MAX_LENGTH or len(name) > EMAIL_NAME_MAX_LENGTH or not _EMAIL.fullmatch(address):
        raise InvalidInput("Enter a valid email address")
    return address


def name(value: str, what: str = "Name", max_length: int = NAME_MAX_LENGTH) -> str:
    """One line of ordinary text, such as a person's or a company's name."""
    text = " ".join(value.split())  # trims the ends and turns tabs, line breaks and repeated spaces into one space
    if not text:
        raise InvalidInput(f"{what} is required")
    if len(text) > max_length:
        raise InvalidInput(f"{what} can be at most {max_length} characters")
    if any(ch in _TEXT_DIRECTION_MARKS or unicodedata.category(ch) in _UNSAFE_CATEGORIES for ch in text):
        raise InvalidInput(f"{what} contains characters that aren't allowed")
    return text
