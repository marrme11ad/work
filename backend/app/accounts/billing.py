"""Stripe subscription billing.

Talks to Stripe's REST API directly (no SDK, so no extra dependency or client telemetry).
Payment pages are hosted by Stripe (Checkout and the Customer Portal), so card details
never touch this app and no Stripe script is loaded on our pages.

Flow:
- New subscription: Stripe Checkout (shows the full price, tax and renewal terms before paying).
- Upgrades/downgrades and payment methods: Stripe Customer Portal, which shows the prorated
  amount before the customer confirms. Upgrades are invoiced immediately; downgrades and
  yearly->monthly switches take effect at renewal (matches the Refund Policy).
- Cancel / resume: in-app, one click, effective at the end of the paid period.
- Money-back guarantee: in-app within N days of the first payment, refunds it in full and
  ends the subscription immediately. Once per organization.
- Webhooks keep the organization's subscription state in sync.

Configure with the STRIPE_SECRET_KEY and STRIPE_WEBHOOK_SECRET secrets (see security/credentials.py) and
a Stripe price ID for every plan and interval (STRIPE_PRICE_<PLAN>_<INTERVAL> environment variables, or
stripe_price_monthly / stripe_price_yearly in site_config.json). Until all of them are set, billing runs
in "not connected" mode.

Security:
- Requests go only to api.stripe.com, through security/outbound_http.py.
- Stripe object IDs that become part of a request path must have Stripe's ID shape (`_stripe_id`).
- The browser is only ever sent to a page on stripe.com (`_stripe_hosted_page`).
- Webhooks are accepted only with a valid signature made with the webhook secret.
"""

import hashlib
import hmac
import json
import logging
import os
import re
import time
import urllib.parse
import uuid
from datetime import datetime, timedelta, timezone

from ..config import site
from ..security import credentials, outbound_http
from . import users
from .users import iso, now

log = logging.getLogger("billing")

STRIPE_HOST = "api.stripe.com"
API_VERSION = "2025-03-31.basil"
WEBHOOK_TOLERANCE_SECONDS = 300
ACTIVE = ("active", "trialing", "past_due")
INTERVALS = ("monthly", "yearly")
# Stripe IDs look like "sub_1Abc..." or "price_1Abc...": a short lower-case prefix, then letters and digits
_STRIPE_ID = re.compile(r"[a-z]{2,12}_[A-Za-z0-9]{4,250}")


class BillingError(Exception):
    """A billing action failed. `provider_fault` is True when Stripe (or the network), not the request, is the cause."""

    def __init__(self, message: str, provider_fault: bool = False):
        super().__init__(message)
        self.provider_fault = provider_fault


# ---------------------------------------------------------------- configuration


def _plan(plan_id: str) -> dict | None:
    return next((p for p in site()["billing"]["plans"] if p["id"] == plan_id), None)


def price_id(plan_id: str, interval: str) -> str:
    """The Stripe price ID for a plan and interval, or "" if it isn't configured or the plan is unknown."""
    plan = _plan(plan_id)
    if not plan or interval not in INTERVALS:
        return ""
    return (
        os.environ.get(f"STRIPE_PRICE_{plan_id.upper()}_{interval.upper()}")
        or plan.get(f"stripe_price_{interval}")
        or ""
    )


def all_prices() -> dict[str, tuple[str, str]]:
    """Stripe price ID -> (plan id, interval)."""
    prices = {}
    for plan in site()["billing"]["plans"]:
        for interval in INTERVALS:
            if stripe_price := price_id(plan["id"], interval):
                prices[stripe_price] = (plan["id"], interval)
    return prices


def webhooks_configured() -> bool:
    return bool(credentials.get("STRIPE_WEBHOOK_SECRET"))


def configured() -> bool:
    """True once both secrets and a price for every plan and interval are set."""
    plans = site()["billing"]["plans"]
    return bool(
        credentials.get("STRIPE_SECRET_KEY")
        and webhooks_configured()
        and all(price_id(plan["id"], interval) for plan in plans for interval in INTERVALS)
    )


