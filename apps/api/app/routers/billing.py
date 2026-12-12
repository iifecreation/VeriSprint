"""
Billing (spec Section 7): Stripe Checkout for new self-serve subscriptions,
the hosted Customer Portal for self-serve plan changes/cancellation, and the
webhook that keeps `Subscription` (the detailed billing record) and
`Workspace.plan_tier`/`Workspace.mrr` (the fast, denormalized read used
everywhere else) in sync with what Stripe actually charged.

Every workspace-mutating action here is audited; `checkout`/`portal` require
WORKSPACE_ADMIN (spec: billing is explicitly out of MANAGER's scope).
"""
import asyncio
import hashlib
import json
import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.public_errors import provider_failed, unavailable
from app.audit import record_audit, record_audit_for_user
from app.billing_access import workspace_has_active_access
from app.auth.dependencies import get_internal_user, require_role
from app.db.models import (
    PricingPlan,
    Subscription,
    SubscriptionStatus,
    User,
    UserRole,
    WebhookEvent,
    Workspace,
    WorkspacePlanTier,
)
from app.db.session import AsyncSessionLocal, get_db
from app.feature_flags import is_feature_enabled_for_user
from app.integrations import paystack_client
from app.integrations.paystack_client import PaystackError, PaystackNotConfigured
from app.integrations.stripe_client import (
    StripeNotConfigured,
    construct_webhook_event,
    create_billing_portal_session,
    create_checkout_session,
    monthly_amount_from_subscription,
    plan_tier_for_price_id,
    price_id_for_plan_tier,
    retrieve_subscription,
)
from app.config import get_settings
from app.observability import record_error
from app.schemas import (
    BillingPortalRequest,
    BillingPortalResponse,
    CheckoutRequest,
    CheckoutResponse,
    ResolvedFeatureFlags,
    SubscriptionOut,
)

router = APIRouter(prefix="/billing", tags=["billing"])
logger = logging.getLogger(__name__)

_require_workspace_admin = require_role(UserRole.WORKSPACE_ADMIN)

_STRIPE_STATUS_MAP: dict[str, SubscriptionStatus] = {
    "trialing": SubscriptionStatus.TRIALING,
    "active": SubscriptionStatus.ACTIVE,
    "past_due": SubscriptionStatus.PAST_DUE,
    "incomplete": SubscriptionStatus.PAST_DUE,
    "unpaid": SubscriptionStatus.PAST_DUE,
    "paused": SubscriptionStatus.PAST_DUE,
    "canceled": SubscriptionStatus.CANCELED,
    "incomplete_expired": SubscriptionStatus.CANCELED,
}


async def _get_or_create_subscription(db: AsyncSession, workspace_id: UUID) -> Subscription:
    """A plain select-then-insert here raced two concurrent callers (e.g. the
    dashboard firing a couple of requests at once on page load) into both
    seeing no row and both inserting — the second always lost to
    Subscription.workspace_id's unique constraint with a raw 500. An
    `ON CONFLICT DO NOTHING` upsert makes the insert itself race-safe: either
    this call wins and inserts the row, or a concurrent one already did and
    this one no-ops — the follow-up select finds exactly one row either way."""
    result = await db.execute(select(Subscription).where(Subscription.workspace_id == workspace_id))
    sub = result.scalar_one_or_none()
    if sub is not None:
        return sub

    await db.execute(
        pg_insert(Subscription).values(workspace_id=workspace_id).on_conflict_do_nothing(index_elements=["workspace_id"])
    )
    result = await db.execute(select(Subscription).where(Subscription.workspace_id == workspace_id))
    return result.scalar_one()




def _stripe_failed(exc: "stripe.StripeError") -> HTTPException:
    """Only card errors (declined, expired, wrong CVC) are written for the
    payer. Every other Stripe message can name keys or request IDs, so it
    stays in the server log."""
    if isinstance(exc, stripe.CardError) and exc.user_message:
        return HTTPException(status_code=502, detail=exc.user_message)
    return provider_failed("The payment provider", exc)

