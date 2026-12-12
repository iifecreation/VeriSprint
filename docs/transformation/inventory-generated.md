# Generated inventory (do not edit by hand)

Produced by `apps/api/scripts/generate_inventory.py` from the live route table, worker registry,
ORM metadata and Settings model. Dispositions come from `MODULE_DISPOSITION` in that script.

- API routes: **214** across 52 modules
- Worker jobs: **28**, cron jobs: **3**
- Database tables: **55**
- Settings / environment variables: **63**

## API routes by module

| Module | Disposition | Note | Routes |
|---|---|---|---|
| `accuracy` | refactor | Delivery accuracy -> verification overview. | 1 |
| `admin` | refactor | Operator console API. Add usage/cost, jobs, incidents, audited support access. | 23 |
| `admin_auth` | keep | Separate operator auth. Needs MFA + one-time bootstrap audit (R07). | 8 |
| `ai_cost` | hide | AI tool spend tracking; not core. | 5 |
| `allocation` | hide | Investment mix; preserve exports. | 2 |
| `assurance` | refactor | Core of 2.0. Verifier is keyword overlap: false approvals (A02 fails). | 26 |
| `audit` | keep | Append-only audit log (DB triggers). | 2 |
| `auth` | keep | Customer auth. Needs email verification, MFA for owners (Phase 1). | 14 |
| `billing` | keep | Stripe/Paystack. Live verification blocked on credentials. | 6 |
| `capitalization` | hide | Preserve exports; no new development. | 1 |
| `changelog` | hide | Visual changelog; not core. | 1 |
| `chat` | keep | Repo chat with citations; needs abstention + permission-aware retrieval. | 2 |
| `client_portal` | refactor | Token portal -> milestones, decisions, disputes, expiring grants (VS-07). | 2 |
| `code_health` | investigate | May feed deterministic checks. | 1 |
| `code_provenance` | investigate | AI-provenance; keep only if evidence-backed. | 1 |
| `contact` | keep | Public contact form. | 1 |
| `contributions` | retire | Per-person productivity ranking: retire from default product. | 1 |
| `dashboard` | refactor | Consolidate into delivery-risk + verification overview (Phase 2). | 2 |
| `dora` | keep | Optional; show only measured metrics. | 1 |
| `efficiency` | hide | General productivity analytics; consolidate or hide. | 1 |
| `flags` | keep | Server-side feature flags (fail closed). | 2 |
| `forecast` | hide | General analytics. | 1 |
| `framework` | framework |  | 4 |
| `github_app` | keep | Signed webhook + install flow. Needs checks:write, delivery dedupe review. | 2 |
| `goals` | hide | General analytics. | 3 |
| `integrations` | keep | Jira/Linear connection status (VS-02). | 3 |
| `main` | framework |  | 2 |
| `mcp_config` | refactor | MCP token stored in plaintext: hash it (Phase 1). | 2 |
| `milestones` | investigate |  | 16 |
| `mount` | framework |  | 1 |
| `onboarding` | investigate |  | 5 |
| `orphans` | keep | Orphan commits = unclaimed work evidence. | 3 |
| `pr_autoroute` | investigate | PR policy auto-approve conflicts with 'no auto approval' rule. | 2 |
| `pricing` | keep | Plan catalogue. Zero/blank price rejected (R13). | 2 |
| `pulse` | hide | Team health surveys; export + retention before retirement. | 3 |
| `reports` | refactor | Versioned, hashed assurance reports with exports (VS-08). | 13 |
| `repos` | keep | Repo selection/listing. | 4 |
| `risk` | investigate | Risk radar; may fold into delivery-risk overview. | 1 |
| `roi` | hide | ROI estimates; risk of unsupported numbers. | 1 |
| `scim` | refactor | SCIM token stored in plaintext: hash it (Phase 1). | 5 |
| `services` | keep | Service catalogue for multi-repo projects. | 3 |
| `settings` | keep | Workspace settings. | 4 |
| `slack` | keep | Optional notifications. | 1 |
| `sprints` | investigate | Sprint views; keep only if tied to verification. | 5 |
| `sso` | keep | Optional enterprise; behind workspace_sso flag. | 2 |
| `sso_config` | keep | Optional enterprise; behind workspace_sso flag. | 3 |
| `standup` | hide | Legacy; off by default, not in primary nav. | 4 |
| `teams` | keep | Membership. Role model must grow to owner/admin/engineer/reviewer/client/viewer. | 4 |
| `tickets` | refactor | Becomes requirement/claim source (VS-02/VS-04). | 8 |
| `value_stream` | hide | General analytics. | 1 |
| `work_units` | investigate | Unclear; review before Phase 2. | 1 |
| `working_agreements` | hide | Preserve data; remove from default nav. | 2 |

