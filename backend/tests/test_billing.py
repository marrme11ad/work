"""Stripe billing: requests go only to Stripe, IDs can't redirect them, and webhooks must be signed."""

import hashlib
import hmac
import json
import threading
import time
import unittest
from unittest import mock

from app.accounts import billing, users
from app.accounts.billing import BillingError
from app.security import credentials, outbound_http
from tests.support import fresh_state

WEBHOOK_SECRET = "whsec_test_0123456789abcdef"
# Not a real key. It is put together from pieces so that tools which look for leaked keys
# do not mistake this made-up value for one.
MADE_UP_LIVE_KEY = "sk_" + "live_" + "x" * 24


def _signed(payload: bytes, secret: str = WEBHOOK_SECRET, timestamp: int | None = None) -> str:
    timestamp = timestamp or int(time.time())
    signature = hmac.new(secret.encode(), f"{timestamp}.".encode() + payload, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={signature}"


class StripeTestCase(unittest.TestCase):
    def setUp(self):
        fresh_state()
        credentials.forget()
        credentials.store("STRIPE_SECRET_KEY", "sk_test_0123456789abcdefghij")
        credentials.store("STRIPE_WEBHOOK_SECRET", WEBHOOK_SECRET)
        self.addCleanup(credentials.forget)
        self.addCleanup(lambda: credentials.secrets_file().unlink(missing_ok=True))


class RequestTest(StripeTestCase):
    def test_every_request_goes_to_stripe_with_the_key_in_a_header_only(self):
        reply = outbound_http.Response(200, b'{"id": "sub_1Abc23", "object": "subscription"}')
        with mock.patch.object(outbound_http, "request", return_value=reply) as send:
            billing._request("GET", ("subscriptions", "sub_1Abc23"), {"expand": ["customer"]})
        method, host, path = send.call_args.args
        self.assertEqual((method, host, path), ("GET", "api.stripe.com", ("v1", "subscriptions", "sub_1Abc23")))
        self.assertEqual(send.call_args.kwargs["headers"]["Authorization"], "Bearer sk_test_0123456789abcdefghij")
        self.assertNotIn("sk_test", json.dumps([send.call_args.kwargs["query"], path]))

    def test_ids_that_could_change_the_request_path_are_refused(self):
        for bad in (
            "../customers/cus_123",
            "sub_123/../../v1/refunds",
            "sub_123?expand[]=x",
            "sub_123#x",
            "sub 123",
            "",
            None,
            42,
            "https://evil.example/",
            "sub_" + "a" * 300,
            "SUB_123abc",
            "sub_",
        ):
            with self.subTest(value=str(bad)[:30]), self.assertRaises(BillingError):
                billing._stripe_id(bad)
        for good in ("sub_1NpQ2eLkdIwHu7ix", "price_1Abc23DEf", "cus_Abc12345"):
            self.assertEqual(billing._stripe_id(good), good)

    def test_a_webhook_cannot_make_the_server_call_another_path(self):
        event = dict(
            id="evt_1",
            type="checkout.session.completed",
            data=dict(
                object=dict(
                    mode="subscription",
                    client_reference_id="1",
                    customer="cus_Abc12345",
                    subscription="../../v1/customers/cus_Abc12345",
                )
            ),
        )
        with mock.patch.object(outbound_http, "request") as send, self.assertRaises(BillingError):
            billing.handle_event(event)
        send.assert_not_called()

    def test_the_browser_is_only_sent_to_stripe(self):
        for good in ("https://checkout.stripe.com/c/pay/cs_test_a1", "https://billing.stripe.com/p/session/x"):
            self.assertEqual(billing._stripe_hosted_page(good), good)
        for bad in (
            "http://checkout.stripe.com/x",
            "https://evil.example/",
            "https://stripe.com.evil.example/",
            "https://evilstripe.com/",
            "javascript:alert(1)",
            "//evil.example",
            "",
            None,
        ):
            with self.subTest(url=str(bad)), self.assertRaises(BillingError):
                billing._stripe_hosted_page(bad)

    def test_errors_never_contain_the_key(self):
        failure = outbound_http.OutboundRequestFailed("The request to api.stripe.com didn't complete (TimeoutError)")
        with (
            mock.patch.object(outbound_http, "request", side_effect=failure),
            self.assertLogs("billing") as logged,
            self.assertRaises(BillingError) as raised,
        ):
            billing._request("POST", ("customers",), {"email": "a@example.com"})
        self.assertTrue(raised.exception.provider_fault)
        self.assertNotIn("sk_test", str(raised.exception) + "".join(logged.output))


class WebhookTest(StripeTestCase):
    PAYLOAD = json.dumps(
        dict(id="evt_1", type="invoice.paid", data=dict(object=dict(customer="cus_Abc12345")))
    ).encode()

    def test_a_correctly_signed_webhook_is_accepted(self):
        self.assertEqual(billing.verify_webhook(self.PAYLOAD, _signed(self.PAYLOAD))["id"], "evt_1")

    def test_unsigned_forged_altered_or_old_webhooks_are_refused(self):
        refused = {
            "no signature": (self.PAYLOAD, ""),
            "wrong secret": (self.PAYLOAD, _signed(self.PAYLOAD, secret="whsec_someone_elses")),
            "altered body": (self.PAYLOAD.replace(b"cus_Abc12345", b"cus_Attacker1"), _signed(self.PAYLOAD)),
            "ten minutes old": (self.PAYLOAD, _signed(self.PAYLOAD, timestamp=int(time.time()) - 600)),
            "not JSON": (b"<xml/>", _signed(b"<xml/>")),
            "not an event": (b"[1, 2, 3]", _signed(b"[1, 2, 3]")),
            "odd characters": (self.PAYLOAD, "t=" + str(int(time.time())) + ",v1=" + chr(233) * 2),
        }
        for label, (payload, header) in refused.items():
            with self.subTest(label), self.assertRaises(BillingError):
                billing.verify_webhook(payload, header)

    def test_webhooks_are_off_without_the_signing_secret(self):
        credentials.remove("STRIPE_WEBHOOK_SECRET")
        self.assertFalse(billing.webhooks_configured())
        with self.assertRaises(BillingError):
            billing.verify_webhook(self.PAYLOAD, _signed(self.PAYLOAD))

    def test_a_live_event_is_refused_while_testing_and_a_test_event_while_live(self):
        def event(livemode: bool) -> bytes:
            return json.dumps(dict(id="evt_2", type="invoice.paid", livemode=livemode, data=dict(object={}))).encode()

        self.assertEqual(
            billing.verify_webhook(event(False), _signed(event(False)))["id"], "evt_2"
        )  # test key, test event
        with self.assertRaises(BillingError):
            billing.verify_webhook(event(True), _signed(event(True)))
        credentials.store("STRIPE_SECRET_KEY", MADE_UP_LIVE_KEY)
        with self.assertRaises(BillingError):
            billing.verify_webhook(event(False), _signed(event(False)))


class MoneyBackTest(StripeTestCase):
    """The money-back guarantee refunds the first payment once, however the requests arrive."""

    def setUp(self):
        super().setUp()
        org_id = users.create_org("Paying Company")
        with users.conn() as c:
            c.execute(
                "UPDATE organizations SET subscription_status='active', stripe_subscription_id='sub_Abc12345', "
                "first_payment_at=? WHERE id=?",
                (users.iso(users.now()), org_id),
            )
        self.org = users.one("SELECT * FROM organizations WHERE id=?", (org_id,))
        self.sent = []

    def stripe(self, method, path, params=None, *, idempotency_key=None):
        """Stands in for Stripe: remembers what was asked and answers like the real API."""
        self.sent.append((method, "/".join(path), idempotency_key))
        if path == ("refunds",):
            time.sleep(0.05)  # long enough for the other requests to arrive meanwhile
        return {"id": "sub_Abc12345", "status": "canceled", "customer": "cus_Abc12345"}

    def refunds(self) -> list:
        return [request for request in self.sent if request[1] == "refunds"]

    def test_many_requests_at_once_refund_only_once(self):
        outcomes = []
        start = threading.Barrier(6)

        def ask():
            start.wait()
            try:
                billing.refund_and_cancel(self.org)
                outcomes.append("refunded")
            except BillingError:
                outcomes.append("refused")

        with (
            mock.patch.object(billing, "_request", side_effect=self.stripe),
            mock.patch.object(
                billing, "_first_paid_invoice", return_value={"id": "in_1", "payment_intent": "pi_Abc12345"}
            ),
            mock.patch.object(billing, "sync_subscription"),
        ):
            threads = [threading.Thread(target=ask) for _ in range(6)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(sorted(outcomes), ["refunded"] + ["refused"] * 5)
        self.assertEqual(len(self.refunds()), 1)

    def test_a_repeated_refund_request_carries_the_same_key_so_stripe_pays_once(self):
        with (
            mock.patch.object(billing, "_request", side_effect=self.stripe),
            mock.patch.object(
                billing, "_first_paid_invoice", return_value={"id": "in_1", "payment_intent": "pi_Abc12345"}
            ),
            mock.patch.object(billing, "sync_subscription"),
        ):
            billing.refund_and_cancel(self.org)
            billing._release_money_back(self.org["id"])  # as if the answer had been lost and the request repeated
            billing.refund_and_cancel(self.org)
        keys = {key for _, _, key in self.refunds()}
        self.assertEqual(keys, {f"money-back-{self.org['id']}-pi_Abc12345"})

    def test_the_guarantee_stays_available_when_nothing_was_refunded(self):
        failure = BillingError("Couldn't reach the payment provider", provider_fault=True)
        with (
            mock.patch.object(
                billing, "_first_paid_invoice", return_value={"id": "in_1", "payment_intent": "pi_Abc12345"}
            ),
            mock.patch.object(billing, "_request", side_effect=failure),
            self.assertRaises(BillingError),
        ):
            billing.refund_and_cancel(self.org)
        self.assertEqual(users.one("SELECT money_back_used FROM organizations")["money_back_used"], 0)


if __name__ == "__main__":
    unittest.main()
