"""audit runs record budget stops (Phase 3, A18)

Revision ID: d5f2b8c1e463
Revises: c4e1a7b9d352
"""
import sqlalchemy as sa
from alembic import op

revision = "d5f2b8c1e463"
down_revision = "c4e1a7b9d352"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("assurance_audit_runs", sa.Column("status", sa.String(24), nullable=False, server_default="completed"))
    op.add_column("assurance_audit_runs", sa.Column("stop_reason", sa.Text(), nullable=True))
    op.add_column("assurance_audit_runs", sa.Column("items_planned", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("assurance_audit_runs", sa.Column("items_completed", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("assurance_audit_runs", sa.Column("budget_remaining_usd", sa.Float(), nullable=True))


def downgrade() -> None:
    for col in ("budget_remaining_usd", "items_completed", "items_planned", "stop_reason", "status"):
        op.drop_column("assurance_audit_runs", col)
