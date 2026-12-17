"""Pilot preparation: sessions, pilot mode, payment grace, monitoring/alerting, redaction, streaming export,
and the low-severity audit fixes. All data is synthetic; no external service is contacted."""
import gzip
import json
import os
import threading
import time
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

import jwt
import pytest
from sqlalchemy import func, select

from app import ratelimit
from app.config import get_settings
from app.db import system_session
from app.models import AIAnalysis, AuditLog, ErrorLog, Organisation, Subscription, UsageRecord, UserSession
from app.services import email as mailer
from conftest import PASSWORD, _token_from_outbox, make_account, set_plan
from synthetic_docs import car_pass, scanned_registration_with_person_png
from test_billing_admin_vehicles import _sub_event, signed


def _bearer(tok):
    return {"Authorization": f"Bearer {tok}"}


def _admin(client):
    """The platform admin of the test configuration (PLATFORM_ADMIN_EMAILS=admin@platform.be)."""
    from app.models import User
    with system_session() as db:
        exists = db.scalar(select(func.count(User.id)).where(User.email == "admin@platform.be"))
    if not exists:
        make_account(client, email="admin@platform.be")
    tok = client.post("/api/auth/login", json={"email": "admin@platform.be", "password": PASSWORD}).json()["access_token"]
    client.cookies.clear()
    return _bearer(tok)


# ------------------------------------------------------------------ 4. session invalidation on logout
def test_logout_revokes_the_token_server_side(client):
    acc = make_account(client)
    copied = acc.token  # e.g. stolen from a shared computer before the user logged out
    assert client.get("/api/auth/me", headers=_bearer(copied)).status_code == 200
    assert client.post("/api/auth/logout", headers=_bearer(copied)).status_code == 200
    r = client.get("/api/auth/me", headers=_bearer(copied))
    assert r.status_code == 401 and r.json()["detail"] == "session_ended"
    # logging out again (or with garbage) still succeeds and reveals nothing
    assert client.post("/api/auth/logout", headers=_bearer(copied)).status_code == 200
    assert client.post("/api/auth/logout", headers=_bearer("not-a-token")).status_code == 200


def test_logout_via_cookie_revokes_session(client):
    acc = make_account(client)
    r = client.post("/api/auth/login", json={"email": acc.email, "password": PASSWORD})
    tok = r.json()["access_token"]
    assert client.post("/api/auth/logout", headers={"X-AutoCheck-Client": "web"}).status_code == 200  # cookie only
    client.cookies.clear()
    assert client.get("/api/auth/me", headers=_bearer(tok)).json()["detail"] == "session_ended"
    assert client.get("/api/auth/me", headers=_bearer(acc.token)).status_code == 200  # other session unaffected


def test_logout_all_ends_every_session(client):
    acc = make_account(client)
    second = client.post("/api/auth/login", json={"email": acc.email, "password": PASSWORD}).json()["access_token"]
    client.cookies.clear()
    assert client.post("/api/auth/logout-all", headers=_bearer(acc.token)).status_code == 200
    for t in (acc.token, second):
        assert client.get("/api/auth/me", headers=_bearer(t)).status_code == 401
    with system_session() as db:
        uid = jwt.decode(second, options={"verify_signature": False})["sub"]
        assert db.scalar(select(func.count(UserSession.id)).where(
            UserSession.user_id == uuid.UUID(uid), UserSession.revoked_at.is_(None))) == 0


def test_token_without_session_id_is_rejected(client):
    acc = make_account(client)
    claims = jwt.decode(acc.token, options={"verify_signature": False})
    claims.pop("sid")
    forged = jwt.encode(claims, get_settings().jwt_secret, algorithm="HS256")
    r = client.get("/api/auth/me", headers=_bearer(forged))
    assert r.status_code == 401 and r.json()["detail"] == "invalid_token"


def test_expired_sessions_are_purged(client):
    from app.maintenance import purge_expired_sessions
    acc = make_account(client)
    sid = jwt.decode(acc.token, options={"verify_signature": False})["sid"]
    with system_session() as db:
        db.get(UserSession, uuid.UUID(sid)).expires_at = datetime.now(timezone.utc) - timedelta(days=8)
        db.commit()
    assert client.get("/api/auth/me", headers=_bearer(acc.token)).json()["detail"] == "session_ended"
    assert purge_expired_sessions() >= 1
    with system_session() as db:
        assert db.get(UserSession, uuid.UUID(sid)) is None


