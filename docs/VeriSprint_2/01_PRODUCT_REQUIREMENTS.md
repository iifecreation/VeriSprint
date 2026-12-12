# Product requirements — VeriSprint 2.0

## 1. Product thesis
VeriSprint independently checks whether software delivery claims are supported by code, requirements, runtime behavior and reproducible evidence. Position as software delivery assurance, not employee surveillance, generic engineering analytics, a security certification service or an autonomous payment arbiter. Tagline: Don't just trust that it's built. Verify it.

Initial buyer: software agency owner or technical/nontechnical founder accepting a delivery milestone. Secondary: AI builders and engineering leads seeking continuous verification. Enterprise procurement follows after trust and security maturity. The audit's 65–70% potential is a hypothesis, not measured market fit. Validate with paid pilots before scaling.

## 2. Feature disposition
| Existing area | Decision | Target behavior |
|---|---|---|
| Claim-to-code engine | Refactor/core | Requirement-linked evidence and calibrated verdicts |
| GitHub integration | Keep/strengthen | Scoped installations, history, PR checks, replay-safe events |
| Client portal | Expand | Milestones, evidence, approval and dispute workflow |
| MCP server | Expand | Scoped verification tools, asynchronous jobs |
| Repo chat | Keep/support | Evidence citations, permission-aware retrieval, abstention |
| Jira/Linear | Keep | Requirement and ticket sync with explicit connection status |
| Audit logs | Expand | Append-only decision and administrative history |
| Reports | Refactor | Versioned delivery assurance reports |
| DORA | Keep optional | Only measured metrics; missing data shown as unavailable |
| Standups | Hide by default | Optional legacy feature, not primary navigation |
| Team health/pulse surveys | Hide | Export and retention policy before retirement |
| Working agreements | Hide | Preserve data, remove from default navigation |
| Capitalization/investment mix | Hide | Preserve exports; no new development |
| General productivity dashboards | Consolidate | Delivery risk and verification overview |
| Individual productivity ranking | Retire from default product | No automated employment decisions |

## 3. Personas and access
Owner manages workspace, billing, deletion and integrations. Admin manages projects, policies and members. Engineer submits claims, reviews findings and reruns checks. Reviewer approves or rejects delivery with reason. Client sees only explicitly shared projects/milestones and sanitized evidence. Viewer reads authorized reports. Platform operator manages service health, pricing, abuse and support, without default access to customer code. Service accounts have narrowly scoped tokens. Enforce server-side permissions and tenant scope on every resource, job and export; UI visibility is not authorization.

## 4. Core product workflows
### VS-01 Onboarding and repository connection
Create account, verify email, create workspace, select use case, connect GitHub, select repositories, confirm import budget, import history, create first project, upload requirements or choose a claim, run first verification. Show progress and retry states; all-repositories installation must discover repos but not exceed entitlement or import budget. Reinstallation must work after deletion. Support revocation and stale credentials. Never silently run costly imports.

### VS-02 Requirements and traceability
Import Markdown, text, PDF or DOCX (with safe parser limits), Jira/Linear tickets or manual requirements. Preserve source version and exact excerpts. Extract candidate requirements with IDs, acceptance criteria, priority, dependencies and scope; human confirms ambiguous criteria. Version baselines; changes invalidate affected evidence, not unrelated results. Map each requirement to code symbols, commits, tests, runtime observations and findings. Status: verified, partial, contradicted, missing, inconclusive, not assessed, not applicable (with reason). Display coverage denominator and excluded items. Never treat an absent search result as proof of missing implementation unless scope and search completeness justify it.

### VS-03 Comprehensive application audit
Inputs: repo/ref, requirements baseline, optional staging URL, authorized test accounts by role, stack hints, audit profile and budget. Discover routes, pages, APIs, data models, actions, jobs, integrations and configuration. Build an audit plan, let user confirm destructive/external actions, execute static and runtime checks, aggregate findings and generate report. Provide per-surface coverage: discovered, attempted, passed, failed, blocked, skipped. A static-only audit must explicitly say runtime unverified. Never test live production destructively.

Audit dimensions: frontend rendering and responsive behavior; navigation and buttons; form validation and error states; authentication and role authorization; tenant isolation; API contracts and negative cases; persistence and transactions; integrations and webhooks; background jobs; hardcoded/mock data; security and dependency risks; accessibility; deployment configuration; backups and observability. Verify real outcomes (e.g. create record, reload, retrieve from API, confirm correct tenant, clean up). Evidence includes exact commit, path/line or request/test artifact, timestamp, redacted observed/expected values and limitations.

