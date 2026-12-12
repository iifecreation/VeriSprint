"""pull_request_snapshots: record changed file paths (A02)

Revision ID: a8b3d6f09c21
Revises: e4a1c8d35f70
"""
import sqlalchemy as sa
from alembic import op

revision = "a8b3d6f09c21"
down_revision = "e4a1c8d35f70"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("pull_request_snapshots", sa.Column("touched_file_paths", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("pull_request_snapshots", "touched_file_paths")
