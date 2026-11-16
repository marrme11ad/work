"""Accounts and emailed links.

Nobody can find out who has an account, an email address must be proven before an account exists, a link
works once, and what is deleted is really gone. Each test talks to the real application through
tests/support.py; emails are saved to a throw-away folder instead of being sent.
"""

import contextlib
import io
import json
import sqlite3
import ssl
import threading
import unittest
import uuid
from datetime import timedelta
from email.message import EmailMessage
from unittest import mock
from urllib.parse import quote

from app import deferred
from app.accounts import privacy_cli, test_account, users
from app.config import site
from app.database import DATA_DIR, connect, org_db_path, org_files
from app.notifications import mailer
from app.security import credentials, log_safety, rate_limiting
from app.signals import monitor
from tests.support import (
    OTHER_PASSWORD,
    OWN_PAGE,
    PASSWORD,
    WRONG_PASSWORD,
    call,
    emailed_token,
    emails_to,
    fresh_state,
    made_up_token,
    settle,
    sign_up,
)


def post(path: str, body: dict, **options):
    return call("POST", path, headers=OWN_PAGE, json_body=body, **options)


def ask_to_sign_up(email: str, company: str = "Test Company"):
    return post("/api/auth/signup", dict(company=company, name="Test Owner", email=email))


def finish_sign_up(token: str):
    return post("/api/auth/finish-signup", dict(token=token, password=PASSWORD, accept_terms=True, confirm_age=True))


def add_member(admin_cookies: dict, email: str, role: str = "manager") -> dict:
    """Invite someone and accept the invitation. Returns the new member's session cookie."""
    invited = post("/api/users/invite", dict(email=email, role=role), cookies=admin_cookies)
    assert invited.status == 200, invited.body
    accepted = post(
        "/api/auth/accept-invite",
        dict(
            token=emailed_token(email, "invite"),
            name="New Member",
            password=PASSWORD,
            accept_terms=True,
            confirm_age=True,
        ),
    )
    assert accepted.status == 200, accepted.body
    return accepted.cookies


def user_row(email: str) -> dict:
    return users.one("SELECT * FROM users WHERE email=? AND status='active'", (email,))


class SignUpTest(unittest.TestCase):
    def setUp(self):
        fresh_state()

    def test_asking_to_sign_up_creates_nothing_anyone_can_sign_in_to(self):
        reply = ask_to_sign_up("ada@example.com")
        self.assertEqual((reply.status, reply.json(), reply.cookies), (200, {"ok": True}, {}))
        settle()
        self.assertFalse(users.has_account("ada@example.com"))
        self.assertEqual(post("/api/auth/login", dict(email="ada@example.com", password=PASSWORD)).status, 401)
        self.assertEqual(org_files(), [])  # no data is created for an address nobody has confirmed

    def test_the_answer_is_the_same_whether_or_not_the_address_has_an_account(self):
        sign_up("taken@example.com")
        for_taken, for_new = ask_to_sign_up("taken@example.com", "Impostor Inc"), ask_to_sign_up("new@example.com")
        self.assertEqual((for_taken.status, for_taken.body, for_taken.cookies), (for_new.status, for_new.body, {}))
        # Only the owner of the address learns it is registered, by email. Nothing about the account changed.
        self.assertIn("already have", emails_to("taken@example.com")[0]["subject"])
        self.assertEqual(len(users.many("SELECT id FROM users WHERE email='taken@example.com'")), 1)
        self.assertEqual(users.many("SELECT id FROM organizations WHERE name='Impostor Inc'"), [])

    def test_only_the_person_who_receives_the_link_can_finish_and_only_once(self):
        ask_to_sign_up("ada@example.com")
        token = emailed_token("ada@example.com", "finish-signup")
        self.assertEqual(finish_sign_up("x" * len(token)).status, 400)
        self.assertEqual(post("/api/auth/signup-info", dict(token=token)).json()["email"], "ada@example.com")
        finished = finish_sign_up(token)
        self.assertEqual(finished.status, 200)
        self.assertEqual(call("GET", "/api/auth/me", cookies=finished.cookies).json()["role"], "admin")
        self.assertEqual(finish_sign_up(token).status, 400)

    def test_asking_again_replaces_the_earlier_details_and_cancels_the_earlier_link(self):
        ask_to_sign_up("ada@example.com", "Typed By A Stranger")
        first = emailed_token("ada@example.com", "finish-signup")
        ask_to_sign_up("ada@example.com", "Ada's Company")
        second = emailed_token("ada@example.com", "finish-signup")
        self.assertNotEqual(first, second)
        self.assertEqual(finish_sign_up(first).status, 400)
        self.assertEqual(post("/api/auth/signup-info", dict(token=second)).json()["company"], "Ada's Company")
        self.assertEqual(len(users.many("SELECT id FROM organizations")), 1)

    def test_a_sign_up_that_is_never_finished_is_forgotten(self):
        ask_to_sign_up("ada@example.com")
        settle()
        long_ago = users.iso(users.now() - timedelta(days=3))
        with users.conn() as c:
            c.execute("UPDATE organizations SET created_at=?", (long_ago,))
        users.purge_expired()
        self.assertEqual(users.many("SELECT id FROM organizations") + users.many("SELECT id FROM users"), [])

    def test_a_finished_account_is_not_touched_by_the_clean_up(self):
        sign_up("ada@example.com")
        with users.conn() as c:
            c.execute("UPDATE organizations SET created_at=?", (users.iso(users.now() - timedelta(days=30)),))
        users.purge_expired()
        self.assertTrue(users.has_account("ada@example.com"))
        self.assertEqual(len(org_files()), 1)


