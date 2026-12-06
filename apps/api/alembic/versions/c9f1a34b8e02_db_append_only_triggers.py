"""enforce database-level append-only triggers on evidence_items and audit_log_entries

Revision ID: c9f1a34b8e02
Revises: b8e4d12f9a01
Create Date: 2026-12-06 08:30:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = "c9f1a34b8e02"
down_revision: Union[str, None] = "b8e4d12f9a01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION verisprint_prevent_evidence_update()
        RETURNS TRIGGER AS $$
        BEGIN
            RAISE EXCEPTION 'evidence_items rows are append-only and cannot be modified';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_evidence_items_append_only
        BEFORE UPDATE ON evidence_items
        FOR EACH ROW EXECUTE FUNCTION verisprint_prevent_evidence_update();
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION verisprint_prevent_audit_log_mutation()
        RETURNS TRIGGER AS $$
        BEGIN
            IF NEW.id IS DISTINCT FROM OLD.id
               OR NEW.workspace_id IS DISTINCT FROM OLD.workspace_id
               OR NEW.actor IS DISTINCT FROM OLD.actor
               OR NEW.action IS DISTINCT FROM OLD.action
               OR NEW.entity_type IS DISTINCT FROM OLD.entity_type
               OR NEW.entity_id IS DISTINCT FROM OLD.entity_id
               OR NEW.before_json::text IS DISTINCT FROM OLD.before_json::text
               OR NEW.after_json::text IS DISTINCT FROM OLD.after_json::text
               OR NEW.created_at IS DISTINCT FROM OLD.created_at
               OR (NEW.repo_id IS NOT NULL AND NEW.repo_id IS DISTINCT FROM OLD.repo_id)
               OR (NEW.actor_user_id IS NOT NULL AND NEW.actor_user_id IS DISTINCT FROM OLD.actor_user_id)
            THEN
                RAISE EXCEPTION 'audit_log_entries rows are append-only and cannot be modified';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_audit_log_entries_append_only
        BEFORE UPDATE ON audit_log_entries
        FOR EACH ROW EXECUTE FUNCTION verisprint_prevent_audit_log_mutation();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_audit_log_entries_append_only ON audit_log_entries")
    op.execute("DROP FUNCTION IF EXISTS verisprint_prevent_audit_log_mutation()")
    op.execute("DROP TRIGGER IF EXISTS trg_evidence_items_append_only ON evidence_items")
    op.execute("DROP FUNCTION IF EXISTS verisprint_prevent_evidence_update()")
