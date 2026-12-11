"""A04: a 14-line placeholder backend is never verified, and the verdict
names the file and line that give it away."""
from datetime import UTC, datetime
from uuid import uuid4

from app.db.models import Commit, EvidenceItem, EvidenceKind, User, UserRole
from app.integrations.object_storage import delete_raw_diff, put_raw_diff
from app.routers.assurance import audit_assurance_project, create_assurance_project, verify_assurance_project
from app.schemas import AssuranceProjectCreate
from app.static_auditor import scan_unified_diff

from conftest import confirm_draft_baseline, unique_int


def _diff(path: str, body: str) -> str:
    lines = body.strip("\n").splitlines()
    return f"diff --git a/{path} b/{path}\n--- /dev/null\n+++ b/{path}\n@@ -0,0 +1,{len(lines)} @@\n" + "".join(
        f"+{ln}\n" for ln in lines)


PY_PLACEHOLDER = _diff("app/api/refunds.py", '''
from fastapi import APIRouter

router = APIRouter()


@router.post("/refunds")
async def create_refund(order_id: str, amount: int):
    """Refund an order through Stripe."""
    return {
        "id": "re_1234567890",
        "status": "succeeded",
        "order_id": order_id,
        "amount": amount,
    }
''')

JS_PLACEHOLDER = _diff("src/routes/refunds.js", '''
const express = require("express");
const router = express.Router();

// Refund an order through Stripe
router.post("/refunds", async (req, res) => {
  const { orderId, amount } = req.body;
  res.json({
    id: "re_1234567890",
    status: "succeeded",
    orderId,
    amount,
  });
});
module.exports = router;
''')


def test_fixed_response_handlers_are_flagged_with_file_and_line():
    for diff, path, line in ((PY_PLACEHOLDER, "app/api/refunds.py", 9), (JS_PLACEHOLDER, "src/routes/refunds.js", 7)):
        assert len(diff.splitlines()) == 4 + 14
        found = [f for f in scan_unified_diff(diff, "abc1234def") if f.title.startswith("Handler returns a fixed response")]
        assert len(found) == 1, path
        f = found[0]
        assert (f.category, f.severity, f.file_path, f.evidence_ref) == ("placeholder_mock", "high", path, f"abc1234:L{line}")
        assert f"{path}:{line} returns literal data" in f.description
        assert "mentions Stripe, but never calls it" in f.description


def test_real_handlers_health_checks_and_tests_are_not_flagged():
    real = _diff("app/api/refunds.py", '''
@router.post("/refunds")
async def create_refund(order_id: str, amount: int):
    refund = stripe.Refund.create(payment_intent=order.intent_id, amount=amount)
    return {"id": refund.id, "status": "succeeded"}
''')
    health = _diff("app/api/health.py", '''
@router.get("/health")
def health():
    return {"status": "ok"}
''')
    in_test = PY_PLACEHOLDER.replace("app/api/refunds.py", "tests/test_refunds.py")
    for diff in (real, health, in_test):
        assert not [f for f in scan_unified_diff(diff, "abc1234def") if f.category == "placeholder_mock"]


async def test_placeholder_backend_is_not_verified_and_cites_the_line(db, workspace, repo):
    owner = User(workspace_id=workspace.id, email=f"a04-{unique_int()}@example.com", role=UserRole.OWNER)
    db.add(owner)
    await db.commit()
    project = await create_assurance_project(payload=AssuranceProjectCreate(
        repo_id=repo.id, name="Refunds milestone",
        spec_markdown="# Spec\n\n- Stripe refunds for orders\n  - A refund calls Stripe with the order amount\n"
                      "  - The order status becomes refunded\n"), user=owner, db=db)
    pid = project.id
    await confirm_draft_baseline(db, pid, owner)

    key = f"test/a04/{uuid4().hex}.diff"
    put_raw_diff(key, PY_PLACEHOLDER)
    try:
        commit = Commit(repo_id=repo.id, sha="a04" + uuid4().hex[:37], author_github_login="dev",
                        message="Add Stripe refunds endpoint", raw_diff_object_key=key, committed_at=datetime.now(UTC),
                        touched_file_paths=["app/api/refunds.py"])
        db.add(commit)
        await db.flush()
        # What an analysis pipeline would plausibly say about this commit.
        db.add(EvidenceItem(commit_id=commit.id, kind=EvidenceKind.SUMMARY, file_path="app/api/refunds.py",
                            metadata_json={}, description="Adds POST /refunds that refunds an order through Stripe"))
        await db.commit()
        sha7 = commit.sha[:7]

        audited = await audit_assurance_project(project_id=pid, user=owner, db=db)
        finding = next(f for f in audited.findings if f.title.startswith("Handler returns a fixed response"))
        assert (finding.file_path, finding.evidence_ref) == ("app/api/refunds.py", f"{sha7}:L9")

        detail = await verify_assurance_project(project_id=pid, user=owner, db=db)
        result = detail.requirements[0].latest_verification
        assert result.status in ("partial", "missing", "contradicted") and result.status != "verified"
        assert any(f"app/api/refunds.py at {sha7}:L9" in g and "fixed response" in g for g in result.gaps)
    finally:
        delete_raw_diff(key)
