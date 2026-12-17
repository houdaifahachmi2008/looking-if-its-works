import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..ratelimit import client_ip
from ..deps import (OrgContext, active_plan, enforce_vehicle_limit, get_org_context, require_feature,
                    require_role, require_writable)
from ..models import AIAnalysis, AuditLog, ComplianceFinding, ExtractedField, Vehicle, VehicleDocument
from ..serializers import document_out, field_out, finding_out, iso, vehicle_out
from ..services.events import audit, usage
from ..services.normalize import normalize_field, normalize_plate, normalize_vin, parse_date, parse_mileage
from ..services.pdf import vehicle_report
from ..services.pipeline import dispatch, enqueue_vehicle_analysis, org_dict, org_priority
from ..services.storage import get_storage
from .organisation import _user_names

router = APIRouter(prefix="/api", tags=["vehicles"])
STATUSES = ("purchased", "under_inspection", "preparation", "ready_for_sale", "published", "sold")
EDITABLE = ("brand", "model", "version", "registration_number", "vin", "first_registration_date", "manufacturing_year",
            "mileage_km", "fuel_type", "transmission", "engine_power_kw", "purchase_price", "sale_price", "status",
            "description")


class VehicleIn(BaseModel):
    brand: str | None = Field(default=None, max_length=80)
    model: str | None = Field(default=None, max_length=120)
    version: str | None = Field(default=None, max_length=160)
    registration_number: str | None = Field(default=None, max_length=20)
    vin: str | None = Field(default=None, max_length=25)
    first_registration_date: date | None = None
    manufacturing_year: int | None = Field(default=None, ge=1900, le=2100)
    mileage_km: int | None = Field(default=None, ge=0, le=2_000_000)
    fuel_type: str | None = Field(default=None, max_length=30)
    transmission: str | None = Field(default=None, max_length=30)
    engine_power_kw: int | None = Field(default=None, ge=0, le=2000)
    purchase_price: Decimal | None = Field(default=None, ge=0, le=10_000_000)
    sale_price: Decimal | None = Field(default=None, ge=0, le=10_000_000)
    status: str | None = None
    description: str | None = Field(default=None, max_length=10_000)

    @field_validator("status")
    @classmethod
    def _status(cls, v):
        if v is not None and v not in STATUSES:
            raise ValueError("invalid_status")
        return v

    @field_validator("vin")
    @classmethod
    def _vin(cls, v):
        return normalize_vin(v) if v else None

    @field_validator("registration_number")
    @classmethod
    def _plate(cls, v):
        return normalize_plate(v) if v else None


def lang_of(ctx: OrgContext, lang: str | None) -> str:
    return lang if lang in ("nl", "fr", "en") else (ctx.user.language or "nl")


def get_vehicle(ctx: OrgContext, vehicle_id) -> Vehicle:
    try:
        vid = uuid.UUID(str(vehicle_id))
    except ValueError:
        raise HTTPException(404, "not_found")
    v = ctx.db.scalars(select(Vehicle).where(Vehicle.id == vid, Vehicle.organisation_id == ctx.org_id,
                                             Vehicle.deleted_at.is_(None))).first()
    if not v:
        raise HTTPException(404, "not_found")
    return v


def _next_reference(db: Session, org_id) -> str:
    n = db.scalar(select(func.count(Vehicle.id)).where(Vehicle.organisation_id == org_id)) or 0
    return f"AC-{datetime.now().year}-{n + 1:04d}"


def finding_counts(db: Session, vehicle_ids: list) -> dict:
    if not vehicle_ids:
        return {}
    rows = db.execute(select(ComplianceFinding.vehicle_id, ComplianceFinding.severity, func.count())
                      .where(ComplianceFinding.vehicle_id.in_(vehicle_ids), ComplianceFinding.is_current.is_(True),
                             ComplianceFinding.resolved_at.is_(None), ComplianceFinding.advertisement_id.is_(None))
                      .group_by(ComplianceFinding.vehicle_id, ComplianceFinding.severity)).all()
    out: dict = {}
    for vid, sev, n in rows:
        out.setdefault(vid, {"critical": 0, "warning": 0, "info": 0, "verified": 0})[sev] = n
    return out


