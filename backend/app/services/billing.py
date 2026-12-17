"""Stripe subscriptions. Subscription state in our DB is changed ONLY by verified webhooks
(and by platform admins). The frontend never decides entitlements."""
from datetime import datetime, timedelta, timezone

import stripe
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Organisation, Plan, StripeEvent, Subscription
from .events import audit, notify, record_error

STATUS_MAP = {"active": "active", "trialing": "trialing", "past_due": "past_due", "unpaid": "unpaid",
              "canceled": "canceled", "incomplete": "incomplete", "incomplete_expired": "canceled", "paused": "past_due"}


class BillingNotConfigured(Exception):
    pass


def _stripe():
    s = get_settings()
    if not s.stripe_secret_key:
        raise BillingNotConfigured("stripe_not_configured")
    stripe.api_key = s.stripe_secret_key
    return stripe


def start_trial(db: Session, org: Organisation, plan_code: str = "professional") -> Subscription:
    plan = db.scalars(select(Plan).where(Plan.code == plan_code)).first()
    sub = Subscription(organisation_id=org.id, plan_id=plan.id, status="trialing",
                       trial_ends_at=datetime.now(timezone.utc) + timedelta(days=get_settings().trial_days))
    db.add(sub)
    return sub


class UseBillingPortal(Exception):
    pass


def create_checkout(db: Session, org: Organisation, plan: Plan, user_email: str) -> str:
    sub = db.scalars(select(Subscription).where(Subscription.organisation_id == org.id)).first()
    if sub and sub.stripe_subscription_id and sub.status in ("active", "trialing", "past_due", "unpaid", "incomplete"):
        # A second Checkout would create a second Stripe subscription (double billing). Plan changes and
        # cancellations go through the Stripe customer portal, which updates the existing subscription (AUD-07).
        raise UseBillingPortal()
    st = _stripe()
    if not plan.stripe_price_id:
        raise BillingNotConfigured("plan_has_no_stripe_price")
    s = get_settings()
    if not org.stripe_customer_id:
        cust = st.Customer.create(name=org.legal_name or org.name, email=org.email or user_email,
                                  metadata={"organisation_id": str(org.id)})
        org.stripe_customer_id = cust.id
        db.commit()
    session = st.checkout.Session.create(
        mode="subscription", customer=org.stripe_customer_id,
        line_items=[{"price": plan.stripe_price_id, "quantity": 1}],
        success_url=f"{s.frontend_url}/subscription?checkout=success", cancel_url=f"{s.frontend_url}/subscription?checkout=cancel",
        client_reference_id=str(org.id), metadata={"organisation_id": str(org.id), "plan_code": plan.code},
        subscription_data={"metadata": {"organisation_id": str(org.id), "plan_code": plan.code}},
        automatic_tax={"enabled": False}, allow_promotion_codes=True)
    return session.url


def create_portal(org: Organisation) -> str:
    st = _stripe()
    if not org.stripe_customer_id:
        raise BillingNotConfigured("no_stripe_customer")
    return st.billing_portal.Session.create(customer=org.stripe_customer_id,
                                            return_url=f"{get_settings().frontend_url}/subscription").url


def verify_webhook(payload: bytes, sig_header: str):
    secret = get_settings().stripe_webhook_secret
    if not secret:
        raise BillingNotConfigured("stripe_webhook_secret_missing")
    return stripe.Webhook.construct_event(payload, sig_header, secret)  # raises on bad signature


def _get(obj, key, default=None):
    try:
        return obj[key]
    except (KeyError, TypeError):
        return default


