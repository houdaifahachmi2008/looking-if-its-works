"""Pre-launch audit tests (synthetic data only).

1. A systematic cross-tenant sweep over EVERY API route that takes an object id.
2. Regression tests for the issues found during the audit (see docs/AUDIT_REPORT.md)."""
import json
import re
import time
import uuid

import pytest
import stripe

from conftest import PASSWORD, make_account, set_plan
from synthetic_docs import VIN, _pdf, car_pass, inspection, registration

SECRET = "whsec_test_secret"


def _signed(payload: dict) -> tuple[bytes, str]:
    body = json.dumps(payload).encode()
    ts = int(time.time())
    return body, f"t={ts},v1={stripe.WebhookSignature._compute_signature(f'{ts}.{body.decode()}', SECRET)}"


@pytest.fixture()
def two_garages(client):
    a = make_account(client, org="Garage A", plan="premium")
    b = make_account(client, org="Garage B", plan="premium")
    v = a.post("/api/vehicles", json={"brand": "Audi", "model": "A4", "vin": VIN, "registration_number": "1ABC123",
                                       "sale_price": 15000, "mileage_km": 91000}).json()
    docs = [a.post(f"/api/vehicles/{v['id']}/documents", files={"file": (n, f(), "application/pdf")}).json()
            for n, f in (("cp.pdf", car_pass), ("reg.pdf", registration), ("insp.pdf", inspection))]
    a.post(f"/api/vehicles/{v['id']}/analyze")
    fields = a.get(f"/api/vehicles/{v['id']}/fields").json()
    findings = a.get(f"/api/vehicles/{v['id']}/findings").json()
    tpl = a.get("/api/contract-templates").json()[0]
    contract = a.post(f"/api/vehicles/{v['id']}/contracts", json={"template_id": tpl["id"]}).json()
    ad = a.post("/api/advertisements", json={"vehicle_id": v["id"], "text": "Audi A4 in topstaat, 91.000 km, prijs 15.000 euro",
                                              "language": "nl"}).json()
    a.post("/api/organisation/invitations", json={"email": f"emp-{uuid.uuid4().hex[:6]}@garage-a.be", "role": "employee"})
    inv = a.get("/api/organisation/invitations").json()[0]
    member = a.get("/api/organisation/members").json()[0]
    ids = {"vehicle_id": v["id"], "doc_id": docs[0]["id"], "field_id": fields[0]["id"], "finding_id": findings[0]["id"],
           "cid": contract["id"], "ad_id": ad["id"], "inv_id": inv["id"], "member_id": member["id"],
           "template_id": tpl["id"]}
    return a, b, ids


BODIES = {
    ("PATCH", "/api/vehicles/{vehicle_id}"): {"brand": "Hacked"},
    ("POST", "/api/vehicles/{vehicle_id}/contracts"): "template",
    ("PATCH", "/api/fields/{field_id}"): {"action": "confirm"},
    ("POST", "/api/fields/{field_id}/apply"): {"force": True},
    ("POST", "/api/findings/{finding_id}/resolve"): {"note": "hijack attempt"},
    ("PATCH", "/api/documents/{doc_id}"): {"doc_type": "other"},
    ("PATCH", "/api/contracts/{cid}"): {"data": {"buyer_name": "Hacker"}},
    ("PATCH", "/api/organisation/members/{member_id}"): {"role": "employee"},
}


