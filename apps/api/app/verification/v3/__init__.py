"""Verification engine v3 (ADR-0008): evidence-first hybrid verification.

v1 (`app.assurance`) and v2 (`app.verification.pipeline`) are preserved,
unchanged, as reproducible baselines (frozen in evals/baselines/).

Status: EXPERIMENTAL / ADVISORY ONLY. Not production-ready until the
independent, human-labelled, repository-separated blind holdout passes the
release gates in docs/transformation/adr/0008-evidence-first-verification-engine.md.
"""
ENGINE_VERSION = "3.0.0-alpha.1"
ENGINE_STATUS = "experimental"


def verify(*args, **kwargs):  # type: ignore[no-untyped-def]
    from app.verification.v3.pipeline import verify as _verify

    return _verify(*args, **kwargs)
