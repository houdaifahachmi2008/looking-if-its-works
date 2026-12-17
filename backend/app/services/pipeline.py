"""Document processing pipeline and vehicle analysis.

Steps: validate (upload) -> store (upload) -> text extraction / OCR -> classification -> structured extraction
(Claude or rules) -> schema validation -> grounding & normalisation -> save fields -> cross-check & compliance
-> findings -> notification. Users then review/confirm each extracted value.

Extracted values are NEVER written into the vehicle record automatically."""
import logging
import re
import traceback
import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import (AIAnalysis, ComplianceFinding, ComplianceRule, Contract, ExtractedField, Organisation, Subscription,
                      Vehicle, VehicleDocument)
from . import rule_extractor
from .ai_extractor import AIRefused, AIUnavailable, extract_with_ai
from .compliance_engine import ComplianceContext, evaluate_rules, unidentified_doc_ids
from .crosscheck import DocInfo, FieldInfo, run_crosscheck
from .events import audit, notify, record_error, usage
from .normalize import normalize_field, normalize_text, parse_date, parse_mileage
from .storage import get_storage
from .text_extraction import extract_text

log = logging.getLogger("autocheck.pipeline")
RULES_ENGINE = "rules-v1"


def now():
    return datetime.now(timezone.utc)


# ----------------------------------------------------------------------------- enqueue
def enqueue_document(db: Session, doc: VehicleDocument, user_id, priority: int = 5) -> AIAnalysis:
    a = AIAnalysis(organisation_id=doc.organisation_id, vehicle_id=doc.vehicle_id, document_id=doc.id,
                   kind="document_extraction", status="queued", priority=priority, requested_by=user_id)
    db.add(a)
    doc.processing_status = "pending"
    return a


def enqueue_vehicle_analysis(db: Session, org_id, vehicle_id, user_id, priority: int = 5) -> AIAnalysis:
    a = AIAnalysis(organisation_id=org_id, vehicle_id=vehicle_id, kind="cross_check", status="queued",
                   priority=priority, requested_by=user_id)
    db.add(a)
    return a


def org_priority(db: Session, org_id) -> int:
    sub = db.scalars(select(Subscription).where(Subscription.organisation_id == org_id)).first()
    return 1 if sub and "priority_processing" in (sub.plan.features or []) else 5


# ----------------------------------------------------------------------------- grounding
_NUM_RX = re.compile(r"(?<![A-Za-z0-9])(\d{1,3}(?:[.\s\u00a0\u202f']\d{3})+|\d+)(?![A-Za-z0-9])")


def numbers_in(text: str) -> set[str]:
    """Standalone numbers in the text (thousand separators removed). Digits inside VINs etc. are not numbers."""
    return {re.sub(r"\D", "", m.group(1)) for m in _NUM_RX.finditer(text)} | \
        {re.sub(r"\D", "", m.group(1)) for m in re.finditer(r"(?<![A-Za-z0-9])(\d+)(?![A-Za-z0-9])", text)}


def is_grounded(field: str, value: str, norm: str | None, text: str) -> bool:
    if not text or not norm:
        return False
    hay = normalize_text(text) or ""
    if field == "mileage_record":
        d, km = norm.split("|")
        digits_ok = km in numbers_in(text)
        dd = parse_date(d)
        date_ok = any(fmt in text for fmt in (dd.strftime("%d/%m/%Y"), dd.strftime("%d.%m.%Y"), dd.strftime("%d-%m-%Y"),
                                              dd.isoformat(), dd.strftime("%d/%m/%y"))) if dd else False
        return digits_ok and date_ok
    if field in ("mileage_km", "price", "engine_power_kw", "manufacturing_year", "warranty_duration_months"):
        return norm in numbers_in(text)
    if field.endswith("_date") or field == "inspection_valid_until":
        return (normalize_text(value) or "") in hay
    if field in ("fuel_type", "transmission"):
        return (normalize_text(value) or "") in hay
    return (normalize_text(value) or "") in hay


