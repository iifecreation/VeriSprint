"""
GET /admin/revenue's `by_plan_tier` breakdown — regression test for a bug
found during manual QA: the handler summed each workspace's `mrr` into
`by_plan_tier` instead of counting workspaces, so the Operator Console's
"Subscriptions by Plan Tier" panel showed "0 tenants" for the FREE tier
(always $0 MRR) no matter how many free workspaces actually existed, while
`by_status` (a real count) displayed correctly right next to it.
"""
from app.db.models import AdminAccount, Subscription, SubscriptionStatus, WorkspacePlanTier
from app.routers.admin import get_revenue_summary, list_subscriptions

from conftest import unique_int


async def test_by_plan_tier_counts_tenants_not_mrr_dollars(db, workspace, other_workspace):
    # `workspace` is FREE/$0 by default (conftest's Workspace() default).
    # Give `other_workspace` a paid tier with real MRR, so a dollar-sum bug
    # and a tenant-count would disagree for both tiers in this test, not
    # just happen to produce the same number by coincidence.
    other_workspace.plan_tier = WorkspacePlanTier.TEAM
    other_workspace.mrr = 99999.0
    await db.commit()

    admin = AdminAccount(email=f"revenue-tester-{unique_int()}@example.com", password_hash="x")

    summary = await get_revenue_summary(admin=admin, db=db)

    # The core invariant a dollar-sum bug breaks: every workspace counted
    # exactly once across all tiers, matching workspace_count — a FREE
    # workspace's $0 MRR must not make it vanish from the breakdown.
    assert sum(summary.by_plan_tier.values()) == summary.workspace_count
    assert summary.by_plan_tier.get("free", 0) >= 1
    # `other_workspace` is on TEAM with $99,999 MRR — a dollar-sum bug would put
    # >= 99999 here instead of a small integer tenant count.
    assert summary.by_plan_tier["team"] >= 1
    assert summary.by_plan_tier["team"] < 99999
    # total_mrr is still a real dollar sum (unaffected by this fix).
    assert summary.total_mrr >= 99999.0


async def test_list_subscriptions_returns_workspace_metadata_and_filters(db, workspace, other_workspace):
    sub_a = Subscription(
        workspace_id=workspace.id,
        plan_tier=WorkspacePlanTier.FREE,
        status=SubscriptionStatus.TRIALING,
        mrr=0.0,
        payment_provider="stripe",
    )
    sub_b = Subscription(
        workspace_id=other_workspace.id,
        plan_tier=WorkspacePlanTier.GROWTH,
        status=SubscriptionStatus.ACTIVE,
        mrr=49.0,
        payment_provider="stripe",
    )
    db.add_all([sub_a, sub_b])
    await db.commit()

    admin = AdminAccount(email=f"subs-tester-{unique_int()}@example.com", password_hash="x")

    all_rows = await list_subscriptions(admin=admin, db=db)
    by_ws = {row.workspace_id: row for row in all_rows}
    assert workspace.id in by_ws
    assert other_workspace.id in by_ws
    assert by_ws[other_workspace.id].plan_tier == "growth"
    assert by_ws[other_workspace.id].status == "active"
    assert by_ws[other_workspace.id].mrr == 49.0

    active_only = await list_subscriptions(status="active", admin=admin, db=db)
    assert all(r.status == "active" for r in active_only)
    assert any(r.workspace_id == other_workspace.id for r in active_only)

    searched = await list_subscriptions(search=other_workspace.account_login, admin=admin, db=db)
    assert any(r.workspace_id == other_workspace.id for r in searched)


async def test_gateway_status_is_observed_not_hardcoded(db, monkeypatch):
    """R15: configured follows the real keys, and the card can show when each
    provider last reached us and how many of its events failed recently."""
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import delete

    from app.db.models import WebhookEvent
    from app.routers import admin as admin_router

    admin = AdminAccount(email=f"gw-{unique_int()}@example.com", password_hash="x")
    cfg = admin_router.get_settings()
    monkeypatch.setattr(cfg, "stripe_secret_key", "")
    monkeypatch.setattr(cfg, "stripe_webhook_secret", "")
    monkeypatch.setattr(cfg, "paystack_secret_key", "")
    n = unique_int()
    now = datetime.now(timezone.utc)
    rows = [
        WebhookEvent(provider="stripe", event_id=f"evt_gw_{n}_1", event_type="invoice.paid", payload={}, status="processed",
                     received_at=now - timedelta(hours=2)),
        WebhookEvent(provider="stripe", event_id=f"evt_gw_{n}_2", event_type="invoice.paid", payload={}, status="failed",
                     received_at=now - timedelta(minutes=5)),
        WebhookEvent(provider="stripe", event_id=f"evt_gw_{n}_3", event_type="invoice.paid", payload={}, status="failed",
                     received_at=now - timedelta(days=3)),  # outside the 24h window
    ]
    await db.execute(delete(WebhookEvent).where(WebhookEvent.provider.in_(["stripe", "paystack"])))
    db.add_all(rows)
    await db.commit()
    try:
        s = await get_revenue_summary(admin=admin, db=db)
        assert s.stripe_configured is False and s.paystack_configured is False  # no keys: never "connected"
        assert abs((s.stripe_last_webhook_at - (now - timedelta(minutes=5))).total_seconds()) < 2
        assert s.stripe_failed_webhooks_24h == 1
        assert s.paystack_last_webhook_at is None and s.paystack_failed_webhooks_24h == 0

        monkeypatch.setattr(cfg, "stripe_secret_key", "sk_test_fake")
        assert (await get_revenue_summary(admin=admin, db=db)).stripe_configured is False  # webhook secret still missing
        monkeypatch.setattr(cfg, "stripe_webhook_secret", "whsec_configured")
        assert (await get_revenue_summary(admin=admin, db=db)).stripe_configured is True
    finally:
        await db.execute(delete(WebhookEvent).where(WebhookEvent.event_id.like(f"evt_gw_{n}_%")))
        await db.commit()