class PasswordResetTest(unittest.TestCase):
    def setUp(self):
        fresh_state()

    def test_the_answer_is_the_same_for_known_and_unknown_addresses(self):
        sign_up("ada@example.com")
        known = post("/api/auth/forgot", dict(email="ada@example.com"))
        unknown = post("/api/auth/forgot", dict(email="nobody@example.com"))
        self.assertEqual((known.status, known.body), (unknown.status, unknown.body))
        self.assertEqual(emails_to("nobody@example.com"), [])

    def test_only_the_newest_link_works_once_and_every_device_is_signed_out(self):
        cookies = sign_up("ada@example.com")
        post("/api/auth/forgot", dict(email="ada@example.com"))
        older = emailed_token("ada@example.com", "reset")
        post("/api/auth/forgot", dict(email="ada@example.com"))
        newest = emailed_token("ada@example.com", "reset")
        self.assertEqual(post("/api/auth/reset", dict(token=older, password=OTHER_PASSWORD)).status, 400)
        self.assertEqual(post("/api/auth/reset", dict(token=newest, password=OTHER_PASSWORD)).status, 200)
        self.assertEqual(post("/api/auth/reset", dict(token=newest, password=OTHER_PASSWORD)).status, 400)
        self.assertEqual(call("GET", "/api/auth/me", cookies=cookies).status, 401)
        self.assertEqual(post("/api/auth/login", dict(email="ada@example.com", password=PASSWORD)).status, 401)
        self.assertEqual(post("/api/auth/login", dict(email="ada@example.com", password=OTHER_PASSWORD)).status, 200)
        self.assertIn("password was changed", emails_to("ada@example.com")[0]["subject"])


