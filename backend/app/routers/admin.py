"""Platform administration. Admins see organisations, users, subscriptions, usage, processing health,
errors, plans and compliance rules. They do NOT get endpoints to read dealership documents, extracted data
or findings content. Every admin write is audited."""
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ..db import get_db
from ..deps import require_platform_admin
from ..models import (AIAnalysis, AuditLog, ComplianceRule, ErrorLog, Organisation, OrganisationMember, Plan, Subscription,
                      UsageRecord, User, Vehicle, VehicleDocument)
from ..serializers import iso
from ..services.events import audit
from .billing import plan_out

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/overview")
def overview(admin: User = Depends(require_platform_admin), db=Depends(get_db)):
    since = datetime.now(timezone.utc) - timedelta(days=30)
    subs = dict(db.execute(select(Subscription.status, func.count()).group_by(Subscription.status)).all())
    mrr = db.scalar(select(func.coalesce(func.sum(Plan.price_cents), 0)).select_from(Subscription).join(Plan)
                    .where(Subscription.status == "active")) or 0
    ai = dict(db.execute(select(AIAnalysis.status, func.count()).where(AIAnalysis.created_at >= since).group_by(AIAnalysis.status)).all())
    return {"organisations": db.scalar(select(func.count(Organisation.id))), "users": db.scalar(select(func.count(User.id))),
            "vehicles": db.scalar(select(func.count(Vehicle.id)).where(Vehicle.deleted_at.is_(None))),
            "documents": db.scalar(select(func.count(VehicleDocument.id)).where(VehicleDocument.deleted_at.is_(None))),
            "subscriptions_by_status": subs, "mrr_cents": int(mrr), "ai_last_30d": ai,
            "errors_last_30d": db.scalar(select(func.count(ErrorLog.id)).where(ErrorLog.created_at >= since))}


@router.get("/organisations")
def organisations(q: str | None = None, pilot: bool | None = None, admin: User = Depends(require_platform_admin),
                  db=Depends(get_db)):
    query = select(Organisation)
    if q:
        query = query.where(Organisation.name.ilike(f"%{q}%"))
    if pilot is not None:
        query = query.where(Organisation.is_pilot.is_(pilot))
    rows = db.scalars(query.order_by(Organisation.created_at.desc()).limit(500)).all()
    out = []
    for o in rows:
        sub = db.scalars(select(Subscription).where(Subscription.organisation_id == o.id)).first()
        out.append({"id": str(o.id), "name": o.name, "enterprise_number": o.enterprise_number, "city": o.city,
                    "created_at": iso(o.created_at), "is_pilot": o.is_pilot, "pilot_label": o.pilot_label,
                    "pilot_ends_at": iso(o.pilot_ends_at),
                    "members": db.scalar(select(func.count(OrganisationMember.id)).where(OrganisationMember.organisation_id == o.id)),
                    "vehicles": db.scalar(select(func.count(Vehicle.id)).where(Vehicle.organisation_id == o.id, Vehicle.deleted_at.is_(None))),
                    "documents": db.scalar(select(func.count(VehicleDocument.id)).where(VehicleDocument.organisation_id == o.id)),
                    "subscription": {"id": str(sub.id), "status": sub.status, "plan_code": sub.plan.code,
                                     "trial_ends_at": iso(sub.trial_ends_at), "current_period_end": iso(sub.current_period_end)} if sub else None})
    return out


class PilotPatch(BaseModel):
    is_pilot: bool
    pilot_label: str | None = Field(default=None, max_length=80)
    pilot_ends_at: datetime | None = None


