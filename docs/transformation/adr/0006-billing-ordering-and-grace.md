# ADR-0006: Payment webhook ordering and grace period

Status: accepted (Phase 6, 2026-12-11)

## Context

Spec A17: an out-of-order payment webhook must reconcile to the provider's
state. The existing handlers applied each event's payload as it arrived:

- a late `past_due` could overwrite a newer `active`, and a late `active`
  could revive a canceled subscription;
- `customer.subscription.updated` with status `canceled` (how Stripe reports
  end-of-period cancellation) left the workspace on the paid tier;
- past due (also unpaid and paused) kept paid access with no end.

## Decision

- `apply_subscription_state` in `app/routers/billing.py` is the only path from
  provider state to access, for Stripe and Paystack.
- When `STRIPE_SECRET_KEY` is set, subscription and failed-payment events
  re-read the subscription from Stripe and apply that (authoritative).
- Otherwise `subscriptions.provider_state_at` holds the newest event time
  applied; older events are ignored and audited, and a canceled subscription
  ID is terminal.
- `workspaces.billing_grace_ends_at` is set on the first failed payment
  (`BILLING_GRACE_DAYS`, default 7) and cleared on payment or cancellation.
  `workspace_has_active_access` ends paid access after it, with its own 402
  message. The customer billing page shows the deadline.
- `app/billing_reconcile.py` and `GET /admin/billing/reconciliation`: a
  read-only report of local inconsistencies, stuck webhooks and (when the key
  is set) disagreements with Stripe. It changes nothing.

## Limits

- Stripe event `created` has one-second resolution; two events in the same
  second apply in arrival order. The authoritative read removes this when the
  key is set.
- Nothing here has run against Stripe's sandbox (no test keys). Tests sign
  events locally with a throwaway secret and go through the real signature
  check; the provider read is replaced in tests.
