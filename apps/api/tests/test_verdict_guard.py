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


def test_claim_only_match_is_inconclusive_with_zero_score():
    result = verify_requirement_against_evidence(REQ, [CLAIM_COMMIT], [], [])
    assert result.status == "inconclusive" and result.score == 0


def test_stub_only_implementation_is_contradicted():
    stub = _ev(1, EvidenceKind.TODO_FOUND, "Stripe checkout webhook handler raises NotImplementedError",
               "app/payments/stripe_checkout.py")
    result = verify_requirement_against_evidence(REQ, [CLAIM_COMMIT], [stub], [])
    assert result.status == "contradicted" and result.confidence_band == "high"


def test_real_work_plus_todo_is_partial_never_verified():
    evidence = [
        _ev(1, EvidenceKind.SUMMARY, "Adds Stripe checkout session creation", "app/payments/stripe_checkout.py"),
        _ev(2, EvidenceKind.TEST_ADDED, "Tests Stripe checkout session", "tests/test_stripe_checkout.py"),
        _ev(3, EvidenceKind.TODO_FOUND, "TODO: Stripe webhook confirmation", "app/payments/stripe_checkout.py"),
    ]
    assert verify_requirement_against_evidence(REQ, [CLAIM_COMMIT], evidence, []).status == "partial"


def test_open_placeholder_finding_on_the_only_matched_file_contradicts():
    gap = _ev(1, EvidenceKind.TEST_MISSING, "Stripe checkout webhook handler has no tests", "app/payments/stripe_checkout.py")
    finding = SimpleNamespace(category="placeholder_mock", severity="high", file_path="app/payments/stripe_checkout.py")
    assert verify_requirement_against_evidence(REQ, [CLAIM_COMMIT], [gap], [], [finding]).status == "contradicted"
    low = SimpleNamespace(category="placeholder_mock", severity="low", file_path="app/payments/stripe_checkout.py")
    assert verify_requirement_against_evidence(REQ, [CLAIM_COMMIT], [gap], [], [low]).status == "inconclusive"


def test_every_acceptance_criterion_needs_proof_and_the_score_shows_its_formula():
    req = SimpleNamespace(title=REQ.title, description=REQ.description, category="billing", acceptance_criteria=[
        "Checkout session is created for the selected plan",
        "Webhook confirmation activates the subscription",
        "Refunds reverse the charge",
    ])
    evidence = [
        _ev(1, EvidenceKind.SUMMARY, "Creates Stripe checkout session for the selected plan", "app/payments/stripe_checkout.py"),
        _ev(2, EvidenceKind.SUMMARY, "Stripe webhook confirmation activates the subscription", "app/payments/stripe_checkout.py"),
        _ev(3, EvidenceKind.TEST_ADDED, "Tests Stripe checkout session and webhook confirmation", "tests/test_stripe_checkout.py"),
    ]
    result = verify_requirement_against_evidence(req, [CLAIM_COMMIT], evidence, [])
    assert result.status == "partial" and result.score == 75
    assert "3/4" in result.rationale and "2 of 3 criteria" in result.rationale
    assert any("Refunds reverse the charge" in g for g in result.gaps)

    evidence.append(_ev(4, EvidenceKind.SUMMARY, "Stripe refunds reverse the charge", "app/payments/refunds.py"))
    done = verify_requirement_against_evidence(req, [CLAIM_COMMIT], evidence, [])
    assert done.status == "verified" and done.score == 100


def test_no_history_is_inconclusive_not_missing():
    assert verify_requirement_against_evidence(REQ, [], [], []).status == "inconclusive"
    other = SimpleNamespace(id=9, sha="b" * 40, committed_at=None, linked_ticket_key=None,
                            message="Tweak footer colours", touched_file_paths=["web/footer.css"])
    assert verify_requirement_against_evidence(REQ, [other], [], []).status == "missing"


def test_documentation_is_a_claim_not_proof():
    stub = _ev(1, EvidenceKind.TODO_FOUND, "Stripe checkout webhook handler is a stub", "app/payments/stripe_checkout.py")
    readme = _ev(2, EvidenceKind.SUMMARY, "Docs: Stripe checkout payments with webhook confirmation are done", "README.md")
    guide = _ev(3, EvidenceKind.SUMMARY, "Stripe checkout webhook confirmation guide", "docs/payments/stripe.md")
    result = verify_requirement_against_evidence(REQ, [CLAIM_COMMIT], [stub, readme, guide], [])
    assert result.status == "contradicted"
    assert verify_requirement_against_evidence(REQ, [CLAIM_COMMIT], [readme, guide], []).status == "inconclusive"
