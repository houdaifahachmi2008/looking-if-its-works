import json
import time
from datetime import datetime, timedelta, timezone

import stripe

from conftest import PASSWORD, make_account, set_plan

SECRET = "whsec_test_secret"


def signed(payload: dict) -> tuple[bytes, str]:
    body = json.dumps(payload).encode()
    ts = int(time.time())
    sig = stripe.WebhookSignature._compute_signature(f"{ts}.{body.decode()}", SECRET)
    return body, f"t={ts},v1={sig}"


def _sub_event(eid, org_id, status, etype="customer.subscription.updated", plan_code="premium"):
    return {"id": eid, "object": "event", "type": etype, "data": {"object": {
        "id": f"sub_{org_id[:8]}", "object": "subscription", "customer": "cus_test", "status": status,
        "cancel_at_period_end": False, "current_period_end": int(time.time()) + 30 * 86400,
        "metadata": {"organisation_id": org_id, "plan_code": plan_code}, "items": {"data": []}}}}


def test_webhook_rejects_bad_signature(client):
    body, _ = signed({"id": "evt_x", "type": "x", "data": {"object": {}}})
    assert client.post("/api/billing/webhook", content=body, headers={"stripe-signature": "t=1,v1=deadbeef"}).status_code == 400


def test_webhook_updates_subscription_idempotently(client):
    acc = make_account(client, plan="starter", status="trialing")
    body, sig = signed(_sub_event("evt_1_" + acc.org_id, acc.org_id, "active"))
    r = client.post("/api/billing/webhook", content=body, headers={"stripe-signature": sig})
    assert r.json() == {"received": True, "outcome": "subscription_active"}
    sub = acc.get("/api/billing/subscription").json()
    assert sub["status"] == "active" and sub["plan"]["code"] == "premium"
    assert client.post("/api/billing/webhook", content=body, headers={"stripe-signature": sig}).json()["outcome"] == "duplicate"


def test_payment_failure_and_cancellation_block_access(client):
    acc = make_account(client, plan="professional")
    from app.db import system_session
    from app.models import Organisation
    with system_session() as db:
        db.get(Organisation, acc.org_id).stripe_customer_id = f"cus_{acc.org_id[:10]}"
        db.commit()
    body, sig = signed({"id": "evt_pf_" + acc.org_id, "type": "invoice.payment_failed",
                        "data": {"object": {"customer": f"cus_{acc.org_id[:10]}"}}})
    assert client.post("/api/billing/webhook", content=body, headers={"stripe-signature": sig}).json()["outcome"] == "past_due_grace"
    # grace period (AUD-27): still writable, with the warning data the UI needs
    assert acc.post("/api/vehicles", json={"brand": "Ford"}).status_code == 201
    sub = acc.get("/api/billing/subscription").json()
    assert sub["status"] == "past_due" and sub["usable"] and sub["in_payment_grace"] and sub["grace_until"]
    assert any(n["kind"] == "payment_failed" for n in acc.get("/api/notifications").json())
    # grace over -> read-only
    from datetime import datetime, timedelta, timezone
    from conftest import set_plan
    set_plan(acc.org_id, "professional", status="past_due", grace_until=datetime.now(timezone.utc) - timedelta(minutes=1))
    assert acc.post("/api/vehicles", json={"brand": "Ford"}).json()["detail"] == "subscription_inactive"
    body, sig = signed(_sub_event("evt_del_" + acc.org_id, acc.org_id, "canceled", "customer.subscription.deleted"))
    client.post("/api/billing/webhook", content=body, headers={"stripe-signature": sig})
    assert acc.get("/api/billing/subscription").json()["status"] == "canceled"
    assert acc.get("/api/vehicles").status_code == 200  # read access to own data remains (export/GDPR)


def test_expired_trial_is_enforced_server_side(client):
    acc = make_account(client)
    set_plan(acc.org_id, "professional", status="trialing", trial_ends_at=datetime.now(timezone.utc) - timedelta(days=1))
    assert acc.post("/api/vehicles", json={"brand": "Ford"}).status_code == 402