@router.get("/vehicles")
def list_vehicles(q: str | None = None, status: str | None = None, archived: bool = False, has_critical: bool | None = None,
                  limit: int = Query(50, le=200), offset: int = 0, ctx: OrgContext = Depends(get_org_context)):
    query = select(Vehicle).where(Vehicle.organisation_id == ctx.org_id, Vehicle.deleted_at.is_(None))
    query = query.where(Vehicle.archived_at.is_not(None) if archived else Vehicle.archived_at.is_(None))
    if status:
        query = query.where(Vehicle.status == status)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(or_(Vehicle.brand.ilike(like), Vehicle.model.ilike(like), Vehicle.vin.ilike(like),
                                Vehicle.registration_number.ilike(f"%{normalize_plate(q) or q}%"), Vehicle.reference.ilike(like)))
    if has_critical:
        crit = select(ComplianceFinding.vehicle_id).where(ComplianceFinding.severity == "critical",
                                                         ComplianceFinding.is_current.is_(True),
                                                         ComplianceFinding.resolved_at.is_(None))
        query = query.where(Vehicle.id.in_(crit))
    total = ctx.db.scalar(select(func.count()).select_from(query.subquery()))
    rows = ctx.db.scalars(query.order_by(Vehicle.updated_at.desc()).limit(limit).offset(offset)).all()
    counts = finding_counts(ctx.db, [v.id for v in rows])
    doc_counts = dict(ctx.db.execute(select(VehicleDocument.vehicle_id, func.count()).where(
        VehicleDocument.vehicle_id.in_([v.id for v in rows]), VehicleDocument.deleted_at.is_(None),
        VehicleDocument.kind == "document").group_by(VehicleDocument.vehicle_id)).all()) if rows else {}
    return {"total": total, "items": [vehicle_out(v, {"findings": counts.get(v.id, {}), "document_count": doc_counts.get(v.id, 0)})
                                      for v in rows]}


@router.post("/vehicles", status_code=201)
def create_vehicle(body: VehicleIn, request: Request, ctx: OrgContext = Depends(get_org_context)):
    enforce_vehicle_limit(ctx)
    data = body.model_dump(exclude_unset=True)
    v = Vehicle(organisation_id=ctx.org_id, reference=_next_reference(ctx.db, ctx.org_id), created_by=ctx.user.id,
                status=data.pop("status", None) or "purchased", **data)
    v.confirmed_fields = [k for k, val in data.items() if val is not None]  # entered by a human
    ctx.db.add(v)
    ctx.db.flush()
    audit(ctx.db, ctx.org_id, ctx.user.id, "vehicle.created", "vehicle", v.id, v.id, ip=client_ip(request))
    ctx.db.commit()
    return vehicle_out(v)


@router.get("/vehicles/{vehicle_id}")
def get_vehicle_detail(vehicle_id: str, ctx: OrgContext = Depends(get_org_context)):
    v = get_vehicle(ctx, vehicle_id)
    last = ctx.db.scalars(select(AIAnalysis).where(AIAnalysis.vehicle_id == v.id).order_by(AIAnalysis.created_at.desc())).first()
    pending = ctx.db.scalar(select(func.count(AIAnalysis.id)).where(AIAnalysis.vehicle_id == v.id,
                                                                    AIAnalysis.status.in_(["queued", "running"])))
    return vehicle_out(v, {"findings": finding_counts(ctx.db, [v.id]).get(v.id, {}), "processing": pending > 0,
                           "last_analysis_at": iso(last.created_at) if last else None})