@router.patch("/organisations/{org_id}/pilot")
def set_pilot(org_id: str, body: PilotPatch, admin: User = Depends(require_platform_admin), db=Depends(get_db)):
    """Make an organisation a pilot account (pilot plan, active until the end date, never billed) or end it
    (back to a normal Professional trial, so the garage can subscribe)."""
    from ..config import get_settings
    o = db.get(Organisation, org_id)
    sub = db.scalars(select(Subscription).where(Subscription.organisation_id == org_id)).first() if o else None
    if not o or not sub:
        raise HTTPException(404, "not_found")
    now = datetime.now(timezone.utc)
    if body.is_pilot:
        if o.stripe_customer_id and sub.status in ("active", "past_due") and sub.stripe_subscription_id:
            raise HTTPException(409, "has_paid_subscription")
        o.is_pilot = True
        o.pilot_label = body.pilot_label or o.pilot_label or o.name
        o.pilot_ends_at = body.pilot_ends_at or o.pilot_ends_at or now + timedelta(days=get_settings().pilot_duration_days)
        sub.plan_id = db.scalars(select(Plan).where(Plan.code == "pilot")).one().id
        sub.status, sub.current_period_end, sub.trial_ends_at, sub.grace_until = "active", o.pilot_ends_at, None, None
    else:
        o.is_pilot, o.pilot_ends_at = False, None
        sub.plan_id = db.scalars(select(Plan).where(Plan.code == "professional")).one().id
        sub.status, sub.current_period_end = "trialing", None
        sub.trial_ends_at = now + timedelta(days=get_settings().trial_days)
    audit(db, o.id, admin.id, "admin.pilot_updated", "organisation", o.id, details=body.model_dump(mode="json"))
    db.commit()
    return {"ok": True, "is_pilot": o.is_pilot, "pilot_ends_at": iso(o.pilot_ends_at)}


@router.get("/pilot")
def pilot_overview(admin: User = Depends(require_platform_admin), db=Depends(get_db)):
    """Usage of every pilot account against its limits. Counts only - no document contents."""
    from ..deps import ai_calls_this_month, count_active_vehicles
    now = datetime.now(timezone.utc)
    week = now - timedelta(days=7)
    out = []
    for o in db.scalars(select(Organisation).where(Organisation.is_pilot.is_(True)).order_by(Organisation.created_at)):
        sub = db.scalars(select(Subscription).where(Subscription.organisation_id == o.id)).first()
        plan = sub.plan if sub else None
        out.append({
            "id": str(o.id), "name": o.name, "pilot_label": o.pilot_label, "created_at": iso(o.created_at),
            "pilot_ends_at": iso(o.pilot_ends_at),
            "days_left": (o.pilot_ends_at - now).days if o.pilot_ends_at else None,
            "members": db.scalar(select(func.count(OrganisationMember.id)).where(OrganisationMember.organisation_id == o.id)),
            "max_members": plan.max_members if plan else None,
            "active_vehicles": count_active_vehicles(db, o.id), "max_active_vehicles": plan.max_active_vehicles if plan else None,
            "ai_calls_this_month": ai_calls_this_month(db, o.id),
            "max_ai_per_month": plan.max_ai_analyses_per_month if plan else None,
            "documents_total": db.scalar(select(func.count(VehicleDocument.id)).where(VehicleDocument.organisation_id == o.id)),
            "documents_last_7d": db.scalar(select(func.count(VehicleDocument.id)).where(
                VehicleDocument.organisation_id == o.id, VehicleDocument.created_at >= week)),
            "failed_jobs_last_7d": db.scalar(select(func.count(AIAnalysis.id)).where(
                AIAnalysis.organisation_id == o.id, AIAnalysis.status == "failed", AIAnalysis.created_at >= week)),
            "errors_last_7d": db.scalar(select(func.count(ErrorLog.id)).where(
                ErrorLog.organisation_id == o.id, ErrorLog.created_at >= week)),
            "last_activity_at": iso(db.scalar(select(func.max(AuditLog.created_at)).where(AuditLog.organisation_id == o.id))),
            "subscription_status": sub.status if sub else None,
        })
    return out


