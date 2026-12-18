"""Build blind-holdout inputs (`evals/v3/holdout/cases.json`) from real git repositories.

For the curator of protocol `v3-holdout-1` (see evals/v3/holdout/README.md). It reads, per case, a local clone at
two commits and writes only what the engine is allowed to see:

- the requirement (title, description, category, acceptance criteria) as the curator wrote it;
- `git diff base..head`;
- the whole repository at `head`, read through the same tarball reader production uses
  (`app.verification.v3.context`), so completeness and skipped files behave the same;
- commit messages in `base..head` as untrusted claims;
- executed test results, parsed from a JUnit XML report the curator produced by running the suite at `head`
  (through the runtime runner or CI) with the runner's own parser.

It writes no label, expected verdict, rationale or note, and refuses a spec that carries one: labels come only
from the two reviewers' files. It never runs the repository's code.

    python scripts/build_holdout_cases.py SPEC.json [--out evals/v3/holdout/cases.json] [--manifest-draft PATH]

SPEC.json:
    {"repositories": {"<repo id>": {"path": "/abs/clone", "language": "python"}},
     "cases": [{"id": "H-001", "repository": "<repo id>", "base": "<sha>", "head": "<sha>",
                "requirement": {"title": "...", "description": "...", "category": "auth",
                                "acceptance_criteria": ["...", "..."]},
                "junit": "/abs/report.xml"}]}            # junit optional
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import subprocess
import sys
import tarfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

HOLD = ROOT / "evals" / "v3" / "holdout"
DEV_CASES = ROOT / "evals" / "v3" / "dev" / "cases.json"

# Anything that could carry a judgement about the answer. Refused anywhere in a case spec.
FORBIDDEN_KEYS = frozenset({"verdict", "label", "labels", "expected", "expected_verdict", "expected_status", "status",
                            "rationale", "notes", "note", "reviewer", "adjudication", "critical", "answer",
                            "ground_truth", "design_key"})
REQUIREMENT_KEYS = {"title", "description", "category", "acceptance_criteria"}
CASE_KEYS = {"id", "repository", "base", "head", "requirement", "junit"}
MAX_DIFF_BYTES = 2_000_000


class SpecError(ValueError):
    pass


def _git(repo: Path, *args: str, binary: bool = False) -> Any:
    out = subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)
    return out.stdout if binary else out.stdout.decode("utf-8", errors="replace")


def _resolve(repo: Path, rev: str) -> str:
    sha = _git(repo, "rev-parse", "--verify", f"{rev}^{{commit}}").strip()
    if len(sha) != 40:
        raise SpecError(f"{repo}: {rev!r} is not a commit")
    return sha


def _forbidden(obj: Any, where: str) -> list[str]:
    hits: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in FORBIDDEN_KEYS:
                hits.append(f"{where}.{k}")
            hits += _forbidden(v, f"{where}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            hits += _forbidden(v, f"{where}[{i}]")
    return hits


def validate_spec(spec: dict) -> None:
    repos = spec.get("repositories")
    cases = spec.get("cases")
    if not isinstance(repos, dict) or not repos or not isinstance(cases, list) or not cases:
        raise SpecError("spec needs non-empty `repositories` (object) and `cases` (list)")
    hits = _forbidden(spec, "spec")
    if hits:
        raise SpecError("spec carries answer-like fields (labels belong only in the reviewers' files): "
                        + ", ".join(hits[:10]))
    seen: set[str] = set()
    for c in cases:
        extra = set(c) - CASE_KEYS
        if extra:
            raise SpecError(f"case {c.get('id')!r}: unknown fields {sorted(extra)}")
        if not c.get("id") or c["id"] in seen:
            raise SpecError(f"case id missing or repeated: {c.get('id')!r}")
        seen.add(c["id"])
        if c.get("repository") not in repos:
            raise SpecError(f"case {c['id']}: repository {c.get('repository')!r} is not declared")
        req = c.get("requirement") or {}
        if set(req) - REQUIREMENT_KEYS or not str(req.get("title", "")).strip():
            raise SpecError(f"case {c['id']}: requirement needs a title and only {sorted(REQUIREMENT_KEYS)}")
        if not isinstance(req.get("acceptance_criteria", []), list):
            raise SpecError(f"case {c['id']}: acceptance_criteria must be a list")
    used = _development_repositories()
    clash = sorted(set(repos) & used)
    if clash:
        raise SpecError(f"repositories already used in development corpora cannot be in the holdout: {clash}")


def _development_repositories() -> set[str]:
    if not DEV_CASES.exists():
        return set()
    data = json.loads(DEV_CASES.read_text())
    data = data if isinstance(data, list) else data.get("cases", [])
    return {c.get("repository") for c in data if c.get("repository")}


def read_snapshot(repo: Path, head: str, max_files: int) -> dict:
    """The whole tree at `head`, through production's tarball reader (incomplete when anything is skipped)."""
    from app.verification.v3.context import _read_tar

    raw = _git(repo, "archive", "--format=tar", "--prefix=repo/", head, binary=True)
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as tar:
        snap = _read_tar(tar, revision=head, max_files=max_files, max_bytes=400_000)
    if snap is None:            # more relevant files than max_files: say so rather than truncate silently
        return {"files": {}, "complete": False}
    return {"files": dict(sorted(snap.files.items())), "complete": bool(snap.complete)}


