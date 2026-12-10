"""phase 6 assurance snapshots for continuous regression diffs

Revision ID: c4d8f1a92e31
Revises: a7c9e2b45d10
Create Date: 2026-12-10 15:55:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c4d8f1a92e31"
down_revision: str | Sequence[str] | None = "a7c9e2b45d10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "assurance_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("assurance_projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "repo_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repos.id"),
            nullable=False,
        ),
        sa.Column("trigger", sa.String(32), nullable=False),
        sa.Column("readiness_status", sa.String(32), nullable=False),
        sa.Column("coverage_pct", sa.Float(), nullable=False, server_default="0"),
        sa.Column("verified_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("partial_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("missing_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("critical_findings", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("high_findings", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("medium_findings", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("requirement_statuses_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("finding_keys_json", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_assurance_snapshots_project_id", "assurance_snapshots", ["project_id"])
    op.create_index("ix_assurance_snapshots_repo_id", "assurance_snapshots", ["repo_id"])


def downgrade() -> None:
    op.drop_index("ix_assurance_snapshots_repo_id", table_name="assurance_snapshots")
    op.drop_index("ix_assurance_snapshots_project_id", table_name="assurance_snapshots")
    op.drop_table("assurance_snapshots")