# ----------------------------------------------------------------------------- document processing
def process_document(db: Session, analysis: AIAnalysis) -> None:
    s = get_settings()
    doc = db.get(VehicleDocument, analysis.document_id)
    if not doc or doc.deleted_at:
        raise ValueError("document_not_found")
    doc.processing_status = "processing"
    db.commit()
    data = get_storage().get(doc.storage_key)
    ext = "pdf" if doc.mime_type == "application/pdf" else ("png" if doc.mime_type == "image/png" else "jpg")
    extraction = extract_text(data, ext, keep_images=s.ai_enabled)
    text = extraction.text
    doc.extracted_text = text[:500_000] if text else None
    doc.text_extraction_method = extraction.method
    doc.text_quality = extraction.quality

    fields: list[dict] = []
    engine = RULES_ENGINE
    readable = extraction.quality >= 0.25 or (s.ai_enabled and extraction.page_images)
    unreadable_reason = None if readable else ("no_text_found" if not text else "low_text_quality")
    doc_type, doc_type_conf = rule_extractor.classify(text) if text else ("other", 0.2)
    doc_type_source = "rules"
    result_meta: dict = {"ocr_available": extraction.ocr_available, "text_quality": float(extraction.quality)}

    if s.ai_enabled and readable:
        try:
            # Only send rendered images when the text layer is weak (scans)
            images = extraction.page_images if extraction.quality < 0.6 else []
            ai, meta = extract_with_ai(text, images, doc.original_filename)
            engine = meta["model"]
            analysis.input_tokens, analysis.output_tokens = meta["input_tokens"], meta["output_tokens"]
            result_meta["redactions"] = meta["redactions"]
            result_meta["embedded_instructions"] = ai.contains_embedded_instructions
            doc_type, doc_type_conf, doc_type_source = ai.document_type, max(0.0, min(1.0, ai.document_type_confidence)), "ai"
            if not ai.readable:
                readable, unreadable_reason = False, (ai.unreadable_reason or "unreadable")[:300]
            for f in ai.fields:
                fields.append({"name": f.name, "value": f.value[:500], "page": f.page,
                               "confidence": max(0.0, min(0.95, f.confidence)), "source": "ai"})
        except AIUnavailable:
            pass
        except AIRefused:
            result_meta["ai_error"] = "refused"
        except Exception as e:  # fall back to rules, but keep the error visible
            result_meta["ai_error"] = type(e).__name__
            record_error("worker", f"AI extraction failed: {e}", doc.organisation_id, {"document_id": str(doc.id)})
    if readable and text:
        ai_names = {f["name"] for f in fields}
        for rf in rule_extractor.extract(text, doc_type):
            if rf.field_name not in ai_names:
                fields.append({"name": rf.field_name, "value": rf.value, "page": rf.page, "confidence": rf.confidence,
                               "source": "rules"})
    if doc.doc_type_source != "user":
        doc.doc_type, doc.doc_type_confidence, doc.doc_type_source = doc_type, doc_type_conf, doc_type_source

    # supersede previous automatic, unreviewed values of this document; keep human-reviewed ones
    db.execute(update(ExtractedField).where(ExtractedField.document_id == doc.id,
                                            ExtractedField.verification_status == "unverified",
                                            ExtractedField.superseded.is_(False)).values(superseded=True))
    saved = 0
    for f in fields:
        norm = normalize_field(f["name"], f["value"])
        if norm is None:
            continue
        grounded = is_grounded(f["name"], f["value"], norm, text or "")
        conf = f["confidence"] if grounded else min(f["confidence"], 0.5)
        db.add(ExtractedField(organisation_id=doc.organisation_id, vehicle_id=doc.vehicle_id, document_id=doc.id,
                              analysis_id=analysis.id, field_name=f["name"], value=f["value"], normalized_value=norm,
                              page_number=f["page"], confidence=round(conf, 3), grounded=grounded, source=f["source"]))
        saved += 1
    doc.processing_status = "done" if readable else "unreadable"
    doc.processing_error = unreadable_reason
    analysis.engine = engine
    analysis.result = {**result_meta, "doc_type": doc_type, "fields_saved": saved, "readable": bool(readable),
                       "unreadable_reason": unreadable_reason}
    usage(db, doc.organisation_id, "ai_analysis", meta={"engine": engine})
    if not readable:
        notify(db, doc.organisation_id, "document_unreadable", {"document": doc.original_filename},
               f"/vehicles/{doc.vehicle_id}?tab=documents", analysis.requested_by)