## Every route

| Method | Path | Module | Guard |
|---|---|---|---|
| GET | `/accuracy` | accuracy | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| GET | `/admin/audit` | admin | get_current_admin |
| GET | `/admin/billing/reconciliation` | admin | get_current_admin |
| GET | `/admin/contact-messages` | admin | get_current_admin |
| POST | `/admin/contact-messages/{message_id}/resolve` | admin | get_current_admin |
| GET | `/admin/errors` | admin | get_current_admin |
| POST | `/admin/errors/{error_id}/resolve` | admin | get_current_admin |
| GET | `/admin/flags` | admin | get_current_admin |
| POST | `/admin/flags` | admin | get_current_admin |
| PATCH | `/admin/flags/{flag_id}` | admin | get_current_admin |
| GET | `/admin/metrics` | admin | get_current_admin |
| GET | `/admin/overview` | admin | get_current_admin |
| GET | `/admin/revenue` | admin | get_current_admin |
| GET | `/admin/subscriptions` | admin | get_current_admin |
| GET | `/admin/users` | admin | get_current_admin |
| GET | `/admin/webhooks` | admin | get_current_admin |
| POST | `/admin/webhooks/{webhook_event_id}/replay` | admin | get_current_admin |
| GET | `/admin/workspaces` | admin | get_current_admin |
| GET | `/admin/workspaces/{workspace_id}` | admin | get_current_admin |
| PATCH | `/admin/workspaces/{workspace_id}` | admin | get_current_admin |
| POST | `/admin/workspaces/{workspace_id}/erase` | admin | get_current_admin |
| POST | `/admin/workspaces/{workspace_id}/impersonate` | admin | get_current_admin |
| GET | `/admin/workspaces/{workspace_id}/repos` | admin | get_current_admin |
| GET | `/admin/workspaces/{workspace_id}/subscription` | admin | get_current_admin |
| POST | `/admin/auth/login` | admin_auth | public by design |
| POST | `/admin/auth/logout` | admin_auth | _no_admin |
| GET | `/admin/auth/me` | admin_auth | get_current_admin |
| POST | `/admin/auth/mfa/confirm` | admin_auth | get_current_admin |
| POST | `/admin/auth/mfa/disable` | admin_auth | get_current_admin |
| POST | `/admin/auth/mfa/setup` | admin_auth | get_current_admin |
| POST | `/admin/auth/refresh` | admin_auth | public by design |
| POST | `/admin/auth/session` | admin_auth | public by design |
| GET | `/ai-tool-costs` | ai_cost | get_current_user, get_internal_user |
| POST | `/ai-tool-costs` | ai_cost | get_current_user, get_internal_user |
| GET | `/ai-tool-costs/report` | ai_cost | get_current_user, get_internal_user |
| DELETE | `/ai-tool-costs/{subscription_id}` | ai_cost | get_current_user, get_internal_user |
| PATCH | `/ai-tool-costs/{subscription_id}` | ai_cost | get_current_user, get_internal_user |
| GET | `/allocation` | allocation | get_current_user, get_internal_user, get_workspace_for_user, require_active_access |
| GET | `/allocation/profile` | allocation | get_current_user, get_internal_user, require_active_access |
| POST | `/assurance/agent/check` | assurance | public by design |
| GET | `/assurance/agent/checks` | assurance | **NO AUTH DEPENDENCY: investigate** |
| GET | `/assurance/baselines/{baseline_id}` | assurance | get_current_user, get_internal_user, require_active_access |
| POST | `/assurance/baselines/{baseline_id}/confirm` | assurance | get_current_user, get_internal_user, require_active_access |
| DELETE | `/assurance/baselines/{baseline_id}/requirements/{key}` | assurance | get_current_user, get_internal_user, require_active_access |
| PATCH | `/assurance/baselines/{baseline_id}/requirements/{key}` | assurance | get_current_user, get_internal_user, require_active_access |
| GET | `/assurance/projects` | assurance | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| POST | `/assurance/projects` | assurance | get_current_user, get_internal_user, require_active_access |
| GET | `/assurance/projects/{project_id}` | assurance | get_current_user, get_internal_user, require_active_access |
| POST | `/assurance/projects/{project_id}/audit` | assurance | get_current_user, get_internal_user, require_active_access |
| GET | `/assurance/projects/{project_id}/baselines` | assurance | get_current_user, get_internal_user, require_active_access |
| POST | `/assurance/projects/{project_id}/baselines` | assurance | get_current_user, get_internal_user, require_active_access |
| POST | `/assurance/projects/{project_id}/extract` | assurance | get_current_user, get_internal_user, require_active_access |
| POST | `/assurance/projects/{project_id}/import-tickets` | assurance | get_current_user, get_internal_user, require_active_access |
| POST | `/assurance/projects/{project_id}/milestone-decision` | assurance | get_current_user, get_internal_user, require_active_access |
| GET | `/assurance/projects/{project_id}/regressions` | assurance | get_current_user, get_internal_user, require_active_access |
| POST | `/assurance/projects/{project_id}/report` | assurance | get_current_user, get_internal_user, require_active_access |
| GET | `/assurance/projects/{project_id}/reports` | assurance | get_current_user, get_internal_user, require_active_access |
| POST | `/assurance/projects/{project_id}/reports` | assurance | get_current_user, get_internal_user, require_active_access |
| POST | `/assurance/projects/{project_id}/requirements` | assurance | get_current_user, get_internal_user, require_active_access |
| GET | `/assurance/projects/{project_id}/runs` | assurance | get_current_user, get_internal_user, require_active_access |
| POST | `/assurance/projects/{project_id}/runtime-audit` | assurance | get_current_user, get_internal_user, require_active_access |
| POST | `/assurance/projects/{project_id}/verify` | assurance | get_current_user, get_internal_user, require_active_access |
| GET | `/assurance/repos/{repo_id}/pr-checks` | assurance | get_current_user, get_internal_user, require_active_access |
| DELETE | `/assurance/requirements/{requirement_id}` | assurance | get_current_user, get_internal_user, require_active_access |
| PATCH | `/assurance/requirements/{requirement_id}` | assurance | get_current_user, get_internal_user, require_active_access |
| GET | `/audit` | audit | get_current_user |
| GET | `/audit/export` | audit | get_current_user |
| POST | `/auth/accept-invite` | auth | public by design |
| GET | `/auth/github/callback` | auth | public by design |
| GET | `/auth/github/login` | auth | public by design |
| POST | `/auth/invite` | auth | get_current_user |
| POST | `/auth/login` | auth | public by design |
| POST | `/auth/logout` | auth | public by design |
| GET | `/auth/me` | auth | get_current_user |
| POST | `/auth/refresh` | auth | public by design |
| POST | `/auth/request-password-reset` | auth | public by design |
| POST | `/auth/reset-password` | auth | public by design |
| POST | `/auth/session` | auth | public by design |
| GET | `/auth/users` | auth | get_current_user |
| DELETE | `/auth/users/{user_id}` | auth | get_current_user |
| PATCH | `/auth/users/{user_id}/role` | auth | get_current_user |
| POST | `/billing/checkout` | billing | get_current_user |
| GET | `/billing/feature-flags` | billing | get_current_user, get_internal_user |
| POST | `/billing/portal` | billing | get_current_user |
| GET | `/billing/subscription` | billing | get_current_user, get_internal_user |
| POST | `/billing/webhook` | billing | public by design |
| POST | `/billing/webhook/paystack` | billing | public by design |
| GET | `/capitalization` | capitalization | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| GET | `/changelog` | changelog | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| POST | `/chat` | chat | get_current_user, get_internal_user, require_active_access |
| GET | `/chat/history` | chat | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| GET | `/portal/{token}` | client_portal | public by design |
| GET | `/portal/{token}/pdf` | client_portal | **NO AUTH DEPENDENCY: investigate** |
| GET | `/code-health` | code_health | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| GET | `/code-provenance` | code_provenance | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| POST | `/contact` | contact | public by design |
| GET | `/contributions` | contributions | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| GET | `/dashboard/overview` | dashboard | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| GET | `/dashboard/summary` | dashboard | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| GET | `/dora` | dora | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| GET | `/efficiency` | efficiency | get_current_user, get_internal_user, require_active_access |
| GET | `/flags` | flags | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| POST | `/flags/{flag_id}/resolve` | flags | get_current_user, get_internal_user, require_active_access |
| GET | `/forecast/{sprint_id}` | forecast | get_current_user, get_internal_user, require_active_access |
| GET | `/docs` | framework | framework (docs/openapi) |
| GET | `/docs/oauth2-redirect` | framework | framework (docs/openapi) |
| GET | `/openapi.json` | framework | framework (docs/openapi) |
| GET | `/redoc` | framework | framework (docs/openapi) |
| GET | `/github/install` | github_app | public by design |
| POST | `/github/webhook` | github_app | public by design |
| GET | `/goals` | goals | get_current_user, get_internal_user |
| POST | `/goals` | goals | get_current_user, get_internal_user |
| DELETE | `/goals/{goal_id}` | goals | get_current_user, get_internal_user |
| GET | `/integrations` | integrations | get_current_user, get_internal_user |
| POST | `/integrations/connect` | integrations | get_current_user, get_internal_user |
| POST | `/integrations/{integration_id}/disconnect` | integrations | get_current_user, get_internal_user |
| GET | `/health` | main | public by design |
| GET | `/health/ready` | main | public by design |
| GET | `/mcp-config` | mcp_config | get_current_user |
| POST | `/mcp-config/rotate-token` | mcp_config | get_current_user |
| GET | `/assurance/projects/{project_id}/milestones` | milestones | get_current_user, get_internal_user, require_active_access |
| POST | `/assurance/projects/{project_id}/milestones` | milestones | get_current_user, get_internal_user, require_active_access |
| GET | `/client/milestones` | milestones | get_current_user |
| GET | `/client/milestones/{milestone_id}` | milestones | get_current_user |
| GET | `/client/milestones/{milestone_id}/checks/{check_id}/pdf` | milestones | get_current_user |
| POST | `/client/milestones/{milestone_id}/comments` | milestones | get_current_user |
| POST | `/client/milestones/{milestone_id}/disputes` | milestones | get_current_user |
| GET | `/milestones/{milestone_id}` | milestones | get_current_user, get_internal_user, require_active_access |
| POST | `/milestones/{milestone_id}/clients` | milestones | get_current_user, get_internal_user, require_active_access |
| DELETE | `/milestones/{milestone_id}/clients/{access_id}` | milestones | get_current_user, get_internal_user, require_active_access |
| POST | `/milestones/{milestone_id}/comments` | milestones | get_current_user, get_internal_user, require_active_access |
| POST | `/milestones/{milestone_id}/decisions` | milestones | get_current_user, get_internal_user, require_active_access |
| POST | `/milestones/{milestone_id}/disputes` | milestones | get_current_user, get_internal_user, require_active_access |
| GET | `/milestones/{milestone_id}/export` | milestones | get_current_user, get_internal_user, require_active_access |
| POST | `/milestones/{milestone_id}/recheck` | milestones | get_current_user, get_internal_user, require_active_access |
| POST | `/milestones/{milestone_id}/submissions` | milestones | get_current_user, get_internal_user, require_active_access |
| * | `/mcp` | mount | public by design |
| GET | `/onboarding` | onboarding | get_current_user, get_internal_user, require_active_access |
| POST | `/onboarding/import` | onboarding | get_current_user, get_internal_user, require_active_access |
| PUT | `/onboarding/repos` | onboarding | get_current_user, get_internal_user, require_active_access |
| POST | `/onboarding/repos/{repo_id}/import` | onboarding | get_current_user, get_internal_user, require_active_access |
| PUT | `/onboarding/use-case` | onboarding | get_current_user, get_internal_user, require_active_access |
| POST | `/orphan-commits/{commit_id}/link` | orphans | get_current_user, get_internal_user, require_active_access |
| POST | `/repos/{repo_id}/detect-orphans` | orphans | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| GET | `/repos/{repo_id}/orphan-commits` | orphans | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| GET | `/pr-autoroute/pull-requests` | pr_autoroute | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| GET | `/pr-autoroute/{pull_request_id}/suggest` | pr_autoroute | get_current_user, get_internal_user, require_active_access |
| GET | `/pricing-plans` | pricing | public by design |
| PUT | `/pricing-plans/{tier}` | pricing | get_current_admin |
| GET | `/pulse-surveys` | pulse | get_current_user, get_internal_user |
| POST | `/pulse-surveys` | pulse | get_current_user, get_internal_user |
| POST | `/pulse-surveys/{survey_id}/respond` | pulse | get_current_user, get_internal_user |
| GET | `/reports` | reports | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| POST | `/reports/client-portal` | reports | get_current_user, get_internal_user, require_active_access |
| POST | `/reports/custom` | reports | get_current_user, get_internal_user, require_active_access |
| GET | `/reports/custom/sections` | reports | get_current_user, get_internal_user, require_active_access |
| GET | `/reports/custom/templates` | reports | get_current_user, get_internal_user, require_active_access |
| POST | `/reports/investor-update` | reports | get_current_user, get_internal_user, require_active_access |
| POST | `/reports/onboarding-doc` | reports | get_current_user, get_internal_user, require_active_access |
| POST | `/reports/sprint-rollup` | reports | get_current_user, get_internal_user, require_active_access |
| GET | `/reports/{report_id}` | reports | get_current_user, get_internal_user, require_active_access |
| GET | `/reports/{report_id}/export` | reports | get_current_user, get_internal_user, require_active_access |
| GET | `/reports/{report_id}/shares` | reports | get_current_user, get_internal_user, require_active_access |
| POST | `/reports/{report_id}/shares` | reports | get_current_user, get_internal_user, require_active_access |
| DELETE | `/reports/{report_id}/shares/{share_id}` | reports | get_current_user, get_internal_user, require_active_access |
| GET | `/repos` | repos | get_current_user, get_internal_user, require_active_access |
| GET | `/repos/{repo_id}` | repos | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| PATCH | `/repos/{repo_id}` | repos | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| POST | `/repos/{repo_id}/send-digest` | repos | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| GET | `/risk` | risk | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| GET | `/roi` | roi | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| GET | `/scim/v2/Users` | scim | _authenticate_scim |
| POST | `/scim/v2/Users` | scim | _authenticate_scim |
| DELETE | `/scim/v2/Users/{user_id}` | scim | _authenticate_scim |
| GET | `/scim/v2/Users/{user_id}` | scim | _authenticate_scim |
| PATCH | `/scim/v2/Users/{user_id}` | scim | _authenticate_scim |
| GET | `/services` | services | get_current_user, get_internal_user, require_active_access |
| POST | `/services` | services | get_current_user, get_internal_user, require_active_access |
| DELETE | `/services/{service_id}` | services | _service_for_user, get_current_user, get_internal_user, require_active_access |
| GET | `/settings` | settings | get_current_user, get_internal_user, get_workspace_for_user |
| PUT | `/settings` | settings | get_current_user, get_internal_user, get_workspace_for_user |
| DELETE | `/settings/workspace` | settings | **NO AUTH DEPENDENCY: investigate** |
| POST | `/settings/workspace/erase` | settings | get_current_user |
| POST | `/slack/events` | slack | public by design |
| GET | `/sprints` | sprints | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| POST | `/sprints` | sprints | get_current_user, get_internal_user, require_active_access |
| GET | `/sprints/{sprint_id}` | sprints | _sprint_for_user, get_current_user, get_internal_user, require_active_access |
| GET | `/sprints/{sprint_id}/accuracy` | sprints | _sprint_for_user, get_current_user, get_internal_user, require_active_access |
| GET | `/sprints/{sprint_id}/burndown` | sprints | _sprint_for_user, get_current_user, get_internal_user, require_active_access |
| GET | `/auth/sso/callback` | sso | public by design |
| GET | `/auth/sso/login` | sso | public by design |
| GET | `/sso-config` | sso_config | get_current_user, get_internal_user |
| PUT | `/sso-config` | sso_config | get_current_user, get_internal_user |
| POST | `/sso-config/rotate-scim-token` | sso_config | get_current_user, get_internal_user |
| GET | `/standup` | standup | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| POST | `/standup/generate` | standup | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| DELETE | `/standup/{standup_id}` | standup | _draft_for_user, get_current_user, get_internal_user, require_active_access |
| PATCH | `/standup/{standup_id}` | standup | _draft_for_user, get_current_user, get_internal_user, require_active_access |
| GET | `/teams` | teams | get_current_user, get_internal_user, require_active_access |
| POST | `/teams` | teams | get_current_user, get_internal_user, require_active_access |
| DELETE | `/teams/{team_id}` | teams | _team_for_user, get_current_user, get_internal_user, require_active_access |
| PATCH | `/teams/{team_id}` | teams | _team_for_user, get_current_user, get_internal_user, require_active_access |
| GET | `/tickets` | tickets | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| POST | `/tickets` | tickets | get_current_user, get_internal_user, require_active_access |
| POST | `/tickets/sync` | tickets | get_current_user, get_internal_user, require_active_access |
| GET | `/tickets/{ticket_id}` | tickets | _ticket_for_user, get_current_user, get_internal_user, require_active_access |
| PATCH | `/tickets/{ticket_id}` | tickets | _ticket_for_user, get_current_user, get_internal_user, require_active_access |
| POST | `/tickets/{ticket_id}/detect-drift` | tickets | _ticket_for_user, get_current_user, get_internal_user, require_active_access |
| GET | `/tickets/{ticket_id}/impact-map` | tickets | _ticket_for_user, get_current_user, get_internal_user, require_active_access |
| POST | `/tickets/{ticket_id}/reconcile` | tickets | _ticket_for_user, get_current_user, get_internal_user, require_active_access |
| GET | `/value-stream` | value_stream | get_current_user, get_internal_user, get_repo_for_user, require_active_access |
| GET | `/work-units` | work_units | get_current_user, get_internal_user, get_workspace_for_user, require_active_access |
| GET | `/working-agreements` | working_agreements | get_current_user, get_internal_user |
| PUT | `/working-agreements/{title}` | working_agreements | get_current_user, get_internal_user |

