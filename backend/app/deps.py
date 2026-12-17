"""Request dependencies: authentication, organisation context, roles and plan enforcement.
All permission checks happen here, server side."""
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

import jwt
from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db, set_tenant
from .models import (AIAnalysis, Organisation, OrganisationMember, Plan, Subscription, UsageRecord, User, UserSession,
                     Vehicle)
from .security import decode_access_token

ROLE_RANK = {"employee": 1, "admin": 2, "owner": 3}
ACTIVE_SUB_STATUSES = {"active", "trialing"}


def _token_from_request(request: Request, authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:]
    return request.cookies.get(get_settings().session_cookie_name)


def get_current_user(request: Request, authorization: str | None = Header(default=None),
                     db: Session = Depends(get_db)) -> User:
    token = _token_from_request(request, authorization)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not_authenticated")
    # CSRF protection for cookie-authenticated, state-changing requests: require a custom header,
    # which browsers cannot send cross-origin without a CORS preflight we do not allow.
    if not authorization and request.method not in ("GET", "HEAD", "OPTIONS") \
            and request.headers.get("x-autocheck-client") != "web":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "csrf_header_missing")
    try:
        payload = decode_access_token(token)
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_token")
    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except (KeyError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_token")
    try:
        session_id = uuid.UUID(str(payload["sid"]))
    except (KeyError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_token")  # tokens without a server session
    set_tenant(db, None, bypass=True)  # user lookup is not tenant-scoped
    user = db.get(User, user_id)
    if not user or not user.is_active or user.token_version != payload.get("tv"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_token")
    # Server-side session: logout revokes it, so a copied token stops working immediately (AUD-24).
    sess = db.get(UserSession, session_id)
    if not sess or sess.user_id != user.id or sess.revoked_at or sess.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session_ended")
    request.state.session_id = session_id
    request.state.user = user
    request.state.token_org = payload.get("org")
    set_tenant(db, None, bypass=False)
    return user


@dataclass
class OrgContext:
    user: User
    org: Organisation
    member: OrganisationMember
    db: Session

    @property
    def org_id(self) -> uuid.UUID:
        return self.org.id

    @property
    def role(self) -> str:
        return self.member.role

    def has_role(self, minimum: str) -> bool:
        return ROLE_RANK[self.role] >= ROLE_RANK[minimum]


def get_org_context(request: Request, x_organisation_id: str | None = Header(default=None),
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> OrgContext:
    """Resolve the active organisation (header > token claim > first membership) and verify membership."""
    if get_settings().require_email_verification and not user.email_verified_at:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "email_not_verified")
    wanted = x_organisation_id or getattr(request.state, "token_org", None)
    set_tenant(db, None, bypass=True)
    q = select(OrganisationMember).where(OrganisationMember.user_id == user.id)
    if wanted:
        try:
            q = q.where(OrganisationMember.organisation_id == uuid.UUID(wanted))
        except ValueError:
            raise HTTPException(400, "invalid_organisation_id")
    member = db.scalars(q.order_by(OrganisationMember.created_at)).first()
    if not member:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "no_organisation_membership")
    org = db.get(Organisation, member.organisation_id)
    db.commit()
    set_tenant(db, org.id)  # from here on RLS restricts the session to this organisation
    request.state.org_id = org.id
    return OrgContext(user=user, org=org, member=member, db=db)


def require_role(minimum: str):
    def dep(ctx: OrgContext = Depends(get_org_context)) -> OrgContext:
        if not ctx.has_role(minimum):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "insufficient_role")
        return ctx
    return dep


def require_platform_admin(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    listed = user.email.lower() in [e.strip().lower() for e in get_settings().platform_admin_emails.split(",") if e.strip()]
    if not user.is_platform_admin or not user.email_verified_at or not listed:  # list removal revokes at once (AUD-42)
        raise HTTPException(status.HTTP_403_FORBIDDEN, "platform_admin_required")
    set_tenant(db, None, bypass=True)
    return user


# ------------------------------------------------------------------ subscription enforcement
def get_subscription(db: Session, org_id) -> Subscription | None:
    return db.scalars(select(Subscription).where(Subscription.organisation_id == org_id)).first()


def in_payment_grace(sub: Subscription | None) -> bool:
    """past_due within the grace period after a failed payment (AUD-27): Stripe keeps retrying the card and
    the garage keeps working; the UI shows a warning with the end date."""
    return bool(sub and sub.status == "past_due" and sub.grace_until
                and sub.grace_until > datetime.now(timezone.utc))


def subscription_is_usable(sub: Subscription | None) -> bool:
    if not sub:
        return False
    now = datetime.now(timezone.utc)
    if sub.status not in ACTIVE_SUB_STATUSES and not in_payment_grace(sub):
        return False
    if sub.status == "trialing" and sub.trial_ends_at and sub.trial_ends_at < now:
        return False
    # Pilot accounts end on their pilot end date (current_period_end), then become read-only.
    if sub.plan and sub.plan.code == "pilot" and sub.current_period_end and sub.current_period_end < now:
        return False
    return True


def subscription_summary(db: Session, org_id, sub: Subscription) -> dict:
    """What every page needs to show subscription state and warnings (grace period, over plan limit)."""
    active = count_active_vehicles(db, org_id)
    return {"status": sub.status, "plan_code": sub.plan.code, "plan_name": sub.plan.name, "features": sub.plan.features,
            "usable": subscription_is_usable(sub),
            "trial_ends_at": sub.trial_ends_at.isoformat() if sub.trial_ends_at else None,
            "in_payment_grace": in_payment_grace(sub),
            "grace_until": sub.grace_until.isoformat() if sub.grace_until else None,
            "active_vehicles": active, "max_active_vehicles": sub.plan.max_active_vehicles,
            # After a downgrade existing vehicles stay; only new ones are blocked until under the limit (AUD-28)
            "over_vehicle_limit_by": max(0, active - sub.plan.max_active_vehicles)}


def active_plan(ctx: OrgContext) -> Plan:
    sub = get_subscription(ctx.db, ctx.org_id)
    if not subscription_is_usable(sub):
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "subscription_inactive")
    return sub.plan


def require_feature(feature: str):
    def dep(ctx: OrgContext = Depends(get_org_context)) -> OrgContext:
        plan = active_plan(ctx)
        if feature not in (plan.features or []):
            raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, f"feature_not_in_plan:{feature}")
        return ctx
    return dep


