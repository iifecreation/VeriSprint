"""
Jira ticket sync client (Step 5).

Supports both per-workspace `Integration(provider="jira")` credentials and
process-global `JIRA_BASE_URL` / `JIRA_API_TOKEN` env fallback.
"""
import httpx

from app.config import get_settings

settings = get_settings()

_JIRA_CATEGORY_TO_STATUS = {
    "new": "todo",
    "indeterminate": "in_progress",
    "done": "done",
}


def _normalize_jira_status(status_obj: dict) -> str:
    category_key = ((status_obj.get("statusCategory") or {}).get("key") or "").lower()
    if category_key in _JIRA_CATEGORY_TO_STATUS:
        return _JIRA_CATEGORY_TO_STATUS[category_key]
    name = (status_obj.get("name") or "").strip().lower().replace(" ", "_")
    if name in ("done", "closed", "resolved"):
        return "done"
    if name in ("in_progress", "in_review"):
        return name
    return "todo"


def _extract_description(raw_desc: object) -> str | None:
    if isinstance(raw_desc, str):
        return raw_desc
    if not isinstance(raw_desc, dict):
        return None
    # Atlassian Document Format (ADF) -> plain text lines
    texts: list[str] = []

    def _walk(node: object) -> None:
        if isinstance(node, dict):
            if node.get("type") == "text" and isinstance(node.get("text"), str):
                texts.append(node["text"])
            for child in node.get("content") or []:
                _walk(child)
        elif isinstance(node, list):
            for child in node:
                _walk(child)

    _walk(raw_desc)
    joined = " ".join(texts).strip()
    return joined or None


async def fetch_jira_issues(
    project_key: str,
    *,
    base_url: str | None = None,
    api_token: str | None = None,
    email: str | None = None,
) -> list[dict]:
    resolved_base_url = (base_url or settings.jira_base_url or "").strip()
    resolved_token = (api_token or settings.jira_api_token or "").strip()
    if not resolved_base_url or not resolved_token:
        raise RuntimeError("Jira sync is not configured (JIRA_API_TOKEN / JIRA_BASE_URL unset)")

    headers = {"Accept": "application/json"}
    auth: tuple[str, str] | None = None
    if email:
        auth = (email, resolved_token)
    else:
        headers["Authorization"] = f"Bearer {resolved_token}"

    async with httpx.AsyncClient(base_url=resolved_base_url.rstrip("/"), timeout=20) as client:
        resp = await client.get(
            "/rest/api/3/search/jql",
            params={
                "jql": f"project = {project_key} ORDER BY updated DESC",
                "fields": "summary,description,status",
                "maxResults": 100,
            },
            headers=headers,
            auth=auth,
        )
        if resp.status_code == 404 or resp.status_code == 410:
            resp = await client.get(
                "/rest/api/3/search",
                params={"jql": f"project = {project_key} ORDER BY updated DESC"},
                headers=headers,
                auth=auth,
            )
        resp.raise_for_status()
        data = resp.json()

    issues = []
    for issue in data.get("issues", []):
        fields = issue.get("fields") or {}
        issues.append(
            {
                "key": issue["key"],
                "title": fields.get("summary") or issue["key"],
                "description": _extract_description(fields.get("description")),
                "status": _normalize_jira_status(fields.get("status") or {}),
                "assignee_github_login": None,
            }
        )
    return issues