@router.patch("/vehicles/{vehicle_id}")
def update_vehicle(vehicle_id: str, body: VehicleIn, request: Request, ctx: OrgContext = Depends(require_writable)):
    v = get_vehicle(ctx, vehicle_id)
    data = body.model_dump(exclude_unset=True)
    # Re-activating a sold vehicle makes it count against the plan limit again (AUD-03).
    if v.status == "sold" and data.get("status") not in (None, "sold") and not v.archived_at:
        enforce_vehicle_limit(ctx)
    changes = {}
    for k, new in data.items():
        old = getattr(v, k)
        if old != new:
            changes[k] = {"from": str(old) if old is not None else None, "to": str(new) if new is not None else None}
            setattr(v, k, new)
    if "status" in changes:
        v.sold_at = datetime.now(timezone.utc) if v.status == "sold" else None
    v.confirmed_fields = sorted(set(v.confirmed_fields or []) | {k for k in changes if k in EDITABLE and k != "status"})
    if changes:
        audit(ctx.db, ctx.org_id, ctx.user.id, "vehicle.updated", "vehicle", v.id, v.id, {"changes": changes},
              ip=client_ip(request))
    ctx.db.commit()
    return vehicle_out(v)


@router.post("/vehicles/{vehicle_id}/archive")
def archive(vehicle_id: str, ctx: OrgContext = Depends(require_writable)):
    v = get_vehicle(ctx, vehicle_id)
    v.archived_at = datetime.now(timezone.utc)
    audit(ctx.db, ctx.org_id, ctx.user.id, "vehicle.archived", "vehicle", v.id, v.id)
    ctx.db.commit()
    return vehicle_out(v)


@router.post("/vehicles/{vehicle_id}/unarchive")
def unarchive(vehicle_id: str, ctx: OrgContext = Depends(require_writable)):
    v = get_vehicle(ctx, vehicle_id)
    if v.status != "sold":
        enforce_vehicle_limit(ctx)
    v.archived_at = None
    audit(ctx.db, ctx.org_id, ctx.user.id, "vehicle.unarchived", "vehicle", v.id, v.id)
    ctx.db.commit()
    return vehicle_out(v)


@router.delete("/vehicles/{vehicle_id}")
def delete_vehicle(vehicle_id: str, ctx: OrgContext = Depends(require_role("admin"))):
    v = get_vehicle(ctx, vehicle_id)
    storage = get_storage()
    for d in ctx.db.scalars(select(VehicleDocument).where(VehicleDocument.vehicle_id == v.id)).all():
        storage.delete(d.storage_key)
    audit(ctx.db, ctx.org_id, ctx.user.id, "vehicle.deleted", "vehicle", v.id, v.id, {"reference": v.reference})
    ctx.db.delete(v)
    ctx.db.commit()
    return {"ok": True}


@router.post("/vehicles/{vehicle_id}/analyze", status_code=202)
def analyze(vehicle_id: str, ctx: OrgContext = Depends(require_feature("basic_crosscheck"))):
    v = get_vehicle(ctx, vehicle_id)
    active_plan(ctx)  # cross-checks are rule-based: no AI quota needed (AUD-35), but a usable subscription is
    a = enqueue_vehicle_analysis(ctx.db, ctx.org_id, v.id, ctx.user.id, org_priority(ctx.db, ctx.org_id))
    ctx.db.commit()
    dispatch([a.id])
    return {"analysis_id": str(a.id)}


@router.get("/vehicles/{vehicle_id}/fields")
def vehicle_fields(vehicle_id: str, include_superseded: bool = False, lang: str | None = None,
                   ctx: OrgContext = Depends(get_org_context)):
    v = get_vehicle(ctx, vehicle_id)
    q = select(ExtractedField).where(ExtractedField.vehicle_id == v.id)
    if not include_superseded:
        q = q.where(ExtractedField.superseded.is_(False))
    docs = {d.id: d for d in ctx.db.scalars(select(VehicleDocument).where(VehicleDocument.vehicle_id == v.id)).all()}
    rows = [f for f in ctx.db.scalars(q.order_by(ExtractedField.field_name, ExtractedField.created_at)).all()
            if f.document_id in docs and docs[f.document_id].deleted_at is None]
    L = lang_of(ctx, lang)
    return [field_out(f, docs[f.document_id].original_filename, L) for f in rows]


