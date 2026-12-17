from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ..config import get_settings
from ..deps import OrgContext, ai_quota_left, require_feature
from ..models import Advertisement, ComplianceFinding, ComplianceRule, VehicleDocument
from ..serializers import finding_out, iso
from ..services.ad_checker import ai_improve_ad, check_ad, template_ad
from ..services.compliance_engine import ComplianceContext, evaluate_rules
from ..services.crosscheck import max_documented_mileage
from ..services.events import audit, record_error, usage
from ..services.files import FileRejected, validate_upload
from ..services.pipeline import load_vehicle_inputs, org_dict, vehicle_dict
from ..services.text_extraction import extract_text
from .vehicles import get_vehicle, lang_of

router = APIRouter(prefix="/api/advertisements", tags=["advertisements"])


class Stated(BaseModel):
    price: int | None = None
    mileage_km: int | None = None
    first_registration_date: str | None = None
    year: int | None = None
    fuel_type: str | None = None
    transmission: str | None = None
    engine_power_kw: int | None = None
    warranty_months: int | None = None


class AdIn(BaseModel):
    vehicle_id: str | None = None
    text: str = Field(min_length=10, max_length=20000)
    language: str = Field(default="nl", pattern="^(nl|fr|en)$")
    stated: Stated = Stated()
    improve: bool = True


def ad_out(ad: Advertisement, findings: list, lang: str) -> dict:
    return {"id": str(ad.id), "vehicle_id": str(ad.vehicle_id) if ad.vehicle_id else None, "language": ad.language,
            "version": ad.version, "source_text": ad.source_text, "stated_values": ad.stated_values,
            "improved_text": ad.improved_text, "improved_by": ad.improved_by, "issue_count": ad.issue_count,
            "created_at": iso(ad.created_at), "findings": [finding_out(f, lang) for f in findings]}


@router.post("", status_code=201)
def check(body: AdIn, ctx: OrgContext = Depends(require_feature("ad_checker"))):
    vehicle, vdict, doc_types, documented, fields = None, {}, set(), None, []
    if body.vehicle_id:
        vehicle = get_vehicle(ctx, body.vehicle_id)
        vdict = vehicle_dict(vehicle)
        _, _, fields, dt = load_vehicle_inputs(ctx.db, vehicle)
        doc_types = set(dt)
        best = max_documented_mileage(fields)
        documented = best[0] if best else None
    findings, stated = check_ad(body.text, body.stated.model_dump(), vdict, documented, doc_types)
    version = 1
    if vehicle:
        version = (ctx.db.scalar(select(func.max(Advertisement.version)).where(Advertisement.vehicle_id == vehicle.id)) or 0) + 1
    ad = Advertisement(organisation_id=ctx.org_id, vehicle_id=vehicle.id if vehicle else None, language=body.language,
                       version=version, source_text=body.text, stated_values={k: v for k, v in stated.items() if v is not None},
                       created_by=ctx.user.id)
    ctx.db.add(ad)
    ctx.db.flush()
    problems = [f for f in findings if f.severity != "verified"]
    ad.issue_count = len(problems)
    stored = []
    for f in findings:
        if not vehicle:
            continue
        cf = ComplianceFinding(organisation_id=ctx.org_id, vehicle_id=vehicle.id, advertisement_id=ad.id, category="advertisement",
                               code=f.code, severity=f.severity, params=f.params, conflicting_values=f.conflicting_values)
        ctx.db.add(cf)
        stored.append(cf)
    # legal rules applicable to advertisements (separate from suggestions above)
    if vehicle and "compliance_checklist" in (active_features := _features(ctx)):
        rules = ctx.db.scalars(select(ComplianceRule).where(ComplianceRule.is_current.is_(True))).all()
        cctx = ComplianceContext(vdict, org_dict(ctx.org), {}, fields,
                                 advertisement={"text": body.text, "issue_codes": [f.code for f in findings] +
                                                [f"ad_missing_info:{f.params.get('item')}" for f in findings if f.code == "ad_missing_info"]})
        for rule, f in evaluate_rules(rules, cctx, {"advertisement"}):
            cf = ComplianceFinding(organisation_id=ctx.org_id, vehicle_id=vehicle.id, advertisement_id=ad.id, rule_id=rule.id,
                                   category="compliance", code=f.code, severity=f.severity, params=f.params)
            ctx.db.add(cf)
            stored.append(cf)
    if body.improve:
        has_carpass = "car_pass" in doc_types
        warranty = body.stated.warranty_months or stated.get("warranty_months")
        if get_settings().ai_enabled and vehicle and ai_quota_left(ctx) > 0:  # quota reached -> template text
            from ..i18n import render_finding
            try:
                facts = {k: v for k, v in vdict.items() if v not in (None, "")}
                facts.update({"car_pass_available": has_carpass, "warranty_months": warranty,
                              "dealer": ctx.org.legal_name or ctx.org.name})
                ad.improved_text, ad.improved_by = ai_improve_ad(
                    body.text, facts, [render_finding(f.code, f.params, "en")["title"] for f in problems], body.language)
                usage(ctx.db, ctx.org_id, "ai_ad_rewrite")
            except Exception as e:
                record_error("api", f"ad improvement failed: {e}", ctx.org_id)
        if not ad.improved_text and vehicle:
            ad.improved_text = template_ad(vdict, body.language, org_dict(ctx.org), has_carpass, warranty)
            ad.improved_by = "template"
    usage(ctx.db, ctx.org_id, "ad_check")
    audit(ctx.db, ctx.org_id, ctx.user.id, "advertisement.checked", "advertisement", ad.id, vehicle.id if vehicle else None,
          {"issues": ad.issue_count, "version": version})
    ctx.db.commit()
    L = lang_of(ctx, None)
    if not vehicle:  # nothing persisted as findings without a vehicle; render transient ones
        from types import SimpleNamespace
        import uuid as _u
        stored = [SimpleNamespace(id=_u.uuid4(), vehicle_id=None, category="advertisement", code=f.code, severity=f.severity,
                                  params=f.params, source_document_ids=[], conflicting_values=f.conflicting_values,
                                  origin="deterministic", is_current=True, resolved_at=None, resolution_note=None,
                                  advertisement_id=ad.id, created_at=None) for f in findings]
    return ad_out(ad, stored, L)


