"""The blind holdout can only gate the engine if nobody develops against it. Only the holdout tooling may name it:
no engine code, development benchmark, experiment script or other test reads the holdout's cases or labels."""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWED = {"scripts/v3_release_gate.py", "scripts/build_holdout_cases.py", "tests/test_holdout_rehearsal.py",
           "tests/test_holdout_labels.py", "tests/test_holdout_builder.py", "tests/test_holdout_contamination.py"}


def _locates_holdout(value: str) -> bool:
    """A path segment (`HOLD = EVALS / "holdout"`) or a path (`evals/v3/holdout/cases.json`), not prose."""
    v = value.strip().lower().replace("\\", "/")
    return v == "holdout" or "holdout/" in v or v.endswith("/holdout")


def _docstrings(tree: ast.AST) -> set[int]:
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                ids.add(id(first.value))
    return ids


def test_only_the_holdout_tooling_refers_to_the_holdout():
    offenders = []
    for folder in ("app", "scripts", "tests", "evals"):
        for path in sorted((ROOT / folder).rglob("*.py")):
            rel = path.relative_to(ROOT).as_posix()
            if rel in ALLOWED:
                continue
            tree = ast.parse(path.read_text(), filename=rel)
            docs = _docstrings(tree)
            for node in ast.walk(tree):
                if (isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs
                        and _locates_holdout(node.value)):
                    offenders.append(f"{rel}:{node.lineno}: {node.value[:80]!r}")
    assert offenders == [], "code outside the holdout tooling names the holdout:\n" + "\n".join(offenders)


def test_the_guard_recognises_paths_and_ignores_prose():
    assert _locates_holdout("holdout") and _locates_holdout("evals/v3/holdout/labels/reviewer_a.csv")
    assert _locates_holdout("evals\\v3\\holdout")
    assert not _locates_holdout("human-reviewed blind holdout required")
