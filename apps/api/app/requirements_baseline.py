"""Requirement baselines (Phase 3, VS-02, acceptance A01).

A baseline is one version of a project's requirements source. This module
extracts candidate requirements from Markdown or plain text, keeping for
each one the exact source excerpt and line numbers, any acceptance criteria,
and the reasons it is ambiguous. It also creates draft versions, edits
candidates and confirms a draft.

Confirming makes the draft's candidates the project's live requirements:
- unchanged requirements (same key and content hash) keep their results;
- changed ones get a "not assessed" result, so their earlier results no
  longer count;
- requirements the new version drops are retired, with their history kept.

Ambiguity checks are deterministic and each flag carries its reason. A
reviewer resolves a flag by editing the candidate or by accepting it as
written, and the acceptance is recorded on that candidate.
"""
import hashlib
import re
from typing import Any
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assurance import infer_requirement_category, infer_requirement_priority
from app.db.models import AssuranceProject, ProjectRequirement, RequirementBaseline, RequirementVerification, User

MAX_SOURCE_CHARS = 200_000
MAX_CANDIDATES = 300

_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")
_BULLET = re.compile(r"^(\s*)(?:[-*+]\s+(?:\[[ xX]\]\s+)?|\d+[.)]\s+)(.+)$")
_AC_LABEL = re.compile(r"^\s*(?:[-*+]\s+)?\**\s*(acceptance criteria|ac)\s*\**\s*:?\s*\**\s*$", re.I)
_GWT = re.compile(r"^\s*(?:[-*+]\s+)?(given|when|then|and)\b\s+(.+)$", re.I)

_VAGUE = ("fast", "quick", "quickly", "easy", "easily", "user-friendly", "user friendly", "intuitive", "simple",
          "seamless", "robust", "scalable", "modern", "nice", "appropriate", "as needed", "flexible", "efficient",
          "good", "better", "best", "etc", "and so on", "and/or", "secure")
_UNDECIDED = re.compile(r"\b(tbd|tbc|todo)\b|\?\?", re.I)


@dataclass
class Candidate:
    title: str
    description: str
    acceptance_criteria: list[str]
    source_excerpt: str
    source_ref: str
    category: str = "general"
    priority: str = "must"
    ambiguities: list[str] = field(default_factory=list)


def _clean(text: str) -> str:
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"`(.+?)`", r"\1", text)
    return text.strip()


def _split_title(body: str) -> tuple[str, str]:
    for sep in (":", " — ", " - "):
        if sep in body and len(body.split(sep, 1)[0]) <= 80:
            title, desc = body.split(sep, 1)
            if title.strip() and desc.strip():
                return title.strip()[:240], desc.strip()
    return body[:240], body


def find_ambiguities(title: str, description: str, criteria: list[str]) -> list[str]:
    """Reasons a requirement can't be checked as written. Empty means clear enough."""
    reasons: list[str] = []
    if not criteria:
        reasons.append("No acceptance criteria: add how to tell it's done.")
    text = f" {title} {description} ".lower()
    crit = " ".join(criteria).lower()
    for term in _VAGUE:
        if re.search(rf"(?<![a-z]){re.escape(term)}(?![a-z])", text) and not re.search(r"\d", text + crit):
            label = {"etc": "etc.", "and/or": "and/or"}.get(term, term)
            reasons.append(f"Vague wording ('{label}'): state a measurable target.")
            break
    if _UNDECIDED.search(text + crit):
        reasons.append("Marked as undecided (TBD/TODO/??).")
    return reasons


def content_hash(title: str, description: str, criteria: list[str]) -> str:
    norm = lambda s: re.sub(r"\s+", " ", s.strip().lower())  # noqa: E731
    return hashlib.sha256("\x1f".join([norm(title), norm(description), *[norm(c) for c in criteria]]).encode()).hexdigest()


