"""Outgoing email.

With SMTP_HOST set, mail goes through that server (any provider: Postmark, SES, SendGrid SMTP...).

Without it, and only while the site runs on this computer for development, each message is written to
data/outbox/ as an .eml file instead (see `python -m app.notifications.outbox`). Those files contain
sign-in links, so on a real site nothing is ever written to disk: sending fails with EmailNotConfigured
until a mail server is set.

Every bulk/alert email carries a visible unsubscribe link, RFC 8058 one-click List-Unsubscribe
headers, and the sender's business name and postal address (CAN-SPAM / PECR).

Security:
- The connection to the mail server is always encrypted and its certificate is checked, so the SMTP
  password (the SMTP_PASSWORD secret) is never sent to an impostor.
- Callers pass the HTML body already built. Anything in it that came from a person or from data
  (names, product names, headlines) must be escaped with html.escape by the caller.
- Where the answer to a request must not show whether an email was sent (sign-up, forgotten password),
  callers use send_soon: the email leaves from a background thread, so the request takes the same time
  either way.
"""

import html
import logging
import queue
import smtplib
import ssl
import threading
from datetime import timedelta
from email.message import EmailMessage
from email.utils import make_msgid

from ..accounts.users import now
from ..config import RETENTION_DAYS, SMTP_HOST, SMTP_PORT, SMTP_USER, is_local_development, mail_sender, site
from ..database import DATA_DIR
from ..security import credentials

log = logging.getLogger("mailer")
OUTBOX = DATA_DIR / "outbox"
SMTP_TIMEOUT_SECONDS = 20
IMPLICIT_TLS_PORT = 465  # this port is encrypted from the first byte; other ports upgrade with STARTTLS
SEPARATOR = " \N{MIDDLE DOT} "  # shown between footer links


MAX_WAITING_EMAILS = 500  # emails queued by send_soon; beyond this new ones are dropped, not piled up


class EmailNotConfigured(Exception):
    """No mail server is set up, so the email could not be sent."""


def check_configured() -> None:
    """Raise EmailNotConfigured if email cannot leave this server at all."""
    if not SMTP_HOST and not is_local_development():
        log.error("An email could not be sent because no mail server is set (SMTP_HOST)")
        raise EmailNotConfigured


def _footer_text(unsubscribe_url: str | None, reason: str) -> str:
    business = site()["business"]
    lines = ["", "--", reason]
    if unsubscribe_url:
        lines += [
            f"Unsubscribe: {unsubscribe_url}",
            f"Manage email preferences: {site()['public_url']}/#/settings/profile",
        ]
    lines += [
        f"{business['legal_name']}, {business['address']}",
        f"Privacy policy: {site()['public_url']}/#/legal/privacy",
    ]
    return "\n".join(lines)


def _footer_html(unsubscribe_url: str | None, reason: str) -> str:
    business = site()["business"]
    url = site()["public_url"]
    links = ""
    if unsubscribe_url:
        links = (
            f'<a href="{html.escape(unsubscribe_url)}">Unsubscribe</a>{SEPARATOR}'
            f'<a href="{url}/#/settings/profile">Manage email preferences</a>{SEPARATOR}'
        )
    return (
        f'<hr style="border:0;border-top:1px solid #ddd;margin:24px 0 12px">'
        f'<p style="color:#555;font-size:12px;line-height:1.5">{html.escape(reason)}<br>{links}'
        f'<a href="{url}/#/legal/privacy">Privacy policy</a><br>'
        f"{html.escape(business['legal_name'])}, {html.escape(business['address'])}</p>"
    )


def _deliver(message: EmailMessage) -> None:
    """Hand the message to the configured mail server over an encrypted, verified connection."""
    tls = ssl.create_default_context()
    if SMTP_PORT == IMPLICIT_TLS_PORT:
        server = smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=SMTP_TIMEOUT_SECONDS, context=tls)
    else:
        server = smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=SMTP_TIMEOUT_SECONDS)
    with server:
        if SMTP_PORT != IMPLICIT_TLS_PORT:
            server.starttls(context=tls)  # fails, instead of sending in the clear, if the server can't encrypt
        if SMTP_USER:
            server.login(SMTP_USER, credentials.get("SMTP_PASSWORD").reveal())
        server.send_message(message)


def send(
    to: str, subject: str, text: str, html_body: str | None = None, *, reason: str, unsubscribe_token: str | None = None
) -> None:
    """Send one email. Pass `unsubscribe_token` for any non-transactional email (alerts, digests)."""
    url = site()["public_url"]
    unsubscribe_page = f"{url}/#/unsubscribe/{unsubscribe_token}" if unsubscribe_token else None

    message = EmailMessage()
    message["From"] = mail_sender()
    message["To"] = to
    message["Subject"] = " ".join(subject.split())  # a subject is one line
    message["Message-ID"] = make_msgid()
    if unsubscribe_token:
        message["List-Unsubscribe"] = f"<{url}/api/email/one-click/{unsubscribe_token}>"
        message["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    message.set_content(text + "\n" + _footer_text(unsubscribe_page, reason))
    if html_body:
        message.add_alternative(
            f'<div style="font-family:system-ui,-apple-system,Segoe UI,sans-serif;font-size:14px;color:#111">'
            f"{html_body}{_footer_html(unsubscribe_page, reason)}</div>",
            subtype="html",
        )

    check_configured()
    if SMTP_HOST:
        _deliver(message)
        log.info("Sent an email")
    else:
        OUTBOX.mkdir(parents=True, exist_ok=True)
        path = OUTBOX / f"{now().strftime('%Y%m%d-%H%M%S-%f')}.eml"
        path.write_bytes(bytes(message))
        log.warning("No mail server is set, so the email was saved to %s", path)


# ---------------------------------------------------------------- sending without making the request wait

_waiting: queue.Queue = queue.Queue(maxsize=MAX_WAITING_EMAILS)
_sender_started = threading.Lock()
_sender: threading.Thread | None = None


def _send_waiting_emails() -> None:
    while True:
        arguments, options = _waiting.get()
        try:
            send(*arguments, **options)
        except Exception:
            log.exception("A queued email could not be sent")  # the message itself is never logged
        finally:
            _waiting.task_done()


def send_soon(*arguments, **options) -> None:
    """Like send, but returns at once and delivers from a background thread.

    Raises EmailNotConfigured straight away if email cannot work at all. Later delivery problems are
    logged, because the request has already been answered."""
    global _sender
    check_configured()
    with _sender_started:
        if _sender is None or not _sender.is_alive():
            _sender = threading.Thread(target=_send_waiting_emails, name="email-sender", daemon=True)
            _sender.start()
    try:
        _waiting.put_nowait((arguments, options))
    except queue.Full:
        log.error("Too many emails are waiting to be sent, so one was dropped")


def wait_until_sent() -> None:
    """Block until every email queued by send_soon has been handled. Used by tests and command-line tools."""
    _waiting.join()


def purge_outbox() -> None:
    """Delete development emails older than the retention period."""
    if not OUTBOX.exists():
        return
    cutoff = (now() - timedelta(days=RETENTION_DAYS["outbox"])).timestamp()
    for saved in OUTBOX.glob("*.eml"):
        if saved.stat().st_mtime < cutoff:
            saved.unlink()
