"""Password hashing and rules, and the checks on email addresses and names."""

import hashlib
import unittest

from app.accounts import passwords
from app.security import validation
from app.security.validation import InvalidInput


class PasswordTest(unittest.TestCase):
    def test_hash_and_verify(self):
        stored = passwords.hash_password("Correct-Horse-9")
        self.assertTrue(stored.startswith("scrypt$n=32768,r=8,p=3$"))
        self.assertNotIn("Correct-Horse-9", stored)
        self.assertTrue(passwords.verify("Correct-Horse-9", stored))
        self.assertFalse(passwords.verify("correct-horse-9", stored))
        self.assertFalse(passwords.needs_upgrade(stored))
        self.assertNotEqual(stored, passwords.hash_password("Correct-Horse-9"), "each hash has its own salt")

    def test_hashes_from_before_the_work_factor_was_raised_still_work_and_are_upgraded(self):
        salt = bytes(range(16))
        old = hashlib.scrypt(b"Correct-Horse-9", salt=salt, n=2**14, r=8, p=1, dklen=32)
        stored = f"scrypt${salt.hex()}${old.hex()}"
        self.assertTrue(passwords.verify("Correct-Horse-9", stored))
        self.assertFalse(passwords.verify("Wrong-Horse-9", stored))
        self.assertTrue(passwords.needs_upgrade(stored))

    def test_missing_or_damaged_hashes_never_match(self):
        for stored in (
            None,
            "",
            "plain-text",
            "scrypt$zz$zz",
            "scrypt$n=1,r=8$00$00",
            "md5$abc$def",
            "scrypt$n=99999999999,r=8,p=1$00$00",
        ):
            with self.subTest(stored=stored):
                self.assertFalse(passwords.verify("Correct-Horse-9", stored))
                self.assertFalse(passwords.needs_upgrade(stored))

    def test_rules(self):
        self.assertIsNone(passwords.problem("Correct-Horse-9"))
        for weak in ("Short-1a", "alllowercase123", "ALLUPPERCASE123", "NoDigitsHereAtAll", "A1b" * 100):
            with self.subTest(password=weak[:20]):
                self.assertIsNotNone(passwords.problem(weak))
        self.assertFalse(passwords.verify("A1b" * 100, passwords.hash_password("Correct-Horse-9")))

    def test_a_flood_of_hashing_is_refused_instead_of_holding_server_threads(self):
        import threading
        from unittest import mock

        from app.security.rate_limiting import TooManyAttempts

        all_busy = threading.BoundedSemaphore(1)
        all_busy.acquire()
        with (
            mock.patch.object(passwords, "_hashing_slots", all_busy),
            mock.patch.object(passwords, "MAX_WAIT_SECONDS", 0.05),
            self.assertRaises(TooManyAttempts),
        ):
            passwords.verify("Correct-Horse-9", None)


class EmailTest(unittest.TestCase):
    def test_ordinary_addresses_are_accepted_and_lower_cased(self):
        self.assertEqual(validation.email("  Ada.Lovelace+orders@Example.CO.uk "), "ada.lovelace+orders@example.co.uk")
        self.assertEqual(validation.email("o'brien@example.com"), "o'brien@example.com")

    def test_anything_that_could_name_two_recipients_or_add_a_header_is_refused(self):
        for bad in (
            "a,b@example.com",
            "a@example.com,b@example.com",
            "a@example.com\nBcc: b@example.com",
            "a@example.com\r\nSubject: hi",
            "<a@example.com>",
            '"a b"@example.com',
            "a b@example.com",
            "a@example",
            "a@@example.com",
            "a@.example.com",
            "a@example..com",
            "@example.com",
            "a@",
            "",
            "a" * 65 + "@example.com",
            "a@" + "b" * 250 + ".com",
        ):
            with self.subTest(address=bad[:40]), self.assertRaises(InvalidInput):
                validation.email(bad)


class NameTest(unittest.TestCase):
    def test_names_are_trimmed_to_one_line(self):
        self.assertEqual(validation.name('  OOO  "BNAL"\n'), 'OOO "BNAL"')
        self.assertEqual(validation.name("Smith\t&\r\nSons <Ltd>"), "Smith & Sons <Ltd>")

    def test_empty_long_and_disguised_names_are_refused(self):
        for bad in (
            "",
            "   ",
            "x" * 121,
            "null\x00byte",
            "bell\x07",
            "right-to-left " + chr(0x202E) + "override",
            "isolate" + chr(0x2066),
        ):
            with self.subTest(name=bad[:20]), self.assertRaises(InvalidInput):
                validation.name(bad)


if __name__ == "__main__":
    unittest.main()
