# ADR-0001: Keep the FastAPI modular monolith plus arq workers

Status: accepted (Phase 0)

## Context
The spec asks for a control plane / execution plane split, a durable queue, a transactional outbox and
provider adapters, and warns against premature microservices. The current system is a FastAPI app with
47 routers, an arq worker on Redis with 28 jobs, a Postgres outbox (`outbox_events`) swept by cron, a
webhook inbox (`webhook_events`) for delivery dedupe, and integration clients under `app/integrations/`.

## Decision
Keep the existing stack. Treat the API as the control plane and the arq worker as the first execution
tier. Add a separate, disposable sandbox runner (ADR-0003) only for work that executes untrusted code or
drives a browser. Keep provider adapters in `app/integrations/`. No new services or languages.

## Consequences
- No rewrite; all existing data and routes stay.
- Run lifecycle states, leases and per-tenant concurrency must be added to the existing worker (Phase 3).
- arq's at-least-once delivery means every job must be idempotent (keyed on run ID + stage).
