"""End-to-end API tests: HTTP -> FastAPI -> services -> real PostgreSQL."""

from decimal import Decimal as D
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import text

from paylink import db
from paylink.accounts.domain import Role
from paylink.app import create_app
from paylink.config import get_settings
from paylink.refund import api as refund_api
from paylink.refund.domain import PaymentSnapshot, PaymentStatus


@pytest.fixture
async def api(database_url, settings):
    db.configure(database_url)
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        client.app = app
        yield client
    await db.dispose()


async def _login(api, phone, password="abcdef12") -> dict:
    r = await api.post("/auth/login", json={"phone": phone, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# --- accounts -----------------------------------------------------------------

async def test_register_login_me(api):
    phone = "+2011" + str(uuid4().int)[:8]
    r = await api.post("/auth/register", json={"phone": phone, "password": "abcdef12", "full_name": "Sara"})
    assert r.status_code == 201, r.text
    assert "password" not in r.text
    headers = await _login(api, phone)
    me = await api.get("/auth/me", headers=headers)
    assert me.status_code == 200 and me.json()["phone"] == phone and me.json()["role"] == "customer"


async def test_register_errors(api, make_customer):
    _, _, phone = await make_customer()
    dup = await api.post("/auth/register", json={"phone": phone, "password": "abcdef12", "full_name": "X"})
    assert dup.status_code == 409
    bad = await api.post("/auth/register", json={"phone": "123", "password": "abcdef12", "full_name": "X"})
    assert bad.status_code == 400
    too_short = await api.post("/auth/register", json={"phone": "+201000011111", "password": "abc1", "full_name": "X"})
    assert too_short.status_code == 422  # rejected by the schema (min_length=8)
    no_digit = await api.post("/auth/register", json={"phone": "+201000011111", "password": "abcdefgh", "full_name": "X"})
    assert no_digit.status_code == 400  # rejected by the domain rule


async def test_login_failure_is_401(api, make_customer):
    _, _, phone = await make_customer()
    r = await api.post("/auth/login", json={"phone": phone, "password": "wrong-pass1"})
    assert r.status_code == 401


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer nonsense"}, {"Authorization": "Basic abc"}])
async def test_protected_routes_need_a_valid_token(api, headers):
    assert (await api.get("/wallets/me", headers=headers)).status_code == 401
    assert (await api.get("/auth/me", headers=headers)).status_code == 401


async def test_verify_block_unblock_over_http(api, make_customer, make_staff):
    cust_id, _, cust_phone = await make_customer()
    _, _, sup_phone = await make_staff(Role.SUPPORT)
    sup, cust = await _login(api, sup_phone), await _login(api, cust_phone)
    assert (await api.post(f"/accounts/users/{cust_id}/verify", headers=cust)).status_code == 403
    v = await api.post(f"/accounts/users/{cust_id}/verify", headers=sup)
    assert v.status_code == 200 and v.json()["verification_level"] == "verified"
    assert (await api.post(f"/accounts/users/{cust_id}/block", headers=sup)).json()["is_active"] is False
    assert (await api.post(f"/accounts/users/{cust_id}/unblock", headers=sup)).json()["is_active"] is True
    assert (await api.post("/accounts/users/999999999/block", headers=sup)).status_code == 404


# --- wallet + top-up -------------------------------------------------------------

async def test_wallet_balance_and_history_after_topup(api, make_customer):
    _, _, phone = await make_customer()
    h = await _login(api, phone)

    bal = await api.get("/wallets/me", headers=h)
    assert bal.status_code == 200
    assert bal.json()["available_balance"] == "0.00"  # money travels as strings
    assert bal.json()["held_balance"] == "0.00" and bal.json()["currency"] == "EGP"

    t = await api.post("/topups/card", headers=h, json={"card_number": "4111111111111111", "amount": "352.50"})
    assert t.status_code == 201 and t.json()["status"] == "success" and "card_number" not in t.text

    assert (await api.get("/wallets/me", headers=h)).json()["available_balance"] == "352.50"
    hist = await api.get("/wallets/me/transactions", headers=h)
    assert hist.status_code == 200
    rows = hist.json()
    assert len(rows) == 1
    assert rows[0]["entry_type"] == "topup" and rows[0]["bucket"] == "available"
    assert rows[0]["signed_amount"] == "352.50" and rows[0]["payment_ref"] is None


async def test_history_pagination_params_are_validated(api, make_customer):
    _, _, phone = await make_customer()
    h = await _login(api, phone)
    assert (await api.get("/wallets/me/transactions?limit=0", headers=h)).status_code == 422
    assert (await api.get("/wallets/me/transactions?limit=201", headers=h)).status_code == 422
    assert (await api.get("/wallets/me/transactions?offset=-1", headers=h)).status_code == 422


async def test_customers_only_see_their_own_wallet(api, make_customer, fund):
    _, w1, p1 = await make_customer()
    _, w2, p2 = await make_customer()
    await fund(w1, "111.00")
    await fund(w2, "222.00")
    assert (await api.get("/wallets/me", headers=await _login(api, p1))).json()["available_balance"] == "111.00"
    assert (await api.get("/wallets/me", headers=await _login(api, p2))).json()["available_balance"] == "222.00"


async def test_support_can_read_any_wallet_customer_cannot(api, make_customer, make_staff, fund):
    cust_id, wallet_id, cust_phone = await make_customer()
    _, _, sup_phone = await make_staff(Role.SUPPORT)
    await fund(wallet_id, "75.00")
    sup, cust = await _login(api, sup_phone), await _login(api, cust_phone)
    ok = await api.get(f"/wallets/users/{cust_id}", headers=sup)
    assert ok.status_code == 200 and ok.json()["available_balance"] == "75.00"
    assert (await api.get(f"/wallets/users/{cust_id}/transactions", headers=sup)).status_code == 200
    assert (await api.get(f"/wallets/users/{cust_id}", headers=cust)).status_code == 403
    assert (await api.get("/wallets/users/999999999", headers=sup)).status_code == 404


async def test_topup_error_codes(api, make_customer, make_staff):
    _, _, phone = await make_customer()
    _, _, agent_phone = await make_staff(Role.AGENT)
    h, agent = await _login(api, phone), await _login(api, agent_phone)
    bad_card = await api.post("/topups/card", headers=h, json={"card_number": "12", "amount": "10.00"})
    assert bad_card.status_code == 400
    bad_amount = await api.post("/topups/card", headers=h, json={"card_number": "4111111111111111", "amount": "0"})
    assert bad_amount.status_code == 400
    declined = await api.post("/topups/card", headers=h, json={"card_number": "4000000000000002", "amount": "10.00"})
    assert declined.status_code == 201 and declined.json()["status"] == "failed"
    # only agents may use the agent-cash endpoint
    assert (await api.post("/topups/agent-cash", headers=h, json={"customer_phone": phone, "amount": "5.00"})).status_code == 403
    ok = await api.post("/topups/agent-cash", headers=agent, json={"customer_phone": phone, "amount": "5.00"})
    assert ok.status_code == 201 and ok.json()["method"] == "agent_cash"
    missing = await api.post("/topups/agent-cash", headers=agent, json={"customer_phone": "+201777777777", "amount": "5.00"})
    assert missing.status_code == 404


async def test_topup_lookup_and_list(api, make_customer):
    _, _, p1 = await make_customer()
    _, _, p2 = await make_customer()
    h1, h2 = await _login(api, p1), await _login(api, p2)
    t = (await api.post("/topups/card", headers=h1, json={"card_number": "4111111111111111", "amount": "9.00"})).json()
    assert (await api.get(f"/topups/{t['id']}", headers=h1)).status_code == 200
    assert (await api.get(f"/topups/{t['id']}", headers=h2)).status_code == 403
    assert (await api.get("/topups/999999999", headers=h1)).status_code == 404
    assert [x["id"] for x in (await api.get("/topups/mine", headers=h1)).json()] == [t["id"]]


# --- refunds ----------------------------------------------------------------------

async def test_refund_flow_over_http(api, make_customer, make_staff):
    cust_id, wallet_id, phone = await make_customer()
    _, _, sup_phone = await make_staff(Role.SUPPORT)
    ref = uuid4()

    class Port:
        async def get(self, payment_ref):
            return PaymentSnapshot(payment_ref, PaymentStatus.COMPLETED, D("120.00"), cust_id)

    api.app.dependency_overrides[refund_api._payment_port] = lambda: Port()
    cust, sup = await _login(api, phone), await _login(api, sup_phone)

    r = await api.post("/refunds", headers=cust, json={"payment_ref": str(ref), "reason": "wrong meter"})
    assert r.status_code == 201 and r.json()["status"] == "pending" and r.json()["amount"] == "120.00"
    rid = r.json()["id"]

    assert (await api.post("/refunds", headers=cust, json={"payment_ref": str(ref), "reason": "again"})).status_code == 409
    assert (await api.post(f"/refunds/{rid}/approve", headers=cust)).status_code == 403
    assert (await api.get("/refunds/pending", headers=cust)).status_code == 403
    assert rid in [x["id"] for x in (await api.get("/refunds/pending", headers=sup)).json()]

    ok = await api.post(f"/refunds/{rid}/approve", headers=sup)
    assert ok.status_code == 200 and ok.json()["status"] == "processed"
    assert (await api.get("/wallets/me", headers=cust)).json()["available_balance"] == "120.00"
    assert (await api.post(f"/refunds/{rid}/approve", headers=sup)).status_code == 422
    assert [x["id"] for x in (await api.get("/refunds/mine", headers=cust)).json()] == [rid]
    assert (await api.get(f"/refunds/{rid}", headers=cust)).status_code == 200


async def test_refund_reject_over_http(api, make_customer, make_staff):
    cust_id, _, phone = await make_customer()
    _, _, sup_phone = await make_staff(Role.SUPPORT)

    class Port:
        async def get(self, payment_ref):
            return PaymentSnapshot(payment_ref, PaymentStatus.COMPLETED, D("10.00"), cust_id)

    api.app.dependency_overrides[refund_api._payment_port] = lambda: Port()
    cust, sup = await _login(api, phone), await _login(api, sup_phone)
    rid = (await api.post("/refunds", headers=cust, json={"payment_ref": str(uuid4()), "reason": "x"})).json()["id"]
    rej = await api.post(f"/refunds/{rid}/reject", headers=sup, json={"review_note": "not eligible"})
    assert rej.status_code == 200 and rej.json()["status"] == "rejected"
    assert (await api.get("/wallets/me", headers=cust)).json()["available_balance"] == "0.00"


async def test_refund_for_a_payment_that_is_not_completed_is_422(api, make_customer):
    cust_id, _, phone = await make_customer()

    class Port:
        async def get(self, payment_ref):
            return PaymentSnapshot(payment_ref, PaymentStatus.FAILED, D("10.00"), cust_id)

    api.app.dependency_overrides[refund_api._payment_port] = lambda: Port()
    r = await api.post("/refunds", headers=await _login(api, phone), json={"payment_ref": str(uuid4()), "reason": "x"})
    assert r.status_code == 422


# --- biller catalog -------------------------------------------------------------------

async def test_biller_catalog_admin_and_customer_views(api, factory, make_customer, make_staff):
    async with factory() as s, s.begin():
        cat = (await s.execute(text(
            "INSERT INTO biller_categories (code, name) VALUES (:c, 'Electricity') RETURNING id"),
            {"c": "cat_" + uuid4().hex[:8]})).scalar_one()
    _, _, admin_phone = await make_staff(Role.ADMIN)
    _, _, cust_phone = await make_customer()
    admin, cust = await _login(api, admin_phone), await _login(api, cust_phone)
    code = "b_" + uuid4().hex[:8]

    assert (await api.post("/admin/billers", headers=cust, json={"category_id": cat, "code": code, "name": "X"})).status_code == 403

    r = await api.post("/admin/billers", headers=admin, json={"category_id": cat, "code": code, "name": "ElectroCo"})
    assert r.status_code == 201, r.text
    bid = r.json()["id"]

    s_ = await api.post(f"/admin/billers/{bid}/services", headers=admin, json={
        "code": "monthly_bill", "name": "Monthly bill", "min_amount": "10.00", "max_amount": "5000.00",
        "fields": [{"name": "meter_number", "label": "Meter number", "field_type": "number"}]})
    assert s_.status_code == 201, s_.text
    service_id = s_.json()["services"][0]["id"]

    listing = await api.get("/billers", headers=cust)
    mine = [b for b in listing.json() if b["id"] == bid]
    assert len(mine) == 1
    svc = mine[0]["services"][0]
    assert svc["required_fields"][0]["name"] == "meter_number"
    assert svc["effective_min_amount"] == "10.00"

    assert (await api.get(f"/billers/{bid}", headers=cust)).status_code == 200
    assert (await api.get("/billers/biller-categories", headers=cust)).status_code == 200

    upd = await api.patch(f"/admin/billers/services/{service_id}", headers=admin, json={"max_amount": "9000.00"})
    assert upd.status_code == 200

    # disabling hides it from customers (FR-6 / FR-7)
    assert (await api.delete(f"/admin/billers/{bid}", headers=admin)).status_code == 200
    assert bid not in [b["id"] for b in (await api.get("/billers", headers=cust)).json()]
    assert (await api.get(f"/billers/{bid}", headers=cust)).status_code == 404


# --- documentation ------------------------------------------------------------------------

async def test_openapi_document(api):
    spec = (await api.get("/openapi.json")).json()
    operations = [(m, p) for p, item in spec["paths"].items() for m in item]
    assert len(operations) >= 20  # project requirement
    assert spec["components"]["securitySchemes"]["BearerAuth"]["scheme"] == "bearer"
    for path in ("/wallets/me", "/wallets/me/transactions", "/topups/card", "/refunds", "/billers", "/auth/login"):
        assert path in spec["paths"]
    tags = {t["name"] for t in spec["tags"]}
    assert {"wallets", "topups", "refunds", "billers", "auth", "accounts"} <= tags


async def test_health(api):
    r = await api.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


# --- audit trail for admin actions (FR-25) --------------------------------------------------

async def _audit_actions(factory, entity_type, entity_id):
    async with factory() as s:
        rows = (await s.execute(
            text("SELECT action, actor_user_id, actor_role FROM audit_log "
                 "WHERE entity_type = :t AND entity_id = :i ORDER BY id"),
            {"t": entity_type, "i": str(entity_id)})).all()
    return rows


async def test_account_admin_actions_are_audited(api, factory, make_customer, make_staff):
    cust_id, _, _ = await make_customer()
    sup_id, _, sup_phone = await make_staff(Role.SUPPORT)
    sup = await _login(api, sup_phone)
    await api.post(f"/accounts/users/{cust_id}/verify", headers=sup)
    await api.post(f"/accounts/users/{cust_id}/block", headers=sup)
    await api.post(f"/accounts/users/{cust_id}/unblock", headers=sup)
    rows = await _audit_actions(factory, "user", cust_id)
    assert [r.action for r in rows] == ["admin.account.verify", "admin.account.block", "admin.account.unblock"]
    assert {(r.actor_user_id, r.actor_role) for r in rows} == {(sup_id, "support")}


async def test_biller_admin_actions_are_audited(api, factory, make_staff):
    async with factory() as s, s.begin():
        cat = (await s.execute(text(
            "INSERT INTO biller_categories (code, name) VALUES (:c, 'Water') RETURNING id"),
            {"c": "cat_" + uuid4().hex[:8]})).scalar_one()
    admin_id, _, phone = await make_staff(Role.ADMIN)
    admin = await _login(api, phone)
    bid = (await api.post("/admin/billers", headers=admin,
                          json={"category_id": cat, "code": "w_" + uuid4().hex[:8], "name": "AquaCo"})).json()["id"]
    sid = (await api.post(f"/admin/billers/{bid}/services", headers=admin, json={
        "code": "water_bill", "name": "Water", "min_amount": "10.00", "max_amount": "900.00"})).json()["services"][0]["id"]
    await api.patch(f"/admin/billers/{bid}", headers=admin, json={"name": "AquaCo Egypt"})
    await api.patch(f"/admin/billers/services/{sid}", headers=admin, json={"max_amount": "1000.00"})
    await api.delete(f"/admin/billers/services/{sid}", headers=admin)
    await api.delete(f"/admin/billers/{bid}", headers=admin)

    biller_rows = await _audit_actions(factory, "biller", bid)
    assert [r.action for r in biller_rows] == [
        "admin.biller.create", "admin.service.create", "admin.biller.update", "admin.biller.disable"]
    service_rows = await _audit_actions(factory, "service", sid)
    assert [r.action for r in service_rows] == ["admin.service.update", "admin.service.disable"]
    assert {(r.actor_user_id, r.actor_role) for r in biller_rows + service_rows} == {(admin_id, "admin")}


async def test_failed_admin_action_leaves_no_audit_row(api, factory, make_staff):
    """The audit row and the change share one transaction: no change, no audit."""
    admin_id, _, phone = await make_staff(Role.ADMIN)
    admin = await _login(api, phone)
    r = await api.delete("/admin/billers/999999999", headers=admin)
    assert r.status_code == 404
    assert await _audit_actions(factory, "biller", 999999999) == []


# --- biller admin error handling (these used to return 500) -------------------------------------

async def test_biller_admin_errors_are_4xx_not_500(api, factory, make_staff):
    async with factory() as s, s.begin():
        cat = (await s.execute(text(
            "INSERT INTO biller_categories (code, name) VALUES (:c, 'Mobile') RETURNING id"),
            {"c": "cat_" + uuid4().hex[:8]})).scalar_one()
    _, _, phone = await make_staff(Role.ADMIN)
    admin = await _login(api, phone)
    code = "e_" + uuid4().hex[:8]

    # unknown ids -> 404
    assert (await api.delete("/admin/billers/999999999", headers=admin)).status_code == 404
    assert (await api.patch("/admin/billers/999999999", headers=admin, json={"name": "x"})).status_code == 404
    assert (await api.delete("/admin/billers/services/999999999", headers=admin)).status_code == 404
    assert (await api.patch("/admin/billers/services/999999999", headers=admin, json={"name": "x"})).status_code == 404
    svc_body = {"code": "bill", "name": "Bill", "min_amount": "10.00", "max_amount": "100.00"}
    assert (await api.post("/admin/billers/999999999/services", headers=admin, json=svc_body)).status_code == 404
    # unknown category -> 404
    assert (await api.post("/admin/billers", headers=admin, json={"category_id": 999999999, "code": code, "name": "X"})).status_code == 404

    bid = (await api.post("/admin/billers", headers=admin, json={"category_id": cat, "code": code, "name": "X"})).json()["id"]
    assert (await api.patch(f"/admin/billers/{bid}", headers=admin, json={"category_id": 999999999})).status_code == 404
    # duplicate biller code -> 400, bad code -> 400
    assert (await api.post("/admin/billers", headers=admin, json={"category_id": cat, "code": code, "name": "Y"})).status_code == 400
    assert (await api.post("/admin/billers", headers=admin, json={"category_id": cat, "code": "BAD CODE", "name": "Y"})).status_code == 400

    # invalid amount ranges -> 400 (create and update)
    bad = {**svc_body, "min_amount": "0"}
    assert (await api.post(f"/admin/billers/{bid}/services", headers=admin, json=bad)).status_code == 400
    bad = {**svc_body, "min_amount": "50.00", "max_amount": "10.00"}
    assert (await api.post(f"/admin/billers/{bid}/services", headers=admin, json=bad)).status_code == 400
    sid = (await api.post(f"/admin/billers/{bid}/services", headers=admin, json=svc_body)).json()["services"][0]["id"]
    assert (await api.patch(f"/admin/billers/services/{sid}", headers=admin, json={"max_amount": "5.00"})).status_code == 400
    # duplicate service code -> 409
    assert (await api.post(f"/admin/billers/{bid}/services", headers=admin, json=svc_body)).status_code == 409
