"""Account, team, billing, data import, export and deletion."""

import calendar
import html
import logging
import sqlite3
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from ..accounts import billing, passwords, users
from ..accounts.users import ROLES, iso, now
from ..config import is_local_development, site
from ..database import connect, delete_org_files, org_db_path, rows
from ..notifications import mailer, stock_digest
from ..planning import cache, data_import, sample_data
from ..security import rate_limiting, validation
from .dependencies import RowId, current_user, no_demo, require

log = logging.getLogger("settings")

router = APIRouter(prefix="/api")
admin = require("admin")
demo_off = [Depends(no_demo)]  # email, payments, team and uploads are off in the demo


# ---------------------------------------------------------------- my account


class AccountUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=validation.NAME_MAX_LENGTH)
    email_alerts: bool | None = None


@router.patch("/account", dependencies=demo_off)
def update_account(body: AccountUpdate, user: dict = Depends(current_user)):
    new_name = validation.name(body.name) if body.name is not None and body.name.strip() else None
    with users.conn() as c:
        if new_name:
            c.execute("UPDATE users SET name=? WHERE id=?", (new_name, user["id"]))
        if body.email_alerts is not None:
            c.execute("UPDATE users SET email_alerts=? WHERE id=?", (int(body.email_alerts), user["id"]))
    if body.email_alerts is not None:
        users.record_consent("email_alerts", body.email_alerts, user_id=user["id"])
    return {"ok": True}


@router.get("/account/export", dependencies=demo_off)
def export_my_data(user: dict = Depends(current_user)):
    """Everything we hold about the signed-in person (GDPR Art. 15 & 20, CCPA right to know)."""
    profile = users.one(
        "SELECT id, email, name, role, status, created_at, email_alerts, last_digest_date FROM users WHERE id=?",
        (user["id"],),
    )
    return dict(
        exported_at=iso(now()),
        controller=site()["business"]["legal_name"],
        profile=profile,
        organization=users.one("SELECT id, name, created_at FROM organizations WHERE id=?", (user["org_id"],)),
        consents=users.many(
            "SELECT kind, version, granted, created_at FROM consents WHERE user_id=? ORDER BY id", (user["id"],)
        ),
        active_sessions=users.one("SELECT COUNT(*) AS n FROM sessions WHERE user_id=?", (user["id"],))["n"],
        note="Business data your organization uploaded (products, sales, suppliers) can be exported by an admin "
        "from Settings > Organization.",
    )


class ConfirmPassword(BaseModel):
    password: str = Field(max_length=passwords.MAX_LENGTH)


def _require_own_password(user: dict, password: str) -> None:
    """Destructive actions ask for the password again, so a borrowed open session isn't enough."""
    rate_limiting.login_per_account.check(user["email"])
    stored = users.one("SELECT password_hash FROM users WHERE id=?", (user["id"],))
    if not passwords.verify(password, stored["password_hash"]):
        raise HTTPException(403, "Password is incorrect")


@router.post("/account/delete", dependencies=demo_off)
def delete_my_account(body: ConfirmPassword, user: dict = Depends(current_user)):
    _require_own_password(user, body.password)
    try:
        users.delete_own_account(user)
    except users.RuleBroken as refused:
        raise HTTPException(409, str(refused)) from None
    return {"ok": True}


# ---------------------------------------------------------------- team (admin)


@router.get("/users")
def list_users(user: dict = Depends(admin)):
    return users.many(
        "SELECT id, email, name, role, status, created_at FROM users WHERE org_id=? ORDER BY id", (user["org_id"],)
    )


class Invite(BaseModel):
    email: str = Field(max_length=validation.EMAIL_MAX_LENGTH)
    role: str = Field(max_length=20)


def _send_invite(user: dict, invitee_id: int, email: str, role: str) -> None:
    users.revoke_tokens("invite", invitee_id)  # an earlier invitation email stops working when a new one is sent
    token = users.create_token("invite", user_id=invitee_id)
    link = f"{site()['public_url']}/#/invite/{token}"
    product = site()["product_name"]
    organization = user["org_name"]
    # The organization name was typed by a customer, so it is escaped before going into the HTML version
    mailer.send(
        email,
        f"{user['name'] or user['email']} invited you to {organization} on {product}",
        f"You've been invited to join {organization} on {product} as {role}.\n\n"
        f"Accept within 72 hours: {link}\n\nIf you weren't expecting this, you can ignore this email.",
        f"<p>You've been invited to join <b>{html.escape(organization)}</b> on {html.escape(product)} "
        f"as <b>{html.escape(role)}</b>.</p>"
        f"<p><a href='{link}'>Accept the invitation</a> (valid for 72 hours).</p>"
        f"<p>If you weren't expecting this, you can ignore this email.</p>",
        reason=f"You're receiving this because {user['email']} invited you.",
    )