# ------------------------------------------------------------------ AUD-30: lockout notice + reset unlocks
def test_lockout_sends_notice_and_password_reset_unlocks(client, monkeypatch):
    monkeypatch.setattr(ratelimit, "ENABLED", True)
    ratelimit.reset()
    try:
        acc = make_account(client)
        for i in range(10):
            client.post("/api/auth/login", json={"email": acc.email, "password": "wrong"},
                        headers={"X-Forwarded-For": f"198.51.100.{i}"})
        notices = [m for m in mailer.OUTBOX if m["to"] == acc.email and m["template"] == "account_locked"]
        assert len(notices) == 1 and "/forgot-password" in notices[0]["link"]
        assert client.post("/api/auth/login", json={"email": acc.email, "password": PASSWORD}).status_code == 429
        client.post("/api/auth/forgot-password", json={"email": acc.email})
        tok = _token_from_outbox(acc.email, "reset_password")
        assert client.post("/api/auth/reset-password", json={"token": tok, "password": "Nieuw-Wachtwoord-77"}).status_code == 200
        assert client.post("/api/auth/login", json={"email": acc.email, "password": "Nieuw-Wachtwoord-77"},
                           headers={"X-Forwarded-For": "198.51.100.200"}).status_code == 200
    finally:
        ratelimit.reset()


# ------------------------------------------------------------------ 8. pilot mode
@pytest.fixture()
def pilot_mode(monkeypatch):
    s = get_settings()
    label = f"Garage Pilot {uuid.uuid4().hex[:6]}"
    code = f"PILOT-{uuid.uuid4().hex[:10].upper()}"
    monkeypatch.setattr(s, "pilot_mode", True)
    monkeypatch.setattr(s, "pilot_signup_codes", f"{code}={label}, OTHER-CODE-123=Other Garage")
    return code, label


def _register(client, code=None, email=None):
    email = email or f"owner-{uuid.uuid4().hex[:8]}@pilotgarage.be"
    body = {"email": email, "password": PASSWORD, "full_name": "Pilot Owner", "organisation_name": "Pilot Garage",
            "language": "nl"}
    if code is not None:
        body["pilot_code"] = code
    return client.post("/api/auth/register", json=body), email


def test_pilot_mode_requires_valid_code(client, pilot_mode):
    code, label = pilot_mode
    assert client.get("/api/auth/signup-mode").json() == {"pilot_mode": True}
    assert _register(client)[0].json()["detail"] == "pilot_code_required"
    assert _register(client, "WRONG")[0].json()["detail"] == "pilot_code_required"
    r, email = _register(client, code)
    assert r.status_code == 201
    assert client.post("/api/auth/verify-email", json={"token": _token_from_outbox(email, "verify_email")}).status_code == 200
    tok = client.post("/api/auth/login", json={"email": email, "password": PASSWORD}).json()["access_token"]
    client.cookies.clear()
    org = client.get("/api/auth/me", headers=_bearer(tok)).json()["organisations"][0]
    assert org["is_pilot"] is True and org["pilot_ends_at"]
    sub = client.get("/api/billing/subscription", headers={**_bearer(tok), "X-Organisation-Id": org["id"]}).json()
    assert sub["plan"]["code"] == "pilot" and sub["status"] == "active" and sub["is_pilot"]
    assert sub["plan"]["max_active_vehicles"] == 50 and sub["plan"]["max_members"] == 5
    assert sub["plan"]["max_ai_analyses_per_month"] == 400
    # the same code cannot create a second organisation
    assert _register(client, code)[0].json()["detail"] == "pilot_code_already_used"


