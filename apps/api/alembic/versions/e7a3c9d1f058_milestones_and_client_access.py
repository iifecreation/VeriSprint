"""milestones, submissions, checks, append-only events, client access (Phase 4, VS-07, A14, A15)

Revision ID: e7a3c9d1f058
Revises: d5f2b8c1e463
"""
import sqlalchemy as sa
from alembic import op

revision = "e7a3c9d1f058"
down_revision = "d5f2b8c1e463"
branch_labels = None
depends_on = None


def _ts(name: str, nullable: bool = False) -> sa.Column:
    if nullable:
        return sa.Column(name, sa.DateTime(timezone=True), nullable=True)
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def upgrade() -> None:
    op.create_table(
        "milestones",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id"), nullable=False, index=True),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("assurance_projects.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("contract_ref", sa.String(255), nullable=True),
        sa.Column("baseline_version", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="open"),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        _ts("created_at"), _ts("updated_at"),
    )
    op.create_table(
        "milestone_submissions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("milestone_id", sa.Uuid(), sa.ForeignKey("milestones.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("delivery_ref", sa.String(64), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("submitted_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        _ts("created_at"),
        sa.UniqueConstraint("milestone_id", "version", name="uq_milestone_submissions_version"),
    )
    op.create_table(
        "milestone_checks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("submission_id", sa.Uuid(), sa.ForeignKey("milestone_submissions.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("report_id", sa.Uuid(), sa.ForeignKey("report_documents.id"), nullable=False),
        sa.Column("readiness", sa.String(24), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("triggered_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        _ts("created_at"),
        sa.UniqueConstraint("submission_id", "attempt", name="uq_milestone_checks_attempt"),
    )
    op.create_table(
        "milestone_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("seq", sa.BigInteger(), sa.Identity(always=True), nullable=False, unique=True),
        sa.Column("milestone_id", sa.Uuid(), sa.ForeignKey("milestones.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("submission_id", sa.Uuid(), sa.ForeignKey("milestone_submissions.id"), nullable=True),
        sa.Column("check_id", sa.Uuid(), sa.ForeignKey("milestone_checks.id"), nullable=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("decision", sa.String(24), nullable=True),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("actor_label", sa.String(255), nullable=False),
        sa.Column("actor_role", sa.String(32), nullable=False),
        _ts("created_at"),
    )
    op.create_table(
        "milestone_client_access",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("milestone_id", sa.Uuid(), sa.ForeignKey("milestones.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("granted_by_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        _ts("expires_at", nullable=True), _ts("revoked_at", nullable=True), _ts("created_at"),
    )
    # A milestone must belong to its project's workspace.
    op.execute("""
        CREATE FUNCTION milestones_check_workspace() RETURNS trigger AS $$
        BEGIN
            IF NEW.workspace_id IS DISTINCT FROM (SELECT workspace_id FROM assurance_projects WHERE id = NEW.project_id) THEN
                RAISE EXCEPTION 'milestones: workspace_id does not match its project''s workspace';
            END IF;
            RETURN NEW;
        END $$ LANGUAGE plpgsql
    """)
    op.execute("CREATE TRIGGER milestones_workspace BEFORE INSERT OR UPDATE ON milestones "
               "FOR EACH ROW EXECUTE FUNCTION milestones_check_workspace()")
    # History is append-only. Deleting a whole milestone (CASCADE from workspace
    # deletion) is still allowed; editing or removing single events is not.
    op.execute("""
        CREATE FUNCTION milestone_events_append_only() RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'UPDATE' THEN
                RAISE EXCEPTION 'milestone_events is append-only';
            END IF;
            IF EXISTS (SELECT 1 FROM milestones WHERE id = OLD.milestone_id) THEN
                RAISE EXCEPTION 'milestone_events is append-only';
            END IF;
            RETURN OLD;
        END $$ LANGUAGE plpgsql
    """)
    op.execute("CREATE TRIGGER milestone_events_append_only BEFORE UPDATE OR DELETE ON milestone_events "
               "FOR EACH ROW EXECUTE FUNCTION milestone_events_append_only()")


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS milestone_events_append_only ON milestone_events")
    op.execute("DROP FUNCTION IF EXISTS milestone_events_append_only()")
    op.execute("DROP TRIGGER IF EXISTS milestones_workspace ON milestones")
    op.execute("DROP FUNCTION IF EXISTS milestones_check_workspace()")
    for t in ("milestone_client_access", "milestone_events", "milestone_checks", "milestone_submissions", "milestones"):
        op.drop_table(t)
