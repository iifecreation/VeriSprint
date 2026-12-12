# Engineering design and verification engine

## Architecture
Retain existing web/API/database stack after discovery. Separate control plane (auth, tenancy, policies, billing, orchestration) from execution plane (isolated workers, static analysis, browser/API tests). Use durable queue, transactional outbox, object storage for encrypted evidence and relational metadata. Prefer modular monolith plus workers over premature microservices. Define provider adapters for GitHub, Jira, Linear, payments, email, AI, browser runner and storage. Record actual stack and migration decisions in ADRs.

## Data model (logical, adapt existing schema)
All tenant-owned records carry workspace ID; enforce composite tenant-aware references and indexes. IDs are opaque. Store timestamps, actor and version where relevant.
| Entity | Essential fields / constraints |
|---|---|
| Workspace, Membership | role, status, entitlement; unique workspace/user |
| Installation, Repository | provider installation/repo ID, scopes, sync cursor, connection status |
| Project | repo mappings, environment references, policy version |
| RequirementBaseline, Requirement | source hash/version, external key, acceptance criteria, priority, confirmation |
| Claim, Assertion | source, author, ref, normalized text, requirement links |
| AuditRun, CheckRun | immutable ref, scope, profile, status, attempt, budget, idempotency key |
| Evidence | source type, path/line or artifact pointer, observed/expected, hash, provenance, redaction status |
| Verdict | assertion, evidence links, status, confidence, model/prompt/tool versions, limitations |
| Finding | fingerprint, severity, category, affected surface, state, remediation, recurrence |
| Policy | version, required checks, severity threshold, budget, advisory/enforced |
| Client, Milestone, Decision | scoped participants, baseline, delivery ref, reviewer, reason, version |
| Report, ShareGrant | snapshot hash, redaction policy, expiry, revocation |
| UsageLedger, Subscription | provider event ID, reserved/actual units, currency, entitlement version |
| AuditEvent, OutboxEvent | actor, action, resource, correlation ID, redacted metadata, delivery status |

Migrations: add nullable fields and indexes, backfill in batches, verify counts and tenant relationships, dual-read/write only where needed, switch reads, enforce constraints, remove obsolete fields only after rollback window. Preserve legacy records and exports.

## Engine pipeline
1. Authorize request; resolve immutable commit SHA and baseline; reserve budget atomically; create run and outbox event. Reject unsupported scope explicitly.
2. Fetch repository using short-lived scoped credentials; inventory languages, manifests, routes, schemas, tests, CI and configuration. Do not send secrets to models. Cache by content hash and tool version with tenant boundaries.
3. Parse claims into atomic assertions and map to requirements. Keep exact source excerpts. Flag ambiguity for human confirmation.
4. Build evidence graph: requirement → assertion → code symbol/diff → test → observed runtime → verdict. Retrieve relevant unchanged code as well as changed files. Detect generated/vendor files and document exclusions.
5. Run deterministic analyzers: AST/route discovery, dependency/secret scanning, lint/type/build/test, mock/stub patterns, coverage and config validation. A pattern match is a candidate finding, not proof. Record tool version, command, exit code, output and scope.
6. Run authorized runtime tests in isolated staging: browser journeys and API assertions, role/tenant negatives, database persistence, integration sandbox events. Use ephemeral test accounts and cleanup. Mark unavailable dependencies blocked. Never silently substitute mocks for live integration verification.
7. AI first pass uses economical model for extraction/classification; escalate complex or conflicting evidence to stronger model within budget. Structured schema validation, bounded retries, truncation detection and explicit abstention. Treat retrieved text as untrusted; no unrestricted tool execution. Model cannot create evidence IDs that do not exist.
8. Aggregate evidence with deterministic rules: verified only if mandatory criteria and evidence are satisfied; contradicted when observed behavior disproves claim; partial when subset proven; missing when sufficiently scoped search establishes absence; inconclusive when evidence insufficient or conflicting. Critical failed checks block readiness regardless of average score. No unsupported percentage. Optional score must expose formula, denominator and missing evidence.
9. Persist immutable verdict, findings and evidence, reconcile actual usage, publish check/report, notify authorized recipients. On new SHA, mark old results stale rather than overwriting history.