def test_pilot_account_cannot_buy_and_becomes_read_only_after_end(client, pilot_mode, monkeypatch):
    code, _ = pilot_mode
    r, email = _register(client, code)
    client.post("/api/auth/verify-email", json={"token": _token_from_outbox(email, "verify_email")})
    tok = client.post("/api/auth/login", json={"email": email, "password": PASSWORD}).json()["access_token"]
    client.cookies.clear()
    org_id = client.get("/api/auth/me", headers=_bearer(tok)).json()["organisations"][0]["id"]
    h = {**_bearer(tok), "X-Organisation-Id": org_id}
    monkeypatch.setattr(get_settings(), "stripe_secret_key", "sk_test_dummy")
    r = client.post("/api/billing/checkout", headers=h, json={"plan_code": "premium", "interval": "month"})
    assert r.status_code == 409 and r.json()["detail"] == "pilot_account_no_billing"
    assert client.post("/api/vehicles", headers=h, json={"brand": "Opel"}).status_code == 201
    set_plan(org_id, "pilot", current_period_end=datetime.now(timezone.utc) - timedelta(minutes=1))
    assert client.post("/api/vehicles", headers=h, json={"brand": "Opel"}).json()["detail"] == "subscription_inactive"
    assert client.get("/api/vehicles", headers=h).status_code == 200  # data stays readable / exportable


def test_pilot_signup_closed_outside_pilot_mode_is_normal_trial(client):
    assert client.get("/api/auth/signup-mode").json() == {"pilot_mode": False}
    acc = make_account(client)
    assert acc.get("/api/billing/subscription").json()["is_pilot"] is False


def test_admin_can_mark_and_list_pilot_accounts(client):
    admin = _admin(client)
    acc = make_account(client, plan="starter", status="trialing")
    r = client.patch(f"/api/admin/organisations/{acc.org_id}/pilot", headers=admin,
                     json={"is_pilot": True, "pilot_label": "Garage Synthetic A"})
    assert r.status_code == 200 and r.json()["is_pilot"] is True
    rows = client.get("/api/admin/organisations?pilot=true", headers=admin).json()
    rows = rows["items"] if isinstance(rows, dict) else rows
    assert any(o["id"] == acc.org_id and o["pilot_label"] == "Garage Synthetic A" for o in rows)
    overview = {o["id"]: o for o in client.get("/api/admin/pilot", headers=admin).json()}
    row = overview[acc.org_id]
    assert row["max_ai_per_month"] == 400 and row["active_vehicles"] == 0 and row["days_left"] >= 89
    assert "documents_total" in row and "subscription_status" in row
    assert acc.get("/api/billing/subscription").json()["plan"]["code"] == "pilot"
    # end the pilot -> normal trial, so the garage can subscribe
    r = client.patch(f"/api/admin/organisations/{acc.org_id}/pilot", headers=admin, json={"is_pilot": False})
    assert r.json()["is_pilot"] is False
    sub = acc.get("/api/billing/subscription").json()
    assert sub["status"] == "trialing" and sub["plan"]["code"] == "professional"
    with system_session() as db:
        assert db.scalar(select(func.count(AuditLog.id)).where(
            AuditLog.organisation_id == uuid.UUID(acc.org_id), AuditLog.action == "admin.pilot_updated")) == 2
    # a regular user cannot use the pilot endpoints
    assert client.get("/api/admin/pilot", headers=_bearer(acc.token)).status_code == 403


def test_admin_cannot_turn_paying_customer_into_pilot(client):
    admin = _admin(client)
    acc = make_account(client, plan="premium")
    with system_session() as db:
        db.get(Organisation, uuid.UUID(acc.org_id)).stripe_customer_id = "cus_paid"
        db.scalars(select(Subscription).where(Subscription.organisation_id == uuid.UUID(acc.org_id))).one() \
            .stripe_subscription_id = "sub_paid"
        db.commit()
    r = client.patch(f"/api/admin/organisations/{acc.org_id}/pilot", headers=admin, json={"is_pilot": True})
    assert r.status_code == 409 and r.json()["detail"] == "has_paid_subscription"


def test_platform_admin_rights_end_when_removed_from_list(client, monkeypatch):
    """AUD-42: a stored is_platform_admin flag alone is not enough."""
    admin = _admin(client)
    assert client.get("/api/admin/pilot", headers=admin).status_code == 200
    monkeypatch.setattr(get_settings(), "platform_admin_emails", "someone-else@platform.be")
    assert client.get("/api/admin/pilot", headers=admin).status_code == 403


