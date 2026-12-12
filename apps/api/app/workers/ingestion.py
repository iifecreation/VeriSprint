"""
Ingestion worker jobs (Step 2): triggered by GitHub webhooks. Fetches the
commit/PR diff + surrounding context, stores the raw diff in object storage,
persists Commit/PullRequest rows, then hands off to the analysis job.
"""
import asyncio
import logging
import re
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select

from app.config import get_settings
from app.db.models import (
    AssuranceProject,
    Commit,
    Deployment,
    PullRequest,
    PullRequestReview,
    PullRequestSnapshot,
    Repo,
    Workspace,
    WorkspacePlanTier,
)
from app.db.session import AsyncSessionLocal
from app.integrations.github_client import (
    fetch_commit_details,
    fetch_pull_request_diff,
    fetch_pull_request_files,
    list_installation_repos,
    list_recent_commits,
)
from app.integrations.object_storage import put_raw_diff
from app.pr_checks import mark_superseded
from app.queue.outbox import flush_outbox_events, queue_job

logger = logging.getLogger(__name__)

TICKET_KEY_RE = re.compile(r"\b([A-Z][A-Z0-9]+-\d+)\b")


def _extract_ticket_key(text: str) -> str | None:
    match = TICKET_KEY_RE.search(text or "")
    return match.group(1) if match else None


async def plan_allowed_repo_ids(db, workspace: Workspace) -> set[UUID] | None:
    """Repo IDs a workspace's plan lets VeriSprint analyse; None = every
    selected repo.

    Free-trial workspaces get their first TRIAL_MAX_REPOS repos that are both
    reachable (is_active) and selected by an admin (analysis_enabled), by
    connection order with ties broken by id; paid plans get every selected
    repo. Without this, an "All repositories" install on a large org would run
    thousands of paid AI analyses for a workspace that never subscribes.

    This is a ranking over the stored rows, not a counter, so concurrent
    callers always agree on the same set (acceptance R08)."""
    if workspace.plan_tier != WorkspacePlanTier.FREE:
        return None
    rows = await db.execute(
        select(Repo.id)
        .where(Repo.workspace_id == workspace.id, Repo.is_active.is_(True), Repo.analysis_enabled.is_(True))
        .order_by(Repo.created_at, Repo.id)
        .limit(get_settings().trial_max_repos)
    )
    return set(rows.scalars().all())


async def repo_within_plan(db, repo: Repo) -> bool:
    """True when VeriSprint may analyse this repo: reachable, selected by an
    admin, and inside the plan's repo entitlement."""
    if not repo.is_active or not repo.analysis_enabled:
        return False
    workspace = await db.get(Workspace, repo.workspace_id)
    if workspace is None:
        return False
    allowed = await plan_allowed_repo_ids(db, workspace)
    return allowed is None or repo.id in allowed


async def _ingest_commits(db, repo: Repo, installation_id: int, commit_payloads: list[dict]) -> list:
    """Store each not-yet-seen commit (diff in object storage, row in the DB)
    and queue its analysis. Shared by push webhooks and history import."""
    outbox_events = []
    for commit_payload in commit_payloads:
        existing = await db.execute(
            select(Commit).where(Commit.repo_id == repo.id, Commit.sha == commit_payload["id"])
        )
        if existing.scalar_one_or_none() is not None:
            continue

        details = await asyncio.to_thread(
            fetch_commit_details, installation_id, repo.full_name, commit_payload["id"]
        )
        object_key = f"{repo.id}/{commit_payload['id']}.diff"
        await asyncio.to_thread(put_raw_diff, object_key, details["diff"])

        # The push payload's own added/modified/removed lists are the
        # commit's *tree-diff* paths; GitHub's Commit API `files` list
        # (details["file_paths"]) is the authoritative source we already
        # paid the API call for — prefer it, falling back to the webhook
        # payload only if the API returned nothing (e.g. a huge commit
        # GitHub truncates the files list for).
        touched_paths = details["file_paths"] or (
            commit_payload.get("added", []) + commit_payload.get("modified", []) + commit_payload.get("removed", [])
        )
        commit = Commit(
            repo_id=repo.id,
            sha=commit_payload["id"],
            author_github_login=commit_payload.get("author", {}).get("username", "unknown"),
            message=commit_payload["message"],
            committed_at=datetime.fromisoformat(commit_payload["timestamp"]).astimezone(timezone.utc),
            raw_diff_object_key=object_key,
            files_changed=len(touched_paths),
            additions=details["additions"],
            deletions=details["deletions"],
            touched_file_paths=touched_paths,
            linked_ticket_key=_extract_ticket_key(commit_payload["message"]),
            status="ingested",
        )
        db.add(commit)
        await db.flush()

        outbox_events.append(queue_job(db, "analyze_commit", str(commit.id)))
        outbox_events.append(queue_job(db, "classify_code_provenance", str(commit.id)))
    return outbox_events


