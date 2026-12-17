"""Pilot preparation: server-side sessions, payment grace period, pilot accounts.

Revision ID: 0005
Revises: 0004
"""
import json
import uuid

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

PILOT_FEATURES = ["document_scanning", "ai_extraction", "basic_crosscheck", "advanced_crosscheck", "ad_checker",
                  "compliance_checklist", "pdf_reports", "contracts", "multiple_employees", "advanced_reporting"]


def upgrade() -> None:
    # One row per login. The JWT carries the row id ("sid"); logout revokes the row, so a copied token stops
    # working immediately (AUD-24). Not tenant data: no RLS, only reachable through the auth code path.
    op.create_table(
        "user_sessions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    # Payment grace period (AUD-27): write access continues until this moment after a failed payment.
    op.add_column("subscriptions", sa.Column("grace_until", sa.DateTime(timezone=True), nullable=True))
    # Pilot accounts
    op.add_column("organisations", sa.Column("is_pilot", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("organisations", sa.Column("pilot_label", sa.String(80), nullable=True))
    op.add_column("organisations", sa.Column("pilot_ends_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_organisations_is_pilot", "organisations", ["is_pilot"])
    # Pilot plan: not purchasable (is_active = false), assigned only by the platform / pilot sign-up codes.
    op.execute(
        "INSERT INTO plans (id, code, name, price_cents, currency, max_active_vehicles, max_members, "
        "max_ai_analyses_per_month, features, is_active, sort_order, created_at, updated_at) VALUES "
        f"('{uuid.uuid4()}', 'pilot', 'Pilot', 0, 'EUR', 50, 5, 400, '{json.dumps(PILOT_FEATURES)}'::jsonb, "
        "false, 99, now(), now()) ON CONFLICT (code) DO NOTHING")


def downgrade() -> None:
    op.execute("UPDATE subscriptions SET plan_id = (SELECT id FROM plans WHERE code = 'starter') "
               "WHERE plan_id = (SELECT id FROM plans WHERE code = 'pilot')")
    op.execute("DELETE FROM plans WHERE code = 'pilot'")
    op.drop_index("ix_organisations_is_pilot", table_name="organisations")
    op.drop_column("organisations", "pilot_ends_at")
    op.drop_column("organisations", "pilot_label")
    op.drop_column("organisations", "is_pilot")
    op.drop_column("subscriptions", "grace_until")
    op.drop_table("user_sessions")
