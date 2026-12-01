"""Stock receiving / adjustments. All quantities are stored in BASE units.

Every stock entry also gets a StockReceipt: who received it, which supplier, what it cost and whether it
is paid. The purchase price is OWNER-ONLY and never assumed: NULL = not entered yet (0 is NOT 'free')."""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy.orm import Session

from ..errors import ApiError
from ..models import Debt, Product, StockMovement, StockReceipt, Supplier, User, utcnow
from . import audit
from .finance import PAY_METHODS, add_ledger
from .units import ZERO, D, q2, q3, to_base


def _blend_cost(product: Product, old_stock: Decimal, base: Decimal, cost_base: Decimal) -> Decimal:
    """New average purchase cost per BASE unit. An unknown old cost (0) is never averaged in as 'free'."""
    old_stock = old_stock if old_stock > 0 else ZERO
    if product.cost <= 0 or old_stock <= 0:
        new_cost = cost_base
    else:
        new_cost = (old_stock * product.cost + base * cost_base) / (old_stock + base)
    return q2(new_cost) if q2(new_cost) == new_cost else new_cost.quantize(Decimal("0.0001"))


def _record_purchase(db: Session, user: User, product: Product, receipt: StockReceipt, uc: Decimal,
                     factor: Decimal, old_stock: Decimal, pay_method: str | None, paid_amount,
                     supplier_id: int | None) -> None:
    """OWNER only. Books the purchase price, the money paid, and the supplier debt for what is left unpaid."""
    base, uqty = receipt.qty_base, receipt.unit_qty
    cost_base = uc / factor
    total_cost = q2(uc * uqty)
    new_cost = _blend_cost(product, old_stock, base, cost_base)
    if q2(new_cost) != q2(product.cost):
        audit.log(db, user, "PRODUCT_COST_CHANGED", "product", product.id,
                  details={"old": str(product.cost), "new": str(new_cost), "via": "stock_receive"})
    product.cost = new_cost
    receipt.total_cost = total_cost
    receipt.supplier_id = supplier_id
    receipt.pay_method = pay_method
    paid, status = ZERO, "UNSET"
    if pay_method:
        if pay_method not in PAY_METHODS:
            raise ApiError(422, "INVALID_METHOD", "Mode de paiement invalide.")
        paid = total_cost if pay_method != "credit" else ZERO
        if paid_amount not in (None, ""):
            paid = q2(D(paid_amount, "montant payé"))
        if paid > total_cost or paid < 0:
            raise ApiError(422, "INVALID_AMOUNT", "Montant payé invalide.")
        owed = total_cost - paid
        if paid > 0:
            m = "cash" if pay_method == "credit" else pay_method
            add_ledger(db, m, -paid, "STOCK_PURCHASE", user, "stock_movement", receipt.movement_id,
                       f"Achat {product.name_fr}")
        if owed > 0:
            if not supplier_id:
                raise ApiError(422, "SUPPLIER_REQUIRED", "Fournisseur requis pour un achat à crédit.")
            debt = Debt(direction="PAYABLE", supplier_id=supplier_id, original_amount=owed, balance=owed,
                        note=f"Achat {product.name_fr}")
            db.add(debt)
            db.flush()
            receipt.debt_id = debt.id
        status = "PAID" if owed == 0 else ("CREDIT" if paid == 0 else "PARTIAL")
    receipt.paid_amount = paid
    receipt.status = status


