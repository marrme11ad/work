"""Development helper: read the emails saved on this computer instead of being sent.

While no mail server is set (see mailer.py), sign-up, invitation and password-reset emails are written
to data/outbox/. Run from the backend folder:

    python -m app.notifications.outbox           the newest email: who it is for, its subject and its links
    python -m app.notifications.outbox 5         the newest five

It only reads files that are already on this computer and readable by you. It is not part of the web
application and cannot be reached from a browser.
"""

import email
import email.policy
import re
import sys

from ..security import log_safety
from .mailer import OUTBOX

LINK = re.compile(r"https?://[^\s<>\"']+")


def newest(count: int = 1) -> list[dict]:
    """The newest saved emails, newest first, each as {"to", "subject", "links"}."""
    saved = sorted(OUTBOX.glob("*.eml"), reverse=True)[:count] if OUTBOX.exists() else []
    emails = []
    for path in saved:
        message = email.message_from_bytes(path.read_bytes(), policy=email.policy.default)
        body = message.get_body(preferencelist=("plain",))
        text = body.get_content() if body else ""
        main_part = text.split("\n--\n")[0]  # the footer (unsubscribe, privacy policy) comes after "--"
        links = [link.rstrip(".,)") for link in LINK.findall(main_part)]
        emails.append({"to": str(message["To"]), "subject": str(message["Subject"]), "links": links})
    return emails


def show(count: int = 1) -> int:
    emails = newest(count)
    if not emails:
        print(f"No saved emails in {OUTBOX}.")
        return 1
    for saved in emails:
        print(f"To:      {log_safety.clean(saved['to'])}")
        print(f"Subject: {log_safety.clean(saved['subject'])}")
        for link in saved["links"]:
            print(f"Link:    {log_safety.clean(link, max_length=500)}")
        print()
    return 0


if __name__ == "__main__":
    wanted = sys.argv[1] if len(sys.argv) > 1 else "1"
    sys.exit(show(int(wanted)) if wanted.isdigit() and 0 < int(wanted) <= 50 else print(__doc__) or 1)
