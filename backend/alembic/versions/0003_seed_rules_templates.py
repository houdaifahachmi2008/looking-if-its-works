"""Seed Belgian compliance rules and draft contract templates.

Revision ID: 0003
Revises: 0002
"""
import uuid
from datetime import date

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.compliance_seed import RULES
    from app.contract_templates_seed import TEMPLATES
    rules = sa.table("compliance_rules", *[sa.column(c) for c in (
        "id", "code", "version", "is_current", "jurisdiction", "category", "applies_to", "check_type", "severity",
        "legal_source", "source_url", "effective_date", "review_date", "legal_review_status", "is_active",
        "created_at", "updated_at", "change_note")], sa.column("title", JSONB), sa.column("description", JSONB),
        sa.column("params", JSONB))
    now = sa.func.now()
    op.bulk_insert(rules, [{
        "id": uuid.uuid4(), "code": r["code"], "version": 1, "is_current": True, "jurisdiction": "BE",
        "category": r["category"], "applies_to": r["applies_to"], "check_type": r["check_type"], "severity": r["severity"],
        "legal_source": r["legal_source"], "source_url": r.get("source_url"), "effective_date": r.get("effective_date"),
        "review_date": date(2027, 6, 30), "legal_review_status": "pending_legal_review", "is_active": r.get("is_active", True),
        "title": r["title"], "description": r["description"], "params": r["params"],
        "created_at": date.today(), "updated_at": date.today(), "change_note": "Initial MVP rule set",
    } for r in RULES])
    tpl = sa.table("contract_templates", sa.column("id"), sa.column("name"), sa.column("language"), sa.column("version"),
                   sa.column("body"), sa.column("legal_review_status"), sa.column("is_active"), sa.column("created_at"),
                   sa.column("updated_at"))
    op.bulk_insert(tpl, [{"id": uuid.uuid4(), "name": t["name"], "language": t["language"], "version": 1, "body": t["body"],
                          "legal_review_status": "pending_legal_review", "is_active": True,
                          "created_at": date.today(), "updated_at": date.today()} for t in TEMPLATES])


def downgrade() -> None:
    op.execute("DELETE FROM compliance_rules")
    op.execute("DELETE FROM contract_templates WHERE organisation_id IS NULL")