def extract_candidates(source: str) -> list[Candidate]:
    """Candidate requirements from Markdown or plain text, with exact excerpts."""
    lines = source.splitlines()
    section = "Requirements"
    out: list[dict] = []
    cur: dict | None = None
    # Indent of an "Acceptance criteria:" label inside the current item, or None.
    # Bullets at that indent or deeper are criteria; a label at the left margin
    # takes the bullets right after it, up to the next blank line.
    ac_indent: int | None = None
    blank_since_ac = False

    def close(end: int) -> None:
        nonlocal cur, ac_indent
        if cur is not None:
            while end > cur["start"] and not lines[end - 1].strip():
                end -= 1
            cur["end"] = end
            out.append(cur)
        cur, ac_indent = None, None

    def indent(text: str) -> int:
        return len(text) - len(text.lstrip(" \t"))

    for i, raw in enumerate(lines, 1):
        if not raw.strip():
            blank_since_ac = ac_indent is not None
            continue
        if m := _HEADING.match(raw):
            close(i - 1)
            section = _clean(m.group(1))[:120]
            continue
        if cur is not None and _AC_LABEL.match(raw):
            ac_indent, blank_since_ac, cur["end"] = indent(raw), False, i
            continue
        b = _BULLET.match(raw)
        in_ac = ac_indent is not None and (
            (ac_indent > 0 and indent(raw) >= ac_indent) or (ac_indent == 0 and not blank_since_ac))
        nested = b is not None and len(b.group(1)) >= 2
        if cur is not None and (nested or in_ac or (not b and _GWT.match(raw))):
            text = b.group(2) if b else raw.strip()
            cur["criteria"].append(_clean(text))
            cur["end"] = i
            continue
        if b:
            close(i - 1)
            body = _clean(b.group(2))
            if len(body) >= 4:
                cur = {"body": body, "start": i, "end": i, "section": section, "criteria": [], "extra": []}
            continue
        if cur is not None:  # continuation line of the current item
            cur["extra"].append(_clean(raw))
            cur["end"] = i
    close(len(lines))

    if not out:  # no list items: one candidate per paragraph
        start = None
        for i, raw in enumerate([*lines, ""], 1):
            if raw.strip() and not _HEADING.match(raw):
                start = start or i
            elif start is not None:
                body = " ".join(_clean(x) for x in lines[start - 1:i - 1])
                if len(body) >= 8:
                    out.append({"body": body, "start": start, "end": i - 1, "section": section, "criteria": [],
                                "extra": []})
                start = None
            if m := _HEADING.match(raw):
                section = _clean(m.group(1))[:120]

    seen: set[str] = set()
    result: list[Candidate] = []
    for item in out:
        title, desc = _split_title(item["body"])
        if item["extra"]:
            desc = " ".join([desc, *item["extra"]])
        if title.lower() in seen:
            continue
        seen.add(title.lower())
        excerpt = "\n".join(lines[item["start"] - 1:item["end"]]).rstrip()
        ref = f"L{item['start']}" if item["start"] == item["end"] else f"L{item['start']}-L{item['end']}"
        combined = f"{title} {desc}"
        result.append(Candidate(
            title=title, description=desc, acceptance_criteria=item["criteria"], source_excerpt=excerpt,
            source_ref=f"{item['section']} · {ref}"[:128], category=infer_requirement_category(combined),
            priority=infer_requirement_priority(combined),
            ambiguities=find_ambiguities(title, desc, item["criteria"]),
        ))
        if len(result) >= MAX_CANDIDATES:
            break
    return result


# --- Baseline lifecycle ------------------------------------------------------

def _candidate_json(c: Candidate, key: str) -> dict:
    return {"key": key, "title": c.title, "description": c.description, "category": c.category,
            "priority": c.priority, "acceptance_criteria": c.acceptance_criteria, "source_excerpt": c.source_excerpt,
            "source_ref": c.source_ref, "ambiguities": c.ambiguities, "accepted_ambiguity": False,
            "accepted_by": None, "content_hash": content_hash(c.title, c.description, c.acceptance_criteria)}