# ----------------------------------------------------------------------------- vehicle analysis
def vehicle_dict(v: Vehicle) -> dict:
    return {"brand": v.brand, "model": v.model, "version": v.version, "registration_number": v.registration_number,
            "vin": v.vin, "first_registration_date": v.first_registration_date.isoformat() if v.first_registration_date else None,
            "manufacturing_year": v.manufacturing_year, "mileage_km": v.mileage_km, "fuel_type": v.fuel_type,
            "transmission": v.transmission, "engine_power_kw": v.engine_power_kw,
            "sale_price": float(v.sale_price) if v.sale_price is not None else None, "description": v.description}


def org_dict(o: Organisation) -> dict:
    return {k: getattr(o, k) for k in ("name", "legal_name", "enterprise_number", "vat_number", "address_line",
                                       "postal_code", "city", "phone", "email")}


def load_vehicle_inputs(db: Session, vehicle: Vehicle):
    docs = db.scalars(select(VehicleDocument).where(VehicleDocument.vehicle_id == vehicle.id,
                                                    VehicleDocument.deleted_at.is_(None),
                                                    VehicleDocument.kind == "document")).all()
    rows = db.scalars(select(ExtractedField).where(ExtractedField.vehicle_id == vehicle.id,
                                                   ExtractedField.superseded.is_(False))).all()
    live_doc_ids = {d.id for d in docs}
    fields = []
    for r in rows:
        if r.document_id not in live_doc_ids:
            continue
        val = r.corrected_value if r.verification_status == "corrected" and r.corrected_value else r.value
        norm = normalize_field(r.field_name, val) if r.verification_status == "corrected" else r.normalized_value
        fields.append(FieldInfo(str(r.document_id), r.field_name, val or "", norm, float(r.confidence), r.grounded,
                                r.verification_status, r.page_number))
    # Check if AI flagged embedded instructions on any document's latest extraction
    doc_inj: dict[uuid.UUID, bool] = {}
    if live_doc_ids:
        ai_rows = db.scalars(
            select(AIAnalysis)
            .where(AIAnalysis.document_id.in_(live_doc_ids), AIAnalysis.kind == "document_extraction", AIAnalysis.status == "done")
            .order_by(AIAnalysis.created_at.desc())
        ).all()
        for a in ai_rows:
            if a.document_id not in doc_inj:
                doc_inj[a.document_id] = bool((a.result or {}).get("embedded_instructions"))
    doc_infos = [DocInfo(str(d.id), d.original_filename, d.doc_type, d.processing_status, d.sha256, d.extracted_text or "",
                         d.processing_error, d.text_extraction_method, doc_inj.get(d.id, False)) for d in docs]
    doc_types: dict[str, list[str]] = {}
    for d in docs:
        if d.processing_status in ("done",) and d.doc_type:
            doc_types.setdefault(d.doc_type, []).append(str(d.id))
    return docs, doc_infos, fields, doc_types


