"""
Phase 5 VeriSprint CLI / GitHub Action Verifier:
Scans a unified git diff locally (or submits claims + diff to a VeriSprint API
server when `--api-url` and `--token` are supplied) and exits non-zero when
critical/high assurance findings or unverified claims are detected.

Usage:
    git diff origin/main...HEAD > pr.diff
    python -m app.cli_verify --diff-file pr.diff --commit-sha "$GITHUB_SHA"
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import httpx

from app.static_auditor import scan_unified_diff


def verify_diff_locally(diff_text: str, commit_sha: str = "HEAD000") -> dict[str, Any]:
    findings = scan_unified_diff(diff_text, commit_sha)
    critical = sum(1 for f in findings if f.severity == "critical")
    high = sum(1 for f in findings if f.severity == "high")
    requires_human_approval = critical > 0 or high > 0
    return {
        "passed": critical == 0 and high == 0,
        "requires_human_approval": requires_human_approval,
        "summary": (
            "Static diff checks passed (runtime behavior not tested)."
            if critical == 0 and high == 0
            else f"Blocked: {critical} critical and {high} high static assurance finding(s) in PR diff."
        ),
        "diff_findings": [
            {
                "severity": f.severity,
                "category": f.category,
                "title": f.title,
                "description": f.description,
                "file_path": f.file_path,
                "method": f.method,
                "recommendation": f.recommendation,
            }
            for f in findings
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="VeriSprint PR / Agent Assurance Check CLI.")
    parser.add_argument("--diff-file", type=Path, help="Path to unified git diff file (or '-' for stdin).")
    parser.add_argument("--commit-sha", default="HEAD000", help="Commit SHA associated with the diff.")
    parser.add_argument("--api-url", help="Optional VeriSprint API base URL for full repo + claim verification.")
    parser.add_argument("--token", help="Workspace MCP/Agent token (X-VeriSprint-Token).")
    parser.add_argument("--repo", help="Repository full_name (owner/name) when using --api-url.")
    parser.add_argument("--claim", action="append", default=[], help="Implementation claim to verify (repeatable).")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    args = parser.parse_args(argv)

    diff_text = ""
    if args.diff_file:
        if str(args.diff_file) == "-":
            diff_text = sys.stdin.read()
        else:
            diff_text = args.diff_file.read_text(encoding="utf-8", errors="ignore")

    if args.api_url:
        if not args.token or not args.repo:
            print("Error: --api-url requires --token and --repo.", file=sys.stderr)
            return 2
        resp = httpx.post(
            f"{args.api_url.rstrip('/')}/assurance/agent/check",
            headers={"X-VeriSprint-Token": args.token},
            json={
                "repo_full_name": args.repo,
                "claims": args.claim,
                "diff_text": diff_text or None,
                "commit_sha": args.commit_sha,
            },
            timeout=30.0,
        )
        resp.raise_for_status()
        payload = resp.json()
    else:
        payload = verify_diff_locally(diff_text, commit_sha=args.commit_sha)

    if args.as_json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"VeriSprint Assurance Check: {'PASS' if payload['passed'] else 'FAIL'}")
        print(f"Summary: {payload['summary']}")
        print(f"Requires human approval: {payload['requires_human_approval']}")
        for finding in payload.get("diff_findings", []):
            print(
                f"  - [{finding['severity'].upper()}] {finding['title']} "
                f"({finding.get('file_path') or 'unknown'}) — {finding['recommendation']}"
            )
        for claim in payload.get("claim_results", []):
            print(f"  - [CLAIM:{claim['status'].upper()} {claim['score']}/100] {claim['claim']}")
            for gap in claim.get("gaps", []):
                print(f"      * Gap: {gap}")

    return 0 if payload.get("passed", False) else 1


if __name__ == "__main__":
    raise SystemExit(main())
