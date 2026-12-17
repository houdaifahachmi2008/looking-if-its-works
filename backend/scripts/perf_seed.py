"""Seed a THROWAWAY database with synthetic load data for performance testing.

    DATABASE_URL=postgresql+psycopg://.../autocheck_perf python -m scripts.perf_seed --garages 25 --vehicles 300

Everything is fictitious. Never run this against a production database: it refuses unless the database
name contains "perf" or "test".
"""
import argparse
import random
import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import insert, select

from app.config import get_settings
from app.db import system_session
from app.models import (ComplianceFinding, ExtractedField, Organisation, OrganisationMember, Plan, Subscription, User,
                        Vehicle, VehicleDocument)
from app.security import hash_password

BRANDS = [("Volkswagen", "Golf"), ("BMW", "320d"), ("Audi", "A4"), ("Renault", "Clio"), ("Peugeot", "308"),
          ("Toyota", "Yaris"), ("Mercedes-Benz", "C 200"), ("Skoda", "Octavia")]
PASSWORD = "Synthetic-Perf-2026"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--garages", type=int, default=25)
    ap.add_argument("--vehicles", type=int, default=300)
    a = ap.parse_args()
    db_name = get_settings().database_url.rsplit("/", 1)[-1]
    if "perf" not in db_name and "test" not in db_name:
        raise SystemExit(f"refusing to seed database '{db_name}' (name must contain 'perf' or 'test')")
    rnd = random.Random(42)
    now = datetime.now(timezone.utc)
    pw = hash_password(PASSWORD)
    with system_session() as db:
        premium = db.scalars(select(Plan).where(Plan.code == "premium")).one()
        for g in range(a.garages):
            org = Organisation(name=f"Perf Garage {g:03d}")
            user = User(email=f"perf{g:03d}@perf-garage-synthetic.be", password_hash=pw, full_name=f"Perf Owner {g}",
                        email_verified_at=now)
            db.add_all([org, user])
            db.flush()
            db.add(OrganisationMember(organisation_id=org.id, user_id=user.id, role="owner"))
            db.add(Subscription(organisation_id=org.id, plan_id=premium.id, status="active",
                                current_period_end=now + timedelta(days=30)))
            vehicles, docs, fields, findings = [], [], [], []
            for i in range(a.vehicles):
                vid = uuid.uuid4()
                brand, model = rnd.choice(BRANDS)
                vehicles.append(dict(id=vid, organisation_id=org.id, reference=f"P{g:03d}-{i:04d}", brand=brand,
                                     model=model, mileage_km=rnd.randint(5_000, 250_000),
                                     status=rnd.choice(["draft", "for_sale", "for_sale", "sold"]),
                                     vin=f"WPERF{g:03d}{i:04d}00000"[:17], sale_price=rnd.randint(3_000, 60_000)))
                for k, kind in enumerate(("car_pass", "registration", "inspection")):
                    did = uuid.uuid4()
                    docs.append(dict(id=did, organisation_id=org.id, vehicle_id=vid, original_filename=f"{kind}.pdf",
                                     storage_key=f"perf/{did}.pdf", mime_type="application/pdf", size_bytes=40_000,
                                     sha256=uuid.uuid4().hex * 2, doc_type=kind, processing_status="done", page_count=1))
                    for fname, val in (("vin", f"WPERF{g:03d}{i:04d}00000"[:17]), ("mileage_km", f"{rnd.randint(5, 250)}.000 km"),
                                       ("document_date", date(2026, rnd.randint(1, 12), 1).strftime("%d/%m/%Y"))):
                        fields.append(dict(organisation_id=org.id, vehicle_id=vid, document_id=did, field_name=fname,
                                           value=val, page=1, confidence=0.8, source="rules"))
                for code, sev in (("field_consistent", "verified"), ("inspection_valid", "info"),
                                  ("mileage_increasing", "verified"), (rnd.choice(["field_conflict", "low_confidence"]), "warning")):
                    findings.append(dict(organisation_id=org.id, vehicle_id=vid, category="crosscheck", code=code,
                                         severity=sev, params={}, is_current=True))
            for model_cls, rows in ((Vehicle, vehicles), (VehicleDocument, docs), (ExtractedField, fields),
                                    (ComplianceFinding, findings)):
                db.execute(insert(model_cls), rows)
            db.commit()
            print(f"garage {g + 1}/{a.garages}: {len(vehicles)} vehicles, {len(docs)} docs, "
                  f"{len(fields)} fields, {len(findings)} findings")


if __name__ == "__main__":
    main()
