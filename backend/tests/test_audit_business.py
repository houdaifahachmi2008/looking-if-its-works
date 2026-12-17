"""Audit tests for subscription changes and concurrency (synthetic data, no real Stripe calls)."""
import json
import threading
import time
import uuid

import stripe
from sqlalchemy import func, select

from conftest import make_account
from synthetic_docs import car_pass, inspection, registration

SECRET = "whsec_test_secret"


def _post_event(client, event: dict):
    body = json.dumps(event).encode()
    ts = int(time.time())
    sig = f"t={ts},v1={stripe.WebhookSignature._compute_signature(f'{ts}.{body.decode()}', SECRET)}"
    return client.post("/api/billing/webhook", content=body, headers={"stripe-signature": sig})


def _sub_event(org_id, price_id, status="active", etype="customer.subscription.updated", created=None,
               metadata_plan="starter", cancel_at_period_end=False, sub_id=None):
    return {"id": f"evt_{uuid.uuid4().hex}", "type": etype, "created": created or int(time.time()),
            "data": {"object": {"id": sub_id or f"sub_{org_id[:8]}", "customer": f"cus_{org_id[:8]}", "status": status,
                                "cancel_at_period_end": cancel_at_period_end,
                                "current_period_end": int(time.time()) + 20 * 86400,
                                "metadata": {"organisation_id": org_id, "plan_code": metadata_plan},
                                "items": {"data": [{"price": {"id": price_id}}] if price_id else []}}}}


class _prices:
    """Temporarily give the seeded plans Stripe price ids (restored afterwards)."""
    MAP = {"starter": "price_test_starter", "professional": "price_test_pro", "premium": "price_test_premium"}

    def __enter__(self):
        from app.db import system_session
        from app.models import Plan
        with system_session() as db:
            self.old = {p.code: p.stripe_price_id for p in db.scalars(select(Plan))}
            for p in db.scalars(select(Plan)):
                p.stripe_price_id = self.MAP.get(p.code)
            db.commit()
        return self.MAP

    def __exit__(self, *a):
        from app.db import system_session
        from app.models import Plan
        with system_session() as db:
            for p in db.scalars(select(Plan)):
                p.stripe_price_id = self.old.get(p.code)
            db.commit()


def _plan(acc):
    return acc.get("/api/billing/subscription").json()


def test_upgrade_and_downgrade_follow_the_stripe_price(client):
    """Billing-portal plan changes arrive as subscription.updated with a NEW price but the OLD metadata."""
    acc = make_account(client, plan="starter")
    with _prices() as prices:
        t = int(time.time())
        assert _post_event(client, _sub_event(acc.org_id, prices["premium"], created=t)).status_code == 200
        assert _plan(acc)["plan"]["code"] == "premium"
        for i in range(20):  # premium allows 200
            assert acc.post("/api/vehicles", json={"brand": "Audi", "model": f"A{i}"}).status_code == 201
        # downgrade to starter (15 vehicles): metadata still says "starter" from checkout - price decides
        assert _post_event(client, _sub_event(acc.org_id, prices["starter"], created=t + 10,
                                              metadata_plan="premium")).status_code == 200
        assert _plan(acc)["plan"]["code"] == "starter"
        r = acc.post("/api/vehicles", json={"brand": "Audi", "model": "over-limit"})
        assert r.status_code in (402, 403), r.text  # over the new limit: no new vehicles
        assert acc.get("/api/vehicles").status_code == 200  # existing data stays readable
        # upgrade again
        _post_event(client, _sub_event(acc.org_id, prices["professional"], created=t + 20))
        assert _plan(acc)["plan"]["code"] == "professional"
        assert acc.post("/api/vehicles", json={"brand": "Audi", "model": "fits-now"}).status_code == 201


def test_unknown_price_keeps_current_plan_and_is_logged(client):
    acc = make_account(client, plan="professional")
    with _prices():
        _post_event(client, _sub_event(acc.org_id, "price_not_configured", metadata_plan="premium"))
    assert _plan(acc)["plan"]["code"] == "professional"  # not silently switched to the metadata plan
    from app.db import system_session
    from app.models import ErrorLog
    with system_session() as db:
        assert db.scalar(select(func.count()).select_from(ErrorLog).where(
            ErrorLog.message.contains("price_not_configured"))) >= 1