def test_mode() -> bool:
    return credentials.get("STRIPE_SECRET_KEY").reveal().startswith(("sk_test_", "rk_test_"))


# ---------------------------------------------------------------- requests to Stripe


def _encode(params: dict, prefix: str = "") -> list[tuple[str, str]]:
    """Stripe's form encoding: nested dicts/lists become a[b][0]=c."""
    pairs = []
    for k, v in params.items():
        key = f"{prefix}[{k}]" if prefix else str(k)
        if v is None:
            continue
        if isinstance(v, dict):
            pairs += _encode(v, key)
        elif isinstance(v, (list, tuple)):
            for i, item in enumerate(v):
                if isinstance(item, dict):
                    pairs += _encode(item, f"{key}[{i}]")
                else:
                    pairs.append((f"{key}[{i}]", _scalar(item)))
        else:
            pairs.append((key, _scalar(v)))
    return pairs


def _scalar(v) -> str:
    return "true" if v is True else "false" if v is False else str(v)


def _stripe_id(value) -> str:
    """Return `value` if it has the shape of a Stripe object ID. IDs are placed in request paths, so
    anything else (slashes, dots, query characters) is refused."""
    if not isinstance(value, str) or not _STRIPE_ID.fullmatch(value):
        raise BillingError("Unexpected ID from the payment provider", provider_fault=True)
    return value


def _stripe_hosted_page(url) -> str:
    """Return `url` if it is an HTTPS page on stripe.com: the only place the browser is ever redirected to."""
    parts = urllib.parse.urlsplit(url if isinstance(url, str) else "")
    host = parts.hostname or ""
    if parts.scheme != "https" or not (host == "stripe.com" or host.endswith(".stripe.com")):
        raise BillingError("Unexpected page address from the payment provider", provider_fault=True)
    return url


def _request(
    method: str, path: tuple[str, ...], params: dict | None = None, *, idempotency_key: str | None = None
) -> dict:
    """Call the Stripe API: `path` is the part after /v1, as separate segments.

    Stripe carries out two requests with the same `idempotency_key` only once. Pass one for anything
    that moves money, so that a request repeated after a lost answer can never pay out twice."""
    key = credentials.get("STRIPE_SECRET_KEY")
    if not key:
        raise BillingError("Payments aren't configured")
    pairs = _encode(params or {})
    headers = {"Authorization": f"Bearer {key.reveal()}", "Stripe-Version": API_VERSION}
    query, body = (pairs, None) if method == "GET" else (None, urllib.parse.urlencode(pairs).encode())
    if body is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    if method == "POST":
        headers["Idempotency-Key"] = idempotency_key or str(uuid.uuid4())
    try:
        response = outbound_http.request(
            method, STRIPE_HOST, ("v1", *path), query=query, headers=headers, body=body, timeout=30.0
        )
    except (outbound_http.OutboundRequestBlocked, outbound_http.OutboundRequestFailed) as problem:
        log.warning("Stripe %s %s could not be sent: %s", method, "/".join(path), problem)
        raise BillingError("Couldn't reach the payment provider", provider_fault=True) from None
    try:
        data = json.loads(response.body)
    except ValueError:
        data = {}
    if not 200 <= response.status < 300 or not isinstance(data, dict):
        error = data.get("error") if isinstance(data, dict) else None
        message = " ".join(str((error or {}).get("message") or f"HTTP {response.status}").split())
        log.warning("Stripe %s %s failed: %s", method, "/".join(path), message)
        raise BillingError(f"Payment provider error: {message}", provider_fault=True)
    return data


# ---------------------------------------------------------------- webhooks


