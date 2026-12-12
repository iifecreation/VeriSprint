"""Generate docs/transformation/inventory-generated.md from the running code.

Reads the real FastAPI route table (walking included routers), the arq
worker registry, SQLAlchemy metadata and the Settings model, then joins
them with the hand-maintained dispositions below. Re-run after every
phase so the inventory never drifts from the code:

    cd apps/api && JWT_SECRET=<any 32+ chars> python scripts/generate_inventory.py
"""
from __future__ import annotations

import importlib
import os
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("SENTRY_AGENT_HINTS", "0")

from fastapi.routing import APIRoute  # noqa: E402

from app.config import Settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
from app.queue.worker import WorkerSettings  # noqa: E402

importlib.import_module("app.db.models")

REPO_ROOT = Path(__file__).resolve().parents[3]
OUT = REPO_ROOT / "docs" / "transformation" / "inventory-generated.md"

# Disposition per router module, from 01_PRODUCT_REQUIREMENTS.md §2.
# keep | refactor | hide | retire | investigate
MODULE_DISPOSITION: dict[str, tuple[str, str]] = {
    "auth": ("keep", "Customer auth. Needs email verification, MFA for owners (Phase 1)."),
    "admin_auth": ("keep", "Separate operator auth. Needs MFA + one-time bootstrap audit (R07)."),
    "admin": ("refactor", "Operator console API. Add usage/cost, jobs, incidents, audited support access."),
    "billing": ("keep", "Stripe/Paystack. Live verification blocked on credentials."),
    "pricing": ("keep", "Plan catalogue. Zero/blank price rejected (R13)."),
    "github_app": ("keep", "Signed webhook + install flow. Needs checks:write, delivery dedupe review."),
    "repos": ("keep", "Repo selection/listing."),
    "tickets": ("refactor", "Becomes requirement/claim source (VS-02/VS-04)."),
    "integrations": ("keep", "Jira/Linear connection status (VS-02)."),
    "assurance": ("refactor", "Core of 2.0. Verifier is keyword overlap: false approvals (A02 fails)."),
    "client_portal": ("refactor", "Token portal -> milestones, decisions, disputes, expiring grants (VS-07)."),
    "reports": ("refactor", "Versioned, hashed assurance reports with exports (VS-08)."),
    "chat": ("keep", "Repo chat with citations; needs abstention + permission-aware retrieval."),
    "audit": ("keep", "Append-only audit log (DB triggers)."),
    "mcp_config": ("refactor", "MCP token stored in plaintext: hash it (Phase 1)."),
    "flags": ("keep", "Server-side feature flags (fail closed)."),
    "settings": ("keep", "Workspace settings."),
    "teams": ("keep", "Membership. Role model must grow to owner/admin/engineer/reviewer/client/viewer."),
    "contact": ("keep", "Public contact form."),
    "sso": ("keep", "Optional enterprise; behind workspace_sso flag."),
    "sso_config": ("keep", "Optional enterprise; behind workspace_sso flag."),
    "scim": ("refactor", "SCIM token stored in plaintext: hash it (Phase 1)."),
    "slack": ("keep", "Optional notifications."),
    "dashboard": ("refactor", "Consolidate into delivery-risk + verification overview (Phase 2)."),
    "accuracy": ("refactor", "Delivery accuracy -> verification overview."),
    "orphans": ("keep", "Orphan commits = unclaimed work evidence."),
    "sprints": ("investigate", "Sprint views; keep only if tied to verification."),
    "dora": ("keep", "Optional; show only measured metrics."),
    "standup": ("hide", "Legacy; off by default, not in primary nav."),
    "pulse": ("hide", "Team health surveys; export + retention before retirement."),
    "working_agreements": ("hide", "Preserve data; remove from default nav."),
    "capitalization": ("hide", "Preserve exports; no new development."),
    "allocation": ("hide", "Investment mix; preserve exports."),
    "efficiency": ("hide", "General productivity analytics; consolidate or hide."),
    "contributions": ("retire", "Per-person productivity ranking: retire from default product."),
    "value_stream": ("hide", "General analytics."),
    "forecast": ("hide", "General analytics."),
    "goals": ("hide", "General analytics."),
    "risk": ("investigate", "Risk radar; may fold into delivery-risk overview."),
    "code_health": ("investigate", "May feed deterministic checks."),
    "code_provenance": ("investigate", "AI-provenance; keep only if evidence-backed."),
    "changelog": ("hide", "Visual changelog; not core."),
    "pr_autoroute": ("investigate", "PR policy auto-approve conflicts with 'no auto approval' rule."),
    "ai_cost": ("hide", "AI tool spend tracking; not core."),
    "roi": ("hide", "ROI estimates; risk of unsupported numbers."),
    "services": ("keep", "Service catalogue for multi-repo projects."),
    "work_units": ("investigate", "Unclear; review before Phase 2."),
}

