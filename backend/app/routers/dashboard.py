from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select

from ..deps import OrgContext, count_active_vehicles, get_org_context, get_subscription, subscription_is_usable
from ..models import AIAnalysis, AuditLog, ComplianceFinding, Notification, UsageRecord, Vehicle, VehicleDocument
from ..serializers import iso
from .organisation import _user_names, audit_out

router = APIRouter(prefix="/api", tags=["dashboard"])
REQUIRED_DOCS = ("car_pass", "registration", "inspection")


@router.get("/dashboard")
def dashboard(ctx: OrgContext = Depends(get_org_context)):
    db, org = ctx.db, ctx.org_id
    base = select(Vehicle).where(Vehicle.organisation_id == org, Vehicle.deleted_at.is_(None), Vehicle.archived_at.is_(None))
    vehicles = db.scalars(base).all()
    by_status: dict[str, int] = {}
    for v in vehicles:
        by_status[v.status] = by_status.get(v.status, 0) + 1
    vids = [v.id for v in vehicles]
    critical_vehicles = db.scalar(select(func.count(func.distinct(ComplianceFinding.vehicle_id))).where(
        ComplianceFinding.vehicle_id.in_(vids), ComplianceFinding.severity == "critical", ComplianceFinding.is_current.is_(True),
        ComplianceFinding.resolved_at.is_(None), ComplianceFinding.advertisement_id.is_(None))) if vids else 0
    present = db.execute(select(VehicleDocument.vehicle_id, VehicleDocument.doc_type).where(
        VehicleDocument.vehicle_id.in_(vids), VehicleDocument.deleted_at.is_(None),
        VehicleDocument.processing_status == "done")).all() if vids else []
    have: dict = {}
    for vid, dt in present:
        have.setdefault(vid, set()).add(dt)
    missing = {dt: sum(1 for v in vehicles if v.status != "sold" and dt not in have.get(v.id, set())) for dt in REQUIRED_DOCS}
    vehicles_missing = sum(1 for v in vehicles if v.status != "sold" and not set(REQUIRED_DOCS) <= have.get(v.id, set()))

    start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    months = []
    for i in range(5, -1, -1):
        m_start = (start - timedelta(days=31 * i)).replace(day=1)
        m_end = (m_start + timedelta(days=32)).replace(day=1)
        row = dict(db.execute(select(UsageRecord.metric, func.coalesce(func.sum(UsageRecord.quantity), 0)).where(
            UsageRecord.organisation_id == org, UsageRecord.created_at >= m_start, UsageRecord.created_at < m_end)
            .group_by(UsageRecord.metric)).all())
        months.append({"month": m_start.strftime("%Y-%m"), "ai_analyses": int(row.get("ai_analysis", 0)),
                       "documents": int(row.get("document_upload", 0)), "reports": int(row.get("report", 0))})
    recent = db.execute(select(AIAnalysis, Vehicle).join(Vehicle, Vehicle.id == AIAnalysis.vehicle_id)
                        .where(AIAnalysis.organisation_id == org, AIAnalysis.kind == "cross_check", AIAnalysis.status == "done")
                        .order_by(AIAnalysis.created_at.desc()).limit(6)).all()
    activity = db.scalars(select(AuditLog).where(AuditLog.organisation_id == org).order_by(AuditLog.created_at.desc()).limit(10)).all()
    queue = db.scalar(select(func.count(AIAnalysis.id)).where(AIAnalysis.organisation_id == org,
                                                              AIAnalysis.status.in_(["queued", "running"])))
    ai_month = db.scalar(select(func.count(AIAnalysis.id)).where(AIAnalysis.organisation_id == org, AIAnalysis.created_at >= start))
    sub = get_subscription(db, org)
    active = count_active_vehicles(db, org)
    names = _user_names(db, {a.user_id for a in activity if a.user_id})
    from ..db import set_tenant
    set_tenant(db, org)
    return {
        "totals": {"vehicles": len(vehicles), "active_vehicles": active,
                   "under_review": by_status.get("under_inspection", 0) + by_status.get("preparation", 0) + by_status.get("purchased", 0),
                   "ready_for_sale": by_status.get("ready_for_sale", 0) + by_status.get("published", 0),
                   "with_critical": critical_vehicles or 0, "missing_documents": vehicles_missing, "processing": queue},
        "by_status": by_status, "missing_by_type": missing, "monthly_usage": months,
        "recent_analyses": [{"id": str(a.id), "vehicle_id": str(v.id), "reference": v.reference,
                             "label": " ".join(x for x in [v.brand, v.model] if x), "counts": a.result.get("counts", {}),
                             "finished_at": iso(a.finished_at)} for a, v in recent],
        "recent_activity": [audit_out(a, names) for a in activity],
        "subscription": {"plan_code": sub.plan.code, "plan_name": sub.plan.name, "status": sub.status,
                         "usable": subscription_is_usable(sub), "trial_ends_at": iso(sub.trial_ends_at),
                         "current_period_end": iso(sub.current_period_end), "max_active_vehicles": sub.plan.max_active_vehicles,
                         "active_vehicles": active, "ai_analyses_this_month": ai_month,
                         "max_ai_analyses_per_month": sub.plan.max_ai_analyses_per_month} if sub else None,
    }


@router.get("/notifications")
def notifications(ctx: OrgContext = Depends(get_org_context)):
    from sqlalchemy import or_
    rows = ctx.db.scalars(select(Notification).where(Notification.organisation_id == ctx.org_id,
                                                     or_(Notification.user_id.is_(None), Notification.user_id == ctx.user.id))
                          .order_by(Notification.created_at.desc()).limit(30)).all()
    return [{"id": str(n.id), "kind": n.kind, "params": n.params, "link": n.link, "read": n.read_at is not None,
             "created_at": iso(n.created_at)} for n in rows]


@router.post("/notifications/read-all")
def read_all(ctx: OrgContext = Depends(get_org_context)):
    from sqlalchemy import or_, update
    ctx.db.execute(update(Notification).where(Notification.organisation_id == ctx.org_id, Notification.read_at.is_(None),
                                              or_(Notification.user_id.is_(None), Notification.user_id == ctx.user.id))
                   .values(read_at=datetime.now(timezone.utc)))
    ctx.db.commit()
    return {"ok": True}
