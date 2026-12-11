"""Record every VeriSprint 2.0 hidden module as an explicit, disabled flag.

Flags already fail closed when no row exists, so this changes no behaviour on
its own. It makes the hidden state visible and auditable in the operator
console (a row that says "off" instead of a missing row), and it never
touches a row that already exists: a workspace that had a module turned on
keeps it, and its data is untouched.

Revision ID: e5a9c3d1f702
Revises: d7e1f4b9a3c6
"""
import json
import uuid

import sqlalchemy as sa
from alembic import op

revision = "e5a9c3d1f702"
down_revision = "d7e1f4b9a3c6"
branch_labels = None
depends_on = None

HIDDEN = {
    # 01_PRODUCT_REQUIREMENTS §2 dispositions
    "standups": "Standups: optional legacy module, hidden by default.",
    "roi_report": "Time & ROI report: general analytics, hidden by default.",
    "multi_repo_view": "Cross-repo work units: general analytics, hidden by default.",
    "pulse_surveys": "Team health: pulse surveys and working agreements. Hidden; export before retirement.",
    "cost_capitalization": "Capitalization report: hidden; exports preserved, no new development.",
    "investment_allocation": "Investment allocation: hidden; exports preserved, no new development.",
    "investment_profile": "Investment mix: hidden; exports preserved, no new development.",
    "ai_contribution_tracker": "Per-person contribution view: retired from the default product (no ranking of individuals).",
    "ai_tool_cost_tracking": "AI tool seat costs: general analytics, hidden by default.",
    "dora_panel": "DORA: optional; only measured metrics are shown.",
    "git_efficiency_metrics": "Git efficiency metrics: general analytics, hidden by default.",
    "risk_radar": "Risk radar: general analytics, hidden by default.",
    "code_health_signals": "Code health signals: general analytics, hidden by default.",
    "team_goals": "Team goals: general analytics, hidden by default.",
    "value_stream_view": "Value stream: general analytics, hidden by default.",
    "pr_autoroute": "PR assurance view and reviewer routing: off until enabled per workspace.",
    "pr_policy_auto_approve": "Retired: automatic PR approval is not permitted and cannot be enabled.",
}


def upgrade() -> None:
    flags = sa.table(
        "feature_flags",
        sa.column("id", sa.Uuid), sa.column("key", sa.String), sa.column("description", sa.Text),
        sa.column("enabled_globally", sa.Boolean), sa.column("enabled_workspace_ids", sa.JSON),
    )
    conn = op.get_bind()
    existing = {row[0] for row in conn.execute(sa.select(flags.c.key))}


    rows = [
        {"id": uuid.uuid4(), "key": k, "description": d, "enabled_globally": False, "enabled_workspace_ids": []}
        for k, d in HIDDEN.items() if k not in existing
    ]
    if rows:
        op.bulk_insert(flags, rows)


def downgrade() -> None:
    # Remove only rows still in the seeded, untouched state.
    op.execute(
        sa.text(
            "DELETE FROM feature_flags WHERE key = ANY(:keys) AND enabled_globally = false "
            "AND min_plan_tier IS NULL AND enabled_workspace_ids::text = :empty"
        ).bindparams(keys=list(HIDDEN), empty=json.dumps([]))
    )
