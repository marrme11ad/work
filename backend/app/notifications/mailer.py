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
  the caller sends from a background worker (see deferred.py), so the request takes the same time
  either way. It calls check_configured first, to fail at once if email cannot work at all.
"""

import html
import logging
import secrets
import smtplib
import ssl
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


class EmailNotSent(Exception):
    """The email did not leave. The API answers "503 Service Unavailable" (see main.py)."""


class EmailNotConfigured(EmailNotSent):
    """No mail server is set up, so no email can be sent at all."""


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
            f"Manage email preferences: {site()['public_url']}/app/#/settings/profile",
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
            f'<a href="{url}/app/#/settings/profile">Manage email preferences</a>{SEPARATOR}'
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
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=SMTP_TIMEOUT_SECONDS, context=tls) as server:
            _log_in_and_send(server, message)
    else:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=SMTP_TIMEOUT_SECONDS) as server:
            server.starttls(context=tls)  # fails, instead of sending in the clear, if the server can't encrypt
            _log_in_and_send(server, message)


def _log_in_and_send(server: smtplib.SMTP, message: EmailMessage) -> None:
    """Only called once the connection is encrypted, so the password never travels in the clear."""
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
        try:
            _deliver(message)
        except (OSError, smtplib.SMTPException) as problem:
            # Only the kind of problem is logged: the full error can contain the recipient's address
            log.error("The mail server did not take an email (%s)", type(problem).__name__)
            raise EmailNotSent from None
        log.info("Sent an email")
    else:
        OUTBOX.mkdir(parents=True, exist_ok=True)
        # Named by time, so the newest sorts last. The random part keeps two emails saved at the same moment apart:
        # on Windows the clock moves in steps of about 16 milliseconds, so that happens often there.
        path = OUTBOX / f"{now().strftime('%Y%m%d-%H%M%S-%f')}-{secrets.token_hex(4)}.eml"
        with open(path, "xb") as saved:  # "x": never overwrite another email
            saved.write(bytes(message))
        log.warning("No mail server is set, so the email was saved to %s", path)


def purge_outbox() -> None:
    """Delete development emails older than the retention period."""
    if not OUTBOX.exists():
        return
    cutoff = (now() - timedelta(days=RETENTION_DAYS["outbox"])).timestamp()
    for saved in OUTBOX.glob("*.eml"):
        if saved.stat().st_mtime < cutoff:
            saved.unlink()
