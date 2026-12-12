"""Onboarding (VS-01): the checklist reflects stored state, repo selection
can't exceed the plan, nothing is imported before the budget is confirmed,
and import progress, failure and retry are recorded on the repo."""
from datetime import datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select, text

from app.auth.security import create_access_token
from app.config import get_settings
from app.db.models import (
    AssuranceProject, OutboxEvent, ProjectRequirement, Repo, RequirementVerification, User, UserRole, WorkspacePlanTier,
)
from app.main import app
from app.routers import onboarding as onboarding_router
from app.workers import ingestion

from conftest import unique_int


def _bearer(u: User) -> dict[str, str]:
    return {"Authorization": "Bearer " + create_access_token(
        user_id=u.id, workspace_id=u.workspace_id, role=u.role.value, token_version=u.token_version)}


def _user(ws, role) -> User:
    n = unique_int()
    return User(github_id=n, github_login=f"onb-{n}", email=f"onb-{n}@example.com", role=role, workspace_id=ws.id)


@pytest.fixture
def captured(monkeypatch):
    """Record queued jobs instead of sending them to Redis."""
    events: list[OutboxEvent] = []

    async def capture(db, evs):
        events.extend(evs)

    monkeypatch.setattr(onboarding_router, "flush_outbox_events", capture)
    monkeypatch.setattr(ingestion, "flush_outbox_events", capture)
    return events


async def _cleanup_outbox(db, repo_ids):
    ids = {str(r) for r in repo_ids}
    for e in (await db.execute(select(OutboxEvent).where(OutboxEvent.job_name == "backfill_repo_history"))).scalars():
        if (e.payload_json.get("args") or [None])[0] in ids:
            await db.delete(e)
    await db.commit()


def _step(state, key):
    return next(s for s in state["steps"] if s["key"] == key)