async def repo_for_event(db, payload: dict) -> Repo | None:
    """R11: find the repo a GitHub event is about, scoped to the installation
    that sent it. A repo name alone isn't unique: after an uninstall and
    reinstall, or when two customers connect the same repo, an unscoped
    lookup either fails on two rows or routes events to the wrong workspace."""
    installation_id = (payload.get("installation") or {}).get("id")
    full_name = (payload.get("repository") or {}).get("full_name")
    if installation_id is None or full_name is None:
        return None
    return (
        await db.execute(
            select(Repo)
            .join(Workspace, Workspace.id == Repo.workspace_id)
            .where(Workspace.github_installation_id == installation_id, Repo.full_name == full_name)
        )
    ).scalar_one_or_none()


async def ingest_push(ctx, payload: dict) -> None:
    """arq job: handle a GitHub `push` webhook event."""
    installation_id = payload["installation"]["id"]

    async with AsyncSessionLocal() as db:
        repo = await repo_for_event(db, payload)
        if repo is None:
            return  # repo not yet registered (installation webhook lagging)
        if not await repo_within_plan(db, repo):
            return  # beyond the trial's repo allowance

        outbox_events = await _ingest_commits(db, repo, installation_id, payload.get("commits", []))
        if outbox_events:
            has_assurance = (
                await db.execute(select(AssuranceProject.id).where(AssuranceProject.repo_id == repo.id).limit(1))
            ).first() is not None
            if has_assurance:
                outbox_events.append(queue_job(db, "reverify_repo_assurance_projects", str(repo.id),
                                               revision=payload.get("after")))
        await db.commit()
        await flush_outbox_events(db, outbox_events)


