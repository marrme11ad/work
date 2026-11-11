"""Sign-up, sign-in, the demo, password reset and invitations.

How an account comes to exist:

1. Sign-up asks only for a company, a name and an email address, and emails a link to that address.
   The answer is the same whether or not the address already has an account, so sign-up cannot be used
   to find out who is registered.
2. The link opens a page where the person chooses a password and accepts the terms. Only then does the
   account become active, which proves the address belongs to them. No password is ever stored for an
   address nobody has confirmed.

Invitations work the same way: an admin names an address, and the invited person sets their own password
from the emailed link.

Tokens from emailed links are sent to the server in the request body, never in the address, so they do
not end up in access logs.
"""

import html
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from ..accounts import demo, passwords, users
from ..config import SESSION_COOKIE, TOKEN_HOURS, site
from ..database import connect, delete_org_files, org_db_path
from ..notifications import mailer
from ..planning import sample_data
from ..security import rate_limiting, validation
from ..security.rate_limiting import client_address
from .dependencies import clear_session_cookie, current_user, set_session_cookie

log = logging.getLogger("auth")
router = APIRouter(prefix="/api/auth")

EMAIL_FIELD = Field(max_length=validation.EMAIL_MAX_LENGTH)
PASSWORD_FIELD = Field(max_length=passwords.MAX_LENGTH)
NAME_FIELD = Field(min_length=1, max_length=validation.NAME_MAX_LENGTH)
TOKEN_FIELD = Field(min_length=8, max_length=200)
ACCOUNT_EMAIL = "You're receiving this because this email address was entered on our sign-up or sign-in page."


class LinkToken(BaseModel):
    """The token from an emailed link."""

    token: str = TOKEN_FIELD


def _check_password(password: str) -> None:
    if problem := passwords.problem(password):
        raise HTTPException(422, problem)


def _check_agreements(accept_terms: bool, confirm_age: bool) -> None:
    if not accept_terms:
        raise HTTPException(422, "You need to accept the Terms of Service to continue")
    if not confirm_age:
        raise HTTPException(422, f"You must be at least {site()['min_age']} to continue")


def _record_signup_consents(user_id: int) -> None:
    versions = site()["legal_versions"]
    users.record_consent("terms", True, versions["terms"], user_id=user_id)
    users.record_consent("privacy_notice_acknowledged", True, versions["privacy"], user_id=user_id)
    users.record_consent("age_confirmed", True, f"{site()['min_age']}+", user_id=user_id)


def _signed_in_user(user_id: int) -> dict:
    return users.public_user(
        users.one(
            "SELECT u.*, o.name AS org_name, o.data_source, o.is_demo FROM users u "
            "JOIN organizations o ON o.id=u.org_id WHERE u.id=?",
            (user_id,),
        )
    )


# ---------------------------------------------------------------- sign-up


class Signup(BaseModel):
    company: str = NAME_FIELD
    name: str = NAME_FIELD
    email: str = EMAIL_FIELD


def _is_unfinished_signup(user: dict) -> bool:
    """True for someone who asked to sign up but hasn't used their link yet (as opposed to a person an
    admin invited to an existing team): their organization has no active member."""
    active = users.one("SELECT COUNT(*) AS n FROM users WHERE org_id=? AND status='active'", (user["org_id"],))
    return user["status"] == "invited" and active["n"] == 0


def _send_signup_link(user_id: int, email: str) -> None:
    users.revoke_tokens("signup", user_id)  # only the newest link works
    link = f"{site()['public_url']}/#/finish-signup/{users.create_token('signup', user_id=user_id)}"
    product = site()["product_name"]
    mailer.send(
        email,
        f"Finish creating your {product} account",
        f"Someone, hopefully you, asked to create a {product} account with this email address.\n\n"
        f"To choose your password and finish, open this link within {TOKEN_HOURS['signup']} hours:\n\n{link}\n\n"
        f"If it wasn't you, ignore this email. No account is created unless the link is used.",
        f"<p>Someone, hopefully you, asked to create a {html.escape(product)} account with this email address.</p>"
        f"<p><a href='{link}'>Choose your password and finish</a> within {TOKEN_HOURS['signup']} hours.</p>"
        f"<p>If it wasn't you, ignore this email. No account is created unless the link is used.</p>",
        reason=ACCOUNT_EMAIL,
    )


