"""Daily stock-alert digest emails."""

import html
import logging
from datetime import date

from ..accounts import users
from ..config import site
from ..database import get_conn, org_db_path, rows, use_org
from ..planning import forecasting, inventory
from ..signals import store
from . import mailer

log = logging.getLogger("stock_digest")


ACTION = ("stockout", "critical", "reorder")
REASON = (
    "You're receiving this because daily stock alerts are turned on for your account. "
    "Turn them off with the unsubscribe link or in Settings."
)


def build_digest(org_id: int) -> dict | None:
    """Summary of what needs action for one organization, or None if nothing does."""
    use_org(org_id)
    recs = [r for r in inventory.recommendations() if r["status"] in ACTION]
    today = forecasting.as_of().isoformat()
    with get_conn() as c:
        overdue = rows(
            c,
            """SELECT po.id, s.name AS supplier, po.expected_date FROM purchase_orders po
                             JOIN suppliers s ON s.id=po.supplier_id
                             WHERE po.status='ordered' AND po.expected_date < ? ORDER BY po.expected_date""",
            (today,),
        )
    market = store.digest_items()
    if not recs and not overdue and not market:
        return None
    recs.sort(key=lambda r: (inventory.STATUS_ORDER[r["status"]], r["days_of_cover"] or 0))
    return dict(
        items=recs, overdue=overdue, order_value=sum(p["total"] for p in inventory.suggested_pos()), signals=market
    )


def send_digest(user: dict, force: bool = False) -> bool:
    digest = build_digest(user["org_id"])
    if not digest and not force:
        return False
    name = site()["product_name"]
    url = site()["public_url"]
    if not digest:
        text = (
            "Good news: nothing needs action today. All items are above their reorder points and no orders are overdue."
        )
        body = f"<p>{html.escape(text)}</p>"
        subject = f"{name}: nothing needs action today"
    elif not digest["items"] and not digest["overdue"]:
        n = len(digest["signals"])
        subject = f"{name}: {n} market & location signal{'' if n == 1 else 's'} to review"
        text = "Nothing in stock needs action today, but these market & location signals came up."
        body = f"<p>{html.escape(text)}</p>"
    else:
        counts = {s: sum(1 for r in digest["items"] if r["status"] == s) for s in ACTION}
        subject = f"{name}: {counts['stockout']} out of stock, {counts['critical'] + counts['reorder']} to reorder" + (
            f", {len(digest['overdue'])} overdue POs" if digest["overdue"] else ""
        )
        top = digest["items"][:10]
        lines = [
            f"- {r['name']} ({r['sku']}) at {r['location']}: {r['status']}, {r['on_hand']} on hand, "
            f"{r['days_of_cover'] if r['days_of_cover'] is not None else '-'} days left, suggested order {r['order_qty']}"
            for r in top
        ]
        text = (
            f"Stock alert summary for {user.get('org_name', '')}\n\n"
            f"Out of stock: {counts['stockout']}\nCritical: {counts['critical']}\nAt reorder point: {counts['reorder']}\n"
            f"Overdue purchase orders: {len(digest['overdue'])}\n"
            f"Suggested orders total: ${digest['order_value']:,.0f}\n\nMost urgent:\n"
            + "\n".join(lines)
            + f"\n\nReview and create purchase orders: {url}/app/#/orders"
        )
        cells = "".join(
            f"<tr><td style='padding:4px 8px'>{html.escape(r['name'])} <span style='color:#555'>{html.escape(r['sku'])}</span></td>"
            f"<td style='padding:4px 8px'>{html.escape(r['location'])}</td><td style='padding:4px 8px'>{html.escape(r['status'])}</td>"
            f"<td style='padding:4px 8px;text-align:right'>{r['on_hand']}</td>"
            f"<td style='padding:4px 8px;text-align:right'>{r['order_qty']}</td></tr>"
            for r in top
        )
        body = (
            f"<h2 style='font-size:18px'>Stock alert summary</h2>"
            f"<p><b>{counts['stockout']}</b> out of stock &middot; <b>{counts['critical']}</b> critical &middot; "
            f"<b>{counts['reorder']}</b> at reorder point &middot; <b>{len(digest['overdue'])}</b> overdue POs</p>"
            f"<table style='border-collapse:collapse;font-size:13px'><thead><tr>"
            f"<th style='text-align:left;padding:4px 8px'>Product</th><th style='text-align:left;padding:4px 8px'>Location</th>"
            f"<th style='text-align:left;padding:4px 8px'>Status</th><th style='padding:4px 8px'>On hand</th>"
            f"<th style='padding:4px 8px'>Suggested order</th></tr></thead><tbody>{cells}</tbody></table>"
            f"<p><a href='{url}/app/#/orders'>Review suggested orders (${digest['order_value']:,.0f})</a></p>"
        )
        if digest["signals"]:
            subject += f", {len(digest['signals'])} market signal{'' if len(digest['signals']) == 1 else 's'}"
    if digest and digest["signals"]:
        text += (
            "\n\nMarket & location signals:\n"
            + "\n".join(f"- {s['title']} ({s['severity']}): {s['summary']}" for s in digest["signals"])
            + f"\nReview and apply suggestions: {url}/app/#/signals"
        )
        body += (
            "<h3 style='font-size:15px;margin-top:20px'>Market &amp; location signals</h3><ul style='padding-left:18px'>"
            + "".join(
                f"<li style='margin-bottom:6px'><b>{html.escape(s['title'])}</b> "
                f"<span style='color:#555'>({html.escape(s['severity'])})</span><br>{html.escape(s['summary'])}</li>"
                for s in digest["signals"]
            )
            + f"</ul><p><a href='{url}/app/#/signals'>Review and apply suggestions</a></p>"
        )
    mailer.send(user["email"], subject, text, body, reason=REASON, unsubscribe_token=user["unsubscribe_token"])
    return True


def run_due_digests() -> int:
    today = date.today().isoformat()
    due = users.many(
        """SELECT u.*, o.name AS org_name FROM users u JOIN organizations o ON o.id=u.org_id
                             WHERE u.status='active' AND u.email_alerts=1
                               AND (u.last_digest_date IS NULL OR u.last_digest_date < ?)""",
        (today,),
    )
    sent = 0
    for u in due:
        if not org_db_path(u["org_id"]).exists():
            continue
        try:
            if send_digest(u):
                sent += 1
        except Exception:
            log.exception("Digest failed for user %s", u["id"])
            continue
        with users.conn() as c:
            c.execute("UPDATE users SET last_digest_date=? WHERE id=?", (today, u["id"]))
    return sent