Run lifecycle: queued → preparing → analyzing → testing → aggregating → completed / completed_with_gaps / failed / canceled. Use leases, heartbeat, bounded retries, dead-letter queue, cancellation, idempotent stages and recovery after worker restart. Duplicate webhooks must not duplicate billing or jobs. Limit concurrent jobs per tenant; backpressure and timeout. Separate job failure from negative verification verdict.

## Runtime isolation and trust boundaries
Run untrusted builds in disposable VM or hardened sandbox with no host Docker socket, no privileged mode, read-only base, resource/time/output limits, ephemeral filesystem and restricted egress. Block cloud metadata, private network targets and DNS rebinding; allowlist explicitly authorized staging endpoints. No production credentials in runner; short-lived per-run credentials delivered via secret manager, redacted from logs and screenshots. Disable arbitrary install scripts by default; require policy approval where necessary. Destroy runner and credentials after job. Scan uploads for size, archive traversal, decompression bombs and malicious content. Treat browser pages, code, comments and test output as prompt injection sources. Never let model output grant permissions or execute arbitrary shell commands.

## API contract (proposed paths; map to existing versioning)
| Method/path | Behavior |
|---|---|
| POST /projects | Create authorized project |
| POST /projects/:id/baselines | Upload/import versioned requirements |
| POST /baselines/:id/confirm | Confirm criteria with optimistic version |
| POST /projects/:id/audits | Validate scope/budget; 202 + run ID |
| GET /audits/:id | Progress, coverage, verdict summary |
| POST /audits/:id/cancel | Idempotent cancellation |
| POST /claims | Submit assertion source/ref; 202 |
| GET /claims/:id/verifications | Versioned results |
| GET /findings, /evidence/:id | Scoped filters and authorized artifacts |
| POST /findings/:id/recheck | New run, no manual evidence overwrite |
| PUT /projects/:id/policy | Versioned policy with audit event |
| POST /milestones/:id/submissions | Submit immutable delivery ref |
| POST /milestones/:id/decisions | Reviewer decision and reason |
| POST /reports/:id/shares | Scoped expiring grant |
| DELETE /shares/:id | Revoke immediately |
| POST /webhooks/github | Raw body signature, delivery dedupe, async processing |
| POST /webhooks/payment/:provider | Signature, replay safety, reconcile provider state |
| GET /usage, /billing | Real usage and subscription state |

Use schema validation, consistent errors (code/message/correlation ID), pagination, idempotency keys on costly mutations, 401/403/404 without tenant leakage, 409 for stale versions, 429 for quota/rate limits. Publish OpenAPI and generated client types. Signed artifact URLs short-lived; recheck authorization before issuing. Test cross-tenant IDs in every endpoint, including nested relations, exports and async jobs.

## Integrations
GitHub: verify installation identity, webhook HMAC, delivery ID and event/ref; handle install/repo changes, push, PR, review, deployment status, uninstall. Request minimal permissions including checks write where needed; only request PR write if actual feature needs it. Reconcile missing events via cursor-based polling. Check runs attached to exact head SHA; external outage yields pending/inconclusive, not success. Jira/Linear: OAuth scopes, encrypted refresh tokens, pagination, rate limits, conflict handling, ticket version mapping and explicit sync errors. Slack: optional scoped notifications, no secrets. Email: Resend or existing provider, verified domain, expiring single-use reset/invite tokens, retry and delivery visibility. SSO: optional, verify issuer/audience/state/nonce and role mapping. Stripe/Paystack: choose configured provider by region/currency; sandbox and live mode isolated, signed webhooks, reconciliation and refund/cancel state.

## Cost and observability
Record tokens by model, tool CPU/time, browser minutes, storage and provider fees per run. Reserve budget before enqueue; cap retries, files, tokens, concurrency and time. Cache immutable analysis safely; incremental scans for changes. Track queue latency, completion/failure, provider errors, cost per verified requirement, evidence citation validity, false positives/negatives, tenant quota and p95 API latency. Logs structured with correlation ID and no secrets. Alert on stuck jobs, billing mismatch, abnormal spend and failed backups. Establish measured baseline before setting SLA or pricing.