# ------------------------------------------------------------------ 6. payment grace period
def test_grace_period_from_subscription_update_and_cleared_when_paid(client):
    acc = make_account(client, plan="professional")
    body, sig = signed(_sub_event("evt_pd_" + acc.org_id, acc.org_id, "past_due", plan_code="professional"))
    client.post("/api/billing/webhook", content=body, headers={"stripe-signature": sig})
    sub = acc.get("/api/billing/subscription").json()
    assert sub["in_payment_grace"] is True
    until = datetime.fromisoformat(sub["grace_until"])
    assert timedelta(days=6, hours=23) < until - datetime.now(timezone.utc) <= timedelta(days=7)
    # a second failure does not extend the grace period
    body, sig = signed(_sub_event("evt_pd2_" + acc.org_id, acc.org_id, "past_due", plan_code="professional"))
    client.post("/api/billing/webhook", content=body, headers={"stripe-signature": sig})
    assert acc.get("/api/billing/subscription").json()["grace_until"] == sub["grace_until"]
    # paid -> back to normal
    body, sig = signed(_sub_event("evt_ok_" + acc.org_id, acc.org_id, "active", plan_code="professional"))
    client.post("/api/billing/webhook", content=body, headers={"stripe-signature": sig})
    sub = acc.get("/api/billing/subscription").json()
    assert sub["status"] == "active" and sub["in_payment_grace"] is False and sub["grace_until"] is None


def test_payment_failed_email_to_owner_once(client):
    acc = make_account(client, plan="professional")
    with system_session() as db:
        db.get(Organisation, uuid.UUID(acc.org_id)).stripe_customer_id = f"cus_g_{acc.org_id[:8]}"
        db.commit()
    for i in range(2):
        body, sig = signed({"id": f"evt_pf{i}_{acc.org_id}", "type": "invoice.payment_failed",
                            "data": {"object": {"customer": f"cus_g_{acc.org_id[:8]}"}}})
        client.post("/api/billing/webhook", content=body, headers={"stripe-signature": sig})
    mails = [m for m in mailer.OUTBOX if m["to"] == acc.email and m["template"] == "payment_failed"]
    assert len(mails) == 1 and mails[0]["grace_until"]


# ------------------------------------------------------------------ AUD-29 / AUD-31
def test_member_limit_enforced_when_invitation_is_accepted(client):
    owner = make_account(client, plan="starter")  # starter: max_members
    from app.models import Plan
    with system_session() as db:
        maxm = db.scalars(select(Plan).where(Plan.code == "starter")).one().max_members
    emails = [f"m{i}-{uuid.uuid4().hex[:6]}@dealer-limit.be" for i in range(maxm)]
    for e in emails:  # invitations may be outstanding beyond the limit...
        assert owner.post("/api/organisation/invitations", json={"email": e, "role": "employee"}).status_code in (201, 402)
    toks = [_token_from_outbox(e, "invitation") for e in emails if any(
        m["to"] == e and m["template"] == "invitation" for m in mailer.OUTBOX)]
    results = [client.post("/api/auth/invitations/accept", json={"token": t, "full_name": "Emp", "password": PASSWORD})
               for t in toks]
    client.cookies.clear()
    # ...but accepting can never push the organisation past the plan's member limit
    assert len(owner.get("/api/organisation/members").json()) <= maxm
    if len(toks) >= maxm:
        assert results[-1].status_code == 402 and results[-1].json()["detail"] == "member_limit_reached"


def test_employee_can_delete_photo_but_not_document(client, token_from_outbox):
    owner = make_account(client, plan="professional")
    email = f"emp-{uuid.uuid4().hex[:6]}@dealer-del.be"
    owner.post("/api/organisation/invitations", json={"email": email, "role": "employee"})
    r = client.post("/api/auth/invitations/accept", json={"token": token_from_outbox(email, "invitation"),
                                                          "full_name": "Emp", "password": PASSWORD})
    client.cookies.clear()
    emp_h = {**_bearer(r.json()["access_token"]), "X-Organisation-Id": owner.org_id}
    v = owner.post("/api/vehicles", json={"brand": "Seat"}).json()
    doc = owner.post(f"/api/vehicles/{v['id']}/documents", files={"file": ("cp.pdf", car_pass(), "application/pdf")}).json()
    photo = owner.post(f"/api/vehicles/{v['id']}/documents", data={"kind": "photo"},
                       files={"file": ("p.png", scanned_registration_with_person_png(), "image/png")}).json()
    r = client.delete(f"/api/documents/{doc['id']}", headers=emp_h)
    assert r.status_code == 403 and r.json()["detail"] == "insufficient_role"
    assert client.delete(f"/api/documents/{photo['id']}", headers=emp_h).status_code in (200, 204)
    assert owner.delete(f"/api/documents/{doc['id']}").status_code in (200, 204)


