"""verification_shadow_results: engine v3 shadow-mode verdicts (ADR-0008)

Revision ID: b7e2c4d91a30
Revises: a1d7e3b9c640
Create Date: 2026-12-16

Rollback: `alembic downgrade a1d7e3b9c640` drops the table. Nothing else reads
it, so dropping it changes no customer-visible verdict.
"""
from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "b7e2c4d91a30"
down_revision = "a1d7e3b9c640"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "verification_shadow_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("requirement_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("project_requirements.id", ondelete="CASCADE"), nullable=False),
        sa.Column("primary_verification_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("requirement_verifications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("engine_version", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("confidence", sa.String(16), nullable=False),
        sa.Column("primary_engine_version", sa.String(32), nullable=False),
        sa.Column("primary_status", sa.String(32), nullable=False),
        sa.Column("snapshot_complete", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ai_cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("details_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "status in ('verified','partial','missing','contradicted','inconclusive','unverifiable','blocked')",
            name="ck_verification_shadow_results_status",
        ),
    )
    for col in ("workspace_id", "requirement_id", "primary_verification_id"):
        op.create_index(f"ix_verification_shadow_results_{col}", "verification_shadow_results", [col])


def downgrade() -> None:
    op.drop_table("verification_shadow_results")
