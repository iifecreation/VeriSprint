"""billing: provider state ordering and payment grace period (Phase 6, A17)

Revision ID: b4d8f2a6c1e3
Revises: a1c5e9f3b7d2
"""
import sqlalchemy as sa
from alembic import op

revision = "b4d8f2a6c1e3"
down_revision = "a1c5e9f3b7d2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("subscriptions", sa.Column("provider_state_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("workspaces", sa.Column("billing_grace_ends_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("workspaces", "billing_grace_ends_at")
    op.drop_column("subscriptions", "provider_state_at")
