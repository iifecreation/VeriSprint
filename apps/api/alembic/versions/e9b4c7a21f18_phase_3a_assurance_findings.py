"""phase 3a static application auditor findings and project last_audited_at

Revision ID: e9b4c7a21f18
Revises: d4f2a8c19e05
Create Date: 2026-12-10 15:25:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e9b4c7a21f18"
down_revision: Union[str, None] = "d4f2a8c19e05"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "assurance_projects",
        sa.Column("last_audited_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "assurance_findings",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("repo_id", sa.UUID(), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("file_path", sa.String(length=512), nullable=True),
        sa.Column("evidence_ref", sa.String(length=128), nullable=True),
        sa.Column("method", sa.String(length=32), nullable=False, server_default="static_scan"),
        sa.Column("recommendation", sa.Text(), nullable=False, server_default=""),
        sa.Column("detected_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["assurance_projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["repo_id"], ["repos.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_assurance_findings_project_id"), "assurance_findings", ["project_id"], unique=False)
    op.create_index(op.f("ix_assurance_findings_repo_id"), "assurance_findings", ["repo_id"], unique=False)
    op.create_index(op.f("ix_assurance_findings_severity"), "assurance_findings", ["severity"], unique=False)
    op.create_index(op.f("ix_assurance_findings_category"), "assurance_findings", ["category"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_assurance_findings_category"), table_name="assurance_findings")
    op.drop_index(op.f("ix_assurance_findings_severity"), table_name="assurance_findings")
    op.drop_index(op.f("ix_assurance_findings_repo_id"), table_name="assurance_findings")
    op.drop_index(op.f("ix_assurance_findings_project_id"), table_name="assurance_findings")
    op.drop_table("assurance_findings")
    op.drop_column("assurance_projects", "last_audited_at")
