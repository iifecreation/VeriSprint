"""ADR-0002 guard: commit messages and file names are claims, never proof.

Regression for baseline finding E1 / acceptance A02: a commit whose message
and file names match a requirement, with no analysed code evidence, used to
come back `verified` (78).
"""
from types import SimpleNamespace

from app.assurance import verify_requirement_against_evidence
from app.db.models import EvidenceKind

REQ = SimpleNamespace(
    title="Stripe checkout payments",
    description="Customers pay for subscriptions with Stripe checkout and webhook confirmation",
    category="billing",
    acceptance_criteria=None,
)
CLAIM_COMMIT = SimpleNamespace(
    id=1,
    sha="a" * 40,
    committed_at=None,
    linked_ticket_key=None,
    message="Implement Stripe checkout payments with webhook confirmation and tests",
    touched_file_paths=["app/payments/stripe_checkout.py", "tests/test_stripe_checkout.py"],
)


def _ev(i: int, kind: EvidenceKind, description: str, path: str) -> SimpleNamespace:
    return SimpleNamespace(id=i, kind=kind, description=description, file_path=path, ticket_key=None)


def test_claim_only_commit_is_never_verified():
    result = verify_requirement_against_evidence(REQ, [CLAIM_COMMIT], [], [])

    assert result.status != "verified"
    assert result.score < 75
    assert any("claims, not proof" in g for g in result.gaps)
    # Test-named files without analysed test evidence earn no test credit.
    assert any("no analysed test change" in g for g in result.gaps)


def test_gap_only_evidence_is_not_proof():
    gap = _ev(1, EvidenceKind.TEST_MISSING, "Stripe checkout webhook handler has no tests", "app/payments/stripe_checkout.py")
    result = verify_requirement_against_evidence(REQ, [CLAIM_COMMIT], [gap], [])

    assert result.status != "verified"


def test_analysed_implementation_and_test_evidence_can_verify():
    evidence = [
        _ev(1, EvidenceKind.SUMMARY,
            "Adds Stripe checkout session creation and subscription webhook confirmation handler",
            "app/payments/stripe_checkout.py"),
        _ev(2, EvidenceKind.TEST_ADDED,
            "Tests Stripe checkout session and webhook confirmation",
            "tests/test_stripe_checkout.py"),
    ]
    result = verify_requirement_against_evidence(REQ, [CLAIM_COMMIT], evidence, [])

    assert result.status == "verified"
    assert result.evidence_item_ids == ["1", "2"]