def _key_index(key: str) -> int:
    m = re.match(r"REQ-(\d+)$", key)
    return int(m.group(1)) if m else 0


async def create_draft(
    db: AsyncSession, project: AssuranceProject, user: User | None, *, source_text: str,
    source_kind: str = "markdown", source_name: str | None = None,
) -> RequirementBaseline:
    """A new draft version from `source_text`. Keys are reused for requirements
    whose title matches an existing one, so REQ-3 stays REQ-3 across versions."""
    if len(source_text) > MAX_SOURCE_CHARS:
        raise HTTPException(status_code=413, detail=f"The source is over {MAX_SOURCE_CHARS:,} characters.")
    if not source_text.strip():
        raise HTTPException(status_code=422, detail="The source is empty.")
    await db.execute(select(AssuranceProject.id).where(AssuranceProject.id == project.id).with_for_update())

    existing = (await db.execute(select(ProjectRequirement).where(ProjectRequirement.project_id == project.id))).scalars().all()
    by_title = {r.title.strip().lower(): r.key for r in existing}
    next_idx = max([_key_index(r.key) for r in existing] or [0]) + 1
    reqs: list[dict] = []
    for c in extract_candidates(source_text):
        key = by_title.get(c.title.strip().lower())
        if key is None or any(r["key"] == key for r in reqs):
            key, next_idx = f"REQ-{next_idx}", next_idx + 1
        reqs.append(_candidate_json(c, key))
    if not reqs:
        raise HTTPException(status_code=422, detail="No requirements were found in the source.")

    version = ((await db.execute(select(func.max(RequirementBaseline.version))
                                 .where(RequirementBaseline.project_id == project.id))).scalar() or 0) + 1
    baseline = RequirementBaseline(
        project_id=project.id, workspace_id=project.workspace_id, version=version, status="draft",
        source_kind=source_kind, source_name=source_name, source_text=source_text,
        source_sha256=hashlib.sha256(source_text.encode()).hexdigest(), requirements_json=reqs,
        created_by_user_id=user.id if user else None,
    )
    db.add(baseline)
    await db.flush()
    return baseline


def _criteria_lines(text: str | None) -> list[str]:
    out = []
    for line in (text or "").splitlines():
        line = re.sub(r"^\s*(?:[-*+]|\d+[.)]|\[[ xX]\])\s*", "", line).strip()
        if line:
            out.append(line)
    return out


def _live_json(row: ProjectRequirement) -> dict:
    """A live requirement carried into a new draft unchanged, so confirming
    the draft leaves it as it is (same key, same content hash)."""
    criteria = list(row.acceptance_criteria or [])
    return {"key": row.key, "title": row.title, "description": row.description or "", "category": row.category,
            "priority": row.priority, "acceptance_criteria": criteria, "source_excerpt": row.source_excerpt or "",
            "source_ref": row.source_ref, "ambiguities": [], "accepted_ambiguity": False, "accepted_by": None,
            "content_hash": row.content_hash or content_hash(row.title, row.description or "", criteria),
            "carried_over": True}


