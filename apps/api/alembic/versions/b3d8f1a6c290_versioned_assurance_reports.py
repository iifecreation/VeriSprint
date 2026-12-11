"""Versioned delivery assurance reports (VS-08) and scoped, revocable shares.

- report_documents gains project_id, version, snapshot_json, input_hash and
  created_by_user_id. An assurance report is an immutable snapshot of a
  project; exports and the UI both render that snapshot.
- client_portal_links gains scope ("summary" hides file paths and evidence
  references; "full" shows them), revoked_at and created_by_user_id.
  Existing links were created showing everything, so they keep "full".
- Seeds the legacy_reports flag, disabled: the narrative reports (investor
  update, sprint rollup, onboarding doc, report builder) are hidden, with
  their existing documents kept.

The new enum value ASSURANCE is not removed on downgrade: Postgres can't
drop an enum value without rebuilding the type, and leaving it is harmless.

Revision ID: b3d8f1a6c290
Revises: a7c2e9f4b18d
"""
import json
import uuid

import sqlalchemy as sa
from alembic import op

revision = "b3d8f1a6c290"
down_revision = "a7c2e9f4b18d"
branch_labels = None
depends_on = None

FLAG_KEY = "legacy_reports"
FLAG_DESC = "Narrative reports (investor update, sprint rollup, onboarding doc, report builder): hidden; existing documents kept."


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE reporttype ADD VALUE IF NOT EXISTS 'ASSURANCE'")

    op.add_column("report_documents", sa.Column("project_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_report_documents_project", "report_documents", "assurance_projects",
                          ["project_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_report_documents_project_id", "report_documents", ["project_id"])
    op.add_column("report_documents", sa.Column("version", sa.Integer(), nullable=True))
    op.add_column("report_documents", sa.Column("snapshot_json", sa.JSON(), nullable=True))
    op.add_column("report_documents", sa.Column("input_hash", sa.String(64), nullable=True))
    op.add_column("report_documents", sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True))
    op.create_unique_constraint("uq_report_documents_project_version", "report_documents", ["project_id", "version"])

    op.add_column("client_portal_links", sa.Column("scope", sa.String(16), nullable=False, server_default="summary"))
    op.execute("UPDATE client_portal_links SET scope = 'full'")
    op.add_column("client_portal_links", sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("client_portal_links", sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True))

    flags = sa.table("feature_flags", sa.column("id", sa.Uuid), sa.column("key", sa.String), sa.column("description", sa.Text),
                     sa.column("enabled_globally", sa.Boolean), sa.column("enabled_workspace_ids", sa.JSON))
    if not op.get_bind().execute(sa.select(flags.c.key).where(flags.c.key == FLAG_KEY)).first():
        op.bulk_insert(flags, [{"id": uuid.uuid4(), "key": FLAG_KEY, "description": FLAG_DESC,
                                "enabled_globally": False, "enabled_workspace_ids": []}])


def downgrade() -> None:
    op.execute(sa.text(
        "DELETE FROM feature_flags WHERE key = :k AND enabled_globally = false "
        "AND min_plan_tier IS NULL AND enabled_workspace_ids::text = :empty"
    ).bindparams(k=FLAG_KEY, empty=json.dumps([])))
    op.drop_column("client_portal_links", "created_by_user_id")
    op.drop_column("client_portal_links", "revoked_at")
    op.drop_column("client_portal_links", "scope")
    op.drop_constraint("uq_report_documents_project_version", "report_documents", type_="unique")
    op.drop_column("report_documents", "created_by_user_id")
    op.drop_column("report_documents", "input_hash")
    op.drop_column("report_documents", "snapshot_json")
    op.drop_column("report_documents", "version")
    op.drop_index("ix_report_documents_project_id", "report_documents")
    op.drop_constraint("fk_report_documents_project", "report_documents", type_="foreignkey")
    op.drop_column("report_documents", "project_id")
