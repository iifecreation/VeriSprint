"""Erasing a workspace must work whatever it contains and leave nothing behind.

The rows are generated from the schema: one in every table that belongs to a
workspace, with every foreign key set. A table added later is covered without
touching this file; if erasure doesn't handle it, this test fails. (Erasure
used to fail outright for any workspace with an assurance project.)
"""
import uuid
from datetime import datetime, timezone

import sqlalchemy as sa

from app.db.models import Base, Workspace
from app.db.session import AsyncSessionLocal
from app.workers.retention import KEPT_AFTER_ERASURE, erase_workspace_data

from conftest import unique_int

# Platform-wide rows that only mention a user (who resolved or edited them).
PLATFORM = {"contact_messages", "pricing_plans"}


def _workspace_tables() -> list[sa.Table]:
    """Every table tied to a workspace, directly or through other tables."""
    owned = {"workspaces"}
    while True:
        more = {t.name for t in Base.metadata.tables.values()
                if t.name not in owned | PLATFORM
                and ("workspace_id" in t.c or any(fk.column.table.name in owned for fk in t.foreign_keys))}
        if not more:
            return [t for t in Base.metadata.sorted_tables if t.name in owned - {"workspaces"}]
        owned |= more


def _value(col: sa.Column):
    if col.table.name == "verdict_reviews" and col.name == "decision":
        return "confirm"
    if col.table.name == "verification_shadow_results" and col.name == "status":
        return "inconclusive"
    if col.table.name == "runtime_jobs" and col.name in ("state", "target_kind", "cleanup_status"):
        return {"state": "completed", "target_kind": "tests", "cleanup_status": "confirmed"}[col.name]
    t, n = col.type, unique_int()
    if isinstance(t, sa.Enum):
        return next(iter(t.enum_class))
    if isinstance(t, sa.Uuid):
        return uuid.uuid4()
    if isinstance(t, sa.Boolean):
        return False
    if isinstance(t, (sa.Integer, sa.Float, sa.Numeric)):
        return n
    if isinstance(t, sa.DateTime):
        return datetime.now(timezone.utc)
    if isinstance(t, sa.Date):
        return datetime.now(timezone.utc).date()
    if isinstance(t, sa.String):
        return f"e{n}"[-(t.length or 32):]
    if isinstance(t, sa.JSON):
        return []
    return None  # e.g. vector embeddings: nullable


async def _fill(db, workspace_id) -> dict[str, uuid.UUID]:
    ids: dict[str, uuid.UUID] = {"workspaces": workspace_id}
    for table in _workspace_tables():
        row = {}
        for col in table.c:
            fk = next(iter(col.foreign_keys), None)
            if col.name == "id":
                row["id"] = uuid.uuid4()
            elif fk is not None:
                target = ids.get(fk.column.table.name)
                if target is not None:
                    row[col.name] = target
                assert target is not None or col.nullable, f"{table.name}.{col.name}: parent not seeded"
            elif col.name == "workspace_id":
                row[col.name] = workspace_id
            elif not col.nullable and col.identity is None:
                row[col.name] = _value(col)
        await db.execute(sa.insert(table).values(row))
        ids[table.name] = row["id"]
    await db.commit()
    return ids


async def test_erasure_empties_every_table_that_belongs_to_the_workspace():
    n = unique_int()
    async with AsyncSessionLocal() as db:
        ws = Workspace(name=f"full-{n}", account_login=f"full-{n}", github_installation_id=n)
        db.add(ws)
        await db.commit()
        ids = await _fill(db, ws.id)
        assert {"assurance_projects", "milestone_events", "finding_history", "evidence_items"} <= ids.keys()

    async with AsyncSessionLocal() as db:
        await erase_workspace_data(db, workspace_id=ids["workspaces"], actor="test")

    try:
        left, linked = set(), []
        async with AsyncSessionLocal() as db:
            for table in _workspace_tables():
                found = (await db.execute(sa.select(table).where(table.c.id == ids[table.name]))).mappings().first()
                if found is None:
                    continue
                left.add(table.name)
                linked += [f"{table.name}.{c.name}" for c in table.c if found[c.name] is not None
                           and any(fk.column.table.name != "workspaces" for fk in c.foreign_keys)]
        assert left == KEPT_AFTER_ERASURE
        assert linked == []  # what is kept no longer points at a person or a repo
    finally:
        async with AsyncSessionLocal() as db:
            for name in KEPT_AFTER_ERASURE:
                t = Base.metadata.tables[name]
                await db.execute(sa.delete(t).where(t.c.workspace_id == ids["workspaces"]))
            await db.execute(sa.delete(Workspace).where(Workspace.id == ids["workspaces"]))
            await db.commit()