def _send_invitation_reminder(email: str) -> None:
    product = site()["product_name"]
    mailer.send(
        email,
        f"You've already been invited to {product}",
        f"Someone, hopefully you, tried to create a {product} account with this email address. You have already "
        f"been invited to join a team there.\n\nLook for the invitation email, or ask the person who invited you "
        f"to send it again.\n\nIf it wasn't you, you can ignore this email. Nothing has changed.",
        reason=ACCOUNT_EMAIL,
    )


def _send_already_registered(email: str) -> None:
    url, product = site()["public_url"], site()["product_name"]
    mailer.send(
        email,
        f"You already have a {product} account",
        f"Someone, hopefully you, tried to create a {product} account with this email address, but it already "
        f"has one.\n\nSign in: {url}/#/login\nForgot your password? {url}/#/forgot\n\n"
        f"If it wasn't you, you can ignore this email. Nothing has changed.",
        f"<p>Someone, hopefully you, tried to create a {html.escape(product)} account with this email address, "
        f"but it already has one.</p><p><a href='{url}/#/login'>Sign in</a> or "
        f"<a href='{url}/#/forgot'>reset your password</a>.</p>"
        f"<p>If it wasn't you, you can ignore this email. Nothing has changed.</p>",
        reason=ACCOUNT_EMAIL,
    )


@router.post("/signup")
def signup(body: Signup, request: Request):
    """Step 1: email a link to finish signing up. Always answers the same way (see the top of this file)."""
    email = validation.email(body.email)
    company = validation.name(body.company, "Company name")
    name = validation.name(body.name)
    rate_limiting.signup_per_address.check(client_address(request))
    rate_limiting.emails_per_recipient.check(email)
    existing = users.one("SELECT id, org_id, status FROM users WHERE email=?", (email,))
    if existing is None:
        user_id = users.create_user(users.create_org(company), email, "admin", name)  # no password: can't sign in yet
        _send_signup_link(user_id, email)
    elif _is_unfinished_signup(existing):
        _send_signup_link(existing["id"], email)
    elif existing["status"] == "invited":
        _send_invitation_reminder(email)
    else:
        _send_already_registered(email)
    return {"ok": True}


def _pending_signup(token: str) -> dict:
    """The unfinished sign-up a link belongs to. Looking does not use the link up."""
    link = users.peek_token(token, "signup")
    pending = link and users.one(
        "SELECT u.id, u.org_id, u.email, u.name, u.status, o.name AS company FROM users u "
        "JOIN organizations o ON o.id=u.org_id WHERE u.id=?",
        (link["user_id"],),
    )
    if not pending or pending["status"] != "invited":
        raise HTTPException(400, "This link is invalid or has expired. Sign up again to get a new one.")
    return pending


@router.post("/signup-info")
def signup_info(body: LinkToken, request: Request):
    """What the finish-sign-up page shows: whose account this link will create."""
    rate_limiting.emailed_links_per_address.check(client_address(request))
    pending = _pending_signup(body.token)
    return {"email": pending["email"], "name": pending["name"], "company": pending["company"]}


class FinishSignup(BaseModel):
    token: str = TOKEN_FIELD
    password: str = PASSWORD_FIELD
    accept_terms: bool
    confirm_age: bool


