"""verdict_reviews: append-only human review and adjudication of requirement verdicts (ADR-0007)

Revision ID: a1d7e3b9c640
Revises: f9c4d1e8b205
Create Date: 2026-12-16
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a1d7e3b9c640"
down_revision = "f9c4d1e8b205"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "verdict_reviews",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("verification_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("requirement_verifications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requirement_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("project_requirements.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reviewer_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("decision", sa.String(24), nullable=False),
        sa.Column("original_status", sa.String(32), nullable=False),
        sa.Column("final_status", sa.String(32), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("decision in ('confirm','override','request_recheck')", name="ck_verdict_reviews_decision"),
    )
    for col in ("workspace_id", "verification_id", "requirement_id", "reviewer_user_id"):
        op.create_index(f"ix_verdict_reviews_{col}", "verdict_reviews", [col])
    # Append-only: reject UPDATE and DELETE so review history cannot be rewritten.
    op.execute("""
        CREATE OR REPLACE FUNCTION verdict_reviews_append_only() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'verdict_reviews is append-only';
        END; $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER verdict_reviews_no_update BEFORE UPDATE ON verdict_reviews
        FOR EACH ROW EXECUTE FUNCTION verdict_reviews_append_only();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS verdict_reviews_no_update ON verdict_reviews")
    op.execute("DROP FUNCTION IF EXISTS verdict_reviews_append_only()")
    op.drop_table("verdict_reviews")
