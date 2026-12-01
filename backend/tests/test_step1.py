from datetime import datetime
from decimal import Decimal

ADMIN_PW = "admin-secret-9"


def patch(shop, pid, **body):
    return shop.call("PATCH", f"/products/{pid}", json=body)


def test_rename_without_money_change_needs_no_admin_password(shop):
    p = shop.product("Riz", price="100", cost="60")
    r = patch(shop, p["id"], name_fr="Riz parfumé", price="100", cost="60", units=[])
    assert r.status_code == 200, r.text
    assert r.json()["name_fr"] == "Riz parfumé"
    assert Decimal(r.json()["price"]) == 100


def test_price_change_needs_the_right_admin_password(shop):
    pid = shop.product("Sucre", price="100", cost="60")["id"]
    r = patch(shop, pid, price="150")
    assert r.status_code == 403 and r.json()["code"] == "ADMIN_PASSWORD_REQUIRED"
    r = patch(shop, pid, price="150", admin_password="wrong-password")
    assert r.status_code == 403 and r.json()["code"] == "ADMIN_PASSWORD_INVALID"
    r = patch(shop, pid, price="150", admin_password="owner-pass-1")  # login password is NOT the admin password
    assert r.json()["code"] == "ADMIN_PASSWORD_INVALID"
    r = patch(shop, pid, price="150", admin_password=ADMIN_PW)
    assert r.status_code == 200, r.text
    assert Decimal(r.json()["price"]) == 150


def test_stock_adjust_needs_admin_password_reason_and_owner(shop):
    pid = shop.product("Huile", base="Litre", price="1000", stock="10")["id"]
    body = {"product_id": pid, "new_qty_base": "7", "reason": "Inventaire"}
    r = shop.call("POST", "/stock/adjust", json=body)
    assert r.status_code == 403 and r.json()["code"] == "ADMIN_PASSWORD_REQUIRED"
    r = shop.call("POST", "/stock/adjust", json={**body, "admin_password": "bad-pass"})
    assert r.json()["code"] == "ADMIN_PASSWORD_INVALID"
    assert shop.stock(pid) == Decimal("10")  # nothing changed so far
    r = shop.call("POST", "/stock/adjust", json={**body, "admin_password": ADMIN_PW})
    assert r.status_code == 200, r.text
    assert shop.stock(pid) == Decimal("7")
    r = shop.call("POST", "/stock/adjust", json={**body, "new_qty_base": "-1", "admin_password": ADMIN_PW})
    assert r.status_code == 422
    r = shop.call("POST", "/stock/adjust", json={**body, "reason": "x", "admin_password": ADMIN_PW})
    assert r.status_code == 422
    token, _ = shop.worker()
    r = shop.call("POST", "/stock/adjust", token=token, json={**body, "admin_password": ADMIN_PW})
    assert r.status_code == 403 and r.json()["code"] == "WORKER_FORBIDDEN"
    assert shop.stock(pid) == Decimal("7")


def test_periods_day_week_month_year_give_consistent_numbers(shop):
    pid = shop.product("Riz", price="100", stock="50")["id"]
    r = shop.call("POST", "/invoices", json={"lines": [{"product_id": pid, "quantity": "2"}], "payment_method": "cash"})
    assert r.status_code == 201, r.text
    today = datetime.now().astimezone().date()
    got = {}
    for per in ("day", "week", "month", "year"):
        d = shop.call("GET", f"/dashboard?period={per}").json()
        got[per] = d
        assert Decimal(d["received"]) == 200
    assert got["year"]["period"]["from"] == f"{today.year}-01-01"
    assert got["month"]["period"]["from"] == today.replace(day=1).isoformat()
    assert got["year"]["period"]["to"] == today.isoformat()
    assert shop.call("GET", "/reports/summary?period=year").status_code == 200
    assert shop.call("GET", "/dashboard?period=decade").status_code == 422