## Worker jobs

- `ingest_push`
- `sync_installation_repos`
- `backfill_repo_history`
- `ingest_pull_request`
- `ingest_pull_request_review`
- `ingest_deployment_status`
- `apply_pr_policy`
- `analyze_commit`
- `analyze_pull_request_snapshot`
- `classify_code_provenance`
- `compute_confidence`
- `reconcile_ticket`
- `generate_standup`
- `detect_ticket_drift`
- `detect_orphan_commits`
- `detect_activity_anomalies`
- `detect_blockers`
- `check_goal_breaches`
- `generate_sprint_rollup`
- `generate_investor_update`
- `generate_client_portal_report`
- `generate_onboarding_doc`
- `generate_custom_report`
- `send_daily_digest`
- `run_retention_cleanup`
- `sync_jira_tickets`
- `sync_linear_tickets`
- `reverify_repo_assurance_projects`
- cron `cron:run_daily_maintenance`
- cron `cron:collect_system_metrics`
- cron `cron:sweep_pending_outbox`

## Database tables

| Table | Columns | Has workspace_id |
|---|---|---|
| `admin_accounts` | 13 | no |
| `ai_tool_subscriptions` | 12 | yes |
| `assurance_alerts` | 9 | no |
| `assurance_audit_runs` | 19 | yes |
| `assurance_findings` | 13 | yes |
| `assurance_projects` | 20 | yes |
| `assurance_snapshots` | 16 | yes |
| `audit_log_entries` | 11 | yes |
| `chat_queries` | 8 | yes |
| `client_portal_links` | 10 | yes |
| `code_line_fingerprints` | 6 | yes |
| `commits` | 19 | yes |
| `confidence_scores` | 7 | yes |
| `contact_messages` | 8 | no |
| `deployments` | 10 | yes |
| `error_events` | 8 | yes |
| `evidence_items` | 12 | yes |
| `feature_flags` | 8 | no |
| `finding_history` | 14 | no |
| `integrations` | 8 | yes |
| `milestone_checks` | 8 | no |
| `milestone_client_access` | 7 | no |
| `milestone_events` | 12 | no |
| `milestone_submissions` | 7 | no |
| `milestones` | 11 | yes |
| `outbox_events` | 8 | no |
| `pr_check_runs` | 16 | yes |
| `pricing_plans` | 11 | no |
| `project_requirements` | 16 | yes |
| `pull_request_reviews` | 8 | yes |
| `pull_request_snapshots` | 12 | yes |
| `pull_requests` | 21 | yes |
| `pulse_survey_responses` | 7 | yes |
| `pulse_surveys` | 6 | yes |
| `reconciliation_flags` | 11 | yes |
| `refresh_tokens` | 10 | no |
| `report_documents` | 17 | yes |
| `repos` | 15 | yes |
| `requirement_baselines` | 15 | yes |
| `requirement_verifications` | 12 | yes |
| `services` | 4 | yes |
| `sprints` | 8 | yes |
| `standup_updates` | 9 | yes |
| `subscriptions` | 15 | yes |
| `system_metrics` | 5 | yes |
| `team_goals` | 12 | yes |
| `teams` | 5 | yes |
| `ticket_status_changes` | 6 | yes |
| `tickets` | 11 | yes |
| `usage_ledger` | 9 | yes |
| `users` | 15 | yes |
| `webhook_events` | 10 | no |
| `working_agreements` | 8 | yes |
| `workspace_sso_configs` | 9 | yes |
| `workspaces` | 19 | no |

