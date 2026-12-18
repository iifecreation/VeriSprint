"""Engine v3 in the application: context loading, adapter, shadow mode, advisory guard, eval tooling."""
from __future__ import annotations

import importlib.util
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.config import Settings
from app.db.models import Commit, User, UserRole, VerificationShadowResult
from app.integrations.github_client import format_file_patches
from app.verification.v3.adapter import build_bundle, to_legacy, verify_requirement_v3
from app.verification.v3.changes import parse_diff
from app.verification.v3.context import load_snapshot, select_context_paths
from app.verification.v3.model import RepoSnapshot

ROOT = Path(__file__).resolve().parent.parent


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


# --- repository context -------------------------------------------------------------------------
TREE = ["app/views.py", "app/urls.py", "app/settings.py", "app/models.py", "app/other/deep.py",
        "tests/test_views.py", "tests/test_unrelated.py", "requirements.txt", "node_modules/x/index.js",
        "docs/readme.md"]


def test_context_selection_prioritises_wiring_config_manifests_and_related_tests():
    paths, complete = select_context_paths(TREE, ["app/views.py"], max_files=50)
    assert paths[0] == "app/views.py"
    for must in ("app/urls.py", "app/settings.py", "requirements.txt", "tests/test_views.py"):
        assert must in paths
    assert "node_modules/x/index.js" not in paths
    assert complete              # every relevant file fits in the budget, so all are taken
    paths_small, complete_small = select_context_paths(TREE, ["app/views.py"], max_files=2)
    assert len(paths_small) == 2 and not complete_small


def test_context_selection_fetches_callers_named_after_the_changed_module():
    tree = ["config/urls.py", "requirements.txt"] + [f"domain/m{i}/services.py" for i in range(300)] + \
        [f"api/m{i}_views.py" for i in range(300)] + ["domain/billing/services.py", "api/billing_views.py",
                                                       "api/invoices_views.py"]
    paths, complete = select_context_paths(tree, ["domain/billing/services.py"], max_files=20)
    assert "api/billing_views.py" in paths and "config/urls.py" in paths
    assert "api/invoices_views.py" not in paths and not complete


def _tarball(entries: dict[str, bytes], links: dict[str, str] | None = None) -> bytes:
    import io
    import tarfile
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in entries.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for name, target in (links or {}).items():
            info = tarfile.TarInfo(name)
            info.type = tarfile.SYMTYPE
            info.linkname = target
            tar.addfile(info)
    return buf.getvalue()


def test_archive_snapshot_reads_the_whole_repository_in_memory_and_ignores_unsafe_entries():
    from app.verification.v3.context import load_archive_snapshot
    data = _tarball({"acme-shop-abc123/app/views.py": b"def f():\n    return 1\n",
                     "acme-shop-abc123/app/urls.py": b"from app.views import f\n",
                     "acme-shop-abc123/node_modules/x/index.js": b"module.exports = 1\n",
                     "acme-shop-abc123/docs/logo.png": b"\x89PNG\x00\x00",
                     "acme-shop-abc123/../escape.py": b"x = 1\n"},
                    links={"acme-shop-abc123/app/secret.py": "/etc/passwd"})
    snap = load_archive_snapshot(data, revision="abc123", max_files=100)
    assert snap is not None and snap.complete
    assert set(snap.files) == {"app/views.py", "app/urls.py"}           # no vendored, binary, link or ../ entry
    assert "app/secret.py" not in snap.all_paths
    binary_source = _tarball({"r/app/blob.py": b"\x00\x01binary"})
    assert not load_archive_snapshot(binary_source, revision="r", max_files=10).complete
    many = _tarball({f"r/app/m{i}.py": b"x = 1\n" for i in range(11)})
    assert load_archive_snapshot(many, revision="r", max_files=10) is None   # over the limit: fall back
    assert load_archive_snapshot(b"not a tarball", revision="r", max_files=10) is None


def test_snapshot_failures_degrade_to_incomplete_never_fabricated():
    snap = load_snapshot(list_tree=lambda: TREE, read_file=lambda p: None if p == "app/urls.py" else "x = 1\n",
                         touched=["app/views.py"], max_files=50, revision="abc")
    assert "app/urls.py" not in snap.files and not snap.complete

    def boom():
        raise RuntimeError("rate limited")
    snap = load_snapshot(list_tree=boom, read_file=lambda p: "", touched=["a.py"], max_files=5, revision="abc")
    assert snap.files == {} and not snap.complete