def read_test_runs(junit: str | None) -> list[dict]:
    if not junit:
        return []
    from app.runtime_runner.evidence import parse_junit

    rows = parse_junit(Path(junit).read_bytes())
    return [{"name": r["name"], "path": r["path"], "outcome": r["outcome"], "source": "ci"} for r in rows]


def build_case(c: dict, repo: Path, max_files: int) -> dict:
    base, head = _resolve(repo, c["base"]), _resolve(repo, c["head"])
    if base == head:
        raise SpecError(f"case {c['id']}: base and head are the same commit")
    diff = _git(repo, "diff", "--no-color", "--no-ext-diff", "-M", f"{base}..{head}")
    messages = [m.strip() for m in _git(repo, "log", "--format=%B%x00", f"{base}..{head}").split("\x00") if m.strip()]
    req = c["requirement"]
    return {
        "id": c["id"],
        "repository": c["repository"],
        "base": base,
        "head": head,
        "requirement": {"title": req["title"].strip(), "description": req.get("description", ""),
                        "category": req.get("category", "general"),
                        "acceptance_criteria": list(req.get("acceptance_criteria") or [])},
        "diff_text": diff[:MAX_DIFF_BYTES],
        "diff_complete": len(diff) <= MAX_DIFF_BYTES,
        "snapshot": read_snapshot(repo, head, max_files),
        "claims": messages,
        "test_runs": read_test_runs(c.get("junit")),
        "runtime": [],
        "history_nonempty": bool(messages),
    }


def build(spec: dict, max_files: int = 20_000) -> list[dict]:
    validate_spec(spec)
    repos = {k: Path(v["path"]).expanduser().resolve() for k, v in spec["repositories"].items()}
    return [build_case(c, repos[c["repository"]], max_files) for c in spec["cases"]]


def manifest_draft(spec: dict, cases_bytes: bytes) -> dict:
    """What the builder can state. Licence and development-use attestations are left for the curator."""
    return {
        "protocol": "v3-holdout-1",
        "created_at": datetime.now(UTC).date().isoformat(),
        "curator": "TO FILL: role of the person who assembled the cases (not a reviewer)",
        "cases_sha256": hashlib.sha256(cases_bytes).hexdigest(),
        "case_count": len(spec["cases"]),
        "repositories": [{"id": k, "language": v.get("language", "unknown"),
                          "license_ok": "TO CONFIRM", "never_used_in_development": "TO CONFIRM"}
                         for k, v in sorted(spec["repositories"].items())],
        "engine_commit_frozen": "TO FILL: the engine commit under evaluation, before running predict",
        "reviewers": {role: {"id": "TO FILL: stable pseudonymous id", "labelled_without_ai_assistance": "TO CONFIRM",
                             "not_an_engine_developer": "TO CONFIRM"}
                      for role in ("reviewer_a", "reviewer_b", "adjudicator")},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("spec")
    ap.add_argument("--out", default=str(HOLD / "cases.json"))
    ap.add_argument("--manifest-draft", default=None, help="write a manifest draft here (never over manifest.json)")
    ap.add_argument("--max-files", type=int, default=20_000)
    args = ap.parse_args()
    if args.manifest_draft and Path(args.manifest_draft).name == "manifest.json":
        print("refused: write the draft elsewhere and review it before it becomes manifest.json", file=sys.stderr)
        return 2
    spec = json.loads(Path(args.spec).read_text())
    try:
        cases = build(spec, args.max_files)
    except SpecError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    data = (json.dumps(cases, indent=1, sort_keys=True) + "\n").encode()
    Path(args.out).write_bytes(data)
    incomplete = [c["id"] for c in cases if not c["snapshot"]["complete"]]
    print(f"wrote {len(cases)} cases to {args.out} (sha256 {hashlib.sha256(data).hexdigest()[:12]})")
    if incomplete:
        print(f"note: {len(incomplete)} case(s) have an incomplete snapshot: {incomplete[:10]}")
    if args.manifest_draft:
        Path(args.manifest_draft).write_text(json.dumps(manifest_draft(spec, data), indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
