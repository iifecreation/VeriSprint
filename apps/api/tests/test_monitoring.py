"""Phase 7 monitoring checks: liveness and readiness tell a database outage
apart from a dead process, and an unhandled error is recorded for operators
without leaking internals to the caller."""
import secrets

from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

import app.main as main_module
from app.db.models import ErrorEvent
from app.main import app


async def test_readiness_reports_database_outage_while_liveness_stays_up(monkeypatch):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        assert (await c.get("/health/ready")).json() == {"status": "ok", "database": "ok"}

        class Down:
            async def __aenter__(self):
                raise ConnectionError("db host unreachable: 10.0.0.5:5432")

            async def __aexit__(self, *a):
                return False

        monkeypatch.setattr(main_module, "AsyncSessionLocal", lambda: Down())
        r = await c.get("/health/ready")
        assert r.status_code == 503 and r.json() == {"status": "unavailable", "database": "unreachable"}
        assert "10.0.0.5" not in r.text  # no infrastructure details to callers
        assert (await c.get("/health")).status_code == 200


async def test_unhandled_error_is_recorded_for_operators_and_hidden_from_callers(db):
    marker = "boom-" + secrets.token_hex(6)
    path = f"/__test_crash_{marker}"

    async def crash():
        raise RuntimeError(f"{marker} password=hunter2 at /srv/app/secret.py")

    app.add_api_route(path, crash, methods=["GET"])
    try:
        async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test") as c:
            r = await c.get(path)
        assert r.status_code == 500
        body = r.json()
        assert body["detail"] == "Internal server error" and body["error_id"]
        assert marker not in r.text and "hunter2" not in r.text and "secret.py" not in r.text
        event = (await db.execute(select(ErrorEvent).where(ErrorEvent.stack_ref == body["error_id"]))).scalar_one()
        assert event.source == "api" and marker in event.message
    finally:
        app.router.routes[:] = [rt for rt in app.router.routes if getattr(rt, "path", None) != path]
        await db.execute(delete(ErrorEvent).where(ErrorEvent.message.contains(marker)))
        await db.commit()