async def create_draft_from_tickets(
    db: AsyncSession, project: AssuranceProject, user: User | None, tickets: list, *, max_requirements: int,
) -> tuple[RequirementBaseline | None, list[str], list[str]]:
    """A draft that keeps every live requirement and adds one candidate per new
    ticket, for a reviewer to confirm like any other source (A01).

    Returns (draft or None, imported ticket keys, skipped ticket keys). Tickets
    already live, already waiting in an open draft, or over the plan limit are
    skipped."""
    await db.execute(select(AssuranceProject.id).where(AssuranceProject.id == project.id).with_for_update())
    rows = (await db.execute(select(ProjectRequirement).where(ProjectRequirement.project_id == project.id))).scalars().all()
    live = [r for r in rows if r.retired_at is None]
    for r in live:  # rows added by hand before content hashes existed
        if not r.content_hash:
            r.content_hash = content_hash(r.title, r.description or "", list(r.acceptance_criteria or []))
    drafts = (await db.execute(select(RequirementBaseline).where(
        RequirementBaseline.project_id == project.id, RequirementBaseline.status == "draft"))).scalars().all()
    known = {r.source_ref for r in live if r.source_ref} | {
        c.get("source_ref") for d in drafts for c in d.requirements_json if c.get("source_ref")}
    next_idx = max([_key_index(r.key) for r in rows] or [0]) + 1
    for d in drafts:
        next_idx = max([next_idx] + [_key_index(c["key"]) + 1 for c in d.requirements_json])

    reqs = [_live_json(r) for r in live]
    imported: list[str] = []
    skipped: list[str] = []
    source_parts = []
    for t in tickets:
        ref = f"TICKET:{t.key}"
        if ref in known or len(reqs) >= max_requirements:
            skipped.append(t.key)
            continue
        criteria = _criteria_lines(t.acceptance_criteria)
        description = _clean(t.description or "") or t.title.strip()
        excerpt = "\n".join(p for p in (f"{t.key}: {t.title}", t.description or "", t.acceptance_criteria or "") if p.strip())
        combined = f"{t.title} {description} {' '.join(criteria)}"
        c = Candidate(title=_clean(t.title)[:255], description=description, acceptance_criteria=criteria,
                      source_excerpt=excerpt[:2000], source_ref=ref, category=infer_requirement_category(combined),
                      priority=infer_requirement_priority(combined),
                      ambiguities=find_ambiguities(t.title, description, criteria))
        reqs.append(_candidate_json(c, f"REQ-{next_idx}"))
        next_idx += 1
        known.add(ref)
        imported.append(t.key)
        source_parts.append(f"## {t.key}: {t.title}\n\n{t.description or ''}\n\nAcceptance criteria:\n{t.acceptance_criteria or '(none)'}\n")
    if not imported:
        return None, imported, skipped

    source_text = "\n".join(source_parts)
    version = ((await db.execute(select(func.max(RequirementBaseline.version))
                                 .where(RequirementBaseline.project_id == project.id))).scalar() or 0) + 1
    baseline = RequirementBaseline(
        project_id=project.id, workspace_id=project.workspace_id, version=version, status="draft",
        source_kind="tickets", source_name=f"Jira/Linear import ({len(imported)} ticket(s))", source_text=source_text,
        source_sha256=hashlib.sha256(source_text.encode()).hexdigest(), requirements_json=reqs,
        created_by_user_id=user.id if user else None,
    )
    db.add(baseline)
    await db.flush()
    return baseline, imported, skipped


def edit_candidate(baseline: RequirementBaseline, key: str, changes: dict, lock_version: int) -> dict:
    """Edit one draft candidate; its ambiguity flags are recomputed from the new text."""
    _check_draft(baseline, lock_version)
    reqs = [dict(r) for r in baseline.requirements_json]
    item = next((r for r in reqs if r["key"] == key), None)
    if item is None:
        raise HTTPException(status_code=404, detail=f"{key} isn't in this baseline.")
    for name in ("title", "description", "category", "priority", "acceptance_criteria"):
        if changes.get(name) is not None:
            item[name] = changes[name]
    item["acceptance_criteria"] = [c.strip() for c in item["acceptance_criteria"] if c and c.strip()]
    item["ambiguities"] = find_ambiguities(item["title"], item["description"], item["acceptance_criteria"])
    item["accepted_ambiguity"], item["accepted_by"] = False, None
    item["content_hash"] = content_hash(item["title"], item["description"], item["acceptance_criteria"])
    baseline.requirements_json = reqs
    baseline.lock_version += 1
    return item


def remove_candidate(baseline: RequirementBaseline, key: str, lock_version: int) -> None:
    _check_draft(baseline, lock_version)
    reqs = [r for r in baseline.requirements_json if r["key"] != key]
    if len(reqs) == len(baseline.requirements_json):
        raise HTTPException(status_code=404, detail=f"{key} isn't in this baseline.")
    if not reqs:
        raise HTTPException(status_code=422, detail="A baseline needs at least one requirement.")
    baseline.requirements_json = reqs
    baseline.lock_version += 1


