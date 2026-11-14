"""Secret credentials: the API keys and passwords this server uses to reach other services.

Secrets are never written in the code, in site_config.json or anywhere else inside the project folder,
so copying, zipping or committing the project can never include them.

Where each secret is looked up (the first place that has it wins):

1. A file named by the environment variable <NAME>_FILE that contains only the secret.
   Docker and Kubernetes mount secrets this way.
2. The environment variable <NAME>. Hosting providers' secret managers set these.
3. The local secrets file, for running on your own computer:
       ~/.config/supply-chain-ai/secrets.env      (or the path in SCM_SECRETS_FILE)
   It is created readable by your user only, and the server refuses to start if any other user of the
   computer could read it. Manage it with the commands below instead of editing it by hand.

How secrets are kept from leaking once loaded:

- Values are wrapped in `Secret`, which prints as "***". The real value is only available through
  `.reveal()`, which is called in one place per secret: where the request to that service is built.
- Copies in environment variables are removed after reading, so child processes don't inherit them.
- No API endpoint returns a secret, and none is sent to the browser, logged, cached or stored in a database.

Command line (run from the backend folder):

    python -m app.security.credentials list            which secrets are set, and where each comes from
    python -m app.security.credentials set NAME        store a secret (you are asked for it; typing is hidden)
    python -m app.security.credentials remove NAME     delete a secret from the local secrets file
    python -m app.security.credentials path            show where the local secrets file is
"""

import getpass
import logging
import os
import sys
import threading
from pathlib import Path

from .. import file_replace

log = logging.getLogger("credentials")

# Every secret the application knows, with what it is for. Other names in the secrets file are ignored.
KNOWN_SECRETS = (
    ("STRIPE_SECRET_KEY", "Stripe key for taking payments"),
    ("STRIPE_WEBHOOK_SECRET", "Stripe key for checking payment notifications"),
    ("ANTHROPIC_API_KEY", "Anthropic key for the optional AI news analysis"),
    ("OPEN_METEO_API_KEY", "Open-Meteo commercial key for weather outside the US"),
    ("SMTP_PASSWORD", "Sign-in for the outgoing email server"),
)
SECRET_NAMES = dict(KNOWN_SECRETS)
OWNER_ONLY_FILE = 0o600
OWNER_ONLY_FOLDER = 0o700
ACCESS_BY_OTHERS = 0o077  # any permission for the file's group or for everyone else


class Secret:
    """A secret value that hides itself when printed, logged or shown in an error message."""

    __slots__ = ("_value",)

    def __init__(self, value: str = ""):
        self._value = value

    def reveal(self) -> str:
        """The real value. Call this only at the point where the secret is sent to its service."""
        return self._value

    def __bool__(self) -> bool:
        return bool(self._value)

    def __repr__(self) -> str:
        return "Secret(***)" if self._value else "Secret(not set)"

    __str__ = __repr__


class InsecureSecretsFile(Exception):
    """The local secrets file could be read or changed by another user of this computer."""


def secrets_file() -> Path:
    """Path of the local secrets file. It is outside the project folder on purpose."""
    override = os.environ.get("SCM_SECRETS_FILE")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "supply-chain-ai" / "secrets.env"


# ---------------------------------------------------------------- reading


def _require_owner_only(path: Path) -> None:
    if os.name == "nt":
        return  # Windows has no owner/group/other permission bits; a user's profile folder is private by default
    status = path.stat()
    if status.st_uid != os.getuid():
        raise InsecureSecretsFile(
            f"{path} belongs to another user of this computer. Create your own with: "
            f"python -m app.security.credentials set NAME"
        )
    if status.st_mode & ACCESS_BY_OTHERS:
        raise InsecureSecretsFile(f"{path} can be read by other users of this computer. Fix it with: chmod 600 {path}")


def _read_secrets_file(path: Path) -> dict[str, str]:
    """Parse NAME=value lines. Blank lines and lines starting with # are skipped."""
    if not path.exists():
        return {}
    _require_owner_only(path)
    values = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, separator, value = line.partition("=")
        name, value = name.strip(), value.strip()
        if not separator or name not in SECRET_NAMES:
            log.warning(
                "Line %d of the secrets file is not a known secret and was ignored", number
            )  # never log the line
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[name] = value
    return values


def _read_environment() -> dict[str, str]:
    """Secrets given as <NAME>_FILE or <NAME> environment variables. The variables are removed afterwards."""
    values = {}
    for name in SECRET_NAMES:
        file_path = os.environ.pop(f"{name}_FILE", None)
        value = os.environ.pop(name, None)
        if file_path:
            value = Path(file_path).read_text(encoding="utf-8").strip()
        if value:
            values[name] = value
    return values


