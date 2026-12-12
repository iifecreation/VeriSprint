"""finding history, alert and usage ledgers, PR check runs (Phase 5, A10, A11, A20)

Revision ID: a1c5e9f3b7d2
Revises: e7a3c9d1f058
"""
import sqlalchemy as sa
from alembic import op

revision = "a1c5e9f3b7d2"
down_revision = "e7a3c9d1f058"
branch_labels = None
depends_on = None


def _now(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def _opt(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=True)


def upgrade() -> None:
    op.create_table(
        "finding_history",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("assurance_projects.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("file_path", sa.String(512), nullable=True),
        sa.Column("state", sa.String(16), nullable=False, server_default="open"),
        _now("first_seen_at"), _now("last_seen_at"), _opt("resolved_at"),
        sa.Column("reopened_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_evidence_ref", sa.String(128), nullable=True),
        sa.Column("last_revision", sa.String(64), nullable=True),
        sa.UniqueConstraint("project_id", "fingerprint", name="uq_finding_history_project_fp"),
    )
    op.create_table(
        "assurance_alerts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("assurance_projects.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("dedupe_key", sa.String(160), nullable=False, unique=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False),
        sa.Column("revision", sa.String(64), nullable=True),
        sa.Column("delivered_via", sa.JSON(), nullable=True),
        _opt("delivered_at"), _now("created_at"),
    )
    op.create_table(
        "usage_ledger",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id"), nullable=False, index=True),
        sa.Column("idempotency_key", sa.String(200), nullable=False, unique=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("assurance_projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("revision", sa.String(64), nullable=True),
        sa.Column("units", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"),
        _now("created_at"),
    )
    op.create_table(
        "pr_check_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id"), nullable=False, index=True),
        sa.Column("repo_id", sa.Uuid(), sa.ForeignKey("repos.id"), nullable=False),
        sa.Column("pr_number", sa.Integer(), nullable=True),
        sa.Column("head_sha", sa.String(64), nullable=False),
        sa.Column("input_hash", sa.String(64), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("requires_human_approval", sa.Boolean(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("result_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="current"),
        sa.Column("superseded_by_sha", sa.String(64), nullable=True),
        sa.Column("stale_reason", sa.String(255), nullable=True),
        sa.Column("publish_status", sa.String(24), nullable=False, server_default="not_published"),
        sa.Column("publish_detail", sa.Text(), nullable=True),
        _now("created_at"),
    )
    op.create_index("ix_pr_check_runs_repo_pr", "pr_check_runs", ["repo_id", "pr_number"])


def downgrade() -> None:
    op.drop_index("ix_pr_check_runs_repo_pr", table_name="pr_check_runs")
    for t in ("pr_check_runs", "usage_ledger", "assurance_alerts", "finding_history"):
        op.drop_table(t)
