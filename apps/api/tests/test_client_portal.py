"""
GET /portal/{token} — regression test for a bug found during manual QA: the
router carried a `dependencies=[Depends(require_active_access)]` entry (the
same pattern teams.py/repos.py use to gate paid customer features), which
made every request to this route require a customer Bearer token — breaking
the entire feature, since its one documented purpose is a link an external
client with no VeriSprint account at all can open.

This is a real HTTP-level test (via httpx against the live ASGI app), not a
direct function call like every other test in this suite — the bug lived in
the router's dependency wiring, which a direct call to the handler function
bypasses entirely and so could never have caught it. This is the only test
in the suite that exercises FastAPI's routing/dependency-injection layer,
by design: that's exactly the layer this bug class lives in.
"""
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.db.models import ClientPortalLink, ReportDocument, ReportType
from app.main import app


@pytest_asyncio.fixture
async def client_portal_link(db, workspace, repo):
    report = ReportDocument(
        id=uuid.uuid4(),
        repo_id=repo.id,
        report_type=ReportType.CLIENT_PORTAL,
        period_start=datetime.now(timezone.utc) - timedelta(days=14),
        period_end=datetime.now(timezone.utc),
        title="Test Client Proof-of-Work Report",
        summary_text="Verified delivery for the test period.",
        status="ready",
    )
    db.add(report)
    await db.flush()
    token = secrets.token_urlsafe(24)
    link = ClientPortalLink(
        id=uuid.uuid4(), workspace_id=workspace.id, report_id=report.id, token=token, expires_at=None, revoked=False
    )
    db.add(link)
    await db.commit()

    yield link, report

    await db.execute(text("DELETE FROM client_portal_links WHERE id = :id"), {"id": link.id})
    await db.execute(text("DELETE FROM report_documents WHERE id = :id"), {"id": report.id})
    await db.commit()


async def test_portal_link_is_reachable_with_no_auth_header_at_all(client_portal_link):
    link, report = client_portal_link
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.get(f"/portal/{link.token}")
    assert res.status_code == 200
    body = res.json()
    assert body["title"] == report.title
    assert body["summary_text"] == report.summary_text


async def test_garbage_token_is_rejected_without_leaking_whether_it_once_existed(client_portal_link):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.get("/portal/not-a-real-token-at-all")
    assert res.status_code == 404


async def test_expired_link_is_rejected(db, client_portal_link):
    link, _ = client_portal_link
    link.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
    await db.commit()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.get(f"/portal/{link.token}")
    assert res.status_code == 404


async def test_revoked_link_is_rejected(db, client_portal_link):
    link, _ = client_portal_link
    link.revoked = True
    await db.commit()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.get(f"/portal/{link.token}")
    assert res.status_code == 404