def test_github_patches_keep_file_headers_and_mark_omitted_content():
    files = [SimpleNamespace(filename="app/a.py", status="modified", patch="@@ -1 +1 @@\n-x = 1\n+x = 2"),
             SimpleNamespace(filename="app/new.py", status="added", patch="@@ -0,0 +1 @@\n+y = 1"),
             SimpleNamespace(filename="logo.png", status="modified", patch=None)]
    diff = format_file_patches(files)
    cs = parse_diff(diff)
    assert [f.path for f in cs.files] == ["app/a.py", "app/new.py", "logo.png"]
    assert cs.files[1].new_file
    assert cs.truncated


# --- adapter ------------------------------------------------------------------------------------
class _Provider:
    def __init__(self, diff: str, files: dict[str, str], fail: bool = False):
        self.diff, self.files, self.fail = diff, files, fail

    def combined_diff(self, base, head):
        if self.fail:
            raise RuntimeError("github down")
        return self.diff

    def snapshot(self, head, touched):
        return RepoSnapshot(files=self.files, complete=True, revision=head)


REQ = SimpleNamespace(title="Health check", description="", category="general",
                      acceptance_criteria=["GET /health returns ok"])


def test_provider_failure_falls_back_to_stored_diffs_without_repository_context():
    commits = [SimpleNamespace(sha="b", message="m", raw_diff_object_key="k2"),
               SimpleNamespace(sha="a", message="m", raw_diff_object_key=None)]
    b = build_bundle(REQ, commits, [], provider=_Provider("", {}, fail=True),
                     diff_loader=lambda k: "diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n@@ -1 +1 @@\n-a\n+b\n")
    assert b.diff_text and not b.snapshot.complete
    assert b.diff_complete is False     # one commit had no stored diff
    assert b.claims == ["m", "m"]


def test_legacy_mapping_keeps_blocked_visible_as_inconclusive():
    run = verify_requirement_v3(REQ, [], [], provider=None, diff_loader=lambda k: "", history_nonempty=False)
    assert run.verdict.status == "inconclusive"
    v = run.verdict
    v.status = "blocked"
    legacy = to_legacy(v)
    assert legacy.status == "inconclusive" and "[blocked; advisory]" in legacy.rationale and legacy.score == 0


def test_enforcement_cannot_be_enabled_by_configuration():
    assert Settings().verification_enforcement == "advisory"
    with pytest.raises(ValueError):
        Settings(VERIFICATION_ENFORCEMENT="enforced")
    with pytest.raises(ValueError):
        Settings(VERIFICATION_ENGINE_VERSION="v4")


# --- eval tooling -------------------------------------------------------------------------------
def test_dev_corpus_regression_has_no_false_approvals_and_survives_faults():
    """Regression guard on the designer-labelled dev corpus (not a quality claim; see ADR-0008)."""
    bench = _load("benchmark_v3")
    rep = bench.run("dev", use_ai=False, max_usd=0.0, faults=True)
    allm = rep["metrics"]["all"]
    assert allm["false_approvals"]["count"] == 0
    assert allm["false_approvals_critical"]["count"] == 0
    assert rep["failure_handling"]["verified_under_fault"] == []
    assert rep["citations"]["rate"] == 1.0
    assert rep["release_gate"] == "NOT_RELEASE_GATE"


def test_release_gate_scoring_fails_closed():
    gate = _load("v3_release_gate")
    labels = {f"c{i}": {"verdict": "verified" if i < 50 else "partial", "critical": i >= 100} for i in range(200)}
    preds = {k: v["verdict"] for k, v in labels.items()}
    extra = {"citations": [100, 100], "satisfied_supported": [10, 10], "verified_under_fault": []}
    assert gate.evaluate(preds, labels, extra)["passed"]
    preds["c150"] = "verified"      # one critical false approval
    rep = gate.evaluate(preds, labels, extra)
    assert not rep["passed"] and not rep["gates"]["critical_false_approvals"][1]
    never = {k: ("partial" if v == "verified" else v) for k, v in preds.items()}
    never["c150"] = "partial"
    rep = gate.evaluate(never, labels, extra)    # refusing to verify anything avoids false approvals...
    assert rep["gates"]["critical_false_approvals"][1] and not rep["gates"]["verified_recall"][1]
    assert not rep["passed"]                     # ...but must not pass
    few_crit = {k: {**v, "critical": k in {f"c{i}" for i in range(100, 179)}} for k, v in labels.items()}
    ok_preds = {k: v["verdict"] for k, v in few_crit.items()}
    rep = gate.evaluate(ok_preds, few_crit, extra)   # 79 critical negatives cannot reach a 5% bound
    assert not rep["gates"]["critical_negative_labels"][1] and not rep["passed"]
    small = {k: labels[k] for k in list(labels)[:20]}
    assert not gate.evaluate({k: preds[k] for k in small}, small, extra)["passed"]


