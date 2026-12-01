from decimal import Decimal

ADMIN_PW = "admin-secret-9"


def test_order_time_advance_history_cancel_and_je_dois(shop):
    # 1. Create product and record a 1000.00 customer advance
    prod = shop.product("Riz", base="Kg", price="500", cost="300", stock="20")
    dep = shop.call(
        "POST",
        "/finance/customer-deposits",
        json={"customer_name": "Awa", "customer_phone": "70001122", "amount": "1000", "method": "cash"},
    )
    assert dep.status_code == 201, dep.text
    cid = dep.json()["customer_id"]
    assert Decimal(dep.json()["deposit_balance"]) == Decimal("1000.00")

    # 2. Apply 600.00 advance at order creation time (total = 1000.00, paid_amount = 400.00)
    inv = shop.call(
        "POST",
        "/invoices",
        json={
            "customer_id": cid,
            "payment_method": "cash",
            "paid_amount": "400",
            "use_advance": True,
            "advance_amount": "600",
            "lines": [{"product_id": prod["id"], "quantity": "2"}],
        },
    )
    assert inv.status_code == 201, inv.text

    # 3. Verify advance history shows APPLY + DEPOSIT and 400.00 remaining balance
    hist = shop.call("GET", f"/finance/customers/{cid}/history")
    assert hist.status_code == 200, hist.text
    hdata = hist.json()
    assert Decimal(hdata["deposit_balance"]) == Decimal("400.00")
    assert [e["kind"] for e in hdata["deposits"]] == ["APPLY", "DEPOSIT"]

    # 4. Cancel remaining 400.00 unused advance (owner + admin password)
    cancel = shop.call(
        "POST",
        "/finance/customer-deposits/cancel",
        json={
            "customer_id": cid,
            "amount": "400",
            "method": "cash",
            "reason": "Annulation reliquat",
            "admin_password": ADMIN_PW,
        },
    )
    assert cancel.status_code == 200, cancel.text
    assert Decimal(cancel.json()["deposit_balance"]) == Decimal("0.00")

    # 5. Verify "Je dois" (PAYABLE debts) on credit stock receipt
    sup = shop.call("POST", "/suppliers", json={"name": "Grossiste"}).json()
    rec = shop.call(
        "POST",
        "/stock/receive",
        json={
            "product_id": prod["id"],
            "quantity": "5",
            "unit_cost": "300",
            "supplier_id": sup["id"],
            "pay_method": "credit",
        },
    )
    assert rec.status_code == 201, rec.text

    payable = shop.call("GET", "/finance/debts?direction=PAYABLE")
    assert payable.status_code == 200, payable.text
    pdata = payable.json()
    assert Decimal(pdata["total_payable"]) == Decimal("1500.00")
    assert len(pdata["items"]) == 1
