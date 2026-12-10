"""workspace_id on the 20 tenant tables that only reached their workspace
through a parent (migration plan M3).

Additive and reversible:
1. Nullable `workspace_id` (FK -> workspaces, indexed) on each table.
2. Batched backfill, parents before children, so every row resolves through
   one parent path to exactly one workspace.
3. A BEFORE INSERT OR UPDATE trigger per table fills `workspace_id` from the
   parent on every write path (ORM, raw SQL, workers), and rejects a write
   whose supplied `workspace_id` disagrees with its parent's: a row can never
   be filed under another tenant.

NOT NULL is a later step, after the backfill is verified on staging data.

Revision ID: d7e1f4b9a3c6
Revises: c4d2a8f0e517
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "d7e1f4b9a3c6"
down_revision = "c4d2a8f0e517"
branch_labels = None
depends_on = None

BATCH = 5000


def _parent(table: str, fk: str) -> str:
    return f"(SELECT p.workspace_id FROM {table} p WHERE p.id = {{row}}.{fk})"


# table -> SQL expression resolving the row's workspace from its parent(s).
# `{row}` is NEW inside the trigger and the table alias in the backfill.
# Order matters: children come after the tables they resolve through.
RESOLVERS: dict[str, str] = {
    "tickets": _parent("repos", "repo_id"),
    "sprints": _parent("repos", "repo_id"),
    "standup_updates": _parent("repos", "repo_id"),
    "chat_queries": _parent("repos", "repo_id"),
    "deployments": _parent("repos", "repo_id"),
    "report_documents": _parent("repos", "repo_id"),
    "pull_requests": _parent("repos", "repo_id"),
    "pull_request_snapshots": _parent("repos", "repo_id"),
    "commits": _parent("repos", "repo_id"),
    "code_line_fingerprints": _parent("repos", "repo_id"),
    "assurance_findings": _parent("assurance_projects", "project_id"),
    "assurance_snapshots": _parent("assurance_projects", "project_id"),
    "project_requirements": _parent("assurance_projects", "project_id"),
    "requirement_verifications": _parent("project_requirements", "requirement_id"),
    "confidence_scores": _parent("tickets", "ticket_id"),
    "ticket_status_changes": _parent("tickets", "ticket_id"),
    "pull_request_reviews": _parent("pull_requests", "pull_request_id"),
    "pulse_survey_responses": _parent("pulse_surveys", "survey_id"),
    "evidence_items": "COALESCE({c}, {s})".format(
        c=_parent("commits", "commit_id"), s=_parent("pull_request_snapshots", "pull_request_snapshot_id")
    ),
    "reconciliation_flags": "COALESCE({r}, {t}, {c})".format(
        r=_parent("repos", "repo_id"), t=_parent("tickets", "ticket_id"), c=_parent("commits", "commit_id")
    ),
}


# Existing append-only guards (migration c9f1a34b8e02) that would refuse the
# one-time backfill UPDATE.
APPEND_ONLY_GUARDS = {"evidence_items": "trg_evidence_items_append_only"}


def upgrade() -> None:
    bind = op.get_bind()
    for table in RESOLVERS:
        op.add_column(
            table,
            sa.Column("workspace_id", UUID(as_uuid=True), sa.ForeignKey("workspaces.id"), nullable=True),
        )
        op.create_index(f"ix_{table}_workspace_id", table, ["workspace_id"])

    for table, expr in RESOLVERS.items():
        resolve = expr.format(row="t")
        guard = APPEND_ONLY_GUARDS.get(table)
        if guard:
            # The backfill writes only the new derived column. ALTER TABLE holds
            # an ACCESS EXCLUSIVE lock until this migration commits, so nothing
            # else can modify evidence while the guard is off.
            op.execute(f"ALTER TABLE {table} DISABLE TRIGGER {guard}")
        while True:
            result = bind.execute(
                sa.text(
                    f"""
                    UPDATE {table} AS t SET workspace_id = {resolve}
                    WHERE t.id IN (
                        SELECT t.id FROM {table} AS t
                        WHERE t.workspace_id IS NULL AND {resolve} IS NOT NULL
                        LIMIT {BATCH}
                    )
                    """
                )
            )
            if result.rowcount == 0:
                break
        if guard:
            op.execute(f"ALTER TABLE {table} ENABLE TRIGGER {guard}")

    for table, expr in RESOLVERS.items():
        resolve = expr.format(row="NEW")
        op.execute(
            f"""
            CREATE FUNCTION {table}_set_workspace_id() RETURNS trigger AS $$
            DECLARE resolved uuid;
            BEGIN
                resolved := {resolve};
                IF resolved IS NOT NULL THEN
                    IF NEW.workspace_id IS NOT NULL AND NEW.workspace_id <> resolved THEN
                        RAISE EXCEPTION '{table}: workspace_id % does not match its parent''s workspace %',
                            NEW.workspace_id, resolved USING ERRCODE = 'check_violation';
                    END IF;
                    NEW.workspace_id := resolved;
                END IF;
                RETURN NEW;
            END;
            $$ LANGUAGE plpgsql;
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER {table}_workspace_id
            BEFORE INSERT OR UPDATE ON {table}
            FOR EACH ROW EXECUTE FUNCTION {table}_set_workspace_id();
            """
        )


def downgrade() -> None:
    for table in reversed(list(RESOLVERS)):
        op.execute(f"DROP TRIGGER IF EXISTS {table}_workspace_id ON {table}")
        op.execute(f"DROP FUNCTION IF EXISTS {table}_set_workspace_id()")
        op.drop_index(f"ix_{table}_workspace_id", table_name=table)
        op.drop_column(table, "workspace_id")