async def test_free_workspace_selection_confirmation_import_and_retry(db, workspace, other_workspace, captured, monkeypatch):
    assert get_settings().trial_max_repos == 1
    repos = [Repo(workspace_id=workspace.id, github_repo_id=unique_int(), full_name=f"org/r{i}") for i in range(3)]
    db.add_all(repos)
    admin, viewer, outsider = _user(workspace, UserRole.OWNER), _user(workspace, UserRole.VIEWER), _user(other_workspace, UserRole.OWNER)
    db.add_all([admin, viewer, outsider])
    await db.commit()
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            state = (await c.get("/onboarding", headers=_bearer(viewer))).json()
            assert [s["key"] for s in state["steps"]] == [
                "use_case", "github", "repos", "budget", "import", "project", "evidence_target", "verify"]
            assert _step(state, "github")["status"] == "done"
            # Every discovered repo starts selected; a free plan analyses one, so the choice is still to make.
            assert _step(state, "repos")["status"] == "todo" and "your plan analyses 1" in _step(state, "repos")["detail"]
            assert _step(state, "import")["status"] == "blocked"
            assert state["budget"] == {"plan_tier": "free", "max_repos": 1, "selected_count": 3,
                                       "history_days": get_settings().backfill_days,
                                       "max_commits_per_repo": get_settings().backfill_max_commits, "confirmed_at": None}
            assert state["completed"] == 1 and not state["complete"]  # only GitHub

            # Viewers can read but not change onboarding.
            assert (await c.put("/onboarding/use-case", json={"use_case": "verify_claims"}, headers=_bearer(viewer))).status_code == 403
            assert (await c.put("/onboarding/use-case", json={"use_case": "nope"}, headers=_bearer(admin))).status_code == 422
            r = await c.put("/onboarding/use-case", json={"use_case": "audit_requirements"}, headers=_bearer(admin))
            assert _step(r.json(), "use_case")["status"] == "done"

            # Confirming with more repos selected than the plan allows is refused.
            assert (await c.post("/onboarding/import", headers=_bearer(admin))).status_code == 409
            # Selecting more than the plan allows is refused, and so is a repo from elsewhere.
            two = {"repo_ids": [str(repos[0].id), str(repos[1].id)]}
            assert (await c.put("/onboarding/repos", json=two, headers=_bearer(admin))).status_code == 422
            assert (await c.put("/onboarding/repos", json={"repo_ids": []}, headers=_bearer(admin))).status_code == 422
            r = await c.put("/onboarding/repos", json={"repo_ids": [str(repos[2].id)]}, headers=_bearer(admin))
            assert r.status_code == 200
            state = r.json()
            assert _step(state, "repos")["status"] == "done"
            assert [x["full_name"] for x in state["repos"] if x["in_plan"]] == ["org/r2"]
            assert captured == []  # nothing imported before confirmation

            r = await c.post("/onboarding/import", headers=_bearer(admin))
            assert r.status_code == 200
            state = r.json()
            assert state["budget"]["confirmed_at"] is not None
            assert _step(state, "import")["status"] == "in_progress"
            queued = [e.payload_json["args"][0] for e in captured if e.job_name == "backfill_repo_history"]
            assert queued == [str(repos[2].id)]  # only the selected, in-plan repo

            # Re-confirming doesn't queue a second import of the same repo.
            await c.post("/onboarding/import", headers=_bearer(admin))
            assert len([e for e in captured if e.job_name == "backfill_repo_history"]) == 1

            # The import fails: recorded on the repo, without the exception's message.
            def boom(*a, **k):
                raise RuntimeError("https://x-access-token:SECRET@github.com/org/r2")
            monkeypatch.setattr(ingestion, "list_recent_commits", boom)
            with pytest.raises(RuntimeError):
                await ingestion.backfill_repo_history({}, str(repos[2].id))
            state = (await c.get("/onboarding", headers=_bearer(viewer))).json()
            assert _step(state, "import")["status"] == "failed"
            failed = next(x for x in state["repos"] if x["full_name"] == "org/r2")
            assert failed["import_status"] == "failed" and "RuntimeError" in failed["import_error"]
            assert "SECRET" not in failed["import_error"]

            # Another workspace can't retry it; the owner can, once.
            assert (await c.post(f"/onboarding/repos/{repos[2].id}/import", headers=_bearer(outsider))).status_code == 404
            assert (await c.post(f"/onboarding/repos/{repos[0].id}/import", headers=_bearer(admin))).status_code == 409  # not selected
            r = await c.post(f"/onboarding/repos/{repos[2].id}/import", headers=_bearer(admin))
            assert r.status_code == 200 and _step(r.json(), "import")["status"] == "in_progress"
            assert (await c.post(f"/onboarding/repos/{repos[2].id}/import", headers=_bearer(admin))).status_code == 409

            # The retry succeeds (a quiet repo: no commits at all).
            monkeypatch.setattr(ingestion, "list_recent_commits", lambda *a, **k: [])
            assert await ingestion.backfill_repo_history({}, str(repos[2].id)) == {"imported": 0}
            state = (await c.get("/onboarding", headers=_bearer(viewer))).json()
            assert _step(state, "import")["status"] == "done"
            assert (await c.post(f"/onboarding/repos/{repos[2].id}/import", headers=_bearer(admin))).status_code == 409

            # Project, requirement and a verification result complete the checklist.
            project = AssuranceProject(workspace_id=workspace.id, repo_id=repos[2].id, name="M1")
            db.add(project)
            await db.flush()
            req = ProjectRequirement(project_id=project.id, key="REQ-1", title="Login")
            db.add(req)
            await db.flush()
            db.add(RequirementVerification(requirement_id=req.id, status="verified", score=90))
            await db.commit()
            state = (await c.get("/onboarding", headers=_bearer(viewer))).json()
            assert _step(state, "evidence_target")["href"] == "/assurance"  # follows the chosen use case
            assert state["completed"] == state["total"] == 8 and state["complete"]
    finally:
        await _cleanup_outbox(db, [r.id for r in repos])
        await db.execute(text("DELETE FROM requirement_verifications WHERE requirement_id IN (SELECT pr.id FROM project_requirements pr "
                              "JOIN assurance_projects p ON p.id = pr.project_id WHERE p.workspace_id = :w)"), {"w": workspace.id})
        await db.commit()


async def test_discovery_imports_nothing_until_confirmed(db, workspace, captured, monkeypatch):
    visible = [{"id": unique_int(), "full_name": f"org/d{i}"} for i in range(2)]
    monkeypatch.setattr(ingestion, "list_installation_repos", lambda installation_id: visible)
    try:
        result = await ingestion.sync_installation_repos({}, workspace.github_installation_id)
        assert result == {"created": 2, "backfills": 0}
        statuses = (await db.execute(select(Repo.import_status).where(Repo.workspace_id == workspace.id))).scalars().all()
        assert sorted(statuses) == ["not_started", "not_started"]
    finally:
        await _cleanup_outbox(db, (await db.execute(select(Repo.id).where(Repo.workspace_id == workspace.id))).scalars().all())