async def sync_installation_repos(ctx, installation_id: int) -> dict[str, int]:
    """arq job: make sure every repo the installation can see has a Repo row,
    then import recent history for the new ones. Covers "All repositories"
    installs (no repo list in the webhook) and repos added later."""
    async with AsyncSessionLocal() as db:
        workspace = (
            await db.execute(select(Workspace).where(Workspace.github_installation_id == installation_id))
        ).scalar_one_or_none()
        if workspace is None:
            return {"created": 0}
        visible = await asyncio.to_thread(list_installation_repos, installation_id)
        # One discovery run at a time per workspace (R08): two racing runs
        # would both insert the same repos and one would fail. Locked after
        # the GitHub call, so the lock is short; re-read in case a reinstall
        # moved the workspace to another installation meanwhile (R11).
        locked = (
            await db.execute(
                select(Workspace).where(Workspace.id == workspace.id).with_for_update()
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        if locked is None or locked.github_installation_id != installation_id:
            return {"created": 0}
        existing = {
            r.github_repo_id: r
            for r in (await db.execute(select(Repo).where(Repo.workspace_id == workspace.id))).scalars().all()
        }
        outbox_events = []
        created = 0
        repos: list[Repo] = []
        for item in visible:
            repo = existing.get(item["id"])
            if repo is None:
                repo = Repo(workspace_id=workspace.id, github_repo_id=item["id"], full_name=item["full_name"])
                db.add(repo)
                created += 1
            else:
                # Back after a reinstall (R11), or renamed on GitHub.
                repo.is_active = True
                repo.full_name = item["full_name"]
            repos.append(repo)
        # Repos this installation can no longer see stop receiving work.
        visible_ids = {item["id"] for item in visible}
        for gh_id, repo in existing.items():
            if gh_id not in visible_ids:
                repo.is_active = False
        await db.flush()
        # Decide the plan once, after every row exists. Deciding inside the
        # loop let each newly inserted repo briefly rank "first" (rows from one
        # transaction share created_at), queueing a backfill per repo.
        # No history is imported until an admin confirms the import budget
        # (VS-01); until then discovery only records what the install can see.
        if workspace.import_confirmed_at is not None:
            outbox_events = await queue_history_imports(db, workspace, repos)
        await db.commit()
        await flush_outbox_events(db, outbox_events)
        return {"created": created, "backfills": len(outbox_events)}


async def queue_history_imports(db, workspace: Workspace, repos: list[Repo]) -> list:
    """Queue a history import for each repo that is selected, inside the plan
    and not yet imported; mark the rest so the onboarding screen can say why.
    Returns the outbox events for the caller to flush after commit."""
    allowed = await plan_allowed_repo_ids(db, workspace)
    events = []
    for repo in repos:
        if not repo.is_active or not repo.analysis_enabled:
            continue
        if allowed is not None and repo.id not in allowed:
            if repo.import_status in ("not_started", "not_in_plan"):
                repo.import_status = "not_in_plan"
            continue
        if repo.import_status in ("queued", "running", "done"):
            continue
        has_commits = (await db.execute(select(Commit.id).where(Commit.repo_id == repo.id).limit(1))).first()
        if has_commits:
            repo.import_status = "done"
            continue
        repo.import_status = "queued"
        repo.import_error = None
        events.append(queue_job(db, "backfill_repo_history", str(repo.id)))
    return events


IMPORT_BATCH_SIZE = 10


async def backfill_repo_history(ctx, repo_id: str) -> dict[str, int]:
    """arq job: import the last BACKFILL_DAYS of default-branch commits (up to
    BACKFILL_MAX_COMMITS) so a newly connected repo has evidence on day one.
    Records progress on the repo (running, then done or failed) for the
    onboarding screen."""
    settings = get_settings()
    async with AsyncSessionLocal() as db:
        repo = await db.get(Repo, UUID(repo_id))
        if repo is None or not await repo_within_plan(db, repo):
            return {"imported": 0}
        workspace = await db.get(Workspace, repo.workspace_id)
        if workspace is None or workspace.github_installation_id is None or workspace.import_confirmed_at is None:
            return {"imported": 0}
        repo.import_status = "running"
        repo.import_error = None
        await db.commit()
        installation_id, full_name = workspace.github_installation_id, repo.full_name
        outbox_events: list = []
        try:
            since = datetime.now(timezone.utc) - timedelta(days=settings.backfill_days)
            commits = await asyncio.to_thread(
                list_recent_commits, installation_id, full_name, since, settings.backfill_max_commits
            )
            if not commits:
                # A quiet repo would otherwise stay empty — fall back to its most
                # recent commits, however old.
                commits = await asyncio.to_thread(
                    list_recent_commits, installation_id, full_name, None, min(20, settings.backfill_max_commits),
                )
            # Oldest first, so evidence accumulates in the order the work happened.
            ordered = list(reversed(commits))
            known = set((await db.execute(select(Commit.sha).where(
                Commit.repo_id == repo.id, Commit.sha.in_([c["id"] for c in ordered])))).scalars())
            repo.import_total = len(ordered)
            repo.import_done = sum(1 for c in ordered if c["id"] in known)  # resumed: already stored
            await db.commit()
            # R06: store in batches, each committed with its analysis jobs, so
            # progress is visible and a failure keeps every finished batch.
            todo = [c for c in ordered if c["id"] not in known]
            for start in range(0, len(todo), IMPORT_BATCH_SIZE):
                batch = todo[start:start + IMPORT_BATCH_SIZE]
                events = await _ingest_commits(db, repo, installation_id, batch)
                repo.import_done += len(batch)
                await db.commit()
                await flush_outbox_events(db, events)
                outbox_events.extend(events)
            repo.import_status = "done"
            repo.import_finished_at = datetime.now(timezone.utc)
            await db.commit()
        except Exception as exc:
            await db.rollback()
            failed = await db.get(Repo, UUID(repo_id))
            if failed is not None:
                failed.import_status = "failed"
                # The error class only: messages from HTTP clients can carry URLs or tokens.
                failed.import_error = f"Import failed ({type(exc).__name__}). Retry, or check the GitHub App's access."
                await db.commit()
            raise
        return {"imported": len(outbox_events) // 2}


async def ingest_pull_request(ctx, payload: dict) -> None:
    """arq job: handle a GitHub `pull_request` webhook event."""
    action = payload.get("action")
    if action not in ("opened", "edited", "synchronize", "closed", "review_requested"):
        return

    repo_full_name = payload["repository"]["full_name"]
    installation_id = payload["installation"]["id"]
    pr_payload = payload["pull_request"]

    async with AsyncSessionLocal() as db:
        repo = await repo_for_event(db, payload)
        if repo is None or not await repo_within_plan(db, repo):
            return

        existing = await db.execute(
            select(PullRequest).where(PullRequest.repo_id == repo.id, PullRequest.number == pr_payload["number"])
        )
        pr = existing.scalar_one_or_none()
        title = pr_payload["title"]
        body = pr_payload.get("body") or ""
        ticket_key = _extract_ticket_key(title) or _extract_ticket_key(body)
        # Present on every `pull_request` delivery regardless of action —
        # GitHub's own diff stats, not re-derived from synthetic Commit rows.
        additions = pr_payload.get("additions", 0) or 0
        deletions = pr_payload.get("deletions", 0) or 0
        changed_files = pr_payload.get("changed_files", 0) or 0
        closed_at = (
            datetime.fromisoformat(pr_payload["closed_at"]).astimezone(timezone.utc)
            if pr_payload.get("closed_at")
            else None
        )
        merge_commit_sha = pr_payload.get("merge_commit_sha") if pr_payload.get("merged") else None
        head_sha = ((pr_payload.get("head") or {}).get("sha") or "").lower()
        if head_sha and action in ("opened", "synchronize"):
            # A10: new commits on the PR make earlier verification results stale.
            await mark_superseded(db, repo.id, pr_payload["number"], head_sha,
                                  f"New commits pushed to the PR (head {head_sha[:12]})")

        if pr is None:
            pr = PullRequest(
                repo_id=repo.id,
                number=pr_payload["number"],
                title=title,
                author_github_login=pr_payload["user"]["login"],
                state="merged" if pr_payload.get("merged") else pr_payload["state"],
                merged_at=(
                    datetime.fromisoformat(pr_payload["merged_at"]).astimezone(timezone.utc)
                    if pr_payload.get("merged_at")
                    else None
                ),
                opened_at=datetime.fromisoformat(pr_payload["created_at"]).astimezone(timezone.utc),
                closed_at=closed_at,
                body=body,
                linked_ticket_key=ticket_key,
                additions=additions,
                deletions=deletions,
                changed_files=changed_files,
                merge_commit_sha=merge_commit_sha,
                first_review_requested_at=datetime.now(timezone.utc) if action == "review_requested" else None,
            )
            db.add(pr)
        else:
            pr.title = title
            pr.state = "merged" if pr_payload.get("merged") else pr_payload["state"]
            pr.body = body
            pr.linked_ticket_key = ticket_key or pr.linked_ticket_key
            pr.additions = additions
            pr.deletions = deletions
            pr.changed_files = changed_files
            pr.closed_at = closed_at or pr.closed_at
            pr.merge_commit_sha = merge_commit_sha or pr.merge_commit_sha
            if action == "review_requested" and pr.first_review_requested_at is None:
                pr.first_review_requested_at = datetime.now(timezone.utc)

        await db.flush()

        outbox_events = []
        if action in ("opened", "synchronize"):
            head_sha = pr_payload["head"]["sha"]
            existing_snapshot = (
                await db.execute(
                    select(PullRequestSnapshot).where(
                        PullRequestSnapshot.pull_request_id == pr.id,
                        PullRequestSnapshot.head_sha == head_sha,
                    )
                )
            ).scalar_one_or_none()
            if existing_snapshot is None:
                diff = await asyncio.to_thread(
                    fetch_pull_request_diff, installation_id, repo_full_name, pr_payload["number"]
                )
                touched: list[str] | None
                try:
                    touched = await asyncio.to_thread(
                        fetch_pull_request_files, installation_id, repo_full_name, pr_payload["number"]
                    )
                except Exception:  # unknown, not empty: scoring then draws no conclusion (A02)
                    logger.warning("No file list for PR %s#%s", repo_full_name, pr_payload["number"], exc_info=True)
                    touched = None
                object_key = f"{repo.id}/pr-{pr_payload['number']}-{head_sha}.diff"
                await asyncio.to_thread(put_raw_diff, object_key, diff)
                # PR-level diffs live in PullRequestSnapshot rather than Commit so
                # cumulative PR diffs never collide with push-ingested commits on
                # (repo_id, sha) or pollute commit metrics and provenance.
                snapshot = PullRequestSnapshot(
                    repo_id=repo.id,
                    pull_request_id=pr.id,
                    head_sha=head_sha,
                    author_github_login=pr_payload["user"]["login"],
                    title=title,
                    body=body,
                    raw_diff_object_key=object_key,
                    touched_file_paths=touched,
                    linked_ticket_key=ticket_key,
                    status="ingested",
                )
                db.add(snapshot)
                await db.flush()
                outbox_events.append(queue_job(db, "analyze_pull_request_snapshot", str(snapshot.id)))

        await db.commit()
        await flush_outbox_events(db, outbox_events)


async def ingest_pull_request_review(ctx, payload: dict) -> None:
    """arq job: handle a GitHub `pull_request_review` webhook event — the
    source of PR Pickup Time, PR Review Time, and Review Depth (app/metrics.py).
    Only `submitted` reviews carry a real `submitted_at`; `dismissed`/`edited`
    actions touch a review we already have and aren't re-ingested here."""
    if payload.get("action") != "submitted":
        return

    review_payload = payload["review"]
    pr_payload = payload["pull_request"]

    async with AsyncSessionLocal() as db:
        repo = await repo_for_event(db, payload)
        if repo is None:
            return

        pr_result = await db.execute(
            select(PullRequest).where(PullRequest.repo_id == repo.id, PullRequest.number == pr_payload["number"])
        )
        pr = pr_result.scalar_one_or_none()
        if pr is None:
            return  # review arrived before the pull_request webhook that would have created this row — rare, not worth guessing a PR into existence for

        existing = await db.execute(
            select(PullRequestReview).where(PullRequestReview.github_review_id == review_payload["id"])
        )
        if existing.scalar_one_or_none() is not None:
            return

        db.add(
            PullRequestReview(
                pull_request_id=pr.id,
                github_review_id=review_payload["id"],
                reviewer_github_login=review_payload["user"]["login"],
                state=review_payload["state"],  # approved | changes_requested | commented
                submitted_at=datetime.fromisoformat(review_payload["submitted_at"]).astimezone(timezone.utc),
            )
        )
        await db.commit()


async def ingest_deployment_status(ctx, payload: dict) -> None:
    """arq job: handle a GitHub `deployment_status` webhook event — the real,
    non-guessed basis for Change Failure Rate and Mean Time to Restore (see
    app/benchmarks.py, app/metrics.py). Only fires for repos that actually
    use the GitHub Deployments API (Actions/Releases-based deploys); repos
    that don't simply never populate this table."""
    deployment_payload = payload["deployment"]
    status_payload = payload["deployment_status"]
    state = status_payload["state"]  # pending | success | failure | error | ...

    async with AsyncSessionLocal() as db:
        repo = await repo_for_event(db, payload)
        if repo is None:
            return

        existing = await db.execute(
            select(Deployment).where(
                Deployment.repo_id == repo.id, Deployment.github_deployment_id == deployment_payload["id"]
            )
        )
        deployment = existing.scalar_one_or_none()
        is_terminal = state in ("success", "failure", "error")
        resolved_at = (
            datetime.fromisoformat(status_payload["created_at"]).astimezone(timezone.utc) if is_terminal else None
        )

        if deployment is None:
            db.add(
                Deployment(
                    repo_id=repo.id,
                    github_deployment_id=deployment_payload["id"],
                    environment=deployment_payload.get("environment") or "production",
                    sha=deployment_payload["sha"],
                    state=state,
                    created_at_gh=datetime.fromisoformat(deployment_payload["created_at"]).astimezone(timezone.utc),
                    resolved_at_gh=resolved_at,
                )
            )
        else:
            deployment.state = state
            if resolved_at is not None:
                deployment.resolved_at_gh = resolved_at

        await db.commit()
