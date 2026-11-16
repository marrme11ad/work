"""Sign-up, sign-in, the demo, password reset and invitations.

How an account comes to exist:

1. Sign-up asks only for a company, a name and an email address, and emails a link to that address.
2. The link opens a page where the person chooses a password and accepts the terms. Only then does the
   account become active, which proves the address belongs to them. No password is ever stored for an
   address nobody has confirmed.

Invitations work the same way: an admin names an address, and the invited person sets their own password
from the emailed link.

Nobody can use these pages to find out who has an account. Sign-up and "forgot my password" give the
same answer for every address, and take the same time, because the handler only checks the input and
queues the real work (looking the address up, sending the email) for a background worker.

Tokens from emailed links are sent to the server in the request body, never in the address, so they do
not end up in access logs.
"""

import html
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .. import deferred
from ..accounts import demo, passwords, test_account, users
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
ADDRESS_HAS_ACCOUNT = (
    "This email address already has an account. Sign in to it instead. To join another team with this "
    "address, delete that account first (Settings > Privacy), or ask to be invited with a different address."
)
# Does the work of sign-up and password-reset requests after they have been answered (see the top of this
# file). Several threads, so that one request's email being sent never delays the next request's work:
# a delay like that could be measured from outside.
after_answering = deferred.Worker("account-requests", threads=4)


def _queue(job, *arguments) -> None:
    """Hand the real work of a request to the background worker, whatever that work turns out to be."""
    mailer.check_configured()  # fail now, the same way for every address, if email cannot work at all
    if not after_answering.run_soon(job, *arguments):
        raise HTTPException(503, "We're busy right now. Please try again in a minute.")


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


SIGNUP_LINK_DEAD = "This link is invalid or has expired. Sign up again to get a new one."


class Signup(BaseModel):
    company: str = NAME_FIELD
    name: str = NAME_FIELD
    email: str = EMAIL_FIELD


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


def _start_signup(company: str, name: str, email: str) -> None:
    """The real work of a sign-up request. Runs in the background, after the request was answered."""
    if users.has_account(email):
        _send_already_registered(email)
    else:
        _send_signup_link(users.start_signup(company, name, email), email)  # no password yet: can't sign in


@router.post("/signup")
def signup(body: Signup, request: Request):
    """Step 1: email a link to finish signing up. Answers the same way for every address."""
    email = validation.email(body.email)
    company = validation.name(body.company, "Company name")
    name = validation.name(body.name)
    rate_limiting.signup_per_address.check(client_address(request))
    rate_limiting.emails_per_recipient.check(email)
    _queue(_start_signup, company, name, email)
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
        raise HTTPException(400, SIGNUP_LINK_DEAD)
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


def _activate(token: str, purpose: str, password: str, dead_link: str, name: str | None = None) -> dict:
    """Make the person a link belongs to an active user with this password. The link works once."""
    try:
        return users.activate_from_link(token, purpose, passwords.hash_password(password), name)
    except users.LinkInvalid:
        raise HTTPException(400, dead_link) from None
    except users.AddressHasAccount:
        raise HTTPException(409, ADDRESS_HAS_ACCOUNT) from None


@router.post("/finish-signup")
def finish_signup(body: FinishSignup, request: Request, response: Response):
    """Step 2: the person who received the link chooses a password, and the account becomes active."""
    rate_limiting.emailed_links_per_address.check(client_address(request))
    _check_agreements(body.accept_terms, body.confirm_age)
    _check_password(body.password)
    _pending_signup(body.token)  # a dead link is refused here, before the slow password hashing
    person = _activate(body.token, "signup", body.password, SIGNUP_LINK_DEAD)
    _record_signup_consents(person["id"])
    delete_org_files(person["org_id"])  # never start from a leftover file
    c = connect(org_db_path(person["org_id"]))
    sample_data.load(c)  # start with sample data so the app is explorable; replace it via Settings > Data import
    c.close()
    set_session_cookie(response, users.create_session(person["id"]))
    return _signed_in_user(person["id"])


# ---------------------------------------------------------------- sign-in and sign-out


class Login(BaseModel):
    email: str = EMAIL_FIELD
    password: str = PASSWORD_FIELD


@router.post("/login")
def login(body: Login, request: Request, response: Response):
    email = body.email.strip().lower()
    rate_limiting.login_per_address.check(client_address(request))
    rate_limiting.login_per_account.check(email)
    if test_account.ENABLED and email == test_account.LOGIN:
        test_account.ensure()  # made on first use, since the data folder may have been emptied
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


@router.post("/test-account")
def sign_in_to_test_account(request: Request, response: Response):
    """Sign in to the shared test account without a password (see accounts/test_account.py).

    Off unless SCM_TEST_ACCOUNT=1. Everyone who uses it shares one account, so it is only for a site without
    real customers. A visitor who is signed in to another account is signed out of it first."""
    if not test_account.ENABLED:
        raise HTTPException(404, "The test account is turned off")
    rate_limiting.login_per_address.check(client_address(request))
    if (token := request.cookies.get(SESSION_COOKIE)) and (user := users.user_for_session(token)):
        users.end_session(token)
        if user["is_demo"]:
            demo.end(user["org_id"])
    set_session_cookie(response, users.create_session(test_account.ensure()))
    return {"ok": True}


# ---------------------------------------------------------------- password reset


class Forgot(BaseModel):
    email: str = EMAIL_FIELD


def _send_reset_link(email: str) -> None:
    """The real work of a "forgot my password" request. Runs in the background, after the request was answered."""
    user = users.one("SELECT id, email FROM users WHERE email=? AND status='active'", (email,))
    if not user:
        return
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


@router.post("/forgot")
def forgot(body: Forgot, request: Request):
    """Email a reset link if the address has an account. Answers the same way for every address."""
    email = validation.email(body.email)
    rate_limiting.public_forms_per_address.check(client_address(request))
    rate_limiting.emails_per_recipient.check(email)
    _queue(_send_reset_link, email)
    return {"ok": True}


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


INVITATION_DEAD = "This invitation is invalid or has expired. Ask your admin to send a new one."


@router.post("/invitation")
def invitation_info(body: LinkToken, request: Request):
    """What the join page shows: who invited this address, and to which team."""
    rate_limiting.emailed_links_per_address.check(client_address(request))
    invitation = users.peek_token(body.token, "invite")
    invited = invitation and users.one(
        "SELECT u.email, u.role, u.status, o.name AS org_name FROM users u "
        "JOIN organizations o ON o.id=u.org_id WHERE u.id=?",
        (invitation["user_id"],),
    )
    if not invited or invited["status"] != "invited":
        raise HTTPException(404, INVITATION_DEAD)
    # Shown only to someone who holds the link from the invitation email, that is, the address's owner
    return dict(
        email=invited["email"],
        role=invited["role"],
        org_name=invited["org_name"],
        already_has_account=users.has_account(invited["email"]),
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
    if not users.peek_token(body.token, "invite"):  # a dead link is refused before the slow password hashing
        raise HTTPException(400, INVITATION_DEAD)
    person = _activate(body.token, "invite", body.password, INVITATION_DEAD, name)
    _record_signup_consents(person["id"])
    set_session_cookie(response, users.create_session(person["id"]))
    return {"ok": True}
