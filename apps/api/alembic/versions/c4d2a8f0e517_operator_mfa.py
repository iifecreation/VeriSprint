"""Operator MFA columns on admin_accounts (acceptance R07).

Additive and nullable: existing operators keep working in dev; in
production-like environments they must enroll (python -m app.cli enroll-mfa)
before their next sign-in.

Revision ID: c4d2a8f0e517
Revises: b3c8f1e6d924
"""
import sqlalchemy as sa
from alembic import op

revision = "c4d2a8f0e517"
down_revision = "b3c8f1e6d924"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("admin_accounts", sa.Column("mfa_secret", sa.String(255), nullable=True))
    op.add_column("admin_accounts", sa.Column("mfa_pending_secret", sa.String(255), nullable=True))
    op.add_column("admin_accounts", sa.Column("mfa_enabled_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("admin_accounts", sa.Column("mfa_last_step", sa.BigInteger(), nullable=True))
    op.add_column(
        "admin_accounts",
        sa.Column("mfa_recovery_hashes", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
    )


def downgrade() -> None:
    for col in ("mfa_recovery_hashes", "mfa_last_step", "mfa_enabled_at", "mfa_pending_secret", "mfa_secret"):
        op.drop_column("admin_accounts", col)