def verify_webhook(payload: bytes, signature_header: str) -> dict:
    """Check the Stripe-Signature header (HMAC-SHA256 over "timestamp.payload") and return the event."""
    secret = credentials.get("STRIPE_WEBHOOK_SECRET")
    if not secret:
        raise BillingError("Webhooks aren't configured")
    parts: dict[str, list[str]] = {}
    for item in (signature_header or "").split(","):
        key, _, value = item.partition("=")
        parts.setdefault(key.strip(), []).append(value.strip())
    try:
        timestamp = int(parts["t"][0])
    except (KeyError, ValueError):
        raise BillingError("Bad signature header") from None
    if abs(time.time() - timestamp) > WEBHOOK_TOLERANCE_SECONDS:
        raise BillingError("Signature timestamp outside tolerance")
    expected = hmac.new(secret.reveal().encode(), f"{timestamp}.".encode() + payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected.encode(), sent.encode("utf-8", "replace")) for sent in parts.get("v1", [])):
        raise BillingError("Signature mismatch")
    try:
        event = json.loads(payload)
    except ValueError:
        raise BillingError("Payload isn't JSON") from None
    # An event made with Stripe's test keys must not change anything on a site that runs on live keys,
    # and the other way round.
    if isinstance(event, dict) and isinstance(event.get("livemode"), bool) and event["livemode"] == test_mode():
        raise BillingError("Event is from the wrong Stripe mode")
    if not (
        isinstance(event, dict)
        and isinstance(event.get("id"), str)
        and isinstance(event.get("type"), str)
        and isinstance((event.get("data") or {}).get("object"), dict)
    ):
        raise BillingError("Unexpected payload")
    return event


def _organization_id(value) -> int | None:
    """Our organization ID from Stripe metadata, or None if it is missing or not a number."""
    try:
        return int(value) if value else None
    except (TypeError, ValueError):
        return None


def handle_event(event: dict) -> None:
    """Apply one verified webhook event. Stripe retries deliveries, so each event is applied only once."""
    if users.one("SELECT 1 FROM stripe_events WHERE id=?", (event["id"],)):
        return
    obj = event["data"]["object"]
    kind = event["type"]
    if kind == "checkout.session.completed" and obj.get("mode") == "subscription":
        org_id = _organization_id(obj.get("client_reference_id") or (obj.get("metadata") or {}).get("org_id"))
        if org_id:
            with users.conn() as c:
                c.execute(
                    "UPDATE organizations SET stripe_customer_id=?, stripe_subscription_id=? WHERE id=?",
                    (obj.get("customer"), obj.get("subscription"), org_id),
                )
            sync_subscription(_request("GET", ("subscriptions", _stripe_id(obj.get("subscription")))))
    elif kind.startswith("customer.subscription."):
        sync_subscription(obj)
    elif kind in ("invoice.paid", "invoice.payment_succeeded"):
        org = _org_for_customer(obj.get("customer"))
        if org and obj.get("amount_paid", 0) > 0:
            paid_at = (obj.get("status_transitions") or {}).get("paid_at") or obj.get("created")
            with users.conn() as c:
                c.execute(
                    "UPDATE organizations SET payment_status='paid', "
                    "first_payment_at=COALESCE(first_payment_at, ?) WHERE id=?",
                    (_timestamp(paid_at), org["id"]),
                )
    elif kind == "invoice.payment_failed":
        if org := _org_for_customer(obj.get("customer")):
            with users.conn() as c:
                c.execute("UPDATE organizations SET payment_status='failed' WHERE id=?", (org["id"],))
    # Recorded only after it was applied, so a delivery that failed part-way is retried by Stripe
    with users.conn() as c:
        c.execute("INSERT OR IGNORE INTO stripe_events VALUES (?,?,?)", (event["id"], kind, iso(now())))


# ---------------------------------------------------------------- state sync


def _timestamp(epoch) -> str | None:
    """A Stripe timestamp (seconds since 1970) as an ISO date-time, or None."""
    try:
        return iso(datetime.fromtimestamp(int(epoch), tz=timezone.utc)) if epoch else None
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _org_for_customer(customer_id) -> dict | None:
    if not isinstance(customer_id, str) or not customer_id:
        return None
    return users.one("SELECT * FROM organizations WHERE stripe_customer_id=?", (customer_id,))