class InvitationTest(unittest.TestCase):
    def setUp(self):
        fresh_state()

    def test_inviting_never_shows_that_an_address_has_an_account_elsewhere(self):
        first = sign_up("first@example.com")
        second = sign_up("second@example.com", company="Other Company")
        self.assertEqual(
            post("/api/users/invite", dict(email="second@example.com", role="manager"), cookies=first).status, 200
        )
        team = call("GET", "/api/users", cookies=first).json()
        self.assertEqual([(member["email"], member["status"]) for member in team][1], ("second@example.com", "invited"))
        # Only the person holding the emailed link learns why it cannot be accepted
        token = emailed_token("second@example.com", "invite")
        self.assertTrue(post("/api/auth/invitation", dict(token=token)).json()["already_has_account"])
        accepting = post(
            "/api/auth/accept-invite",
            dict(token=token, name="Second", password=OTHER_PASSWORD, accept_terms=True, confirm_age=True),
        )
        self.assertEqual(accepting.status, 409)
        # Their own account is exactly as it was
        self.assertEqual(call("GET", "/api/auth/me", cookies=second).json()["org_name"], "Other Company")
        self.assertEqual(post("/api/auth/login", dict(email="second@example.com", password=PASSWORD)).status, 200)

    def test_a_team_only_learns_about_its_own_members(self):
        admin = sign_up("first@example.com")
        self.assertEqual(
            post("/api/users/invite", dict(email="new@example.com", role="manager"), cookies=admin).status, 200
        )
        self.assertEqual(
            post("/api/users/invite", dict(email="new@example.com", role="manager"), cookies=admin).status, 409
        )

    def test_an_invitation_works_once_and_sending_it_again_cancels_the_earlier_link(self):
        admin = sign_up("first@example.com")
        post("/api/users/invite", dict(email="new@example.com", role="employee"), cookies=admin)
        earlier = emailed_token("new@example.com", "invite")
        invitee = users.one("SELECT id FROM users WHERE email='new@example.com'")["id"]
        self.assertEqual(post(f"/api/users/{invitee}/resend", {}, cookies=admin).status, 200)
        newest = emailed_token("new@example.com", "invite")
        accept = dict(name="New Member", password=PASSWORD, accept_terms=True, confirm_age=True)
        self.assertEqual(post("/api/auth/accept-invite", dict(token=earlier, **accept)).status, 400)
        accepted = post("/api/auth/accept-invite", dict(token=newest, **accept))
        self.assertEqual(accepted.status, 200)
        self.assertEqual(call("GET", "/api/auth/me", cookies=accepted.cookies).json()["role"], "employee")
        self.assertEqual(post("/api/auth/accept-invite", dict(token=newest, **accept)).status, 400)

    def test_tokens_are_never_part_of_an_address(self):
        token = "A" * 43
        for method, path in (
            ("GET", f"/api/auth/invite/{token}"),
            ("POST", f"/api/privacy/verify/{token}"),
            ("GET", f"/api/email/unsubscribe/{token}"),
            ("POST", f"/api/email/unsubscribe/{token}"),
            ("POST", f"/api/email/resubscribe/{token}"),
        ):
            with self.subTest(path=path):
                self.assertEqual(call(method, path, headers=OWN_PAGE).status, 404)