def test_citation_audit_is_blind_to_engine_relevance_and_fails_closed():
    gate = _load("v3_release_gate")
    pred = {"predictions": {"a": "verified", "b": "partial"}, "evidence": [
        {"case_id": "a", "criterion_index": 0, "criterion": "Exports include totals", "engine_relevance": "relevant",
         "lines": [{"path": "x.py", "line": 3, "snippet": "rows.total", "role": "implementation",
                    "engine_relevance": "relevant"},
                   {"path": "x.py", "line": 1, "snippet": "import csv", "role": "implementation",
                    "engine_relevance": "irrelevant"}]},
        {"case_id": "b", "criterion_index": 0, "criterion": "not in a verified case", "engine_relevance": "relevant",
         "lines": []}]}
    rows = gate.audit_rows(pred)
    assert {r["case_id"] for r in rows} == {"a"}                       # only criteria behind a `verified`
    assert all("engine_relevance" not in r and r["answer"] == "" for r in rows)   # reviewer cannot see engine labels
    assert not gate.score_audit(pred, None)["verified_evidence_relevance"][1]       # no audit: gate fails

    def answer(crit, l3, l1):
        out = []
        for r in rows:
            a = crit if r["row"] == "criterion" else (l3 if r["line"] == 3 else l1)
            out.append({**r, "line": str(r["line"]), "criterion_index": str(r["criterion_index"]), "answer": a})
        return out

    ok = gate.score_audit(pred, answer("yes", "yes", "no"))
    assert ok["verified_evidence_relevance"][1]
    assert ok["line_relevance_precision_diag"][0] == 1.0 and ok["line_relevance_recall_diag"][0] == 1.0
    bad = gate.score_audit(pred, answer("no", "no", "no"))           # reviewer: the evidence does not show it
    assert not bad["verified_evidence_relevance"][1] and bad["line_relevance_precision_diag"][0] == 0.0
    assert not gate.score_audit(pred, [r for r in answer("yes", "yes", "no") if r["row"] == "line"])[
        "verified_evidence_relevance"][1]                             # an unaudited criterion fails


def _capture_jobs(monkeypatch) -> list[tuple]:
    """Jobs the outbox would hand to Redis. `_run_jobs` then runs them the way a worker would."""
    from app.queue import outbox
    jobs: list[tuple] = []

    async def fake(name, *args, **kwargs):
        jobs.append((name, args, kwargs))
    monkeypatch.setattr(outbox, "enqueue", fake)
    return jobs


async def _run_shadow_jobs(jobs: list[tuple]) -> list[dict]:
    from app.verification.pilot import JOB, run_shadow_verifications
    return [await run_shadow_verifications(None, *args) for name, args, _ in jobs if name == JOB]


