"""Verification engine v2: a hybrid of deterministic code analysis and bounded AI reasoning.

v1 (`app.assurance.verify_requirement_against_evidence`) stays in place as the
reproducible baseline. v2 reads the actual diff (and any repository context it
is given) and issues verdicts by fixed rules; an AI model can confirm or veto
but can never be the sole authority for "verified". See
docs/transformation/adr/0007-hybrid-verification-engine.md.
"""
ENGINE_VERSION = "2.0.0-alpha.1"
