"""SQLAlchemy models. Every tenant-owned table carries organisation_id (RLS enforced)."""
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (JSON, BigInteger, Boolean, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text,
                        UniqueConstraint, false, func)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

JSONType = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def uid() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def org_fk(nullable: bool = False) -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), ForeignKey("organisations.id", ondelete="CASCADE"),
                         nullable=nullable, index=True)


class Timestamps:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow,
                                                 server_default=func.now())


# ---------------------------------------------------------------- platform / billing
class Plan(Timestamps, Base):
    __tablename__ = "plans"
    id: Mapped[uuid.UUID] = uid()
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    price_cents: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    stripe_price_id: Mapped[str | None] = mapped_column(String(120))
    max_active_vehicles: Mapped[int] = mapped_column(Integer)
    max_members: Mapped[int] = mapped_column(Integer)
    max_ai_analyses_per_month: Mapped[int] = mapped_column(Integer, default=1000)
    features: Mapped[list] = mapped_column(JSONType, default=list)  # feature codes
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class Organisation(Timestamps, Base):
    __tablename__ = "organisations"
    id: Mapped[uuid.UUID] = uid()
    name: Mapped[str] = mapped_column(String(200))
    legal_name: Mapped[str | None] = mapped_column(String(200))
    enterprise_number: Mapped[str | None] = mapped_column(String(32))  # KBO/BCE number
    vat_number: Mapped[str | None] = mapped_column(String(32))
    address_line: Mapped[str | None] = mapped_column(String(255))
    postal_code: Mapped[str | None] = mapped_column(String(16))
    city: Mapped[str | None] = mapped_column(String(120))
    country: Mapped[str] = mapped_column(String(2), default="BE")
    phone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(255))
    default_language: Mapped[str] = mapped_column(String(2), default="nl")
    stripe_customer_id: Mapped[str | None] = mapped_column(String(120), unique=True)
    # Pilot accounts (controlled pilot with selected dealerships)
    is_pilot: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), index=True)
    pilot_label: Mapped[str | None] = mapped_column(String(80))  # which pilot dealership / sign-up code
    pilot_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class User(Timestamps, Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = uid()
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(200), default="")
    language: Mapped[str] = mapped_column(String(2), default="nl")
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_platform_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0)  # bump to revoke all sessions
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UserSession(Base):
    """Server-side record of a login. The JWT's "sid" claim points here; logout revokes it."""
    __tablename__ = "user_sessions"
    id: Mapped[uuid.UUID] = uid()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OrganisationMember(Timestamps, Base):
    __tablename__ = "organisation_members"
    __table_args__ = (UniqueConstraint("organisation_id", "user_id"),)
    id: Mapped[uuid.UUID] = uid()
    organisation_id: Mapped[uuid.UUID] = org_fk()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
                                               index=True)
    role: Mapped[str] = mapped_column(String(20))  # owner | admin | employee
    user: Mapped[User] = relationship(lazy="joined")


class Invitation(Timestamps, Base):
    __tablename__ = "invitations"
    id: Mapped[uuid.UUID] = uid()
    organisation_id: Mapped[uuid.UUID] = org_fk()
    email: Mapped[str] = mapped_column(String(255), index=True)
    role: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[str] = mapped_column(String(128), unique=True)
    invited_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuthToken(Base):
    """Single-use tokens for email verification and password reset (only the hash is stored)."""
    __tablename__ = "auth_tokens"
    id: Mapped[uuid.UUID] = uid()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(30))  # verify_email | reset_password
    token_hash: Mapped[str] = mapped_column(String(128), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Subscription(Timestamps, Base):
    __tablename__ = "subscriptions"
    id: Mapped[uuid.UUID] = uid()
    organisation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organisations.id", ondelete="CASCADE"),
                                                       unique=True)
    plan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("plans.id"))
    status: Mapped[str] = mapped_column(String(30))  # trialing | active | past_due | canceled | unpaid | incomplete
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(120), unique=True)
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    trial_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False)
    stripe_event_created: Mapped[int | None] = mapped_column(BigInteger)  # ordering guard for webhooks
    grace_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # payment grace period end
    plan: Mapped[Plan] = relationship(lazy="joined")


