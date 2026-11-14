"""Endpoints that work without signing in: site settings, privacy requests, email unsubscribe, the
cookie-consent record and the Stripe webhook.

Because anyone on the internet can call these:
- each one that stores something or sends an email is rate-limited per network address;
- every text field has a maximum length;
- tokens from emailed links arrive in the request body, not in the address, so they stay out of access
  logs. The one exception is the one-click unsubscribe address, which mail programs call themselves and
  whose form is fixed by a standard (RFC 8058); tokens in it are masked in the access log.
"""

import json
from urllib.parse import unquote

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from ..accounts import billing, demo, users
from ..accounts.users import iso, now
from ..config import site
from ..notifications import mailer
from ..security import rate_limiting, validation
from ..security.rate_limiting import client_address
from ..signals import news_ai
from . import ui_notes
from .dependencies import Token

router = APIRouter(prefix="/api")

PRIVACY_REQUEST_KINDS = ("access", "deletion", "correction", "opt_out", "other")
HIDDEN_PART = "\N{BULLET}" * 3  # shown in place of most of an email address
# What public pages may know, listed field by field so nothing else in the configuration is ever exposed
PUBLIC_SITE_SETTINGS = (
    "product_name",
    "public_url",
    "legal_reviewed",
    "prices_are_examples",
    "business",
    "legal_versions",
    "min_age",
)
PUBLIC_ANALYTICS_SETTINGS = ("enabled", "provider", "domain", "events_url", "privacy_url")
PUBLIC_BILLING_SETTINGS = ("currency", "money_back_days", "tax_note")
PUBLIC_PLAN_FIELDS = ("id", "name", "monthly", "yearly", "description", "limits")


@router.get("/site")
def site_settings(request: Request):
    """Business details, plans and policy versions for the public pages."""
    settings = site()
    billing_settings = settings["billing"]
    public_billing = {key: billing_settings[key] for key in PUBLIC_BILLING_SETTINGS}
    public_billing["plans"] = [
        {field: plan[field] for field in PUBLIC_PLAN_FIELDS} for plan in billing_settings["plans"]
    ]
    return {
        **{key: settings[key] for key in PUBLIC_SITE_SETTINGS},
        "analytics": {key: settings["analytics"].get(key, "") for key in PUBLIC_ANALYTICS_SETTINGS},
        "billing": public_billing,
        "signals_ai": news_ai.enabled(),
        "demo_enabled": demo.ENABLED,
        "ui_notes": ui_notes.enabled(request),  # development-only tool, see api/ui_notes.py
    }


# ---------------------------------------------------------------- privacy / data requests


class PrivacyRequest(BaseModel):
    email: str = Field(max_length=validation.EMAIL_MAX_LENGTH)
    kind: str = Field(max_length=20)
    details: str = Field(default="", max_length=2000)


@router.post("/privacy/requests")
def create_privacy_request(body: PrivacyRequest, request: Request):
    email = validation.email(body.email)
    if body.kind not in PRIVACY_REQUEST_KINDS:
        raise HTTPException(422, "Choose a request type")
    rate_limiting.public_forms_per_address.check(client_address(request))
    rate_limiting.emails_per_recipient.check(email)
    with users.conn() as c:
        request_id = c.execute(
            "INSERT INTO privacy_requests (email, kind, details, status, created_at) VALUES (?,?,?,?,?)",
            (email, body.kind, body.details.strip(), "unverified", iso(now())),
        ).lastrowid
    token = users.create_token("privacy_verify", ref_id=request_id)
    link = f"{site()['public_url']}/#/privacy-request/verify/{token}"
    kind = body.kind.replace("_", " ")
    mailer.send(
        email,
        "Confirm your privacy request",
        f"We received a {kind} request for this email address. To protect your data, "
        f"please confirm it's you within 48 hours:\n\n{link}\n\nIf you didn't make this request, ignore this email.",
        f"<p>We received a <b>{kind}</b> request for this email address. "
        f"To protect your data, please <a href='{link}'>confirm it's you</a> within 48 hours.</p>"
        f"<p>If you didn't make this request, ignore this email.</p>",
        reason="You're receiving this because a privacy request was submitted with this email address.",
    )
    return {"ok": True}


class LinkToken(BaseModel):
    """The token from an emailed link."""

    token: str = Field(min_length=8, max_length=200)


@router.post("/privacy/verify")
def verify_privacy_request(body: LinkToken, request: Request):
    rate_limiting.emailed_links_per_address.check(client_address(request))
    verified = users.use_token(body.token, "privacy_verify")
    if not verified:
        raise HTTPException(400, "This confirmation link is invalid or has expired. Please submit the request again.")
    with users.conn() as c:
        c.execute(
            "UPDATE privacy_requests SET status='verified', verified_at=? WHERE id=?", (iso(now()), verified["ref_id"])
        )
    privacy_request = users.one("SELECT * FROM privacy_requests WHERE id=?", (verified["ref_id"],))
    # Plain-text email to the operator, so the person's own words in "details" need no escaping
    mailer.send(
        site()["business"]["privacy_email"],
        f"Verified privacy request #{privacy_request['id']}: {privacy_request['kind']}",
        f"A verified privacy request needs handling (respond within 30 days for GDPR, 45 for CCPA).\n\n"
        f"Request #{privacy_request['id']}\nType: {privacy_request['kind']}\nEmail: {privacy_request['email']}\n"
        f"Received: {privacy_request['created_at']}\nDetails: {privacy_request['details'] or '-'}\n\n"
        f"List open requests with: python -m app.accounts.privacy_cli privacy-requests",
        reason="Operator notification.",
    )
    return {"ok": True, "kind": privacy_request["kind"]}


