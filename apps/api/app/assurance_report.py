"""Versioned delivery assurance reports (VS-08).

A report is an immutable snapshot of an assurance project at one moment:
executive summary, scope, coverage, per-requirement status, findings by
severity, evidence, unverified areas, remediation and sign-off history.
The snapshot is stored as JSON on the ReportDocument; the UI, every export
and every share render that same stored JSON, so they can't disagree
(acceptance A21).

The snapshot carries no database IDs. Requirements are named by their key,
findings by title and location. The input hash is a SHA-256 over the
snapshot's canonical JSON, so two versions built from the same state have
the same hash, and any change to the inputs changes it.

Shares get a redacted copy: scope "summary" drops file paths, matched files
and evidence references (code locations); "full" keeps everything.
"""
import copy
import csv
import hashlib
import io
import json
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AssuranceProject, AuditLogEntry, Repo

SCHEMA_VERSION = 1
SHARE_SCOPES = ("summary", "full")
SEVERITIES = ("critical", "high", "medium", "low")

READINESS_LABEL = {
    "not_ready": "Not ready",
    "needs_review": "Needs review",
    "ready_static_only": "No blocking findings (static checks only)",
    "ready_verified": "No blocking findings (static and runtime checks)",
    "not_audited": "Not audited",
}
REQUIREMENT_STATUS_LABEL = {
    "verified": "Verified",
    "partial": "Partly implemented",
    "missing": "Not found",
    "contradicted": "Contradicted by the code",
    "inconclusive": "Inconclusive",
    "unverifiable": "Can't be verified from the code",
    "not_checked": "Not checked",
}


# What a `verified` rests on. Implementation verification (code, unexecuted tests) is never presented as behavioural
# verification (a test that ran, or the running application observed) — ADR-0008, evidence levels.
VERIFIED_BASIS = {
    "runtime": ("behaviour", "Verified (behaviour observed)"),
    "executed_test": ("tested", "Verified (test executed)"),
    "test": ("implementation", "Verified (implementation only)"),
    "static": ("implementation", "Verified (implementation only)"),
    "none": ("implementation", "Verified (implementation only)"),
    "unassessed": ("ungraded", "Verified (evidence not graded)"),
}
BASIS_NOTE = {
    "behaviour": "behaviour observed in a running build",
    "tested": "a relevant test ran and passed; the running application was not observed",
    "implementation": "implementation found in the code; behaviour was not observed",
    "ungraded": "produced by an earlier engine that does not grade evidence; advisory and unvalidated",
}


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


