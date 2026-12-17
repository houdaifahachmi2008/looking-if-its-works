"""Pre-launch audit fixes: Stripe event ordering.

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Creation time (Stripe `event.created`) of the last subscription event applied, so that older events
    # delivered late (Stripe does not guarantee ordering) cannot overwrite newer state.
    op.add_column("subscriptions", sa.Column("stripe_event_created", sa.BigInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column("subscriptions", "stripe_event_created")