PUBLIC_BY_DESIGN = {
    "/health", "/health/ready", "/auth/github/login", "/auth/github/callback", "/auth/login",
    "/auth/session", "/auth/refresh", "/auth/logout", "/auth/accept-invite",
    "/auth/request-password-reset", "/auth/reset-password", "/admin/auth/login",
    "/admin/auth/session", "/admin/auth/refresh", "/billing/webhook", "/billing/webhook/paystack",
    "/github/webhook", "/github/install", "/slack/events", "/portal/{token}", "/contact",
    "/auth/sso/login", "/auth/sso/callback", "/pricing-plans", "/assurance/agent/check", "/mcp",
}
AUTH_HINTS = ("user", "auth", "admin", "operator", "workspace", "member", "role", "access",
              "token", "scim", "current", "require", "signature", "verify", "session")


def _deps(route: APIRoute) -> list[str]:
    out: set[str] = set()

    def walk(dep) -> None:
        for sub in dep.dependencies:
            if sub.call is not None:
                out.add(getattr(sub.call, "__name__", str(sub.call)))
            walk(sub)

    walk(route.dependant)
    return sorted(out)


def collect_routes() -> list[dict]:
    rows: list[dict] = []

    def visit(routes, prefix: str = "") -> None:
        for r in routes:
            kind = type(r).__name__
            if isinstance(r, APIRoute):
                rows.append({
                    "methods": ",".join(sorted(r.methods - {"HEAD"})),
                    "path": prefix + r.path,
                    "module": r.endpoint.__module__.removeprefix("app.routers.").removeprefix("app."),
                    "deps": _deps(r),
                })
            elif kind == "_IncludedRouter":  # FastAPI >=0.13x wraps included routers
                visit(r.original_router.routes, prefix + (getattr(r.include_context, "prefix", "") or ""))
            elif kind == "Mount":
                rows.append({"methods": "*", "path": prefix + r.path, "module": "mount", "deps": []})
            elif kind == "Route":
                rows.append({"methods": ",".join(sorted((r.methods or set()) - {"HEAD"})),
                             "path": prefix + r.path, "module": "framework", "deps": []})

    visit(fastapi_app.routes)
    return rows


def guard_label(row: dict) -> str:
    if row["path"] in PUBLIC_BY_DESIGN:
        return "public by design"
    if row["module"] == "framework":
        return "framework (docs/openapi)"
    if any(any(h in d.lower() for h in AUTH_HINTS) for d in row["deps"]):
        guards = [d for d in row["deps"] if any(h in d.lower() for h in AUTH_HINTS)]
        return ", ".join(guards)
    return "**NO AUTH DEPENDENCY: investigate**"


def main() -> None:
    routes = collect_routes()
    by_module: dict[str, list[dict]] = defaultdict(list)
    for r in routes:
        by_module[r["module"]].append(r)

    lines = [
        "# Generated inventory (do not edit by hand)",
        "",
        "Produced by `apps/api/scripts/generate_inventory.py` from the live route table, worker registry,",
        "ORM metadata and Settings model. Dispositions come from `MODULE_DISPOSITION` in that script.",
        "",
        f"- API routes: **{len(routes)}** across {len(by_module)} modules",
        f"- Worker jobs: **{len(WorkerSettings.functions)}**, cron jobs: "
        f"**{len(getattr(WorkerSettings, 'cron_jobs', None) or [])}**",
        f"- Database tables: **{len(Base.metadata.tables)}**",
        f"- Settings / environment variables: **{len(Settings.model_fields)}**",
        "",
        "## API routes by module",
        "",
        "| Module | Disposition | Note | Routes |",
        "|---|---|---|---|",
    ]
    for module in sorted(by_module):
        disp, note = MODULE_DISPOSITION.get(module, ("framework" if module in ("framework", "mount", "main") else "investigate", ""))
        lines.append(f"| `{module}` | {disp} | {note} | {len(by_module[module])} |")

    lines += ["", "## Every route", "", "| Method | Path | Module | Guard |", "|---|---|---|---|"]
    for r in sorted(routes, key=lambda x: (x["module"], x["path"], x["methods"])):
        lines.append(f"| {r['methods']} | `{r['path']}` | {r['module']} | {guard_label(r)} |")

    lines += ["", "## Worker jobs", ""]
    lines += [f"- `{getattr(f, '__name__', None) or getattr(f, 'name', f)}`" for f in WorkerSettings.functions]
    lines += [f"- cron `{getattr(c, 'name', c)}`" for c in (getattr(WorkerSettings, "cron_jobs", None) or [])]

    lines += ["", "## Database tables", "", "| Table | Columns | Has workspace_id |", "|---|---|---|"]
    for name, table in sorted(Base.metadata.tables.items()):
        cols = [c.name for c in table.columns]
        lines.append(f"| `{name}` | {len(cols)} | {'yes' if 'workspace_id' in cols else 'no'} |")

    lines += ["", "## Settings (environment variables)", ""]
    for name, field in Settings.model_fields.items():
        lines.append(f"- `{field.alias or name.upper()}`")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n")
    print(f"wrote {OUT.relative_to(REPO_ROOT)}: {len(routes)} routes")


if __name__ == "__main__":
    main()
