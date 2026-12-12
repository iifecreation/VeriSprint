"""repos: history import progress (R06)

Revision ID: c7e2a9d4f1b8
Revises: b4d8f2a6c1e3
"""
import sqlalchemy as sa
from alembic import op

revision = "c7e2a9d4f1b8"
down_revision = "b4d8f2a6c1e3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("repos", sa.Column("import_total", sa.Integer(), nullable=True))
    op.add_column("repos", sa.Column("import_done", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("repos", "import_done")
    op.drop_column("repos", "import_total")
