"""Products (multi-unit), customers, suppliers.
Staff may CREATE products (initial price/cost) and receive stock; changing an existing
product (price, cost, units) is OWNER + admin password only."""

from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import security
from ..db import get_db
from ..errors import ApiError
from ..models import (Customer, InvoiceLine, Product, ProductUnit, StockMovement, StockReceipt, Supplier,
                      User)
from ..services import audit
from ..services.units import UNIT_PRESETS, D, q2, q3, validate_unit_defs

router = APIRouter(tags=["catalog"])
owner_only = security.require_roles(security.OWNER)
staff = security.require_roles(security.OWNER, security.WORKER)


def _clean_opt_str(val: str | None) -> str | None:
    if val is None:
        return None
    cleaned = val.strip()
    return cleaned if cleaned else None


class UnitIn(BaseModel):
    name: str
    factor: str | int | float
    price: str | int | float | None = None


class ProductIn(BaseModel):
    name_fr: str = Field(min_length=1, max_length=160)
    name_ar: str | None = None
    brand: str | None = None
    category: str | None = None
    barcode: str | None = None
    base_unit: str = "Unité"
    price: str | int | float
    cost: str | int | float = 0
    units: list[UnitIn] = []
    initial_stock: str | int | float | None = None
    initial_stock_unit: str | None = (
        None  # e.g. "Carton": 5 cartons -> converted to base units
    )
    initial_unit_cost: str | int | float | None = None
    supplier_id: int | None = None
    pay_method: str | None = None
    paid_amount: str | int | float | None = None
    low_stock_threshold: str | int | float = 5
    color: str | None = None
    image_url: str | None = None
    admin_password: str | None = None


class ProductPatch(BaseModel):
    name_fr: str | None = None
    name_ar: str | None = None
    brand: str | None = None
    category: str | None = None
    barcode: str | None = None
    price: str | int | float | None = None
    cost: str | int | float | None = None
    units: list[UnitIn] | None = None
    low_stock_threshold: str | int | float | None = None
    active: bool | None = None
    color: str | None = None
    image_url: str | None = None
    admin_password: str | None = None


def product_out(p: Product, *, show_cost: bool) -> dict:
    out = {
        "id": p.id,
        "name_fr": p.name_fr,
        "name_ar": p.name_ar,
        "brand": p.brand,
        "category": p.category,
        "barcode": p.barcode,
        "base_unit": p.base_unit,
        "price": str(p.price),
        "stock_qty": str(p.stock_qty),
        "low_stock_threshold": str(p.low_stock_threshold),
        "color": p.color,
        "image_url": p.image_url,
        "active": p.active,
        "units": [
            {"name": p.base_unit, "factor": "1", "price": str(p.price), "base": True}
        ]
        + [
            {
                "name": u.name,
                "factor": str(u.factor),
                "price": str(
                    u.price if u.price is not None else q2(p.price * u.factor)
                ),
                "base": False,
                "fixed_price": str(u.price) if u.price is not None else None,
            }
            for u in p.units
        ],
    }
    if show_cost:
        out["cost"] = str(p.cost)
    return out


@router.get("/meta/unit-presets")
def unit_presets(user: User = Depends(staff)):
    return {"presets": UNIT_PRESETS, "custom_allowed": True}


@router.get("/products")
def list_products(
    q: str | None = None,
    active_only: bool = True,
    db: Session = Depends(get_db),
    user: User = Depends(staff),
):
    stmt = select(Product).order_by(Product.name_fr)
    if active_only:
        stmt = stmt.where(Product.active == True)  # noqa: E712
    rows = db.execute(stmt).scalars().all()
    if q:
        ql = q.lower()
        rows = [
            p
            for p in rows
            if ql in p.name_fr.lower()
            or ql in (p.name_ar or "").lower()
            or ql in (p.brand or "").lower()
            or ql == (p.barcode or "")
        ]
    return [product_out(p, show_cost=user.role == "OWNER") for p in rows]