# ---------------------------------------------------------------- unsubscribe


def _user_for_unsubscribe_token(token: str, request: Request) -> dict:
    rate_limiting.emailed_links_per_address.check(client_address(request))
    user = users.one("SELECT id, email, email_alerts FROM users WHERE unsubscribe_token=?", (token,))
    if not user:
        raise HTTPException(404, "This unsubscribe link is no longer valid")
    return user


def _set_email_alerts(token: str, subscribed: bool, request: Request) -> None:
    user = _user_for_unsubscribe_token(token, request)
    with users.conn() as c:
        c.execute("UPDATE users SET email_alerts=? WHERE id=?", (int(subscribed), user["id"]))
    users.record_consent("email_alerts", subscribed, user_id=user["id"])


@router.post("/email/preferences")
def email_preferences(body: LinkToken, request: Request):
    """What the unsubscribe page shows. Nothing changes until the person presses a button there."""
    user = _user_for_unsubscribe_token(body.token, request)
    # Only the first letter and the domain are shown: enough for the owner to recognise the address
    name, at, domain = user["email"].rpartition("@")
    masked = f"{name[:1]}{HIDDEN_PART}{at}{domain}" if name else HIDDEN_PART
    return {"email": masked, "subscribed": bool(user["email_alerts"])}


@router.post("/email/unsubscribe")
def unsubscribe(body: LinkToken, request: Request):
    _set_email_alerts(body.token, False, request)
    return {"ok": True}


@router.post("/email/resubscribe")
def resubscribe(body: LinkToken, request: Request):
    _set_email_alerts(body.token, True, request)
    return {"ok": True}


@router.post("/email/one-click/{token}", response_class=PlainTextResponse)
async def one_click_unsubscribe(token: Token, request: Request):
    """RFC 8058 one-click target used by mail programs' built-in Unsubscribe button.

    The standard fixes the form of this request: the token is in the address and the body says
    "List-Unsubscribe=One-Click". A request without that body is not from a mail program and is refused."""
    said = (await request.body()).decode("utf-8", "replace")
    if "List-Unsubscribe" not in said or "One-Click" not in said:
        raise HTTPException(400, "Not a one-click unsubscribe request")
    _set_email_alerts(token, False, request)
    return "Unsubscribed"


# ---------------------------------------------------------------- cookie consent log

CONSENT_COOKIE = "scm_consent"


class CookieConsent(BaseModel):
    consent_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9-]+$")
    analytics: bool
    version: str = Field(max_length=40)


def _consent_in_browser(request: Request) -> dict:
    """The choice saved in the visitor's own consent cookie, or {} if there is none."""
    try:
        saved = json.loads(unquote(request.cookies.get(CONSENT_COOKIE, "")))
    except ValueError:
        return {}
    return saved if isinstance(saved, dict) else {}


@router.post("/consent/cookies")
def log_cookie_consent(body: CookieConsent, request: Request):
    """Anonymous proof of consent: a random ID kept in the visitor's consent cookie, the choice and the policy version.

    A record is kept only if it matches the cookie the same browser sends along and names the current
    policy version, so the log cannot be filled with choices nobody made."""
    rate_limiting.consent_records_per_address.check(client_address(request))
    saved = _consent_in_browser(request)
    matches_cookie = (saved.get("id"), saved.get("analytics"), saved.get("v")) == (
        body.consent_id,
        body.analytics,
        body.version,
    )
    if not matches_cookie or body.version != site()["legal_versions"]["cookies"]:
        raise HTTPException(400, "This doesn't match the choice saved in your browser")
    users.record_consent("analytics_cookies", body.analytics, body.version, subject=body.consent_id)
    return {"ok": True}


# ---------------------------------------------------------------- Stripe webhook


@router.post("/billing/webhook")
async def stripe_webhook(request: Request):
    """Stripe's notifications about payments and subscriptions. Only correctly signed messages are accepted."""
    if not billing.webhooks_configured():
        raise HTTPException(404, "Not found")
    payload = await request.body()
    try:
        event = billing.verify_webhook(payload, request.headers.get("stripe-signature", ""))
    except billing.BillingError as problem:
        raise HTTPException(400, f"Invalid webhook: {problem}") from None
    try:
        billing.handle_event(event)
    except billing.BillingError as problem:
        raise HTTPException(502, str(problem)) from None  # Stripe will retry
    return {"received": True}
