"""Nothing that looks like a password, key or token is written into the project's files.

Real secrets live outside the project (see SECURITY.md). This test guards the other half: made-up values
used by tests and examples. A made-up key that is typed into a file looks exactly like a leaked one to
the tools that scan repositories, and once committed it stays in the history. So made-up values come
from tests/support.py, where they are put together from pieces when the tests run.

The test reads every text file of the project and fails if it finds a value shaped like a known kind of
key, or a password, secret, token or key written out next to its name.
"""

import re
import unittest
from pathlib import Path

from tests.support import PASSWORD

PROJECT = Path(__file__).resolve().parents[2]
CHECKED_FILE_TYPES = {".py", ".ts", ".tsx", ".js", ".json", ".md", ".yml", ".yaml", ".toml", ".txt", ".css", ".html"}
# Not part of the source: installed packages, build output, local data, tool caches
SKIPPED_FOLDERS = {"node_modules", ".venv", "dist", "data", ".git", "__pycache__", ".ruff_cache"}
SKIPPED_FILES = {"package-lock.json"}  # written by npm: package names and checksums only

# Values with the shape of a real key or token, whatever they are called
KNOWN_SHAPES = {
    "a Stripe key": re.compile(r"\b[spr]k_(?:live|test)_[A-Za-z0-9]{10,}"),
    "a Stripe webhook secret": re.compile(r"\bwhsec_[A-Za-z0-9]{10,}"),
    "an Anthropic key": re.compile(r"\bsk-ant-[A-Za-z0-9_-]{10,}"),
    "an AWS key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "a GitHub token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    "a private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
}
# A value of 12 or more characters without spaces, written out right after a name that says it is secret
WRITTEN_OUT = re.compile(
    r"""(?ix) (?:password|passwd|secret|token|api_?key) [a-z0-9_]* ["']? \s* [:=] \s* ["'] [a-z0-9_.=+/-]{12,} ["']"""
)


def _checked_files(folder: Path = PROJECT) -> list[Path]:
    """Every text file of the project, except this one (its examples are meant to look like secrets)."""
    files = []
    for path in folder.iterdir():
        if path.is_dir() and path.name not in SKIPPED_FOLDERS:
            files += _checked_files(path)
        elif path.is_file() and path.suffix in CHECKED_FILE_TYPES and path.name not in SKIPPED_FILES:
            files.append(path)
    return [path for path in files if path != Path(__file__).resolve()]


def _lookalikes(text: str) -> list[str]:
    """What in `text` could be mistaken for a secret, as short descriptions."""
    found = [what for what, shape in KNOWN_SHAPES.items() if shape.search(text)]
    if WRITTEN_OUT.search(text):
        found.append("a secret written out next to its name")
    return found


class NoSecretsInSourceTest(unittest.TestCase):
    def test_no_file_contains_anything_that_looks_like_a_secret(self):
        problems = []
        files = _checked_files()
        self.assertGreater(len(files), 100)  # the whole project is being read, not an empty folder
        for path in files:
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
                for what in _lookalikes(line):
                    problems.append(f"{path.relative_to(PROJECT)}:{number} looks like {what}")
        self.assertEqual(problems, [], "Use the made-up values in tests/support.py instead")

    def test_the_check_itself_notices_lookalikes(self):
        # Put together from pieces, like every made-up value, so that nothing in this file looks real
        stripe_like = "_".join(("sk", "live", "51ABC" + "defGH" + "IjklM" + "NOpqr"))
        random_like = "".join(("kV3x", "Qm8Z", "r1Tq", "Lw0p", "Yb7N"))
        examples = (
            f"key = '{stripe_like}'",
            f'PASSWORD = "{PASSWORD}-Battery"',
            f"token: '{random_like}'",
            "-----BEGIN RSA " + "PRIVATE KEY-----",
        )
        for example in examples:
            with self.subTest(example=example[:12]):
                self.assertTrue(_lookalikes(example))

    def test_ordinary_code_is_not_reported(self):
        ordinary = (
            'PASSWORD_HINT = "At least 10 characters, with upper- and lower-case letters and a number."',
            'credentials.store("STRIPE_SECRET_KEY", STRIPE_TEST_KEY)',
            "token = secrets.token_urlsafe(32)",
            'PASSWORD = "-".join(("Correct", "Horse", "9"))',
            'for forbidden in ("secret", "password", "api_key", "sk_live", "sk_test", "whsec"):',
        )
        for line in ordinary:
            with self.subTest(line=line[:30]):
                self.assertEqual(_lookalikes(line), [])


if __name__ == "__main__":
    unittest.main()
