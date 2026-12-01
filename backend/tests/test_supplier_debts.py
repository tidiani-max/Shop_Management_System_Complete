from decimal import Decimal

from app import db
from app.models import Supplier, SupplierDebt, utcnow


def _create_supplier_and_debt(
    name: str = "Grossiste Central",
    total_amount: str = "200.00",
    paid_amount: str = "0.00",
    status: str = "PENDING",
) -> tuple[int, int]:
    with db.session_factory() as s:
        sup = Supplier(name=name, phone="+223 70 00 00 01")
        s.add(sup)
        s.flush()

        debt = SupplierDebt(
            supplier_id=sup.id,
            total_amount=Decimal(total_amount),
            paid_amount=Decimal(paid_amount),
            status=status,
            created_at=utcnow(),
        )
        s.add(debt)
        s.commit()
        return sup.id, debt.id


def test_list_supplier_debts_and_filters(shop):
    sup_a_id, _ = _create_supplier_and_debt(
        name="Fournisseur A", total_amount="300.00", paid_amount="100.00", status="PARTIAL"
    )
    sup_b_id, _ = _create_supplier_and_debt(
        name="Fournisseur B", total_amount="150.00", paid_amount="150.00", status="PAID"
    )

    r_all = shop.call("GET", "/finance/supplier-debts")
    assert r_all.status_code == 200, r_all.text
    body = r_all.json()
    assert body["total"] == 2
    # Only PENDING and PARTIAL debts count toward total_owed (300 - 100 = 200)
    assert Decimal(body["total_owed"]) == Decimal("200.00")
    assert len(body["items"]) == 2

    r_filtered = shop.call("GET", f"/finance/supplier-debts?supplier_id={sup_a_id}&status=PARTIAL")
    assert r_filtered.status_code == 200, r_filtered.text
    filtered_items = r_filtered.json()["items"]
    assert len(filtered_items) == 1
    assert filtered_items[0]["supplier_id"] == sup_a_id
    assert filtered_items[0]["supplier_name"] == "Fournisseur A"
    assert Decimal(filtered_items[0]["remaining_amount"]) == Decimal("200.00")

    r_paid = shop.call("GET", f"/finance/supplier-debts?supplier_id={sup_b_id}&status=PAID")
    assert r_paid.status_code == 200, r_paid.text
    assert len(r_paid.json()["items"]) == 1


def test_partial_and_full_supplier_debt_payments(shop):
    _, debt_id = _create_supplier_and_debt(total_amount="200.00", paid_amount="0.00", status="PENDING")

    # Partial payment: 75.00 of 200.00 -> PARTIAL, 125.00 remaining
    r_part = shop.call(
        "POST",
        f"/finance/supplier-debts/{debt_id}/payments",
        json={"amount": "75.00", "method": "cash", "note": "First installment"},
    )
    assert r_part.status_code == 200, r_part.text
    part_data = r_part.json()
    assert part_data["debt_id"] == debt_id
    assert Decimal(part_data["amount"]) == Decimal("75.00")
    assert Decimal(part_data["paid_amount"]) == Decimal("75.00")
    assert Decimal(part_data["remaining_amount"]) == Decimal("125.00")
    assert part_data["status"] == "PARTIAL"

    # Full remaining payment: 125.00 -> PAID, 0.00 remaining
    r_full = shop.call(
        "POST",
        f"/finance/supplier-debts/{debt_id}/payments",
        json={"amount": "125.00", "method": "cash", "note": "Final settlement"},
    )
    assert r_full.status_code == 200, r_full.text
    full_data = r_full.json()
    assert Decimal(full_data["paid_amount"]) == Decimal("200.00")
    assert Decimal(full_data["remaining_amount"]) == Decimal("0.00")
    assert full_data["status"] == "PAID"

    # Extra payment on already-PAID debt should be rejected
    r_after_paid = shop.call(
        "POST",
        f"/finance/supplier-debts/{debt_id}/payments",
        json={"amount": "10.00", "method": "cash"},
    )
    assert r_after_paid.status_code == 400, r_after_paid.text


def test_supplier_debt_payment_validation(shop):
    _, debt_id = _create_supplier_and_debt(total_amount="100.00", paid_amount="0.00", status="PENDING")

    # Zero or negative amount rejected
    r_zero = shop.call(
        "POST",
        f"/finance/supplier-debts/{debt_id}/payments",
        json={"amount": "0", "method": "cash"},
    )
    assert r_zero.status_code == 400, r_zero.text

    # Amount greater than remaining rejected
    r_too_high = shop.call(
        "POST",
        f"/finance/supplier-debts/{debt_id}/payments",
        json={"amount": "150.00", "method": "cash"},
    )
    assert r_too_high.status_code == 400, r_too_high.text

    # Non-existent debt returns 404
    r_missing = shop.call(
        "POST",
        "/finance/supplier-debts/999999/payments",
        json={"amount": "10.00", "method": "cash"},
    )
    assert r_missing.status_code == 404, r_missing.text
