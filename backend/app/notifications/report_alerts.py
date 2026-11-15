"""Email admins and managers when a member sends a message (api/reports.py).

Recipients are the active admins and managers of the organization who have email alerts on, except the author.
A ceiling per organization per hour keeps a flood of messages from turning into a flood of emails.
"""

import html
import logging

from ..accounts import users
from ..config import site
from ..security import rate_limiting
from . import mailer

log = logging.getLogger("report_alerts")

CATEGORY_LABEL = {
    "shortage": "Shortage",
    "damage": "Damage or defect",
    "delay": "Delay",
    "price": "Price",
    "other": "Other",
}
REASON = (
    "You're receiving this because stock alert emails are turned on for your account and a team member sent a "
    "message to the managers. Turn them off with the unsubscribe link or in Settings."
)


def notify(report: dict) -> int:
    """Send the emails for a new message. Returns how many were sent."""
    try:
        rate_limiting.report_emails_per_organization.check(str(report["org_id"]))
    except rate_limiting.TooManyAttempts:
        log.warning("Report emails for organization %s are over the hourly limit", report["org_id"])
        return 0
    recipients = users.many(
        "SELECT id, email, unsubscribe_token FROM users WHERE org_id=? AND status='active' AND email_alerts=1 "
        "AND role IN ('admin', 'manager') AND id<>?",
        (report["org_id"], report["created_by"] or 0),
    )
    author = report["author"] or "A team member"
    label = CATEGORY_LABEL.get(report["category"], "Other")
    url = f"{site()['public_url']}/app/#/reports"
    subject = f"{site()['product_name']}: {label} reported by {author}"
    lines = [f"{author} sent a message ({label})."]
    if report["subject"]:
        lines.append(f"About: {report['subject']}")
    if report["proposed_on_hand"] is not None:
        lines.append(f"Counted on hand: {report['on_hand_before']} -> {report['proposed_on_hand']}")
    lines += ["", report["message"]]
    text = "\n".join(lines) + f"\n\nReview it: {url}"
    body = "".join(f"<p>{html.escape(line)}</p>" for line in lines if line) + (
        f"<p><a href='{url}'>Review the message</a></p>"
    )
    sent = 0
    for u in recipients:
        try:
            mailer.send(u["email"], subject, text, body, reason=REASON, unsubscribe_token=u["unsubscribe_token"])
            sent += 1
        except Exception:
            log.exception("Report email to user %s failed", u["id"])
    return sent
