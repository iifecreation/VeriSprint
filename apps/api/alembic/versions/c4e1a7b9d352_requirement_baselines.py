"""Requirement baselines (Phase 3, VS-02, acceptance A01).

A baseline is one version of a project's requirements source: the exact text,
its SHA-256, the candidate requirements extracted from it (exact excerpt,
acceptance criteria, ambiguity reasons) and who confirmed it. Confirming a
draft turns its candidates into the project's live requirement rows;
superseded versions are kept as history.

project_requirements gains baseline_id, acceptance_criteria, source_excerpt,
content_hash and retired_at (retired rows keep their verification history).

Existing projects with requirements get a confirmed version 1 built from
their current rows (and spec_markdown when present), so verification keeps
working without a new confirmation.

Revision ID: c4e1a7b9d352
Revises: b3d8f1a6c290
"""
import hashlib
import json
import uuid
from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = "c4e1a7b9d352"
down_revision = "b3d8f1a6c290"
branch_labels = None
depends_on = None


def _hash(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


def upgrade() -> None:
    op.create_table(
        "requirement_baselines",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id"), nullable=True, index=True),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("assurance_projects.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),  # draft | confirmed | superseded
        sa.Column("source_kind", sa.String(16), nullable=False),  # markdown | text | migrated
        sa.Column("source_name", sa.String(255), nullable=True),
        sa.Column("source_text", sa.Text(), nullable=False),
        sa.Column("source_sha256", sa.String(64), nullable=False),
        sa.Column("requirements_json", sa.JSON(), nullable=False),
        sa.Column("lock_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("confirmed_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("project_id", "version", name="uq_requirement_baselines_project_version"),
    )
    with op.batch_alter_table("project_requirements") as b:
        b.add_column(sa.Column("baseline_id", sa.Uuid(), sa.ForeignKey("requirement_baselines.id", ondelete="SET NULL"),
                               nullable=True))
        b.add_column(sa.Column("acceptance_criteria", sa.JSON(), nullable=True))
        b.add_column(sa.Column("source_excerpt", sa.Text(), nullable=True))
        b.add_column(sa.Column("content_hash", sa.String(64), nullable=True))
        b.add_column(sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_project_requirements_baseline_id", "project_requirements", ["baseline_id"])

    # Same M3 guard as the other tenant tables: workspace_id always comes from the project.
    op.execute(
        """
        CREATE FUNCTION requirement_baselines_set_workspace_id() RETURNS trigger AS $$
        DECLARE resolved uuid;
        BEGIN
            resolved := (SELECT p.workspace_id FROM assurance_projects p WHERE p.id = NEW.project_id);
            IF resolved IS NOT NULL THEN
                IF NEW.workspace_id IS NOT NULL AND NEW.workspace_id <> resolved THEN
                    RAISE EXCEPTION 'requirement_baselines: workspace_id % does not match its parent''s workspace %',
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
        "CREATE TRIGGER requirement_baselines_workspace_id BEFORE INSERT OR UPDATE ON requirement_baselines "
        "FOR EACH ROW EXECUTE FUNCTION requirement_baselines_set_workspace_id()"
    )
    conn = op.get_bind()

    # Backfill: a confirmed version 1 for every project that already has requirements.
    now = datetime.now(timezone.utc)
    projects = conn.execute(sa.text(
        "SELECT DISTINCT p.id, p.workspace_id, p.spec_markdown, p.created_at FROM assurance_projects p "
        "JOIN project_requirements r ON r.project_id = p.id")).all()
    for pid, ws, spec, created in projects:
        rows = conn.execute(sa.text(
            "SELECT id, key, title, description, category, priority, source_ref FROM project_requirements "
            "WHERE project_id = :p ORDER BY created_at, key"), {"p": pid}).all()
        reqs = []
        for rid, key, title, desc, cat, prio, ref in rows:
            h = _hash(title.strip().lower(), (desc or "").strip().lower(), "[]")
            reqs.append({"key": key, "title": title, "description": desc or "", "category": cat, "priority": prio,
                         "acceptance_criteria": [], "source_excerpt": None, "source_ref": ref,
                         "ambiguities": [], "accepted_ambiguity": False, "content_hash": h})
            conn.execute(sa.text("UPDATE project_requirements SET content_hash = :h, acceptance_criteria = '[]' "
                                 "WHERE id = :i"), {"h": h, "i": rid})
        text = spec or ""
        bid = uuid.uuid4()
        conn.execute(sa.text(
            "INSERT INTO requirement_baselines (id, workspace_id, project_id, version, status, source_kind, source_name, "
            "source_text, source_sha256, requirements_json, lock_version, confirmed_at, created_at) VALUES "
            "(:id, :ws, :p, 1, 'confirmed', 'migrated', :name, :text, :sha, CAST(:reqs AS JSON), 1, :now, :created)"),
            {"id": bid, "ws": ws, "p": pid, "name": "Requirements before baselines", "text": text,
             "sha": hashlib.sha256(text.encode()).hexdigest(), "reqs": json.dumps(reqs), "now": now,
             "created": created or now})
        conn.execute(sa.text("UPDATE project_requirements SET baseline_id = :b WHERE project_id = :p"),
                     {"b": bid, "p": pid})


def downgrade() -> None:
    op.drop_index("ix_project_requirements_baseline_id", table_name="project_requirements")
    with op.batch_alter_table("project_requirements") as b:
        for col in ("retired_at", "content_hash", "source_excerpt", "acceptance_criteria", "baseline_id"):
            b.drop_column(col)
    op.execute("DROP TRIGGER IF EXISTS requirement_baselines_workspace_id ON requirement_baselines")
    op.execute("DROP FUNCTION IF EXISTS requirement_baselines_set_workspace_id()")
    op.drop_table("requirement_baselines")