@router.post("/finish-signup")
def finish_signup(body: FinishSignup, request: Request, response: Response):
    """Step 2: the person who received the link chooses a password, and the account becomes active."""
    rate_limiting.emailed_links_per_address.check(client_address(request))
    _check_agreements(body.accept_terms, body.confirm_age)
    _check_password(body.password)
    pending = _pending_signup(body.token)
    if not users.use_token(body.token, "signup"):  # the link works once
        raise HTTPException(400, "This link is invalid or has expired. Sign up again to get a new one.")
    with users.conn() as c:
        c.execute(
            "UPDATE users SET password_hash=?, status='active' WHERE id=? AND status='invited'",
            (passwords.hash_password(body.password), pending["id"]),
        )
    _record_signup_consents(pending["id"])
    delete_org_files(pending["org_id"])  # never start from a leftover file
    c = connect(org_db_path(pending["org_id"]))
    sample_data.load(c)  # start with sample data so the app is explorable; replace it via Settings > Data import
    c.close()
    set_session_cookie(response, users.create_session(pending["id"]))
    return _signed_in_user(pending["id"])


# ---------------------------------------------------------------- sign-in and sign-out


class Login(BaseModel):
    email: str = EMAIL_FIELD
    password: str = PASSWORD_FIELD


@router.post("/login")
def login(body: Login, request: Request, response: Response):
    email = body.email.strip().lower()
    rate_limiting.login_per_address.check(client_address(request))
    rate_limiting.login_per_account.check(email)
    user = users.one("SELECT * FROM users WHERE email=? AND status='active'", (email,))
    # verify() takes the same time whether or not the account exists, so timing reveals nothing
    if not passwords.verify(body.password, user["password_hash"] if user else None):
        raise HTTPException(401, "Email or password is incorrect")
    if passwords.needs_upgrade(user["password_hash"]):
        with users.conn() as c:
            c.execute(
                "UPDATE users SET password_hash=? WHERE id=?", (passwords.hash_password(body.password), user["id"])
            )
    set_session_cookie(response, users.create_session(user["id"]))  # a new session every time: none is reused
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, response: Response):
    if token := request.cookies.get(SESSION_COOKIE):
        user = users.user_for_session(token)
        users.end_session(token)
        if user and user["is_demo"]:
            demo.end(user["org_id"])
    clear_session_cookie(response)
    return {"ok": True}


@router.get("/me")
def me(user: dict = Depends(current_user)):
    return users.public_user(user)


# ---------------------------------------------------------------- demo


@router.post("/demo")
def start_demo(request: Request, response: Response):
    """Sign the visitor in to a fresh, private demo organization (see accounts/demo.py).

    This is the one place a session is given without a password. It is safe because the demo organization
    contains only made-up sample data, is separate from every real organization, cannot send email, take
    payment, invite people or import and export data, and is deleted after DEMO_HOURS."""
    if not demo.ENABLED:
        raise HTTPException(404, "The demo is turned off")
    if (token := request.cookies.get(SESSION_COOKIE)) and (user := users.user_for_session(token)):
        if not user["is_demo"]:
            raise HTTPException(409, "You're signed in. Sign out first to try the demo.")
        users.end_session(token)
        demo.end(user["org_id"])  # starting over replaces the previous demo
    rate_limiting.demo_per_address.check(client_address(request))
    rate_limiting.demo_overall.check("all visitors")
    try:
        token = demo.start()
    except demo.DemoUnavailable as unavailable:
        raise HTTPException(503, str(unavailable)) from None
    set_session_cookie(response, token, max_age=demo.DEMO_HOURS * 3600)
    return {"ok": True}


# ---------------------------------------------------------------- password reset


class Forgot(BaseModel):
    email: str = EMAIL_FIELD


@router.post("/forgot")
def forgot(body: Forgot, request: Request):
    email = body.email.strip().lower()
    rate_limiting.public_forms_per_address.check(client_address(request))
    rate_limiting.emails_per_recipient.check(email)
    user = users.one("SELECT * FROM users WHERE email=? AND status='active'", (email,))
    if user:
        users.revoke_tokens("reset", user["id"])  # only the newest link works
        link = f"{site()['public_url']}/#/reset/{users.create_token('reset', user_id=user['id'])}"
        mailer.send(
            user["email"],
            f"Reset your {site()['product_name']} password",
            f"Someone asked to reset the password for this account. If it was you, open this link "
            f"within 1 hour:\n\n{link}\n\nIf it wasn't you, ignore this email; your password won't change.",
            f"<p>Someone asked to reset the password for this account. If it was you, "
            f"<a href='{link}'>choose a new password</a> within 1 hour.</p>"
            f"<p>If it wasn't you, ignore this email; your password won't change.</p>",
            reason="You're receiving this because a password reset was requested for your account.",
        )
    return {"ok": True}  # same response either way, so this can't be used to discover accounts


