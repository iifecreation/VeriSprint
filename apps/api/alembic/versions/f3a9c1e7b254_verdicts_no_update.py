"""requirement_verifications / verification_shadow_results: refuse UPDATE (evidence integrity, ADR-0011).

A verdict is a record of what the engine concluded from specific evidence at a specific time. Application code
never edits one: a human override writes a new `manual` verification plus an append-only verdict_review. Until
now nothing stopped a script, a migration or a compromised process from rewriting a stored verdict in place.

DELETE stays allowed: removing a requirement or project cascades, and workspace erasure must remove everything.
The one UPDATE Postgres itself issues is also allowed: when a primary verification is deleted, the shadow row's
`primary_verification_id` is set to NULL (ON DELETE SET NULL); every other column must be unchanged.

Revision ID: f3a9c1e7b254
Revises: e7c3b5a9d214
Create Date: 2026-12-17
"""
from __future__ import annotations

from alembic import op

revision = "f3a9c1e7b254"
down_revision = "e7c3b5a9d214"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION requirement_verifications_no_update() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'requirement_verifications is append-only: write a new verification instead';
        END; $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER requirement_verifications_no_update BEFORE UPDATE ON requirement_verifications
        FOR EACH ROW EXECUTE FUNCTION requirement_verifications_no_update();
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION verification_shadow_results_no_update() RETURNS trigger AS $$
        BEGIN
            IF NEW.primary_verification_id IS NULL
               AND (to_jsonb(NEW) - 'primary_verification_id') = (to_jsonb(OLD) - 'primary_verification_id') THEN
                RETURN NEW;   -- ON DELETE SET NULL from the primary verification
            END IF;
            RAISE EXCEPTION 'verification_shadow_results is append-only';
        END; $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER verification_shadow_results_no_update BEFORE UPDATE ON verification_shadow_results
        FOR EACH ROW EXECUTE FUNCTION verification_shadow_results_no_update();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS verification_shadow_results_no_update ON verification_shadow_results")
    op.execute("DROP FUNCTION IF EXISTS verification_shadow_results_no_update()")
    op.execute("DROP TRIGGER IF EXISTS requirement_verifications_no_update ON requirement_verifications")
    op.execute("DROP FUNCTION IF EXISTS requirement_verifications_no_update()")
