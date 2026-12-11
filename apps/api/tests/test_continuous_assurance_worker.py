"""Tests for continuous GitHub push re-verification worker and ingestion hook."""
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from sqlalchemy import select

from app.cost_accounting import get_plan_audit_limits
from app.db.models import (
    AssuranceAuditRun,
    AssuranceFinding,
    AssuranceSnapshot,
    Commit,
    EvidenceItem,
    EvidenceKind,
    Integration,
    User,
    UserRole,
    WorkspacePlanTier,
)
from app.integrations.object_storage import delete_raw_diff, put_raw_diff
from app.routers.assurance import (
    audit_assurance_project,
    create_assurance_project,
    get_assurance_project_regressions,
)
from app.schemas import AssuranceProjectCreate
from app.workers.assurance import reverify_repo_assurance_projects
from app.workers.ingestion import ingest_push


async def test_push_reverify_worker_detects_regression_and_preserves_runtime_findings(db, workspace, repo):
    suffix = uuid4().hex[:8]
    owner = User(workspace_id=workspace.id, email=f"push-owner-{suffix}@example.com", role=UserRole.WORKSPACE_ADMIN)
    db.add(owner)
    await db.commit()

    created = await create_assurance_project(
        payload=AssuranceProjectCreate(
            repo_id=repo.id,
            name="Continuous Push Project",
            spec_markdown="- User login endpoint",
        ),
        user=owner,
        db=db,
    )

    # Seed a clean baseline audit + a runtime finding that must be preserved across push re-verification
    await audit_assurance_project(project_id=created.id, user=owner, db=db)
    db.add(
        AssuranceFinding(
            project_id=created.id,
            repo_id=repo.id,
            severity="low",
            category="runtime_security_header",
            title="Missing HSTS header",
            description="No HSTS header on staging root.",
            file_path="/",
            evidence_ref="HTTP 200",
            method="runtime_probe",
            recommendation="Enable HSTS.",
        )
    )
    await db.commit()

    # Now simulate a new push commit introducing a leaked Stripe key and NotImplementedError
    diff_key = f"test_push_reverify/{uuid4().hex}.diff"
    put_raw_diff(
        diff_key,
        """diff --git a/app/billing.py b/app/billing.py
--- a/app/billing.py
+++ b/app/billing.py
@@ -1,1 +1,4 @@
+STRIPE_SECRET = "sk_live_1234567890abcdef123456"
+def refund():
+    raise NotImplementedError
""",
    )

    try:
        c_bad = Commit(
            repo_id=repo.id,
            sha="d" * 40,
            author_github_login="ai-agent",
            message="Add billing refund endpoint",
            committed_at=datetime.now(UTC) - timedelta(minutes=1),
            raw_diff_object_key=diff_key,
            touched_file_paths=["app/billing.py"],
        )
        db.add(c_bad)
        await db.flush()
        db.add(
            EvidenceItem(
                commit_id=c_bad.id,
                kind=EvidenceKind.SUMMARY,
                description="Added billing refund handler.",
                file_path="app/billing.py",
            )
        )
        await db.commit()

        result = await reverify_repo_assurance_projects(None, str(repo.id))
        assert result["projects_checked"] == 1
        assert result["regressions_detected"] == 1
        assert result["skipped_budget"] == 0

        # Verify runtime_probe finding was preserved alongside new static_scan findings
        db.expire_all()
        await db.refresh(owner)
        findings = list(
            (await db.execute(select(AssuranceFinding).where(AssuranceFinding.project_id == created.id)))
            .scalars()
            .all()
        )
        methods = {f.method for f in findings}
        assert methods == {"static_scan", "runtime_probe"}

        # Verify push_webhook snapshot and push_reverify cost run were recorded
        snaps = list(
            (
                await db.execute(
                    select(AssuranceSnapshot)
                    .where(AssuranceSnapshot.project_id == created.id)
                    .order_by(AssuranceSnapshot.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        assert snaps[0].trigger == "push_webhook"

        runs = list(
            (await db.execute(select(AssuranceAuditRun).where(AssuranceAuditRun.project_id == created.id)))
            .scalars()
            .all()
        )
        assert any(r.run_type == "push_reverify" for r in runs)

        regression = await get_assurance_project_regressions(project_id=created.id, user=owner, db=db)
        assert regression is not None
        assert regression.has_regression is True
        assert regression.readiness_regressed is True
    finally:
        delete_raw_diff(diff_key)


async def test_push_reverify_worker_respects_monthly_plan_budget_cap(db, workspace, repo):
    workspace.plan_tier = WorkspacePlanTier.FREE
    suffix = uuid4().hex[:8]
    owner = User(workspace_id=workspace.id, email=f"push-cap-{suffix}@example.com", role=UserRole.WORKSPACE_ADMIN)
    db.add(owner)
    await db.commit()

    created = await create_assurance_project(
        payload=AssuranceProjectCreate(repo_id=repo.id, name="Capped Push Project", spec_markdown="- Login"),
        user=owner,
        db=db,
    )
    limits = get_plan_audit_limits(WorkspacePlanTier.FREE)
    db.add(
        AssuranceAuditRun(
            project_id=created.id,
            workspace_id=workspace.id,
            repo_id=repo.id,
            run_type="static_audit",
            duration_ms=100,
            estimated_cost_usd=limits.monthly_cost_cap_usd,
        )
    )
    await db.commit()

    result = await reverify_repo_assurance_projects(None, str(repo.id))
    assert result == {"projects_checked": 0, "regressions_detected": 0, "skipped_budget": 1}


async def test_ingest_push_queues_continuous_assurance_reverification(db, workspace, repo):
    suffix = uuid4().hex[:8]
    owner = User(workspace_id=workspace.id, email=f"push-q-{suffix}@example.com", role=UserRole.WORKSPACE_ADMIN)
    db.add(owner)
    await db.commit()
    await create_assurance_project(
        payload=AssuranceProjectCreate(repo_id=repo.id, name="Push Hook Project", spec_markdown="- Auth route"),
        user=owner,
        db=db,
    )

    queued_jobs: list[tuple[str, tuple]] = []

    def fake_queue_job(_db, job_name: str, *args, **kwargs):
        queued_jobs.append((job_name, args, kwargs))
        return object()

    payload = {
        "repository": {"full_name": repo.full_name},
        "installation": {"id": workspace.github_installation_id},
        "after": "e" * 40,
        "commits": [
            {
                "id": "e" * 40,
                "message": "Ship auth route",
                "timestamp": datetime.now(UTC).isoformat(),
                "author": {"username": "alice"},
                "added": ["app/auth.py"],
                "modified": [],
                "removed": [],
            }
        ],
    }

    with (
        patch(
            "app.workers.ingestion.fetch_commit_details",
            return_value={"diff": "+ok", "file_paths": ["app/auth.py"], "additions": 1, "deletions": 0},
        ),
        patch("app.workers.ingestion.put_raw_diff"),
        patch("app.workers.ingestion.queue_job", side_effect=fake_queue_job),
        patch("app.workers.ingestion.flush_outbox_events", new=AsyncMock()),
    ):
        await ingest_push(None, payload)

    job_names = [name for name, *_ in queued_jobs]
    assert "reverify_repo_assurance_projects" in job_names
    # The push head is passed on so the re-verify is idempotent per revision (A11).
    reverify = next(j for j in queued_jobs if j[0] == "reverify_repo_assurance_projects")
    assert reverify[2] == {"revision": "e" * 40}


async def test_push_regression_dispatches_slack_and_ssrf_safe_webhook_alerts(db, workspace, repo):
    suffix = uuid4().hex[:8]
    owner = User(workspace_id=workspace.id, email=f"alert-owner-{suffix}@example.com", role=UserRole.WORKSPACE_ADMIN)
    repo.slack_channel_id = "C09ASSURANCE"
    db.add_all(
        [
            owner,
            Integration(
                workspace_id=workspace.id,
                provider="webhook",
                status="connected",
                config_json={"webhook_url": "https://hooks.example.com/assurance"},
            ),
            Integration(
                workspace_id=workspace.id,
                provider="slack",
                status="connected",
                config_json={"webhook_url": "http://169.254.169.254/latest/meta-data/"},
            ),
        ]
    )
    await db.commit()

    created = await create_assurance_project(
        payload=AssuranceProjectCreate(repo_id=repo.id, name="Alerted Project", spec_markdown="- Login"),
        user=owner,
        db=db,
    )
    await audit_assurance_project(project_id=created.id, user=owner, db=db)

    diff_key = f"test_push_alert/{uuid4().hex}.diff"
    put_raw_diff(
        diff_key,
        """diff --git a/app/auth.py b/app/auth.py
--- a/app/auth.py
+++ b/app/auth.py
@@ -1,1 +1,2 @@
+SECRET = "sk_live_1234567890abcdef123456"
""",
    )
    slack_calls: list[tuple[str, str]] = []
    webhook_calls: list[tuple[str, dict]] = []

    async def fake_post_digest(channel: str, text: str) -> None:
        slack_calls.append((channel, text))

    class FakeResp:
        status_code = 200

    async def fake_httpx_post(self, url: str, json: dict):
        webhook_calls.append((url, json))
        return FakeResp()

    try:
        db.add(
            Commit(
                repo_id=repo.id,
                sha="f" * 40,
                author_github_login="dev",
                message="Leak secret in auth",
                committed_at=datetime.now(UTC),
                raw_diff_object_key=diff_key,
                touched_file_paths=["app/auth.py"],
            )
        )
        await db.commit()

        with (
            patch("app.workers.assurance.post_digest", side_effect=fake_post_digest),
            patch(
                "app.workers.assurance.validate_staging_url",
                side_effect=lambda u: (
                    (_ for _ in ()).throw(__import__("app.runtime_auditor", fromlist=["StagingUrlError"]).StagingUrlError("blocked"))
                    if "169.254.169.254" in u
                    else u
                ),
            ),
            patch("httpx.AsyncClient.post", new=fake_httpx_post),
        ):
            res = await reverify_repo_assurance_projects(None, str(repo.id))

        assert res["regressions_detected"] == 1
        assert res["alerts_sent"] == 2
        assert len(slack_calls) == 1
        assert slack_calls[0][0] == "C09ASSURANCE"
        assert "VeriSprint Assurance Regression" in slack_calls[0][1]

        # Only the safe webhook fired; the metadata SSRF URL was blocked
        assert len(webhook_calls) == 1
        assert webhook_calls[0][0] == "https://hooks.example.com/assurance"
        assert webhook_calls[0][1]["event"] == "assurance.regression_detected"
    finally:
        delete_raw_diff(diff_key)
