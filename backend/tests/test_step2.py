from decimal import Decimal


def D(x):
    return Decimal(str(x))


def receive(shop, pid, token=None, qty="10", **extra):
    return shop.call("POST", "/stock/receive", token=token, json={"product_id": pid, "quantity": qty, **extra})


def new_supplier(shop, name="Grossiste Bamako"):
    r = shop.call("POST", "/suppliers", json={"name": name})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def product_cost(shop, pid):
    rows = shop.call("GET", "/products?active_only=false").json()
    return D(next(p for p in rows if p["id"] == pid)["cost"])


def payable(shop):
    return shop.call("GET", "/finance/debts?direction=PAYABLE").json()


def test_paid_purchase_moves_cash_and_creates_no_debt(shop):
    pid = shop.product("Riz")["id"]
    r = receive(shop, pid, unit_cost="1000", pay_method="cash")
    assert r.status_code == 201, r.text
    assert shop.balances()[0] == D(-10000)
    rec = shop.call("GET", "/stock/receipts").json()[0]
    assert rec["status"] == "PAID" and D(rec["total_cost"]) == 10000 and D(rec["remaining"]) == 0
    assert payable(shop)["items"] == []
    assert product_cost(shop, pid) == 1000


def test_credit_purchase_needs_supplier_then_tracks_debt_and_payments(shop):
    pid = shop.product("Riz")["id"]
    r = receive(shop, pid, unit_cost="1000", pay_method="credit")
    assert r.status_code == 422 and r.json()["code"] == "SUPPLIER_REQUIRED"
    assert shop.stock(pid) == 0  # nothing was saved
    sid = new_supplier(shop)
    assert receive(shop, pid, unit_cost="1000", pay_method="credit", supplier_id=sid).status_code == 201
    assert shop.balances()[0] == 0  # no money left the shop
    d = payable(shop)
    row = d["items"][0]
    assert D(row["balance"]) == 10000 and D(d["total_payable"]) == 10000 and D(row["receipt_total"]) == 10000
    assert "Riz" in row["items"][0] and row["recorded_by"]
    rp = shop.call("POST", f"/finance/debts/{row['id']}/payments", json={"amount": "4000", "method": "cash"})
    assert rp.status_code == 201, rp.text
    row = payable(shop)["items"][0]
    assert D(row["balance"]) == 6000 and len(row["payments"]) == 1 and D(row["payments"][0]["amount"]) == 4000
    rec = shop.call("GET", "/stock/receipts").json()[0]
    assert rec["status"] == "CREDIT" and D(rec["paid"]) == 4000 and D(rec["remaining"]) == 6000


def test_partial_purchase(shop):
    pid = shop.product("Riz")["id"]
    sid = new_supplier(shop)
    r = receive(shop, pid, unit_cost="1000", pay_method="cash", paid_amount="3000", supplier_id=sid)
    assert r.status_code == 201, r.text
    assert shop.balances()[0] == D(-3000)
    assert D(payable(shop)["items"][0]["balance"]) == 7000
    assert shop.call("GET", "/stock/receipts").json()[0]["status"] == "PARTIAL"


def test_worker_cannot_enter_price_or_payment_and_receipt_is_to_complete(shop):
    pid = shop.product("Riz")["id"]
    token, _ = shop.worker()
    assert receive(shop, pid, token=token, unit_cost="500").status_code == 403
    assert receive(shop, pid, token=token, pay_method="cash").status_code == 403
    assert shop.stock(pid) == 0
    assert receive(shop, pid, token=token).status_code == 201
    rows = shop.call("GET", "/stock/receipts", token=token).json()
    assert rows[0]["status"] == "TO_COMPLETE" and "total_cost" not in rows[0] and "remaining" not in rows[0]
    assert product_cost(shop, pid) == 0  # the unknown price was NOT invented
    p = shop.call("POST", "/products", token=token,
                  json={"name_fr": "Savon", "base_unit": "Pièce", "price": "100", "cost": "50"})
    assert p.status_code == 403


def test_owner_completes_a_workers_receipt_later(shop):
    pid = shop.product("Riz")["id"]
    token, _ = shop.worker()
    receive(shop, pid, token=token)
    rid = shop.call("GET", "/stock/receipts").json()[0]["id"]
    sid = new_supplier(shop)
    body = {"unit_cost": "500", "supplier_id": sid, "pay_method": "credit"}
    assert shop.call("POST", f"/stock/receipts/{rid}/complete", token=token, json=body).status_code == 403
    ok = shop.call("POST", f"/stock/receipts/{rid}/complete", json=body)
    assert ok.status_code == 200, ok.text
    assert D(payable(shop)["items"][0]["balance"]) == 5000
    assert product_cost(shop, pid) == 500
    again = shop.call("POST", f"/stock/receipts/{rid}/complete", json=body)
    assert again.status_code == 409


def test_unknown_old_cost_is_not_averaged_as_free(shop):
    pid = shop.product("Riz", stock="10")["id"]  # 10 units whose cost is unknown (0)
    assert receive(shop, pid, unit_cost="100", pay_method="cash").status_code == 201
    assert product_cost(shop, pid) == 100  # not 50


def test_zero_price_is_rejected(shop):
    pid = shop.product("Riz")["id"]
    r = receive(shop, pid, unit_cost="0")
    assert r.status_code == 422 and shop.stock(pid) == 0