def sync_subscription(subscription: dict) -> None:
    """Copy a Stripe subscription's plan, status and period onto the organization it belongs to."""
    org = None
    if org_id := _organization_id((subscription.get("metadata") or {}).get("org_id")):
        org = users.one("SELECT * FROM organizations WHERE id=?", (org_id,))
    org = org or _org_for_customer(subscription.get("customer"))
    if not org:
        log.warning("A subscription from Stripe doesn't match any organization")
        return
    item = ((subscription.get("items") or {}).get("data") or [{}])[0]
    plan, interval = all_prices().get((item.get("price") or {}).get("id"), (org["plan"], org["billing_interval"]))
    # API 2025-03-31+ moved the period end onto subscription items; older versions have it on the subscription
    period_end = item.get("current_period_end") or subscription.get("current_period_end")
    cancels_at_period_end = bool(subscription.get("cancel_at_period_end") or subscription.get("cancel_at"))
    with users.conn() as c:
        c.execute(
            """UPDATE organizations SET stripe_customer_id=?, stripe_subscription_id=?, plan=?, billing_interval=?,
                     subscription_status=?, subscription_started=COALESCE(subscription_started, ?),
                     current_period_end=?, cancel_at_period_end=? WHERE id=?""",
            (
                subscription.get("customer"),
                subscription.get("id"),
                plan,
                interval,
                str(subscription.get("status") or "none"),
                _timestamp(subscription.get("start_date")),
                _timestamp(period_end),
                int(cancels_at_period_end),
                org["id"],
            ),
        )


def sync_from_stripe(org: dict) -> None:
    """Pull the latest subscription state (used after Checkout, in case the webhook hasn't arrived yet)."""
    if not org.get("stripe_customer_id"):
        return
    subscriptions = (
        _request("GET", ("subscriptions",), {"customer": org["stripe_customer_id"], "status": "all", "limit": 3}).get(
            "data"
        )
        or []
    )
    if not subscriptions:
        return
    latest = max(subscriptions, key=lambda sub: sub.get("created", 0))
    sync_subscription(latest)
    if latest.get("status") in ACTIVE and not org.get("first_payment_at"):
        first = _first_paid_invoice(latest["id"])
        if first:
            paid_at = (first.get("status_transitions") or {}).get("paid_at") or first.get("created")
            with users.conn() as c:
                c.execute(
                    "UPDATE organizations SET first_payment_at=?, payment_status='paid' WHERE id=?",
                    (_timestamp(paid_at), org["id"]),
                )


def _first_paid_invoice(subscription_id: str) -> dict | None:
    invoices = _request("GET", ("invoices",), {"subscription": subscription_id, "status": "paid", "limit": 100})
    paid = [invoice for invoice in invoices.get("data", []) if invoice.get("amount_paid", 0) > 0]
    return min(paid, key=lambda invoice: invoice.get("created", 0)) if paid else None


# ---------------------------------------------------------------- actions


def money_back(org: dict) -> dict:
    """Whether the money-back guarantee can still be used, and until when."""
    days = site()["billing"]["money_back_days"]
    if not org.get("first_payment_at") or org.get("money_back_used"):
        return dict(available=False, until=None)
    until = datetime.fromisoformat(org["first_payment_at"]) + timedelta(days=days)
    return dict(available=until >= now() and org["subscription_status"] in ACTIVE, until=iso(until))


def ensure_customer(org: dict, user: dict) -> str:
    """The organization's Stripe customer ID, creating the customer on first use."""
    if org.get("stripe_customer_id"):
        return org["stripe_customer_id"]
    customer = _request(
        "POST", ("customers",), {"email": user["email"], "name": org["name"], "metadata": {"org_id": org["id"]}}
    )
    with users.conn() as c:
        c.execute(
            "UPDATE organizations SET stripe_customer_id=? WHERE id=?", (_stripe_id(customer.get("id")), org["id"])
        )
    return customer["id"]