@router.post("/users/invite", dependencies=demo_off)
def invite(body: Invite, user: dict = Depends(admin)):
    """Invite an address to this team.

    The only thing an admin can learn here is what is already in their own team. Whether the address
    has an account in another organization is never revealed: the invitation is created and emailed
    either way, and only the person who receives it finds out (see auth.accept_invite)."""
    if body.role not in ROLES:
        raise HTTPException(422, "Unknown role")
    email = validation.email(body.email)
    rate_limiting.emails_per_recipient.check(f"invitations sent by user {user['id']}")
    rate_limiting.emails_per_recipient.check(email)
    mailer.check_configured()  # don't leave an invitation behind that could never be emailed
    try:
        invitee_id = users.create_user(user["org_id"], email, body.role)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "This person is already in your team or has an invitation waiting") from None
    _send_invite(user, invitee_id, email, body.role)
    return {"ok": True}


@router.post("/users/{user_id}/resend", dependencies=demo_off)
def resend_invite(user_id: RowId, user: dict = Depends(admin)):
    invitee = users.one("SELECT * FROM users WHERE id=? AND org_id=? AND status='invited'", (user_id, user["org_id"]))
    if not invitee:
        raise HTTPException(404, "No pending invitation for this user")
    rate_limiting.emails_per_recipient.check(f"invitations sent by user {user['id']}")
    rate_limiting.emails_per_recipient.check(invitee["email"])
    _send_invite(user, invitee["id"], invitee["email"], invitee["role"])
    return {"ok": True}


class RoleChange(BaseModel):
    role: str = Field(max_length=20)


def _team_change(change, *arguments) -> dict:
    """Apply a team rule from accounts/users.py and turn a refusal into the matching HTTP error."""
    try:
        change(*arguments)
    except users.NotFound as missing:
        raise HTTPException(404, str(missing)) from None
    except users.RuleBroken as refused:
        raise HTTPException(409, str(refused)) from None
    return {"ok": True}


@router.patch("/users/{user_id}", dependencies=demo_off)
def change_role(user_id: RowId, body: RoleChange, user: dict = Depends(admin)):
    if body.role not in ROLES:
        raise HTTPException(422, "Unknown role")
    return _team_change(users.change_role, user["org_id"], user_id, body.role)


@router.delete("/users/{user_id}", dependencies=demo_off)
def remove_user(user_id: RowId, user: dict = Depends(admin)):
    if user_id == user["id"]:
        raise HTTPException(409, "To remove yourself, delete your account in Settings > Privacy")
    return _team_change(users.remove_member, user["org_id"], user_id)


# ---------------------------------------------------------------- billing (admin)
# Every billing endpoint, including reading the status, is for admins only.
# With Stripe configured (billing.configured()), every change goes through Stripe and webhooks keep
# the organization in sync. Without it, and only in local development, a "not connected" mode records
# the plan but charges nothing, so the screens can be tried out.


def _add_months(dt: datetime, months: int) -> datetime:
    m = dt.month - 1 + months
    y, m = dt.year + m // 12, m % 12 + 1
    return dt.replace(year=y, month=m, day=min(dt.day, calendar.monthrange(y, m)[1]))


def _org(user: dict) -> dict:
    return users.one("SELECT * FROM organizations WHERE id=?", (user["org_id"],))


def _stripe(action):
    """Run a billing action. Stripe or network trouble becomes "502 Bad Gateway"; anything else is the request's fault."""
    try:
        return action()
    except billing.BillingError as problem:
        raise HTTPException(502 if problem.provider_fault else 409, str(problem)) from None


@router.get("/billing")
def billing_status(sync: bool = False, user: dict = Depends(admin)):
    connected = billing.configured()
    org = _org(user)
    if connected and sync and not user.get("is_demo"):
        rate_limiting.billing_actions_per_organization.check(str(user["org_id"]))
        _stripe(lambda: billing.sync_from_stripe(org))
        org = _org(user)
    if connected:
        mb = billing.money_back(org)
    else:
        started = org["subscription_started"]
        until = (
            (datetime.fromisoformat(started) + timedelta(days=site()["billing"]["money_back_days"]))
            if started
            else None
        )
        mb = dict(available=bool(until and until >= now()), until=iso(until) if until else None)
    return dict(
        plan=org["plan"],
        interval=org["billing_interval"],
        status=org["subscription_status"],
        active=org["subscription_status"] in billing.ACTIVE,
        current_period_end=org["current_period_end"],
        cancel_at_period_end=bool(org["cancel_at_period_end"]),
        money_back_until=mb["until"],
        money_back_available=mb["available"],
        payment_status=org["payment_status"],
        has_billing_account=bool(org["stripe_customer_id"]),
        payments_connected=connected,
        test_mode=connected and billing.test_mode(),
    )