def require_active_subscription(ctx: OrgContext = Depends(get_org_context)) -> OrgContext:
    active_plan(ctx)
    return ctx


def require_writable(ctx: OrgContext = Depends(get_org_context)) -> OrgContext:
    """Changes to vehicle files need a usable subscription. Reading, exporting (GDPR) and deleting data,
    team management and billing stay available when a subscription lapses (AUD-04)."""
    active_plan(ctx)
    return ctx


def count_active_vehicles(db: Session, org_id) -> int:
    return db.scalar(select(func.count(Vehicle.id)).where(
        Vehicle.organisation_id == org_id, Vehicle.deleted_at.is_(None), Vehicle.archived_at.is_(None),
        Vehicle.status != "sold")) or 0


def enforce_vehicle_limit(ctx: OrgContext) -> None:
    plan = active_plan(ctx)
    if count_active_vehicles(ctx.db, ctx.org_id) >= plan.max_active_vehicles:
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "vehicle_limit_reached")


def enforce_member_limit(ctx: OrgContext, pending_invites: int = 0) -> None:
    plan = active_plan(ctx)
    members = ctx.db.scalar(select(func.count(OrganisationMember.id)).where(
        OrganisationMember.organisation_id == ctx.org_id)) or 0
    if members + pending_invites >= plan.max_members:
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "member_limit_reached")


def ai_calls_this_month(db: Session, org_id) -> int:
    """Work that actually calls the AI provider: document extractions and AI ad rewrites. Rule-based
    cross-checks are not counted (AUD-35)."""
    start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    extractions = db.scalar(select(func.count(AIAnalysis.id)).where(
        AIAnalysis.organisation_id == org_id, AIAnalysis.kind == "document_extraction",
        AIAnalysis.created_at >= start,
        # queued jobs (engine not yet known) count; finished rule-engine extractions do not
        (AIAnalysis.engine.is_(None)) | (~AIAnalysis.engine.like("rules%")))) or 0
    rewrites = db.scalar(select(func.coalesce(func.sum(UsageRecord.quantity), 0)).where(
        UsageRecord.organisation_id == org_id, UsageRecord.metric == "ai_ad_rewrite",
        UsageRecord.created_at >= start)) or 0
    return int(extractions) + int(rewrites)


def ai_quota_left(ctx: OrgContext) -> int:
    return active_plan(ctx).max_ai_analyses_per_month - ai_calls_this_month(ctx.db, ctx.org_id)


def enforce_ai_quota(ctx: OrgContext) -> None:
    if ai_quota_left(ctx) <= 0:
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "ai_quota_reached")
