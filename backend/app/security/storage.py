"""Keeps the data folder private.

The data folder holds every customer's database, the account database (password hashes, session records)
and, in development, saved emails. Only the operating-system user that runs the server should be able to
open any of it, so other accounts on the same machine cannot read customer data.
"""

import logging
import os
from pathlib import Path

log = logging.getLogger("storage")

OWNER_ONLY_FILE = 0o600
OWNER_ONLY_FOLDER = 0o700
NEW_FILES_OWNER_ONLY = 0o077  # process umask: files and folders created later get no group/other access


def restrict_to_owner(data_dir: Path) -> None:
    """Make the data folder, and everything created in it from now on, readable by the server's user only."""
    os.umask(NEW_FILES_OWNER_ONLY)
    data_dir.mkdir(parents=True, exist_ok=True)
    for path in [data_dir, *data_dir.rglob("*")]:
        try:
            os.chmod(path, OWNER_ONLY_FOLDER if path.is_dir() else OWNER_ONLY_FILE)
        except OSError:
            log.warning("Couldn't restrict access to %s", path)