@router.post("/checkout", response_model=CheckoutResponse)
async def checkout(
    payload: CheckoutRequest,
    admin: User = Depends(_require_workspace_admin),
    db: AsyncSession = Depends(get_db),
) -> CheckoutResponse:
    """Branches on `payload.provider` — Stripe for workspaces that can pay
    out through it, Paystack for workspaces whose business is based
    somewhere Stripe doesn't support (most of Africa). Both paths write to
    the same Subscription row; only the provider-specific id fields differ."""
    if admin.workspace_id is None:
        raise HTTPException(status_code=400, detail="Your account isn't attached to a workspace")
    try:
        plan_tier = WorkspacePlanTier(payload.plan_tier)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"Unknown plan_tier: {payload.plan_tier}") from exc
    if plan_tier in (WorkspacePlanTier.FREE, WorkspacePlanTier.ENTERPRISE):
        raise HTTPException(status_code=400, detail=f"{plan_tier.value} isn't purchasable through checkout")

    sub = await _get_or_create_subscription(db, admin.workspace_id)

    if payload.provider == "paystack":
        if not admin.email:
            raise HTTPException(status_code=400, detail="An email address on your account is required for Paystack checkout")
        result = await db.execute(select(PricingPlan).where(PricingPlan.tier == plan_tier, PricingPlan.is_active.is_(True)))
        plan = result.scalar_one_or_none()
        if plan is None or not plan.paystack_plan_code:
            raise HTTPException(
                status_code=503,
                detail=f"No Paystack plan configured for {plan_tier.value} — set one from the Operator Console's Pricing panel",
            )
        try:
            authorization_url = await asyncio.to_thread(
                paystack_client.initialize_transaction,
                plan_code=plan.paystack_plan_code,
                workspace_id=str(admin.workspace_id),
                plan_tier=plan_tier,
                customer_email=admin.email,
                callback_url=payload.success_url,
            )
        except PaystackNotConfigured as exc:
            raise unavailable("Billing", exc) from exc
        except PaystackError as exc:
            raise provider_failed("The payment provider", exc) from exc

        sub.payment_provider = "paystack"
        await record_audit_for_user(
            db, user=admin, action="billing.checkout_started", entity_type="subscription", entity_id=str(sub.id),
            after={"plan_tier": plan_tier.value, "provider": "paystack"},
        )
        await db.commit()
        return CheckoutResponse(checkout_url=authorization_url)

    try:
        price_id = await price_id_for_plan_tier(db, plan_tier)
        session = await asyncio.to_thread(
            create_checkout_session,
            price_id=price_id,
            plan_tier=plan_tier,
            workspace_id=str(admin.workspace_id),
            customer_id=sub.stripe_customer_id,
            customer_email=admin.email,
            success_url=payload.success_url,
            cancel_url=payload.cancel_url,
        )
    except (StripeNotConfigured, ValueError) as exc:
        raise unavailable("Billing", exc) from exc
    except stripe.StripeError as exc:
        raise _stripe_failed(exc) from exc

    if not session.url:
        raise HTTPException(status_code=502, detail="Stripe did not return a checkout URL")

    sub.payment_provider = "stripe"
    await record_audit_for_user(
        db, user=admin, action="billing.checkout_started", entity_type="subscription", entity_id=str(sub.id),
        after={"plan_tier": plan_tier.value, "provider": "stripe"},
    )
    await db.commit()
    return CheckoutResponse(checkout_url=session.url)


@router.post("/portal", response_model=BillingPortalResponse)
async def billing_portal(
    payload: BillingPortalRequest,
    admin: User = Depends(_require_workspace_admin),
    db: AsyncSession = Depends(get_db),
) -> BillingPortalResponse:
    if admin.workspace_id is None:
        raise HTTPException(status_code=400, detail="Your account isn't attached to a workspace")
    sub = await _get_or_create_subscription(db, admin.workspace_id)

    if sub.payment_provider == "paystack":
        # Paystack has no hosted self-serve portal equivalent to Stripe's —
        # surface that honestly instead of a broken/fake link. See
        # app/integrations/paystack_client.py::get_customer_manage_link.
        raise HTTPException(
            status_code=400,
            detail="Paystack subscriptions are managed by contacting support directly — Paystack doesn't offer a self-serve billing portal.",
        )

    if not sub.stripe_customer_id:
        raise HTTPException(status_code=400, detail="No billing account yet — subscribe to a plan first")

    try:
        session = await asyncio.to_thread(
            create_billing_portal_session, customer_id=sub.stripe_customer_id, return_url=payload.return_url
        )
    except StripeNotConfigured as exc:
        raise unavailable("Billing", exc) from exc
    except stripe.StripeError as exc:
        raise _stripe_failed(exc) from exc

    return BillingPortalResponse(portal_url=session.url)