class StripeEvent(Base):
    """Processed webhook event ids (idempotency)."""
    __tablename__ = "stripe_events"
    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    type: Mapped[str] = mapped_column(String(80))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class UsageRecord(Base):
    __tablename__ = "usage_records"
    __table_args__ = (Index("ix_usage_org_metric_time", "organisation_id", "metric", "created_at"),)
    id: Mapped[uuid.UUID] = uid()
    organisation_id: Mapped[uuid.UUID] = org_fk()
    metric: Mapped[str] = mapped_column(String(40))  # ai_analysis | document_upload | report | ad_check | contract
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    meta: Mapped[dict] = mapped_column(JSONType, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------------------------------------------------------------- vehicles & documents
class Vehicle(Timestamps, Base):
    __tablename__ = "vehicles"
    __table_args__ = (
        Index("uq_vehicle_org_vin", "organisation_id", "vin", unique=True, postgresql_where="vin IS NOT NULL AND deleted_at IS NULL"),
        Index("ix_vehicle_org_status", "organisation_id", "status"),
    )
    id: Mapped[uuid.UUID] = uid()
    organisation_id: Mapped[uuid.UUID] = org_fk()
    reference: Mapped[str] = mapped_column(String(30))  # human-readable file number, e.g. AC-2026-0001
    brand: Mapped[str | None] = mapped_column(String(80))
    model: Mapped[str | None] = mapped_column(String(120))
    version: Mapped[str | None] = mapped_column(String(160))
    registration_number: Mapped[str | None] = mapped_column(String(20), index=True)
    vin: Mapped[str | None] = mapped_column(String(17))
    first_registration_date: Mapped[date | None] = mapped_column(Date)
    manufacturing_year: Mapped[int | None] = mapped_column(Integer)
    mileage_km: Mapped[int | None] = mapped_column(Integer)
    fuel_type: Mapped[str | None] = mapped_column(String(30))
    transmission: Mapped[str | None] = mapped_column(String(30))
    engine_power_kw: Mapped[int | None] = mapped_column(Integer)
    purchase_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    sale_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    status: Mapped[str] = mapped_column(String(30), default="purchased")
    description: Mapped[str | None] = mapped_column(Text)
    confirmed_fields: Mapped[list] = mapped_column(JSONType, default=list)  # fields locked by a human
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sold_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))


class VehicleDocument(Timestamps, Base):
    __tablename__ = "vehicle_documents"
    __table_args__ = (Index("ix_doc_vehicle", "vehicle_id"), Index("ix_doc_org_sha", "organisation_id", "sha256"))
    id: Mapped[uuid.UUID] = uid()
    organisation_id: Mapped[uuid.UUID] = org_fk()
    vehicle_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("vehicles.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(20), default="document")  # document | photo | advertisement | contract
    original_filename: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(400), unique=True)
    mime_type: Mapped[str] = mapped_column(String(80))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    page_count: Mapped[int | None] = mapped_column(Integer)
    doc_type: Mapped[str | None] = mapped_column(String(40))  # car_pass | registration | inspection | ...
    doc_type_confidence: Mapped[float | None] = mapped_column(Numeric(4, 3))
    doc_type_source: Mapped[str | None] = mapped_column(String(20))  # ai | rules | user
    processing_status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|processing|done|failed|unreadable|skipped
    processing_error: Mapped[str | None] = mapped_column(Text)
    text_extraction_method: Mapped[str | None] = mapped_column(String(20))  # pdf_text | ocr | vision | none
    extracted_text: Mapped[str | None] = mapped_column(Text)
    text_quality: Mapped[float | None] = mapped_column(Numeric(4, 3))
    version: Mapped[int] = mapped_column(Integer, default=1)
    supersedes_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("vehicle_documents.id", ondelete="SET NULL"))
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExtractedField(Timestamps, Base):
    __tablename__ = "extracted_fields"
    __table_args__ = (Index("ix_field_vehicle_name", "vehicle_id", "field_name"),)
    id: Mapped[uuid.UUID] = uid()
    organisation_id: Mapped[uuid.UUID] = org_fk()
    vehicle_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("vehicles.id", ondelete="CASCADE"))
    document_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("vehicle_documents.id", ondelete="CASCADE"), index=True)
    analysis_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("ai_analyses.id", ondelete="SET NULL"))
    field_name: Mapped[str] = mapped_column(String(60))
    value: Mapped[str | None] = mapped_column(Text)            # raw extracted value
    normalized_value: Mapped[str | None] = mapped_column(Text)  # deterministic normalisation
    page_number: Mapped[int | None] = mapped_column(Integer)
    confidence: Mapped[float] = mapped_column(Numeric(4, 3))
    grounded: Mapped[bool] = mapped_column(Boolean, default=False)  # value literally found in source text
    source: Mapped[str] = mapped_column(String(20))  # ai | rules | user
    verification_status: Mapped[str] = mapped_column(String(20), default="unverified")  # unverified|confirmed|corrected|rejected
    corrected_value: Mapped[str | None] = mapped_column(Text)
    verified_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    superseded: Mapped[bool] = mapped_column(Boolean, default=False)