class Subscribe(BaseModel):
    plan: str = Field(max_length=40)
    interval: str = Field(max_length=20)


def _check_plan(body: Subscribe) -> None:
    if body.plan not in {p["id"] for p in site()["billing"]["plans"]} or body.interval not in ("monthly", "yearly"):
        raise HTTPException(422, "Unknown plan or billing interval")


@router.post("/billing/checkout", dependencies=demo_off)
def checkout(body: Subscribe, user: dict = Depends(admin)):
    """Start a Stripe Checkout session for a new subscription; the browser is sent to the returned URL."""
    _check_plan(body)
    if not billing.configured():
        raise HTTPException(409, "Payments aren't connected")
    rate_limiting.billing_actions_per_organization.check(str(user["org_id"]))
    return {"url": _stripe(lambda: billing.create_checkout(_org(user), user, body.plan, body.interval))}


class PortalBody(BaseModel):
    plan: str | None = Field(default=None, max_length=40)
    interval: str | None = Field(default=None, max_length=20)


@router.post("/billing/portal", dependencies=demo_off)
def portal(body: PortalBody, user: dict = Depends(admin)):
    """Stripe Customer Portal: change plan (shows the prorated amount first), payment method, invoices."""
    if body.plan:
        _check_plan(Subscribe(plan=body.plan, interval=body.interval or ""))
    if not billing.configured():
        raise HTTPException(409, "Payments aren't connected")
    rate_limiting.billing_actions_per_organization.check(str(user["org_id"]))
    return {"url": _stripe(lambda: billing.create_portal(_org(user), body.plan, body.interval))}


@router.post("/billing/subscribe", dependencies=demo_off)
def subscribe(body: Subscribe, user: dict = Depends(admin)):
    """Not-connected mode, local development only: records the plan without charging.

    On a real site a plan can only start through Stripe Checkout, so nobody gets a paid plan for free
    because payments were not set up yet."""
    _check_plan(body)
    if billing.configured():
        raise HTTPException(409, "Use checkout: payments are connected")
    if not is_local_development():
        raise HTTPException(409, "Payments aren't available yet. Please try again later.")
    org = _org(user)
    start = now()
    end = _add_months(start, 1 if body.interval == "monthly" else 12)
    with users.conn() as c:
        c.execute(
            "UPDATE organizations SET plan=?, billing_interval=?, subscription_status='active', "
            "subscription_started=COALESCE(subscription_started, ?), current_period_end=?, cancel_at_period_end=0 "
            "WHERE id=?",
            (body.plan, body.interval, iso(start), iso(end), org["id"]),
        )
    return billing_status(user=user)


@router.post("/billing/cancel", dependencies=demo_off)
def cancel_subscription(user: dict = Depends(admin)):
    rate_limiting.billing_actions_per_organization.check(str(user["org_id"]))
    if billing.configured():
        _stripe(lambda: billing.set_cancel_at_period_end(_org(user), True))
    else:
        with users.conn() as c:
            c.execute(
                "UPDATE organizations SET cancel_at_period_end=1 WHERE id=? AND subscription_status='active'",
                (user["org_id"],),
            )
    return billing_status(user=user)


@router.post("/billing/resume", dependencies=demo_off)
def resume_subscription(user: dict = Depends(admin)):
    rate_limiting.billing_actions_per_organization.check(str(user["org_id"]))
    if billing.configured():
        _stripe(lambda: billing.set_cancel_at_period_end(_org(user), False))
    else:
        with users.conn() as c:
            c.execute("UPDATE organizations SET cancel_at_period_end=0 WHERE id=?", (user["org_id"],))
    return billing_status(user=user)


@router.post("/billing/refund", dependencies=demo_off)
def money_back_refund(user: dict = Depends(admin)):
    """Money-back guarantee: full refund of the first payment and immediate cancellation."""
    if not billing.configured():
        raise HTTPException(409, "Payments aren't connected")
    rate_limiting.billing_actions_per_organization.check(str(user["org_id"]))
    _stripe(lambda: billing.refund_and_cancel(_org(user)))
    return billing_status(user=user)


# ---------------------------------------------------------------- data import / sample data (admin)


@router.get("/import/templates/{name}.csv", response_class=PlainTextResponse)
def template(name: Annotated[str, Path(pattern=r"^[a-z_]{1,40}$")], user: dict = Depends(current_user)):
    if name not in data_import.TEMPLATES:
        raise HTTPException(404, "Unknown template")
    return PlainTextResponse(
        data_import.template_csv(name),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{name}.csv"'},
    )