@router.get("/subscription", response_model=SubscriptionOut)
async def get_subscription(
    user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db)
) -> SubscriptionOut:
    if user.workspace_id is None:
        raise HTTPException(status_code=404, detail="No subscription — account isn't attached to a workspace")
    sub = await _get_or_create_subscription(db, user.workspace_id)
    await db.commit()
    workspace = await db.get(Workspace, user.workspace_id)
    return SubscriptionOut(
        id=sub.id, workspace_id=sub.workspace_id, plan_tier=sub.plan_tier.value, status=sub.status.value,
        mrr=sub.mrr, payment_provider=sub.payment_provider, renewed_at=sub.renewed_at, created_at=sub.created_at,
        trial_ends_at=workspace.trial_ends_at if workspace else None,
        has_active_access=workspace_has_active_access(workspace) if workspace else False,
        billing_grace_ends_at=workspace.billing_grace_ends_at if workspace else None,
    )


@router.get("/feature-flags", response_model=ResolvedFeatureFlags)
async def get_resolved_feature_flags(
    keys: str, user: User = Depends(get_internal_user), db: AsyncSession = Depends(get_db)
) -> ResolvedFeatureFlags:
    """`keys` is a comma-separated list — the frontend nav resolves every
    Phase 2/3 flag it cares about in one call rather than one round trip each."""
    resolved = {}
    for key in [k.strip() for k in keys.split(",") if k.strip()]:
        resolved[key] = await is_feature_enabled_for_user(db, key=key, user=user)
    return ResolvedFeatureFlags(flags=resolved)


async def _acquire_webhook_event(
    db: AsyncSession, *, provider: str, event_id: str, event_type: str, payload: dict
) -> tuple[WebhookEvent, bool]:
    """
    Record an incoming webhook delivery in `webhook_events` and indicate whether
    it is already processed (duplicate delivery).
    """
    result = await db.execute(
        select(WebhookEvent)
        .where(WebhookEvent.provider == provider, WebhookEvent.event_id == event_id)
        .with_for_update()
    )
    record = result.scalar_one_or_none()
    if record is not None:
        if record.status == "processed":
            return record, True
        record.attempts += 1
        record.status = "received"
        record.payload = payload
        return record, False

    await db.execute(
        pg_insert(WebhookEvent)
        .values(
            provider=provider,
            event_id=event_id,
            event_type=event_type,
            payload=payload,
            status="received",
            attempts=1,
        )
        .on_conflict_do_nothing(index_elements=["provider", "event_id"])
    )
    result = await db.execute(
        select(WebhookEvent)
        .where(WebhookEvent.provider == provider, WebhookEvent.event_id == event_id)
        .with_for_update()
    )
    record = result.scalar_one()
    if record.status == "processed":
        return record, True
    return record, False


async def dispatch_stripe_event(
    db: AsyncSession, *, event_type: str, event_object: dict, event_created: int | None = None
) -> None:
    state_at = datetime.fromtimestamp(event_created, tz=timezone.utc) if event_created else None
    if event_type == "checkout.session.completed":
        await _handle_checkout_completed(db, event_object)
    elif event_type in ("customer.subscription.created", "customer.subscription.updated"):
        await _handle_subscription_synced(db, event_object, state_at)
    elif event_type == "customer.subscription.deleted":
        await _handle_subscription_synced(db, event_object, state_at)
    elif event_type == "invoice.payment_failed":
        await _handle_payment_failed(db, event_object, state_at)