# --- router: shadow mode ------------------------------------------------------------------------
async def test_shadow_mode_records_v3_without_changing_the_customer_verdict(db, workspace, repo, monkeypatch):
    from conftest import confirm_draft_baseline

    from app import config as app_config
    from app.routers.assurance import create_assurance_project, get_assurance_project, verify_assurance_project
    from app.schemas import AssuranceProjectCreate
    from app.verification.v3 import service as v3_service

    base = app_config.get_settings()
    shadow_cfg = base.model_copy(update={"verification_v3_shadow": True,
                                         "verification_v3_pilot_workspaces": str(workspace.id)})
    jobs = _capture_jobs(monkeypatch)
    monkeypatch.setattr(app_config, "get_settings", lambda: shadow_cfg)
    diff = ("diff --git a/app/views.py b/app/views.py\n--- /dev/null\n+++ b/app/views.py\n@@ -0,0 +1,2 @@\n"
            "+def register(request):\n+    raise NotImplementedError\n")
    monkeypatch.setattr(v3_service, "provider_for", lambda *a, **k: _Provider(diff, {"app/views.py":
                        "def register(request):\n    raise NotImplementedError\n"}))

    user = User(workspace_id=workspace.id, email="shadow@example.com", role=UserRole.WORKSPACE_ADMIN)
    db.add(user)
    db.add(Commit(repo_id=repo.id, sha="9" * 40, author_github_login="a", message="Implement user registration",
                  committed_at=datetime.now(UTC) - timedelta(hours=1), raw_diff_object_key="missing-key",
                  touched_file_paths=["app/views.py"]))
    await db.commit()
    created = await create_assurance_project(
        payload=AssuranceProjectCreate(repo_id=repo.id, name="Shadow", spec_markdown="- User registration: sign up"),
        user=user, db=db)
    await confirm_draft_baseline(db, created.id, user)
    await get_assurance_project(project_id=created.id, user=user, db=db)
    out = await verify_assurance_project(project_id=created.id, user=user, db=db)

    primary = out.requirements[0].latest_verification
    assert primary is not None and primary.method == "static_evidence"     # v1 still decides what customers see
    assert primary.evidence_level == "unassessed" and primary.criteria_evidence == []   # v1 grades no evidence
    assert [r["recorded"] for r in await _run_shadow_jobs(jobs)] == [1]
    rows = (await db.execute(select(VerificationShadowResult).where(
        VerificationShadowResult.workspace_id == workspace.id))).scalars().all()
    assert len(rows) == 1
    row = rows[0]
    assert row.engine_version.startswith("3.") and row.status != "verified"
    assert row.primary_status == primary.status and row.primary_verification_id is not None
    assert row.details_json["enforcement"] == "advisory"


async def test_v3_primary_reports_evidence_level_and_review_need_through_the_api(db, workspace, repo, monkeypatch):
    from conftest import confirm_draft_baseline

    from app import config as app_config
    from app.routers.assurance import create_assurance_project, get_assurance_project, verify_assurance_project
    from app.schemas import AssuranceProjectCreate
    from app.verification.v3 import service as v3_service

    base = app_config.get_settings()
    monkeypatch.setattr(app_config, "get_settings", lambda: base.model_copy(update={"verification_engine_version": "v3"}))
    diff = ("diff --git a/app/views.py b/app/views.py\n--- /dev/null\n+++ b/app/views.py\n@@ -0,0 +1,2 @@\n"
            "+def register(request):\n+    raise NotImplementedError\n")
    monkeypatch.setattr(v3_service, "provider_for", lambda *a, **k: _Provider(diff, {"app/views.py":
                        "def register(request):\n    raise NotImplementedError\n"}))
    user = User(workspace_id=workspace.id, email="v3@example.com", role=UserRole.WORKSPACE_ADMIN)
    db.add(user)
    db.add(Commit(repo_id=repo.id, sha="8" * 40, author_github_login="a", message="Implement user registration",
                  committed_at=datetime.now(UTC) - timedelta(hours=1), raw_diff_object_key="missing-key",
                  touched_file_paths=["app/views.py"]))
    await db.commit()
    created = await create_assurance_project(
        payload=AssuranceProjectCreate(repo_id=repo.id, name="V3", spec_markdown=(
            "- User registration: Registering with an email and password creates a user account")),
        user=user, db=db)
    await confirm_draft_baseline(db, created.id, user)
    await verify_assurance_project(project_id=created.id, user=user, db=db)
    out = await get_assurance_project(project_id=created.id, user=user, db=db)

    ver = out.requirements[0].latest_verification
    assert ver is not None and ver.engine_version and ver.engine_version.startswith("3.")
    assert ver.status != "verified"
    assert ver.evidence_level == "none"          # a stub is not evidence of any level
    assert ver.criteria_evidence and all(c.evidence_level == "none" for c in ver.criteria_evidence)


# --- every caller uses the same engine selection (engine_select.EngineRunner) ----------------------------------
_STUB_DIFF = ("diff --git a/app/views.py b/app/views.py\n--- /dev/null\n+++ b/app/views.py\n@@ -0,0 +1,2 @@\n"
              "+def register(request):\n+    raise NotImplementedError\n")
_STUB_FILES = {"app/views.py": "def register(request):\n    raise NotImplementedError\n"}


