"""verdict_reviews / verification_shadow_results: created_at as timestamptz.

Both tables were created with a timezone-naive `timestamp` column while the models (and every other table) use
`timestamp with time zone`, so these rows came back without an offset and a browser read them as local time.
Existing values were written by `now()` in the session time zone, so they are converted from that zone.

Revision ID: e7c3b5a9d214
Revises: d5f1a3c7e902
Create Date: 2026-12-17
"""
from __future__ import annotations

from alembic import op

revision = "e7c3b5a9d214"
down_revision = "d5f1a3c7e902"
branch_labels = None
depends_on = None

_TABLES = ("verdict_reviews", "verification_shadow_results")


def upgrade() -> None:
    for table in _TABLES:
        op.execute(
            f"ALTER TABLE {table} ALTER COLUMN created_at TYPE timestamp with time zone "
            "USING created_at AT TIME ZONE current_setting('TimeZone')"
        )


def downgrade() -> None:
    for table in _TABLES:
        op.execute(
            f"ALTER TABLE {table} ALTER COLUMN created_at TYPE timestamp without time zone "
            "USING created_at AT TIME ZONE current_setting('TimeZone')"
        )
