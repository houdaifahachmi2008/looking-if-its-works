import io
import zipfile

from pypdf import PdfReader

from conftest import make_account, set_plan
from synthetic_docs import VIN, car_pass, registration


def _setup(acc):
    v = acc.post("/api/vehicles", json={"brand": "Volkswagen", "model": "Golf", "vin": VIN, "mileage_km": 91000,
                                        "fuel_type": "diesel", "transmission": "manual", "sale_price": 14950,
                                        "first_registration_date": "2019-03-12"}).json()
    acc.post(f"/api/vehicles/{v['id']}/documents", files={"file": ("cp.pdf", car_pass(), "application/pdf")})
    return v


def test_advertisement_checker_detects_problems(client, owner):
    v = _setup(owner)
    ad = "VW Golf diesel, automaat, 79.000 km, eerste inschrijving 12/03/2019. Ongevalvrij! Prijs € 14.950. Zonder garantie."
    r = owner.post("/api/advertisements", json={"vehicle_id": v["id"], "text": ad, "language": "nl"})
    assert r.status_code == 201, r.text
    body = r.json()
    codes = {f["code"] for f in body["findings"]}
    assert {"ad_mileage_below_documented", "ad_value_mismatch", "ad_unsupported_claim", "ad_warranty_exclusion",
            "ad_price_vat_unclear"} <= codes
    assert any(f["category"] == "compliance" and f["params"]["rule_code"] == "BE-ADVERT-NOT-MISLEADING"
               and f["severity"] == "critical" for f in body["findings"])
    assert body["improved_by"] == "template"
    assert "91.000 km" in body["improved_text"] and "btw inbegrepen" in body["improved_text"]
    assert "Ongevalvrij" not in body["improved_text"]  # unsupported claim not copied
    fr = owner.post("/api/advertisements", json={"vehicle_id": v["id"], "text": ad, "language": "fr"}).json()
    assert fr["version"] == 2 and "TVA comprise" in fr["improved_text"]


def test_ad_checker_requires_professional_plan(client):
    acc = make_account(client, plan="starter")
    r = acc.post("/api/advertisements", json={"text": "Golf te koop 10.000 km", "language": "nl"})
    assert r.status_code == 402 and r.json()["detail"] == "feature_not_in_plan:ad_checker"


def test_report_pdf_in_three_languages(client, owner):
    v = _setup(owner)
    for lang, needle in [("nl", "Rapport voertuigdossier"), ("fr", "Rapport de conformit"), ("en", "Vehicle Compliance Report")]:
        r = owner.get(f"/api/vehicles/{v['id']}/report.pdf?lang={lang}")
        assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
        text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages)
        assert needle in text and VIN in text


def test_contract_generation_and_rules(client, owner):
    v = _setup(owner)
    tpl = next(t for t in owner.get("/api/contract-templates").json() if t["language"] == "nl")
    assert tpl["legal_review_status"] == "pending_legal_review"
    c = owner.post(f"/api/vehicles/{v['id']}/contracts", json={"template_id": tpl["id"], "buyer_type": "consumer"}).json()
    assert c["data"]["vin"] == VIN and c["data"]["warranty_months"] is None
    issues = {i["rule_code"]: i["severity"] for i in c["issues"]}
    assert issues["BE-WARRANTY-CONSUMER"] == "critical"
    c = owner.patch(f"/api/contracts/{c['id']}", json={"data": {"warranty_months": "12", "buyer_name": "Koper Test",
                                                                "buyer_address": "Teststraat 2, 2000 Antwerpen",
                                                                "delivery_date": "20/12/2026"}}).json()
    assert {i["rule_code"]: i["severity"] for i in c["issues"]}["BE-WARRANTY-CONSUMER"] == "verified"
    assert owner.patch(f"/api/contracts/{c['id']}", json={"data": {"evil_clause": "x"}}).status_code == 422
    pdf = owner.get(f"/api/contracts/{c['id']}/pdf")
    text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf.content)).pages)
    assert "ONTWERPSJABLOON" in text and "Koper Test" in text and VIN in text
    owner.patch(f"/api/contracts/{c['id']}", json={"status": "final"})
    assert owner.patch(f"/api/contracts/{c['id']}", json={"data": {"buyer_name": "Other"}}).status_code == 409


def test_dashboard_values_come_from_database(client, owner):
    _setup(owner)
    d = owner.get("/api/dashboard").json()
    assert d["totals"]["vehicles"] == 1 and d["subscription"]["plan_code"] == "professional"
    assert d["monthly_usage"][-1]["documents"] == 1 and d["monthly_usage"][-1]["ai_analyses"] >= 1
    assert d["recent_analyses"] and d["missing_by_type"]["registration"] == 1


def test_gdpr_export_and_deletion(client):
    acc = make_account(client, plan="professional")
    v = _setup(acc)
    r = acc.get("/api/organisation/export")
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = z.namelist()
    assert "vehicles.json" in names and any(n.startswith(f"files/{v['id']}/") for n in names)
    from app.config import get_settings
    from pathlib import Path
    storage_root = Path(get_settings().local_storage_path)
    assert list(storage_root.glob(f"org/{acc.org_id}/**/*.pdf"))
    me = acc.get("/api/organisation").json()
    assert acc.post("/api/organisation/delete", json={"confirm_name": "wrong", "password": "Sterk-Wachtwoord-2026"}).status_code == 400
    assert acc.post("/api/organisation/delete", json={"confirm_name": me["name"], "password": "Sterk-Wachtwoord-2026"}).status_code == 200
    assert not list(storage_root.glob(f"org/{acc.org_id}/**/*.pdf"))
    from app.db import system_session
    from app.models import ExtractedField, Vehicle
    from sqlalchemy import func, select
    with system_session() as db:
        assert db.scalar(select(func.count(Vehicle.id)).where(Vehicle.organisation_id == acc.org_id)) == 0
        assert db.scalar(select(func.count(ExtractedField.id)).where(ExtractedField.organisation_id == acc.org_id)) == 0
    assert acc.get("/api/vehicles").json()["detail"] == "no_organisation_membership"