@router.get("/health")
def admin_health(admin: User = Depends(require_platform_admin), db=Depends(get_db)):
    """Configuration and processing health (moved here from the public /api/health, AUD-33)."""
    from ..config import get_settings
    from ..monitoring import _state, oldest_queued_job_age_minutes
    from ..services.text_extraction import ocr_available
    s = get_settings()
    age = oldest_queued_job_age_minutes(db)
    return {"ai_configured": s.ai_enabled, "ai_model": s.anthropic_model, "ai_send_page_images": s.ai_send_page_images,
            "ai_redact_pii": s.ai_redact_pii, "ocr_available": ocr_available(), "stripe_configured": s.stripe_enabled,
            "storage": s.storage_backend, "processing_mode": s.processing_mode,
            "error_monitoring": _state["enabled"], "alert_emails_configured": bool(s.alert_emails.strip()),
            "rate_limit_store": "redis" if s.redis_url else "memory", "pilot_mode": s.pilot_mode,
            "queue": {"queued": db.scalar(select(func.count(AIAnalysis.id)).where(AIAnalysis.status == "queued")),
                      "running": db.scalar(select(func.count(AIAnalysis.id)).where(AIAnalysis.status == "running")),
                      "oldest_queued_minutes": round(age, 1) if age is not None else None},
            "environment": s.environment, "release": s.release or None}


@router.get("/users")
def users(q: str | None = None, admin: User = Depends(require_platform_admin), db=Depends(get_db)):
    query = select(User)
    if q:
        query = query.where(User.email.ilike(f"%{q}%"))
    rows = db.scalars(query.order_by(User.created_at.desc()).limit(500)).all()
    return [{"id": str(u.id), "email": u.email, "full_name": u.full_name, "email_verified": bool(u.email_verified_at),
             "is_platform_admin": u.is_platform_admin, "is_active": u.is_active, "created_at": iso(u.created_at),
             "last_login_at": iso(u.last_login_at),
             "organisations": db.scalar(select(func.count(OrganisationMember.id)).where(OrganisationMember.user_id == u.id))}
            for u in rows]


class UserPatch(BaseModel):
    is_active: bool | None = None


@router.patch("/users/{user_id}")
def patch_user(user_id: str, body: UserPatch, admin: User = Depends(require_platform_admin), db=Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "not_found")
    if body.is_active is not None:
        u.is_active = body.is_active
        u.token_version += 1
    audit(db, None, admin.id, "admin.user_updated", "user", u.id, details=body.model_dump(exclude_unset=True))
    db.commit()
    return {"ok": True}


class SubPatch(BaseModel):
    plan_code: str | None = None
    status: str | None = Field(default=None, pattern="^(trialing|active|past_due|canceled|unpaid|incomplete)$")
    trial_ends_at: datetime | None = None


@router.patch("/subscriptions/{sub_id}")
def patch_subscription(sub_id: str, body: SubPatch, admin: User = Depends(require_platform_admin), db=Depends(get_db)):
    sub = db.get(Subscription, sub_id)
    if not sub:
        raise HTTPException(404, "not_found")
    if body.plan_code:
        plan = db.scalars(select(Plan).where(Plan.code == body.plan_code)).first()
        if not plan:
            raise HTTPException(404, "plan_not_found")
        sub.plan_id = plan.id
    if body.status:
        sub.status = body.status
    if body.trial_ends_at:
        sub.trial_ends_at = body.trial_ends_at
    audit(db, sub.organisation_id, admin.id, "admin.subscription_updated", "subscription", sub.id,
          details=body.model_dump(exclude_unset=True, mode="json"))
    db.commit()
    return {"ok": True}


