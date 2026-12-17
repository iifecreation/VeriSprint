"""Merge heads: verification shadow results (engine v3) and runtime jobs (runtime runner).

Both branches added a migration on top of a1d7e3b9c640. They touch disjoint tables, so the merge has no
operations of its own.

Revision ID: d5f1a3c7e902
Revises: b7e2c4d91a30, c4e8a2f61d97
"""
from __future__ import annotations

revision = "d5f1a3c7e902"
down_revision = ("b7e2c4d91a30", "c4e8a2f61d97")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
