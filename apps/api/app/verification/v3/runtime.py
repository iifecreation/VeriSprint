"""Authorised runtime browser/API evidence.

Runtime observations come from VeriSprint's own runners (`app.runtime_auditor`,
CI Playwright jobs) against a target the workspace confirmed as a test
environment. Only authorised observations with an artifact count as evidence;
anything else is disclosed and ignored. A failing authorised observation is a
contradiction. A blocked one is an operational abstention.
"""
from __future__ import annotations

from app.verification.v3.model import Finding, RuntimeObservation


def admit(observations: list[RuntimeObservation]) -> tuple[list[RuntimeObservation], list[Finding]]:
    admitted: list[RuntimeObservation] = []
    findings: list[Finding] = []
    for o in observations:
        if not o.authorized:
            findings.append(Finding(kind="runtime_unauthorized", severity="info", path=o.target or "<runtime>", line=None,
                                    source="runtime", detail=f"Runtime result from an unconfirmed target was ignored ({o.method})."))
            continue
        if o.result == "pass" and not o.artifact:
            findings.append(Finding(kind="runtime_unattested", severity="info", path=o.target or "<runtime>", line=None,
                                    source="runtime", detail=f"Passing runtime result has no artifact and was not counted ({o.method})."))
            continue
        admitted.append(o)
    return admitted, findings


def from_runtime_audit(result: object, *, target: str, authorized: bool) -> list[RuntimeObservation]:
    """Bridge `app.runtime_auditor.RuntimeAuditResult` into requirement-level observations.

    The staging auditor probes generic surfaces (health, auth boundaries), not
    specific acceptance criteria, so its findings only ever *fail* or *block*
    the whole requirement; it never produces a per-criterion pass.
    """
    obs: list[RuntimeObservation] = []
    findings = getattr(result, "findings", []) or []
    if getattr(result, "stopped", False) or getattr(result, "probes_executed", 0) == 0:
        obs.append(RuntimeObservation(None, "blocked", "runtime_auditor", target, authorized,
                                      detail="runtime audit stopped before completing its probes"))
    for f in findings:
        if getattr(f, "severity", "") in ("critical", "high"):
            obs.append(RuntimeObservation(None, "fail", "runtime_auditor", target, authorized,
                                          artifact=getattr(f, "file_path", None) or "runtime_auditor",
                                          detail=getattr(f, "title", "")))
    return obs