## Settings (environment variables)

- `ENV`
- `API_BASE_URL`
- `WEB_BASE_URL`
- `ADMIN_BASE_URL`
- `MARKETING_BASE_URL`
- `DATABASE_URL`
- `VECTOR_DB_URL`
- `REDIS_URL`
- `GITHUB_APP_ID`
- `GITHUB_APP_SLUG`
- `GITHUB_APP_PRIVATE_KEY`
- `GITHUB_WEBHOOK_SECRET`
- `GITHUB_CLIENT_ID`
- `GITHUB_CLIENT_SECRET`
- `LLM_PROVIDER`
- `ANTHROPIC_API_KEY`
- `ANTHROPIC_MODEL`
- `ANTHROPIC_BASE_URL`
- `ON_PREM_LLM_BASE_URL`
- `ON_PREM_LLM_MODEL`
- `ON_PREM_LLM_API_KEY`
- `EMBEDDING_API_KEY`
- `EMBEDDING_BASE_URL`
- `EMBEDDING_MODEL`
- `SLACK_BOT_TOKEN`
- `SLACK_SIGNING_SECRET`
- `RESEND_API_KEY`
- `CONTACT_NOTIFY_EMAIL`
- `OPERATOR_ALERT_EMAIL`
- `TRIAL_DAYS`
- `BILLING_GRACE_DAYS`
- `BACKFILL_DAYS`
- `BACKFILL_MAX_COMMITS`
- `TRIAL_MAX_REPOS`
- `OPERATOR_MFA_REQUIRED`
- `JIRA_API_TOKEN`
- `JIRA_BASE_URL`
- `LINEAR_API_KEY`
- `OBJECT_STORAGE_BUCKET`
- `AWS_REGION`
- `AWS_ACCESS_KEY_ID`
- `AWS_SECRET_ACCESS_KEY`
- `SESSION_SECRET`
- `ENCRYPTION_KEY`
- `JWT_SECRET`
- `JWT_ISSUER`
- `JWT_ACCESS_TTL_MINUTES`
- `JWT_REFRESH_TTL_DAYS`
- `FRONTEND_AUTH_CALLBACK_PATH`
- `OIDC_ISSUER`
- `OIDC_CLIENT_ID`
- `OIDC_CLIENT_SECRET`
- `OIDC_REDIRECT_URL`
- `SENTRY_DSN`
- `SENTRY_TRACES_SAMPLE_RATE`
- `STRIPE_SECRET_KEY`
- `STRIPE_PUBLISHABLE_KEY`
- `STRIPE_WEBHOOK_SECRET`
- `STRIPE_PRICE_ID_TEAM`
- `STRIPE_PRICE_ID_GROWTH`
- `STRIPE_PRICE_ID_AGENCY`
- `PAYSTACK_SECRET_KEY`
- `PAYSTACK_PUBLIC_KEY`
