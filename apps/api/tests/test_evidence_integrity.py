"""Evidence integrity (Phase 6, ADR-0011).

* An executed test result is evidence for exactly one test case: same name and same file. A result from another
  file, or one that fits several cases, is not evidence; a case that passed and failed on the same commit is flaky.
* Every stored v3 verdict records what it was computed from (hashes, never customer content) and is sealed, so an
  edit is detected; the database refuses UPDATE on stored verdicts.
"""
from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db.models import AssuranceProject, ProjectRequirement, RequirementVerification, VerificationShadowResult
from app.verification.v3 import integrity
from app.verification.v3.model import RuntimeObservation
from app.verification.v3.model import TestRunResult as Run
from app.verification.v3.pipeline import verify
from app.verification.v3.tests_analysis import TestReport as Report
from app.verification.v3.tests_analysis import attribute_runs, run_path_matches

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("benchmark_v3_integrity", ROOT / "scripts" / "benchmark_v3.py")
assert _spec and _spec.loader
bench = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench)
CASES = {c["id"]: c for c in json.loads((ROOT / "evals" / "v3" / "dev" / "cases.json").read_text())}
TEST_FILE = "shop/tests/test_coupons.py"


def _bundle(case_id: str, runs: list[Run] | None = None, runtime: list[RuntimeObservation] | None = None):
    b = bench.dev_bundle(CASES[case_id])
    if runs is not None:
        b.test_runs = runs
    if runtime is not None:
        b.runtime = runtime
    return b


def _passing(path: str | None = TEST_FILE) -> list[Run]:
    return [Run("test_expired_coupon_is_rejected", path, "passed"),
            Run("test_valid_coupon_reduces_total_by_percentage", path, "passed")]


@pytest.fixture(autouse=True)
def _no_seal_key(monkeypatch):
    monkeypatch.delenv("VERIFICATION_SEAL_KEY", raising=False)
    monkeypatch.setattr(integrity, "_settings_key", lambda: "")


# --- attribution ------------------------------------------------------------------------------------------------------
def test_supplied_results_for_the_right_file_still_count():
    v = verify(_bundle("DEV-PY-01"))
    assert v.status == "verified" and v.evidence_level == "executed_test"


def test_a_passing_result_from_another_file_is_not_evidence():
    v = verify(_bundle("DEV-PY-01", _passing("shop/tests/test_unrelated.py")))
    assert v.evidence_level != "executed_test"
    assert all(c.test_evidence != "executed_pass" for c in v.criteria)


def test_results_named_by_junit_classname_or_absolute_path_count():
    for path in ("shop.tests.test_coupons", "shop.tests.test_coupons.TestCoupons",
                 "/home/runner/work/repo/repo/shop/tests/test_coupons.py", f"{TEST_FILE}::test_expired_coupon_is_rejected"):
        v = verify(_bundle("DEV-PY-01", _passing(path)))
        assert v.evidence_level == "executed_test", path


def test_a_case_that_passed_and_failed_on_the_same_commit_is_flaky_not_passing():
    runs = [*_passing(), Run("test_expired_coupon_is_rejected", TEST_FILE, "failed")]
    v = verify(_bundle("DEV-PY-01", runs))
    assert v.evidence_level != "executed_test"
    assert any("flaky" in lim for lim in v.limitations)
    assert any("flaky" in g for g in v.gaps)


def test_parametrised_results_combine_and_one_failure_fails_the_case():
    cases = [(TEST_FILE, "test_x")]
    ok = attribute_runs([Run("test_x[a]", TEST_FILE, "passed"), Run("test_x[b]", TEST_FILE, "passed")], cases)
    assert ok == {(TEST_FILE, "test_x"): "passed"}
    bad = attribute_runs([Run("test_x[a]", TEST_FILE, "passed"), Run("test_x[b]", TEST_FILE, "failed")], cases)
    assert bad == {(TEST_FILE, "test_x"): "flaky"}
    only_bad = attribute_runs([Run("test_x[a]", TEST_FILE, "failed")], cases)
    assert only_bad == {(TEST_FILE, "test_x"): "failed"}


def test_a_result_that_fits_several_cases_is_not_counted_for_any():
    cases = [("a/tests/test_api.py", "test_list"), ("b/tests/test_api.py", "test_list")]
    report = Report()
    assert attribute_runs([Run("test_list", None, "passed")], cases, report) == {}
    assert attribute_runs([Run("test_list", "tests/test_api.py", "passed")], cases, report) == {}
    assert len(report.runs_ambiguous) == 2
    assert attribute_runs([Run("test_list", "b/tests/test_api.py", "passed")], cases) == {
        ("b/tests/test_api.py", "test_list"): "passed"}