def _use_engine(monkeypatch, **update):
    from app import config as app_config
    from app.verification.v3 import service as v3_service
    cfg = app_config.get_settings().model_copy(update=update)
    monkeypatch.setattr(app_config, "get_settings", lambda: cfg)
    monkeypatch.setattr(v3_service, "provider_for", lambda *a, **k: _Provider(_STUB_DIFF, _STUB_FILES))


async def _stub_commit(db, repo, sha: str):
    db.add(Commit(repo_id=repo.id, sha=sha * 40, author_github_login="a", message="Implement user registration",
                  committed_at=datetime.now(UTC) - timedelta(hours=1), raw_diff_object_key="missing-key",
                  touched_file_paths=["app/views.py"]))
    await db.commit()


async def test_mcp_submit_claim_uses_the_configured_engine(db, workspace, repo, monkeypatch):
    from uuid import uuid4

    from app.auth.security import hash_api_token
    from app.db.models import AssuranceProject, ProjectRequirement, RequirementVerification
    from app.mcp_server import submit_claim

    _use_engine(monkeypatch, verification_engine_version="v3")
    token = f"mcp-v3-{uuid4().hex}"
    workspace.mcp_token_hash = hash_api_token(token)
    await _stub_commit(db, repo, "7")
    out = await submit_claim(workspace_token=token, repo_full_name=repo.full_name, claim_title="User registration",
                             claim_description="Registering with an email and password creates a user account")
    assert out["status"] != "verified"
    req = (await db.execute(select(ProjectRequirement).join(AssuranceProject).where(
        AssuranceProject.workspace_id == workspace.id, ProjectRequirement.title == "User registration"))).scalars().one()
    row = (await db.execute(select(RequirementVerification).where(RequirementVerification.requirement_id == req.id))
           ).scalars().one()
    assert row.engine_version.startswith("3.") and row.method == "evidence_v3"
    assert row.verdict_details_json["enforcement"] == "advisory"


async def test_pr_check_uses_the_configured_engine_and_never_shadows(db, workspace, repo, monkeypatch):
    from uuid import uuid4

    from app.auth.security import hash_api_token
    from app.routers.assurance import agent_assurance_check
    from app.schemas import AgentCheckRequest

    _use_engine(monkeypatch, verification_engine_version="v3")
    token = f"agent-v3-{uuid4().hex}"
    workspace.mcp_token_hash = hash_api_token(token)
    await _stub_commit(db, repo, "6")
    out = await agent_assurance_check(
        payload=AgentCheckRequest(repo_full_name=repo.full_name,
                                  claims=["Registering with an email and password creates a user account"]),
        x_verisprint_token=token, db=db)
    claim = out.claim_results[0]
    assert claim.method == "evidence_v3" and claim.status != "verified" and out.passed is False

    jobs = _capture_jobs(monkeypatch)
    _use_engine(monkeypatch, verification_v3_shadow=True,        # v1 primary + shadow: claims are not stored,
                verification_v3_pilot_workspaces=str(workspace.id))
    await agent_assurance_check(                                   # so nothing may be shadowed
        payload=AgentCheckRequest(repo_full_name=repo.full_name, claims=["User registration"]),
        x_verisprint_token=token, db=db)
    assert jobs == []
    assert not (await db.execute(select(VerificationShadowResult).where(
        VerificationShadowResult.workspace_id == workspace.id))).scalars().all()


