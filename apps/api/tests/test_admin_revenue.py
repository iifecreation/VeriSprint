"""
GET /admin/revenue's `by_plan_tier` breakdown — regression test for a bug
found during manual QA: the handler summed each workspace's `mrr` into
`by_plan_tier` instead of counting workspaces, so the Operator Console's
"Subscriptions by Plan Tier" panel showed "0 tenants" for the FREE tier
(always $0 MRR) no matter how many free workspaces actually existed, while
`by_status` (a real count) displayed correctly right next to it.
"""
from app.db.models import AdminAccount, WorkspacePlanTier
from app.routers.admin import get_revenue_summary

from conftest import unique_int


async def test_by_plan_tier_counts_tenants_not_mrr_dollars(db, workspace, other_workspace):
    # `workspace` is FREE/$0 by default (conftest's Workspace() default).
    # Give `other_workspace` a paid tier with real MRR, so a dollar-sum bug
    # and a tenant-count would disagree for both tiers in this test, not
    # just happen to produce the same number by coincidence.
    other_workspace.plan_tier = WorkspacePlanTier.TEAM
    other_workspace.mrr = 15.0
    await db.commit()

    admin = AdminAccount(email=f"revenue-tester-{unique_int()}@example.com", password_hash="x")

    summary = await get_revenue_summary(admin=admin, db=db)

    # The core invariant a dollar-sum bug breaks: every workspace counted
    # exactly once across all tiers, matching workspace_count — a FREE
    # workspace's $0 MRR must not make it vanish from the breakdown.
    assert sum(summary.by_plan_tier.values()) == summary.workspace_count
    assert summary.by_plan_tier.get("free", 0) >= 1
    # `other_workspace` is on TEAM with $15 MRR — a dollar-sum bug would put
    # 15.0 here instead of a tenant count of (at least) 1.
    assert summary.by_plan_tier["team"] >= 1
    assert summary.by_plan_tier["team"] != 15
    # total_mrr is still a real dollar sum (unaffected by this fix).
    assert summary.total_mrr >= 15.0
