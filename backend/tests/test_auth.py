from conftest import PASSWORD, make_account


def test_register_requires_strong_password(client):
    r = client.post("/api/auth/register", json={"email": "weak@x.be", "password": "short", "full_name": "A",
                                                "organisation_name": "Weak BV"})
    assert r.status_code == 422 and r.json()["detail"] == "password_too_short"


def test_unverified_email_blocks_workspace(client, token_from_outbox):
    email = "unverified@dealer.be"
    assert client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "full_name": "U",
                                                   "organisation_name": "Unverified BV"}).status_code == 201
    tok = client.post("/api/auth/login", json={"email": email, "password": PASSWORD}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert client.get("/api/vehicles", headers=h).json()["detail"] == "email_not_verified"
    assert client.post("/api/auth/verify-email", json={"token": token_from_outbox(email, "verify_email")}).status_code == 200
    assert client.get("/api/vehicles", headers=h).status_code == 200


def test_duplicate_registration_and_bad_login(client):
    acc = make_account(client)
    from app.services.email import OUTBOX
    before = len(OUTBOX)
    r = client.post("/api/auth/register", json={"email": acc.email, "password": PASSWORD, "full_name": "X", "organisation_name": "Dup"})
    # same answer as a new sign-up: the endpoint does not reveal that the address has an account (AUD-25) ...
    assert r.status_code == 201 and r.json() == {"ok": True, "email_verification_required": True}
    # ... the real owner is told by e-mail, and no second account/organisation is created
    assert [m["template"] for m in OUTBOX[before:] if m["to"] == acc.email] == ["account_exists"]
    assert len(acc.get("/api/auth/me").json()["organisations"]) == 1
    assert client.post("/api/auth/login", json={"email": acc.email, "password": "Wrong-Password-1"}).status_code == 401
    assert client.get("/api/auth/me").status_code == 401


def test_password_reset_revokes_sessions(client, token_from_outbox):
    acc = make_account(client)
    assert client.post("/api/auth/forgot-password", json={"email": acc.email}).status_code == 200
    assert client.post("/api/auth/forgot-password", json={"email": "nobody@nowhere.be"}).status_code == 200  # no enumeration
    tok = token_from_outbox(acc.email, "reset_password")
    assert client.post("/api/auth/reset-password", json={"token": tok, "password": "Nieuw-Wachtwoord-99"}).status_code == 200
    assert client.post("/api/auth/reset-password", json={"token": tok, "password": "Nieuw-Wachtwoord-98"}).status_code == 400  # single use
    assert acc.get("/api/auth/me").status_code == 401  # old token revoked
    assert client.post("/api/auth/login", json={"email": acc.email, "password": "Nieuw-Wachtwoord-99"}).status_code == 200


def test_cookie_session_requires_csrf_header(client):
    acc = make_account(client)
    r = client.post("/api/auth/login", json={"email": acc.email, "password": PASSWORD})
    assert "ac_session" in r.cookies
    client.cookies.set("ac_session", r.cookies["ac_session"])
    assert client.get("/api/vehicles").status_code == 200  # GET with cookie ok
    assert client.post("/api/vehicles", json={"brand": "Audi"}).json()["detail"] == "csrf_header_missing"
    assert client.post("/api/vehicles", json={"brand": "Audi"}, headers={"X-AutoCheck-Client": "web"}).status_code == 201
    client.cookies.clear()


def test_invitation_flow(client, token_from_outbox):
    owner = make_account(client, plan="professional")
    r = owner.post("/api/organisation/invitations", json={"email": "employee@dealer.be", "role": "employee"})
    assert r.status_code == 201, r.text
    tok = token_from_outbox("employee@dealer.be", "invitation")
    info = client.get(f"/api/auth/invitations/{tok}").json()
    assert info["email"] == "employee@dealer.be" and info["account_exists"] is False
    r = client.post("/api/auth/invitations/accept", json={"token": tok, "full_name": "Emp Loyee", "password": PASSWORD})
    assert r.status_code == 200
    client.cookies.clear()
    members = owner.get("/api/organisation/members").json()
    assert {m["email"]: m["role"] for m in members}["employee@dealer.be"] == "employee"
    assert client.post("/api/auth/invitations/accept", json={"token": tok, "password": PASSWORD}).status_code == 400


def test_no_verification_banner_when_verification_is_switched_off(client, monkeypatch):
    """Local Docker setup has no e-mail server: REQUIRE_EMAIL_VERIFICATION=false must not leave users stuck."""
    from app.config import get_settings
    monkeypatch.setenv("REQUIRE_EMAIL_VERIFICATION", "false")
    get_settings.cache_clear()
    try:
        r = client.post("/api/auth/register", json={"email": "local-docker@garage-test.be", "password": "Synthetic-Pass-2026",
                                                     "full_name": "Local Tester", "organisation_name": "Garage Local"})
        assert r.status_code in (200, 201), r.text
        r = client.post("/api/auth/login", json={"email": "local-docker@garage-test.be", "password": "Synthetic-Pass-2026"})
        assert r.status_code == 200, r.text
        me = client.get("/api/auth/me").json()
        assert me["email_verified"] is True and me["is_platform_admin"] is False
    finally:
        monkeypatch.setenv("REQUIRE_EMAIL_VERIFICATION", "true")
        get_settings.cache_clear()