def test_vehicle_limit_and_archive(client):
    acc = make_account(client, plan="starter")
    from app.db import system_session
    from app.models import Plan
    from sqlalchemy import select
    with system_session() as db:
        p = db.scalars(select(Plan).where(Plan.code == "starter")).first()
        old, p.max_active_vehicles = p.max_active_vehicles, 2
        db.commit()
    try:
        a = acc.post("/api/vehicles", json={"brand": "A"}).json()
        acc.post("/api/vehicles", json={"brand": "B"})
        assert acc.post("/api/vehicles", json={"brand": "C"}).json()["detail"] == "vehicle_limit_reached"
        acc.post(f"/api/vehicles/{a['id']}/archive")  # archived vehicles do not count
        assert acc.post("/api/vehicles", json={"brand": "C"}).status_code == 201
        assert acc.post(f"/api/vehicles/{a['id']}/unarchive").json()["detail"] == "vehicle_limit_reached"
        assert acc.get("/api/vehicles?archived=true").json()["total"] == 1
    finally:
        with system_session() as db:
            db.scalars(select(Plan).where(Plan.code == "starter")).first().max_active_vehicles = old
            db.commit()


def test_starter_plan_cannot_invite_employees(client):
    acc = make_account(client, plan="starter")
    assert acc.post("/api/organisation/invitations", json={"email": "e@x.be", "role": "employee"}).json()["detail"] == \
        "feature_not_in_plan:multiple_employees"


def test_vehicle_crud_search_and_status(client, owner):
    v = owner.post("/api/vehicles", json={"brand": "Peugeot", "model": "308", "vin": "vf3 lbyhzp jS123456",
                                          "registration_number": "2-xyz-987"}).json()
    assert v["vin"] == "VF3LBYHZPJS123456" and v["registration_number"] == "2XYZ987" and v["reference"].startswith("AC-")
    assert owner.post("/api/vehicles", json={"status": "flying"}).status_code == 422
    assert owner.get("/api/vehicles?q=2-XYZ").json()["total"] == 1
    assert owner.get("/api/vehicles?q=308").json()["total"] == 1
    s = owner.patch(f"/api/vehicles/{v['id']}", json={"status": "sold", "mileage_km": 120000}).json()
    assert s["status"] == "sold" and s["sold_at"] and "mileage_km" in s["confirmed_fields"]
    hist = owner.get(f"/api/vehicles/{v['id']}/timeline").json()
    assert hist[0]["action"] == "vehicle.updated" and hist[0]["details"]["changes"]["mileage_km"]["to"] == "120000"


def test_admin_panel_access_and_rule_versioning(client):
    user = make_account(client)
    assert user.get("/api/admin/organisations").status_code == 403
    admin = make_account(client, email="admin@platform.be")
    assert admin.get("/api/admin/organisations").status_code == 200
    ov = admin.get("/api/admin/overview").json()
    assert ov["organisations"] >= 2
    for path in ("/api/admin/usage", "/api/admin/ai", "/api/admin/errors", "/api/admin/activity", "/api/admin/users", "/api/admin/plans"):
        assert admin.get(path).status_code == 200, path
    rule = next(r for r in admin.get("/api/admin/rules").json() if r["code"] == "BE-CARPASS-RECENT")
    new = {**{k: rule[k] for k in ("code", "category", "applies_to", "title", "description", "check_type", "severity",
                                   "legal_source", "source_url", "effective_date", "review_date", "is_active")},
           "params": {"doc_type": "car_pass", "max_age_days": 90}, "legal_review_status": "pending_legal_review",
           "change_note": "Test change"}
    r = admin.post("/api/admin/rules", json=new)
    assert r.status_code == 201 and r.json()["version"] == rule["version"] + 1
    hist = admin.get("/api/admin/rules/BE-CARPASS-RECENT/history").json()
    assert [h["is_current"] for h in hist][:2] == [True, False]
    assert admin.post("/api/admin/rules", json={**new, "check_type": "eval_python"}).status_code == 422
    # restore original params for other tests
    admin.post("/api/admin/rules", json={**new, "params": rule["params"], "change_note": "restore"})
    plans = admin.get("/api/admin/plans").json()
    starter = next(p for p in plans if p["code"] == "starter")
    r = admin.put(f"/api/admin/plans/{starter['id']}", json={**{k: starter[k] for k in (
        "code", "name", "currency", "max_active_vehicles", "max_members", "max_ai_analyses_per_month", "features",
        "is_active", "sort_order")}, "price_cents": 5900, "stripe_price_id": None})
    assert r.json()["price_cents"] == 5900
    admin.put(f"/api/admin/plans/{starter['id']}", json={**{k: starter[k] for k in starter if k not in ("id",)}})
    # admins have no endpoint exposing dealership documents
    paths = {r.path for r in client.app.routes if hasattr(r, "path")}
    assert not any(p.startswith("/api/admin") and "document" in p for p in paths)
    assert admin.patch(f"/api/admin/users/{user.token and admin.get('/api/admin/users?q=' + user.email.split('@')[0]).json()[0]['id']}",
                       json={"is_active": False}).status_code == 200
    assert user.get("/api/auth/me").status_code == 401