@router.get("/usage")
def usage_stats(days: int = 30, admin: User = Depends(require_platform_admin), db=Depends(get_db)):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    by_metric = dict(db.execute(select(UsageRecord.metric, func.sum(UsageRecord.quantity)).where(UsageRecord.created_at >= since)
                                .group_by(UsageRecord.metric)).all())
    day = func.date_trunc("day", UsageRecord.created_at)
    daily = db.execute(select(day, UsageRecord.metric, func.sum(UsageRecord.quantity))
                       .where(UsageRecord.created_at >= since).group_by(day, UsageRecord.metric).order_by(day)).all()
    return {"by_metric": {k: int(v) for k, v in by_metric.items()},
            "daily": [{"day": d.date().isoformat(), "metric": m, "quantity": int(q)} for d, m, q in daily]}


@router.get("/ai")
def ai_stats(admin: User = Depends(require_platform_admin), db=Depends(get_db)):
    since = datetime.now(timezone.utc) - timedelta(days=30)
    rows = db.execute(select(AIAnalysis.kind, AIAnalysis.status, AIAnalysis.engine, func.count(),
                             func.coalesce(func.sum(AIAnalysis.input_tokens), 0), func.coalesce(func.sum(AIAnalysis.output_tokens), 0),
                             func.avg(func.extract("epoch", AIAnalysis.finished_at - AIAnalysis.started_at)))
                      .where(AIAnalysis.created_at >= since).group_by(AIAnalysis.kind, AIAnalysis.status, AIAnalysis.engine)).all()
    queue = db.scalar(select(func.count(AIAnalysis.id)).where(AIAnalysis.status.in_(["queued", "running"])))
    recent_failed = db.scalars(select(AIAnalysis).where(AIAnalysis.status == "failed").order_by(AIAnalysis.created_at.desc()).limit(20)).all()
    return {"queue": queue, "breakdown": [{"kind": k, "status": s, "engine": e, "count": c, "input_tokens": int(i),
                                           "output_tokens": int(o), "avg_seconds": round(float(a), 2) if a else None}
                                          for k, s, e, c, i, o, a in rows],
            "recent_failures": [{"id": str(a.id), "organisation_id": str(a.organisation_id), "kind": a.kind, "error": a.error,
                                 "created_at": iso(a.created_at)} for a in recent_failed]}


@router.get("/errors")
def errors(admin: User = Depends(require_platform_admin), db=Depends(get_db)):
    rows = db.scalars(select(ErrorLog).order_by(ErrorLog.created_at.desc()).limit(200)).all()
    return [{"id": str(e.id), "source": e.source, "message": e.message, "organisation_id": str(e.organisation_id) if e.organisation_id else None,
             "created_at": iso(e.created_at)} for e in rows]


@router.get("/activity")
def activity(admin: User = Depends(require_platform_admin), db=Depends(get_db)):
    """Platform-level activity: actions and entity types only (no document contents)."""
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(200)).all()
    return [{"id": str(a.id), "organisation_id": str(a.organisation_id) if a.organisation_id else None, "action": a.action,
             "entity_type": a.entity_type, "created_at": iso(a.created_at)} for a in rows]


# ----------------------------------------------------------------------------------------- plans
class PlanIn(BaseModel):
    code: str = Field(pattern="^[a-z0-9_]{2,40}$")
    name: str = Field(max_length=80)
    price_cents: int = Field(ge=0)
    currency: str = "EUR"
    stripe_price_id: str | None = None
    max_active_vehicles: int = Field(ge=0)
    max_members: int = Field(ge=1)
    max_ai_analyses_per_month: int = Field(ge=0)
    features: list[str]
    is_active: bool = True
    sort_order: int = 0


@router.get("/plans")
def list_plans(admin: User = Depends(require_platform_admin), db=Depends(get_db)):
    return [plan_out(p) for p in db.scalars(select(Plan).order_by(Plan.sort_order)).all()]


@router.post("/plans", status_code=201)
def create_plan(body: PlanIn, admin: User = Depends(require_platform_admin), db=Depends(get_db)):
    if db.scalars(select(Plan).where(Plan.code == body.code)).first():
        raise HTTPException(409, "plan_code_exists")
    p = Plan(**body.model_dump())
    db.add(p)
    db.flush()
    audit(db, None, admin.id, "admin.plan_created", "plan", p.id, details=body.model_dump())
    db.commit()
    return plan_out(p)


