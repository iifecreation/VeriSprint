"""store GitHub IDs as 64-bit integers

GitHub IDs grow past the 32-bit limit (2,147,483,647); inserting a larger one
failed the whole webhook job. Each ALTER rewrites its table under an exclusive
lock, so run it in a quiet period on a large database.

Revision ID: e4a1c8d35f70
Revises: c7e2a9d4f1b8
"""
import sqlalchemy as sa
from alembic import op

revision = "e4a1c8d35f70"
down_revision = "c7e2a9d4f1b8"
branch_labels = None
depends_on = None

COLUMNS = [
    ("users", "github_id", True),
    ("workspaces", "github_installation_id", False),
    ("repos", "github_repo_id", False),
    ("pull_request_reviews", "github_review_id", False),
    ("deployments", "github_deployment_id", False),
]


def upgrade() -> None:
    for table, column, nullable in COLUMNS:
        op.alter_column(table, column, existing_type=sa.Integer(), type_=sa.BigInteger(), existing_nullable=nullable)


def downgrade() -> None:
    # Fails, changing nothing, if an ID above the 32-bit limit is stored.
    for table, column, nullable in reversed(COLUMNS):
        op.alter_column(table, column, existing_type=sa.BigInteger(), type_=sa.Integer(), existing_nullable=nullable)