class AIAnalysis(Timestamps, Base):
    """One processing/analysis job. Doubles as the background job queue."""
    __tablename__ = "ai_analyses"
    __table_args__ = (Index("ix_analysis_status", "status", "priority", "created_at"),)
    id: Mapped[uuid.UUID] = uid()
    organisation_id: Mapped[uuid.UUID] = org_fk()
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("vehicles.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("vehicle_documents.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(30))  # document_extraction | cross_check | ad_check
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued|running|done|failed
    priority: Mapped[int] = mapped_column(Integer, default=5)  # lower runs first
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    engine: Mapped[str | None] = mapped_column(String(60))  # e.g. claude-opus-5-5 | rules-v1
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
    result: Mapped[dict] = mapped_column(JSONType, default=dict)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    requested_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))


class ComplianceRule(Timestamps, Base):
    """Versioned, configurable rule. Global (organisation_id NULL) rules are maintained by platform admins."""
    __tablename__ = "compliance_rules"
    __table_args__ = (UniqueConstraint("code", "version"),)
    id: Mapped[uuid.UUID] = uid()
    code: Mapped[str] = mapped_column(String(80), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    jurisdiction: Mapped[str] = mapped_column(String(10), default="BE")
    category: Mapped[str] = mapped_column(String(40))  # car_pass | warranty | inspection | contract | advert | pricing | business_info
    applies_to: Mapped[str] = mapped_column(String(20))  # vehicle_file | advertisement | contract
    title: Mapped[dict] = mapped_column(JSONType)        # {"en":..,"nl":..,"fr":..}
    description: Mapped[dict] = mapped_column(JSONType)
    check_type: Mapped[str] = mapped_column(String(60))  # deterministic evaluator key
    params: Mapped[dict] = mapped_column(JSONType, default=dict)
    severity: Mapped[str] = mapped_column(String(20), default="warning")
    legal_source: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(String(500))
    effective_date: Mapped[date | None] = mapped_column(Date)
    review_date: Mapped[date | None] = mapped_column(Date)
    legal_review_status: Mapped[str] = mapped_column(String(30), default="pending_legal_review")  # pending_legal_review|reviewed
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    changed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    change_note: Mapped[str | None] = mapped_column(Text)


class ComplianceFinding(Timestamps, Base):
    __tablename__ = "compliance_findings"
    __table_args__ = (Index("ix_finding_vehicle_open", "vehicle_id", "is_current"),)
    id: Mapped[uuid.UUID] = uid()
    organisation_id: Mapped[uuid.UUID] = org_fk()
    vehicle_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("vehicles.id", ondelete="CASCADE"))
    analysis_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("ai_analyses.id", ondelete="SET NULL"))
    advertisement_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("advertisements.id", ondelete="CASCADE"))
    rule_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("compliance_rules.id", ondelete="SET NULL"))
    category: Mapped[str] = mapped_column(String(20))  # crosscheck | compliance | advertisement
    code: Mapped[str] = mapped_column(String(80))
    severity: Mapped[str] = mapped_column(String(20))  # critical | warning | info | verified
    params: Mapped[dict] = mapped_column(JSONType, default=dict)
    source_document_ids: Mapped[list] = mapped_column(JSONType, default=list)
    conflicting_values: Mapped[list] = mapped_column(JSONType, default=list)
    origin: Mapped[str] = mapped_column(String(20), default="deterministic")  # deterministic | ai_suggestion
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    resolution_note: Mapped[str | None] = mapped_column(Text)


