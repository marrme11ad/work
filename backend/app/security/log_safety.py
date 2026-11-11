"""Keeps secrets and forged lines out of the logs.

Two things can go wrong when text from outside is written to a log or printed to an operator's terminal:

- A value with line breaks or terminal control codes can fake extra log lines or change what the
  operator sees. `clean` turns such characters into spaces.
- A few addresses carry a secret token (the one-click unsubscribe link that mail programs call).
  The web server writes every address it serves to its access log; `HideTokensInAccessLog` masks
  anything in an address that looks like a token before the line is written.
"""

import logging
import re
import unicodedata

MAX_LOGGED_LENGTH = 300
HIDDEN = "[hidden]"
# A run of 24 or more letters, digits, "-" or "_" in an address: row IDs and route names are far shorter
_TOKEN_IN_ADDRESS = re.compile(r"(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{24,}(?![A-Za-z0-9_-])")


def clean(value: object, max_length: int = MAX_LOGGED_LENGTH) -> str:
    """`value` as one line of printable text, safe to log or print."""
    line_breaks = ("Zl", "Zp")  # Unicode line and paragraph separators
    text = "".join(
        " " if unicodedata.category(ch)[0] == "C" or unicodedata.category(ch) in line_breaks else ch
        for ch in str(value)
    )
    text = " ".join(text.split())
    return text if len(text) <= max_length else text[:max_length] + "..."


def hide_tokens(address: str) -> str:
    return _TOKEN_IN_ADDRESS.sub(HIDDEN, address)


class HideTokensInAccessLog(logging.Filter):
    """Masks tokens in the request address of the web server's access log lines."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(hide_tokens(arg) if isinstance(arg, str) else arg for arg in record.args)
        return True


def protect_access_log() -> None:
    """Attach the filter to uvicorn's access log. Safe to call more than once."""
    access_log = logging.getLogger("uvicorn.access")
    if not any(isinstance(existing, HideTokensInAccessLog) for existing in access_log.filters):
        access_log.addFilter(HideTokensInAccessLog())