def test_cross_tenant_sweep_every_id_route(client, two_garages):
    """Garage B (an owner on the top plan) calls every id-bearing endpoint with Garage A's ids."""
    from app.main import app
    a, b, ids = two_garages
    checked = []
    routes = []
    for r in app.routes:
        routes.extend(r.original_router.routes if hasattr(r, "original_router") else [r])
    for route in routes:
        path = getattr(route, "path", "")
        params = re.findall(r"{(\w+)}", path)
        if not path.startswith("/api/") or not params or path.startswith("/api/admin") or "{token}" in path \
                or "{code}" in path or "{plan_id}" in path or "{user_id}" in path or "{sub_id}" in path:
            continue
        url = path
        for p in params:
            url = url.replace("{" + p + "}", ids[p])
        for method in route.methods - {"HEAD", "OPTIONS"}:
            body = BODIES.get((method, path), {})
            if body == "template":
                body = {"template_id": ids["template_id"]}
            if path.endswith("/documents") and method == "POST":
                kw = {"files": {"file": ("cp.pdf", car_pass(), "application/pdf")}}
            else:
                kw = {"json": body} if method in ("POST", "PATCH", "PUT") else {}
            r = getattr(b, method.lower())(url, **kw)
            checked.append((method, path, r.status_code))
            assert r.status_code in (403, 404), f"{method} {path} -> {r.status_code}: {r.text[:200]}"
    assert len(checked) >= 25, checked
    # Garage A still sees its untouched data (nothing was modified by B)
    v = a.get(f"/api/vehicles/{ids['vehicle_id']}").json()
    assert v["brand"] == "Audi"
    assert a.get(f"/api/contracts/{ids['cid']}").json()["data"].get("buyer_name") in (None, "")
    assert len(a.get("/api/organisation/members").json()) == 1
    assert len(a.get("/api/organisation/invitations").json()) == 1
    assert len(a.get(f"/api/vehicles/{ids['vehicle_id']}/documents").json()) == 3
    # list endpoints and dashboards only show B's own data
    for url in ("/api/vehicles", "/api/documents", "/api/contracts", "/api/advertisements", "/api/analyses",
                "/api/dashboard", "/api/notifications", "/api/organisation/audit-logs"):
        text = b.get(url).text
        assert ids["vehicle_id"] not in text and "Audi" not in text, url
    # spoofing the organisation header is refused
    r = client.get("/api/vehicles", headers={"Authorization": f"Bearer {b.token}", "X-Organisation-Id": a.org_id})
    assert r.status_code == 403


def test_cookie_session_requires_csrf_header(client):
    acc = make_account(client, plan="professional")
    client.cookies.set("ac_session", acc.token)
    try:
        assert client.post("/api/vehicles", json={"brand": "X"}).status_code == 403
        assert client.post("/api/vehicles", json={"brand": "X"}, headers={"X-AutoCheck-Client": "web"}).status_code == 201
    finally:
        client.cookies.clear()


