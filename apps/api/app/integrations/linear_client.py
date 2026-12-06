"""
Linear ticket sync client (Step 5) using Linear's GraphQL API.

Supports both per-workspace `Integration(provider="linear")` API keys and
process-global `LINEAR_API_KEY` env fallback.
"""
import httpx

from app.config import get_settings

settings = get_settings()

LINEAR_GRAPHQL_URL = "https://api.linear.app/graphql"

_LINEAR_TYPE_TO_STATUS = {
    "triage": "todo",
    "backlog": "todo",
    "unstarted": "todo",
    "started": "in_progress",
    "completed": "done",
    "canceled": "done",
}

_ISSUES_QUERY = """
query SyncIssues($filter: IssueFilter) {
  issues(first: 100, orderBy: updatedAt, filter: $filter) {
    nodes {
      identifier
      title
      description
      state {
        name
        type
      }
    }
  }
}
"""


def _normalize_linear_status(state_obj: dict) -> str:
    state_type = (state_obj.get("type") or "").lower()
    if state_type in _LINEAR_TYPE_TO_STATUS:
        return _LINEAR_TYPE_TO_STATUS[state_type]
    name = (state_obj.get("name") or "").strip().lower().replace(" ", "_")
    if name in ("done", "completed", "canceled"):
        return "done"
    if name in ("in_progress", "in_review"):
        return name
    return "todo"


async def fetch_linear_issues(
    *,
    api_key: str | None = None,
    team_key: str | None = None,
) -> list[dict]:
    resolved_key = (api_key or settings.linear_api_key or "").strip()
    if not resolved_key:
        raise RuntimeError("Linear sync is not configured (LINEAR_API_KEY unset)")

    variables: dict = {"filter": {"team": {"key": {"eq": team_key}}}} if team_key else {"filter": None}
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.post(
            LINEAR_GRAPHQL_URL,
            headers={"Authorization": resolved_key, "Content-Type": "application/json"},
            json={"query": _ISSUES_QUERY, "variables": variables},
        )
        resp.raise_for_status()
        body = resp.json()

    if body.get("errors"):
        raise RuntimeError(f"Linear GraphQL error: {body['errors'][0].get('message', 'unknown error')}")

    nodes = ((body.get("data") or {}).get("issues") or {}).get("nodes") or []
    return [
        {
            "key": node["identifier"],
            "title": node.get("title") or node["identifier"],
            "description": node.get("description"),
            "status": _normalize_linear_status(node.get("state") or {}),
            "assignee_github_login": None,
        }
        for node in nodes
    ]
