"""Billing reconciliation (Phase 6): where VeriSprint's view of a workspace's
billing disagrees with itself or with the payment provider.

Local checks always run. The provider comparison runs only when the Stripe
API key is configured; otherwise the report says so, and never claims the
provider matched.
"""
import asyncio
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Subscription, SubscriptionStatus, WebhookEvent, Workspace, WorkspacePlanTier
from app.integrations import stripe_client
from app.integrations.stripe_client import retrieve_subscription

GOOD_STANDING = (SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIALING)
_STRIPE_TO_LOCAL = {
    "trialing": "trialing", "active": "active", "past_due": "past_due", "incomplete": "past_due",
    "unpaid": "past_due", "paused": "past_due", "canceled": "canceled", "incomplete_expired": "canceled",
}


@dataclass
class Mismatch:
    kind: str
    detail: str
    workspace_id: str | None = None
    workspace_name: str | None = None


async def reconcile_billing(db: AsyncSession, *, max_provider_reads: int = 200) -> dict:
    now = datetime.now(timezone.utc)
    items: list[Mismatch] = []
    rows = (await db.execute(
        select(Workspace, Subscription).outerjoin(Subscription, Subscription.workspace_id == Workspace.id)
    )).all()
    for ws, sub in rows:
        def add(kind: str, detail: str) -> None:
            items.append(Mismatch(kind, detail, str(ws.id), ws.name))
        paid = ws.plan_tier != WorkspacePlanTier.FREE
        if paid and (sub is None or sub.status == SubscriptionStatus.CANCELED):
            add("paid_without_subscription",
                f"Workspace is on {ws.plan_tier.value} but its subscription is "
                f"{'missing' if sub is None else 'canceled'}.")
        elif sub is not None and sub.status in GOOD_STANDING and sub.plan_tier != WorkspacePlanTier.FREE \
                and ws.plan_tier != sub.plan_tier:
            add("tier_mismatch", f"Subscription is {sub.plan_tier.value} ({sub.status.value}); workspace is {ws.plan_tier.value}.")
        if paid and ws.billing_grace_ends_at is not None and ws.billing_grace_ends_at <= now:
            add("access_suspended", f"Payment grace period ended {ws.billing_grace_ends_at.date().isoformat()}; core features return 402.")
        if sub is not None and sub.status == SubscriptionStatus.PAST_DUE and ws.billing_grace_ends_at is None and paid:
            add("past_due_without_grace", "Subscription is past due but no grace deadline is set.")

    failed = (await db.execute(
        select(WebhookEvent).where(WebhookEvent.provider.in_(("stripe", "paystack")), WebhookEvent.status != "processed",
                                   WebhookEvent.received_at < now - timedelta(minutes=5))
        .order_by(WebhookEvent.received_at.desc()).limit(100)
    )).scalars().all()
    for ev in failed:
        items.append(Mismatch("unprocessed_webhook",
                              f"{ev.provider} {ev.event_type} ({ev.event_id}) is {ev.status}: {ev.last_error or 'no error recorded'}"))

    provider_check = "not_configured"
    stripe_subs = [(ws, sub) for ws, sub in rows if sub is not None and sub.stripe_subscription_id
                   and sub.payment_provider == "stripe"]
    if stripe_client.settings.stripe_secret_key:
        provider_check = "done"
        for ws, sub in stripe_subs[:max_provider_reads]:
            assert sub is not None and sub.stripe_subscription_id
            try:
                remote = await asyncio.to_thread(retrieve_subscription, sub.stripe_subscription_id)
            except Exception as exc:  # provider unreachable or unknown ID: report, don't hide
                items.append(Mismatch("provider_read_failed", f"{sub.stripe_subscription_id}: {exc}", str(ws.id), ws.name))
                continue
            remote_status = _STRIPE_TO_LOCAL.get((remote or {}).get("status", ""), "unknown")
            if remote_status != sub.status.value:
                items.append(Mismatch("provider_status_differs",
                                      f"Stripe says {remote_status}; VeriSprint has {sub.status.value}.", str(ws.id), ws.name))
        if len(stripe_subs) > max_provider_reads:
            provider_check = "partial"
    return {
        "checked_at": now.isoformat(),
        "workspaces_checked": len(rows),
        "provider_check": provider_check,
        "items": [asdict(m) for m in items],
    }