class FieldReview(BaseModel):
    action: str = Field(pattern="^(confirm|correct|reject|reset)$")
    corrected_value: str | None = Field(default=None, max_length=500)


def _get_field(ctx: OrgContext, field_id: str) -> ExtractedField:
    f = ctx.db.scalars(select(ExtractedField).where(ExtractedField.id == field_id,
                                                    ExtractedField.organisation_id == ctx.org_id)).first()
    if not f:
        raise HTTPException(404, "not_found")
    return f


@router.patch("/fields/{field_id}")
def review_field(field_id: str, body: FieldReview, lang: str | None = None, ctx: OrgContext = Depends(require_writable)):
    f = _get_field(ctx, field_id)
    before = f.verification_status
    if body.action == "correct":
        if not body.corrected_value or normalize_field(f.field_name, body.corrected_value) is None:
            raise HTTPException(422, "invalid_corrected_value")
        f.corrected_value = body.corrected_value.strip()
        f.verification_status = "corrected"
    elif body.action == "reset":
        f.verification_status, f.corrected_value = "unverified", None
    else:
        f.verification_status = {"confirm": "confirmed", "reject": "rejected"}[body.action]
    f.verified_by, f.verified_at = ctx.user.id, datetime.now(timezone.utc)
    audit(ctx.db, ctx.org_id, ctx.user.id, f"field.{body.action}", "extracted_field", f.id, f.vehicle_id,
          {"field": f.field_name, "value": f.value, "corrected_value": f.corrected_value, "previous_status": before})
    ctx.db.commit()
    doc = ctx.db.get(VehicleDocument, f.document_id)
    return field_out(f, doc.original_filename if doc else None, lang_of(ctx, lang))


APPLICABLE = {"vin", "registration_number", "brand", "model", "version", "first_registration_date", "manufacturing_year",
              "mileage_km", "fuel_type", "transmission", "engine_power_kw"}


class ApplyIn(BaseModel):
    force: bool = False


@router.post("/fields/{field_id}/apply")
def apply_field(field_id: str, body: ApplyIn, ctx: OrgContext = Depends(require_writable)):
    """Copy a reviewed extracted value into the vehicle record. Confirmed vehicle data is never overwritten
    without an explicit `force` from the user."""
    f = _get_field(ctx, field_id)
    if f.field_name not in APPLICABLE:
        raise HTTPException(422, "field_not_applicable")
    if f.verification_status not in ("confirmed", "corrected"):
        raise HTTPException(409, "review_value_first")
    v = get_vehicle(ctx, f.vehicle_id)
    raw = f.corrected_value if f.verification_status == "corrected" else f.value
    norm = normalize_field(f.field_name, raw)
    value = {"first_registration_date": lambda: parse_date(norm), "mileage_km": lambda: parse_mileage(norm),
             "manufacturing_year": lambda: int(norm), "engine_power_kw": lambda: int(norm)}.get(f.field_name, lambda: norm)()
    current = getattr(v, f.field_name)
    if current not in (None, "") and current != value and f.field_name in (v.confirmed_fields or []) and not body.force:
        raise HTTPException(409, "vehicle_value_confirmed_use_force")
    setattr(v, f.field_name, value)
    v.confirmed_fields = sorted(set(v.confirmed_fields or []) | {f.field_name})
    audit(ctx.db, ctx.org_id, ctx.user.id, "vehicle.field_applied", "vehicle", v.id, v.id,
          {"field": f.field_name, "from": str(current) if current is not None else None, "to": str(value), "source_field_id": str(f.id)})
    ctx.db.commit()
    return vehicle_out(v)