async def dispatch_paystack_event(db: AsyncSession, *, event_type: str, data: dict) -> None:
    if event_type == "charge.success":
        await _handle_paystack_charge_success(db, data)
    elif event_type == "subscription.disable":
        await _handle_paystack_subscription_disabled(db, data)
    elif event_type == "invoice.payment_failed":
        await _handle_paystack_payment_failed(db, data)


async def _record_webhook_failure(
    *, provider: str, event_id: str, event_type: str, payload: dict, error_message: str
) -> None:
    """Persist failed webhook state in a clean session even if the business transaction rolled back."""
    async with AsyncSessionLocal() as err_db:
        stmt = (
            pg_insert(WebhookEvent)
            .values(
                provider=provider,
                event_id=event_id,
                event_type=event_type,
                payload=payload,
                status="failed",
                attempts=1,
                last_error=error_message,
            )
            .on_conflict_do_update(
                index_elements=["provider", "event_id"],
                set_={"status": "failed", "last_error": error_message},
            )
        )
        await err_db.execute(stmt)
        await err_db.commit()


@router.post("/webhook")
async def stripe_webhook(request: Request) -> dict:
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature")
    if not sig_header:
        raise HTTPException(status_code=400, detail="Missing Stripe-Signature header")

    try:
        event = construct_webhook_event(payload, sig_header)
    except StripeNotConfigured as exc:
        raise unavailable("Billing webhooks", exc) from exc
    except stripe.SignatureVerificationError as exc:
        raise HTTPException(status_code=400, detail="Invalid webhook signature") from exc

    raw_body = json.loads(payload)
    event_object = raw_body.get("data", {}).get("object", {}) if isinstance(raw_body, dict) else {}
    if not event_object:
        event_object = dict(event.data.object)
    stored_payload = raw_body if isinstance(raw_body, dict) else {"id": event.id, "type": event.type}

    async with AsyncSessionLocal() as db:
        inbox_row, is_duplicate = await _acquire_webhook_event(
            db,
            provider="stripe",
            event_id=event.id,
            event_type=event.type,
            payload=stored_payload,
        )
        if is_duplicate:
            await db.commit()
            return {"received": True, "duplicate": True}

        try:
            created = raw_body.get("created") if isinstance(raw_body, dict) else None
            await dispatch_stripe_event(
                db, event_type=event.type, event_object=event_object,
                event_created=created if isinstance(created, int) else None,
            )
            inbox_row.status = "processed"
            inbox_row.processed_at = datetime.now(timezone.utc)
            inbox_row.last_error = None
            await db.commit()
        except Exception as exc:
            await db.rollback()
            logger.exception("Stripe webhook handler failed for event %s (%s)", event.id, event.type)
            await _record_webhook_failure(
                provider="stripe",
                event_id=event.id,
                event_type=event.type,
                payload=stored_payload,
                error_message=str(exc),
            )
            await record_error(source="billing", message=f"Webhook {event.type} ({event.id}) failed: {exc}")
            raise HTTPException(status_code=500, detail="Webhook processing failed") from exc

    return {"received": True}


async def _handle_checkout_completed(db: AsyncSession, session: dict) -> None:
    workspace_id_str = session.get("client_reference_id") or (session.get("metadata") or {}).get("workspace_id")
    if not workspace_id_str:
        await record_error(source="billing", message=f"checkout.session.completed with no workspace_id (session {session.get('id')})")
        return
    workspace = await db.get(Workspace, UUID(workspace_id_str))
    if workspace is None:
        return

    sub = await _get_or_create_subscription(db, workspace.id)
    sub.stripe_customer_id = session.get("customer") or sub.stripe_customer_id
    sub.stripe_subscription_id = session.get("subscription") or sub.stripe_subscription_id
    await record_audit(
        db, actor="stripe-webhook", workspace_id=workspace.id, action="billing.checkout_completed",
        entity_type="subscription", entity_id=str(sub.id),
        after={"stripe_customer_id": sub.stripe_customer_id, "stripe_subscription_id": sub.stripe_subscription_id},
    )
    await db.commit()