def create_checkout(org: dict, user: dict, plan_id: str, interval: str) -> str:
    """Start a Stripe Checkout session for a new subscription and return the page to send the browser to."""
    if org["subscription_status"] in ACTIVE:
        raise BillingError("You already have a subscription. Use Change plan instead.")
    plan = _plan(plan_id)
    if not plan or not price_id(plan_id, interval):
        raise BillingError("Unknown plan or billing interval")
    amount = plan["monthly" if interval == "monthly" else "yearly"]
    period = "month" if interval == "monthly" else "year"
    base = site()["public_url"]
    stripe_settings = site()["billing"].get("stripe", {})
    session = _request(
        "POST",
        ("checkout", "sessions"),
        {
            "mode": "subscription",
            "customer": ensure_customer(org, user),
            "client_reference_id": org["id"],
            "line_items": [{"price": price_id(plan_id, interval), "quantity": 1}],
            "metadata": {"org_id": org["id"]},
            "subscription_data": {"metadata": {"org_id": org["id"]}},
            "success_url": f"{base}/app/?checkout=success#/settings/billing",
            "cancel_url": f"{base}/app/?checkout=cancelled#/settings/billing",
            "billing_address_collection": "required",
            "customer_update": {"address": "auto", "name": "auto"},
            "automatic_tax": {"enabled": bool(stripe_settings.get("automatic_tax", True))},
            "custom_text": {
                "submit": {
                    "message": (
                        f"Your {plan['name']} subscription renews automatically every {period} at "
                        f"{site()['billing']['currency']} {amount:,} plus any tax, until you cancel. Cancel any time in "
                        f"Settings > Billing. {site()['billing']['money_back_days']}-day money-back guarantee on your first payment."
                    )
                }
            },
        },
    )
    return _stripe_hosted_page(session.get("url"))


def _portal_configuration() -> str:
    """Create (once) a Customer Portal configuration matching our billing rules."""
    prices = all_prices()
    setting = "stripe_portal_config:" + hashlib.sha256(",".join(sorted(prices)).encode()).hexdigest()[:16]
    saved = users.one("SELECT value FROM app_settings WHERE key=?", (setting,))
    if saved:
        return saved["value"]
    prices_by_product: dict[str, list[str]] = {}
    for stripe_price in prices:
        product = _request("GET", ("prices", _stripe_id(stripe_price))).get("product")
        prices_by_product.setdefault(product if isinstance(product, str) else product["id"], []).append(stripe_price)
    base = site()["public_url"]
    params = {
        "features": {
            "customer_update": {"enabled": True, "allowed_updates": ["email", "address", "name", "tax_id"]},
            "invoice_history": {"enabled": True},
            "payment_method_update": {"enabled": True},
            "subscription_cancel": {"enabled": True, "mode": "at_period_end", "proration_behavior": "none"},
            "subscription_update": {
                "enabled": True,
                "default_allowed_updates": ["price"],
                "proration_behavior": "always_invoice",  # upgrades: prorated difference charged now
                "products": [{"product": product, "prices": ids} for product, ids in prices_by_product.items()],
                # downgrades and yearly->monthly switches wait until renewal
                "schedule_at_period_end": {
                    "conditions": [{"type": "decreasing_item_amount"}, {"type": "shortening_interval"}]
                },
            },
        },
    }
    if base.startswith("https://"):
        params["business_profile"] = {
            "privacy_policy_url": f"{base}/#/legal/privacy",
            "terms_of_service_url": f"{base}/#/legal/terms",
        }
    configuration = _request("POST", ("billing_portal", "configurations"), params)
    with users.conn() as c:
        c.execute("INSERT OR REPLACE INTO app_settings VALUES (?,?)", (setting, configuration["id"]))
    return configuration["id"]