_lock = threading.Lock()
_from_environment: dict[str, str] | None = None
_from_file: dict[str, str] = {}
_file_version: tuple | None = None  # what the secrets file looked like when it was last read (see _file_state)


def _file_state(path: Path) -> tuple:
    """Changes whenever the file is rewritten. The modification time alone can miss a change: on Windows it moves
    in steps of about 16 milliseconds. Each rewrite is a new file (see _write_secrets_file), with a new file ID."""
    try:
        status = path.stat()
    except OSError:
        return (str(path), None, None, None)  # no file, so no time, size or file ID
    return (str(path), status.st_mtime_ns, status.st_size, status.st_ino)


def load() -> None:
    """Read every secret now. Called at startup so an unsafe secrets file stops the server with a clear message."""
    global _from_environment, _from_file, _file_version
    with _lock:
        if _from_environment is None:
            _from_environment = _read_environment()
        path = secrets_file()
        state = _file_state(path)
        if state != _file_version:  # first read, or the file changed since: pick up the new values
            _from_file = _read_secrets_file(path)
            _file_version = state


def get(name: str) -> Secret:
    """The secret called `name`, or an empty Secret (which is false) if it isn't set anywhere."""
    if name not in SECRET_NAMES:
        raise KeyError(f"{name} is not a known secret. Add it to SECRET_NAMES first.")
    load()
    return Secret(_from_environment.get(name) or _from_file.get(name) or "")


def source(name: str) -> str | None:
    """Where the secret comes from: "environment", "secrets file" or None if it isn't set."""
    load()
    if _from_environment.get(name):
        return "environment"
    return "secrets file" if _from_file.get(name) else None


def forget() -> None:
    """Drop everything read so far, so the next `get` reads again. Used by tests."""
    global _from_environment, _from_file, _file_version
    with _lock:
        _from_environment, _from_file, _file_version = None, {}, None


# ---------------------------------------------------------------- writing (command line only)


def _write_secrets_file(path: Path, values: dict[str, str]) -> None:
    """Replace the secrets file in one step, readable by its owner only."""
    if not path.parent.exists():
        path.parent.mkdir(parents=True, mode=OWNER_ONLY_FOLDER)
    temporary = path.with_name(path.name + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, OWNER_ONLY_FILE)
    with os.fdopen(descriptor, "w", encoding="utf-8") as f:
        f.write(
            "# Secrets for Supply Chain AI. Keep this file private and never copy it into the project.\n"
            "# Change it with: python -m app.security.credentials set NAME\n"
        )
        for name in sorted(values):
            f.write(f"{name}={values[name]}\n")
    os.chmod(temporary, OWNER_ONLY_FILE)  # in case a temporary file with wider permissions was left behind
    file_replace.replace(temporary, path)


def store(name: str, value: str) -> None:
    """Save one secret in the local secrets file."""
    if name not in SECRET_NAMES:
        raise KeyError(f"Unknown secret name. Choose one of: {', '.join(SECRET_NAMES)}")
    value = value.strip()
    if not value or any(ch.isspace() for ch in value):
        raise ValueError("A secret can't be empty or contain spaces or line breaks")
    path = secrets_file()
    values = _read_secrets_file(path)
    values[name] = value
    _write_secrets_file(path, values)


def remove(name: str) -> bool:
    """Delete one secret from the local secrets file. Returns False if it wasn't there."""
    path = secrets_file()
    values = _read_secrets_file(path)
    if name not in values:
        return False
    del values[name]
    _write_secrets_file(path, values)
    return True


def _describe(name: str) -> str:
    where = source(name)
    if not where:
        return "not set"
    value = get(name).reveal()
    hint = f", ends in ...{value[-4:]}" if len(value) >= 20 else ""
    return f"set in the {where} ({len(value)} characters{hint})"


def main(arguments: list[str]) -> int:
    command = arguments[0] if arguments else ""
    name = arguments[1] if len(arguments) > 1 else ""
    try:
        if command == "path":
            print(secrets_file())
        elif command == "list":
            for known, purpose in SECRET_NAMES.items():
                print(f"{known:<24} {_describe(known):<52} {purpose}")
        elif command == "set" and name:
            if name not in SECRET_NAMES:
                print(f"Unknown secret name. Choose one of: {', '.join(SECRET_NAMES)}")
                return 1
            store(name, getpass.getpass(f"{name} (typing is hidden): "))
            print(f"Saved in {secrets_file()}. A running server starts using it straight away.")
        elif command == "remove" and name:
            print("Removed." if remove(name) else "That secret isn't in the local secrets file.")
        else:
            print(__doc__)
            return 1
    except (InsecureSecretsFile, ValueError) as problem:
        print(problem)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
