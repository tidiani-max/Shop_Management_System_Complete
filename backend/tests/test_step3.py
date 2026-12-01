from decimal import Decimal

ADMIN_PW = "admin-secret-9"


def D(x):
    return Decimal(str(x))


def sell(shop, pid, qty="1"):
    r = shop.call("POST", "/invoices", json={"lines": [{"product_id": pid, "quantity": qty}], "payment_method": "cash"})
    assert r.status_code == 201, r.text
    return r.json()


def profit(shop, period="day", token=None):
    return shop.call("GET", f"/reports/profit?period={period}", token=token)


def rows(d):
    return {r["name"]: r for r in d["products"]}


def test_profit_with_known_purchase_price(shop):
    pid = shop.product("Riz", price="100", cost="60", stock="50")["id"]
    sell(shop, pid, "10")
    d = profit(shop).json()
    t = d["totals"]
    assert D(t["revenue"]) == 1000 and D(t["cost"]) == 600 and D(t["profit"]) == 400
    assert D(t["revenue_unknown"]) == 0 and t["invoices"] == 1
    r = rows(d)["Riz"]
    assert r["status"] == "OK" and D(r["profit"]) == 400 and r["margin_pct"] == "40.0"


def test_missing_purchase_price_is_never_shown_as_a_profit(shop):
    pid = shop.product("Sucre", price="100", stock="50")["id"]  # purchase price unknown
    sell(shop, pid, "5")
    d = profit(shop).json()
    assert D(d["totals"]["revenue_unknown"]) == 500 and D(d["totals"]["profit"]) == 0
    r = rows(d)["Sucre"]
    assert r["status"] == "MISSING" and r["profit"] is None and r["margin_pct"] is None


def test_direct_sale_is_not_calculable(shop):
    r = shop.call("POST", "/invoices", json={"lines": [{"label": "Bonbon", "quantity": "2", "unit_price": "50"}],
                                              "payment_method": "cash"})
    assert r.status_code == 201, r.text
    d = profit(shop).json()
    row = rows(d)["Bonbon"]
    assert row["direct"] is True and row["status"] == "MISSING" and row["profit"] is None
    assert D(d["totals"]["revenue_unknown"]) == 100


def test_price_entered_later_is_used_and_flagged(shop):
    pid = shop.product("Huile", price="100", stock="50")["id"]
    sell(shop, pid, "5")
    p = shop.call("PATCH", f"/products/{pid}", json={"cost": "60", "admin_password": ADMIN_PW})
    assert p.status_code == 200, p.text
    row = rows(profit(shop).json())["Huile"]
    assert row["status"] == "OK" and D(row["profit"]) == 200 and row["uses_current_cost"] is True


def test_voided_sales_are_excluded(shop):
    pid = shop.product("Riz", price="100", cost="60", stock="50")["id"]
    inv = sell(shop, pid, "10")
    v = shop.call("POST", f"/invoices/{inv['id']}/void", json={"reason": "erreur", "admin_password": ADMIN_PW})
    assert v.status_code == 200, v.text
    t = profit(shop).json()["totals"]
    assert D(t["revenue"]) == 0 and t["invoices"] == 0


def test_expenses_reduce_the_net_and_periods_work(shop):
    pid = shop.product("Riz", price="100", cost="60", stock="50")["id"]
    sell(shop, pid, "10")
    e = shop.call("POST", "/finance/expenses", json={"description": "Transport", "amount": "100"})
    assert e.status_code == 201, e.text
    t = profit(shop).json()["totals"]
    assert D(t["expenses"]) == 100 and D(t["net_after_expenses"]) == 300
    for per in ("day", "week", "month", "year"):
        d = profit(shop, per).json()
        assert D(d["totals"]["profit"]) == 400 and len(d["series"]) >= 1
    assert profit(shop, "decade").status_code == 422


def test_worker_cannot_see_profit(shop):
    token, _ = shop.worker()
    r = profit(shop, token=token)
    assert r.status_code == 403 and r.json()["code"] == "WORKER_FORBIDDEN"