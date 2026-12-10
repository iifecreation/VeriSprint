"""contractor and agency milestone delivery verification fields

Revision ID: e2f7a9c31d44
Revises: c4d8f1a92e31
Create Date: 2026-12-10 16:48:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e2f7a9c31d44"
down_revision: str | Sequence[str] | None = "c4d8f1a92e31"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("assurance_projects", sa.Column("contractor_name", sa.String(255), nullable=True))
    op.add_column("assurance_projects", sa.Column("milestone_name", sa.String(255), nullable=True))
    op.add_column("assurance_projects", sa.Column("contract_value_usd", sa.Float(), nullable=True))
    op.add_column("assurance_projects", sa.Column("milestone_amount_usd", sa.Float(), nullable=True))
    op.add_column(
        "assurance_projects",
        sa.Column("approval_status", sa.String(32), nullable=False, server_default="pending_review"),
    )
    op.add_column("assurance_projects", sa.Column("approval_notes", sa.Text(), nullable=True))
    op.add_column("assurance_projects", sa.Column("approved_by_email", sa.String(255), nullable=True))
    op.add_column("assurance_projects", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("assurance_projects", "approved_at")
    op.drop_column("assurance_projects", "approved_by_email")
    op.drop_column("assurance_projects", "approval_notes")
    op.drop_column("assurance_projects", "approval_status")
    op.drop_column("assurance_projects", "milestone_amount_usd")
    op.drop_column("assurance_projects", "contract_value_usd")
    op.drop_column("assurance_projects", "milestone_name")
    op.drop_column("assurance_projects", "contractor_name")