def test_cancellation_lifecycle(client):
    acc = make_account(client, plan="professional")
    v = acc.post("/api/vehicles", json={"brand": "Audi"}).json()
    with _prices() as prices:
        t = int(time.time())
        # cancel at period end: still fully usable until Stripe deletes the subscription
        _post_event(client, _sub_event(acc.org_id, prices["professional"], created=t, cancel_at_period_end=True))
        s = _plan(acc)
        assert s["status"] == "active" and s["cancel_at_period_end"] is True
        assert acc.patch(f"/api/vehicles/{v['id']}", json={"color": "Blauw"}).status_code == 200
        # period over -> deleted
        _post_event(client, _sub_event(acc.org_id, prices["professional"], status="canceled", created=t + 5,
                                       etype="customer.subscription.deleted"))
        assert _plan(acc)["status"] == "canceled"
        assert acc.post("/api/vehicles", json={"brand": "BMW"}).status_code == 402
        assert acc.patch(f"/api/vehicles/{v['id']}", json={"color": "Rood"}).status_code == 402
        # data remains accessible for export (GDPR / portability) after cancellation
        assert acc.get(f"/api/vehicles/{v['id']}").status_code == 200
        assert acc.get("/api/organisation/export").status_code == 200
        # resubscribe (new subscription id) restores access
        _post_event(client, _sub_event(acc.org_id, prices["starter"], created=t + 60, sub_id=f"sub_new_{acc.org_id[:6]}"))
        assert _plan(acc)["status"] == "active"
        assert acc.patch(f"/api/vehicles/{v['id']}", json={"color": "Groen"}).status_code == 200


def test_concurrent_duplicate_webhook_deliveries_apply_once(client):
    """Stripe retries can arrive in parallel on several instances; the event must be applied exactly once."""
    acc = make_account(client, plan="starter")
    event = _sub_event(acc.org_id, None, metadata_plan="premium")
    results: list[int] = []
    barrier = threading.Barrier(8)

    def deliver():
        barrier.wait()
        results.append(_post_event(client, event).status_code)
    threads = [threading.Thread(target=deliver) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results == [200] * 8, results
    from app.db import system_session
    from app.models import AuditLog, StripeEvent
    with system_session() as db:
        assert db.scalar(select(func.count()).select_from(StripeEvent).where(StripeEvent.id == event["id"])) == 1
        synced = db.scalar(select(func.count()).select_from(AuditLog).where(
            AuditLog.organisation_id == acc.org_id, AuditLog.action == "billing.subscription_synced"))
    assert synced == 1, synced
    assert _plan(acc)["plan"]["code"] == "premium"


def test_concurrent_cross_checks_leave_one_current_finding_set(client):
    """Two workers analysing the same vehicle simultaneously must not duplicate current findings."""
    from app.db import system_session
    from app.models import AIAnalysis, ComplianceFinding as Finding
    from app.services.pipeline import execute
    acc = make_account(client, plan="premium")
    v = acc.post("/api/vehicles", json={"brand": "Volkswagen", "mileage_km": 50000}).json()
    for name, f in (("cp.pdf", car_pass), ("reg.pdf", registration), ("insp.pdf", inspection)):
        acc.post(f"/api/vehicles/{v['id']}/documents", files={"file": (name, f(), "application/pdf")})
    with system_session() as db:
        ids = []
        for _ in range(4):
            a = AIAnalysis(organisation_id=acc.org_id, vehicle_id=v["id"], kind="cross_check", status="running", priority=0)
            db.add(a)
            db.flush()
            ids.append(a.id)
        db.commit()
    barrier = threading.Barrier(len(ids))
    errors = []

    def run(aid):
        barrier.wait()
        try:
            execute(aid)
        except Exception as e:  # pragma: no cover - surfaced by the assert
            errors.append(repr(e))
    threads = [threading.Thread(target=run, args=(i,)) for i in ids]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors, errors
    with system_session() as db:
        rows = db.execute(select(Finding.category, Finding.code, Finding.params).where(
            Finding.vehicle_id == v["id"], Finding.is_current.is_(True), Finding.advertisement_id.is_(None))).all()
        assert rows, "no findings produced"
        from collections import Counter
        dup = {k: n for k, n in Counter((c, code, json.dumps(p, sort_keys=True)) for c, code, p in rows).items() if n > 1}
        assert not dup, dup
        assert all(s == "done" for s in db.scalars(select(AIAnalysis.status).where(AIAnalysis.id.in_(ids))))