async def build_report_snapshot(db: AsyncSession, project: AssuranceProject, detail: Any) -> dict:
    """`detail` is the project's AssuranceProjectDetailOut (routers.assurance)."""
    repo = await db.get(Repo, project.repo_id)
    cov = detail.coverage
    not_checked = cov.pending

    requirements = []
    for r in sorted(detail.requirements, key=lambda r: r.key):
        v = r.latest_verification
        status = v.status if v and v.status not in ("pending", "not_assessed") else "not_checked"
        level = getattr(v, "evidence_level", "unassessed") if v and status != "not_checked" else None
        basis, label = (VERIFIED_BASIS.get(level or "unassessed", VERIFIED_BASIS["unassessed"])
                        if status == "verified" else (None, REQUIREMENT_STATUS_LABEL[status]))
        requirements.append({
            "key": r.key, "title": r.title, "priority": r.priority, "category": r.category,
            "status": status, "status_label": label, "evidence_level": level, "verified_basis": basis,
            "repository_view": getattr(v, "repository_view", None) if v and status != "not_checked" else None,
            "confidence": v.confidence_band if v and status != "not_checked" else None,
            "score": v.score if v and status != "not_checked" else None,
            "rationale": v.rationale if v else "",
            "gaps": list(v.gaps) if v else [],
            "matched_files": sorted(v.matched_files) if v else [],
            "checked_at": _iso(v.verified_at) if v and status != "not_checked" else None,
        })

    findings: dict[str, list[dict]] = {s: [] for s in SEVERITIES}
    for f in sorted(detail.findings, key=lambda f: (SEVERITIES.index(f.severity), f.title, f.file_path or "")):
        findings[f.severity].append({
            "title": f.title, "category": f.category, "description": f.description,
            "file_path": f.file_path, "evidence_ref": f.evidence_ref, "method": f.method,
            "recommendation": f.recommendation,
        })
    counts = {s: len(findings[s]) for s in SEVERITIES}

    unverified: list[str] = []
    for r in requirements:
        if r["status"] == "not_checked":
            unverified.append(f"{r['key']} {r['title']}: not checked against the code yet.")
        elif r["status"] == "unverifiable":
            unverified.append(f"{r['key']} {r['title']}: can't be verified from the code alone.")
        elif r["status"] == "verified" and r["verified_basis"] in ("implementation", "ungraded"):
            unverified.append(f"{r['key']} {r['title']}: verified as {BASIS_NOTE[r['verified_basis']]}.")
        if r.get("repository_view") == "partial":
            unverified.append(f"{r['key']} {r['title']}: only part of the repository was analysed, so wiring and "
                              "callers outside it are unknown.")
    if project.last_audited_at is None:
        unverified.append("No static code audit has run.")
    if project.last_runtime_audited_at is None:
        unverified.append("No runtime check against a running build has run, so behaviour in use is untested.")
    for d in detail.audit_dimensions:
        if d.status == "not_checked":
            unverified.append(f"{d.label}: not checked.")

    remediation: list[dict] = []
    for sev in ("critical", "high", "medium"):
        for f in findings[sev]:
            if f["recommendation"]:
                remediation.append({"priority": sev, "item": f["title"], "action": f["recommendation"]})
    for r in requirements:
        if r["status"] in ("missing", "partial"):
            for gap in r["gaps"] or [f"Implement {r['title']}."]:
                remediation.append({"priority": "requirement", "item": f"{r['key']} {r['title']}", "action": gap})

    history_rows = (await db.execute(
        select(AuditLogEntry).where(
            AuditLogEntry.action == "assurance.milestone_decision_recorded",
            AuditLogEntry.entity_type == "assurance_project",
            AuditLogEntry.entity_id == str(project.id),
        ).order_by(AuditLogEntry.created_at)
    )).scalars().all()
    sign_off_history = [
        {"decision": (e.after_json or {}).get("decision"), "by": e.actor, "at": _iso(e.created_at), "notes": (e.after_json or {}).get("notes")}
        for e in history_rows
    ]

    readiness = detail.readiness_status
    basis_counts = {b: sum(1 for r in requirements if r["verified_basis"] == b)
                    for b in ("behaviour", "tested", "implementation", "ungraded")}
    basis_text = ", ".join(f"{n} {w}" for n, w in (
        (basis_counts["behaviour"], "with behaviour observed"), (basis_counts["tested"], "with a test executed"),
        (basis_counts["implementation"], "implementation only"), (basis_counts["ungraded"], "not graded")) if n)
    summary = (
        f"{cov.verified} of {cov.total} requirements verified ({cov.coverage_pct}%"
        + (f"; {basis_text}" if basis_text else "") + f"), {cov.partial} partly implemented, "
        f"{cov.missing} not found, "
        + (f"{cov.contradicted} contradicted by the code, " if cov.contradicted else "")
        + (f"{cov.inconclusive} inconclusive, " if cov.inconclusive else "")
        + f"{not_checked} not checked. "
        f"{counts['critical']} critical and {counts['high']} high findings open. Status: {READINESS_LABEL.get(readiness, readiness)}."
    )
    if project.last_runtime_audited_at is None:
        summary += " Static checks only: runtime behaviour has not been tested."

    return {
        "schema_version": SCHEMA_VERSION,
        "executive_summary": {
            "readiness_status": readiness,
            "readiness_label": READINESS_LABEL.get(readiness, readiness),
            "coverage_pct": cov.coverage_pct,
            "verified_basis": basis_counts,
            "requirements": {"total": cov.total, "verified": cov.verified, "partial": cov.partial, "missing": cov.missing,
                             "unverifiable": cov.unverifiable, "not_checked": not_checked,
                             "contradicted": cov.contradicted, "inconclusive": cov.inconclusive},
            "findings": counts,
            "text": summary,
        },
        "scope": {
            "project": project.name,
            "milestone": project.milestone_name,
            "contractor": project.contractor_name,
            "contract_value_usd": project.contract_value_usd,
            "milestone_amount_usd": project.milestone_amount_usd,
            "repository": repo.full_name if repo else None,
            "staging_url": project.staging_url,
            "static_audit_at": _iso(project.last_audited_at),
            "runtime_audit_at": _iso(project.last_runtime_audited_at),
        },
        "requirements": requirements,
        "audit_dimensions": [
            {"label": d.label, "status": d.status, "findings": d.findings_count, "method": d.method, "summary": d.summary}
            for d in detail.audit_dimensions
        ],
        "findings": findings,
        "unverified_areas": unverified,
        "remediation": remediation,
        "sign_off": {
            "status": project.approval_status,
            "notes": project.approval_notes,
            "approved_by": project.approved_by_email,
            "approved_at": _iso(project.approved_at),
            "history": sign_off_history,
        },
    }


def input_hash(snapshot: dict) -> str:
    canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


def redact(snapshot: dict, scope: str) -> dict:
    """Copy of the snapshot for a share. "summary" removes code locations."""
    if scope == "full":
        return copy.deepcopy(snapshot)
    out = copy.deepcopy(snapshot)
    for r in out["requirements"]:
        r["matched_files"] = []
    for items in out["findings"].values():
        for f in items:
            f["file_path"] = None
            f["evidence_ref"] = None
    out["redacted"] = "summary"
    return out


def export_document(snapshot: dict, meta: dict) -> dict:
    """The JSON export: report metadata plus the snapshot, nothing else."""
    return {"report": meta, **snapshot}