def test_a_suite_title_that_is_not_a_file_falls_back_to_a_unique_name():
    cases = [("web/src/cart.test.ts", "adds an item"), ("web/src/cart.test.ts", "removes an item")]
    got = attribute_runs([Run("adds an item", "Cart behaviour", "passed")], cases)
    assert got == {("web/src/cart.test.ts", "adds an item"): "passed"}


def test_path_matching_is_by_whole_segments():
    assert run_path_matches("tests.test_coupons", "shop/tests/test_coupons.py")
    assert run_path_matches("com.acme.CouponTest", "src/test/java/com/acme/CouponTest.java")
    assert not run_path_matches("tests/test_coupons_extra.py", "shop/tests/test_coupons.py")
    assert not run_path_matches("x_tests/test_coupons.py", "shop/tests/test_coupons.py")


# --- input manifest --------------------------------------------------------------------------------------------------
def test_inputs_manifest_binds_the_verdict_without_customer_content():
    secret_url = "https://staging.example.test/coupons?token=s3cr3t"
    obs = [RuntimeObservation(0, "pass", "http_probe", target=secret_url, authorized=True, artifact="sha256:" + "a" * 64)]
    v = verify(_bundle("DEV-PY-01", runtime=obs))
    m = v.inputs
    assert m["engine"]["version"] == v.engine_version and len(m["engine"]["code_digest"]) == 64
    assert m["test_runs"]["count"] == 2 and m["runtime"][0]["target_host"] == "staging.example.test"
    blob = json.dumps(m)
    case = CASES["DEV-PY-01"]
    assert "s3cr3t" not in blob and case["diff_text"][:40] not in blob
    assert not any(t[:60] in blob for t in case["snapshot"]["files"].values() if len(t.strip()) >= 20)
    assert case["requirement"]["title"] not in blob


def test_inputs_manifest_changes_with_the_evidence_and_only_with_it():
    a, b = verify(_bundle("DEV-PY-01")), verify(_bundle("DEV-PY-01"))
    assert a.inputs == b.inputs
    c = verify(_bundle("DEV-PY-01", list(reversed(_passing()))))
    assert c.inputs == a.inputs                                   # order of supplied results does not matter
    d = verify(_bundle("DEV-PY-01", [*_passing(), Run("test_other", TEST_FILE, "failed")]))
    assert d.inputs["test_runs"]["sha256"] != a.inputs["test_runs"]["sha256"]


# --- seals -----------------------------------------------------------------------------------------------------------
def test_stored_verdict_seal_detects_any_edit_after_a_json_round_trip():
    stored = json.loads(json.dumps(verify(_bundle("DEV-PY-01")).to_dict()))
    assert stored["integrity"]["keyed"] is False
    assert integrity.verify_seal(stored)[0] == "valid"
    assert integrity.verify_seal(stored, b"k" * 32)[0] == "unverifiable"        # unkeyed seal, key now in force
    for edit in (lambda d: d.update(status="partial"), lambda d: d["criteria"][0].update(test_evidence="none"),
                 lambda d: d["inputs"]["test_runs"].update(count=9), lambda d: d["limitations"].append("x")):
        forged = copy.deepcopy(stored)
        edit(forged)
        assert integrity.verify_seal(forged)[0] == "tampered"
    assert integrity.verify_seal({k: v for k, v in stored.items() if k != "integrity"})[0] == "unsealed"


def test_keyed_seal_cannot_be_recomputed_without_the_key(monkeypatch):
    monkeypatch.setenv("VERIFICATION_SEAL_KEY", "k" * 32)
    stored = json.loads(json.dumps(verify(_bundle("DEV-PY-01")).to_dict()))
    assert stored["integrity"]["keyed"] is True and "k" * 32 not in json.dumps(stored)
    assert integrity.verify_seal(stored) == ("valid", "HMAC-SHA256 matches")
    forged = copy.deepcopy(stored)
    forged["status"] = "verified-by-hand"
    forged["integrity"] = integrity.seal(forged, use_configured_key=False)    # a forger without the key
    assert integrity.verify_seal(forged)[0] == "unverifiable"                   # downgrade to unkeyed is refused
    forged["integrity"] = {**stored["integrity"]}                               # or keeps the old keyed seal
    assert integrity.verify_seal(forged)[0] == "tampered"
    assert integrity.verify_seal(stored, b"another-key-of-the-same-length!!")[0] == "unverifiable"
    monkeypatch.delenv("VERIFICATION_SEAL_KEY")
    assert integrity.verify_seal(stored)[0] == "unverifiable"


