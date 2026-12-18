"""Independent citation validation and evidence-quality grading (root cause RC2-5).

`check_citations` re-reads the repository snapshot / reconstructed files and
confirms the cited text exists at the cited line. It does not know or care
which component produced the citation, so validity is measured independently
of entailment. A citation that fails validation can never support a criterion.
"""
from __future__ import annotations

from app.verification.v3.changes import Workspace
from app.verification.v3.model import PROOF_PROVENANCE, Citation, CriterionResult


def _norm(s: str) -> str:
    return " ".join(s.split())


def check_citations(citations: list[Citation], ws: Workspace) -> int:
    """Set `valid` on each citation; returns the number of invalid ones."""
    bad = 0
    for c in citations:
        fv = ws.files.get(c.path)
        if fv is None or c.line_start < 1 or c.line_end < c.line_start or c.line_end > len(fv.lines):
            c.valid = False
        else:
            window = _norm(" ".join(fv.lines[c.line_start - 1:c.line_end]))
            c.valid = bool(c.snippet) and _norm(c.snippet)[:120] in window
            if c.valid and not fv.complete and c.line_start not in fv.changed_lines:
                c.notes.append("file reconstructed from the diff only; surrounding code not inspected")
        if not c.valid:
            bad += 1
            c.entailment = "does_not_support"
            c.notes.append("citation does not match the repository content")
        if c.provenance not in PROOF_PROVENANCE:
            c.entailment = "does_not_support"
    return bad


def grade(cr: CriterionResult) -> str:
    """A: executed test or runtime pass + code; B: code + meaningful unexecuted test; C: code only; D: nothing."""
    has_code = cr.implementation == "strong" and any(c.valid and c.provenance == "code" for c in cr.citations)
    if has_code and (cr.test_evidence == "executed_pass" or cr.runtime_evidence == "pass"):
        return "A"
    if has_code and cr.test_evidence == "meaningful_unexecuted":
        return "B"
    if has_code:
        return "C"
    return "D"
