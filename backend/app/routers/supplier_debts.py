from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import security
from ..db import get_db
from ..models import SupplierDebt, SupplierPayment, utcnow

router = APIRouter(prefix="/finance/supplier-debts", tags=["supplier-debts"])
staff = security.require_roles(security.OWNER, security.WORKER)
owner_only = security.require_roles(security.OWNER)


class SupplierPaymentCreate(BaseModel):
    amount: Decimal
    method: str = "cash"
    note: Optional[str] = None


@router.get("")
def list_supplier_debts(
    supplier_id: Optional[int] = None,
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _user=Depends(staff),
):
    query = db.query(SupplierDebt)
    if supplier_id:
        query = query.filter(SupplierDebt.supplier_id == supplier_id)
    if status:
        query = query.filter(SupplierDebt.status == status)

    total_owed = (
        db.query(func.coalesce(func.sum(SupplierDebt.total_amount - SupplierDebt.paid_amount), 0))
        .filter(SupplierDebt.status.in_(["PENDING", "PARTIAL"]))
        .scalar()
    )

    total_count = query.count()
    items = (
        query.order_by(SupplierDebt.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )

    return {
        "total_owed": str(total_owed),
        "total": total_count,
        "page": page,
        "limit": limit,
        "items": [
            {
                "id": d.id,
                "supplier_id": d.supplier_id,
                "supplier_name": d.supplier.name if d.supplier else None,
                "receipt_id": d.receipt_id,
                "total_amount": str(d.total_amount),
                "paid_amount": str(d.paid_amount),
                "remaining_amount": str(d.total_amount - d.paid_amount),
                "status": d.status,
                "due_date": d.due_date.isoformat() if d.due_date else None,
                "created_at": d.created_at.isoformat(),
            }
            for d in items
        ],
    }


@router.post("/{debt_id}/payments")
def add_supplier_payment(
    debt_id: int,
    body: SupplierPaymentCreate,
    db: Session = Depends(get_db),
    user=Depends(owner_only),
):
    debt = db.query(SupplierDebt).filter(SupplierDebt.id == debt_id).first()
    if not debt:
        raise HTTPException(status_code=404, detail="Supplier debt not found")

    if debt.status == "PAID":
        raise HTTPException(status_code=400, detail="Debt is already fully paid")

    remaining = debt.total_amount - debt.paid_amount
    if body.amount <= 0 or body.amount > remaining:
        raise HTTPException(status_code=400, detail=f"Amount must be between 0.01 and {remaining}")

    user_id = getattr(user, "id", None) if not isinstance(user, dict) else user.get("id")
    pmt = SupplierPayment(
        supplier_debt_id=debt.id,
        amount=body.amount,
        method=body.method,
        user_id=user_id,
        note=body.note,
        created_at=utcnow() if callable(utcnow) else datetime.utcnow(),
    )
    db.add(pmt)

    debt.paid_amount += body.amount
    if debt.paid_amount >= debt.total_amount:
        debt.status = "PAID"
    else:
        debt.status = "PARTIAL"

    db.commit()
    db.refresh(debt)

    return {
        "id": pmt.id,
        "debt_id": debt.id,
        "amount": str(pmt.amount),
        "paid_amount": str(debt.paid_amount),
        "remaining_amount": str(debt.total_amount - debt.paid_amount),
        "status": debt.status,
    }