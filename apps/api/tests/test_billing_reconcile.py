"""Phase 6 billing (A17): out-of-order and duplicate payment webhooks reconcile
to the provider's state, and a failed payment keeps access only for the grace
period.

Webhooks here go through the real endpoint and the real Stripe signature
check, signed with a throwaway secret generated per test. No Stripe account
is involved: the provider's own sandbox remains unverified (no test keys).
"""
import hashlib
import hmac
import json
import secrets
import time
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.billing_access import require_active_access, workspace_has_active_access
from app.db.models import (
    AuditLogEntry, Subscription, SubscriptionStatus, User, UserRole, Workspace, WorkspacePlanTier,
)
from app.integrations import stripe_client
from app.main import app
from app.routers import billing as billing_router


@pytest.fixture
def webhook_secret(monkeypatch):
    secret = "whsec_" + secrets.token_hex(16)
    monkeypatch.setattr(stripe_client.settings, "stripe_webhook_secret", secret)
    monkeypatch.setattr(stripe_client.settings, "stripe_secret_key", "")  # no provider reads unless a test patches one in
    return secret


def _signed(secret: str, body: dict) -> tuple[bytes, dict]:
    payload = json.dumps(body).encode()
    ts = int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return payload, {"stripe-signature": f"t={ts},v1={sig}", "content-type": "application/json"}


def _event(kind: str, sub_id: str, customer: str, status: str, created: int, **extra) -> dict:
    obj = {"id": sub_id, "object": "subscription", "customer": customer, "status": status, **extra}
    if kind == "invoice.payment_failed":
        obj = {"id": "in_" + secrets.token_hex(6), "object": "invoice", "customer": customer, "subscription": sub_id}
    return {"id": "evt_" + secrets.token_hex(8), "object": "event", "type": kind, "created": created,
            "data": {"object": obj}}


async def _paid_workspace(db, workspace) -> tuple[str, str]:
    sub_id, cus = "sub_" + secrets.token_hex(6), "cus_" + secrets.token_hex(6)
    workspace.trial_ends_at = datetime.now(timezone.utc) - timedelta(days=1)  # trial over: access depends on billing
    db.add(Subscription(workspace_id=workspace.id, plan_tier=WorkspacePlanTier.GROWTH, status=SubscriptionStatus.TRIALING,
                        stripe_subscription_id=sub_id, stripe_customer_id=cus))
    await db.commit()
    return sub_id, cus


async def _state(db, workspace_id):
    db.expire_all()
    ws = await db.get(Workspace, workspace_id)
    sub = (await db.execute(select(Subscription).where(Subscription.workspace_id == workspace_id))).scalar_one()
    return ws, sub


async def test_out_of_order_and_duplicate_webhooks_keep_the_newest_state(db, workspace, webhook_secret):
    sub_id, cus = await _paid_workspace(db, workspace)
    ws_id = workspace.id
    t = int(time.time()) - 600
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        async def send(body):
            payload, headers = _signed(webhook_secret, body)
            return await c.post("/billing/webhook", content=payload, headers=headers)

        active = _event("customer.subscription.updated", sub_id, cus, "active", t + 20)
        assert (await send(active)).json() == {"received": True}
        ws, sub = await _state(db, ws_id)
        assert ws.plan_tier == WorkspacePlanTier.GROWTH and sub.status == SubscriptionStatus.ACTIVE

        # An older event delivered late must not overwrite the newer state.
        assert (await send(_event("customer.subscription.updated", sub_id, cus, "past_due", t + 10))).status_code == 200
        ws, sub = await _state(db, ws_id)
        assert sub.status == SubscriptionStatus.ACTIVE and ws.billing_grace_ends_at is None

        # Redelivery of the same event is acknowledged and not applied again.
        assert (await send(active)).json() == {"received": True, "duplicate": True}

        # Cancellation, then a late "active" for the same subscription: stays canceled.
        assert (await send(_event("customer.subscription.deleted", sub_id, cus, "canceled", t + 30))).status_code == 200
        assert (await send(_event("customer.subscription.updated", sub_id, cus, "active", t + 31))).status_code == 200
        ws, sub = await _state(db, ws_id)
        assert sub.status == SubscriptionStatus.CANCELED and ws.plan_tier == WorkspacePlanTier.FREE
        assert not workspace_has_active_access(ws)

        # A forged or unsigned event is rejected before anything is read.
        payload, headers = _signed("whsec_wrong", _event("customer.subscription.updated", sub_id, cus, "active", t + 40))
        assert (await c.post("/billing/webhook", content=payload, headers=headers)).status_code == 400

    ignored = (await db.execute(select(AuditLogEntry).where(
        AuditLogEntry.workspace_id == ws_id, AuditLogEntry.action == "billing.stale_event_ignored"))).scalars().all()
    assert sorted((e.after_json or {}).get("reason") for e in ignored) == [
        "older than the state already applied", "subscription already canceled"]