@router.get("/vehicles/{vehicle_id}/findings")
def vehicle_findings(vehicle_id: str, include_history: bool = False, lang: str | None = None,
                     ctx: OrgContext = Depends(get_org_context)):
    v = get_vehicle(ctx, vehicle_id)
    q = select(ComplianceFinding).where(ComplianceFinding.vehicle_id == v.id, ComplianceFinding.advertisement_id.is_(None))
    if not include_history:
        q = q.where(ComplianceFinding.is_current.is_(True))
    rows = ctx.db.scalars(q.order_by(ComplianceFinding.created_at.desc())).all()
    names = {str(d.id): d.original_filename for d in ctx.db.scalars(select(VehicleDocument).where(VehicleDocument.vehicle_id == v.id)).all()}
    L = lang_of(ctx, lang)
    order = {"critical": 0, "warning": 1, "info": 2, "verified": 3}
    return sorted([finding_out(f, L, names) for f in rows], key=lambda x: (order[x["severity"]], x["category"]))


class ResolveIn(BaseModel):
    note: str = Field(min_length=3, max_length=2000)


@router.post("/findings/{finding_id}/resolve")
def resolve_finding(finding_id: str, body: ResolveIn, ctx: OrgContext = Depends(require_writable)):
    f = ctx.db.scalars(select(ComplianceFinding).where(ComplianceFinding.id == finding_id,
                                                       ComplianceFinding.organisation_id == ctx.org_id)).first()
    if not f:
        raise HTTPException(404, "not_found")
    f.resolved_at, f.resolved_by, f.resolution_note = datetime.now(timezone.utc), ctx.user.id, body.note
    audit(ctx.db, ctx.org_id, ctx.user.id, "finding.resolved", "finding", f.id, f.vehicle_id, {"code": f.code, "note": body.note})
    ctx.db.commit()
    return {"ok": True}


@router.get("/vehicles/{vehicle_id}/timeline")
def timeline(vehicle_id: str, ctx: OrgContext = Depends(get_org_context)):
    v = get_vehicle(ctx, vehicle_id)
    rows = ctx.db.scalars(select(AuditLog).where(AuditLog.vehicle_id == v.id).order_by(AuditLog.created_at.desc()).limit(300)).all()
    from .organisation import audit_out
    names = _user_names(ctx.db, {r.user_id for r in rows if r.user_id})
    return [audit_out(r, names) for r in rows]


@router.get("/vehicles/{vehicle_id}/report.pdf")
def report(vehicle_id: str, lang: str | None = None, ctx: OrgContext = Depends(require_feature("pdf_reports"))):
    v = get_vehicle(ctx, vehicle_id)
    L = lang_of(ctx, lang)
    docs = ctx.db.scalars(select(VehicleDocument).where(VehicleDocument.vehicle_id == v.id, VehicleDocument.deleted_at.is_(None),
                                                        VehicleDocument.kind == "document")).all()
    names = {str(d.id): d.original_filename for d in docs}
    fields = [f for f in vehicle_fields(vehicle_id, False, L, ctx) if f["verification_status"] != "rejected"]
    findings = [f for f in vehicle_findings(vehicle_id, False, L, ctx) if not f["resolved_at"]]
    for f in findings:
        f["params"] = ctx.db.get(ComplianceFinding, uuid.UUID(f["id"])).params
        f["source_names"] = [names.get(i, i) for i in f["source_document_ids"]]
    plan = active_plan(ctx)
    pdf = vehicle_report({**vehicle_out(v)}, org_dict(ctx.org), [document_out(d, L) for d in docs], fields, findings, L,
                         advanced="advanced_reporting" in (plan.features or []))
    usage(ctx.db, ctx.org_id, "report", meta={"vehicle_id": str(v.id)})
    audit(ctx.db, ctx.org_id, ctx.user.id, "report.generated", "vehicle", v.id, v.id, {"lang": L})
    ctx.db.commit()
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="autocheck-{v.reference}-{L}.pdf"'})
