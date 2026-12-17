"""runtime_jobs: isolated runtime runner jobs, confirmed test targets, artifacts and append-only events (ADR-0009)

Revision ID: c4e8a2f61d97
Revises: a1d7e3b9c640
Create Date: 2026-12-16
"""
from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "c4e8a2f61d97"
down_revision = "a1d7e3b9c640"
branch_labels = None
depends_on = None

_UUID = postgresql.UUID(as_uuid=True)
_TS = sa.DateTime(timezone=True)

STATES = ("queued", "dispatched", "running", "cancelling", "completed", "failed", "timed_out", "cancelled")


def _in(col: str, values: tuple[str, ...]) -> str:
    return f"{col} in ({', '.join(repr(v) for v in values)})"


def upgrade() -> None:
    op.create_table(
        "runtime_test_targets",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column("workspace_id", _UUID, sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("label", sa.String(120), nullable=False),
        sa.Column("base_url", sa.String(512), nullable=False),
        sa.Column("confirmed_by_user_id", _UUID, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("confirmed_at", _TS, server_default=sa.func.now(), nullable=False),
        sa.Column("revoked_at", _TS, nullable=True),
        sa.Column("revoked_by_user_id", _UUID, sa.ForeignKey("users.id"), nullable=True),
    )
    op.create_index("ix_runtime_test_targets_workspace_id", "runtime_test_targets", ["workspace_id"])

    op.create_table(
        "runtime_jobs",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column("workspace_id", _UUID, sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("repo_id", _UUID, sa.ForeignKey("repos.id"), nullable=False),
        sa.Column("project_id", _UUID, sa.ForeignKey("assurance_projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("requested_by_user_id", _UUID, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("commit_sha", sa.String(64), nullable=False),
        sa.Column("target_kind", sa.String(16), nullable=False),
        sa.Column("target_id", _UUID, sa.ForeignKey("runtime_test_targets.id"), nullable=True),
        sa.Column("target_url", sa.String(512), nullable=True),
        sa.Column("target_authorized", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("state", sa.String(16), nullable=False, server_default="queued"),
        sa.Column("spec_json", sa.JSON(), nullable=False),
        sa.Column("vcpus", sa.Integer(), nullable=False),
        sa.Column("memory_mb", sa.Integer(), nullable=False),
        sa.Column("disk_mb", sa.Integer(), nullable=False),
        sa.Column("wall_clock_seconds", sa.Integer(), nullable=False),
        sa.Column("egress_allowlist", sa.JSON(), nullable=False),
        sa.Column("secret_names", sa.JSON(), nullable=False),
        sa.Column("runner_job_ref", sa.String(128), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("cancel_requested_at", _TS, nullable=True),
        sa.Column("cancel_requested_by_user_id", _UUID, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("cleanup_status", sa.String(16), nullable=False, server_default="not_needed"),
        sa.Column("cleanup_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("artifact_hashes", sa.JSON(), nullable=False),
        sa.Column("test_results_json", sa.JSON(), nullable=False),
        sa.Column("observations_json", sa.JSON(), nullable=False),
        sa.Column("created_at", _TS, server_default=sa.func.now(), nullable=False),
        sa.Column("dispatched_at", _TS, nullable=True),
        sa.Column("started_at", _TS, nullable=True),
        sa.Column("deadline_at", _TS, nullable=True),
        sa.Column("finished_at", _TS, nullable=True),
        sa.Column("cleaned_up_at", _TS, nullable=True),
        sa.Column("updated_at", _TS, server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(_in("state", STATES), name="ck_runtime_jobs_state"),
        sa.CheckConstraint(_in("target_kind", ("tests", "http", "browser")), name="ck_runtime_jobs_target_kind"),
        sa.CheckConstraint(_in("cleanup_status", ("pending", "confirmed", "failed", "not_needed")),
                           name="ck_runtime_jobs_cleanup_status"),
        sa.CheckConstraint("vcpus > 0 and memory_mb > 0 and disk_mb > 0 and wall_clock_seconds > 0",
                           name="ck_runtime_jobs_limits_positive"),
        # An HTTP/browser job against an external URL must come from a confirmed target.
        sa.CheckConstraint("target_url is null or target_id is not null", name="ck_runtime_jobs_external_target"),
    )
    for col in ("workspace_id", "repo_id", "project_id", "state"):
        op.create_index(f"ix_runtime_jobs_{col}", "runtime_jobs", [col])

    op.create_table(
        "runtime_job_artifacts",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column("job_id", _UUID, sa.ForeignKey("runtime_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", _UUID, sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("name", sa.String(512), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("content_type", sa.String(128), nullable=False),
        sa.Column("storage_key", sa.String(512), nullable=False),
        sa.Column("created_at", _TS, server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("job_id", "sha256", name="uq_runtime_job_artifacts_job_sha"),
    )
    op.create_index("ix_runtime_job_artifacts_job_id", "runtime_job_artifacts", ["job_id"])
    op.create_index("ix_runtime_job_artifacts_workspace_id", "runtime_job_artifacts", ["workspace_id"])

    op.create_table(
        "runtime_job_events",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column("job_id", _UUID, sa.ForeignKey("runtime_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", _UUID, sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("actor", sa.String(64), nullable=False),
        sa.Column("event", sa.String(64), nullable=False),
        sa.Column("from_state", sa.String(16), nullable=True),
        sa.Column("to_state", sa.String(16), nullable=True),
        sa.Column("detail_json", sa.JSON(), nullable=False),
        sa.Column("created_at", _TS, server_default=sa.text("clock_timestamp()"), nullable=False),
    )
    op.create_index("ix_runtime_job_events_job_id", "runtime_job_events", ["job_id"])
    op.create_index("ix_runtime_job_events_workspace_id", "runtime_job_events", ["workspace_id"])
    # The execution audit log cannot be rewritten. DELETE stays possible so
    # workspace erasure (and the job's own cascade) still works.
    op.execute("""
        CREATE OR REPLACE FUNCTION runtime_job_events_append_only() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'runtime_job_events is append-only';
        END; $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER runtime_job_events_no_update BEFORE UPDATE ON runtime_job_events
        FOR EACH ROW EXECUTE FUNCTION runtime_job_events_append_only();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS runtime_job_events_no_update ON runtime_job_events")
    op.execute("DROP FUNCTION IF EXISTS runtime_job_events_append_only()")
    op.drop_table("runtime_job_events")
    op.drop_table("runtime_job_artifacts")
    op.drop_table("runtime_jobs")
    op.drop_table("runtime_test_targets")