def apply_subscription_state(
    sub: Subscription, workspace: Workspace | None, *, status: SubscriptionStatus,
    plan_tier: WorkspacePlanTier | None = None, mrr: float | None = None,
) -> None:
    """The one place that turns provider state into access. Good standing gives
    the workspace the paid tier; a failed payment starts (or keeps) a fixed
    grace period; a cancellation drops the workspace to FREE."""
    now = datetime.now(timezone.utc)
    sub.status = status
    if plan_tier is not None:
        sub.plan_tier = plan_tier
    if mrr is not None:
        sub.mrr = mrr
    if status == SubscriptionStatus.CANCELED:
        sub.mrr = 0.0
    if workspace is None:
        return
    if status in (SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIALING):
        workspace.plan_tier = sub.plan_tier
        workspace.mrr = sub.mrr
        workspace.billing_grace_ends_at = None
    elif status == SubscriptionStatus.PAST_DUE:
        if workspace.billing_grace_ends_at is None:
            workspace.billing_grace_ends_at = now + timedelta(days=get_settings().billing_grace_days)
    elif status == SubscriptionStatus.CANCELED:
        workspace.plan_tier = WorkspacePlanTier.FREE
        workspace.mrr = 0.0
        workspace.billing_grace_ends_at = None


async def _find_stripe_subscription(db: AsyncSession, subscription: dict) -> Subscription | None:
    workspace_id_str = (subscription.get("metadata") or {}).get("workspace_id")
    checks = []
    if workspace_id_str:
        checks.append(Subscription.workspace_id == UUID(workspace_id_str))
    if subscription.get("id"):
        checks.append(Subscription.stripe_subscription_id == subscription["id"])
    if subscription.get("customer"):
        checks.append(Subscription.stripe_customer_id == subscription["customer"])
    for cond in checks:
        sub = (await db.execute(select(Subscription).where(cond).with_for_update())).scalar_one_or_none()
        if sub is not None:
            return sub
    return None


async def _handle_subscription_synced(db: AsyncSession, subscription: dict, state_at: datetime | None = None) -> None:
    """customer.subscription.created/updated/deleted (A17).

    Webhooks can arrive late, twice or out of order. When the API key is
    configured the provider's current subscription is read and applied, so
    order doesn't matter. Otherwise the event's own `created` time is compared
    with the newest state already applied and older events are ignored; and a
    canceled subscription can't be revived by a late event for the same ID
    (Stripe never reactivates a canceled subscription; a new checkout creates a
    new one)."""
    authoritative = False
    stripe_subscription_id = subscription.get("id")
    if stripe_subscription_id:
        current = await asyncio.to_thread(retrieve_subscription, stripe_subscription_id)
        if current is not None:
            subscription, authoritative, state_at = current, True, datetime.now(timezone.utc)

    sub = await _find_stripe_subscription(db, subscription)
    if sub is None:
        await record_error(source="billing", message=f"customer.subscription event for unknown workspace (subscription {stripe_subscription_id})")
        return
    workspace = await db.get(Workspace, sub.workspace_id)
    before = {"plan_tier": sub.plan_tier.value, "status": sub.status.value, "mrr": sub.mrr}
    new_status = _STRIPE_STATUS_MAP.get(subscription.get("status", ""), sub.status)

    reason = None
    if not authoritative and state_at and sub.provider_state_at and state_at < sub.provider_state_at:
        reason = "older than the state already applied"
    elif (not authoritative and sub.status == SubscriptionStatus.CANCELED and new_status != SubscriptionStatus.CANCELED
          and stripe_subscription_id and sub.stripe_subscription_id == stripe_subscription_id):
        reason = "subscription already canceled"
    if reason:
        await record_audit(
            db, actor="stripe-webhook", workspace_id=sub.workspace_id, action="billing.stale_event_ignored",
            entity_type="subscription", entity_id=str(sub.id), before=before,
            after={"ignored_status": subscription.get("status"), "reason": reason,
                   "event_at": state_at.isoformat() if state_at else None},
        )
        await db.commit()
        return

    sub.stripe_subscription_id = stripe_subscription_id or sub.stripe_subscription_id
    sub.stripe_customer_id = subscription.get("customer") or sub.stripe_customer_id
    plan_tier = None
    items = subscription.get("items", {}).get("data", []) if isinstance(subscription.get("items"), dict) else []
    if items:
        price_id = (items[0].get("price") or {}).get("id")
        plan_tier = await plan_tier_for_price_id(db, price_id) if price_id else None
    current_period_start = subscription.get("current_period_start") or subscription.get("start_date")
    if current_period_start and new_status != SubscriptionStatus.CANCELED:
        sub.renewed_at = datetime.fromtimestamp(current_period_start, tz=timezone.utc)
    apply_subscription_state(sub, workspace, status=new_status, plan_tier=plan_tier,
                             mrr=monthly_amount_from_subscription(subscription))
    if state_at:
        sub.provider_state_at = state_at

    action = "billing.subscription_canceled" if new_status == SubscriptionStatus.CANCELED else "billing.subscription_synced"
    await record_audit(
        db, actor="stripe-webhook", workspace_id=sub.workspace_id, action=action,
        entity_type="subscription", entity_id=str(sub.id), before=before,
        after={"plan_tier": (workspace.plan_tier if workspace else sub.plan_tier).value, "status": sub.status.value,
               "mrr": sub.mrr, "authoritative": authoritative,
               "grace_ends_at": workspace.billing_grace_ends_at.isoformat() if workspace and workspace.billing_grace_ends_at else None},
    )
    await db.commit()