### VS-04 Claim and PR verification
A claim includes actor, source, text, requirement IDs, repo/ref and scope. Compare base/head diffs plus relevant unchanged code and tests. Separate claims into atomic assertions. Run deterministic checks first; use AI to interpret evidence and identify gaps. Return per-assertion verdict, supporting and contradictory evidence, missing evidence, confidence and suggested next action. Publish GitHub check with summary and link; default advisory mode, optional required check after evaluation. A new head SHA supersedes prior results. No automatic merge; no approval on timeout or missing evidence.

### VS-05 Agent-native verification
Expose MCP tools `submit_claim`, `get_verification`, `list_findings`, `get_evidence`, `list_requirements` and `request_recheck`; authenticated REST and CLI equivalents. Return job ID, status, scoped findings and evidence links. Agents may propose fixes but cannot approve their own work or change policies. GitHub Action supports claim file or PR body, budget, timeout and configurable exit codes. Publish examples for Claude Code, Cursor and Antigravity without claiming compatibility until tested.

### VS-06 Continuous assurance
On PR, push, deployment or scheduled scan, compare new evidence against previous verified baseline. Detect regression, new placeholders, changed requirements, broken flows and policy failures. Deduplicate alerts by finding fingerprint and revision; reopen resolved issues when evidence returns. Allow pause, budget caps and notification routing. Show last successful verification and stale state. A deployment event alone does not establish readiness.

### VS-07 Agency and contractor delivery
Create client, project, milestone, agreed requirement baseline, due date and optional contract reference. Submit delivery claim with commit/ref. Reviewer sees evidence, requests changes, accepts or rejects with reason. Client can comment, dispute and request recheck; maintain immutable decision history and versions. Share only selected redacted evidence via authenticated portal or expiring revocable link. No automatic payments, accusations or legal certification. Support export for human approval and invoicing workflows.

### VS-08 Reports and chat
Generate executive summary, scope, coverage, per-requirement status, findings by severity, evidence, unverified areas, remediation and sign-off history. Export PDF/JSON/CSV; version and hash report inputs. Repo chat answers only from authorized indexed evidence, cites source path/ref, and says unknown when unsupported. Never show raw database IDs or confidential code in client reports without explicit scope.

### VS-09 Commercial and operational features
Trial with configurable 30-day default, one repository and explicit usage caps; enforce on server and workers. Plans and prices only purchasable when provider IDs and currency are valid. Checkout, signed webhook, idempotent subscription state, invoices, cancellation, grace period and entitlement reconciliation. Show real gateway health. Operator console: customer lifecycle, plan versions, usage, cost, queue health, integration status, incidents, feature flags and audited support access. Never allow blank/zero price publication accidentally.

## 5. UX and information architecture
Public: home, how it works, application audit, PR verification, AI builders, agencies, founders, pricing, security/trust, docs, contact, legal, status. Auth: sign up, login, verify, reset, invite, MFA/SSO where supported. Workspace: overview, projects, project detail, requirements, audits, audit run, findings, evidence explorer, claims, PR checks, continuous policies, milestones, clients, reports, repo chat, integrations, usage/billing, team/roles, settings, audit log. Client: overview, milestones, report detail, evidence, comments and decisions. Operator: overview, tenants, plans, subscriptions, usage/cost, jobs, integrations, incidents, flags, audit logs and access management.

Every list has search/filter, pagination, permission-aware actions, loading, empty, error and retry states. Detail pages show status, last update, scope and evidence. Every mutation has validation, feedback and audit event; irreversible actions require explicit confirmation. Responsive keyboard-accessible UI; target WCAG 2.2 AA. No fake charts or marketing statistics. Example screenshots labelled illustrative. Primary CTA: run verification; secondary: view evidence. Use neutral verdict labels, not misleading green production badges.

## 6. Business validation and pricing
Test one-time audits ($19–49 quick, $99–299 comprehensive) and subscriptions ($29 builder, $79 professional, $199 agency, $499+ business) as hypotheses only. Define quotas by verified PR, audit compute and repo size, not unlimited seats. Interview 15 target buyers, run 5 paid pilots, measure time to first evidence, repeat use, cost per audit, false verdicts, conversion and willingness to pay. Prefer manual concierge delivery initially. No revenue promises. Require measured contribution margin and customer evidence before expanding enterprise modules.
