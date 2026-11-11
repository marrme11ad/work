"""Protections every request passes through: forged-request checks, size limits, security headers,
attempt limits and sign-in rules. Each test talks to the real application through tests/support.py."""

import unittest
from unittest import mock

from tests.support import (
    OWN_PAGE,
    PASSWORD,
    WEAK_PASSWORD,
    WRONG_PASSWORD,
    call,
    emailed_token,
    fresh_state,
    sign_up,
)

LOGIN = "/api/auth/login"
WRONG = dict(email="nobody@example.com", password=WRONG_PASSWORD)


class ForgedRequestTest(unittest.TestCase):
    def setUp(self):
        fresh_state()

    def test_a_request_without_our_pages_header_is_refused(self):
        self.assertEqual(call("POST", LOGIN, json_body=WRONG).status, 403)
        self.assertEqual(call("DELETE", "/api/users/1").status, 403)

    def test_a_request_started_by_another_website_is_refused(self):
        for origin in (
            "https://evil.example",
            "http://localhost:8000.evil.example",
            "http://localhost.evil.example",
            "http://localhost@evil.example",
            "http://evil.example/localhost",
            "ftp://localhost",
            "null",
        ):
            with self.subTest(origin=origin):
                reply = call("POST", LOGIN, headers={**OWN_PAGE, "Origin": origin}, json_body=WRONG)
                self.assertEqual(reply.status, 403)

    def test_our_own_pages_get_through(self):
        for origin in ("http://localhost:8000", "http://testserver"):  # the configured address, and the Host header
            with self.subTest(origin=origin):
                reply = call("POST", LOGIN, headers={**OWN_PAGE, "Origin": origin}, json_body=WRONG)
                self.assertEqual(reply.status, 401)

    def test_the_local_live_reload_server_is_accepted_only_while_developing(self):
        from app.config import site
        from app.security import request_guards

        live_reload = {**OWN_PAGE, "Origin": "http://localhost:5173"}
        self.assertEqual(call("POST", LOGIN, headers=live_reload, json_body=WRONG).status, 401)

        in_production = {**site(), "public_url": "https://app.example.com"}
        with mock.patch.object(request_guards, "site", return_value=in_production):
            self.assertEqual(call("POST", LOGIN, headers=live_reload, json_body=WRONG).status, 403)
            ours = {**OWN_PAGE, "Origin": "https://app.example.com", "Host": "internal-proxy-name"}
            self.assertEqual(call("POST", LOGIN, headers=ours, json_body=WRONG).status, 401)
            lookalike = {**OWN_PAGE, "Origin": "https://app.example.com.evil.example"}
            self.assertEqual(call("POST", LOGIN, headers=lookalike, json_body=WRONG).status, 403)

    def test_reading_needs_no_header(self):
        self.assertEqual(call("GET", "/api/site").status, 200)


class RequestSizeTest(unittest.TestCase):
    def setUp(self):
        fresh_state()

    def test_a_large_body_is_refused_whether_or_not_its_length_is_declared(self):
        too_big = b"x" * (1024 * 1024 + 1)
        self.assertEqual(call("POST", LOGIN, headers=OWN_PAGE, body=too_big).status, 413)
        pieces = [b"x" * 300_000] * 4
        self.assertEqual(
            call("POST", LOGIN, headers={**OWN_PAGE, "content-type": "application/json"}, chunks=pieces).status, 413
        )

    def test_only_a_signed_in_admin_may_send_a_large_import(self):
        upload = b'{"files": [{"name": "sales.csv", "content_base64": "' + b"A" * (2 * 1024 * 1024) + b'"}]}'
        headers = {**OWN_PAGE, "content-type": "application/json"}
        self.assertEqual(call("POST", "/api/import", headers=headers, body=upload).status, 413)
        cookies = sign_up()
        reply = call("POST", "/api/import", headers=headers, body=upload, cookies=cookies)
        self.assertEqual(reply.status, 422)  # accepted for reading, then rejected as not a valid import