def _features(ctx: OrgContext) -> set:
    from ..deps import active_plan
    return set(active_plan(ctx).features or [])


@router.post("/extract-text")
async def extract_ad_text(file: UploadFile = File(...), ctx: OrgContext = Depends(require_feature("ad_checker"))):
    """Turn an uploaded advertisement (PDF or screenshot) into text for the checker form."""
    data = await file.read(get_settings().max_upload_mb * 1024 * 1024 + 1)
    try:
        vf = validate_upload(data, file.filename or "ad")
    except FileRejected as e:
        raise HTTPException(422, e.code)
    res = extract_text(vf.data, vf.ext)
    text = "\n".join(p.text for p in res.pages if p.text).strip()
    if not text:
        raise HTTPException(422, "no_text_found")
    return {"text": text[:20000], "method": res.method}


@router.get("")
def list_ads(vehicle_id: str | None = None, ctx: OrgContext = Depends(require_feature("ad_checker"))):
    q = select(Advertisement).where(Advertisement.organisation_id == ctx.org_id)
    if vehicle_id:
        q = q.where(Advertisement.vehicle_id == vehicle_id)
    rows = ctx.db.scalars(q.order_by(Advertisement.created_at.desc()).limit(100)).all()
    return [{"id": str(a.id), "vehicle_id": str(a.vehicle_id) if a.vehicle_id else None, "version": a.version,
             "language": a.language, "issue_count": a.issue_count, "improved_by": a.improved_by,
             "excerpt": a.source_text[:160], "created_at": iso(a.created_at)} for a in rows]


@router.get("/{ad_id}")
def get_ad(ad_id: str, lang: str | None = None, ctx: OrgContext = Depends(require_feature("ad_checker"))):
    ad = ctx.db.scalars(select(Advertisement).where(Advertisement.id == ad_id, Advertisement.organisation_id == ctx.org_id)).first()
    if not ad:
        raise HTTPException(404, "not_found")
    findings = ctx.db.scalars(select(ComplianceFinding).where(ComplianceFinding.advertisement_id == ad.id)).all()
    return ad_out(ad, findings, lang_of(ctx, lang))