class Advertisement(Timestamps, Base):
    __tablename__ = "advertisements"
    id: Mapped[uuid.UUID] = uid()
    organisation_id: Mapped[uuid.UUID] = org_fk()
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("vehicles.id", ondelete="CASCADE"), index=True)
    language: Mapped[str] = mapped_column(String(2), default="nl")
    version: Mapped[int] = mapped_column(Integer, default=1)
    source_text: Mapped[str] = mapped_column(Text)
    stated_values: Mapped[dict] = mapped_column(JSONType, default=dict)  # values parsed/entered from the ad
    improved_text: Mapped[str | None] = mapped_column(Text)
    improved_by: Mapped[str | None] = mapped_column(String(40))  # template | claude-...
    issue_count: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))


class ContractTemplate(Timestamps, Base):
    __tablename__ = "contract_templates"
    id: Mapped[uuid.UUID] = uid()
    organisation_id: Mapped[uuid.UUID | None] = org_fk(nullable=True)  # NULL = platform template
    name: Mapped[str] = mapped_column(String(120))
    language: Mapped[str] = mapped_column(String(2))
    version: Mapped[int] = mapped_column(Integer, default=1)
    body: Mapped[str] = mapped_column(Text)  # text with {{placeholders}}
    legal_review_status: Mapped[str] = mapped_column(String(30), default="pending_legal_review")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Contract(Timestamps, Base):
    __tablename__ = "contracts"
    id: Mapped[uuid.UUID] = uid()
    organisation_id: Mapped[uuid.UUID] = org_fk()
    vehicle_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("vehicles.id", ondelete="CASCADE"), index=True)
    template_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("contract_templates.id", ondelete="SET NULL"))
    number: Mapped[str] = mapped_column(String(40))
    language: Mapped[str] = mapped_column(String(2))
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft | final | void
    data: Mapped[dict] = mapped_column(JSONType, default=dict)  # all editable populated fields
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_org_time", "organisation_id", "created_at"), Index("ix_audit_entity", "entity_type", "entity_id"))
    id: Mapped[uuid.UUID] = uid()
    organisation_id: Mapped[uuid.UUID | None] = org_fk(nullable=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(80))
    entity_type: Mapped[str | None] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)  # no FK: history survives
    details: Mapped[dict] = mapped_column(JSONType, default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notif_user_unread", "user_id", "read_at"),)
    id: Mapped[uuid.UUID] = uid()
    organisation_id: Mapped[uuid.UUID] = org_fk()
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))  # NULL = all members
    kind: Mapped[str] = mapped_column(String(40))
    params: Mapped[dict] = mapped_column(JSONType, default=dict)
    link: Mapped[str | None] = mapped_column(String(300))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErrorLog(Base):
    __tablename__ = "error_logs"
    id: Mapped[uuid.UUID] = uid()
    organisation_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)  # no FK
    source: Mapped[str] = mapped_column(String(40))  # api | worker | webhook
    message: Mapped[str] = mapped_column(Text)
    details: Mapped[dict] = mapped_column(JSONType, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


TENANT_TABLES = [
    "organisation_members", "invitations", "subscriptions", "usage_records", "vehicles", "vehicle_documents",
    "extracted_fields", "ai_analyses", "compliance_findings", "advertisements", "contracts", "notifications",
]