async def test_provider_state_wins_over_the_event_payload_when_readable(db, workspace, webhook_secret, monkeypatch):
    sub_id, cus = await _paid_workspace(db, workspace)
    calls: list[str] = []

    def fake_retrieve(sid: str) -> dict:
        calls.append(sid)
        return {"id": sid, "customer": cus, "status": "canceled"}  # provider: it was canceled after this event

    monkeypatch.setattr(billing_router, "retrieve_subscription", fake_retrieve)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        payload, headers = _signed(webhook_secret, _event("customer.subscription.updated", sub_id, cus, "active",
                                                          int(time.time())))
        assert (await c.post("/billing/webhook", content=payload, headers=headers)).status_code == 200
    ws, sub = await _state(db, workspace.id)
    assert calls == [sub_id] and sub.status == SubscriptionStatus.CANCELED and ws.plan_tier == WorkspacePlanTier.FREE
    entry = (await db.execute(select(AuditLogEntry).where(
        AuditLogEntry.workspace_id == workspace.id, AuditLogEntry.action == "billing.subscription_canceled"))).scalar_one()
    assert (entry.after_json or {}).get("authoritative") is True


async def test_failed_payment_keeps_access_only_for_the_grace_period(db, workspace, webhook_secret):
    sub_id, cus = await _paid_workspace(db, workspace)
    user = User(workspace_id=workspace.id, email=f"grace-{secrets.token_hex(4)}@example.com", role=UserRole.WORKSPACE_ADMIN)
    db.add(user)
    await db.commit()
    user_id = user.id
    t = int(time.time()) - 300
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        async def send(body):
            payload, headers = _signed(webhook_secret, body)
            assert (await c.post("/billing/webhook", content=payload, headers=headers)).status_code == 200

        await send(_event("customer.subscription.updated", sub_id, cus, "active", t))
        await send(_event("invoice.payment_failed", sub_id, cus, "", t + 10))
        ws, sub = await _state(db, workspace.id)
        assert sub.status == SubscriptionStatus.PAST_DUE and ws.plan_tier == WorkspacePlanTier.GROWTH
        assert ws.billing_grace_ends_at is not None
        assert timedelta(days=6) < ws.billing_grace_ends_at - datetime.now(timezone.utc) <= timedelta(days=7)
        assert workspace_has_active_access(ws)

        # A second failure doesn't extend the grace period.
        first_deadline = ws.billing_grace_ends_at
        await send(_event("invoice.payment_failed", sub_id, cus, "", t + 20))
        ws, _ = await _state(db, workspace.id)
        assert ws.billing_grace_ends_at == first_deadline

        # Grace over: core features return 402 with the payment message, not the trial one.
        ws.billing_grace_ends_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        await db.commit()
        with pytest.raises(HTTPException) as exc:
            await require_active_access(user=await db.get(User, user_id), db=db)
        assert exc.value.status_code == 402 and "payment failed" in str(exc.value.detail)

        # Payment succeeds: access back, grace cleared.
        await send(_event("customer.subscription.updated", sub_id, cus, "active", t + 30))
        ws, sub = await _state(db, workspace.id)
        assert ws.billing_grace_ends_at is None and workspace_has_active_access(ws)


async def test_cancellation_reported_as_an_update_removes_access(db, workspace, webhook_secret):
    """Stripe reports end-of-period cancellation as subscription.updated with
    status canceled; that used to leave the workspace on the paid tier."""
    sub_id, cus = await _paid_workspace(db, workspace)
    t = int(time.time()) - 60
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        for status, at in (("active", t), ("canceled", t + 5)):
            payload, headers = _signed(webhook_secret, _event("customer.subscription.updated", sub_id, cus, status, at))
            assert (await c.post("/billing/webhook", content=payload, headers=headers)).status_code == 200
    ws, sub = await _state(db, workspace.id)
    assert sub.status == SubscriptionStatus.CANCELED and ws.plan_tier == WorkspacePlanTier.FREE and sub.mrr == 0.0