def receive_stock(
    db: Session,
    user: User,
    product: Product,
    unit_name: str | None,
    qty,
    unit_cost=None,
    supplier_id: int | None = None,
    pay_method: str | None = None,
    paid_amount=None,
    note: str | None = None,
    initial: bool = False,
) -> StockMovement:
    """5 cartons of 12 packs -> +60 packs (base). Purchase price and supplier payment are OWNER-ONLY.
    A worker's receipt is saved as TO_COMPLETE: the owner enters the price (and payment) later."""
    is_owner = user.role == "OWNER"
    has_cost = unit_cost not in (None, "")
    if not is_owner and (has_cost or pay_method or paid_amount not in (None, "")):
        raise ApiError(403, "WORKER_FORBIDDEN",
                       "Le prix d'achat et le paiement du fournisseur sont réservés au propriétaire.")
    base, factor, uname, uqty = to_base(product, unit_name, qty)
    uc = None
    if has_cost:
        uc = D(unit_cost, "prix d'achat")
        if uc <= 0:
            raise ApiError(422, "INVALID_NUMBER",
                           "Le prix d'achat doit être supérieur à 0 (laissez vide s'il n'est pas connu).")
    if supplier_id and not db.get(Supplier, supplier_id):
        raise ApiError(422, "SUPPLIER_NOT_FOUND", "Fournisseur introuvable.")

    old_stock = product.stock_qty if product.stock_qty > 0 else ZERO
    product.stock_qty = q3(product.stock_qty + base)
    mv = StockMovement(
        product_id=product.id, kind="RECEIVE", qty_base=base, unit_name=uname, unit_qty=uqty,
        unit_cost=(uc / factor) if uc is not None else None, user_id=user.id, note=note,
        ref_type="supplier" if supplier_id else None, ref_id=supplier_id,
    )
    db.add(mv)
    db.flush()
    receipt = StockReceipt(movement_id=mv.id, product_id=product.id, supplier_id=supplier_id, unit_name=uname,
                           unit_qty=uqty, qty_base=base, total_cost=None, paid_amount=ZERO, pay_method=None,
                           status="INITIAL" if initial else "TO_COMPLETE", user_id=user.id)
    db.add(receipt)
    db.flush()
    if uc is not None:
        _record_purchase(db, user, product, receipt, uc, factor, old_stock, pay_method, paid_amount, supplier_id)
    audit.log(db, user, "STOCK_RECEIVED", "product", product.id,
              details={"qty": str(uqty), "unit": uname, "status": receipt.status, "supplier": supplier_id,
                       "total": None if receipt.total_cost is None else str(receipt.total_cost)})
    db.flush()
    return mv


def complete_receipt(db: Session, user: User, receipt: StockReceipt, unit_cost, supplier_id: int | None,
                     pay_method: str | None, paid_amount) -> StockReceipt:
    """OWNER: enter the purchase price + payment of a receipt a worker recorded without them."""
    if receipt.status != "TO_COMPLETE":
        raise ApiError(409, "ALREADY_COMPLETED", "Cette réception est déjà complétée.")
    if not pay_method:
        raise ApiError(422, "PAYMENT_REQUIRED", "Indiquez si l'achat est payé ou à crédit.")
    uc = D(unit_cost, "prix d'achat")
    if uc <= 0:
        raise ApiError(422, "INVALID_NUMBER", "Le prix d'achat doit être supérieur à 0.")
    sid = supplier_id or receipt.supplier_id
    if sid and not db.get(Supplier, sid):
        raise ApiError(422, "SUPPLIER_NOT_FOUND", "Fournisseur introuvable.")
    product = db.get(Product, receipt.product_id)
    factor = receipt.qty_base / receipt.unit_qty
    old_stock = max(product.stock_qty - receipt.qty_base, ZERO)
    _record_purchase(db, user, product, receipt, uc, factor, old_stock, pay_method, paid_amount, sid)
    receipt.completed_by, receipt.completed_at = user.id, utcnow()
    audit.log(db, user, "STOCK_PURCHASE_COMPLETED", "product", product.id,
              details={"receipt": receipt.id, "total": str(receipt.total_cost), "status": receipt.status})
    db.flush()
    return receipt


def adjust_stock(db: Session, user: User, product: Product, new_qty_base, reason: str) -> StockMovement:
    if not reason or len(reason.strip()) < 3:
        raise ApiError(422, "REASON_REQUIRED", "Une raison écrite est obligatoire.")
    target = q3(D(new_qty_base, "stock"))
    if target < 0:
        raise ApiError(422, "INVALID_QUANTITY", "Stock négatif impossible.")
    delta = target - product.stock_qty
    old = product.stock_qty
    product.stock_qty = target
    mv = StockMovement(product_id=product.id, kind="ADJUST", qty_base=delta, user_id=user.id, note=reason.strip())
    db.add(mv)
    db.flush()
    audit.log(db, user, "STOCK_ADJUSTED", "product", product.id, reason.strip(),
              {"old": str(old), "new": str(target)})
    return mv