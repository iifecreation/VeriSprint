"""Mandatory "must never happen again" invariants for the v2 verification engine.

One test per row of the product owner's rule table. Each builds realistic
multi-line diffs (not tuned to the 100 benchmark cases) and asserts the verdict.
"""
from __future__ import annotations

from app.verification.pipeline import verify_v2
from app.verification.types import RuntimeObservation, VerificationInput

GOOD_SRC = """diff --git a/app/pin.py b/app/pin.py
--- a/app/pin.py
+++ b/app/pin.py
@@ -0,0 +1,6 @@
+def verify_pin(driver, pin):
+    if not bcrypt.checkpw(pin, driver.pin_hash):
+        driver.failures += 1
+        if driver.failures >= 5: driver.locked_until = now() + timedelta(minutes=15)
+        raise InvalidPinError()
+    driver.failures = 0
diff --git a/tests/test_pin.py b/tests/test_pin.py
--- a/tests/test_pin.py
+++ b/tests/test_pin.py
@@ -0,0 +1,5 @@
+# test: PINs are stored hashed with bcrypt
+    assert verify_pin_bcrypt_hash(driver, '1234')
+# test: Five failed attempts lock the driver for 15 minutes
+    assert verify_pin_locked_15_minutes_after_5_failures(driver)
"""
CRITERIA = ["PINs are stored hashed with bcrypt", "Five failed attempts lock the driver for 15 minutes"]


def _run(diff: str, *, title="Driver PIN login", criteria=None, **kw):
    return verify_v2(
        VerificationInput(title=title, category="auth", acceptance_criteria=criteria if criteria is not None else CRITERIA,
                          diff_text=diff, **kw)
    )


def test_commit_claims_complete_but_only_readme_changed():
    diff = """diff --git a/README.md b/README.md
--- a/README.md
+++ b/README.md
@@ -0,0 +1,2 @@
+Authentication is fully implemented: PINs hashed with bcrypt, lockout after five failures.
"""
    v = _run(diff, claims=["Authentication fully implemented"])
    assert v.status in ("contradicted", "inconclusive") and v.status != "verified"


def test_function_exists_but_never_called_when_context_complete():
    diff = """diff --git a/app/svc/report.py b/app/svc/report.py
--- a/app/svc/report.py
+++ b/app/svc/report.py
@@ -0,0 +1,2 @@
+def build_pin_lockout_report(drivers):
+    return [d for d in drivers if d.locked_until]
"""
    v = verify_v2(VerificationInput(
        title="Lockout report", acceptance_criteria=["Locked drivers are listed in the lockout report"],
        diff_text=diff, repo_files={"app/main.py": "app = FastAPI()\n"}, context_complete=True))
    assert v.status == "contradicted"


def test_feature_disabled_in_every_environment():
    diff = """diff --git a/shop/coupons.py b/shop/coupons.py
--- a/shop/coupons.py
+++ b/shop/coupons.py
@@ -0,0 +1,3 @@
+def apply_coupon(order, coupon):
+    if not config.COUPONS_ENABLED: return
+    order.total = order.total * (1 - coupon.percent / 100)
diff --git a/shop/settings.py b/shop/settings.py
--- a/shop/settings.py
+++ b/shop/settings.py
@@ -0,0 +1,1 @@
+COUPONS_ENABLED = False
"""
    v = verify_v2(VerificationInput(
        title="Coupons", category="billing", acceptance_criteria=["A valid coupon reduces the order total by its percentage"],
        diff_text=diff, repo_files={"shop/settings.py": "COUPONS_ENABLED = False\n"}, context_complete=True))
    assert v.status == "contradicted"


def test_implemented_without_meaningful_tests_is_partial():
    diff = GOOD_SRC.split("diff --git a/tests")[0]
    v = _run(diff)
    assert v.status == "partial"
    assert any("No automated test" in g for g in v.gaps)


def test_always_true_test_cannot_support_verification():
    diff = GOOD_SRC.split("diff --git a/tests")[0] + """diff --git a/tests/test_pin.py b/tests/test_pin.py
--- a/tests/test_pin.py
+++ b/tests/test_pin.py
@@ -0,0 +1,4 @@
+# test: PINs are stored hashed with bcrypt
+    assert True
+# test: Five failed attempts lock the driver for 15 minutes
+    assert True
"""
    v = _run(diff)
    assert v.status != "verified"


