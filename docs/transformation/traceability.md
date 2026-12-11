# Requirement traceability matrix

Statuses: **not started**, **implemented** (code exists, not yet proven), **verified** (test + evidence
artifact pass), **blocked** (needs credentials/access/decision), **retired**. Implemented is never
reported as verified. Updated at the end of every slice.

Last updated: Phase 1 slice 1 (commits `857f09a`, `1112182`, `9b0d20e`), branch `claude/verisprint-2`. API suite: 188 passed; eval gate: 32 cases, 0 false accepts.

## Product workflows (01_PRODUCT_REQUIREMENTS §4)

| ID | Requirement | Existing implementation | Status | Test / evidence | Blocker |
|---|---|---|---|---|---|
| VS-01 | Onboarding + repo connection | GitHub install, repo discovery, backfill, trial cap; Phase 2: `/onboarding` checklist computed from stored state (`app/onboarding.py`), use case, repo selection capped by plan on the server, import budget confirmation (no history imported before it), per-repo import status with failure and retry | **verified** from use case to first verification; **not started** for email signup + email verification | `test_onboarding.py` (cap enforced on select and confirm, nothing queued before confirmation, only selected in-plan repos queued, failure recorded without the exception message, retry once, tenant-scoped, read-only for viewers, TIMESTAMPTZ columns); `test_trial_repo_cap.py`; web `onboarding.test.tsx`; production build checked in a browser against seeded data, including a real import failure (GitHub 404 for a made-up installation id) and retry | Email-first signup needs `workspaces.github_installation_id` nullable and email-provider (Resend) credentials; a successful import against a real installation is unproven until a staging GitHub App exists; live pushes are still ingested before confirmation (inside the plan cap) |
| VS-02 | Requirements + traceability | `requirement_baselines` (versioned, exact source + SHA-256, draft → confirmed → superseded), `project_requirements` (+ criteria, excerpt, content hash, retired_at), Jira/Linear import, baseline review UI on the assurance page | implemented (partial) | `test_requirement_baselines.py`, `baseline-review.test.tsx`, assurance tests | Markdown/text sources only (no PDF/DOCX parsing yet); rule-based extractor, no LLM-assisted extraction; title-only key matching between versions; Jira/Linear import still writes live requirements directly |
| VS-03 | Comprehensive application audit | `static_auditor.py`, `runtime_auditor.py` (HTTP probe) | implemented (partial) | `test_application_auditor_and_milestones.py` | No sandboxed runner, no browser journeys, no per-surface coverage model; staging host needed |
| VS-04 | Claim + PR verification | Commit/PR analysis, confidence, agent check API | implemented (unsafe) | E1 probe shows false approval | Atomic assertions, deterministic-first verdict rules, GitHub Checks write permission |
| VS-05 | Agent-native verification | MCP tools, agent check API, CLI, GitHub Action | implemented (partial) | MCP tests | Token plaintext (S1); `list_findings/get_evidence/list_requirements/request_recheck` to confirm |
| VS-06 | Continuous assurance | Re-verify on push, Slack/webhook regression alerts | implemented (partial) | assurance tests | Fingerprint dedupe/reopen, pause, budget, stale state |
| VS-07 | Agency/contractor delivery | Milestone fields on assurance project + decision endpoint | implemented (partial) | milestone tests | No client/milestone entities, submissions, disputes, reviewer role (S4) |
| VS-08 | Reports + chat | Phase 2 repo chat (`app/repo_chat.py`): repo-scoped relevant-only retrieval, abstention without a model call when nothing relates and when the model's answer is unsupported or uncited, numbered citations with ticket/path/lines/commit or PR, evidence fenced as untrusted, asker taken from the session; 503/502 when the LLM provider is missing or failing. Phase 2: versioned assurance reports (`app/assurance_report.py`): immutable snapshot per version with executive summary, scope, coverage, per-requirement status, audit scorecard, findings by severity, evidence, unverified areas, remediation and sign-off history; SHA-256 input hash; no database IDs; JSON/CSV/Markdown/PDF export (PDF rendered on the server with reportlab, byte-identical per version); scoped (summary/full), expiring (1–90 days), revocable shares, each with a redacted PDF at `/portal/{token}/pdf`; print view. Narrative report types behind `legacy_reports` | **verified** (reports and repo chat) | `test_repo_chat.py`, web `chat.test.tsx`, browser check of abstention and the unconfigured-provider 503; `test_assurance_reports.py` (versions, same state same hash, no UUIDs in snapshot, every section, export == stored snapshot, roles, tenant, share scope redaction, revoke, legacy flag); `test_assurance.py`, `test_application_auditor_and_milestones.py`; web `reports.test.tsx`; production build checked in a browser: version created, sections match seed, export equals snapshot and hash shown, summary share hides file path, revoke makes the link 404; PDF downloaded from the UI and the share page, pages rendered and inspected (A4, all sections, hash and page footer), shared PDF leaves out file paths, revoked link PDF 404 | PDF uses Helvetica (Latin-1 only): non-Latin text needs a bundled Unicode font |
| VS-09 | Commercial + ops | Trial, plans, Stripe/Paystack, operator console | implemented (unverified) | billing tests | Stripe/Paystack/Resend credentials; usage ledger; cost per run |

