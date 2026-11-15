"""Changing the planning data by hand after it was imported: products, supplier costs, stock counts and suppliers.

Admins and managers may change products, costs, suppliers and stock counts; employees suggest a correction through a report (api/reports.py).
Every change works on the signed-in user's organization database, is refused in the read-only preview of an
import (api/dependencies.py), and clears the cached plan so forecasts and reorder advice use it straight away.
SKUs can't be changed here: imports match rows by SKU, so a changed SKU would come back as a new product.
Every query is a fixed statement with ? placeholders for values.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..database import get_conn, row
from ..planning import cache
from ..security import validation
from .dependencies import RowId, current_user, require

router = APIRouter(prefix="/api", dependencies=[Depends(current_user)])
editors = [Depends(require("admin", "manager"))]

MAX_MONEY = 10_000_000
MAX_QUANTITY = 1_000_000_000


class ProductEdit(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    price: float | None = Field(default=None, ge=0, le=MAX_MONEY)
    case_pack: int | None = Field(default=None, ge=1, le=100_000)
    primary_supplier_id: int | None = Field(default=None, ge=1, le=2_147_483_647)


@router.patch("/products/{product_id}", dependencies=editors)
def edit_product(product_id: RowId, body: ProductEdit):
    with get_conn() as c:
        product = row(c, "SELECT * FROM products WHERE id=?", (product_id,))
        if not product:
            raise HTTPException(404, "Product not found")
        if body.primary_supplier_id is not None and not row(
            c, "SELECT id FROM suppliers WHERE id=?", (body.primary_supplier_id,)
        ):
            raise HTTPException(422, "That supplier doesn't exist")
        new = {
            "name": validation.name(body.name, "Product name", 200) if body.name is not None else product["name"],
            "category": validation.name(body.category, "Category", 100)
            if body.category is not None
            else product["category"],
            "price": round(body.price, 4) if body.price is not None else product["price"],
            "case_pack": body.case_pack if body.case_pack is not None else product["case_pack"],
            "primary_supplier_id": body.primary_supplier_id or product["primary_supplier_id"],
        }
        c.execute(
            "UPDATE products SET name=?, category=?, price=?, case_pack=?, primary_supplier_id=? WHERE id=?",
            (new["name"], new["category"], new["price"], new["case_pack"], new["primary_supplier_id"], product_id),
        )
        updated = row(c, "SELECT * FROM products WHERE id=?", (product_id,))
    cache.invalidate()
    return updated


class CostEdit(BaseModel):
    unit_cost: float = Field(gt=0, le=MAX_MONEY)


@router.put("/products/{product_id}/costs/{supplier_id}", dependencies=editors)
def set_cost(product_id: RowId, supplier_id: RowId, body: CostEdit):
    """What a supplier charges for a product. Adds the supplier to the product's options if it wasn't one."""
    with get_conn() as c:
        if not row(c, "SELECT id FROM products WHERE id=?", (product_id,)):
            raise HTTPException(404, "Product not found")
        if not row(c, "SELECT id FROM suppliers WHERE id=?", (supplier_id,)):
            raise HTTPException(404, "Supplier not found")
        c.execute(
            "INSERT INTO supplier_products (supplier_id, product_id, unit_cost) VALUES (?, ?, ?) "
            "ON CONFLICT(supplier_id, product_id) DO UPDATE SET unit_cost=excluded.unit_cost",
            (supplier_id, product_id, round(body.unit_cost, 4)),
        )
    cache.invalidate()
    return {"ok": True}


class StockEdit(BaseModel):
    on_hand: int = Field(ge=0, le=MAX_QUANTITY)


def write_stock(c, product_id: int, location_id: int, on_hand: int) -> None:
    """Set the quantity on hand inside the caller's transaction. Raises LookupError(message) if the product or
    location doesn't exist. Used by the stock edit below and by applying an employee's report."""
    if not row(c, "SELECT id FROM products WHERE id=?", (product_id,)):
        raise LookupError("Product not found")
    if not row(c, "SELECT id FROM locations WHERE id=?", (location_id,)):
        raise LookupError("Location not found")
    c.execute(
        "INSERT INTO inventory (product_id, location_id, on_hand) VALUES (?, ?, ?) "
        "ON CONFLICT(product_id, location_id) DO UPDATE SET on_hand=excluded.on_hand",
        (product_id, location_id, on_hand),
    )


def write_stock(c, product_id: int, location_id: int, on_hand: int) -> None:
    """Set the quantity on hand inside the caller's transaction. Raises LookupError(message) if the product or
    location doesn't exist. Used by the stock edit below and by applying an employee's report."""
    if not row(c, "SELECT id FROM products WHERE id=?", (product_id,)):
        raise LookupError("Product not found")
    if not row(c, "SELECT id FROM locations WHERE id=?", (location_id,)):
        raise LookupError("Location not found")
    c.execute(
        "INSERT INTO inventory (product_id, location_id, on_hand) VALUES (?, ?, ?) "
        "ON CONFLICT(product_id, location_id) DO UPDATE SET on_hand=excluded.on_hand",
        (product_id, location_id, on_hand),
    )


@router.put("/inventory/{product_id}/{location_id}", dependencies=editors)
def set_stock(product_id: RowId, location_id: RowId, body: StockEdit):
    """Correct the quantity on hand after a stock count."""
    with get_conn() as c:
        try:
            write_stock(c, product_id, location_id, body.on_hand)
        except LookupError as missing:
            raise HTTPException(404, str(missing)) from None
    cache.invalidate()
    return {"ok": True, "on_hand": body.on_hand}


class SupplierEdit(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    country: str | None = Field(default=None, max_length=100)
    contact_email: str | None = Field(default=None, max_length=validation.EMAIL_MAX_LENGTH)
    quoted_lead_days: int | None = Field(default=None, ge=0, le=365)
    min_order_value: float | None = Field(default=None, ge=0, le=MAX_MONEY)


@router.patch("/suppliers/{supplier_id}", dependencies=editors)
def edit_supplier(supplier_id: RowId, body: SupplierEdit):
    with get_conn() as c:
        supplier = row(c, "SELECT * FROM suppliers WHERE id=?", (supplier_id,))
        if not supplier:
            raise HTTPException(404, "Supplier not found")
        email = supplier["contact_email"]
        if body.contact_email is not None:
            email = validation.email(body.contact_email) if body.contact_email.strip() else ""
        new = (
            validation.name(body.name, "Supplier name", 200) if body.name is not None else supplier["name"],
            validation.name(body.country, "Country", 100) if body.country is not None else supplier["country"],
            email,
            body.quoted_lead_days if body.quoted_lead_days is not None else supplier["quoted_lead_days"],
            round(body.min_order_value, 2) if body.min_order_value is not None else supplier["min_order_value"],
            supplier_id,
        )
        c.execute(
            "UPDATE suppliers SET name=?, country=?, contact_email=?, quoted_lead_days=?, min_order_value=? WHERE id=?",
            new,
        )
        updated = row(c, "SELECT * FROM suppliers WHERE id=?", (supplier_id,))
    cache.invalidate()
    return updated
