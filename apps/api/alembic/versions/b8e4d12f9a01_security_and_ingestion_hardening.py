"""security and ingestion hardening: composite SSO identity, refresh tokens, webhook inbox, outbox, PR snapshots

Revision ID: b8e4d12f9a01
Revises: a7c2e49f1d36
Create Date: 2026-12-05 18:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b8e4d12f9a01"
down_revision: Union[str, None] = "a7c2e49f1d36"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Composite SSO identity: (sso_provider, sso_subject) instead of global unique sso_subject.
    op.drop_index(op.f("ix_users_sso_subject"), table_name="users")
    op.alter_column(
        "users",
        "sso_provider",
        existing_type=sa.String(length=64),
        type_=sa.String(length=512),
        existing_nullable=True,
    )
    op.create_index(op.f("ix_users_sso_subject"), "users", ["sso_subject"], unique=False)
    op.create_unique_constraint("uq_users_sso_provider_subject", "users", ["sso_provider", "sso_subject"])

    # 2. PR-analysis snapshots separated from real commits.
    op.create_table(
        "pull_request_snapshots",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("repo_id", sa.UUID(), nullable=False),
        sa.Column("pull_request_id", sa.UUID(), nullable=False),
        sa.Column("head_sha", sa.String(length=40), nullable=False),
        sa.Column("author_github_login", sa.String(length=255), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("raw_diff_object_key", sa.String(length=1024), nullable=False),
        sa.Column("linked_ticket_key", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ingested"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["repo_id"], ["repos.id"]),
        sa.ForeignKeyConstraint(["pull_request_id"], ["pull_requests.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("pull_request_id", "head_sha", name="uq_pr_snapshots_pr_head_sha"),
    )
    op.create_index(op.f("ix_pull_request_snapshots_repo_id"), "pull_request_snapshots", ["repo_id"], unique=False)
    op.create_index(
        op.f("ix_pull_request_snapshots_pull_request_id"),
        "pull_request_snapshots",
        ["pull_request_id"],
        unique=False,
    )
    op.create_index(op.f("ix_pull_request_snapshots_head_sha"), "pull_request_snapshots", ["head_sha"], unique=False)
    op.create_index(
        op.f("ix_pull_request_snapshots_linked_ticket_key"),
        "pull_request_snapshots",
        ["linked_ticket_key"],
        unique=False,
    )

    op.alter_column("evidence_items", "commit_id", existing_type=sa.UUID(), nullable=True)
    op.add_column("evidence_items", sa.Column("pull_request_snapshot_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        "fk_evidence_items_pull_request_snapshot_id",
        "evidence_items",
        "pull_request_snapshots",
        ["pull_request_snapshot_id"],
        ["id"],
    )
    op.create_index(
        op.f("ix_evidence_items_pull_request_snapshot_id"),
        "evidence_items",
        ["pull_request_snapshot_id"],
        unique=False,
    )

    # 3. Single-use refresh tokens with family reuse detection.
    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("jti", sa.String(length=64), nullable=False),
        sa.Column("family_id", sa.UUID(), nullable=False),
        sa.Column("subject_type", sa.String(length=16), nullable=False),
        sa.Column("subject_id", sa.UUID(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replaced_by_jti", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_refresh_tokens_jti"), "refresh_tokens", ["jti"], unique=True)
    op.create_index(op.f("ix_refresh_tokens_family_id"), "refresh_tokens", ["family_id"], unique=False)
    op.create_index(op.f("ix_refresh_tokens_subject_type"), "refresh_tokens", ["subject_type"], unique=False)
    op.create_index(op.f("ix_refresh_tokens_subject_id"), "refresh_tokens", ["subject_id"], unique=False)

    # 4. Idempotent webhook inbox.
    op.create_table(
        "webhook_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("event_id", sa.String(length=255), nullable=False),
        sa.Column("event_type", sa.String(length=128), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="received"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", "event_id", name="uq_webhook_events_provider_event_id"),
    )
    op.create_index(op.f("ix_webhook_events_provider"), "webhook_events", ["provider"], unique=False)
    op.create_index(op.f("ix_webhook_events_status"), "webhook_events", ["status"], unique=False)

    # 5. Transactional outbox for arq jobs.
    op.create_table(
        "outbox_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("job_name", sa.String(length=128), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_outbox_events_job_name"), "outbox_events", ["job_name"], unique=False)
    op.create_index(op.f("ix_outbox_events_status"), "outbox_events", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_outbox_events_status"), table_name="outbox_events")
    op.drop_index(op.f("ix_outbox_events_job_name"), table_name="outbox_events")
    op.drop_table("outbox_events")

    op.drop_index(op.f("ix_webhook_events_status"), table_name="webhook_events")
    op.drop_index(op.f("ix_webhook_events_provider"), table_name="webhook_events")
    op.drop_table("webhook_events")

    op.drop_index(op.f("ix_refresh_tokens_subject_id"), table_name="refresh_tokens")
    op.drop_index(op.f("ix_refresh_tokens_subject_type"), table_name="refresh_tokens")
    op.drop_index(op.f("ix_refresh_tokens_family_id"), table_name="refresh_tokens")
    op.drop_index(op.f("ix_refresh_tokens_jti"), table_name="refresh_tokens")
    op.drop_table("refresh_tokens")

    op.drop_index(op.f("ix_evidence_items_pull_request_snapshot_id"), table_name="evidence_items")
    op.drop_constraint("fk_evidence_items_pull_request_snapshot_id", "evidence_items", type_="foreignkey")
    op.drop_column("evidence_items", "pull_request_snapshot_id")
    op.alter_column("evidence_items", "commit_id", existing_type=sa.UUID(), nullable=False)

    op.drop_index(op.f("ix_pull_request_snapshots_linked_ticket_key"), table_name="pull_request_snapshots")
    op.drop_index(op.f("ix_pull_request_snapshots_head_sha"), table_name="pull_request_snapshots")
    op.drop_index(op.f("ix_pull_request_snapshots_pull_request_id"), table_name="pull_request_snapshots")
    op.drop_index(op.f("ix_pull_request_snapshots_repo_id"), table_name="pull_request_snapshots")
    op.drop_table("pull_request_snapshots")

    op.drop_constraint("uq_users_sso_provider_subject", "users", type_="unique")
    op.drop_index(op.f("ix_users_sso_subject"), table_name="users")
    op.alter_column(
        "users",
        "sso_provider",
        existing_type=sa.String(length=512),
        type_=sa.String(length=64),
        existing_nullable=True,
    )
    op.create_index(op.f("ix_users_sso_subject"), "users", ["sso_subject"], unique=True)