def render_markdown(snapshot: dict, meta: dict) -> str:
    es, sc, so = snapshot["executive_summary"], snapshot["scope"], snapshot["sign_off"]
    lines = [f"# {meta['title']}", "",
             f"Version {meta['version']} · generated {meta['generated_at']} · input hash `{meta['input_hash'][:16]}`", ""]
    if snapshot.get("redacted"):
        lines += ["Shared summary: file paths and evidence references are left out.", ""]
    lines += ["## Executive summary", "", es["text"], "", "## Scope", ""]
    for label, key in (("Project", "project"), ("Milestone", "milestone"), ("Contractor", "contractor"),
                       ("Repository", "repository"), ("Staging URL", "staging_url"),
                       ("Static audit", "static_audit_at"), ("Runtime audit", "runtime_audit_at")):
        lines.append(f"- {label}: {sc[key] or 'none'}")
    for label, key in (("Contract value", "contract_value_usd"), ("Milestone amount", "milestone_amount_usd")):
        if sc.get(key) is not None:
            lines.append(f"- {label}: ${sc[key]:,.2f}")
    r = es["requirements"]
    lines += ["", "## Coverage", "",
              f"{r['verified']} verified, {r['partial']} partly implemented, {r.get('contradicted', 0)} contradicted, "
        f"{r['missing']} not found, {r.get('inconclusive', 0)} inconclusive, "
              f"{r['unverifiable']} can't be verified, {r['not_checked']} not checked, of {r['total']} ({es['coverage_pct']}%).",
              ""]
    vb = es.get("verified_basis")
    if vb and r["verified"]:
        lines += [(f"Of the verified: {vb.get('behaviour', 0)} with behaviour observed in a running build, "
                   f"{vb.get('tested', 0)} with a relevant test executed, {vb.get('implementation', 0)} on "
                   f"implementation evidence only (behaviour not observed), {vb.get('ungraded', 0)} not graded."), ""]
    lines += ["## Requirements", ""]
    for q in snapshot["requirements"]:
        conf = f", {q['confidence']} confidence" if q["confidence"] else ""
        view = " Repository only partly analysed." if q.get("repository_view") == "partial" else ""
        lines.append(f"- {q['key']} {q['title']} ({q['priority']}): {q['status_label']}{conf}.{view}")
    if snapshot.get("audit_dimensions"):
        lines += ["", "## Audit scorecard", ""]
        for d in snapshot["audit_dimensions"]:
            lines.append(f"- {d['label']}: {d['status'].replace('_', ' ')} ({d['findings']} findings, {d['method'].replace('_', ' ')})")
    lines += ["", "## Findings by severity", ""]
    for sev in SEVERITIES:
        items = snapshot["findings"][sev]
        lines.append(f"### {sev.capitalize()} ({len(items)})")
        for f in items:
            where = f" ({f['file_path']})" if f["file_path"] else ""
            lines.append(f"- **{f['title']}**{where}: {f['description']}")
        if not items:
            lines.append("- None")
        lines.append("")
    lines += ["## Evidence", ""]
    for q in snapshot["requirements"]:
        if q["status"] == "not_checked":
            continue
        where = f" Files: {', '.join(q['matched_files'])}." if q["matched_files"] else ""
        lines.append(f"- {q['key']}: {q['rationale'] or 'No rationale recorded.'}{where}")
    lines += ["", "## Not verified", ""] + ([f"- {u}" for u in snapshot["unverified_areas"]] or ["- Nothing outstanding."])
    lines += ["", "## Remediation", ""] + ([f"- [{x['priority']}] {x['item']}: {x['action']}" for x in snapshot["remediation"]]
                                           or ["- Nothing outstanding."])
    lines += ["", "## Sign-off", "", f"Status: {so['status'].replace('_', ' ')}" + (f", by {so['approved_by']} at {so['approved_at']}" if so["approved_by"] else "")]
    if so["notes"]:
        lines.append(f"Notes: {so['notes']}")
    for h in so["history"]:
        lines.append(f"- {h['at']}: {(h['decision'] or '').replace('_', ' ')} by {h['by']}" + (f" ({h['notes']})" if h["notes"] else ""))
    return "\n".join(lines) + "\n"


def render_csv(snapshot: dict) -> str:
    """One table: a row per requirement, then a row per finding."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["section", "key_or_severity", "title", "status", "confidence", "location", "detail", "evidence_basis"])
    for q in snapshot["requirements"]:
        w.writerow(["requirement", q["key"], q["title"], q["status"], q["confidence"] or "",
                    "; ".join(q["matched_files"]), "; ".join(q["gaps"]) or q["rationale"], q.get("verified_basis") or ""])
    for sev in SEVERITIES:
        for f in snapshot["findings"][sev]:
            w.writerow(["finding", sev, f["title"], "open", "", f["file_path"] or "", f["recommendation"] or f["description"],
                        ""])
    return buf.getvalue()
