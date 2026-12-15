"""add engine_version and verdict_details_json to requirement_verifications (ADR-0007)

Revision ID: f9c4d1e8b205
Revises: a8b3d6f09c21
Create Date: 2026-12-15
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "f9c4d1e8b205"
down_revision = "a8b3d6f09c21"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "requirement_verifications",
        sa.Column("engine_version", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "requirement_verifications",
        sa.Column("verdict_details_json", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("requirement_verifications", "verdict_details_json")
    op.drop_column("requirement_verifications", "engine_version")
