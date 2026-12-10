# Requirement traceability matrix

Statuses: **not started**, **implemented** (code exists, not yet proven), **verified** (test + evidence
artifact pass), **blocked** (needs credentials/access/decision), **retired**. Implemented is never
reported as verified. Updated at the end of every slice.

Last updated: Phase 0 + first Phase 1 slice, branch `claude/verisprint-2`.

## Product workflows (01_PRODUCT_REQUIREMENTS §4)

| ID | Requirement | Existing implementation | Status | Test / evidence | Blocker |
|---|---|---|---|---|---|
| VS-01 | Onboarding + repo connection | GitHub install, repo discovery, backfill, trial cap | implemented (partial) | previous live run; `test_free_trial_only_analyzes_first_repo...` | Email verification missing; import budget confirmation missing; GitHub App credentials for staging |
| VS-02 | Requirements + traceability | `project_requirements` (title/description), Jira/Linear import | implemented (partial) | assurance tests | No baselines/versions, no exact source excerpts, no PDF/DOCX parsing, no confirmation step |
| VS-03 | Comprehensive application audit | `static_auditor.py`, `runtime_auditor.py` (HTTP probe) | implemented (partial) | `test_application_auditor_and_milestones.py` | No sandboxed runner, no browser journeys, no per-surface coverage model; staging host needed |
| VS-04 | Claim + PR verification | Commit/PR analysis, confidence, agent check API | implemented (unsafe) | E1 probe shows false approval | Atomic assertions, deterministic-first verdict rules, GitHub Checks write permission |
| VS-05 | Agent-native verification | MCP tools, agent check API, CLI, GitHub Action | implemented (partial) | MCP tests | Token plaintext (S1); `list_findings/get_evidence/list_requirements/request_recheck` to confirm |
| VS-06 | Continuous assurance | Re-verify on push, Slack/webhook regression alerts | implemented (partial) | assurance tests | Fingerprint dedupe/reopen, pause, budget, stale state |
| VS-07 | Agency/contractor delivery | Milestone fields on assurance project + decision endpoint | implemented (partial) | milestone tests | No client/milestone entities, submissions, disputes, reviewer role (S4) |
| VS-08 | Reports + chat | Report documents, client portal, repo chat citations | implemented (partial) | report tests | Versioned/hashed snapshots, JSON/CSV export, chat abstention |
| VS-09 | Commercial + ops | Trial, plans, Stripe/Paystack, operator console | implemented (unverified) | billing tests | Stripe/Paystack/Resend credentials; usage ledger; cost per run |

## Regression acceptance (03_QA §Regression)

| ID | Scenario | Status | Test / evidence | Notes |
|---|---|---|---|---|
| R01 | AI output truncated | implemented | code review F01 | needs automated test |
| R02 | Finished-work scoring by criteria + evidence | **failing** | E1 probe | Phase 1 guard, Phase 3 rebuild |
| R03 | Ticket create/sync/done → idempotent job | implemented | ticket-sync test | idempotency key not asserted |
| R04 | Repo chat citations | implemented | code review F03 | needs automated test |
| R05 | All-repo install discovery + quota | implemented | previous live run | needs automated test with mocked GitHub |
| R06 | Bounded history import with progress/resume | implemented (partial) | backfill job | no progress/resume |
| R07 | Operator bootstrap | implemented (partial) | CLI | no MFA, bootstrap not audited |
| R08 | Trial on 300 repos, atomic cap | **not started** | — | current cap is ordering-based, not atomic |
| R09 | Trial duration consistent | verified | config + copy grep (baseline §2 F12/F22) | |
| R10 | Empty deletion rejected, typed confirmation | implemented | `test_operator_erase_requires_typed_account_name` | no reauth |
| R11 | Reinstall after deletion | implemented | retention test (installation ID released) | live reinstall not re-run |
| R12 | Audit events for engine decisions | implemented (partial) | confidence worker audit record | verdicts in assurance module to confirm |
| R13 | Blank/zero price rejected | verified | schema `gt=0` + pricing 422 path | |
| R14 | Missing provider product → checkout unavailable | verified | `billing.test.tsx` | |
| R15 | Real gateway status | implemented | revenue page | |
| R16 | No unsupported competitor claims | **failing** | baseline F21 | Phase 2 |
| R17 | Marketing samples labelled | implemented (partial) | team-health label | full sweep in Phase 2 |
| R18 | Safe Markdown, XSS blocked | implemented | RichText has no raw HTML | needs XSS payload test |
| R19 | Actionable customer errors, no internals | implemented (partial) | — | sweep in Phase 1 |
| R20 | Classifier word boundaries | implemented | F19 | module to be hidden in Phase 2 |

## New feature acceptance (03_QA §New feature)

| ID | Test | Status | Phase |
|---|---|---|---|
| A01 | Ambiguous PRD retained + confirmation | not started | 3 |
| A02 | "Stripe done" without implementation → not approved | **failing** (E1) | 1 guard / 3 |
| A03 | Code exists, payment sandbox fails → blocks | not started | 3 |
| A04 | 14-line placeholder backend → partial/missing | implemented (static scan) | 3 |
| A05 | Real fix with tests → verified only if criteria pass | implemented (unsafe, see E1) | 3 |
| A06 | Missing credentials → blocked, no mock success | implemented (partial: 501/503 responses) | 1 |
| A07 | Button → persisted, reload, role, tenant | not started (no E2E suite) | 1-2 |
| A08 | Viewer hits admin route → rejected | not started (no viewer role) | 1 |
| A09 | Cross-tenant report/evidence ID | implemented (partial tests exist) | 1 |
| A10 | PR changes → prior verdict stale | not started | 5 |
| A11 | Duplicate webhook → one run, one charge | implemented (webhook inbox dedupe); no usage ledger | 5 |
| A12 | Malicious instruction in claim treated as data | not started (no test) | 3 |
| A13 | Repo metadata access / fork bomb sandboxed | not started (no sandbox) | 3, blocked on staging infra |
| A14 | Revoked/expired share denied | implemented (partial: portal tokens) | 4 |
| A15 | Contractor dispute → recheck, history | not started | 4 |
| A16 | Critical security failure blocks readiness | not started | 3 |
| A17 | Out-of-order payment webhook | not started | 6, blocked on Stripe test keys |
| A18 | Budget exhausted mid-run | implemented (partial: plan cost caps) | 3 |
| A19 | Backup restore | not started | 7, blocked on staging |
| A20 | Continuous regression reopens finding | implemented (partial) | 5 |
| A21 | Report export matches UI snapshot | not started | 3 |
| A22 | Keyboard/mobile navigation | not started | 2 |

## Security findings (baseline §4)

| ID | Finding | Status | Test |
|---|---|---|---|
| S1 | SCIM/MCP tokens plaintext | not started | — |
| S2 | Agent check bypasses paywall, no rate limit, unbounded load | not started | — |
| S3 | API docs public in production | not started | — |
| S4 | Milestone decision not reviewer-restricted | not started | — |
| S5 | Role model incomplete | not started | — |
| E1 | Verifier false approval | not started | — |