def create_portal(org: dict, plan_id: str | None = None, interval: str | None = None) -> str:
    """Open the Stripe Customer Portal (optionally straight on a plan change) and return its page address."""
    if not org.get("stripe_customer_id"):
        raise BillingError("No billing account yet. Choose a plan first.")
    params = {
        "customer": org["stripe_customer_id"],
        "configuration": _portal_configuration(),
        "return_url": f"{site()['public_url']}/app/?portal=return#/settings/billing",
    }
    if plan_id and interval and org.get("stripe_subscription_id"):
        new_price = price_id(plan_id, interval)
        if not new_price:
            raise BillingError("Unknown plan or billing interval")
        subscription = _request("GET", ("subscriptions", _stripe_id(org["stripe_subscription_id"])))
        item_id = subscription["items"]["data"][0]["id"]
        params["flow_data"] = {
            "type": "subscription_update_confirm",
            "subscription_update_confirm": {
                "subscription": subscription["id"],
                "items": [{"id": item_id, "price": new_price, "quantity": 1}],
            },
        }
    return _stripe_hosted_page(_request("POST", ("billing_portal", "sessions"), params).get("url"))


def set_cancel_at_period_end(org: dict, cancel: bool) -> None:
    if not org.get("stripe_subscription_id"):
        raise BillingError("No subscription to change")
    sync_subscription(
        _request("POST", ("subscriptions", _stripe_id(org["stripe_subscription_id"])), {"cancel_at_period_end": cancel})
    )


def _claim_money_back(org_id: int) -> bool:
    """Mark the guarantee as used. Only one request can ever succeed, however many arrive at once."""
    with users.conn() as c:
        claimed = c.execute("UPDATE organizations SET money_back_used=1 WHERE id=? AND money_back_used=0", (org_id,))
        return claimed.rowcount == 1


def _release_money_back(org_id: int) -> None:
    with users.conn() as c:
        c.execute("UPDATE organizations SET money_back_used=0 WHERE id=?", (org_id,))


def _refund_first_payment(org: dict, subscription_id: str) -> None:
    invoice = _first_paid_invoice(subscription_id)
    if not invoice:
        raise BillingError("No payment found to refund")
    payment_intent = invoice.get("payment_intent")
    if not payment_intent:  # API 2025-03-31+: payments are listed separately
        payments = _request("GET", ("invoice_payments",), {"invoice": invoice["id"], "limit": 1})
        payment_intent = ((payments.get("data") or [{}])[0].get("payment") or {}).get("payment_intent")
    if not payment_intent:
        raise BillingError("Couldn't find the payment to refund. Please contact support.")
    payment_intent = _stripe_id(payment_intent)
    _request(
        "POST",
        ("refunds",),
        {
            "payment_intent": payment_intent,
            "reason": "requested_by_customer",
            "metadata": {"org_id": org["id"], "policy": "money_back_guarantee"},
        },
        idempotency_key=f"money-back-{org['id']}-{payment_intent}",
    )


def refund_and_cancel(org: dict) -> None:
    """Money-back guarantee: refund the first payment in full and end the subscription now. Once per organization."""
    if not money_back(org)["available"]:
        raise BillingError("The money-back period for this subscription has ended")
    subscription_id = _stripe_id(org.get("stripe_subscription_id"))
    if not _claim_money_back(org["id"]):
        raise BillingError("The money-back guarantee has already been used")
    try:
        _refund_first_payment(org, subscription_id)
    except BillingError:
        _release_money_back(org["id"])  # nothing was refunded, so the guarantee is still available
        raise
    sync_subscription(_request("DELETE", ("subscriptions", subscription_id)))


def cancel_for_deletion(org: dict) -> None:
    """Stop billing immediately when an organization is deleted (no further charges)."""
    still_billing = org.get("subscription_status") not in ("canceled", "incomplete_expired")
    if configured() and org.get("stripe_subscription_id") and still_billing:
        _request("DELETE", ("subscriptions", _stripe_id(org["stripe_subscription_id"])))