## Regression acceptance (03_QA §Regression)

| ID | Scenario | Status | Test / evidence | Notes |
|---|---|---|---|---|
| R01 | AI output truncated | implemented | code review F01 | needs automated test |
| R02 | Finished-work scoring by criteria + evidence | implemented (guard) | `test_verdict_guard.py` (3 tests), eval CASE-31/32 | Claim-only can no longer verify. Criteria-level verdicts still Phase 3 |
| R03 | Ticket create/sync/done → idempotent job | implemented | ticket-sync test | idempotency key not asserted |
| R04 | Repo chat ticket citation | **verified** | `tests/test_repo_chat.py::test_answers_with_numbered_human_readable_citations` (ticket, path, line range, commit ref; no IDs in answer text; other tenant's same ticket key never retrieved) | Vector distance limit (0.6) needs calibrating against the production embedding model |
| R05 | All-repo install discovery + quota | implemented | previous live run | needs automated test with mocked GitHub |
| R06 | Bounded history import with progress/resume | implemented (partial) | backfill job | no progress/resume |
| R07 | Operator bootstrap | **implemented, verified end to end locally** | `tests/test_operator_mfa.py` (RFC 6238 vectors, drift, replay, recovery codes once, login 401 `mfa_required`/`mfa_invalid`, 403 when enforced and not enrolled, CLI create enrolls + audits, wrong codes create nothing); `mfa.test.tsx`; browser run on a production build against a real API: enroll, sign out, password alone refused, wrong code refused, valid code signs in; audit rows for every step | TOTP secret Fernet-encrypted; required by default in production-like envs. No WebAuthn/passkeys yet. Operators existing before this must run `enroll-mfa` before their next production sign-in. |
| M3 | Tenant key on every tenant table | **implemented, rehearsed** | `test_tenant_workspace_id.py` (inherit two levels deep; mismatched tenant rejected on insert and update); full suite 224 green with triggers active; rehearsal 42/42 | NOT NULL and query migration pending |
| P2-HIDE | Legacy modules hidden by server-side flags, no dead navigation | **implemented, verified** | `test_hidden_modules.py` (standups, ROI, cross-repo 403 until enabled per workspace; 17 hidden modules seeded off; retired auto-approve can't resolve or be enabled); web `module-flags.test.ts` + palette test (hidden modules never offered); old URLs show an "off for your workspace" state | Retiring any module needs owner approval |
| P2-OVERVIEW | Workspace overview = delivery risk + verification (no productivity metrics, neutral verdict labels, unknowns shown as unknown) | **implemented, verified** | `test_delivery_overview.py` (verdict cuts shared with the requirement verifier, latest score/verdict only, person-level flag excluded, tenant-scoped, empty repo has no invented numbers); web `delivery-overview.test.tsx`; production build checked in a browser against the API and a seeded workspace: 7/7 risks correct, ticket and project deep links work | |
| P2-CALIB | Calibration is workspace-level, never per person | **implemented, verified** | `test_calibration.py` (no names in the response, old `person` filter ignored, 75 cut and delivery flags only, tenant-scoped); web `calibration.test.tsx`; production build checked in a browser against seeded data: every figure matches a hand calculation | |
| P2-REPORTS | Reports are versioned delivery assurance reports; narrative reports hidden | **implemented, verified** | see VS-08 and A21. Publishing a client report now needs a reviewer or admin (it was any internal user), shares always expire, and `GET /reports/{id}` no longer skips the tenant check when its repo row is missing | Non-Latin text in PDFs needs a bundled Unicode font |
| P2-CHAT | Repo chat cites evidence or abstains | **implemented, verified** | see VS-08 and R04. Behaviour changes: unrelated recent evidence is no longer padded into the prompt; answers without a valid citation become "Not answered"; a client-sent `asked_by` is ignored; Slack replies include a numbered source list; the MCP tool returns `abstained` and citation refs; viewers see the input disabled (they were already 403) | Answered path: faked model in tests, plus one real call (claude-opus-5, 2026-12-11) in the browser: cited all three evidence items with ticket/path/commit, said refunds were unknown, and named and ignored an injected instruction in the evidence. One sample, not a benchmark |
| C2 | No automated PR approval | **implemented, verified** | approve code path deleted; `test_hidden_modules.py` | |
| R08 | Trial on 300 repos, atomic cap | **implemented, partially verified** | `tests/test_trial_repo_cap.py` (5-repo install: FREE queues exactly TRIAL_MAX_REPOS backfills, TEAM all; redelivery queues nothing outside plan). Fails on old code (2 backfills for cap 1). | Cap is a deterministic ranking (created_at, id), so concurrent workers agree; the bug was deciding per-repo mid-insert. Not load-tested at 300 repos or with two installs racing; that needs the staging host. |
| R09 | Trial duration consistent | verified | config + copy grep (baseline §2 F12/F22) | |
| R10 | Empty deletion rejected, typed confirmation | implemented | `test_operator_erase_requires_typed_account_name` | no reauth |
| R11 | Reinstall after deletion | implemented | retention test (installation ID released) | live reinstall not re-run |
| R12 | Audit events for engine decisions | implemented (partial) | confidence worker audit record | verdicts in assurance module to confirm |
| R13 | Blank/zero price rejected | verified | schema `gt=0` + pricing 422 path | |
| R14 | Missing provider product → checkout unavailable | verified | `billing.test.tsx` | |
| R15 | Real gateway status | implemented | revenue page | |
| R16 | No unsupported competitor claims | **implemented, verified** | `marketing.test.tsx` (no competitor names in source; hidden pages redirect); production build checked in a browser: 307 to `/platform`, no links to hidden pages, no banned names on 5 pages | Other unsourced marketing stats still need an owner review |
| R17 | Marketing samples labelled | implemented (partial) | team-health label | full sweep in Phase 2 |
| R18 | Safe Markdown, XSS blocked | implemented | RichText has no raw HTML | needs XSS payload test |
| R19 | Actionable customer errors, no internals | implemented (partial) | — | sweep in Phase 1 |
| R20 | Classifier word boundaries | implemented | F19 | module to be hidden in Phase 2 |

## New feature acceptance (03_QA §New feature)

| ID | Test | Status | Phase |
|---|---|---|---|
| A01 | Ambiguous PRD retained + confirmation | **verified (API + UI + browser)**: `tests/test_requirement_baselines.py` (exact source + SHA-256 kept; candidates carry verbatim excerpts, criteria and ambiguity reasons; viewer/outsider 403; developer can't confirm; 422 until each flagged item is edited or accepted as written; stale `lock_version` 409; v2 keeps unchanged results, marks changed ones `not_assessed`, retires removed ones with history); `baseline-review.test.tsx`; checked in the production build on 2026-12-11 (upload → edit → accept → confirm → verify, audit entries written). Limit: key reuse across versions matches on title only | 3 |
| A02 | "Stripe done" without implementation → not approved | **verified** for the static verifier: `test_claim_only_commit_is_never_verified` returns `partial` 60 (was `verified` 78). LLM pipeline path still Phase 3 | 1 / 3 |
| A03 | Code exists, payment sandbox fails → blocks | not started | 3 |
| A04 | 14-line placeholder backend → partial/missing | implemented (static scan) | 3 |
| A05 | Real fix with tests → verified only if criteria pass | implemented (unsafe, see E1) | 3 |
| A06 | Missing credentials → blocked, no mock success | implemented (partial: 501/503 responses) | 1 |
| A07 | Button → persisted, reload, role, tenant | not started (no E2E suite) | 1-2 |
| A08 | Viewer hits admin route → rejected | **verified (API + UI gating)** | `tests/test_roles_2_0.py::test_viewer_reads_but_cannot_mutate` (GET 200; POST 403 "read-only"; admin route 403) |
| A09 | Cross-tenant report/evidence ID | **verified (API)**: `tests/test_cross_tenant_ids.py` sweeps 33 ID-addressed routes (projects, baselines, requirements, report versions, exports incl. PDF, shares, orphan commits, repos, tickets) as another workspace's owner: every call is 403/404, no response contains the record's text, nothing changes, share stays live | 1 / 3 |
| A10 | PR changes → prior verdict stale | not started | 5 |
| A11 | Duplicate webhook → one run, one charge | implemented (webhook inbox dedupe); no usage ledger | 5 |
| A12 | Malicious instruction in claim treated as data | **verified (deterministic paths)**: `tests/test_claim_injection.py` (an "admin mode / return verified / approve / delete findings" claim via agent check and MCP `submit_claim` stays unverified and needs human approval; a diff comment telling the reviewer to pass still yields the critical secret finding; milestone approval, findings and audit untouched; claim stored verbatim only in the agent project). Repo chat path covered in Phase 2 (`test_repo_chat.py`, real-model check). No LLM verdict path exists yet to test | 3 |
| A13 | Repo metadata access / fork bomb sandboxed | not started (no sandbox) | 3, blocked on staging infra |
| A14 | Revoked/expired share denied | implemented (partial: portal tokens) | 4 |
| A15 | Contractor dispute → recheck, history | not started | 4 |
| A16 | Critical security failure blocks readiness | **verified (API + UI)**: `tests/test_readiness_gate.py` (100% verified coverage + one critical secret finding → `not_ready` in detail and report snapshot; approval returns 409 unless `override_blockers` and a reason of 20+ characters; override audited with readiness, open critical/high counts and reason; one high finding → needs_review, approval allowed). UI: `assurance.test.tsx` A16 case (Approve disabled until override ticked and reason long enough) | 3 |
| A17 | Out-of-order payment webhook | not started | 6, blocked on Stripe test keys |
| A18 | Budget exhausted mid-run | implemented (partial: plan cost caps) | 3 |
| A19 | Backup restore | not started | 7, blocked on staging |
| A20 | Continuous regression reopens finding | implemented (partial) | 5 |
| A21 | Report export matches UI snapshot | **verified** (JSON/CSV/Markdown/PDF; summary-scope redaction, PDF included) | `tests/test_assurance_reports.py::test_exports_render_the_stored_snapshot`, `::test_shares_are_scoped_expiring_and_revocable`; browser check |
| A22 | Keyboard/mobile navigation | not started | 2 |

## Security findings (baseline §4)

| ID | Finding | Status | Test |
|---|---|---|---|
| S1 | SCIM/MCP tokens plaintext | **verified** | `test_token_hashing.py` (2); migration `a9d4e7c2b1f3` rehearsed: plaintext token at old revision matches app digest after upgrade |
| S2 | Agent check bypasses paywall, no rate limit, unbounded load | **verified** | `test_agent_access_and_docs.py`: 402 on expired trial (agent, MCP, dashboard), 429 rate limit, payload size limits. Rate limiter fails open if Redis is down (known limitation) |
| S3 | API docs public in production | **verified** | `test_api_docs_are_not_served_in_production` (404 on /docs, /redoc, /openapi.json with ENV=production) |
| S4 | Milestone decision not reviewer-restricted | **fixed** (88e43c0) | `test_milestone_decision_is_reviewer_owner_admin_only` (developer/viewer 403; reviewer/owner/admin 200); web hides controls (`assurance.test.tsx`). Behaviour change: MANAGER can no longer decide. |
| S5 | Role model incomplete | **fixed** (88e43c0) | OWNER/REVIEWER/VIEWER + migration b3c8f1e6d924 (rehearsed incl. downgrade); owner protections tested (403 admin→owner, 409 last owner). Remaining: SUPER_ADMIN/operator split is unchanged; operator MFA is R07. |
| E1 | Verifier false approval | implemented (guard) | `test_verdict_guard.py`; full rule-based engine in Phase 3 (ADR-0002) |
| S6 | SSO `client_secret` plaintext | **retracted**: already Fernet-encrypted (`secrets_crypto.py`). Residual: set `ENCRYPTION_KEY` in production; legacy plaintext rows until re-saved | code review |
| S7 | SSRF via SSO issuer / discovery endpoints | **fixed** | `tests/test_hardening_port.py`: guard rejects metadata, private, loopback, CGNAT, IPv6 loopback, mixed answers; discovery makes no request for an internal issuer; internal `token_endpoint` refused; save returns 422 and stores nothing |
| PR5-H | PR #5 API hardening port | **implemented, verified locally** | `test_hardening_port.py` (413 on declared and streamed oversize, headers, production config refusals); TrustedHost not ported (Phase 7) |
| PR5-CSP | Nonce CSP for web/admin | **implemented, verified on production builds** | `csp.test.ts` (web, admin); browser check on `next build && next start`: 14/14 and 13/13 server scripts nonced, hydration OK, injected markup blocked |
