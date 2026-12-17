import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://autocheck:autocheck@localhost:5432/autocheck_test")
os.environ.update({
    "ENVIRONMENT": "test", "DATABASE_URL": TEST_DB, "PROCESSING_MODE": "inline", "ANTHROPIC_API_KEY": "",
    "OPENAI_API_KEY": "", "AI_PROVIDER": "auto",
    "STRIPE_SECRET_KEY": "", "STRIPE_WEBHOOK_SECRET": "whsec_test_secret", "STORAGE_BACKEND": "local",
    "LOCAL_STORAGE_PATH": tempfile.mkdtemp(prefix="ac-storage-"), "PLATFORM_ADMIN_EMAILS": "admin@platform.be",
    "JWT_SECRET": "test-secret-test-secret-test-secret-123", "REQUIRE_EMAIL_VERIFICATION": "true",
})

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from app import ratelimit  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.services import email as mailer  # noqa: E402

ratelimit.ENABLED = False


@pytest.fixture(scope="session", autouse=True)
def database():
    get_settings.cache_clear()
    eng = create_engine(TEST_DB)
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    eng.dispose()
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    cfg.attributes["database_url"] = TEST_DB
    command.upgrade(cfg, "head")
    yield


@pytest.fixture()
def client():
    from app.main import app
    return TestClient(app, raise_server_exceptions=False)


def _token_from_outbox(email: str, template: str) -> str:
    msg = [m for m in mailer.OUTBOX if m["to"] == email and m["template"] == template][-1]
    return msg["link"].split("token=")[1]


class Account:
    def __init__(self, client: TestClient, email: str, token: str, org_id: str):
        self.client, self.email, self.token, self.org_id = client, email, token, org_id

    @property
    def h(self):
        return {"Authorization": f"Bearer {self.token}", "X-Organisation-Id": self.org_id}

    def get(self, url, **kw):
        return self.client.get(url, headers={**self.h, **kw.pop("headers", {})}, **kw)

    def post(self, url, **kw):
        return self.client.post(url, headers={**self.h, **kw.pop("headers", {})}, **kw)

    def patch(self, url, **kw):
        return self.client.patch(url, headers={**self.h, **kw.pop("headers", {})}, **kw)

    def put(self, url, **kw):
        return self.client.put(url, headers={**self.h, **kw.pop("headers", {})}, **kw)

    def delete(self, url, **kw):
        return self.client.delete(url, headers={**self.h, **kw.pop("headers", {})}, **kw)


_counter = {"n": 0}
PASSWORD = "Sterk-Wachtwoord-2026"


def make_account(client: TestClient, email: str | None = None, org: str = "Garage Test", plan: str | None = None, status: str = "active") -> Account:
    import uuid as _uuid
    n = _uuid.uuid4().hex[:8]
    email = email or f"owner-{n}@dealer-{n}.be"
    r = client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "full_name": "Test Owner",
                                                "organisation_name": f"{org} {n}", "language": "en"})
    assert r.status_code == 201, r.text
    assert client.post("/api/auth/verify-email", json={"token": _token_from_outbox(email, "verify_email")}).status_code == 200
    r = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    token = r.json()["access_token"]
    client.cookies.clear()  # tests authenticate with the bearer token only
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).json()
    acc = Account(client, email, token, me["organisations"][0]["id"])
    if plan:
        set_plan(acc.org_id, plan, status=status)
    return acc


def set_plan(org_id: str, plan_code: str, status: str = "active", **kw):
    from app.db import system_session
    from app.models import Plan, Subscription
    from sqlalchemy import select
    with system_session() as db:
        sub = db.scalars(select(Subscription).where(Subscription.organisation_id == org_id)).first()
        sub.plan_id = db.scalars(select(Plan).where(Plan.code == plan_code)).first().id
        sub.status = status
        for k, v in kw.items():
            setattr(sub, k, v)
        db.commit()


@pytest.fixture()
def owner(client):
    return make_account(client, plan="professional")


@pytest.fixture()
def token_from_outbox():
    return _token_from_outbox
