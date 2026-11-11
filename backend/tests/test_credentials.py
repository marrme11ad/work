"""API keys and passwords: stored outside the project, owner-only, and never shown."""

import logging
import os
import stat
import unittest
from pathlib import Path

from app.security import credentials
from tests.support import API_KEY, OTHER_API_KEY
from tests.support import STRIPE_LIVE_KEY as REAL_VALUE  # shaped like a real key, but made up


class SecretTest(unittest.TestCase):
    def test_a_secret_never_shows_its_value(self):
        secret = credentials.Secret(REAL_VALUE)
        for shown in (
            str(secret),
            repr(secret),
            f"{secret}",
            "%s" % secret,
            "{}".format(secret),
            repr([secret]),
            repr({"key": secret}),
        ):
            self.assertNotIn(REAL_VALUE, shown)
            self.assertNotIn(REAL_VALUE[-6:], shown)
        with self.assertLogs("test", level="INFO") as captured:
            logging.getLogger("test").info("Using key %s", secret)
        self.assertNotIn(REAL_VALUE, "".join(captured.output))
        self.assertEqual(secret.reveal(), REAL_VALUE)

    def test_an_unset_secret_is_false(self):
        self.assertFalse(credentials.Secret(""))
        self.assertTrue(credentials.Secret("x"))


class SecretsFileTest(unittest.TestCase):
    def setUp(self):
        self.path = credentials.secrets_file()
        self.path.unlink(missing_ok=True)
        credentials.forget()
        self.addCleanup(credentials.forget)
        self.addCleanup(lambda: self.path.unlink(missing_ok=True))

    def test_the_file_is_outside_the_project_folder(self):
        project = Path(__file__).resolve().parents[2]
        self.assertNotIn(project, self.path.resolve().parents)
        saved = os.environ.pop("SCM_SECRETS_FILE")
        try:
            self.assertNotIn(project, credentials.secrets_file().resolve().parents)
        finally:
            os.environ["SCM_SECRETS_FILE"] = saved

    @unittest.skipIf(os.name == "nt", "Windows has no owner/group/other permission bits")
    def test_stored_secrets_are_readable_by_the_owner_only(self):
        credentials.store("STRIPE_SECRET_KEY", REAL_VALUE)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertEqual(credentials.get("STRIPE_SECRET_KEY").reveal(), REAL_VALUE)
        self.assertEqual(credentials.source("STRIPE_SECRET_KEY"), "secrets file")

    @unittest.skipIf(os.name == "nt", "Windows has no owner/group/other permission bits")
    def test_a_file_other_users_can_read_is_refused(self):
        credentials.store("STRIPE_SECRET_KEY", REAL_VALUE)
        for mode in (0o644, 0o640, 0o604, 0o660):
            os.chmod(self.path, mode)
            credentials.forget()
            with self.subTest(mode=oct(mode)), self.assertRaises(credentials.InsecureSecretsFile):
                credentials.get("STRIPE_SECRET_KEY")

    def test_changes_are_picked_up_and_removal_works(self):
        credentials.store("ANTHROPIC_API_KEY", API_KEY)
        self.assertEqual(credentials.get("ANTHROPIC_API_KEY").reveal(), API_KEY)
        credentials.store("ANTHROPIC_API_KEY", OTHER_API_KEY)
        self.assertEqual(credentials.get("ANTHROPIC_API_KEY").reveal(), OTHER_API_KEY)
        self.assertTrue(credentials.remove("ANTHROPIC_API_KEY"))
        self.assertFalse(credentials.get("ANTHROPIC_API_KEY"))

    def test_only_known_names_and_sensible_values_are_accepted(self):
        with self.assertRaises(KeyError):
            credentials.store("SOMETHING_ELSE", "value")
        with self.assertRaises(KeyError):
            credentials.get("PATH")
        for bad in ("", "   ", "two words", "line\nbreak"):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                credentials.store("SMTP_PASSWORD", bad)

    def test_environment_variables_win_and_are_removed_after_reading(self):
        credentials.store("OPEN_METEO_API_KEY", "from-the-file-1234567890")
        os.environ["OPEN_METEO_API_KEY"] = "from-the-environment"
        key_file = self.path.with_name("mounted-secret")
        key_file.write_text("from-a-mounted-file\n")
        self.addCleanup(lambda: key_file.unlink(missing_ok=True))
        os.environ["SMTP_PASSWORD_FILE"] = str(key_file)
        credentials.forget()
        self.assertEqual(credentials.get("OPEN_METEO_API_KEY").reveal(), "from-the-environment")
        self.assertEqual(credentials.get("SMTP_PASSWORD").reveal(), "from-a-mounted-file")
        self.assertEqual(credentials.source("OPEN_METEO_API_KEY"), "environment")
        self.assertNotIn("OPEN_METEO_API_KEY", os.environ)
        self.assertNotIn("SMTP_PASSWORD_FILE", os.environ)


if __name__ == "__main__":
    unittest.main()