@router.post("/products")
def create_product(
    body: ProductIn, db: Session = Depends(get_db), user: User = Depends(staff)
):
    """Owner AND workers can create a NEW product (with its first price/cost).
    Changing the price of an existing product stays owner + admin password (see update_product)."""
    price = q2(D(body.price, "prix"))
    cost = q2(D(body.cost, "coût"))
    if price < 0 or cost < 0:
        raise ApiError(422, "INVALID_NUMBER", "Prix/coût invalide.")
    if user.role != "OWNER" and cost > 0:
        raise ApiError(403, "WORKER_FORBIDDEN", "Le prix d'achat est réservé au propriétaire.")
    has_initial = body.initial_stock not in (None, "", 0, "0")
    if has_initial and user.role == "WORKER" and not user.can_receive_stock:
        raise ApiError(
            403, "WORKER_FORBIDDEN", "Réception de stock non autorisée pour ce compte."
        )
    # anti-fraud: a worker must not bypass the price rule by re-creating an existing product at another price
    name = body.name_fr.strip()
    brand = _clean_opt_str(body.brand)
    barcode = _clean_opt_str(body.barcode)
    dup = db.execute(select(Product).where(Product.active == True)).scalars().all()  # noqa: E712
    if any(x.name_fr.strip().lower() == name.lower() for x in dup):
        raise ApiError(409, "DUPLICATE_PRODUCT", "Un produit avec ce nom existe déjà.")
    if barcode and any((x.barcode or "") == barcode for x in dup):
        raise ApiError(409, "DUPLICATE_BARCODE", "Ce code-barres existe déjà.")
    defs = validate_unit_defs(body.base_unit, [u.model_dump() for u in body.units])
    p = Product(
    name_fr=name,
    name_ar=_clean_opt_str(body.name_ar),
    brand=brand,
    category=_clean_opt_str(body.category),
    barcode=barcode,
        base_unit=body.base_unit.strip(),
        price=price,
        cost=cost,
        stock_qty=Decimal("0"),
        low_stock_threshold=q3(D(body.low_stock_threshold)),
        color=body.color,
        image_url=(body.image_url or None),
    )
    p.units = [ProductUnit(**d) for d in defs]
    db.add(p)
    db.flush()
    audit.log(
        db,
        user,
        "PRODUCT_CREATED",
        "product",
        p.id,
        details={
            "name": p.name_fr,
            "brand": p.brand,
            "price": str(price),
            "cost": str(cost),
            "by_role": user.role,
        },
    )
    if has_initial:
        from ..services.stock import receive_stock

        receive_stock(
            db,
            user,
            p,
            body.initial_stock_unit or p.base_unit,
            body.initial_stock,
            unit_cost=body.initial_unit_cost,
            supplier_id=body.supplier_id,
            pay_method=body.pay_method,
            paid_amount=body.paid_amount,
            note="Stock initial",
            initial=True,
        )
    return product_out(p, show_cost=user.role == "OWNER")


@router.patch("/products/{pid}")
def update_product(
    pid: int,
    body: ProductPatch,
    db: Session = Depends(get_db),
    user: User = Depends(security.current_user),
):
    data = body.model_dump(exclude_unset=True)
    if user.role != "OWNER":
        raise ApiError(
            403,
            "WORKER_FORBIDDEN",
            "Seul le propriétaire peut modifier les produits et les prix.",
        )
    p = db.get(Product, pid)
    if not p:
        raise ApiError(404, "NOT_FOUND", "Produit introuvable.")

    # What REALLY changes? The admin password is needed only if price, cost or packagings change.
    new_price = q2(D(data["price"], "prix")) if data.get("price") is not None else None
    new_cost = q2(D(data["cost"], "coût")) if data.get("cost") is not None else None
    if (new_price is not None and new_price < 0) or (new_cost is not None and new_cost < 0):
        raise ApiError(422, "INVALID_NUMBER", "Prix/coût invalide.")
    new_defs = None
    if body.units is not None:
        new_defs = validate_unit_defs(p.base_unit, [u.model_dump() for u in body.units])
    price_changed = new_price is not None and new_price != p.price
    cost_changed = new_cost is not None and new_cost != p.cost
    units_changed = False
    if new_defs is not None:
        old = sorted((u.name.strip().casefold(), u.factor, u.price) for u in p.units)
        new = sorted((d["name"].strip().casefold(), d["factor"], d["price"]) for d in new_defs)
        units_changed = old != new
    if price_changed or cost_changed or units_changed:
        security.verify_admin_password(db, user, data.get("admin_password"))

    changes = {}
    if price_changed:
        changes["price"] = [str(p.price), str(new_price)]
        p.price = new_price
    if cost_changed:
        changes["cost"] = [str(p.cost), str(new_cost)]
        p.cost = new_cost
    if units_changed:
        changes["units"] = [f"{d['name']}={d['factor']}" for d in new_defs]
        p.units.clear()
        db.flush()
        p.units.extend(ProductUnit(**d) for d in new_defs)
    for f in ("name_fr", "name_ar", "brand", "category", "barcode", "color", "active", "image_url"):
        if f in data and data[f] is not None:
            if f == "name_fr" and isinstance(data[f], str):
                cleaned = data[f].strip()
                if not cleaned:
                    raise ApiError(422, "INVALID_NAME", "Le nom du produit est obligatoire.")
                setattr(p, f, cleaned)
            else:
                val = (
                    _clean_opt_str(data[f])
                    if f in ("name_ar", "brand", "category", "barcode") and isinstance(data[f], str)
                    else data[f]
                )
                setattr(p, f, val)
    if "low_stock_threshold" in data and data["low_stock_threshold"] is not None:
        p.low_stock_threshold = q3(D(data["low_stock_threshold"]))
    db.flush()
    if changes:
        audit.log(
            db,
            user,
            "PRODUCT_PRICE_CHANGED"
            if ("price" in changes or "cost" in changes)
            else "PRODUCT_UNITS_CHANGED",
            "product",
            p.id,
            details=changes,
        )
    return product_out(p, show_cost=True)


