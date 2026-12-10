# Migration, implementation and commercial release plan

## Phase 0 — discovery and stabilization
Inventory actual repository and reconcile previous audit branches. Run baseline suites, inspect all 20 reported fixes, reproduce critical failures, identify unsupported integrations and hardcoded data. Create traceability matrix, architecture decisions and threat model. Gate: baseline evidence and safe migration plan; no destructive changes.

## Phase 1 — production foundations
Fix auth, tenant isolation, operator bootstrap, secrets, email, GitHub permissions/events, trial enforcement, billing configuration, audit logs and deletion/reinstall. Configure staging, CI, backups, observability and sandbox. Gate: R01–R20 applicable tests, security regression and actual integration status. Missing credentials remain explicit blockers.

## Phase 2 — reposition and consolidate
Update public messaging, onboarding, navigation, dashboard and reports. Hide legacy modules via server-side flags, preserve exports and URLs with safe redirects. Remove unsupported claims and sample metrics from live views. Gate: all roles and routes tested; no dead navigation; legacy data intact.

## Phase 3 — verification core and application auditor
Implement requirement baselines, evidence graph, deterministic checks, calibrated verdicts, isolated runtime runner, comprehensive audit UI and report exports. Deliver one complete repository-to-report journey before adding breadth. Gate: A01–A09, A12–A13, A16, A18, A21; benchmark and measured costs.

## Phase 4 — agency/client workflow
Implement milestones, submissions, scoped client portal, evidence sharing, decisions and disputes. Gate: A14–A15, A21, cross-tenant and role tests; paid pilot readiness.

## Phase 5 — continuous and agent-native assurance
Implement GitHub checks, Action, MCP/CLI, policies, deployment events, regression alerts and optional Jira/Linear sync. Gate: A10–A11, A20, actual PR sandbox tests; advisory mode until benchmark approved.

## Phase 6 — commercial readiness
Configure real provider products/prices, checkout, invoices, cancellation, quotas, cost dashboard and support runbooks. Run provider sandbox tests and owner-authorized live smoke. Validate 5 paid pilots and contribution margin. Gate: A17, billing reconciliation, support and incident process. No paid launch while payments or email are unverified.

## Phase 7 — release candidate
Freeze scope, run full inventory suite and security review on exact release SHA. Rehearse migration and rollback, restore backup, load test, verify monitoring and accessibility. Canary release with explicit owner approval, monitor errors, cost, queue backlog and payment reconciliation. Roll back on security breach, data corruption, material error increase or billing mismatch. Never roll back database destructively; use compatible migrations and restore procedure where necessary.

## Deployment runbook
Separate development, staging and production accounts/databases/keys. Verify DNS/TLS, environment schema, secret rotation, migration lock, worker capacity, queue/storage permissions, email domain, GitHub webhook URL and payment webhook endpoints. Use infrastructure as code where practical; review existing Oracle/Cloudflare setup rather than assuming it is safe or sufficient. Deploy backward-compatible API then workers and frontend; smoke test auth, repository connection, audit, report and billing. Document previous image SHA, rollback commands, database compatibility and incident contacts. Set measured SLOs and RPO/RTO; proposed starting targets require owner approval and restore/load evidence.

## Definition of done and final handover
Each feature requires real implementation, migration, permissions, UI states, tests, documentation and evidence. Final handover must include actual branch/commit, inventory coverage counts, tests and artifacts, benchmark, cost measurements, configured integrations, unverified integrations, security findings, migration/rollback, operator setup and exact owner actions. Release status: READY only if all mandatory gates pass; otherwise NOT READY with blockers. Do not label untested features complete. Do not claim market fit until customer evidence exists.

## First commercial experiment
Sell a manually supervised application audit to agencies/founders before expanding scope. Ask for authorized repo, requirements and staging access; deliver a redacted evidence report and review call. Measure time, cost, usefulness, disputed findings and repeat demand. Convert repeated audits to continuous subscriptions only when customers demonstrate need. Keep expensive enterprise/SSO and optional analytics behind flags until justified.
