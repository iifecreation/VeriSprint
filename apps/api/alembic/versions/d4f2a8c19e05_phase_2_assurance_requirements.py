"""phase 2 assurance projects, requirements, and requirement verifications

Revision ID: d4f2a8c19e05
Revises: c9f1a34b8e02
Create Date: 2026-12-10 15:12:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d4f2a8c19e05"
down_revision: Union[str, None] = "c9f1a34b8e02"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "assurance_projects",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("repo_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("spec_markdown", sa.Text(), nullable=True),
        sa.Column("staging_url", sa.String(length=512), nullable=True),
        sa.Column("created_by_user_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.ForeignKeyConstraint(["repo_id"], ["repos.id"]),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_assurance_projects_workspace_id"), "assurance_projects", ["workspace_id"], unique=False)
    op.create_index(op.f("ix_assurance_projects_repo_id"), "assurance_projects", ["repo_id"], unique=False)

    op.create_table(
        "project_requirements",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("category", sa.String(length=64), nullable=False, server_default="general"),
        sa.Column("priority", sa.String(length=32), nullable=False, server_default="must"),
        sa.Column("source_ref", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["assurance_projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "key", name="uq_project_requirements_project_key"),
    )
    op.create_index(op.f("ix_project_requirements_project_id"), "project_requirements", ["project_id"], unique=False)

    op.create_table(
        "requirement_verifications",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("requirement_id", sa.UUID(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("confidence_band", sa.String(length=16), nullable=False, server_default="low"),
        sa.Column("score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("method", sa.String(length=32), nullable=False, server_default="static_evidence"),
        sa.Column("rationale", sa.Text(), nullable=False, server_default=""),
        sa.Column("evidence_item_ids", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("matched_files", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("gaps", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("verified_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["requirement_id"], ["project_requirements.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_requirement_verifications_requirement_id"),
        "requirement_verifications",
        ["requirement_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_requirement_verifications_status"),
        "requirement_verifications",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_requirement_verifications_status"), table_name="requirement_verifications")
    op.drop_index(op.f("ix_requirement_verifications_requirement_id"), table_name="requirement_verifications")
    op.drop_table("requirement_verifications")
    op.drop_index(op.f("ix_project_requirements_project_id"), table_name="project_requirements")
    op.drop_table("project_requirements")
    op.drop_index(op.f("ix_assurance_projects_repo_id"), table_name="assurance_projects")
    op.drop_index(op.f("ix_assurance_projects_workspace_id"), table_name="assurance_projects")
    op.drop_table("assurance_projects")
