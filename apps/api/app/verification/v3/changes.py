"""Unified-diff parsing and the post-change workspace the analysers read.

Differences from v2's parser (root cause RC2-2):
- text that is not part of a diff hunk is *narrative*: it is returned as a claim,
  never as evidence and never as a defect signal;
- every added line keeps its real new-file line number so citations can be
  re-validated against the repository snapshot;
- files are materialised from the snapshot when available, otherwise
  reconstructed from hunk context and marked incomplete.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.verification.v3.lang import language_of, role_of
from app.verification.v3.model import RepoSnapshot

_DIFF_HEADER = re.compile(r"^diff --git a/(.+?) b/(.+)$")
_PLUS = re.compile(r"^\+\+\+ (?:b/)?(.+)$")
_MINUS = re.compile(r"^--- (?:a/)?(.+)$")
_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_TRUNCATION = re.compile(r"(?:\[\.\.\.\s*\d+\s+more|\bdiff\s+(?:truncated|unavailable|omitted)\b|files?\s+omitted|"
                         r"too large to display|binary files? differ|\bpatch omitted\b)", re.IGNORECASE)


@dataclass
class FileChange:
    path: str
    old_path: str | None
    role: str
    language: str | None
    added: dict[int, str] = field(default_factory=dict)        # new line no -> text
    context: dict[int, str] = field(default_factory=dict)      # new line no -> unchanged text seen in hunks
    removed: list[str] = field(default_factory=list)
    deleted: bool = False
    new_file: bool = False                                     # hunk "-0,0": the whole file is in the diff
    hunk_consistent: bool = True                               # hunk line counts matched their headers


@dataclass
class ChangeSet:
    files: list[FileChange] = field(default_factory=list)
    narrative: list[str] = field(default_factory=list)          # non-diff text: treated as claims only
    truncated: bool = False
    empty: bool = True

    def changed(self, path: str) -> FileChange | None:
        return next((f for f in self.files if f.path == path), None)


def parse_diff(diff_text: str) -> ChangeSet:
    cs = ChangeSet()
    if not diff_text or not diff_text.strip():
        return cs
    cur: FileChange | None = None
    new_no = 0
    remaining_new = remaining_old = 0
    in_hunk = False
    for raw in diff_text.splitlines():
        m = _DIFF_HEADER.match(raw)
        if m:
            path = m.group(2).strip()
            cur = FileChange(path=path, old_path=m.group(1).strip(), role=role_of(path), language=language_of(path))
            cs.files.append(cur)
            in_hunk = False
            continue
        if not in_hunk and raw.startswith("--- "):
            mm = _MINUS.match(raw)
            if mm and cur is None:
                cur = FileChange(path=mm.group(1).strip(), old_path=mm.group(1).strip(), role="other", language=None)
                cs.files.append(cur)
            continue
        if not in_hunk and raw.startswith("+++ "):
            mp = _PLUS.match(raw)
            if mp and cur is not None:
                path = mp.group(1).strip()
                if path == "/dev/null":
                    cur.deleted = True
                else:
                    cur.path, cur.role, cur.language = path, role_of(path), language_of(path)
            continue
        mh = _HUNK.match(raw)
        if mh and cur is not None:
            if in_hunk and (remaining_new > 0 or remaining_old > 0):
                cur.hunk_consistent = False
            in_hunk = True
            if mh.group(1) == "0" and (mh.group(2) or "1") == "0":
                cur.new_file = True
            new_no = int(mh.group(3))
            remaining_old = int(mh.group(2) or 1)
            remaining_new = int(mh.group(4) or 1)
            continue
        if in_hunk and cur is not None and raw[:1] in ("+", "-", " ", "\\") and (remaining_new > 0 or remaining_old > 0
                                                                                 or raw.startswith("\\")):
            tag, text = raw[:1], raw[1:]
            if tag == "+":
                cur.added[new_no] = text
                new_no += 1
                remaining_new -= 1
            elif tag == "-":
                cur.removed.append(text)
                remaining_old -= 1
            elif tag == " ":
                cur.context[new_no] = text
                new_no += 1
                remaining_new -= 1
                remaining_old -= 1
            continue
        # Anything else is narrative (or a malformed hunk); never code.
        if in_hunk and cur is not None and (remaining_new > 0 or remaining_old > 0):
            cur.hunk_consistent = False
        in_hunk = False
        if raw.strip():
            cs.narrative.append(raw.strip())
            if _TRUNCATION.search(raw):
                cs.truncated = True
    cs.empty = not any(f.added or f.removed or f.deleted for f in cs.files)
    return cs


@dataclass
class FileView:
    path: str
    role: str
    language: str | None
    lines: list[str]                  # index 0 = line 1
    complete: bool                    # full file content is known
    changed_lines: set[int] = field(default_factory=set)

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    def line(self, no: int) -> str:
        return self.lines[no - 1] if 1 <= no <= len(self.lines) else ""


@dataclass
class Workspace:
    files: dict[str, FileView]
    changes: ChangeSet
    snapshot_complete: bool
    inconsistencies: list[str] = field(default_factory=list)

    def by_role(self, *roles: str) -> list[FileView]:
        return [f for f in self.files.values() if f.role in roles]


def materialise(changes: ChangeSet, snapshot: RepoSnapshot) -> Workspace:
    """Build the post-change view: snapshot files plus diff-only reconstructions."""
    files: dict[str, FileView] = {}
    issues: list[str] = []
    for path, content in snapshot.files.items():
        files[path] = FileView(path=path, role=role_of(path, content), language=language_of(path),
                               lines=content.splitlines(), complete=True)
    for fc in changes.files:
        if fc.deleted:
            files.pop(fc.path, None)
            continue
        view = files.get(fc.path)
        if view is not None:
            # Cross-check the diff against the snapshot: an added line must be present as-is.
            mismatched = [n for n, t in fc.added.items() if view.line(n).rstrip() != t.rstrip()]
            if mismatched:
                issues.append(f"{fc.path}: {len(mismatched)} added line(s) do not match the repository snapshot "
                              f"(first at line {mismatched[0]}); snapshot and diff are from different revisions")
            view.changed_lines = set(fc.added) - set(mismatched)
            continue
        # Reconstruct from the hunks only; gaps become empty lines and the file is incomplete.
        known = {**fc.context, **fc.added}
        last = max(known) if known else 0
        lines = [known.get(i, "") for i in range(1, last + 1)]
        files[fc.path] = FileView(path=fc.path, role=fc.role if fc.role != "other" else role_of(fc.path),
                                  language=fc.language, lines=lines,
                                  complete=fc.new_file and fc.hunk_consistent and not fc.context,
                                  changed_lines=set(fc.added))
    return Workspace(files=files, changes=changes, snapshot_complete=snapshot.complete, inconsistencies=issues)
