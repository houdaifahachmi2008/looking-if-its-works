"""Organisation isolation (application layer AND PostgreSQL RLS) and role permissions."""
import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import ProgrammingError

from conftest import PASSWORD, make_account
from synthetic_docs import car_pass


def test_cross_org_access_is_denied(client):
    a = make_account(client, plan="professional")
    b = make_account(client, plan="professional")
    v = a.post("/api/vehicles", json={"brand": "BMW", "vin": "WBA00000000000001"}).json()
    doc = a.post(f"/api/vehicles/{v['id']}/documents", files={"file": ("cp.pdf", car_pass(), "application/pdf")}).json()
    assert b.get(f"/api/vehicles/{v['id']}").status_code == 404
    assert b.patch(f"/api/vehicles/{v['id']}", json={"brand": "Hacked"}).status_code == 404
    assert b.get(f"/api/documents/{doc['id']}/file").status_code == 404
    assert b.get(f"/api/vehicles/{v['id']}/fields").status_code == 404
    field_id = a.get(f"/api/vehicles/{v['id']}/fields").json()[0]["id"]
    assert b.patch(f"/api/fields/{field_id}", json={"action": "confirm"}).status_code == 404
    assert b.get("/api/vehicles").json()["total"] == 0
    assert b.get("/api/documents").json()["total"] == 0
    # spoofing another organisation id in the header is rejected (no membership)
    r = client.get("/api/vehicles", headers={"Authorization": f"Bearer {b.token}", "X-Organisation-Id": a.org_id})
    assert r.status_code == 403


def test_row_level_security_in_database(client):
    """Even a query WITHOUT an organisation filter only sees the current tenant's rows."""
    from app.db import new_session, set_tenant
    from app.models import Vehicle
    a = make_account(client, plan="professional")
    b = make_account(client, plan="professional")
    a.post("/api/vehicles", json={"brand": "Kia"})
    b.post("/api/vehicles", json={"brand": "Opel"})
    with new_session() as db:
        set_tenant(db, b.org_id)
        brands = {v.brand for v in db.scalars(select(Vehicle)).all()}
        assert brands == {"Opel"}
    with new_session() as db:  # no tenant at all -> nothing visible
        assert db.scalars(select(Vehicle)).all() == []
    with new_session() as db:
        set_tenant(db, b.org_id)
        with pytest.raises(ProgrammingError):
            db.execute(text("INSERT INTO vehicles (id, organisation_id, reference, status, confirmed_fields, created_at, updated_at) "
                            "VALUES (:i, :o, 'X', 'purchased', '[]', now(), now())"), {"i": uuid.uuid4(), "o": a.org_id})
            db.commit()


def _add_member(client, owner, role, token_from_outbox):
    email = f"{role}-{uuid.uuid4().hex[:6]}@dealer.be"
    assert owner.post("/api/organisation/invitations", json={"email": email, "role": role}).status_code == 201
    r = client.post("/api/auth/invitations/accept", json={"token": token_from_outbox(email, "invitation"),
                                                          "full_name": role, "password": PASSWORD})
    from conftest import Account
    client.cookies.clear()
    return Account(client, email, r.json()["access_token"], owner.org_id)


def test_role_permissions(client, token_from_outbox):
    owner = make_account(client, plan="premium")
    emp = _add_member(client, owner, "employee", token_from_outbox)
    adm = _add_member(client, owner, "admin", token_from_outbox)
    v = emp.post("/api/vehicles", json={"brand": "Seat"}).json()  # employees work on vehicles
    assert v["brand"] == "Seat"
    assert emp.delete(f"/api/vehicles/{v['id']}").status_code == 403
    assert emp.post("/api/organisation/invitations", json={"email": "x@y.be", "role": "employee"}).status_code == 403
    assert emp.patch("/api/organisation", json={"name": "Nope"}).status_code == 403
    assert emp.get("/api/organisation/export").status_code == 403
    assert adm.patch("/api/organisation", json={"legal_name": "Garage NV"}).status_code == 200
    members = owner.get("/api/organisation/members").json()
    emp_member = next(m for m in members if m["email"] == emp.email)
    assert adm.patch(f"/api/organisation/members/{emp_member['id']}", json={"role": "admin"}).status_code == 403
    assert owner.patch(f"/api/organisation/members/{emp_member['id']}", json={"role": "admin"}).status_code == 200
    assert adm.post("/api/billing/checkout", json={"plan_code": "premium"}).status_code == 403
    assert adm.delete(f"/api/vehicles/{v['id']}").status_code == 200
    own = next(m for m in members if m["role"] == "owner")
    assert owner.patch(f"/api/organisation/members/{own['id']}", json={"role": "admin"}).json()["detail"] == "last_owner"