async def _handle_payment_failed(db: AsyncSession, invoice: dict, state_at: datetime | None = None) -> None:
    stripe_customer_id = invoice.get("customer")
    sub_id = invoice.get("subscription")
    if isinstance(sub_id, str) and sub_id:
        current = await asyncio.to_thread(retrieve_subscription, sub_id)
        if current is not None:
            # The provider knows whether the retry already succeeded; apply that.
            await _handle_subscription_synced(db, {"id": sub_id})
            return
    result = await db.execute(select(Subscription).where(Subscription.stripe_customer_id == stripe_customer_id).with_for_update())
    sub = result.scalar_one_or_none()
    await record_error(
        source="billing",
        message=f"Payment failed for customer {stripe_customer_id} (invoice {invoice.get('id')})",
        workspace_id=sub.workspace_id if sub else None,
    )
    if sub is None or sub.status == SubscriptionStatus.CANCELED:
        return
    if state_at and sub.provider_state_at and state_at < sub.provider_state_at:
        return  # a later event already settled this (e.g. the retry succeeded)
    workspace = await db.get(Workspace, sub.workspace_id)
    apply_subscription_state(sub, workspace, status=SubscriptionStatus.PAST_DUE)
    if state_at:
        sub.provider_state_at = state_at
    await record_audit(
        db, actor="stripe-webhook", workspace_id=sub.workspace_id, action="billing.payment_failed",
        entity_type="subscription", entity_id=str(sub.id),
        after={"status": sub.status.value,
               "grace_ends_at": workspace.billing_grace_ends_at.isoformat() if workspace and workspace.billing_grace_ends_at else None},
    )
    await db.commit()


@router.post("/webhook/paystack")
async def paystack_webhook(request: Request) -> dict:
    """Separate endpoint from Stripe's — different signature scheme
    (HMAC-SHA512 of the raw body vs. Stripe's timestamped HMAC-SHA256), so
    it can't share `POST /billing/webhook`'s verification path."""
    payload = await request.body()
    sig_header = request.headers.get("x-paystack-signature")

    try:
        paystack_client.verify_webhook_signature(payload, sig_header)
    except PaystackNotConfigured as exc:
        raise unavailable("Billing webhooks", exc) from exc
    except PaystackError as exc:
        raise HTTPException(status_code=400, detail="Invalid webhook signature") from exc

    body = json.loads(payload)
    event_type = body.get("event", "")
    data = body.get("data", {})
    event_key = (
        f"{event_type}:{data.get('id') or data.get('reference') or hashlib.sha256(payload).hexdigest()}"
    )

    async with AsyncSessionLocal() as db:
        inbox_row, is_duplicate = await _acquire_webhook_event(
            db, provider="paystack", event_id=event_key, event_type=event_type, payload=body
        )
        if is_duplicate:
            await db.commit()
            return {"received": True, "duplicate": True}

        try:
            await dispatch_paystack_event(db, event_type=event_type, data=data)
            inbox_row.status = "processed"
            inbox_row.processed_at = datetime.now(timezone.utc)
            inbox_row.last_error = None
            await db.commit()
        except Exception as exc:
            await db.rollback()
            logger.exception("Paystack webhook handler failed for event %s", event_type)
            await _record_webhook_failure(
                provider="paystack",
                event_id=event_key,
                event_type=event_type,
                payload=body,
                error_message=str(exc),
            )
            await record_error(source="billing", message=f"Paystack webhook {event_type} failed: {exc}")
            raise HTTPException(status_code=500, detail="Webhook processing failed") from exc

    return {"received": True}