async def test_paid_plan_selects_any_number_and_deselected_repos_are_not_analysed(db, workspace, captured):
    workspace.plan_tier = WorkspacePlanTier.TEAM
    workspace.import_confirmed_at = datetime.now(timezone.utc)
    db.add(workspace)
    repos = [Repo(workspace_id=workspace.id, github_repo_id=unique_int(), full_name=f"org/p{i}") for i in range(3)]
    db.add_all(repos)
    admin = _user(workspace, UserRole.WORKSPACE_ADMIN)
    db.add(admin)
    await db.commit()
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            r = await c.put("/onboarding/repos", json={"repo_ids": [str(repos[0].id), str(repos[1].id)]}, headers=_bearer(admin))
            assert r.status_code == 200
            assert r.json()["budget"]["max_repos"] is None
        # Already confirmed, so the selection queues imports straight away, for the selected repos only.
        assert sorted(e.payload_json["args"][0] for e in captured) == sorted([str(repos[0].id), str(repos[1].id)])
        await db.refresh(repos[2])
        assert not await ingestion.repo_within_plan(db, repos[2])
    finally:
        await _cleanup_outbox(db, [r.id for r in repos])
        await db.execute(delete(Repo).where(Repo.id.in_([r.id for r in repos])))
        await db.commit()


async def test_onboarding_timestamps_are_timestamptz(db):
    """Every datetime column is TIMESTAMPTZ (app/db/base.py). A plain TIMESTAMP
    here stored confirmation times shifted by the server's UTC offset."""
    rows = (await db.execute(text(
        "SELECT table_name || '.' || column_name, data_type FROM information_schema.columns "
        "WHERE (table_name, column_name) IN (('workspaces', 'import_confirmed_at'), ('repos', 'import_finished_at'))"
    ))).all()
    assert dict(rows) == {"workspaces.import_confirmed_at": "timestamp with time zone",
                          "repos.import_finished_at": "timestamp with time zone"}


async def test_history_import_is_batched_and_resumes_after_failure(db, workspace, repo, captured, monkeypatch):
    """R06: bounded import with visible progress; a failure keeps finished
    batches and a retry imports only what's missing (no duplicates)."""
    from app.db.models import Commit
    workspace.github_installation_id = workspace.github_installation_id or unique_int()
    workspace.import_confirmed_at = datetime.now(timezone.utc)
    await db.commit()
    n = 25
    remote = [{"id": f"{i:040x}", "message": f"Change {i}", "timestamp": f"2026-11-{1 + i % 28:02d}T10:00:00+00:00",
               "author": {"username": "dev"}} for i in range(n)]
    monkeypatch.setattr(ingestion, "list_recent_commits", lambda *a, **k: list(reversed(remote)))  # newest first, like GitHub
    monkeypatch.setattr(ingestion, "put_raw_diff", lambda key, diff: None)
    fetched: list[str] = []

    def details(installation_id, full_name, sha, fail_at=None):
        if sha == remote[17]["id"] and fail_now["on"]:
            raise RuntimeError("GitHub 502")
        fetched.append(sha)
        return {"diff": "", "file_paths": ["a.py"], "additions": 1, "deletions": 0}

    fail_now = {"on": True}
    monkeypatch.setattr(ingestion, "fetch_commit_details", details)
    repo_id = repo.id
    try:
        with pytest.raises(RuntimeError):
            await ingestion.backfill_repo_history({}, str(repo_id))
        r = (await db.execute(select(Repo).where(Repo.id == repo_id).execution_options(populate_existing=True))).scalar_one()
        assert r.import_status == "failed" and r.import_total == n and r.import_done == 10  # first batch kept
        stored = (await db.execute(select(Commit.sha).where(Commit.repo_id == repo_id))).scalars().all()
        assert sorted(stored) == sorted(c["id"] for c in remote[:10])
        kept_ids = {str(i) for i in (await db.execute(select(Commit.id).where(Commit.repo_id == repo_id))).scalars()}
        analysis = [e for e in (await db.execute(select(OutboxEvent).where(OutboxEvent.job_name == "analyze_commit"))).scalars()
                    if e.payload_json["args"][0] in kept_ids]
        assert len(analysis) == 10  # analysis queued (and committed) for every kept commit

        fail_now["on"] = False
        fetched.clear()
        result = await ingestion.backfill_repo_history({}, str(repo_id))
        assert result == {"imported": n - 10}
        assert fetched == [c["id"] for c in remote[10:]]  # resumed: nothing re-fetched
        r = (await db.execute(select(Repo).where(Repo.id == repo_id).execution_options(populate_existing=True))).scalar_one()
        assert r.import_status == "done" and r.import_done == r.import_total == n
        assert (await db.execute(select(Commit.sha).where(Commit.repo_id == repo_id))).scalars().all().__len__() == n

        # Onboarding shows the counts.
        admin = _user(workspace, UserRole.OWNER)
        db.add(admin)
        await db.commit()
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            row = next(x for x in (await c.get("/onboarding", headers=_bearer(admin))).json()["repos"] if x["id"] == str(repo_id))
        assert row["import_done"] == row["import_total"] == n
    finally:
        await db.execute(delete(OutboxEvent).where(OutboxEvent.job_name.in_(["analyze_commit", "classify_code_provenance"])))
        await db.commit()