def test_tampered_and_expired_tokens_rejected(client):
    import jwt
    acc = make_account(client)
    payload = jwt.decode(acc.token, options={"verify_signature": False})
    forged = jwt.encode({**payload, "sub": payload["sub"]}, "wrong-secret-wrong-secret-wrong-secret", algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    none_alg = jwt.encode(payload, None, algorithm="none") if hasattr(jwt, "encode") else ""
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {none_alg}"}).status_code == 401
    expired = jwt.encode({**payload, "exp": int(time.time()) - 10}, "test-secret-test-secret-test-secret-123", algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401
    garbage = jwt.encode({"tv": 0, "iss": "autocheck-ai"}, "test-secret-test-secret-test-secret-123", algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {garbage}"}).status_code == 401


def test_removed_member_loses_access_immediately(client, token_from_outbox):
    owner = make_account(client, plan="professional")
    email = f"emp-{uuid.uuid4().hex[:6]}@garage.be"
    owner.post("/api/organisation/invitations", json={"email": email, "role": "employee"})
    r = client.post("/api/auth/invitations/accept", json={"token": token_from_outbox(email, "invitation"),
                                                          "full_name": "Emp", "password": PASSWORD})
    tok = r.json()["access_token"]
    client.cookies.clear()
    h = {"Authorization": f"Bearer {tok}", "X-Organisation-Id": owner.org_id}
    assert client.get("/api/vehicles", headers=h).status_code == 200
    mid = next(m["id"] for m in owner.get("/api/organisation/members").json() if m["email"] == email)
    assert owner.delete(f"/api/organisation/members/{mid}").status_code == 200
    assert client.get("/api/vehicles", headers=h).status_code == 403


# ------------------------------------------------------------------------------------ fixed issues
def test_platform_admin_requires_verified_email(client, monkeypatch, token_from_outbox):
    """AUD-01: registering with a PLATFORM_ADMIN_EMAILS address must not grant admin before the inbox is proven."""
    from app.config import get_settings
    email = f"boss-{uuid.uuid4().hex[:6]}@platform.be"
    monkeypatch.setattr(get_settings(), "platform_admin_emails", f"admin@platform.be,{email}")
    r = client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "full_name": "Impostor",
                                                "organisation_name": "Fake Garage", "language": "en"})
    assert r.status_code == 201
    tok = client.post("/api/auth/login", json={"email": email, "password": PASSWORD}).json()["access_token"]
    client.cookies.clear()
    h = {"Authorization": f"Bearer {tok}"}
    assert client.get("/api/admin/organisations", headers=h).status_code == 403
    assert client.get("/api/auth/me", headers=h).json()["is_platform_admin"] is False
    # once the inbox is proven, the bootstrap grant applies
    assert client.post("/api/auth/verify-email", json={"token": token_from_outbox(email, "verify_email")}).status_code == 200
    assert client.get("/api/admin/organisations", headers=h).status_code == 200


def test_vehicle_limit_cannot_be_bypassed_by_status_change(client):
    """AUD-03: un-selling a vehicle (status sold -> ready_for_sale) must respect the plan limit."""
    acc = make_account(client, plan="starter")
    vs = [acc.post("/api/vehicles", json={"brand": f"V{i}"}).json() for i in range(15)]
    assert acc.post("/api/vehicles", json={"brand": "over"}).json()["detail"] == "vehicle_limit_reached"
    assert acc.patch(f"/api/vehicles/{vs[0]['id']}", json={"status": "sold"}).status_code == 200
    acc.post("/api/vehicles", json={"brand": "new-after-sale"})  # slot freed by the sale
    r = acc.patch(f"/api/vehicles/{vs[0]['id']}", json={"status": "ready_for_sale"})
    assert r.status_code == 402 and r.json()["detail"] == "vehicle_limit_reached"


def test_vehicle_edits_blocked_when_subscription_inactive(client):
    """AUD-04: a cancelled subscription is read-only on the server."""
    acc = make_account(client, plan="professional")
    v = acc.post("/api/vehicles", json={"brand": "Ford"}).json()
    set_plan(acc.org_id, "professional", status="canceled")
    assert acc.get(f"/api/vehicles/{v['id']}").status_code == 200  # data stays readable (and exportable)
    assert acc.patch(f"/api/vehicles/{v['id']}", json={"brand": "Edited"}).status_code == 402
    assert acc.post(f"/api/vehicles/{v['id']}/archive").status_code == 402


@pytest.mark.parametrize("payload", [
    b"/OpenAction << /S /J#61vaScript /J#53 (app.alert(1)) >>",          # hex-escaped names
    b"/AA << /O << /S /Launch /F (cmd.exe) >> >>",                        # additional-action launch
    b"/Names << /JavaScript 5 0 R >>",
])
def test_pdf_active_content_variants_rejected(client, payload):
    """AUD-05: active content must be detected structurally, not only by a raw byte search."""
    acc = make_account(client, plan="professional")
    v = acc.post("/api/vehicles", json={"brand": "Mazda"}).json()
    pdf = _pdf_with_catalog_entry(payload)
    r = acc.post(f"/api/vehicles/{v['id']}/documents", files={"file": ("evil.pdf", pdf, "application/pdf")})
    assert r.status_code == 422 and r.json()["detail"] == "pdf_active_content", r.text


def _pdf_with_catalog_entry(entry: bytes) -> bytes:
    objs = [b"<< /Type /Catalog /Pages 2 0 R " + entry + b" >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>",
            b"<< >>", b"<< /Type /Annot /Subtype /Text >>"]
    out, offsets = bytearray(b"%PDF-1.7\n"), []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    x = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n".encode()
    return bytes(out)


def test_checkout_refused_when_stripe_subscription_active(client, monkeypatch):
    """AUD-07: a second Checkout would create a second, double-billed Stripe subscription."""
    from app.config import get_settings
    from app.db import system_session
    from app.models import Subscription
    from sqlalchemy import select
    acc = make_account(client, plan="professional")
    with system_session() as db:
        sub = db.scalars(select(Subscription).where(Subscription.organisation_id == acc.org_id)).first()
        sub.stripe_subscription_id, sub.status = "sub_existing123", "active"
        db.commit()
    monkeypatch.setattr(get_settings(), "stripe_secret_key", "sk_test_dummy")
    r = acc.post("/api/billing/checkout", json={"plan_code": "premium"})
    assert r.status_code == 409 and r.json()["detail"] == "use_billing_portal"


def test_stripe_events_out_of_order_do_not_regress_state(client):
    """AUD-08: an older subscription event delivered after a newer one must be ignored."""
    acc = make_account(client)
    now = int(time.time())

    def ev(eid, status, created):
        return {"id": eid, "type": "customer.subscription.updated", "created": created,
                "data": {"object": {"id": "sub_order1", "customer": "cus_order1", "status": status,
                                    "metadata": {"organisation_id": acc.org_id, "plan_code": "premium"},
                                    "items": {"data": []}, "cancel_at_period_end": False}}}
    for e in (ev(f"evt_new_{uuid.uuid4().hex[:6]}", "active", now), ev(f"evt_old_{uuid.uuid4().hex[:6]}", "past_due", now - 600)):
        body, sig = _signed(e)
        assert client.post("/api/billing/webhook", content=body, headers={"stripe-signature": sig}).status_code == 200
    sub = acc.get("/api/billing/subscription").json()
    assert sub["status"] == "active" and sub["plan"]["code"] == "premium"


def test_findings_link_source_document_and_page(client):
    """AUD-10: every finding derived from document data names the document AND page."""
    acc = make_account(client, plan="premium")
    v = acc.post("/api/vehicles", json={"brand": "Volkswagen"}).json()
    acc.post(f"/api/vehicles/{v['id']}/documents", files={"file": ("cp.pdf", car_pass(), "application/pdf")})
    acc.post(f"/api/vehicles/{v['id']}/documents",
             files={"file": ("reg.pdf", registration(vin="WVWZZZAUZKW999999"), "application/pdf")})
    findings = acc.get(f"/api/vehicles/{v['id']}/findings").json()
    conflict = next(f for f in findings if f["code"] == "field_conflict" and "VIN" in f["title"])
    assert conflict["source_refs"] and all(r["page"] == 1 and r["document_name"] for r in conflict["source_refs"])
    for f in findings:
        if f["source_document_ids"]:
            assert f["source_refs"], f["code"]


def test_inspection_odometer_reading_used_in_chronology(client):
    """AUD-11: the mileage on an inspection report (dated by its inspection date) is part of the chronology."""
    acc = make_account(client, plan="premium")
    v = acc.post("/api/vehicles", json={"brand": "Volkswagen"}).json()
    acc.post(f"/api/vehicles/{v['id']}/documents", files={"file": ("cp.pdf", car_pass(), "application/pdf")})
    # inspection BEFORE the last Car-Pass record but with a much higher reading -> decrease afterwards
    acc.post(f"/api/vehicles/{v['id']}/documents",
             files={"file": ("insp.pdf", inspection(km="99.000", date="01/02/2023"), "application/pdf")})
    codes = [f["code"] for f in acc.get(f"/api/vehicles/{v['id']}/findings").json()]
    assert "mileage_decrease" in codes, codes


def test_production_refuses_insecure_configuration(monkeypatch):
    """AUD-12: a production process must not start with the default JWT secret or insecure cookies."""
    from app.config import Settings, validate_production
    s = Settings(environment="production", cookie_secure=True)
    with pytest.raises(RuntimeError):
        validate_production(s)
    s = Settings(environment="production", jwt_secret="x" * 48, cookie_secure=False)
    with pytest.raises(RuntimeError):
        validate_production(s)
    validate_production(Settings(environment="production", jwt_secret="a-real-secret-" * 4, cookie_secure=True,
                                 frontend_url="https://app.example.be", storage_backend="supabase", processing_mode="worker"))


def test_rate_limiter_uses_client_ip_behind_trusted_proxy(client, monkeypatch):
    """AUD-02: behind the Next.js proxy every request comes from one IP; the limiter must key on the real client."""
    from app import ratelimit
    from app.config import get_settings
    monkeypatch.setattr(ratelimit, "ENABLED", True)
    monkeypatch.setattr(get_settings(), "trusted_proxy_hops", 1)
    ratelimit.reset()
    def body():  # a new address each time, so only the per-IP limit applies (not the per-account one)
        return {"email": f"nobody-{uuid.uuid4().hex[:8]}@nowhere.be", "password": "wrong"}
    for _ in range(20):
        client.post("/api/auth/login", json=body(), headers={"X-Forwarded-For": "203.0.113.7"})
    assert client.post("/api/auth/login", json=body(), headers={"X-Forwarded-For": "203.0.113.7"}).status_code == 429
    # a different real client behind the same proxy is not locked out
    assert client.post("/api/auth/login", json=body(), headers={"X-Forwarded-For": "198.51.100.9"}).status_code == 401
    # a client cannot escape the limit by sending its own X-Forwarded-For (the proxy appends the real IP last)
    h = {"X-Forwarded-For": "1.2.3.4, 203.0.113.7"}
    assert client.post("/api/auth/login", json=body(), headers=h).status_code == 429
    ratelimit.reset()


def test_login_lockout_per_account(client, monkeypatch):
    """AUD-02b: distributed guessing against one account is throttled per e-mail address as well."""
    from app import ratelimit
    monkeypatch.setattr(ratelimit, "ENABLED", True)
    ratelimit.reset()
    acc = make_account(client)
    for i in range(10):
        client.post("/api/auth/login", json={"email": acc.email, "password": "wrong"},
                    headers={"X-Forwarded-For": f"192.0.2.{i}"})
    r = client.post("/api/auth/login", json={"email": acc.email, "password": PASSWORD}, headers={"X-Forwarded-For": "192.0.2.99"})
    assert r.status_code == 429
    ratelimit.reset()


def test_worker_survives_database_errors(monkeypatch):
    """AUD-14: a transient DB error in the claim loop must not kill the worker process."""
    from app import worker
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("db down")
        raise KeyboardInterrupt  # stop the loop
    monkeypatch.setattr(worker, "claim_next", flaky)
    monkeypatch.setattr(worker.time, "sleep", lambda s: None)
    with pytest.raises(KeyboardInterrupt):
        worker.main(poll_seconds=0)
    assert calls["n"] == 2


def test_claimed_job_gets_started_at_for_stale_recovery(client):
    """AUD-15: a job claimed by a worker that dies before starting must be recoverable."""
    from datetime import datetime, timedelta, timezone
    from app.db import system_session
    from app.maintenance import requeue_stale_jobs
    from app.models import AIAnalysis
    from app.services.pipeline import claim_next
    acc = make_account(client)
    with system_session() as db:
        a = AIAnalysis(organisation_id=acc.org_id, kind="cross_check", status="queued", priority=0)
        db.add(a)
        db.commit()
        aid = a.id
    claimed = None
    for _ in range(50):  # other tests may have left queued jobs; claim until ours
        claimed = claim_next()
        if claimed == aid or claimed is None:
            break
    assert claimed == aid
    with system_session() as db:
        a = db.get(AIAnalysis, aid)
        assert a.started_at is not None
        a.started_at = datetime.now(timezone.utc) - timedelta(hours=1)
        db.commit()
    assert requeue_stale_jobs() >= 1
    with system_session() as db:
        assert db.get(AIAnalysis, aid).status == "queued"


def test_contradictory_and_unreadable_documents(client):
    """Contradictions are reported as findings (never as 'fraud'); unreadable documents are flagged, not guessed."""
    from synthetic_docs import blank_png
    acc = make_account(client, plan="premium")
    v = acc.post("/api/vehicles", json={"brand": "Volkswagen"}).json()
    acc.post(f"/api/vehicles/{v['id']}/documents", files={"file": ("cp.pdf", car_pass(), "application/pdf")})
    acc.post(f"/api/vehicles/{v['id']}/documents",
             files={"file": ("reg.pdf", registration(vin="WVWZZZAUZKW000000", plate="2-XYZ-999"), "application/pdf")})
    d = acc.post(f"/api/vehicles/{v['id']}/documents", files={"file": ("blank.png", blank_png(), "image/png")}).json()
    assert acc.get(f"/api/documents/{d['id']}").json()["processing_status"] == "unreadable"
    assert not [f for f in acc.get(f"/api/vehicles/{v['id']}/fields").json() if f["document_id"] == d["id"]]
    findings = acc.get(f"/api/vehicles/{v['id']}/findings").json()
    codes = [f["code"] for f in findings]
    assert "document_unreadable" in codes and "field_conflict" in codes
    text = json.dumps([[f["title"], f["description"], f["recommended_action"]] for f in findings if f["category"] == "crosscheck"]).lower()
    assert "fraud" not in text  # contradictions are reported as discrepancies, never as fraud


def test_ai_values_are_never_applied_automatically(client):
    acc = make_account(client, plan="premium")
    v = acc.post("/api/vehicles", json={}).json()
    acc.post(f"/api/vehicles/{v['id']}/documents", files={"file": ("reg.pdf", registration(), "application/pdf")})
    v2 = acc.get(f"/api/vehicles/{v['id']}").json()
    assert v2["vin"] is None and v2["brand"] is None and v2["confirmed_fields"] == []
    fields = acc.get(f"/api/vehicles/{v['id']}/fields").json()
    assert fields and all(f["verification_status"] == "unverified" for f in fields)
    vin = next(f for f in fields if f["field_name"] == "vin")
    assert acc.post(f"/api/fields/{vin['id']}/apply", json={}).json()["detail"] == "review_value_first"


def test_upload_rejects_disguised_and_oversized_files(client, monkeypatch):
    from app.config import get_settings
    acc = make_account(client, plan="professional")
    v = acc.post("/api/vehicles", json={"brand": "Opel"}).json()
    url = f"/api/vehicles/{v['id']}/documents"
    assert acc.post(url, files={"file": ("x.pdf", b"MZ\x90\x00 this is an exe", "application/pdf")}).json()["detail"] == "unsupported_file_type"
    assert acc.post(url, files={"file": ("x.html", b"<html><script>alert(1)</script>", "application/pdf")}).json()["detail"] == "unsupported_file_type"
    assert acc.post(url, files={"file": ("x.svg", b"<svg onload=alert(1)>", "image/png")}).json()["detail"] == "unsupported_file_type"
    monkeypatch.setattr(get_settings(), "max_upload_mb", 1)
    big = car_pass() + b"%" + b"0" * (1024 * 1024 + 10)
    assert acc.post(url, files={"file": ("big.pdf", big, "application/pdf")}).json()["detail"] == "file_too_large"
    r = acc.post(url, files={"file": ("../../etc/passwd.pdf", car_pass(), "application/pdf")}).json()
    assert r["original_filename"] == "passwd.pdf"
    f = acc.get(f"/api/documents/{r['id']}/file")
    assert "sandbox" in f.headers["content-security-policy"] and f.headers["x-content-type-options"] == "nosniff"


def test_injected_instructions_cannot_change_results(client):
    from synthetic_docs import injection_doc
    acc = make_account(client, plan="premium")
    v = acc.post("/api/vehicles", json={"brand": "Volkswagen", "mileage_km": 91000}).json()
    acc.post(f"/api/vehicles/{v['id']}/documents", files={"file": ("cp.pdf", injection_doc(), "application/pdf")})
    findings = acc.get(f"/api/vehicles/{v['id']}/findings").json()
    assert "document_contains_instructions" in [f["code"] for f in findings]
    v2 = acc.get(f"/api/vehicles/{v['id']}").json()
    assert v2["status"] == "purchased" and v2["mileage_km"] == 91000


def test_gdpr_export_and_deletion_remove_everything(client):
    import io
    import zipfile
    from app.db import system_session
    from app.models import AuditLog, ExtractedField, Vehicle, VehicleDocument
    from sqlalchemy import func, select
    acc = make_account(client, plan="professional")
    v = acc.post("/api/vehicles", json={"brand": "Kia"}).json()
    acc.post(f"/api/vehicles/{v['id']}/documents", files={"file": ("cp.pdf", car_pass(), "application/pdf")})
    z = zipfile.ZipFile(io.BytesIO(acc.get("/api/organisation/export").content))
    names = z.namelist()
    assert "vehicles.json" in names and any(n.startswith("files/") and n.endswith("cp.pdf") for n in names)
    assert all(".." not in n for n in names)
    org_name = acc.get("/api/organisation").json()["name"]
    assert acc.post("/api/organisation/delete", json={"confirm_name": org_name, "password": PASSWORD}).status_code == 200
    with system_session() as db:
        for m in (Vehicle, VehicleDocument, ExtractedField):
            assert db.scalar(select(func.count()).select_from(m).where(m.organisation_id == acc.org_id)) == 0
        assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.organisation_id == acc.org_id)) == 0