class SecurityHeaderTest(unittest.TestCase):
    def test_every_reply_carries_the_browser_protections(self):
        for path in ("/api/site", "/api/does-not-exist"):
            headers = call("GET", path).headers
            self.assertIn("default-src 'self'", headers["content-security-policy"])
            self.assertIn("object-src 'none'", headers["content-security-policy"])
            self.assertIn("frame-ancestors 'none'", headers["content-security-policy"])
            self.assertNotIn("unsafe-eval", headers["content-security-policy"])
            # Scripts run from our own site only: no other origin is ever allowed, not even for analytics
            self.assertIn("script-src 'self';", headers["content-security-policy"])
            self.assertEqual(headers["x-content-type-options"], "nosniff")
            self.assertEqual(headers["x-frame-options"], "DENY")
            self.assertEqual(headers["cache-control"], "no-store")

    def test_the_api_description_is_not_published(self):
        for path in ("/openapi.json", "/docs", "/redoc"):
            reply = call("GET", path)
            self.assertNotIn(b'"openapi"', reply.body)
            self.assertNotIn(b"swagger", reply.body.lower())

    def test_public_settings_contain_no_secret_and_no_server_detail(self):
        text = call("GET", "/api/site").body.decode().lower()
        for forbidden in ("secret", "password", "api_key", "sk_live", "sk_test", "whsec", "smtp", "/users/"):
            self.assertNotIn(forbidden, text)


class SignInTest(unittest.TestCase):
    def setUp(self):
        fresh_state()

    def test_sign_up_sign_in_and_session_cookie(self):
        cookies = sign_up("ada@example.com")
        self.assertEqual(call("GET", "/api/auth/me", cookies=cookies).json()["email"], "ada@example.com")
        reply = call("POST", LOGIN, headers=OWN_PAGE, json_body=dict(email=" ADA@example.com ", password=PASSWORD))
        self.assertEqual(reply.status, 200)
        cookie = reply.headers["set-cookie"].lower()
        self.assertIn("httponly", cookie)
        self.assertIn("samesite=lax", cookie)
        self.assertEqual(call("GET", "/api/auth/me").status, 401)

    def test_the_stored_password_is_a_salted_scrypt_hash(self):
        from app.accounts import users

        sign_up("grace@example.com")
        stored = users.one("SELECT password_hash FROM users WHERE email='grace@example.com'")["password_hash"]
        self.assertTrue(stored.startswith("scrypt$n=32768,r=8,p=3$"))
        self.assertNotIn(PASSWORD, stored)

    def test_password_guessing_is_limited_and_padding_the_email_does_not_help(self):
        sign_up("victim@example.com")
        statuses = [
            call(
                "POST",
                LOGIN,
                headers=OWN_PAGE,
                client=f"198.51.100.{i}",
                json_body=dict(email=" " * i + "Victim@Example.com", password=WRONG_PASSWORD),
            ).status
            for i in range(12)
        ]
        self.assertEqual(statuses[:10], [401] * 10)
        self.assertEqual(statuses[10:], [429, 429])

    def test_one_network_address_cannot_try_many_accounts(self):
        statuses = [
            call(
                "POST",
                LOGIN,
                headers=OWN_PAGE,
                client="198.51.100.77",
                json_body=dict(email=f"user{i}@example.com", password=WRONG_PASSWORD),
            ).status
            for i in range(32)
        ]
        self.assertEqual(statuses.count(401), 30)
        self.assertEqual(statuses[-1], 429)

    def test_sign_up_refuses_bad_input(self):
        good = dict(company="Test Company", name="Test Owner", email="new@example.com")
        for change in (
            dict(email="a,b@example.com"),
            dict(email="a@example.com\nBcc: b@example.com"),
            dict(company="Evil" + chr(0x202E) + "corp"),
            dict(name="x\x00y"),
            dict(company="x" * 500),
        ):
            with self.subTest(change=str(change)[:40]):
                reply = call("POST", "/api/auth/signup", headers=OWN_PAGE, json_body={**good, **change})
                self.assertEqual(reply.status, 422)

    def test_finishing_sign_up_needs_a_strong_password_and_both_agreements(self):
        call(
            "POST", "/api/auth/signup", headers=OWN_PAGE, json_body=dict(company="C", name="N", email="new@example.com")
        )
        token = emailed_token("new@example.com", "finish-signup")
        good = dict(token=token, password=PASSWORD, accept_terms=True, confirm_age=True)
        for change in (
            dict(password="short"),
            dict(password=WEAK_PASSWORD),
            dict(accept_terms=False),
            dict(confirm_age=False),
        ):
            with self.subTest(change=str(change)):
                reply = call("POST", "/api/auth/finish-signup", headers=OWN_PAGE, json_body={**good, **change})
                self.assertEqual(reply.status, 422)
        # A refused attempt does not use the link up
        self.assertEqual(call("POST", "/api/auth/finish-signup", headers=OWN_PAGE, json_body=good).status, 200)

    def test_sign_ups_from_one_address_are_limited(self):
        statuses = [
            call(
                "POST",
                "/api/auth/signup",
                headers=OWN_PAGE,
                client="198.51.100.5",
                json_body=dict(company="Test Company", name="Test Owner", email=f"flood{i}@example.com"),
            ).status
            for i in range(11)
        ]
        self.assertEqual(statuses, [200] * 10 + [429])