def handle_event(db: Session, event) -> str:
    """Process a verified Stripe event idempotently. Returns a short outcome string.

    The event id is inserted FIRST inside the same transaction: a concurrent delivery of the same event
    blocks on the primary key and then fails with IntegrityError, so an event is applied at most once."""
    if db.get(StripeEvent, event["id"]):
        return "duplicate"
    etype = event["type"]
    db.add(StripeEvent(id=event["id"], type=etype))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return "duplicate"
    obj = event["data"]["object"]
    outcome = "ignored"
    if etype in ("customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted"):
        outcome = _sync_subscription(db, obj, deleted=etype.endswith("deleted"), created=_get(event, "created"))
    elif etype == "checkout.session.completed":
        org_id = _get(_get(obj, "metadata", {}), "organisation_id") or _get(obj, "client_reference_id")
        org = db.get(Organisation, org_id) if org_id else None
        if org and _get(obj, "customer") and not org.stripe_customer_id:
            org.stripe_customer_id = _get(obj, "customer")
        outcome = "checkout_recorded" if org else "unknown_org"
    elif etype == "invoice.payment_failed":
        sub = _sub_by_customer(db, _get(obj, "customer"))
        if sub:
            sub.status = "past_due"
            notify(db, sub.organisation_id, "payment_failed", {}, "/subscription")
            audit(db, sub.organisation_id, None, "billing.payment_failed", "subscription", sub.id)
            outcome = "past_due"
    elif etype == "invoice.paid":
        sub = _sub_by_customer(db, _get(obj, "customer"))
        if sub and sub.status in ("past_due", "unpaid", "incomplete"):
            sub.status = "active"
            outcome = "reactivated"
    db.commit()
    return outcome


def _sub_by_customer(db: Session, customer_id) -> Subscription | None:
    if not customer_id:
        return None
    org = db.scalars(select(Organisation).where(Organisation.stripe_customer_id == customer_id)).first()
    return db.scalars(select(Subscription).where(Subscription.organisation_id == org.id)).first() if org else None


def _sync_subscription(db: Session, obj, deleted: bool, created: int | None = None) -> str:
    org_id = _get(_get(obj, "metadata", {}), "organisation_id")
    org = db.get(Organisation, org_id) if org_id else None
    if not org:
        org = db.scalars(select(Organisation).where(Organisation.stripe_customer_id == _get(obj, "customer"))).first()
    if not org:
        return "unknown_org"
    price_id = None
    items = _get(_get(obj, "items", {}), "data", []) or []
    if items:
        price_id = _get(_get(items[0], "price", {}), "id")
    plan = db.scalars(select(Plan).where(Plan.stripe_price_id == price_id)).first() if price_id else None
    if not plan and not price_id:
        # metadata.plan_code is written at checkout and is NOT updated by plan changes made in the Billing
        # Portal, so it is only trusted when the event carries no price at all.
        code = _get(_get(obj, "metadata", {}), "plan_code")
        plan = db.scalars(select(Plan).where(Plan.code == code)).first() if code else None
    elif not plan:
        # Unknown price (not configured in the admin panel): keep the current plan, make it visible.
        record_error("billing", f"Stripe price {price_id} is not mapped to a plan", org.id,
                     {"subscription": _get(obj, "id")})
    sub = db.scalars(select(Subscription).where(Subscription.organisation_id == org.id)).first()
    if not sub:
        if not plan:
            return "unknown_plan"
        sub = Subscription(organisation_id=org.id, plan_id=plan.id, status="incomplete")
        db.add(sub)
    if created and sub.stripe_event_created and int(created) < sub.stripe_event_created \
            and sub.stripe_subscription_id == _get(obj, "id"):
        return "stale_event_ignored"  # an older event delivered after a newer one (AUD-08)
    if created:
        sub.stripe_event_created = int(created)
    if plan:
        sub.plan_id = plan.id
    sub.stripe_subscription_id = _get(obj, "id")
    sub.status = "canceled" if deleted else STATUS_MAP.get(_get(obj, "status"), "incomplete")
    sub.cancel_at_period_end = bool(_get(obj, "cancel_at_period_end", False))
    period_end = _get(obj, "current_period_end") or (_get(items[0], "current_period_end") if items else None)
    if period_end:
        sub.current_period_end = datetime.fromtimestamp(int(period_end), tz=timezone.utc)
    sub.trial_ends_at = None if sub.status != "trialing" else sub.trial_ends_at
    audit(db, org.id, None, "billing.subscription_synced", "subscription", sub.id, details={"status": sub.status})
    return f"subscription_{sub.status}"