async def _handle_paystack_charge_success(db: AsyncSession, data: dict) -> None:
    workspace_id_str = (data.get("metadata") or {}).get("workspace_id")
    plan_tier_str = (data.get("metadata") or {}).get("plan_tier")
    if not workspace_id_str:
        await record_error(source="billing", message=f"Paystack charge.success with no workspace_id (reference {data.get('reference')})")
        return
    workspace = await db.get(Workspace, UUID(workspace_id_str))
    if workspace is None:
        return

    sub = await _get_or_create_subscription(db, workspace.id)
    before = {"plan_tier": sub.plan_tier.value, "status": sub.status.value, "mrr": sub.mrr}

    sub.payment_provider = "paystack"
    sub.paystack_customer_code = (data.get("customer") or {}).get("customer_code") or sub.paystack_customer_code
    plan_code = (data.get("plan") or {}).get("plan_code") if isinstance(data.get("plan"), dict) else data.get("plan")
    if plan_code:
        sub.paystack_subscription_code = plan_code
    interval = "month"
    if plan_tier_str:
        try:
            plan_tier = WorkspacePlanTier(plan_tier_str)
            sub.plan_tier = plan_tier
            plan_row = (await db.execute(select(PricingPlan).where(PricingPlan.tier == plan_tier))).scalar_one_or_none()
            if plan_row is not None:
                interval = plan_row.billing_interval
        except ValueError:
            pass

    apply_subscription_state(sub, workspace, status=SubscriptionStatus.ACTIVE,
                             mrr=paystack_client.monthly_amount_from_transaction(data, interval))

    await record_audit(
        db, actor="paystack-webhook", workspace_id=workspace.id, action="billing.subscription_synced",
        entity_type="subscription", entity_id=str(sub.id), before=before,
        after={"plan_tier": sub.plan_tier.value, "status": sub.status.value, "mrr": sub.mrr, "provider": "paystack"},
    )
    await db.commit()


async def _handle_paystack_subscription_disabled(db: AsyncSession, data: dict) -> None:
    customer_code = (data.get("customer") or {}).get("customer_code")
    if not customer_code:
        return
    result = await db.execute(select(Subscription).where(Subscription.paystack_customer_code == customer_code))
    sub = result.scalar_one_or_none()
    if sub is None:
        return

    workspace = await db.get(Workspace, sub.workspace_id)
    before = {"plan_tier": sub.plan_tier.value, "status": sub.status.value, "mrr": sub.mrr}

    apply_subscription_state(sub, workspace, status=SubscriptionStatus.CANCELED)

    await record_audit(
        db, actor="paystack-webhook", workspace_id=sub.workspace_id, action="billing.subscription_canceled",
        entity_type="subscription", entity_id=str(sub.id), before=before,
        after={"plan_tier": WorkspacePlanTier.FREE.value, "status": sub.status.value, "mrr": 0.0},
    )
    await db.commit()


async def _handle_paystack_payment_failed(db: AsyncSession, data: dict) -> None:
    customer_code = (data.get("customer") or {}).get("customer_code")
    result = await db.execute(select(Subscription).where(Subscription.paystack_customer_code == customer_code))
    sub = result.scalar_one_or_none()
    await record_error(
        source="billing", message=f"Paystack payment failed for customer {customer_code}",
        workspace_id=sub.workspace_id if sub else None,
    )
    if sub is not None and sub.status != SubscriptionStatus.CANCELED:
        apply_subscription_state(sub, await db.get(Workspace, sub.workspace_id), status=SubscriptionStatus.PAST_DUE)
        await db.commit()
