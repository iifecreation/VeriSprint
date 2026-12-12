"""Add OWNER, REVIEWER and VIEWER roles; backfill one owner per workspace (S4, S5)

Additive. Existing roles keep their meaning. Each workspace that has at least
one WORKSPACE_ADMIN gets exactly one OWNER: the GitHub App installer if they
are an admin there, otherwise the earliest-created admin. Nobody loses access:
OWNER holds every WORKSPACE_ADMIN permission.

Downgrade maps the new roles back to the closest older role that grants no
more than before: OWNER -> WORKSPACE_ADMIN, REVIEWER -> MANAGER,
VIEWER -> CLIENT (no internal access, the only older role that cannot write).
Postgres cannot drop enum values, so the labels stay in the type.

Revision ID: b3c8f1e6d924
Revises: a9d4e7c2b1f3
Create Date: 2026-12-10
"""
from alembic import op

revision = "b3c8f1e6d924"
down_revision = "a9d4e7c2b1f3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A new enum label can't be used inside the transaction that adds it.
    with op.get_context().autocommit_block():
        for label in ("OWNER", "REVIEWER", "VIEWER"):
            op.execute(f"ALTER TYPE userrole ADD VALUE IF NOT EXISTS '{label}'")

    op.execute(
        """
        WITH ranked AS (
            SELECT u.id,
                   ROW_NUMBER() OVER (
                       PARTITION BY u.workspace_id
                       ORDER BY (u.id = w.installed_by_user_id) DESC, u.created_at, u.id
                   ) AS rn
            FROM users u
            JOIN workspaces w ON w.id = u.workspace_id
            WHERE u.role = 'WORKSPACE_ADMIN'
              AND NOT EXISTS (
                  SELECT 1 FROM users o WHERE o.workspace_id = u.workspace_id AND o.role = 'OWNER'
              )
        )
        UPDATE users SET role = 'OWNER', token_version = token_version + 1
        WHERE id IN (SELECT id FROM ranked WHERE rn = 1)
        """
    )


def downgrade() -> None:
    op.execute("UPDATE users SET role = 'WORKSPACE_ADMIN', token_version = token_version + 1 WHERE role = 'OWNER'")
    op.execute("UPDATE users SET role = 'MANAGER', token_version = token_version + 1 WHERE role = 'REVIEWER'")
    op.execute("UPDATE users SET role = 'CLIENT', token_version = token_version + 1 WHERE role = 'VIEWER'")
