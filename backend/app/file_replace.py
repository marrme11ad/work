"""Putting a finished file in place of an old one in a single step, on Windows as well as macOS and Linux.

Files that are read while the server runs (the state of an import, the UI notes, the secrets file, an organization's
database after an import) are first written under a temporary name and then moved over the old file with
os.replace, so nobody ever reads half a file.

Windows refuses that move ("Access is denied") while any other program has the old file open, even for a moment:
a virus scanner or the search indexer looking at a file that was just written, or a request of this server that is
reading it. Those moments are short, so on Windows the move is tried again for a few seconds before giving up.
macOS and Linux allow the move at once.
"""

import os
import time
from pathlib import Path

RETRY_SECONDS = 5.0
PAUSE_SECONDS = 0.05


def replace(source: Path, target: Path) -> None:
    """Move `source` over `target` in one step, waiting a little for other programs to let go of `target`."""
    give_up_at = time.monotonic() + RETRY_SECONDS
    while True:
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if os.name != "nt" or time.monotonic() > give_up_at:
                raise
            time.sleep(PAUSE_SECONDS)