def _check_draft(baseline: RequirementBaseline, lock_version: int) -> None:
    if baseline.status != "draft":
        raise HTTPException(status_code=409, detail=f"Version {baseline.version} is {baseline.status} and can't change.")
    if baseline.lock_version != lock_version:
        raise HTTPException(status_code=409, detail="This baseline changed since you loaded it. Reload and try again.")


async def confirm(
    db: AsyncSession, baseline: RequirementBaseline, project: AssuranceProject, user: User, *,
    lock_version: int, accept_as_written: list[str],
) -> dict[str, list[str]]:
    """Make a draft the project's live requirements. Returns the keys added,
    changed, unchanged and retired."""
    await db.execute(select(AssuranceProject.id).where(AssuranceProject.id == project.id).with_for_update())
    await db.refresh(baseline)
    _check_draft(baseline, lock_version)
    actor = user.email or user.github_login or str(user.id)
    reqs = [dict(r) for r in baseline.requirements_json]
    accept = set(accept_as_written)
    unresolved = []
    for r in reqs:
        if r["ambiguities"] and not r["accepted_ambiguity"]:
            if r["key"] in accept:
                r["accepted_ambiguity"], r["accepted_by"] = True, actor
            else:
                unresolved.append(r["key"])
    if unresolved:
        raise HTTPException(status_code=422, detail={
            "message": "Resolve these ambiguous requirements first: edit them or accept them as written.",
            "keys": unresolved})

    now = datetime.now(timezone.utc)
    rows = {r.key: r for r in (await db.execute(
        select(ProjectRequirement).where(ProjectRequirement.project_id == project.id))).scalars()}
    verified_ids = set((await db.execute(select(RequirementVerification.requirement_id).where(
        RequirementVerification.requirement_id.in_([r.id for r in rows.values()])))).scalars()) if rows else set()
    result: dict[str, list[str]] = {"added": [], "changed": [], "unchanged": [], "retired": []}
    for r in reqs:
        row = rows.get(r["key"])
        if row is None:
            row = ProjectRequirement(project_id=project.id, key=r["key"])
            db.add(row)
            result["added"].append(r["key"])
        elif row.retired_at is None and row.content_hash == r["content_hash"]:
            result["unchanged"].append(r["key"])
        else:
            result["changed"].append(r["key"])
            if row.id in verified_ids:
                db.add(RequirementVerification(
                    requirement_id=row.id, status="not_assessed", confidence_band="low", score=0, method="baseline_change",
                    rationale=f"The requirement changed in baseline version {baseline.version}; earlier results no longer apply.",
                ))
        row.title, row.description = r["title"][:255], r["description"]
        row.category, row.priority = r["category"], r["priority"]
        row.acceptance_criteria, row.source_excerpt, row.source_ref = r["acceptance_criteria"], r["source_excerpt"], r["source_ref"]
        row.content_hash, row.baseline_id, row.retired_at = r["content_hash"], baseline.id, None
    keep = {r["key"] for r in reqs}
    for key, row in rows.items():
        if key not in keep and row.retired_at is None:
            row.retired_at = now
            result["retired"].append(key)

    previous = (await db.execute(select(RequirementBaseline).where(
        RequirementBaseline.project_id == project.id, RequirementBaseline.status == "confirmed"))).scalars().all()
    for p in previous:
        p.status = "superseded"
    baseline.requirements_json = reqs
    baseline.status, baseline.confirmed_by_user_id, baseline.confirmed_at = "confirmed", user.id, now
    baseline.lock_version += 1
    project.spec_markdown = baseline.source_text
    return result


def active_requirements(project_id: uuid.UUID) -> Select[Any]:
    """Live requirements of a project: retired rows are excluded."""
    return select(ProjectRequirement).where(ProjectRequirement.project_id == project_id,
                                            ProjectRequirement.retired_at.is_(None))