async def test_push_reverify_worker_uses_the_configured_engine_and_shadow(db, workspace, repo, monkeypatch):
    from conftest import confirm_draft_baseline

    from app.db.models import ProjectRequirement, RequirementVerification
    from app.routers.assurance import create_assurance_project
    from app.schemas import AssuranceProjectCreate
    from app.workers.assurance import reverify_repo_assurance_projects

    user = User(workspace_id=workspace.id, email="push-v3@example.com", role=UserRole.WORKSPACE_ADMIN)
    db.add(user)
    await db.commit()
    created = await create_assurance_project(
        payload=AssuranceProjectCreate(repo_id=repo.id, name="Push", spec_markdown=(
            "- User registration: Registering with an email and password creates a user account")),
        user=user, db=db)
    await confirm_draft_baseline(db, created.id, user)
    await _stub_commit(db, repo, "5")
    req_ids = select(ProjectRequirement.id).where(ProjectRequirement.project_id == created.id)
    repo_id = str(repo.id)            # read before expire_all(): an expired attribute cannot lazy-load here

    jobs = _capture_jobs(monkeypatch)
    _use_engine(monkeypatch, verification_v3_shadow=True, verification_v3_pilot_workspaces=str(workspace.id))
    await reverify_repo_assurance_projects(None, repo_id, revision="push-1")
    await _run_shadow_jobs(jobs)
    db.expire_all()
    rows = (await db.execute(select(RequirementVerification).where(
        RequirementVerification.requirement_id.in_(req_ids)))).scalars().all()
    shadows = (await db.execute(select(VerificationShadowResult).where(
        VerificationShadowResult.requirement_id.in_(req_ids)))).scalars().all()
    assert rows and all(r.method != "evidence_v3" for r in rows)             # v1 still primary
    assert len(shadows) == len(rows) and all(s.status != "verified" for s in shadows)

    _use_engine(monkeypatch, verification_engine_version="v3")
    await reverify_repo_assurance_projects(None, repo_id, revision="push-2")   # new push: not deduplicated
    db.expire_all()
    latest = (await db.execute(select(RequirementVerification).where(
        RequirementVerification.requirement_id.in_(req_ids))
        .order_by(RequirementVerification.verified_at.desc()))).scalars().first()
    assert latest is not None and latest.engine_version.startswith("3.") and latest.status != "verified"


# --- runtime-runner results as evidence (runtime_evidence.py, ADR-0009) --------------------------------------
def _dev_case(case_id: str = "DEV-PY-01") -> dict:
    import json
    data = json.loads((Path(__file__).resolve().parents[1] / "evals" / "v3" / "dev" / "cases.json").read_text())
    return next(c for c in (data if isinstance(data, list) else data["cases"]) if c["id"] == case_id)


_COUPON_SPEC = ("- Coupon codes at checkout: Shoppers can apply a coupon code at checkout to reduce the order total.\n"
                "  - An expired coupon code is rejected with an error\n"
                "  - A valid coupon reduces the order total by its percentage\n")
_HEAD = "c0" * 20


async def _coupon_project(db, workspace, repo, monkeypatch):
    from conftest import confirm_draft_baseline

    from app import config as app_config
    from app.db.models import ProjectRequirement
    from app.routers.assurance import create_assurance_project
    from app.schemas import AssuranceProjectCreate
    from app.verification.v3 import service as v3_service

    case = _dev_case()
    cfg = app_config.get_settings().model_copy(update={"verification_engine_version": "v3"})
    monkeypatch.setattr(app_config, "get_settings", lambda: cfg)
    monkeypatch.setattr(v3_service, "provider_for",
                        lambda *a, **k: _Provider(case["diff_text"], case["snapshot"]["files"]))
    user = User(workspace_id=workspace.id, email="runtime-ev@example.com", role=UserRole.WORKSPACE_ADMIN)
    db.add(user)
    db.add(Commit(repo_id=repo.id, sha=_HEAD, author_github_login="a", message="Add coupon codes at checkout",
                  committed_at=datetime.now(UTC) - timedelta(hours=1), raw_diff_object_key="missing-key",
                  touched_file_paths=["shop/coupons.py"]))
    await db.commit()
    created = await create_assurance_project(
        payload=AssuranceProjectCreate(repo_id=repo.id, name="Coupons", spec_markdown=_COUPON_SPEC), user=user, db=db)
    await confirm_draft_baseline(db, created.id, user)
    req = (await db.execute(select(ProjectRequirement).where(ProjectRequirement.project_id == created.id))
           ).scalars().one()
    assert len(req.acceptance_criteria or []) == 2
    return case, user, created, req


def _job(workspace, repo, created, **kw):
    from app.db.models import RuntimeJob
    base = {"workspace_id": workspace.id, "repo_id": repo.id, "project_id": created.id, "commit_sha": _HEAD,
            "target_kind": "tests", "state": "completed", "spec_json": {}, "vcpus": 1, "memory_mb": 512,
            "disk_mb": 1024, "wall_clock_seconds": 60, "egress_allowlist": [], "secret_names": [],
            "cleanup_status": "confirmed", "cleanup_attempts": 1, "artifact_hashes": ["a" * 64],
            "test_results_json": [], "observations_json": [], "finished_at": datetime.now(UTC)}
    return RuntimeJob(**{**base, **kw})


