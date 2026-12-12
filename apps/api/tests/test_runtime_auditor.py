"""Tests for Phase 3b Opt-in Sandboxed Runtime Staging Auditor."""
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi import HTTPException

from app.db.models import AssuranceFinding, User, UserRole
from app.routers.assurance import create_assurance_project, runtime_audit_assurance_project
from app.runtime_auditor import (
    RuntimeAuditResult,
    StagingUrlError,
    run_runtime_staging_audit,
    validate_staging_url,
)
from app.schemas import AssuranceProjectCreate, RuntimeAuditRequest
from app.static_auditor import StaticAuditFinding, compute_readiness_status


def _public_resolver(_host: str, _port: int) -> list[str]:
    return ["93.184.216.34"]


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "ftp://staging.example.com",
        "http://localhost:3000",
        "http://127.0.0.1:8000",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.12/health",
        "https://user:pass@staging.example.com",
        "https://internal.service.local",
    ],
)
def test_validate_staging_url_blocks_ssrf_and_invalid_schemes(bad_url: str):
    with pytest.raises(StagingUrlError):
        validate_staging_url(bad_url, resolve_host=_public_resolver)


def test_validate_staging_url_blocks_private_dns_resolution():
    with pytest.raises(StagingUrlError, match="private or reserved address"):
        validate_staging_url(
            "https://staging.example.com",
            resolve_host=lambda _h, _p: ["192.168.1.42"],
        )

    assert (
        validate_staging_url("https://staging.example.com/", resolve_host=_public_resolver)
        == "https://staging.example.com"
    )


async def test_run_runtime_staging_audit_detects_auth_leak_errors_and_broken_routes():
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/":
            return httpx.Response(
                500,
                text="Traceback (most recent call last):\nRuntimeError: boom",
                headers={"content-type": "text/html"},
            )
        if path == "/health":
            return httpx.Response(200, json={"ok": True})
        if path == "/api/admin":
            return httpx.Response(200, json={"users": ["admin@example.com"]})
        if path == "/checkout":
            return httpx.Response(404, text="Not Found")
        return httpx.Response(401, json={"detail": "Unauthorized"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        result = await run_runtime_staging_audit(
            "https://staging.example.com",
            probe_paths=["/checkout"],
            client=client,
            resolve_host=_public_resolver,
        )

    assert result.probes_executed >= 5
    categories = {f.category for f in result.findings}
    assert "runtime_auth_boundary" in categories
    assert "runtime_error" in categories
    assert "runtime_broken_route" in categories
    assert "runtime_security_header" in categories
    assert all(f.method == "runtime_probe" for f in result.findings)

    auth_finding = next(f for f in result.findings if f.category == "runtime_auth_boundary")
    assert auth_finding.severity == "critical"
    assert auth_finding.file_path == "/api/admin"


async def test_run_runtime_staging_audit_clean_target_reaches_ready_verified():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/":
            return httpx.Response(
                200,
                text="<html><body>Staging OK</body></html>",
                headers={
                    "x-content-type-options": "nosniff",
                    "x-frame-options": "DENY",
                    "strict-transport-security": "max-age=31536000; includeSubDomains",
                },
            )
        if request.url.path == "/health":
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(401, json={"detail": "Unauthorized"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        result = await run_runtime_staging_audit(
            "https://staging.example.com",
            client=client,
            resolve_host=_public_resolver,
        )

    assert result.findings == []
    assert compute_readiness_status(result.findings, has_been_audited=True, has_runtime_audit=True) == "ready_verified"
    assert compute_readiness_status(result.findings, has_been_audited=True, has_runtime_audit=False) == "ready_static_only"


async def test_runtime_audit_endpoint_requires_opt_in_preserves_static_and_isolates_tenants(
    db, workspace, other_workspace, repo
):
    owner = User(workspace_id=workspace.id, email="rt-owner@example.com", role=UserRole.WORKSPACE_ADMIN)
    outsider = User(workspace_id=other_workspace.id, email="rt-outsider@example.com", role=UserRole.WORKSPACE_ADMIN)
    db.add_all([owner, outsider])
    await db.commit()

    created = await create_assurance_project(
        payload=AssuranceProjectCreate(
            repo_id=repo.id,
            name="Staging Verification",
            staging_url="https://staging.example.com",
            spec_markdown="- Login flow",
        ),
        user=owner,
        db=db,
    )

    # Seed an existing static finding to ensure runtime audit does not delete it
    db.add(
        AssuranceFinding(
            project_id=created.id,
            repo_id=repo.id,
            severity="medium",
            category="missing_tests",
            title="Missing test for login",
            description="No tests found",
            file_path="app/login.py",
            evidence_ref="abc1234",
            method="static_scan",
            recommendation="Add tests",
        )
    )
    await db.commit()

    # Rejects when confirm_non_production is False
    with pytest.raises(HTTPException) as unconfirmed:
        await runtime_audit_assurance_project(
            project_id=created.id,
            payload=RuntimeAuditRequest(staging_url="https://staging.example.com", confirm_non_production=False),
            user=owner,
            db=db,
        )
    assert unconfirmed.value.status_code == 400

    mock_result = RuntimeAuditResult(
        base_url="https://staging.example.com",
        probes_executed=6,
        findings=[
            StaticAuditFinding(
                severity="critical",
                category="runtime_auth_boundary",
                title="Unauthenticated JSON response on /api/admin",
                description="GET /api/admin returned HTTP 200 without auth.",
                file_path="/api/admin",
                evidence_ref="HTTP 200 (42ms)",
                recommendation="Require auth middleware.",
                method="runtime_probe",
            )
        ],
    )

    with patch("app.routers.assurance.run_runtime_staging_audit", new=AsyncMock(return_value=mock_result)):
        updated = await runtime_audit_assurance_project(
            project_id=created.id,
            payload=RuntimeAuditRequest(
                staging_url="https://staging.example.com",
                probe_paths=["/login"],
                confirm_non_production=True,
            ),
            user=owner,
            db=db,
        )

    assert updated.last_runtime_audited_at is not None
    assert updated.readiness_status == "not_ready"
    methods = {f.method for f in updated.findings}
    assert methods == {"static_scan", "runtime_probe"}
    assert updated.finding_counts.critical == 1
    assert updated.finding_counts.medium == 1

    # Cross-tenant isolation
    with pytest.raises(HTTPException) as forbidden:
        await runtime_audit_assurance_project(
            project_id=created.id,
            payload=RuntimeAuditRequest(staging_url="https://staging.example.com", confirm_non_production=True),
            user=outsider,
            db=db,
        )
    assert forbidden.value.status_code == 403