def run_vehicle_analysis(db: Session, analysis: AIAnalysis) -> None:
    # Row lock: two workers analysing the same vehicle at once would otherwise both mark the old findings
    # as not current and both insert a new set, leaving duplicate "current" findings (AUD-13).
    vehicle = db.get(Vehicle, analysis.vehicle_id, with_for_update=True)
    if not vehicle or vehicle.deleted_at:
        raise ValueError("vehicle_not_found")
    org = db.get(Organisation, vehicle.organisation_id)
    sub = db.scalars(select(Subscription).where(Subscription.organisation_id == org.id)).first()
    features = set(sub.plan.features or []) if sub else set()
    advanced = "advanced_crosscheck" in features
    docs, doc_infos, fields, doc_types = load_vehicle_inputs(db, vehicle)
    vdict = vehicle_dict(vehicle)
    findings = run_crosscheck(vdict, doc_infos, fields, advanced=advanced)

    compliance_pairs = []
    if "compliance_checklist" in features:
        rules = db.scalars(select(ComplianceRule).where(ComplianceRule.is_current.is_(True))).all()
        contract = db.scalars(select(Contract).where(Contract.vehicle_id == vehicle.id, Contract.status != "void")
                              .order_by(Contract.created_at.desc())).first()
        ctx = ComplianceContext(vdict, org_dict(org), doc_types, fields, contract=contract.data if contract else None,
                                unidentified_doc_ids=unidentified_doc_ids(docs))
        compliance_pairs = evaluate_rules(rules, ctx, {"vehicle_file", "contract"})

    db.execute(update(ComplianceFinding).where(ComplianceFinding.vehicle_id == vehicle.id,
                                               ComplianceFinding.category.in_(["crosscheck", "compliance"]),
                                               ComplianceFinding.is_current.is_(True)).values(is_current=False))
    counts = {"critical": 0, "warning": 0, "info": 0, "verified": 0}
    for f in findings:
        counts[f.severity] += 1
        db.add(ComplianceFinding(organisation_id=org.id, vehicle_id=vehicle.id, analysis_id=analysis.id,
                                 category="crosscheck", code=f.code, severity=f.severity,
                                 params={**f.params, "source_refs": f.source_refs} if f.source_refs else f.params,
                                 source_document_ids=f.source_document_ids, conflicting_values=f.conflicting_values))
    for rule, f in compliance_pairs:
        counts[f.severity] += 1
        db.add(ComplianceFinding(organisation_id=org.id, vehicle_id=vehicle.id, analysis_id=analysis.id, rule_id=rule.id,
                                 category="compliance", code=f.code, severity=f.severity, params=f.params,
                                 source_document_ids=f.source_document_ids))
    analysis.engine = RULES_ENGINE
    analysis.result = {"counts": counts, "documents": len(docs), "fields": len(fields), "advanced": advanced,
                       "compliance_rules_evaluated": len(compliance_pairs)}
    notify(db, org.id, "analysis_complete", {"vehicle": vehicle.reference, "critical": counts["critical"],
                                             "warning": counts["warning"]}, f"/vehicles/{vehicle.id}?tab=findings",
           analysis.requested_by)
    audit(db, org.id, analysis.requested_by, "analysis.completed", "ai_analysis", analysis.id, vehicle.id, counts)


# ----------------------------------------------------------------------------- job execution
def execute(analysis_id: uuid.UUID) -> None:
    from ..db import system_session
    with system_session() as db:
        a = db.get(AIAnalysis, analysis_id)
        if not a or a.status not in ("queued", "running"):
            return
        org_id = a.organisation_id
    # Run the job inside a tenant-scoped session: RLS applies to the worker too.
    with system_session(org_id) as db:
        a = db.get(AIAnalysis, analysis_id)
        a.status, a.started_at, a.attempts = "running", now(), a.attempts + 1
        db.commit()
        try:
            if a.kind == "document_extraction":
                process_document(db, a)
                a.status, a.finished_at = "done", now()
                follow = AIAnalysis(organisation_id=a.organisation_id, vehicle_id=a.vehicle_id, kind="cross_check",
                                    status="queued", priority=a.priority, requested_by=a.requested_by)
                db.add(follow)
                db.commit()
                if get_settings().processing_mode == "inline":
                    execute(follow.id)
                return
            if a.kind == "cross_check":
                run_vehicle_analysis(db, a)
            a.status, a.finished_at = "done", now()
            db.commit()
        except Exception as e:
            db.rollback()
            a = db.get(AIAnalysis, analysis_id)
            a.status, a.finished_at, a.error = "failed", now(), f"{type(e).__name__}: {e}"[:2000]
            if a.document_id:
                doc = db.get(VehicleDocument, a.document_id)
                if doc:
                    doc.processing_status, doc.processing_error = "failed", type(e).__name__
            db.commit()
            record_error("worker", f"{a.kind} failed: {e}", org_id,
                         {"analysis_id": str(analysis_id), "trace": traceback.format_exc()[-3000:]})


def claim_next() -> uuid.UUID | None:
    """Claim one queued job (safe with several workers thanks to SKIP LOCKED)."""
    from ..db import system_session
    with system_session() as db:
        a = db.scalars(select(AIAnalysis).where(AIAnalysis.status == "queued")
                       .order_by(AIAnalysis.priority, AIAnalysis.created_at).limit(1).with_for_update(skip_locked=True)).first()
        if not a:
            return None
        a.status, a.started_at = "running", now()  # started_at lets maintenance requeue it if the worker dies (AUD-15)
        db.commit()
        return a.id


def dispatch(analysis_ids: list[uuid.UUID]) -> None:
    """Called after the request commits: inline mode executes now, worker mode leaves jobs queued."""
    if get_settings().processing_mode == "inline":
        for aid in analysis_ids:
            execute(aid)
