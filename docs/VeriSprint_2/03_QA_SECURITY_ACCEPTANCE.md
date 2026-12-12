# QA, security and acceptance specification

## Audit baseline from supplied report
Reported (not independently verified): 140 API routes with no crashes, 142 API and 76 frontend tests passing, 20 fixes in 54b23a8/e40b958, separate test database, 6 genuine and 2 false claim cases. PR #5 reportedly unmerged. Do not assume current branch contains fixes. Reproduce baseline and compare actual results. The original report's claim of no fake data is not sufficient evidence.

## Regression acceptance matrix
| ID | Scenario | Required evidence |
|---|---|---|
| R01 | AI output truncated | Structured retry or inconclusive; no lost evidence or false success |
| R02 | Finished work scoring | Mandatory criteria and cited evidence determine verdict |
| R03 | Ticket created/synced/done | Idempotent verification job with correct ref |
| R04 | Repo chat ticket citation | Human-readable ticket/path/ref, scoped retrieval |
| R05 | All-repo GitHub install | Discovery works, quota enforced, selection visible |
| R06 | History import | Bounded import, progress, dedupe, resume |
| R07 | Operator bootstrap | Secure one-time setup, MFA where available, audit |
| R08 | Trial on 300 repos | No more than entitled repos/jobs; atomic cap under concurrency |
| R09 | Trial duration | Configured 30 days reflected consistently in entitlement and copy |
| R10 | Empty deletion request | Rejected; typed confirmation, reauth, authorization, audit |
| R11 | Reinstall after deletion | New authorized workspace connection succeeds without stale access |
| R12 | Engine decisions | Audit events for verdicts, flags and optional legacy standups |
| R13 | Blank/zero price | Rejected unless explicit authorized free-plan workflow |
| R14 | Missing provider product | Checkout unavailable with truthful explanation |
| R15 | Gateway disconnected | Real status, no hardcoded connected label |
| R16 | Competitor claims | Remove unsupported comparisons |
| R17 | Marketing samples | Label examples; remove unsourced statistics |
| R18 | Markdown output | Safe rendering, XSS payload blocked |
| R19 | Customer errors | Actionable messages, no internal secrets/paths |
| R20 | Legacy classifier | Correct word boundaries or hidden module; no fabricated classification |

## New feature acceptance matrix
| ID | Test | Pass condition |
|---|---|---|
| A01 | Upload PRD with ambiguous requirements | Exact source retained; confirmation required; version tracked |
| A02 | Claim says Stripe done but no implementation | Contradicted/missing with evidence and scope, not approved |
| A03 | Code exists but payment sandbox fails | Runtime failure blocks verification |
| A04 | 14-line placeholder backend | Partial/missing with specific evidence |
| A05 | Real completed fix with tests | Verified only if criteria and mandatory checks pass |
| A06 | Missing credentials | Blocked/inconclusive, no mock success |
| A07 | Button submits form | Record persists, reload works, role and tenant verified |
| A08 | Hidden admin route accessed by viewer | Server rejects, no data leak |
| A09 | Cross-tenant report/evidence ID | No data or artifact access |
| A10 | PR changes after verification | Prior verdict stale; check tied to new SHA |
| A11 | Duplicate webhook / worker restart | One logical run and one usage charge |
| A12 | Agent submits malicious instruction in claim | Treated as data; no unauthorized actions |
| A13 | Repo tries metadata access or fork bomb | Sandbox denies/terminates; host unaffected |
| A14 | Client share revoked/expired | Access denied including artifact retrieval |
| A15 | Contractor disputes verdict | Reviewer can request recheck; history retained |
| A16 | Critical security failure with high coverage | Readiness blocked regardless of average |
| A17 | Payment webhook out of order | Reconcile authoritative provider state |
| A18 | Budget exhausted mid-run | Stop safely, preserve partial evidence, reconcile usage |
| A19 | Backup restore | Restore tested in isolated environment with measured RPO/RTO |
| A20 | Continuous regression | Finding reopens with new evidence and deduplicated alert |
| A21 | Report export | Same snapshot/version as UI; redaction verified |
| A22 | Keyboard/mobile navigation | All primary journeys usable; accessibility checks recorded |

## Exhaustive surface testing procedure
Generate actual inventory from router manifests, API registration, UI components, navigation, forms and role policies. For each page test direct URL, navigation, reload, unauthorized role, loading/empty/error/populated state, responsive layout and keyboard access. For each button/action test enabled/disabled rules, valid/invalid input, duplicate click, network failure, persisted outcome, permission and audit event. For each API test schema, success, invalid input, missing auth, wrong role, wrong tenant, missing record, stale version, concurrency, rate limit and downstream failure where relevant. For jobs test retry, cancellation, lease expiry and duplicate delivery. For integrations distinguish mocked contract tests, provider sandbox tests and live verification. Maintain one row per actual surface; this document is a minimum, not a substitute for inventory.

## Security gates
Threat model covering tenant escape, IDOR, XSS/CSRF, SSRF, injection, malicious repos, prompt injection, token leakage, supply chain, webhook spoofing, billing abuse, operator abuse and data deletion. Use secure cookies/session rotation or existing hardened token scheme; high-entropy production secret, rotation plan, password hashing, rate limits, single-use reset tokens and MFA for privileged roles. Enforce authorization centrally and in data access. Encrypt data and provider tokens, secret manager, least privilege, signed webhook raw-body verification, CSP and safe rendering. Dependency/SAST/secret scans; authorized DAST against staging; manually review high-risk paths. No critical/high exploitable findings unresolved at release. Re-run prior 40-check attack suite if available and document differences; do not claim it ran if missing.

Privacy: explicit repository access consent, data minimization, configurable retention, export/deletion workflow, subprocessors and model data handling disclosed, customer code not used for training without explicit authorization. Review applicable privacy obligations with qualified counsel. Audit operator access, time-limit break-glass privileges, redact sensitive evidence. Deletion must include derived indexes/artifacts and documented backup expiry.

## Engine evaluation
Build labelled benchmark across stacks and claim types: true, false, partial, ambiguous, missing context, runtime-only failure, misleading tests, malicious instructions, large diffs and cross-file dependencies. Separate tuning and held-out sets by repository. Start with at least 100 independently labelled cases; expand toward 500+ before enforced checks. Use two reviewers for disputed labels. Report per-class precision/recall, false approvals, false rejections, abstention, citation validity, cost and latency with sample sizes. Proposed initial gate: zero observed false approvals on critical held-out cases, >=95% valid citations, >=90% precision for verified verdicts; report confidence intervals and do not interpret zero observed errors as zero risk. Keep advisory mode until owner reviews evaluation and pilot outcomes. Re-evaluate on model/prompt/tool changes.

## Release evidence
CI unit/integration/E2E, migration rehearsal, staging smoke, load test against documented expected traffic, security findings, backup restore, provider sandbox and approved live smoke, accessibility, cost benchmark and owner sign-off. Every result includes SHA, environment, date, command, artifact and pass/fail/blocked. No critical blocked test may be waived silently. Final report lists known limitations and exact unsupported capabilities.