async def _verify(db, created, user):
    from app.routers.assurance import get_assurance_project, verify_assurance_project
    await verify_assurance_project(project_id=created.id, user=user, db=db)
    return (await get_assurance_project(project_id=created.id, user=user, db=db)).requirements[0].latest_verification


async def test_executed_tests_from_the_runner_raise_evidence_to_test_executed(db, workspace, repo, monkeypatch):
    case, user, created, _ = await _coupon_project(db, workspace, repo, monkeypatch)
    before = await _verify(db, created, user)
    assert before.evidence_level != "executed_test"

    runs = [{**r, "source": "runtime_runner", "artifact": "a" * 64} for r in case["test_runs"]]
    db.add(_job(workspace, repo, created, commit_sha="d1" * 20, test_results_json=runs))   # another commit
    db.add(_job(workspace, repo, created, state="running", test_results_json=runs))         # not finished
    await db.commit()
    assert (await _verify(db, created, user)).evidence_level != "executed_test"

    db.add(_job(workspace, repo, created, test_results_json=runs))
    await db.commit()
    after = await _verify(db, created, user)
    assert after.status == "verified" and after.evidence_level == "executed_test"


async def test_a_failing_runtime_check_linked_to_a_criterion_contradicts_it(db, workspace, repo, monkeypatch):
    case, user, created, req = await _coupon_project(db, workspace, repo, monkeypatch)
    runs = [{**r, "source": "runtime_runner"} for r in case["test_runs"]]
    fail = {"requirement_id": str(req.id), "criterion_index": 1, "result": "fail", "method": "http_probe POST /cart",
            "target": "sandbox://job/cart", "authorized": True, "artifact": "b" * 64,
            "detail": "expected HTTP 200, got 500."}
    db.add(_job(workspace, repo, created, test_results_json=runs))
    await db.commit()
    assert (await _verify(db, created, user)).status == "verified"
    # The same failure without a requirement link is not evidence for this requirement.
    db.add(_job(workspace, repo, created, target_kind="http", artifact_hashes=["b" * 64], target_authorized=True,
                observations_json=[{**fail, "requirement_id": None}]))
    await db.commit()
    assert (await _verify(db, created, user)).status == "verified"
    db.add(_job(workspace, repo, created, target_kind="http", artifact_hashes=["b" * 64], target_authorized=True,
                observations_json=[fail]))
    await db.commit()
    assert (await _verify(db, created, user)).status == "contradicted"


async def test_runtime_passes_need_a_live_target_and_a_recorded_artifact(db, workspace, repo):
    from app.db.models import RuntimeTestTarget
    from app.verification.runtime_evidence import load_runtime_evidence

    rid = "11111111-1111-1111-1111-111111111111"
    target = RuntimeTestTarget(workspace_id=workspace.id, label="staging", base_url="https://staging.example.com")
    db.add(target)
    await db.flush()
    ok = {"requirement_id": rid, "criterion_index": 0, "result": "pass", "method": "playwright",
          "target": "https://staging.example.com/", "authorized": True, "artifact": "c" * 64, "detail": "ok"}
    db.add(_job(workspace, repo, SimpleNamespace(id=None), target_kind="browser", target_id=target.id,
                target_url=target.base_url, target_authorized=True, artifact_hashes=["c" * 64],
                observations_json=[ok, {**ok, "artifact": "f" * 64}, {**ok, "requirement_id": None}]))
    await db.commit()

    ev = await load_runtime_evidence(db, workspace_id=workspace.id, repo_id=repo.id, commit_sha=_HEAD)
    good, forged = ev.for_requirement(rid)
    assert good.authorized and good.artifact == "c" * 64
    assert forged.artifact is None                       # hash the API never recorded for this job: dropped
    assert ev.unlinked_observations == 1 and ev.for_requirement(None) == []

    target.revoked_at = datetime.now(UTC)
    await db.commit()
    ev = await load_runtime_evidence(db, workspace_id=workspace.id, repo_id=repo.id, commit_sha=_HEAD)
    assert not any(o.authorized for o in ev.for_requirement(rid))     # revoked since: no longer authorized
    assert (await load_runtime_evidence(db, workspace_id=workspace.id, repo_id=repo.id,
                                        commit_sha="e" * 40)).for_requirement(rid) == []
