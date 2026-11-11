"""Password rules and password hashing.

Passwords are never stored. Only a scrypt hash is kept, with a random salt for each password, in the form

    scrypt$n=32768,r=8,p=3$<salt>$<hash>

scrypt is deliberately slow and memory-hungry (about 0.1 s and 32 MB per check with the settings below,
which follow OWASP's password-storage guidance), so a stolen database cannot be searched for passwords
quickly. Hashes saved before the work factor was raised ("scrypt$<salt>$<hash>") still verify, and
`needs_upgrade` tells the sign-in code to replace them the next time the person signs in.
"""

import hashlib
import hmac
import secrets
import threading

from ..security.rate_limiting import TooManyAttempts

MIN_LENGTH = 10
MAX_LENGTH = 256  # longer input is refused rather than hashed: hashing very long text wastes CPU

WORK_FACTOR = dict(n=2**15, r=8, p=3)
LEGACY_WORK_FACTOR = dict(n=2**14, r=8, p=1)
MAX_MEMORY_BYTES = 128 * 1024 * 1024  # upper bound scrypt may use for one hash
SALT_BYTES = 16
HASH_BYTES = 32
_TIMING_SALT = b"same-time-for-unknown-accounts"
# Each hash needs about 32 MB for a moment. Only a few run at once, so a burst of sign-in attempts makes
# the others wait their turn instead of using up the server's memory. A request that would wait longer
# than MAX_WAIT_SECONDS is refused ("429 Too Many Requests") rather than left holding a server thread.
MAX_HASHES_AT_ONCE = 4
MAX_WAIT_SECONDS = 5
_hashing_slots = threading.BoundedSemaphore(MAX_HASHES_AT_ONCE)


def problem(password: str) -> str | None:
    """Why `password` breaks the rules, or None if it is acceptable."""
    if len(password) < MIN_LENGTH:
        return f"Password must be at least {MIN_LENGTH} characters."
    if len(password) > MAX_LENGTH:
        return f"Password can be at most {MAX_LENGTH} characters."
    if password.lower() == password or password.upper() == password or not any(ch.isdigit() for ch in password):
        return "Use a mix of upper- and lower-case letters and at least one number."
    return None


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    if not _hashing_slots.acquire(timeout=MAX_WAIT_SECONDS):
        raise TooManyAttempts
    try:
        return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, dklen=HASH_BYTES, maxmem=MAX_MEMORY_BYTES)
    finally:
        _hashing_slots.release()


def spend_hashing_time(password: str) -> None:
    """Do the work of one hash and discard it. Used where a request must take the same time whether or
    not an account exists, so the timing gives nothing away."""
    _scrypt(password, _TIMING_SALT, **WORK_FACTOR)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(SALT_BYTES)
    settings = ",".join(f"{name}={value}" for name, value in WORK_FACTOR.items())
    return f"scrypt${settings}${salt.hex()}${_scrypt(password, salt, **WORK_FACTOR).hex()}"


def _parse(stored: str) -> tuple[dict, bytes, bytes] | None:
    """Split a stored hash into (work factor, salt, hash), or None if it isn't one of ours."""
    parts = stored.split("$")
    try:
        if len(parts) == 3 and parts[0] == "scrypt":
            return LEGACY_WORK_FACTOR, bytes.fromhex(parts[1]), bytes.fromhex(parts[2])
        if len(parts) == 4 and parts[0] == "scrypt":
            work_factor = {name: int(value) for name, value in (item.split("=") for item in parts[1].split(","))}
            if (
                set(work_factor) == {"n", "r", "p"}
                and work_factor["n"] <= 2**20
                and work_factor["r"] <= 32
                and work_factor["p"] <= 16
            ):
                return work_factor, bytes.fromhex(parts[2]), bytes.fromhex(parts[3])
    except ValueError:
        pass
    return None


def verify(password: str, stored: str | None) -> bool:
    """True if `password` matches the stored hash.

    When there is no usable stored hash (unknown account, invited user, demo visitor) a hash is still
    computed, so the time taken doesn't reveal whether an account exists."""
    parsed = _parse(stored) if stored else None
    if len(password) > MAX_LENGTH:
        return False
    if parsed is None:
        spend_hashing_time(password)
        return False
    work_factor, salt, expected = parsed
    try:
        return hmac.compare_digest(_scrypt(password, salt, **work_factor), expected)
    except ValueError:  # a work factor this computer cannot run
        return False


def needs_upgrade(stored: str | None) -> bool:
    """True if the stored hash was made with an older, weaker work factor than the current one."""
    parsed = _parse(stored) if stored else None
    return parsed is not None and parsed[0] != WORK_FACTOR
