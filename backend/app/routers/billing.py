import stripe
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select

from ..config import get_settings
from ..db import get_db, set_tenant
from ..deps import (OrgContext, count_active_vehicles, get_org_context, get_subscription, require_role, subscription_is_usable,
                    subscription_summary)
from ..models import Plan
from ..serializers import iso
from ..services.billing import (BillingNotConfigured, UseBillingPortal, create_checkout, create_portal, handle_event,
                                verify_webhook)
from ..services.events import audit, record_error

router = APIRouter(prefix="/api/billing", tags=["billing"])


def plan_out(p: Plan) -> dict:
    return {"id": str(p.id), "code": p.code, "name": p.name, "price_cents": p.price_cents, "currency": p.currency,
            "max_active_vehicles": p.max_active_vehicles, "max_members": p.max_members,
            "max_ai_analyses_per_month": p.max_ai_analyses_per_month, "features": p.features, "is_active": p.is_active,
            "stripe_price_id": p.stripe_price_id, "sort_order": p.sort_order}


@router.get("/plans")
def plans(db=Depends(get_db)):
    rows = db.scalars(select(Plan).where(Plan.is_active.is_(True)).order_by(Plan.sort_order)).all()
    return [{k: v for k, v in plan_out(p).items() if k != "stripe_price_id"} for p in rows]


@router.get("/subscription")
def subscription(ctx: OrgContext = Depends(get_org_context)):
    sub = get_subscription(ctx.db, ctx.org_id)
    summary = subscription_summary(ctx.db, ctx.org_id, sub) if sub else {}
    return {"status": sub.status if sub else None, "usable": subscription_is_usable(sub),
            "in_payment_grace": summary.get("in_payment_grace", False), "grace_until": summary.get("grace_until"),
            "over_vehicle_limit_by": summary.get("over_vehicle_limit_by", 0),
            "is_pilot": ctx.org.is_pilot, "pilot_ends_at": iso(ctx.org.pilot_ends_at),
            "plan": plan_out(sub.plan) if sub else None, "trial_ends_at": iso(sub.trial_ends_at) if sub else None,
            "current_period_end": iso(sub.current_period_end) if sub else None,
            "cancel_at_period_end": sub.cancel_at_period_end if sub else False,
            "active_vehicles": count_active_vehicles(ctx.db, ctx.org_id), "stripe_configured": get_settings().stripe_enabled,
            "has_billing_account": bool(ctx.org.stripe_customer_id)}


class CheckoutIn(BaseModel):
    plan_code: str


@router.post("/checkout")
def checkout(body: CheckoutIn, ctx: OrgContext = Depends(require_role("owner"))):
    if ctx.org.is_pilot:
        raise HTTPException(409, "pilot_account_no_billing")  # pilot accounts are not billed during the pilot
    plan = ctx.db.scalars(select(Plan).where(Plan.code == body.plan_code, Plan.is_active.is_(True))).first()
    if not plan:
        raise HTTPException(404, "plan_not_found")
    try:
        url = create_checkout(ctx.db, ctx.org, plan, ctx.user.email)
    except UseBillingPortal:
        raise HTTPException(409, "use_billing_portal")
    except BillingNotConfigured as e:
        raise HTTPException(503, str(e))
    audit(ctx.db, ctx.org_id, ctx.user.id, "billing.checkout_started", "plan", plan.id)
    ctx.db.commit()
    return {"url": url}


@router.post("/portal")
def portal(ctx: OrgContext = Depends(require_role("owner"))):
    try:
        return {"url": create_portal(ctx.org)}
    except BillingNotConfigured as e:
        raise HTTPException(503, str(e))


@router.post("/webhook")
async def webhook(request: Request, db=Depends(get_db)):
    payload = await request.body()
    try:
        event = verify_webhook(payload, request.headers.get("stripe-signature", ""))
    except BillingNotConfigured:
        raise HTTPException(503, "stripe_webhook_secret_missing")
    except (stripe.SignatureVerificationError, ValueError):
        raise HTTPException(400, "invalid_signature")
    set_tenant(db, None, bypass=True)  # verified Stripe event: trusted system path
    try:
        outcome = handle_event(db, event)
    except Exception as e:
        record_error("webhook", f"stripe webhook failed: {e}", details={"event_id": event.get("id")})
        raise HTTPException(500, "webhook_processing_failed")
    return {"received": True, "outcome": outcome}
