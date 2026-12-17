"""
GitHub App client: mints short-lived installation tokens and fetches
commit/PR diffs + surrounding file context. Mostly read-only scopes —
Pull requests (write) and Issues (write) were added in Phase 4 for PR
Workflow Automation (see app/pr_policy.py, app/workers/pr_policy.py): adding
labels, requesting reviewers, and auto-approving narrowly-safe PRs. Every
write function below is called only from behind its own FeatureFlag,
default off.
"""
import time
from datetime import datetime

import jwt
from github import Auth, Github, GithubIntegration
from github.GithubException import GithubException

from app.config import get_settings

settings = get_settings()

# Fixed label set + colors applied by PR Workflow Automation — same labels
# for every workspace, not per-workspace configurable yet. Matches the
# classification labels app/pr_policy.py can return.
_POLICY_LABEL_COLORS = {
    "new-contributor": "0E8A16",
    "missing-tests": "D93F0B",
    "needs-security-review": "B60205",
    "large-pr": "FBCA04",
    "safe-changes": "0052CC",
}


def _app_jwt() -> str:
    """Sign a short-lived JWT as the GitHub App itself (used to mint installation tokens)."""
    now = int(time.time())
    payload = {"iat": now - 60, "exp": now + 9 * 60, "iss": settings.github_app_id}
    return jwt.encode(payload, settings.github_app_private_key, algorithm="RS256")


def get_installation_client(installation_id: int) -> Github:
    auth = Auth.AppAuth(settings.github_app_id, settings.github_app_private_key).get_installation_auth(
        installation_id
    )
    return Github(auth=auth)


def format_file_patches(files) -> str:
    """Render GitHub's per-file `patch` fragments as a git-style unified diff.

    GitHub's Commit/PR file APIs return each file's hunks without the
    `diff --git` / `---` / `+++` headers. Joining bare hunks loses which file
    every line belongs to, which every downstream consumer (provenance,
    static audit, verification engines) needs. A file GitHub returns without
    a patch (binary, or too large) keeps its header and an explicit
    `# patch omitted` marker so readers know its content was not supplied.
    """
    out: list[str] = []
    for f in files:
        path = f.filename
        old = getattr(f, "previous_filename", None) or path
        status = getattr(f, "status", "modified")
        out.append(f"diff --git a/{old} b/{path}")
        out.append("--- /dev/null" if status == "added" else f"--- a/{old}")
        out.append("+++ /dev/null" if status == "removed" else f"+++ b/{path}")
        if f.patch:
            out.append(f.patch.rstrip("\n"))
        else:
            out.append(f"# patch omitted by GitHub for {path} (binary or too large)")
    return "\n".join(out)


def fetch_commit_diff(installation_id: int, repo_full_name: str, sha: str) -> str:
    """Fetch the unified diff for a single commit."""
    gh = get_installation_client(installation_id)
    repo = gh.get_repo(repo_full_name)
    commit = repo.get_commit(sha)
    return format_file_patches(commit.files)


def fetch_commit_details(installation_id: int, repo_full_name: str, sha: str) -> dict:
    """
    Same GitHub Commit API call as fetch_commit_diff, but also returns the
    real additions/deletions/file-path stats GitHub already computes per
    file — needed for PR Size, Rework Rate, and Refactor Rate (app/metrics.py)
    without a second round-trip for the same commit.
    """
    gh = get_installation_client(installation_id)
    repo = gh.get_repo(repo_full_name)
    commit = repo.get_commit(sha)
    files = list(commit.files)
    return {
        "diff": format_file_patches(files),
        "additions": sum(f.additions for f in files),
        "deletions": sum(f.deletions for f in files),
        "file_paths": [f.filename for f in files],
    }


def fetch_pull_request_diff(installation_id: int, repo_full_name: str, number: int) -> str:
    gh = get_installation_client(installation_id)
    repo = gh.get_repo(repo_full_name)
    pr = repo.get_pull(number)
    return format_file_patches(pr.get_files())


def fetch_repo_tree(installation_id: int, repo_full_name: str, branch: str) -> list[str]:
    """
    Real file paths from the repo's default branch, via the Git Trees API
    (recursive) — used by the Onboarding Doc Generator so the doc reflects
    the codebase's actual structure rather than an assumed one.
    """
    gh = get_installation_client(installation_id)
    repo = gh.get_repo(repo_full_name)
    branch_ref = repo.get_branch(branch)
    tree = repo.get_git_tree(branch_ref.commit.sha, recursive=True)
    return [entry.path for entry in tree.tree if entry.type == "blob"]


def fetch_pull_request_files(installation_id: int, repo_full_name: str, number: int) -> list[str]:
    """Just the touched file paths for a PR — the fast, LLM-independent input
    app/pr_policy.py classifies on. Separate from fetch_pull_request_diff,
    which fetches full patch text for the (slower, LLM-dependent) evidence
    pipeline; this needs only filenames."""
    gh = get_installation_client(installation_id)
    repo = gh.get_repo(repo_full_name)
    pr = repo.get_pull(number)
    return [f.filename for f in pr.get_files()]


def add_labels(installation_id: int, repo_full_name: str, pr_number: int, labels: list[str]) -> None:
    """Adds labels to a PR, auto-creating any that don't exist in the repo
    yet — GitHub's Issues API 404s on an unrecognized label name rather than
    creating it on the fly, so this checks/creates first."""
    gh = get_installation_client(installation_id)
    repo = gh.get_repo(repo_full_name)
    for label in labels:
        try:
            repo.get_label(label)
        except GithubException as exc:
            if exc.status != 404:
                raise
            repo.create_label(name=label, color=_POLICY_LABEL_COLORS.get(label, "999999"))
    issue = repo.get_issue(pr_number)  # PRs share the Issues API for labels
    issue.add_to_labels(*labels)


def request_reviewers(installation_id: int, repo_full_name: str, pr_number: int, reviewers: list[str]) -> None:
    gh = get_installation_client(installation_id)
    repo = gh.get_repo(repo_full_name)
    pr = repo.get_pull(pr_number)
    pr.create_review_request(reviewers=reviewers)


def list_installation_repos(installation_id: int) -> list[dict]:
    """Every repo an installation can see — needed for "All repositories"
    installs, whose webhook payload carries no repo list."""
    auth = Auth.AppAuth(settings.github_app_id, settings.github_app_private_key)
    gi = GithubIntegration(auth=auth)
    installation = gi.get_app_installation(installation_id)
    return [{"id": r.id, "full_name": r.full_name} for r in installation.get_repos()]


def list_recent_commits(installation_id: int, repo_full_name: str, since: datetime | None, max_commits: int) -> list[dict]:
    """Recent commits on the default branch (newest first, merge commits
    skipped), for importing history when a repo is first connected."""
    gh = get_installation_client(installation_id)
    repo = gh.get_repo(repo_full_name)
    out: list[dict] = []
    commits = repo.get_commits(sha=repo.default_branch, since=since) if since else repo.get_commits(sha=repo.default_branch)
    for c in commits:
        if len(c.parents) > 1:
            continue
        out.append({
            "id": c.sha,
            "message": c.commit.message,
            "timestamp": c.commit.author.date.isoformat(),
            "author": {"username": c.author.login if c.author else (c.commit.author.name or "unknown")},
        })
        if len(out) >= max_commits:
            break
    return out