@router.delete("/products/{pid}")
def delete_product(
    pid: int,
    hard: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(owner_only),
):
    """hard=true: really erase the product if it was never used. If it has sales or stock history it is
    archived instead (hidden everywhere, history kept for reports and audit)."""
    p = db.get(Product, pid)
    if not p:
        raise ApiError(404, "NOT_FOUND", "Produit introuvable.")
    if hard:
        used = any(
            db.execute(select(col).where(ref == pid).limit(1)).first() is not None
            for col, ref in (
                (InvoiceLine.id, InvoiceLine.product_id),
                (StockMovement.id, StockMovement.product_id),
                (StockReceipt.id, StockReceipt.product_id),
            )
        )
        if not used:
            audit.log(
                db,
                user,
                "PRODUCT_DELETED",
                "product",
                p.id,
                details={"name": p.name_fr, "hard": True},
            )
            db.delete(p)
            db.flush()
            return {"ok": True, "mode": "deleted"}

    p.active = False
    audit.log(
        db,
        user,
        "PRODUCT_DEACTIVATED",
        "product",
        p.id,
        details={"name": p.name_fr, "hard_requested": hard},
    )
    return {"ok": True, "mode": "deactivated"}
class UnitAddIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    factor: str | int | float
    price: str | int | float | None = None


@router.post("/products/{pid}/units", status_code=201)
def add_unit(
    pid: int,
    body: UnitAddIn,
    db: Session = Depends(get_db),
    user: User = Depends(staff),
):
    """Staff may ADD a new packaging (e.g. Carton = 12 pieces). Only the OWNER may give it a fixed
    wholesale price; without one the price is base price x factor. Editing or removing existing
    packagings stays owner + admin password."""
    if body.price not in (None, "") and user.role != "OWNER":
        raise ApiError(403, "WORKER_FORBIDDEN", "Le prix de gros est réservé au propriétaire.")
    p = db.get(Product, pid)
    if not p or not p.active:
        raise ApiError(404, "NOT_FOUND", "Produit introuvable.")
    existing = [{"name": u.name, "factor": u.factor, "price": u.price} for u in p.units]
    defs = validate_unit_defs(
        p.base_unit,
        existing + [{"name": body.name, "factor": body.factor, "price": body.price}],
    )
    new = defs[-1]
    p.units.append(ProductUnit(**new))
    db.flush()
    db.refresh(p)
    audit.log(
        db,
        user,
        "PRODUCT_UNIT_ADDED",
        "product",
        p.id,
        details={
            "unit": new["name"],
            "factor": str(new["factor"]),
            "price": str(new["price"]) if new["price"] is not None else None,
            "by_role": user.role,
        },
    )
    return product_out(p, show_cost=user.role == "OWNER")


# ------------------------------------------------------- customers / suppliers
class PartyIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str | None = None


@router.get("/customers")
def list_customers(
    q: str | None = None, db: Session = Depends(get_db), user: User = Depends(staff)
):
    rows = (
        db.execute(
            select(Customer).where(Customer.active == True).order_by(Customer.name)
        )
        .scalars()
        .all()
    )  # noqa: E712
    if q:
        rows = [c for c in rows if q.lower() in c.name.lower() or q in (c.phone or "")]
    return [{"id": c.id, "name": c.name, "phone": c.phone} for c in rows]


@router.post("/customers")
def create_customer(
    body: PartyIn, db: Session = Depends(get_db), user: User = Depends(staff)
):
    c = Customer(name=body.name.strip(), phone=body.phone)
    db.add(c)
    db.flush()
    return {"id": c.id, "name": c.name, "phone": c.phone}


@router.get("/suppliers")
def list_suppliers(db: Session = Depends(get_db), user: User = Depends(staff)):
    return [
        {"id": s.id, "name": s.name, "phone": s.phone}
        for s in db.execute(
            select(Supplier).where(Supplier.active == True).order_by(Supplier.name)
        ).scalars()
    ]  # noqa: E712


@router.post("/suppliers")
def create_supplier(
    body: PartyIn, db: Session = Depends(get_db), user: User = Depends(owner_only)
):
    s = Supplier(name=body.name.strip(), phone=body.phone)
    db.add(s)
    db.flush()
    return {"id": s.id, "name": s.name, "phone": s.phone}