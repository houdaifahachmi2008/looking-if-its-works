"""Row Level Security policies + default subscription plans.

Revision ID: 0002
Revises: 0001
"""
import json
import uuid

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TENANT_TABLES = [
    "organisation_members", "invitations", "subscriptions", "usage_records", "vehicles", "vehicle_documents",
    "extracted_fields", "ai_analyses", "compliance_findings", "advertisements", "contracts", "notifications",
]
BYPASS = "current_setting('app.bypass_rls', true) = 'on'"
ORG = "current_setting('app.current_org', true)"

PLANS = [
    ("starter", "Starter", 4900, 15, 1, 300, ["document_scanning", "ai_extraction", "basic_crosscheck", "pdf_reports"], 1),
    ("professional", "Professional", 9900, 75, 5, 1500,
     ["document_scanning", "ai_extraction", "basic_crosscheck", "advanced_crosscheck", "ad_checker",
      "compliance_checklist", "pdf_reports", "contracts", "multiple_employees"], 2),
    ("premium", "Premium", 14900, 200, 15, 5000,
     ["document_scanning", "ai_extraction", "basic_crosscheck", "advanced_crosscheck", "ad_checker",
      "compliance_checklist", "pdf_reports", "contracts", "multiple_employees", "advanced_reporting",
      "priority_processing"], 3),
]


def upgrade() -> None:
    for t in TENANT_TABLES:
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY")
        op.execute(f"""CREATE POLICY tenant_isolation ON {t}
            USING ({BYPASS} OR organisation_id::text = {ORG})
            WITH CHECK ({BYPASS} OR organisation_id::text = {ORG})""")
    op.execute("ALTER TABLE organisations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE organisations FORCE ROW LEVEL SECURITY")
    op.execute(f"""CREATE POLICY tenant_isolation ON organisations
        USING ({BYPASS} OR id::text = {ORG}) WITH CHECK ({BYPASS} OR id::text = {ORG})""")
    # Shared reference tables: tenants may read global rows (organisation_id NULL) and their own rows;
    # only trusted backend paths (bypass) may modify global rows.
    for t in ["contract_templates"]:
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY read_shared ON {t} FOR SELECT USING ({BYPASS} OR organisation_id IS NULL OR organisation_id::text = {ORG})")
        op.execute(f"CREATE POLICY write_own ON {t} FOR ALL USING ({BYPASS} OR organisation_id::text = {ORG}) WITH CHECK ({BYPASS} OR organisation_id::text = {ORG})")
    # audit_logs: append-only for tenants, readable for own org
    op.execute("ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE audit_logs FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY audit_read ON audit_logs FOR SELECT USING ({BYPASS} OR organisation_id::text = {ORG})")
    op.execute(f"CREATE POLICY audit_insert ON audit_logs FOR INSERT WITH CHECK ({BYPASS} OR organisation_id IS NULL OR organisation_id::text = {ORG})")
    op.execute(f"CREATE POLICY audit_delete ON audit_logs FOR DELETE USING ({BYPASS})")

    for code, name, price, vehicles, members, ai, features, order in PLANS:
        op.execute(
            "INSERT INTO plans (id, code, name, price_cents, currency, max_active_vehicles, max_members, "
            "max_ai_analyses_per_month, features, is_active, sort_order, created_at, updated_at) VALUES "
            f"('{uuid.uuid4()}', '{code}', '{name}', {price}, 'EUR', {vehicles}, {members}, {ai}, "
            f"'{json.dumps(features)}'::jsonb, true, {order}, now(), now())"
        )


def downgrade() -> None:
    for t in TENANT_TABLES + ["organisations"]:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {t}")
        op.execute(f"ALTER TABLE {t} DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS read_shared ON contract_templates")
    op.execute("DROP POLICY IF EXISTS write_own ON contract_templates")
    op.execute("ALTER TABLE contract_templates DISABLE ROW LEVEL SECURITY")
    for p in ["audit_read", "audit_insert", "audit_delete"]:
        op.execute(f"DROP POLICY IF EXISTS {p} ON audit_logs")
    op.execute("ALTER TABLE audit_logs DISABLE ROW LEVEL SECURITY")
    op.execute("DELETE FROM plans")
