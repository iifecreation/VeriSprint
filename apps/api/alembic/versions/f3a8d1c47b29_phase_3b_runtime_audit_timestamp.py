"""phase 3b runtime staging audit timestamp on assurance_projects

Revision ID: f3a8d1c47b29
Revises: e9b4c7a21f18
Create Date: 2026-12-10 15:20:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f3a8d1c47b29"
down_revision: str | Sequence[str] | None = "e9b4c7a21f18"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "assurance_projects",
        sa.Column("last_runtime_audited_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("assurance_projects", "last_runtime_audited_at")
