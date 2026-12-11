"""Onboarding state (VS-01): use case, confirmed import budget, repo selection
and per-repo import progress.

Existing workspaces already imported history under the old behaviour (import
began as soon as the app was installed), so they are marked as having
confirmed their import budget, and repos that already have commits are
marked imported. New workspaces start unconfirmed: discovery still runs on
install, but no history is imported until an admin confirms the budget.

Timestamps are TIMESTAMPTZ like every other datetime column (app/db/base.py
maps Mapped[datetime] to it); a plain TIMESTAMP made asyncpg read naive
values as the server's local time.

Revision ID: a7c2e9f4b18d
Revises: e5a9c3d1f702
"""
import sqlalchemy as sa
from alembic import op

revision = "a7c2e9f4b18d"
down_revision = "e5a9c3d1f702"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("workspaces", sa.Column("use_case", sa.String(32), nullable=True))
    op.add_column("workspaces", sa.Column("import_confirmed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("repos", sa.Column("analysis_enabled", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("repos", sa.Column("import_status", sa.String(16), nullable=False, server_default="not_started"))
    op.add_column("repos", sa.Column("import_error", sa.String(255), nullable=True))
    op.add_column("repos", sa.Column("import_finished_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE workspaces SET import_confirmed_at = created_at")
    op.execute(
        "UPDATE repos SET import_status = 'done', import_finished_at = now() "
        "WHERE EXISTS (SELECT 1 FROM commits c WHERE c.repo_id = repos.id)"
    )


def downgrade() -> None:
    op.drop_column("repos", "import_finished_at")
    op.drop_column("repos", "import_error")
    op.drop_column("repos", "import_status")
    op.drop_column("repos", "analysis_enabled")
    op.drop_column("workspaces", "import_confirmed_at")
    op.drop_column("workspaces", "use_case")
