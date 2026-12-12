# Runbook: billing, support and incidents

Status: written in Phase 6 (2026-12-11). **Not yet rehearsed**: nobody has run
these steps against staging or live providers. Treat each step as a draft
until it has been done once and corrected.

## Billing: daily check

1. Operator console → Subscriptions & Billing → **Billing reconciliation**.
2. Read the provider line first. "Not compared with Stripe" means only local
   checks ran; it is not evidence that Stripe agrees.
3. For each item:

| Item | Meaning | Action |
|---|---|---|
| Paid tier without a live subscription | Workspace has paid access but its subscription is missing or canceled | Check the provider dashboard. If canceled there, the webhook was lost: replay it (Operator → Webhooks) or downgrade the workspace with an audited note. Never grant access without a provider record |
| Plan tier mismatch | Subscription and workspace disagree | Replay the latest `customer.subscription.updated` for that customer |
| Access suspended after failed payment | Grace period (BILLING_GRACE_DAYS, default 7) ended; core features return 402 | Contact the owner. Access returns automatically when the provider reports payment |
| Past due without a grace deadline | State from before Phase 6 | Replay the latest subscription event; it sets the deadline |
| Payment webhook not processed | Event failed or stuck for over 5 minutes | Read the error, fix the cause, then replay from Operator → Webhooks. Replays are idempotent |
| Provider disagrees | Stripe status differs from VeriSprint | Stripe is authoritative. Replay or trigger a subscription update; investigate why the webhook didn't land |

## How payment webhooks are handled (A17)

- Signature checked on the raw body; unsigned or forged → 400, nothing stored.
- Each event ID is processed once (webhook inbox). Duplicates return `duplicate: true`.
- With `STRIPE_SECRET_KEY` set, the handler reads the subscription from Stripe
  and applies that, so arrival order doesn't matter.
- Without it, events older than the newest applied state are ignored, and a
  canceled subscription is never revived by a late event for the same ID.
  Each ignored event is audited as `billing.stale_event_ignored`.
- Failed payment → past due, paid access until the grace deadline. A second
  failure doesn't extend it. Payment → deadline cleared.

## Support requests

- Customer messages arrive in Operator → Messages. Answer within one business day (target; not yet measured).
- Operators have no default access to customer code. Impersonation is audited
  and must be requested by the customer in writing; record the request in the
  audit note.
- Refunds and plan changes are made in the provider dashboard, never by editing
  the database; the webhook brings VeriSprint in line.

## Incidents

Severity:
- **SEV1**: data exposure across tenants, wrong billing for many customers, service down.
- **SEV2**: one feature broken for many, or billing wrong for one customer.
- **SEV3**: everything else.

Steps:
1. Open an incident note (time, reporter, symptom). One person leads.
2. Contain: disable the feature flag, pause the worker, or roll back the
   release (see migration-plan.md; never a destructive database rollback).
3. For billing: stop sending invoices or changing plans by hand until
   reconciliation is clean.
4. Tell affected customers what happened and what they need to do, once facts
   are confirmed. No guesses.
5. Within 5 business days: write what happened, why, and what changes, and
   link the fix commit.

Owner actions still needed: on-call contact list, status page provider, the
customer email sender (A06) and Stripe test keys to rehearse this runbook.