class ImportFile(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    content_base64: str


class ImportBody(BaseModel):
    files: list[ImportFile] = Field(min_length=1, max_length=data_import.MAX_FILES)


@router.post("/import", dependencies=demo_off)
def import_data(body: ImportBody, user: dict = Depends(admin)):
    rate_limiting.data_loads_per_organization.check(str(user["org_id"]))
    try:
        summary = data_import.import_files(user["org_id"], [file.model_dump() for file in body.files])
    except data_import.ImportErrors as problems:
        raise HTTPException(
            422, {"message": "The import didn't run because of these problems:", "errors": problems.errors}
        ) from None
    except Exception:  # a damaged file, a wrong text encoding...
        log.exception("Import failed for organization %s", user["org_id"])  # details stay in the server log
        raise HTTPException(
            422,
            {
                "message": "Couldn't read the file(s). Check that they are valid .csv or .xlsx "
                "files saved as UTF-8, and try again.",
                "errors": [],
            },
        ) from None
    with users.conn() as c:
        c.execute("UPDATE organizations SET data_source='imported' WHERE id=?", (user["org_id"],))
    cache.invalidate_path(org_db_path(user["org_id"]))
    return summary


@router.post("/import/sample")
def load_sample(user: dict = Depends(admin)):
    """Replace the organization's planning data with the sample company (also clears signals and adjustments)."""
    rate_limiting.data_loads_per_organization.check(str(user["org_id"]))
    c = connect(org_db_path(user["org_id"]))
    sample_data.load(c)
    c.close()
    with users.conn() as c:
        c.execute("UPDATE organizations SET data_source='sample' WHERE id=?", (user["org_id"],))
    cache.invalidate_path(org_db_path(user["org_id"]))
    return {"ok": True}


# ---------------------------------------------------------------- organization export / deletion (admin)

# One fixed query per table. Table names are never read from the database or the request, and no SQL
# text is ever assembled from pieces, so nothing can be injected into these statements.
EXPORT_QUERIES = {
    "meta": "SELECT * FROM meta",
    "locations": "SELECT * FROM locations",
    "location_places": "SELECT * FROM location_places",
    "suppliers": "SELECT * FROM suppliers",
    "products": "SELECT * FROM products",
    "supplier_products": "SELECT * FROM supplier_products",
    "inventory": "SELECT * FROM inventory",
    "sales": "SELECT * FROM sales",
    "purchase_orders": "SELECT * FROM purchase_orders",
    "po_lines": "SELECT * FROM po_lines",
    "signals": "SELECT * FROM signals",
    "adjustments": "SELECT * FROM adjustments",
    "signal_runs": "SELECT * FROM signal_runs",
}


@router.get("/org/export", dependencies=demo_off)
def export_org(user: dict = Depends(admin)):
    rate_limiting.exports_per_user.check(str(user["id"]))
    c = connect(org_db_path(user["org_id"]))
    try:
        data = {table: rows(c, query) for table, query in EXPORT_QUERIES.items()}
    finally:
        c.close()
    data["members"] = users.many(
        "SELECT email, name, role, status, created_at FROM users WHERE org_id=?", (user["org_id"],)
    )
    return dict(exported_at=iso(now()), organization=user["org_name"], data=data)


class DeleteOrg(BaseModel):
    password: str = Field(max_length=passwords.MAX_LENGTH)
    confirm_name: str = Field(max_length=200)


@router.post("/org/delete", dependencies=demo_off)
def delete_org(body: DeleteOrg, user: dict = Depends(admin)):
    _require_own_password(user, body.password)
    if body.confirm_name.strip() != user["org_name"]:
        raise HTTPException(422, "Type the organization name exactly to confirm")
    # Stop billing first; if Stripe can't be reached, don't delete (the customer would keep being charged)
    _stripe(lambda: billing.cancel_for_deletion(_org(user)))
    with users.conn() as c:
        c.execute("DELETE FROM organizations WHERE id=?", (user["org_id"],))  # cascades to users, sessions, tokens
    delete_org_files(user["org_id"])  # the database and anything SQLite or an unfinished import left beside it
    cache.invalidate_path(org_db_path(user["org_id"]))
    return {"ok": True}


# ---------------------------------------------------------------- alerts


@router.post("/alerts/test", dependencies=demo_off)
def test_digest(user: dict = Depends(current_user)):
    rate_limiting.emails_per_recipient.check(f"test digests for user {user['id']}")
    stock_digest.send_digest(user, force=True)
    return {"ok": True, "to": user["email"]}