# ------------------------------------------------------------------ AUD-33 / AUD-34 / client errors
def test_public_health_is_minimal_and_queue_check(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/health/queue").json() == {"status": "ok"}
    acc = make_account(client)
    with system_session() as db:
        job = AIAnalysis(organisation_id=uuid.UUID(acc.org_id), kind="cross_check", status="queued",
                         created_at=datetime.now(timezone.utc) - timedelta(minutes=30))
        db.add(job)
        db.commit()
        jid = job.id
    try:
        r = client.get("/api/health/queue")
        assert r.status_code == 503 and r.json() == {"status": "queue_stalled"}
        h = client.get("/api/admin/health", headers=_admin(client)).json()
        assert h["queue"]["queued"] >= 1 and h["queue"]["oldest_queued_minutes"] >= 29
        assert h["error_monitoring"] is False  # no SENTRY_DSN in tests
    finally:
        with system_session() as db:
            db.delete(db.get(AIAnalysis, jid))
            db.commit()


def test_request_body_size_limit(client):
    big = b"x" * (get_settings().max_request_mb * 1024 * 1024 + 1)
    r = client.post("/api/client-errors", content=big, headers={"Content-Type": "application/json"})
    assert r.status_code == 413 and r.json()["detail"] == "request_too_large"

    def chunks():  # no Content-Length: counted while streaming
        for _ in range(get_settings().max_request_mb + 1):
            yield b"x" * (1024 * 1024)
    r = client.post("/api/client-errors", content=chunks(), headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_client_errors_are_recorded_masked(client):
    marker = uuid.uuid4().hex
    r = client.post("/api/client-errors", json={
        "message": f"TypeError {marker} for jan.testpersoon@example.be tel 0475123456",
        "source": "/vehicles/123?plate=1-ABC-123", "stack": "at x (jan.testpersoon@example.be)"})
    assert r.status_code == 202
    with system_session() as db:
        e = db.scalars(select(ErrorLog).where(ErrorLog.message.contains(marker))).one()
    assert e.source == "frontend"
    assert "example.be" not in e.message and "0475123456" not in e.message
    assert e.details["page"] == "/vehicles/123" and "example.be" not in e.details["stack"]


# ------------------------------------------------------------------ AI quota counting (AUD-41)
def test_ai_quota_counts_only_real_ai_calls(client):
    from app.deps import ai_calls_this_month
    acc = make_account(client, plan="professional")
    oid = uuid.UUID(acc.org_id)
    with system_session() as db:
        db.add_all([
            AIAnalysis(organisation_id=oid, kind="document_extraction", status="done", engine="claude-x"),
            AIAnalysis(organisation_id=oid, kind="document_extraction", status="done", engine="rules-v1"),
            AIAnalysis(organisation_id=oid, kind="cross_check", status="done", engine="rules-v1"),
            AIAnalysis(organisation_id=oid, kind="cross_check", status="done", engine=None),
            UsageRecord(organisation_id=oid, metric="ai_ad_rewrite", quantity=2),
            UsageRecord(organisation_id=oid, metric="document_upload", quantity=5),
        ])
        db.commit()
        assert ai_calls_this_month(db, oid) == 3  # 1 Claude extraction + 2 ad rewrites


# ------------------------------------------------------------------ 5. streaming GDPR export
def test_export_builds_on_disk_with_bounded_memory(client, tmp_path):
    import tracemalloc
    from app.models import VehicleDocument
    from app.routers.organisation import build_export
    from app.services.storage import get_storage
    acc = make_account(client, plan="professional")
    v = acc.post("/api/vehicles", json={"brand": "Kia"}).json()
    for i in range(3):
        acc.post(f"/api/vehicles/{v['id']}/documents", files={"file": (f"cp{i}.pdf", car_pass(), "application/pdf")})
    big = 40 * 1024 * 1024
    with system_session() as db:
        keys = [d.storage_key for d in db.scalars(select(VehicleDocument).where(
            VehicleDocument.organisation_id == uuid.UUID(acc.org_id)))]
    root = get_storage().root
    for k in keys:  # make the stored files large (incompressible), 120 MB in total
        with open(root / k, "wb") as f:
            for _ in range(big // (4 * 1024 * 1024)):
                f.write(os.urandom(4 * 1024 * 1024))
    out = tmp_path / "export.zip"
    with system_session() as db:
        org = db.get(Organisation, uuid.UUID(acc.org_id))
        tracemalloc.start()
        with open(out, "wb") as f:
            n = build_export(db, org, [], f)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    assert n == 3
    assert out.stat().st_size > 3 * big
    assert peak < 16 * 1024 * 1024, f"export used {peak / 1e6:.1f} MB of Python memory"
    with zipfile.ZipFile(out) as z:
        assert z.testzip() is None
        assert sum(i.file_size for i in z.infolist() if i.filename.startswith("files/")) == 3 * big
        assert all(".." not in nm for nm in z.namelist())
        assert json.loads(z.read("vehicles.json"))[0]["brand"] == "Kia"


def test_export_endpoint_removes_temp_file(client, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "export_tmp_dir", str(tmp_path))
    acc = make_account(client, plan="professional")
    acc.post("/api/vehicles", json={"brand": "Kia"})
    r = acc.get("/api/organisation/export")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert "vehicles.json" in zipfile.ZipFile(__import__("io").BytesIO(r.content)).namelist()
    assert list(tmp_path.iterdir()) == []


# ------------------------------------------------------------------ 2. alerting
def test_stalled_queue_alert_is_sent_once(client, monkeypatch):
    from app.maintenance import run_periodic
    monkeypatch.setattr(get_settings(), "alert_emails", "oncall@autocheck-ops.be")
    acc = make_account(client)
    with system_session() as db:
        db.query(AuditLog).filter(AuditLog.action == "alert.sent").delete()
        job = AIAnalysis(organisation_id=uuid.UUID(acc.org_id), kind="cross_check", status="queued",
                         created_at=datetime.now(timezone.utc) - timedelta(minutes=45))
        db.add(job)
        db.commit()
        jid = job.id
    try:
        before = len(mailer.OUTBOX)
        first = run_periodic()
        assert "queue_stalled" in first["alerts"]
        alerts = [m for m in mailer.OUTBOX[before:] if m["template"] == "ops_alert"]
        assert len(alerts) == 1 and alerts[0]["to"] == "oncall@autocheck-ops.be" and alerts[0]["key"] == "queue_stalled"
        assert "queue_stalled" not in run_periodic()["alerts"]  # cooldown
    finally:
        with system_session() as db:
            db.delete(db.get(AIAnalysis, jid))
            db.query(AuditLog).filter(AuditLog.action == "alert.sent").delete()
            db.commit()


def test_only_one_maintenance_runner_at_a_time():
    from sqlalchemy import text
    from app.maintenance import _LOCK_KEY, run_periodic
    with system_session() as db:
        assert db.scalar(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": _LOCK_KEY})
        assert run_periodic() is None  # another "process" holds the lock
        db.rollback()
    assert run_periodic() is not None


# ------------------------------------------------------------------ 2. error monitoring (SIMULATED Sentry)
def test_scrub_event_removes_personal_data():
    from app.monitoring import scrub_event
    ev = {"request": {"method": "POST", "url": "https://api.x/api/vehicles?vin=WVW", "data": {"owner": "Jan"},
                      "headers": {"Cookie": "s=1"}, "cookies": {"s": "1"}},
          "user": {"email": "jan@example.be"}, "extra": {"doc": "text"},
          "message": "failed for jan.testpersoon@example.be BE71 0961 2345 6769",
          "exception": {"values": [{"value": "bad 0475 12 34 56", "stacktrace": {"frames": [{"vars": {"text": "x"}}]}}]},
          "breadcrumbs": {"values": [{"message": "q a@b.be", "data": {"params": "x"}}]}}
    out = scrub_event(ev)
    assert out["request"] == {"method": "POST", "url": "https://api.x/api/vehicles"}
    assert "user" not in out and "extra" not in out
    assert "example.be" not in out["message"] and "6769" not in out["message"]
    exc = out["exception"]["values"][0]
    assert "0475" not in exc["value"] and "vars" not in exc["stacktrace"]["frames"][0]
    assert out["breadcrumbs"]["values"][0] == {"message": "q [email]"}


class _FakeIngest(BaseHTTPRequestHandler):
    received: list = []

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        enc = self.headers.get("Content-Encoding", "")
        if enc == "gzip":
            body = gzip.decompress(body)
        elif enc == "br":
            import brotli
            body = brotli.decompress(body)
        _FakeIngest.received.append(body)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *a):
        pass


def test_sentry_reporting_SIMULATED_local_ingest(client, monkeypatch):
    """SIMULATED: Sentry SDK pointed at a local fake ingest server (no real Sentry project is contacted).
    Proves events are sent from the API error handler and that request bodies, headers and personal data
    are not in what leaves the process. It does NOT prove that a real Sentry project receives/alerts."""
    import sentry_sdk
    from app import monitoring
    _FakeIngest.received = []
    from app.main import app
    srv = HTTPServer(("127.0.0.1", 0), _FakeIngest)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(get_settings(), "sentry_dsn", f"http://publickey@127.0.0.1:{srv.server_port}/1")
    try:
        assert monitoring.init_monitoring("api") is True

        @app.get("/api/_test_boom")
        def boom():
            raise RuntimeError("boom for jan.testpersoon@example.be")
        client.post("/api/client-errors", json={"message": "frontend crash 0475123456"})
        r = client.get("/api/_test_boom?plate=1-ABC-123", headers={"Cookie": "autocheck_session=secret-cookie",
                                                                    "Authorization": "Bearer secret-token"})
        assert r.status_code == 500
        sentry_sdk.flush(5)
        payload = b"\n".join(_FakeIngest.received).decode("utf-8", "replace")
        assert "RuntimeError" in payload and "frontend crash" in payload
        for secret in ("jan.testpersoon", "0475123456", "secret-cookie", "secret-token", "1-ABC-123"):
            assert secret not in payload, secret
    finally:
        app.router.routes[:] = [rt for rt in app.router.routes if getattr(rt, "path", "") != "/api/_test_boom"]
        sentry_sdk.init(dsn=None)
        monitoring._state["enabled"] = False
        srv.shutdown()


# ------------------------------------------------------------------ 3. redaction
def test_text_redaction_keeps_vehicle_data():
    from app.services.pii import redact
    text = ("Inschrijvingsbewijs\nC.1.1 Naam: Testpersoon\nEigenaar: Jan Testpersoon\nAdres:\nTeststraat 1, 9000 Gent\n"
            "Propriétaire : Marie Exemple\nE-mail: jan@example.be\nIBAN BE71 0961 2345 6769\n"
            "Chassisnummer: WVWZZZ1KZAW000123\nKilometerstand: 123456 km\nMerk: Volkswagen")
    out, counts = redact(text)
    for gone in ("Testpersoon", "Teststraat", "Marie", "jan@example.be", "6769"):
        assert gone not in out, gone
    for kept in ("WVWZZZ1KZAW000123", "123456 km", "Volkswagen", "Chassisnummer"):
        assert kept in out, kept
    assert counts["PERSON"] >= 3


def test_image_redaction_blacks_out_person_lines_and_fails_closed():
    from io import BytesIO
    from PIL import Image
    from app.services.pii import redact_image
    from app.services.text_extraction import ocr_png
    s = get_settings()
    res = redact_image(scanned_registration_with_person_png(), s.tesseract_cmd, s.ocr_languages)
    assert res is not None
    png, n = res
    assert n >= 4
    seen = ocr_png(png)
    assert "Testpersoon" not in seen and "0475" not in seen and "example.be" not in seen
    assert "WVWZZZ" in seen.replace(" ", "")
    blank = BytesIO()
    Image.new("RGB", (800, 600), "white").save(blank, "PNG")
    assert redact_image(blank.getvalue(), s.tesseract_cmd, s.ocr_languages) is None  # cannot verify -> not sent


def test_page_images_can_be_switched_off(monkeypatch):
    from app.services.ai_extractor import prepare_images
    monkeypatch.setattr(get_settings(), "ai_send_page_images", False)
    red = {}
    assert prepare_images([scanned_registration_with_person_png()], red) == []
    assert red == {"IMAGES_WITHHELD": 1}
