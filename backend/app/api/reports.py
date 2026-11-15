"""Messages from members to admins and managers: report a problem (shortage, damage, delay, price), optionally
with the quantity actually counted, and let a manager apply that count with one click.

Everyone may send a message and sees their own; admins and managers see all of the organization's messages and
decide them. The messages are stored centrally (accounts/reports.py), the stock itself in the organization's file.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from .. import deferred
from ..accounts import reports
from ..accounts.users import REPORT_CATEGORIES
from ..database import get_conn, row
from ..notifications import report_alerts
from ..planning import cache
from ..security import rate_limiting, validation
from .dependencies import RowId, current_user, no_demo, require
from .editing import MAX_QUANTITY, write_stock

router = APIRouter(prefix="/api", dependencies=[Depends(current_user)])
handlers = require("admin", "manager")
after_answering = deferred.Worker("report-emails", threads=2, max_waiting=200)
MAX_MESSAGE = 2000
MAX_ID = 2_147_483_647


class NewReport(BaseModel):
    category: str = Field(max_length=20)
    message: str = Field(max_length=MAX_MESSAGE)
    product_id: int | None = Field(default=None, ge=1, le=MAX_ID)
    location_id: int | None = Field(default=None, ge=1, le=MAX_ID)
    po_id: int | None = Field(default=None, ge=1, le=MAX_ID)
    proposed_on_hand: int | None = Field(default=None, ge=0, le=MAX_QUANTITY)


def _text(value: str, what: str, required: bool = True) -> str:
    """Several lines of ordinary text: line breaks are kept, other control characters are refused."""
    lines = [validation.name(line, what, MAX_MESSAGE) if line.strip() else "" for line in value.strip().splitlines()]
    text = "\n".join(lines)
    if required and not text:
        raise validation.InvalidInput(f"{what} is required")
    return text


@router.post("/reports", dependencies=[Depends(no_demo)])
def create_report(body: NewReport, user: dict = Depends(current_user)):
    if body.category not in REPORT_CATEGORIES:
        raise HTTPException(422, "Unknown category")
    if body.proposed_on_hand is not None and (body.product_id is None or body.location_id is None):
        raise HTTPException(422, "A counted quantity needs a product and a location")
    message = _text(body.message, "Message")
    rate_limiting.reports_per_user.check(str(user["id"]))
    parts, before = [], None
    with get_conn() as c:
        product = location = None
        if body.product_id is not None:
            product = row(c, "SELECT sku, name FROM products WHERE id=?", (body.product_id,))
            if not product:
                raise HTTPException(404, "Product not found")
            parts += [product["sku"], product["name"]]
        if body.location_id is not None:
            location = row(c, "SELECT name FROM locations WHERE id=?", (body.location_id,))
            if not location:
                raise HTTPException(404, "Location not found")
            parts.append(location["name"])
        if body.po_id is not None:
            if not row(c, "SELECT id FROM purchase_orders WHERE id=?", (body.po_id,)):
                raise HTTPException(404, "Order not found")
            parts.insert(0, f"PO #{body.po_id}")
        if product and location:
            current = row(
                c,
                "SELECT on_hand FROM inventory WHERE product_id=? AND location_id=?",
                (body.product_id, body.location_id),
            )
            before = current["on_hand"] if current else 0
    report = reports.create(
        user["org_id"],
        user["id"],
        body.category,
        message,
        product_id=body.product_id,
        location_id=body.location_id,
        po_id=body.po_id,
        subject=" · ".join(parts),
        proposed_on_hand=body.proposed_on_hand,
        on_hand_before=before,
    )
    after_answering.run_soon(report_alerts.notify, report)
    return report


@router.get("/reports")
def list_reports(
    status: Annotated[Literal["open", "closed", "all"], Query()] = "open", user: dict = Depends(current_user)
):
    only_user = None if user["role"] in ("admin", "manager") else user["id"]
    return reports.listing(user["org_id"], status, only_user)


@router.get("/reports/count")
def report_count(user: dict = Depends(current_user)):
    return {"open": reports.count_open(user["org_id"]) if user["role"] in ("admin", "manager") else 0}


def _claim(user: dict, report_id: int, status: str, reply: str) -> dict:
    try:
        return reports.claim(user["org_id"], report_id, status, reply, user["id"])
    except reports.NotFound:
        raise HTTPException(404, "Message not found") from None
    except reports.NotOpen:
        raise HTTPException(409, "Someone has already handled this message") from None


class Reply(BaseModel):
    reply: str = Field(default="", max_length=MAX_MESSAGE)


@router.post("/reports/{report_id}/apply", dependencies=[Depends(no_demo)])
def apply_report(report_id: RowId, body: Reply, user: dict = Depends(handlers)):
    """Set the stock to the counted quantity and mark the message applied."""
    reply = _text(body.reply, "Reply", required=False)
    found = _claim(user, report_id, "applied", reply)
    try:
        if found["proposed_on_hand"] is None or found["product_id"] is None or found["location_id"] is None:
            raise LookupError("This message has no counted quantity to apply")
        with get_conn() as c:
            write_stock(c, found["product_id"], found["location_id"], found["proposed_on_hand"])
    except LookupError as problem:
        reports.reopen(user["org_id"], report_id)
        raise HTTPException(409, str(problem)) from None
    cache.invalidate()
    return reports.get(user["org_id"], report_id)


class Close(BaseModel):
    outcome: Literal["resolved", "rejected"]
    reply: str = Field(default="", max_length=MAX_MESSAGE)


@router.post("/reports/{report_id}/close", dependencies=[Depends(no_demo)])
def close_report(report_id: RowId, body: Close, user: dict = Depends(handlers)):
    _claim(user, report_id, body.outcome, _text(body.reply, "Reply", required=False))
    return reports.get(user["org_id"], report_id)