class AccessControlTest(unittest.TestCase):
    def setUp(self):
        fresh_state()

    def test_private_data_needs_a_session(self):
        for path in (
            "/api/dashboard",
            "/api/inventory",
            "/api/users",
            "/api/org/export",
            "/api/signals",
            "/api/billing",
        ):
            with self.subTest(path=path):
                self.assertEqual(call("GET", path).status, 401)

    def test_one_organization_cannot_touch_another_organizations_members(self):
        from app.accounts import users

        first, second = sign_up("first@example.com"), sign_up("second@example.com", company="Other Company")
        other_user = users.one("SELECT id FROM users WHERE email='second@example.com'")["id"]
        self.assertEqual(call("DELETE", f"/api/users/{other_user}", headers=OWN_PAGE, cookies=first).status, 404)
        self.assertEqual(
            call(
                "PATCH", f"/api/users/{other_user}", headers=OWN_PAGE, cookies=first, json_body={"role": "warehouse"}
            ).status,
            404,
        )
        self.assertEqual(len(call("GET", "/api/users", cookies=first).json()), 1)
        self.assertEqual(call("GET", "/api/auth/me", cookies=second).json()["org_name"], "Other Company")

    def test_absurd_identifiers_and_ranges_get_a_clean_refusal(self):
        cookies = sign_up()
        for path in (
            "/api/purchase-orders/99999999999999999999",
            "/api/forecast/0",
            "/api/forecast/1?history_days=999999999",
            "/api/forecast/1?location_id=-5",
            "/api/suppliers/abc",
        ):
            with self.subTest(path=path):
                self.assertEqual(call("GET", path, cookies=cookies).status, 422)
        self.assertEqual(call("GET", "/api/forecast/1?location_id=987654", cookies=cookies).status, 404)
        reply = call("POST", "/api/assistant", headers=OWN_PAGE, cookies=cookies, json_body={"message": "x" * 5000})
        self.assertEqual(reply.status, 422)

    def test_an_order_cannot_be_received_twice(self):
        cookies = sign_up()
        ordered = call("GET", "/api/purchase-orders?status=ordered", cookies=cookies).json()[0]["id"]
        first = call("POST", f"/api/purchase-orders/{ordered}/receive", headers=OWN_PAGE, cookies=cookies)
        second = call("POST", f"/api/purchase-orders/{ordered}/receive", headers=OWN_PAGE, cookies=cookies)
        self.assertEqual((first.status, second.status), (200, 409))

    def test_the_status_filter_cannot_carry_sql(self):
        cookies = sign_up()
        everything = call("GET", "/api/purchase-orders", cookies=cookies).json()
        injected = call("GET", "/api/purchase-orders?status=ordered') OR ('1'='1", cookies=cookies)
        self.assertEqual(injected.status, 200)
        self.assertEqual(injected.json(), [])
        self.assertGreater(len(everything), 0)
        signals = call("GET", "/api/signals?status=x' OR '1'='1", cookies=cookies)
        self.assertEqual(signals.status, 200)


if __name__ == "__main__":
    unittest.main()