class Reset(BaseModel):
    token: str = TOKEN_FIELD
    password: str = PASSWORD_FIELD


def _tell_owner_password_changed(user_id: int) -> None:
    """A notice to the account's own address, so a reset the owner didn't make doesn't go unnoticed."""
    owner = users.one("SELECT email FROM users WHERE id=?", (user_id,))
    url, product = site()["public_url"], site()["product_name"]
    try:
        mailer.send(
            owner["email"],
            f"Your {product} password was changed",
            f"The password for your {product} account was just changed, and every device was signed out.\n\n"
            f"If you did this, there's nothing more to do. If you didn't, reset it now: {url}/#/forgot",
            f"<p>The password for your {html.escape(product)} account was just changed, and every device was "
            f"signed out.</p><p>If you did this, there's nothing more to do. If you didn't, "
            f"<a href='{url}/#/forgot'>reset it now</a>.</p>",
            reason="You're receiving this because the password of your account was changed.",
        )
    except Exception:  # the password change itself has already succeeded
        log.exception("Couldn't send the password-changed notice")


@router.post("/reset")
def reset(body: Reset, request: Request):
    rate_limiting.emailed_links_per_address.check(client_address(request))
    _check_password(body.password)
    link = users.use_token(body.token, "reset")
    if not link:
        raise HTTPException(400, "This reset link is invalid or has expired. Request a new one.")
    with users.conn() as c:
        c.execute(
            "UPDATE users SET password_hash=? WHERE id=? AND status='active'",
            (passwords.hash_password(body.password), link["user_id"]),
        )
    users.revoke_tokens("reset", link["user_id"])  # any other reset link still in an inbox stops working
    users.end_all_sessions(link["user_id"])  # anyone signed in with the old password is signed out
    _tell_owner_password_changed(link["user_id"])
    return {"ok": True}


# ---------------------------------------------------------------- invitations


@router.post("/invitation")
def invitation_info(body: LinkToken, request: Request):
    """What the join page shows: who invited this address, and to which team."""
    rate_limiting.emailed_links_per_address.check(client_address(request))
    invitation = users.peek_token(body.token, "invite")
    if not invitation:
        raise HTTPException(404, "This invitation is invalid or has expired. Ask your admin to send a new one.")
    return users.one(
        "SELECT u.email, u.role, o.name AS org_name FROM users u JOIN organizations o ON o.id=u.org_id WHERE u.id=?",
        (invitation["user_id"],),
    )


class AcceptInvite(BaseModel):
    token: str = TOKEN_FIELD
    name: str = NAME_FIELD
    password: str = PASSWORD_FIELD
    accept_terms: bool
    confirm_age: bool


@router.post("/accept-invite")
def accept_invite(body: AcceptInvite, request: Request, response: Response):
    rate_limiting.emailed_links_per_address.check(client_address(request))
    _check_agreements(body.accept_terms, body.confirm_age)
    name = validation.name(body.name)
    _check_password(body.password)
    invitation = users.use_token(body.token, "invite")
    if not invitation:
        raise HTTPException(400, "This invitation is invalid or has expired")
    with users.conn() as c:
        c.execute(
            "UPDATE users SET name=?, password_hash=?, status='active' WHERE id=? AND status='invited'",
            (name, passwords.hash_password(body.password), invitation["user_id"]),
        )
    _record_signup_consents(invitation["user_id"])
    set_session_cookie(response, users.create_session(invitation["user_id"]))
    return {"ok": True}