class OneTimeLinkTest(unittest.TestCase):
    def setUp(self):
        fresh_state()

    def test_a_link_used_from_many_places_at_the_same_moment_works_once(self):
        sign_up("ada@example.com")
        token = users.create_token("reset", user_id=user_row("ada@example.com")["id"])
        results = []
        start = threading.Barrier(8)

        def use():
            start.wait()
            results.append(users.use_token(token, "reset"))

        threads = [threading.Thread(target=use) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(len([result for result in results if result]), 1)

    def test_one_address_cannot_become_two_accounts_however_the_requests_arrive(self):
        ask_to_sign_up("ada@example.com")
        signup_token = emailed_token("ada@example.com", "finish-signup")
        admin = sign_up("first@example.com")
        accepted = add_member(admin, "ada@example.com")  # Ada joins a team first...
        self.assertEqual(finish_sign_up(signup_token).status, 409)  # ...so her own sign-up can no longer finish
        self.assertEqual(len(users.many("SELECT id FROM users WHERE email='ada@example.com' AND status='active'")), 1)
        self.assertEqual(call("GET", "/api/auth/me", cookies=accepted).status, 200)


class TeamRulesTest(unittest.TestCase):
    def setUp(self):
        fresh_state()

    def test_an_organization_always_keeps_an_admin(self):
        admin = sign_up("first@example.com")
        own_id = user_row("first@example.com")["id"]
        demote = call("PATCH", f"/api/users/{own_id}", headers=OWN_PAGE, cookies=admin, json_body={"role": "manager"})
        self.assertEqual(demote.status, 409)
        self.assertEqual(post("/api/account/delete", dict(password=PASSWORD), cookies=admin).status, 409)
        add_member(admin, "buyer@example.com")
        self.assertEqual(post("/api/account/delete", dict(password=PASSWORD), cookies=admin).status, 409)
        self.assertEqual(user_row("first@example.com")["role"], "admin")

    def test_billing_and_team_pages_are_for_admins_and_managers_only(self):
        admin = sign_up("first@example.com")
        buyer = add_member(admin, "employee@example.com", "employee")
        for path in ("/api/billing", "/api/users", "/api/org/export"):
            with self.subTest(path=path):
                self.assertEqual(call("GET", path, cookies=buyer).status, 403)
        self.assertEqual(
            post("/api/billing/subscribe", dict(plan="starter", interval="monthly"), cookies=buyer).status, 403
        )

    def test_a_plan_cannot_be_started_without_paying_on_a_real_site(self):
        admin = sign_up("first@example.com")
        plan = dict(plan=site()["billing"]["plans"][0]["id"], interval="monthly")
        with mock.patch("app.api.settings.is_local_development", return_value=False):
            self.assertEqual(post("/api/billing/subscribe", plan, cookies=admin).status, 409)
        self.assertEqual(users.one("SELECT subscription_status FROM organizations")["subscription_status"], "none")


class TestAccountTest(unittest.TestCase):
    """The shared test account (accounts/test_account.py): off by default, one account for everyone."""

    def setUp(self):
        fresh_state()

    def test_it_is_off_unless_switched_on(self):
        self.assertFalse(call("GET", "/api/site").json()["test_account_enabled"])
        self.assertEqual(post("/api/auth/test-account", {}).status, 404)
        typed = post("/api/auth/login", dict(email=test_account.LOGIN, password=test_account.PASSWORD))
        self.assertEqual(typed.status, 401)
        self.assertIsNone(user_row(test_account.LOGIN))

    def test_the_button_and_the_typed_login_open_the_same_full_account(self):
        with mock.patch.object(test_account, "ENABLED", True):
            self.assertTrue(call("GET", "/api/site").json()["test_account_enabled"])
            pressed = post("/api/auth/test-account", {})
            self.assertEqual(pressed.status, 200, pressed.body)
            me = call("GET", "/api/auth/me", cookies=pressed.cookies).json()
            self.assertEqual(me["email"], test_account.LOGIN)
            self.assertFalse(me["is_demo"])  # a full account, not the demo
            products = call("GET", "/api/products", headers=OWN_PAGE, cookies=pressed.cookies)
            self.assertEqual(products.status, 200, products.body)
            self.assertTrue(products.json())  # starts with sample data

            typed = post("/api/auth/login", dict(email=" Test ", password=test_account.PASSWORD))
            self.assertEqual(typed.status, 200, typed.body)
            self.assertEqual(call("GET", "/api/auth/me", cookies=typed.cookies).json()["id"], me["id"])
            self.assertEqual(users.one("SELECT COUNT(*) AS n FROM users WHERE email=?", (test_account.LOGIN,))["n"], 1)
            wrong = post("/api/auth/login", dict(email=test_account.LOGIN, password=WRONG_PASSWORD))
            self.assertEqual(wrong.status, 401)

    def test_a_deleted_test_account_is_made_again(self):
        with mock.patch.object(test_account, "ENABLED", True):
            first = test_account.ensure()
            with users.conn() as c:
                c.execute("DELETE FROM organizations")
            self.assertNotEqual(test_account.ensure(), first)


class PublicFormsTest(unittest.TestCase):
    def setUp(self):
        fresh_state()

    def test_a_consent_record_is_kept_only_if_it_matches_the_visitors_own_cookie(self):
        version = site()["legal_versions"]["cookies"]
        consent_id = str(uuid.uuid4())  # what the browser makes up for a visitor
        record = dict(consent_id=consent_id, analytics=True, version=version)

        def cookie(**changes) -> dict:
            saved = {"id": consent_id, "analytics": True, "v": version, "ts": "2026-11-11T10:00:00Z", **changes}
            return {"scm_consent": quote(json.dumps(saved))}

        self.assertEqual(post("/api/consent/cookies", record).status, 400)  # no cookie at all
        self.assertEqual(post("/api/consent/cookies", record, cookies=cookie(analytics=False)).status, 400)
        self.assertEqual(post("/api/consent/cookies", record, cookies=cookie(id="someone-elses-id")).status, 400)
        self.assertEqual(post("/api/consent/cookies", record, cookies={"scm_consent": "not-json"}).status, 400)
        outdated = dict(record, version="2020-01-01")
        self.assertEqual(post("/api/consent/cookies", outdated, cookies=cookie(v="2020-01-01")).status, 400)
        self.assertEqual(users.many("SELECT id FROM consents"), [])
        self.assertEqual(post("/api/consent/cookies", record, cookies=cookie()).status, 200)
        self.assertEqual(len(users.many("SELECT id FROM consents WHERE subject=?", (consent_id,))), 1)

    def test_unsubscribing_takes_the_token_in_the_body(self):
        sign_up("ada@example.com")
        token = user_row("ada@example.com")["unsubscribe_token"]
        shown = post("/api/email/preferences", dict(token=token)).json()
        self.assertTrue(shown["subscribed"])
        self.assertNotIn("ada@", shown["email"])  # most of the address is hidden
        self.assertEqual(post("/api/email/unsubscribe", dict(token=token)).status, 200)
        self.assertEqual(user_row("ada@example.com")["email_alerts"], 0)
        self.assertEqual(post("/api/email/resubscribe", dict(token=token)).status, 200)
        self.assertEqual(user_row("ada@example.com")["email_alerts"], 1)
        self.assertEqual(post("/api/email/unsubscribe", dict(token="B" * 32)).status, 404)

    def test_the_mail_programs_unsubscribe_button_must_send_the_standard_request(self):
        sign_up("ada@example.com")
        path = f"/api/email/one-click/{user_row('ada@example.com')['unsubscribe_token']}"
        self.assertEqual(call("POST", path).status, 400)
        self.assertEqual(user_row("ada@example.com")["email_alerts"], 1)
        form = {"content-type": "application/x-www-form-urlencoded"}
        self.assertEqual(call("POST", path, headers=form, body=b"List-Unsubscribe=One-Click").status, 200)
        self.assertEqual(user_row("ada@example.com")["email_alerts"], 0)

    def test_a_privacy_request_is_confirmed_once_with_the_token_in_the_body(self):
        asked = post("/api/privacy/requests", dict(email="visitor@example.com", kind="deletion", details="Please."))
        self.assertEqual(asked.status, 200)
        token = emailed_token("visitor@example.com", "privacy-request/verify")
        self.assertEqual(post("/api/privacy/verify", dict(token=token)).status, 200)
        self.assertEqual(post("/api/privacy/verify", dict(token=token)).status, 400)
        self.assertEqual(users.one("SELECT status FROM privacy_requests")["status"], "verified")

    def test_links_from_emails_cannot_be_guessed_in_bulk(self):
        with mock.patch.object(rate_limiting, "emailed_links_per_address", rate_limiting.RateLimiter(3, 60)):
            statuses = [post("/api/auth/reset", dict(token="C" * 43, password=PASSWORD)).status for _ in range(4)]
        self.assertEqual(statuses, [400, 400, 400, 429])


class RequestCeilingTest(unittest.TestCase):
    def setUp(self):
        fresh_state()

    def test_one_signed_in_person_cannot_flood_the_api(self):
        cookies = sign_up("ada@example.com")
        with mock.patch.object(rate_limiting, "api_calls_per_user", rate_limiting.RateLimiter(5, 60)):
            statuses = [call("GET", "/api/auth/me", cookies=cookies).status for _ in range(6)]
        self.assertEqual(statuses, [200] * 5 + [429])

    def test_made_up_session_cookies_are_limited(self):
        with mock.patch.object(rate_limiting, "unknown_sessions_per_address", rate_limiting.RateLimiter(3, 60)):
            statuses = [call("GET", "/api/auth/me", cookies={"scm_session": f"guess-{i}"}).status for i in range(4)]
        self.assertEqual(statuses, [401, 401, 401, 429])
        self.assertEqual(call("GET", "/api/auth/me").status, 401)  # a visitor with no cookie is never limited here

    def test_a_full_worker_refuses_more_work_instead_of_piling_it_up(self):
        worker = deferred.Worker("test", threads=1, max_waiting=2)
        started, release = threading.Event(), threading.Event()
        self.assertTrue(worker.run_soon(lambda: (started.set(), release.wait(5))))
        started.wait(5)
        with self.assertLogs("deferred"):
            self.assertEqual([worker.run_soon(release.wait, 5) for _ in range(3)], [True, True, False])
        release.set()
        worker.wait_until_idle()

    def test_one_organization_has_one_signal_check_running_or_waiting(self):
        self.addCleanup(monitor._waiting.clear)
        with mock.patch.object(monitor._on_demand, "run_soon", return_value=True) as queued:
            self.assertTrue(monitor.run_in_background(4242))
            self.assertTrue(monitor.run_in_background(4242))
        self.assertEqual(queued.call_count, 1)
        self.assertTrue(monitor.is_running(4242))
        with mock.patch.object(monitor._on_demand, "run_soon", return_value=False):
            self.assertFalse(monitor.run_in_background(4343))  # the waiting list is full
        self.assertFalse(monitor.is_running(4343))


class LogSafetyTest(unittest.TestCase):
    def test_a_token_in_an_address_is_masked_before_the_access_log_is_written(self):
        token = made_up_token()
        self.assertEqual(log_safety.hide_tokens(f"/api/email/one-click/{token}"), "/api/email/one-click/[hidden]")
        self.assertEqual(log_safety.hide_tokens("/api/users/12/resend"), "/api/users/12/resend")
        import logging

        record = logging.LogRecord(
            "uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
            ("203.0.113.10:50000", "POST", f"/api/email/one-click/{token}", "1.1", 200), None,
        )  # fmt: skip
        self.assertTrue(log_safety.HideTokensInAccessLog().filter(record))
        self.assertNotIn(token, record.getMessage())
        self.assertIn("203.0.113.10:50000", record.getMessage())

    def test_text_from_outside_cannot_fake_log_lines_or_send_control_codes(self):
        hostile = (
            "Warehouse 1\nINFO: all is well" + chr(27) + "[2J" + chr(0x2028) + "second" + chr(0x202E) + "line\r\x00"
        )
        cleaned = log_safety.clean(hostile)
        self.assertEqual(cleaned, "Warehouse 1 INFO: all is well [2J second line")
        self.assertEqual(len(log_safety.clean("x" * 5000)), log_safety.MAX_LOGGED_LENGTH + 3)


class OperatorToolTest(unittest.TestCase):
    def setUp(self):
        fresh_state()

    def run_tool(self, command, *arguments, **options) -> str:
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            command(*arguments, **options)
        return printed.getvalue()

    def test_nothing_is_deleted_until_the_address_is_typed_again(self):
        sign_up("ada@example.com")
        shown = self.run_tool(privacy_cli.delete_user, "ada@example.com", ask=lambda prompt: "yes")
        self.assertIn("ALL its data", shown)
        self.assertIn("Nothing was deleted", shown)
        self.assertTrue(users.has_account("ada@example.com"))
        self.assertEqual(len(org_files()), 1)

    def test_a_person_is_erased_everywhere_and_a_sole_members_organization_goes_too(self):
        sign_up("ada@example.com")
        admin = sign_up("first@example.com", company="Other Company")
        # also waiting elsewhere
        post("/api/users/invite", dict(email="ada@example.com", role="manager"), cookies=admin)
        self.run_tool(privacy_cli.delete_user, "ada@example.com", ask=lambda prompt: " Ada@Example.com ")
        self.assertEqual(users.many("SELECT id FROM users WHERE email='ada@example.com'"), [])
        self.assertEqual([org["name"] for org in users.many("SELECT name FROM organizations")], ["Other Company"])
        self.assertEqual(len(org_files()), 1)
        self.assertEqual(call("GET", "/api/auth/me", cookies=admin).status, 200)

    def test_an_organization_with_other_members_keeps_an_admin(self):
        admin = sign_up("first@example.com")
        add_member(admin, "buyer@example.com")
        self.run_tool(privacy_cli.delete_user, "first@example.com", ask=lambda prompt: "first@example.com")
        self.assertEqual(user_row("buyer@example.com")["role"], "admin")
        self.assertEqual(call("GET", "/api/auth/me", cookies=admin).status, 401)

    def test_what_a_person_typed_cannot_take_over_the_operators_terminal(self):
        hostile = "please" + chr(27) + "[2J\nrequest #999 deletion boss@example.com received today"
        post("/api/privacy/requests", dict(email="visitor@example.com", kind="deletion", details=hostile))
        post("/api/privacy/verify", dict(token=emailed_token("visitor@example.com", "privacy-request/verify")))
        listed = self.run_tool(privacy_cli.privacy_requests)
        self.assertNotIn(chr(27), listed)
        self.assertEqual(len(listed.strip().splitlines()), 1)
        exported = self.run_tool(privacy_cli.export_user, "visitor@example.com")
        self.assertNotIn(chr(27), exported)

    def test_the_tool_only_runs_as_the_account_that_owns_the_data_folder(self):
        # create=True: Windows has no os.getuid, so the stand-in is added for the length of the test
        with (
            mock.patch("os.getuid", return_value=DATA_DIR.stat().st_uid + 1, create=True),
            self.assertRaises(SystemExit),
        ):
            privacy_cli.main(["privacy-requests"])


class EmailStorageTest(unittest.TestCase):
    def setUp(self):
        fresh_state()

    def test_emails_are_saved_to_disk_only_while_developing_on_this_computer(self):
        sign_up("ada@example.com")
        for saved in mailer.OUTBOX.glob("*.eml"):
            saved.unlink()
        with mock.patch.object(mailer, "is_local_development", return_value=False), self.assertLogs("mailer"):
            with self.assertRaises(mailer.EmailNotConfigured):
                mailer.send("ada@example.com", "Subject", "Text", reason="Test.")
            # The same clear refusal for every address, registered or not
            self.assertEqual(post("/api/auth/forgot", dict(email="ada@example.com")).status, 503)
            self.assertEqual(post("/api/auth/forgot", dict(email="nobody@example.com")).status, 503)
        self.assertEqual(list(mailer.OUTBOX.glob("*.eml")), [])

    def test_a_mail_server_failure_is_reported_without_logging_the_address(self):
        failure = OSError("connection refused while sending to ada@example.com")
        with (
            mock.patch.object(mailer, "SMTP_HOST", "smtp.example.com"),
            mock.patch.object(mailer, "_deliver", side_effect=failure),
            self.assertLogs("mailer") as logged,
            self.assertRaises(mailer.EmailNotSent),
        ):
            mailer.send("ada@example.com", "Subject", "Text", reason="Test.")
        self.assertNotIn("ada@example.com", "".join(logged.output))

    def test_the_password_and_the_email_only_travel_encrypted_to_a_verified_mail_server(self):
        # Port 465 is encrypted from the first byte. Other ports start in the clear, so STARTTLS has to come first.
        cases = {
            587: ("SMTP", ["starttls", "login", "send_message"]),
            mailer.IMPLICIT_TLS_PORT: ("SMTP_SSL", ["login", "send_message"]),
        }
        for port, (used, steps) in cases.items():
            with (
                self.subTest(port=port),
                mock.patch.object(mailer, "SMTP_PORT", port),
                mock.patch.object(mailer, "SMTP_USER", "mailer@example.com"),
                mock.patch.object(mailer.credentials, "get", return_value=credentials.Secret("smtp-password")),
                mock.patch.multiple(mailer.smtplib, SMTP=mock.DEFAULT, SMTP_SSL=mock.DEFAULT) as servers,
            ):
                for server in servers.values():
                    server.return_value.__enter__.return_value = server.return_value  # as in smtplib
                mailer._deliver(EmailMessage())
                connection = servers[used].return_value
                self.assertEqual([name for name, server in servers.items() if server.called], [used])
                self.assertEqual([name for name, *_ in connection.mock_calls if not name.startswith("__")], steps)
                encrypts = connection.starttls if port != mailer.IMPLICIT_TLS_PORT else servers[used]
                tls = encrypts.call_args.kwargs["context"]
                self.assertEqual((tls.verify_mode, tls.check_hostname), (ssl.CERT_REQUIRED, True))


# One fixed statement per table, like everywhere else in the project: no SQL text is assembled
STILL_EMPTY_AFTER_RELOAD = {
    "signal_runs": "SELECT COUNT(*) FROM signal_runs",
    "signals": "SELECT COUNT(*) FROM signals",
    "adjustments": "SELECT COUNT(*) FROM adjustments",
    "location_places": "SELECT COUNT(*) FROM location_places",
}


class DeletionTest(unittest.TestCase):
    def setUp(self):
        fresh_state()

    def test_reloading_the_sample_data_leaves_nothing_of_the_old_data_behind(self):
        cookies = sign_up("ada@example.com")
        path = org_db_path(user_row("ada@example.com")["org_id"])
        c = connect(path)
        c.execute("INSERT INTO signal_runs (started_at) VALUES ('2026-01-01T00:00:00')")
        c.execute("UPDATE products SET name='Left over from before'")
        c.commit()
        c.close()
        self.assertEqual(post("/api/import/sample", {}, cookies=cookies).status, 200)
        c = connect(path)
        try:
            for table, count_rows in STILL_EMPTY_AFTER_RELOAD.items():
                with self.subTest(table=table):
                    self.assertEqual(c.execute(count_rows).fetchone()[0], 0)
            self.assertEqual(
                c.execute("SELECT COUNT(*) FROM products WHERE name='Left over from before'").fetchone()[0], 0
            )
        finally:
            c.close()

    def test_deleting_an_organization_removes_every_file_it_had(self):
        cookies = sign_up("ada@example.com", company="Ada's Company")
        database = org_db_path(user_row("ada@example.com")["org_id"])
        for leftover in (f"{database}-wal", f"{database}-journal", str(database.with_suffix(".importing"))):
            with open(leftover, "wb") as file:
                file.write(b"private")
        refused = post("/api/org/delete", dict(password=WRONG_PASSWORD, confirm_name="Ada's Company"), cookies=cookies)
        self.assertEqual(refused.status, 403)
        self.assertEqual(len(org_files()), 4)
        deleted = post("/api/org/delete", dict(password=PASSWORD, confirm_name="Ada's Company"), cookies=cookies)
        self.assertEqual(deleted.status, 200)
        self.assertEqual(org_files(), [])
        self.assertEqual(call("GET", "/api/auth/me", cookies=cookies).status, 401)

    def test_a_file_that_belongs_to_no_organization_is_swept_up(self):
        sign_up("ada@example.com")
        orphan = org_db_path(987654)
        orphan.write_bytes(b"left behind by a request that was still running")
        self.assertEqual(users.delete_leftover_org_files(), 1)
        self.assertFalse(orphan.exists())
        self.assertEqual(len(org_files()), 1)  # the living organization's data is untouched

    def test_a_signal_check_does_not_bring_a_deleted_organizations_file_back(self):
        self.assertEqual(monitor.run_for_org(987654), {"skipped": True})
        self.assertEqual(org_files(), [])


OLD_USERS_TABLE = """
PRAGMA foreign_keys = OFF;
BEGIN;
CREATE TABLE users_as_before (
    id INTEGER PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name TEXT NOT NULL DEFAULT '',
    password_hash TEXT,
    role TEXT NOT NULL CHECK (role IN ('admin', 'buyer', 'warehouse')),
    status TEXT NOT NULL CHECK (status IN ('active', 'invited')),
    created_at TEXT NOT NULL,
    email_alerts INTEGER NOT NULL DEFAULT 1,
    unsubscribe_token TEXT NOT NULL UNIQUE,
    last_digest_date TEXT
);
INSERT INTO users_as_before SELECT * FROM users;
DROP TABLE users;
ALTER TABLE users_as_before RENAME TO users;
COMMIT;
"""


class UpgradeTest(unittest.TestCase):
    def setUp(self):
        fresh_state()
        self.addCleanup(users.init)

    def test_an_older_database_is_upgraded_without_losing_accounts_sessions_or_links(self):
        first = sign_up("first@example.com")
        second = sign_up("second@example.com", company="Other Company")
        reset_token = users.create_token("reset", user_id=user_row("first@example.com")["id"])
        before = users.many("SELECT * FROM users ORDER BY id")
        old = sqlite3.connect(users.CENTRAL_DB, isolation_level=None)
        old.executescript(OLD_USERS_TABLE)
        old.close()
        with self.assertRaises(sqlite3.IntegrityError):  # the old table: an address only once, anywhere
            users.create_user(user_row("second@example.com")["org_id"], "first@example.com", "buyer")

        with self.assertLogs("accounts"):
            users.init()

        self.assertEqual(users.many("SELECT * FROM users ORDER BY id"), before)
        self.assertEqual(call("GET", "/api/auth/me", cookies=first).json()["email"], "first@example.com")
        self.assertEqual(call("GET", "/api/auth/me", cookies=second).json()["email"], "second@example.com")
        self.assertIsNotNone(users.peek_token(reset_token, "reset"))
        # Now an address can wait as an invitation in another team, but still be active only once
        users.create_user(user_row("second@example.com")["org_id"], "first@example.com", "manager")
        with self.assertRaises(sqlite3.IntegrityError), users.conn() as c:
            c.execute("UPDATE users SET status='active' WHERE email='first@example.com'")
        newest = users.create_user(user_row("first@example.com")["org_id"], "third@example.com", "manager")
        with users.conn() as c:
            c.execute("DELETE FROM users WHERE id=?", (newest,))
        again = users.create_user(user_row("first@example.com")["org_id"], "fourth@example.com", "manager")
        self.assertGreater(again, newest)  # the ID of a deleted user is never given to someone else
        users.init()  # running it again changes nothing
        self.assertEqual(len(users.many("SELECT id FROM users")), 4)


if __name__ == "__main__":
    unittest.main()
