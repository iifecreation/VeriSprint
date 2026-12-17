"""The migrated schema matches the ORM models (what `alembic check` reports), on the migrated test database.

Drift here once let two tables store timezone-naive timestamps that the API then returned without an offset.
"""
from __future__ import annotations

import os

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy.ext.asyncio import create_async_engine

import app.db.models  # noqa: F401 — registers every table on Base.metadata
from app.db.base import Base


@pytest.mark.asyncio
async def test_models_and_migrations_agree():
    engine = create_async_engine(os.environ["DATABASE_URL"])
    try:
        async with engine.connect() as conn:
            if not await conn.run_sync(lambda c: c.dialect.has_table(c, "alembic_version")):
                pytest.skip("test database is not migrated (run `alembic upgrade head`)")
            diff = await conn.run_sync(
                lambda c: compare_metadata(MigrationContext.configure(c), Base.metadata))
    finally:
        await engine.dispose()
    assert diff == [], "models and migrations disagree:\n" + "\n".join(map(str, diff))
