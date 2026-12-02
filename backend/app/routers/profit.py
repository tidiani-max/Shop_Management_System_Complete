"""Bénéfice: real profit per product and per period (owner only).
Only sale lines whose purchase price is KNOWN are counted in the profit. Everything else is reported as
'prix d'achat manquant' and its sales amount is shown separately (never a fake or estimated profit)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import security
from ..db import get_db
from ..models import Expense, Invoice, InvoiceLine, Product, User
from ..services.finance import local_tz, range_bounds, resolve_period
from pydantic import BaseModel, Field
from ..errors import ApiError
from ..services import audit
from ..services.units import ZERO, D, q2

router = APIRouter(tags=["profit"])
owner_only = security.require_roles(security.OWNER)


@router.get("/reports/profit")
def profit(period: str | None = None, date_from: date | None = None, date_to: date | None = None,
           
           db: Session = Depends(get_db), user: User = Depends(owner_only)):
    d_from, d_to = resolve_period(period, date_from, date_to)
    a, b = range_bounds(d_from, d_to)
    tz = local_tz()
    days = (d_to - d_from).days + 1
    gran = "hour" if days <= 1 else ("day" if days <= 62 else "month")

    def bucket(ts) -> str:
        loc = ts.astimezone(tz)
        if gran == "hour":
            return f"{loc:%H}h"
        return loc.strftime("%Y-%m-%d" if gran == "day" else "%Y-%m")

    series: dict[str, dict] = {}

    def srow(k: str) -> dict:
        return series.setdefault(k, {"label": k, "revenue": ZERO, "profit": ZERO, "unknown": ZERO, "expenses": ZERO})

    prods = {p.id: p for p in db.execute(select(Product)).scalars()}
    per: dict[tuple, dict] = {}
    inv_ids: set[int] = set()
    tot = {"revenue": ZERO, "rev_ok": ZERO, "cost": ZERO, "expenses": ZERO}

    q = (select(InvoiceLine, Invoice.created_at)
         .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
         .where(Invoice.status == "COMPLETED", Invoice.created_at >= a, Invoice.created_at < b)
         .order_by(InvoiceLine.id))
    for ln, created in db.execute(q):
        prod = prods.get(ln.product_id) if ln.product_id else None
        rev = ln.line_total
        cost, src = None, None
        if ln.cost_total > 0:
            cost, src = ln.cost_total, "snapshot"          # price known (catalog sale OR direct sale completed by owner)
        elif prod is not None and prod.cost > 0:
            cost, src = q2(ln.base_qty * prod.cost), "current"  # price entered later by the owner
        key = ("p", ln.product_id) if prod is not None else ("d", ln.label.strip().casefold())
        e = per.setdefault(key, {
            "product_id": prod.id if prod else None, "name": prod.name_fr if prod else ln.label.strip(),
            "direct": prod is None, "unit": prod.base_unit if prod else ln.unit_name, "qty": ZERO,
            "revenue": ZERO, "rev_ok": ZERO, "cost": ZERO, "uses_current": False,
            "current_cost": prod.cost if prod is not None and prod.cost > 0 else None})
        e["qty"] += ln.base_qty
        e["revenue"] += rev
        inv_ids.add(ln.invoice_id)
        tot["revenue"] += rev
        s = srow(bucket(created))
        s["revenue"] += rev
        if cost is not None:
            e["rev_ok"] += rev
            e["cost"] += cost
            e["uses_current"] = e["uses_current"] or src == "current"
            tot["rev_ok"] += rev
            tot["cost"] += cost
            s["profit"] += rev - cost
        else:
            s["unknown"] += rev

    for ex in db.execute(select(Expense).where(Expense.created_at >= a, Expense.created_at < b)).scalars():
        tot["expenses"] += ex.amount
        srow(bucket(ex.created_at))["expenses"] += ex.amount

    products = []
    for e in sorted(per.values(), key=lambda x: x["revenue"], reverse=True):
        unknown = e["revenue"] - e["rev_ok"]
        status = "OK" if unknown == 0 else ("MISSING" if e["rev_ok"] == 0 else "PARTIAL")
        pr = e["rev_ok"] - e["cost"]
        products.append({
            "product_id": e["product_id"], "name": e["name"], "direct": e["direct"], "unit": e["unit"],
            "qty": str(e["qty"]), "revenue": str(e["revenue"]), "revenue_unknown": str(unknown),
            "cost": str(e["cost"]) if e["rev_ok"] > 0 else None,
            "profit": str(pr) if e["rev_ok"] > 0 else None,
            "margin_pct": str((pr / e["rev_ok"] * 100).quantize(Decimal("0.1"))) if e["rev_ok"] > 0 else None,
            "status": status, "uses_current_cost": e["uses_current"],
            "current_cost": None if e["current_cost"] is None else str(e["current_cost"])})

    profit_total = tot["rev_ok"] - tot["cost"]
    return {
        "period": {"from": d_from.isoformat(), "to": d_to.isoformat(), "granularity": gran},
        "totals": {
            "invoices": len(inv_ids), "revenue": str(tot["revenue"]), "revenue_calculable": str(tot["rev_ok"]),
            "revenue_unknown": str(tot["revenue"] - tot["rev_ok"]), "cost": str(tot["cost"]),
            "profit": str(profit_total), "expenses": str(tot["expenses"]),
            "net_after_expenses": str(profit_total - tot["expenses"]),
        },
        "series": [{k: (v if k == "label" else str(v)) for k, v in series[key].items()} for key in sorted(series)],
        "products": products,
    }

def pending_direct_groups(db: Session) -> list[dict]:
    """One entry per direct-sale line without purchase price, so each sale gets its own price (prices change over time)."""
    out = []
    q = (select(InvoiceLine, Invoice).join(Invoice, Invoice.id == InvoiceLine.invoice_id)
         .where(Invoice.status == "COMPLETED", InvoiceLine.product_id.is_(None))
         .order_by(Invoice.id.desc()))
    for ln, inv in db.execute(q):
        if ln.cost_total > 0:
            continue
        out.append({"label": ln.label.strip(), "unit": ln.unit_name, "qty": ln.unit_qty,
                    "revenue": ln.line_total, "line_ids": [ln.id],
                    "receipt_no": inv.receipt_no, "created_at": inv.created_at.isoformat()})
    return out

@router.get("/reports/pending-costs")
def pending_costs(db: Session = Depends(get_db), user: User = Depends(owner_only)):
    return [{**g, "qty": str(g["qty"]), "revenue": str(g["revenue"])} for g in pending_direct_groups(db)]


class DirectCostIn(BaseModel):
    unit_cost: str | int | float
    line_ids: list[int] = Field(min_length=1)


@router.post("/reports/pending-costs")
def set_direct_cost(body: DirectCostIn, db: Session = Depends(get_db), user: User = Depends(owner_only)):
    uc = q2(D(body.unit_cost, "prix d'achat"))
    if uc <= 0:
        raise ApiError(422, "INVALID_NUMBER", "Le prix d'achat doit être supérieur à 0.")
    n = 0
    for ln in db.execute(select(InvoiceLine).where(InvoiceLine.id.in_(body.line_ids))).scalars():
        if ln.product_id is None:
            ln.cost_total = q2(uc * ln.unit_qty)
            n += 1
    audit.log(db, user, "DIRECT_COST_SET", "invoice_line", None,
              details={"unit_cost": str(uc), "lines": body.line_ids})
    return {"updated": n}