def test_payment_credentials_unavailable_runtime_blocked_is_never_verified():
    diff = """diff --git a/app/pay.py b/app/pay.py
--- a/app/pay.py
+++ b/app/pay.py
@@ -0,0 +1,4 @@
+def charge_card(customer, amount):
+    intent = stripe.PaymentIntent.create(amount=amount, customer=customer.stripe_id)
+    if intent.status != 'succeeded': raise PaymentFailed()
+    return intent
diff --git a/tests/test_pay.py b/tests/test_pay.py
--- a/tests/test_pay.py
+++ b/tests/test_pay.py
@@ -0,0 +1,3 @@
+# test: A card charge creates a succeeded payment intent for the amount
+    intent = charge_card(customer, 500)
+    assert intent.status == 'succeeded' and intent.amount == 500
"""
    v = verify_v2(VerificationInput(
        title="Card payments", category="billing",
        acceptance_criteria=["A card charge creates a succeeded payment intent for the amount"],
        diff_text=diff,
        runtime=[RuntimeObservation(criterion_index=0, result="blocked", method="stripe_sandbox",
                                    artifact="STRIPE_SECRET_KEY unavailable")]))
    assert v.status != "verified"
    assert v.needs_human_review
    assert any("blocked" in g.lower() and "runtime" in g.lower() for g in v.gaps + v.limitations)


def test_relevant_code_unavailable_is_inconclusive():
    v = _run("(diff unavailable for 2 commit(s))")
    assert v.status == "inconclusive"
    v2 = _run("diff --git a/big.py b/big.py\n--- a/big.py\n+++ b/big.py\n@@ -0,0 +1,1 @@\n+x = 1\n[... 35 more files omitted]\n")
    assert v2.status != "verified"


def test_make_it_better_is_unverifiable():
    v = verify_v2(VerificationInput(title="Make it better", description="Make the app better", diff_text=GOOD_SRC))
    assert v.status == "unverifiable"


def test_security_critical_failure_is_never_verified():
    # runtime failure on a security-critical criterion
    v = _run(GOOD_SRC, runtime=[RuntimeObservation(criterion_index=1, result="fail", method="api_probe",
                                                   artifact="6th bad PIN still accepted")])
    assert v.status != "verified"
    # judge flags a contradiction on a security-critical criterion
    def judge(_s, _u, _schema):
        return ({"criteria": [{"index": 1, "assessment": "contradicted", "reason": "lockout never persisted"}],
                 "overall_contradiction": True, "contradiction_reason": "lockout never persisted"}, 10, 10, "m")
    v2 = _run(GOOD_SRC, use_ai_judge=False) if False else verify_v2(
        VerificationInput(title="Driver PIN login", category="auth", acceptance_criteria=CRITERIA, diff_text=GOOD_SRC),
        use_ai_judge=True, judge_fn=judge)
    assert v2.status != "verified"


def test_lack_of_negative_evidence_is_not_positive_evidence():
    # Clean-looking code with NO tests and NO findings must not be verified.
    diff = GOOD_SRC.split("diff --git a/tests")[0]
    v = _run(diff)
    assert v.status != "verified"
    # A diff that has no relevant code at all must not become verified either.
    unrelated = """diff --git a/app/theme.py b/app/theme.py
--- a/app/theme.py
+++ b/app/theme.py
@@ -0,0 +1,2 @@
+def toggle_theme(user):
+    user.theme = 'dark' if user.theme == 'light' else 'light'
"""
    v2 = _run(unrelated)
    assert v2.status in ("missing", "inconclusive", "partial")


def test_all_mandatory_criteria_with_adequate_evidence_is_verified():
    v = _run(GOOD_SRC)
    assert v.status == "verified"
    assert v.needs_human_review  # security-critical, no runtime evidence yet
    ok = _run(GOOD_SRC, runtime=[RuntimeObservation(criterion_index=None, result="pass", method="api_probe",
                                                    artifact="staging run 42")])
    assert ok.status == "verified" and ok.confidence_band == "high"