# --- the database refuses edits ----------------------------------------------------------------------------------------
@pytest.fixture
async def stored(db, workspace, repo):
    project = AssuranceProject(workspace_id=workspace.id, repo_id=repo.id, name="Integrity project")
    db.add(project)
    await db.flush()
    req = ProjectRequirement(project_id=project.id, key="I1", title="Integrity", description="d")
    db.add(req)
    await db.flush()
    ver = RequirementVerification(requirement_id=req.id, status="partial", method="static_diff_v2",
                                  verdict_details_json={"status": "partial"})
    db.add(ver)
    await db.flush()
    shadow = VerificationShadowResult(workspace_id=workspace.id, requirement_id=req.id,
                                      primary_verification_id=ver.id, engine_version="3", status="partial",
                                      confidence="low", primary_engine_version="2", primary_status="partial",
                                      details_json={"status": "partial"})
    db.add(shadow)
    await db.commit()
    return ver, shadow


async def test_stored_verdicts_cannot_be_updated(db, stored):
    ver_id, shadow_id = stored[0].id, stored[1].id
    with pytest.raises(DBAPIError):
        await db.execute(text("update requirement_verifications set status='verified' where id=:i"), {"i": ver_id})
    await db.rollback()
    with pytest.raises(DBAPIError):
        await db.execute(text("update verification_shadow_results set status='verified' where id=:i"),
                         {"i": shadow_id})
    await db.rollback()


async def test_deleting_a_primary_verdict_still_detaches_its_shadow_row(db, stored):
    ver, shadow = stored
    await db.execute(text("delete from requirement_verifications where id=:i"), {"i": ver.id})
    await db.commit()
    row = (await db.execute(text("select primary_verification_id, status from verification_shadow_results "
                                 "where id=:i"), {"i": shadow.id})).one()
    assert row.primary_verification_id is None and row.status == "partial"


async def test_seal_audit_finds_tampered_and_unsealed_verdicts_per_workspace(db, workspace, other_workspace, repo):
    from app.verification.seal_audit import audit_stored_seals

    sealed = json.loads(json.dumps(verify(_bundle("DEV-PY-01")).to_dict()))
    tampered = copy.deepcopy(sealed)
    tampered["evidence_level"] = "runtime"                     # an edit that upgrades the evidence
    assert tampered != sealed
    unsealed = {k: v for k, v in sealed.items() if k != "integrity"}

    async def requirement(ws):
        project = AssuranceProject(workspace_id=ws.id, repo_id=repo.id, name="Audit")
        db.add(project)
        await db.flush()
        req = ProjectRequirement(project_id=project.id, key="AU", title="Audit", description="d")
        db.add(req)
        await db.flush()
        return req

    def shadow(ws, req, details):
        return VerificationShadowResult(workspace_id=ws.id, requirement_id=req.id, engine_version="3.0.0",
                                        status=details["status"], confidence="low", primary_engine_version="2",
                                        primary_status="partial", details_json=details)

    mine, theirs = await requirement(workspace), await requirement(other_workspace)
    db.add_all([
        shadow(workspace, mine, sealed), shadow(workspace, mine, tampered), shadow(workspace, mine, unsealed),
        RequirementVerification(requirement_id=mine.id, status="verified", method="static_diff_v3",
                                engine_version=sealed["engine_version"], verdict_details_json=sealed),
        RequirementVerification(requirement_id=mine.id, status="partial", method="static_diff_v2",
                                engine_version="2.0.0-alpha.1", verdict_details_json={"status": "partial"}),
        shadow(other_workspace, theirs, tampered),
    ])
    await db.commit()
    audit = (await audit_stored_seals(db, workspace.id)).as_dict()
    assert audit["by_result"] == {"valid": 2, "tampered": 1, "unsealed": 1}
    assert audit["not_v3"] == 1
    assert {p["result"] for p in audit["problems"]} == {"tampered", "unsealed"}
    other = (await audit_stored_seals(db, other_workspace.id)).as_dict()
    assert other["by_result"] == {"tampered": 1}