@router.put("/plans/{plan_id}")
def update_plan(plan_id: str, body: PlanIn, admin: User = Depends(require_platform_admin), db=Depends(get_db)):
    p = db.get(Plan, plan_id)
    if not p:
        raise HTTPException(404, "not_found")
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    audit(db, None, admin.id, "admin.plan_updated", "plan", p.id, details=body.model_dump())
    db.commit()
    return plan_out(p)


# ------------------------------------------------------------------------------- compliance rules
def rule_out(r: ComplianceRule) -> dict:
    return {"id": str(r.id), "code": r.code, "version": r.version, "is_current": r.is_current, "jurisdiction": r.jurisdiction,
            "category": r.category, "applies_to": r.applies_to, "title": r.title, "description": r.description,
            "check_type": r.check_type, "params": r.params, "severity": r.severity, "legal_source": r.legal_source,
            "source_url": r.source_url, "effective_date": iso(r.effective_date), "review_date": iso(r.review_date),
            "legal_review_status": r.legal_review_status, "is_active": r.is_active, "change_note": r.change_note,
            "created_at": iso(r.created_at)}


CHECK_TYPES = {"document_present", "document_recent", "carpass_mileage_not_above_current", "vehicle_fields_present",
               "organisation_fields_present", "contract_fields_present", "contract_warranty_min", "ad_consistency",
               "ad_price_total", "ad_mentions"}


class RuleIn(BaseModel):
    code: str = Field(pattern="^[A-Z0-9\\-]{3,80}$")
    category: str
    applies_to: str = Field(pattern="^(vehicle_file|advertisement|contract)$")
    title: dict
    description: dict
    check_type: str
    params: dict = {}
    severity: str = Field(pattern="^(critical|warning|info)$")
    legal_source: str = Field(min_length=5)
    source_url: str | None = None
    effective_date: date | None = None
    review_date: date | None = None
    legal_review_status: str = Field(default="pending_legal_review", pattern="^(pending_legal_review|reviewed)$")
    is_active: bool = True
    change_note: str = Field(min_length=3)


@router.get("/rules")
def list_rules(include_history: bool = False, admin: User = Depends(require_platform_admin), db=Depends(get_db)):
    q = select(ComplianceRule)
    if not include_history:
        q = q.where(ComplianceRule.is_current.is_(True))
    return [rule_out(r) for r in db.scalars(q.order_by(ComplianceRule.code, ComplianceRule.version.desc())).all()]


@router.post("/rules", status_code=201)
def upsert_rule(body: RuleIn, admin: User = Depends(require_platform_admin), db=Depends(get_db)):
    """Create a rule or a new version of an existing rule (previous version kept as history)."""
    if body.check_type not in CHECK_TYPES:
        raise HTTPException(422, "unknown_check_type")
    if not all(k in body.title for k in ("en", "nl", "fr")):
        raise HTTPException(422, "title_needs_en_nl_fr")
    current = db.scalars(select(ComplianceRule).where(ComplianceRule.code == body.code, ComplianceRule.is_current.is_(True))).first()
    version = 1
    if current:
        current.is_current = False
        version = current.version + 1
    r = ComplianceRule(**body.model_dump(), version=version, is_current=True, changed_by=admin.id)
    db.add(r)
    db.flush()
    audit(db, None, admin.id, "admin.rule_versioned", "compliance_rule", r.id, details={"code": r.code, "version": version,
                                                                                         "note": body.change_note})
    db.commit()
    return rule_out(r)


@router.get("/rules/{code}/history")
def rule_history(code: str, admin: User = Depends(require_platform_admin), db=Depends(get_db)):
    return [rule_out(r) for r in db.scalars(select(ComplianceRule).where(ComplianceRule.code == code)
                                            .order_by(ComplianceRule.version.desc())).all()]
