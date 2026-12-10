"""phase 4 assurance audit run cost accounting table

Revision ID: a7c9e2b45d10
Revises: f3a8d1c47b29
Create Date: 2026-12-10 15:40:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a7c9e2b45d10"
down_revision: str | Sequence[str] | None = "f3a8d1c47b29"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "assurance_audit_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("assurance_projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspaces.id"),
            nullable=False,
        ),
        sa.Column(
            "repo_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repos.id"),
            nullable=False,
        ),
        sa.Column("run_type", sa.String(32), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("commits_scanned", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("diffs_scanned", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("bytes_scanned", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("probes_executed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("llm_input_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("llm_output_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_assurance_audit_runs_project_id", "assurance_audit_runs", ["project_id"])
    op.create_index("ix_assurance_audit_runs_workspace_id", "assurance_audit_runs", ["workspace_id"])


def downgrade() -> None:
    op.drop_index("ix_assurance_audit_runs_workspace_id", table_name="assurance_audit_runs")
    op.drop_index("ix_assurance_audit_runs_project_id", table_name="assurance_audit_runs")
    op.drop_table("assurance_audit_runs")