async def test_paystack_failed_payment_uses_the_same_grace_rule(db, workspace):
    workspace.trial_ends_at = datetime.now(timezone.utc) - timedelta(days=1)
    workspace.plan_tier = WorkspacePlanTier.TEAM
    code = "CUS_" + secrets.token_hex(5)
    db.add(Subscription(workspace_id=workspace.id, plan_tier=WorkspacePlanTier.TEAM, status=SubscriptionStatus.ACTIVE,
                        payment_provider="paystack", paystack_customer_code=code))
    await db.commit()
    await billing_router.dispatch_paystack_event(db, event_type="invoice.payment_failed",
                                                 data={"customer": {"customer_code": code}})
    ws, sub = await _state(db, workspace.id)
    assert sub.status == SubscriptionStatus.PAST_DUE and ws.billing_grace_ends_at is not None
    assert workspace_has_active_access(ws)


async def test_reconciliation_reports_local_and_provider_mismatches(db, workspace, other_workspace, monkeypatch):
    from app.db.models import AdminAccount, WebhookEvent
    from app.auth.security import hash_password
    from app.routers.admin import billing_reconciliation

    now = datetime.now(timezone.utc)
    workspace.plan_tier = WorkspacePlanTier.GROWTH
    workspace.billing_grace_ends_at = now - timedelta(days=1)
    db.add(Subscription(workspace_id=workspace.id, plan_tier=WorkspacePlanTier.GROWTH, status=SubscriptionStatus.CANCELED,
                        stripe_subscription_id="sub_" + secrets.token_hex(6)))
    other_sub = "sub_" + secrets.token_hex(6)
    other_workspace.plan_tier = WorkspacePlanTier.TEAM
    db.add(Subscription(workspace_id=other_workspace.id, plan_tier=WorkspacePlanTier.TEAM, status=SubscriptionStatus.ACTIVE,
                        stripe_subscription_id=other_sub))
    event_id = "evt_" + secrets.token_hex(8)
    db.add(WebhookEvent(provider="stripe", event_id=event_id, event_type="invoice.paid", payload={}, status="failed",
                        last_error="handler crashed", received_at=now - timedelta(hours=1)))
    admin = AdminAccount(email=f"recon-{secrets.token_hex(4)}@example.com", password_hash=hash_password("pw-12345678"))
    db.add(admin)
    await db.commit()
    ws_id, other_id = str(workspace.id), str(other_workspace.id)
    try:
        monkeypatch.setattr(stripe_client.settings, "stripe_secret_key", "")
        report = await billing_reconciliation(admin=admin, db=db)
        mine = {(i["kind"], i["workspace_id"]) for i in report["items"]}
        assert ("paid_without_subscription", ws_id) in mine and ("access_suspended", ws_id) in mine
        assert any(i["kind"] == "unprocessed_webhook" and event_id in i["detail"] for i in report["items"])
        assert report["provider_check"] == "not_configured"  # never claims the provider matched
        assert not any(i["workspace_id"] == other_id for i in report["items"])

        # With the provider readable, a status disagreement is reported.
        monkeypatch.setattr(stripe_client.settings, "stripe_secret_key", "sk_test_placeholder_not_used")
        import app.billing_reconcile as recon
        monkeypatch.setattr(recon, "retrieve_subscription",
                            lambda sid: {"id": sid, "status": "past_due" if sid == other_sub else "canceled"})
        report = await billing_reconciliation(admin=admin, db=db)
        assert report["provider_check"] in ("done", "partial")
        assert ("provider_status_differs", other_id) in {(i["kind"], i["workspace_id"]) for i in report["items"]}

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            assert (await c.get("/admin/billing/reconciliation")).status_code in (401, 403)
    finally:
        from sqlalchemy import text
        await db.execute(text("DELETE FROM webhook_events WHERE event_id = :e"), {"e": event_id})
        await db.execute(text("DELETE FROM audit_log_entries WHERE actor = :a"), {"a": admin.email})
        await db.execute(text("DELETE FROM admin_accounts WHERE id = :i"), {"i": admin.id})
        await db.commit()
