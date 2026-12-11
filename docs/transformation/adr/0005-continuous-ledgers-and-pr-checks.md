# ADR-0005: Finding lifecycle, alert and usage ledgers, PR checks

Status: accepted (Phase 5, 2026-12-11)

## Context

Continuous assurance re-ran checks on every push but kept no memory between
runs: a finding that disappeared and came back looked new, the same alert
could go out on every push, a redelivered webhook or restarted job could run
and charge twice, and a PR verdict stayed "passed" after new commits landed.
Spec items A10, A11 and A20.

## Decision

Four tables (migration `a1c5e9f3b7d2`), all workspace-scoped and cleaned with
the workspace:

- `finding_history`: one row per project and finding fingerprint (sha256 of
  severity, category, file, title). States open/resolved, with first/last seen,
  resolved time, `reopened_count`, latest evidence and revision.
  `app/continuous.reconcile_findings` runs after every full scan (push
  re-verify, static audit, runtime probe) under a row lock.
- `assurance_alerts`: unique `dedupe_key`. Keys are per finding *episode*
  (`…:finding:{fp}:{reopened_count}`), per requirement regression per revision,
  per readiness drop per revision. Insert-on-conflict-do-nothing returns only
  new alerts, so redelivery and reruns never re-send. The first run of a
  project is a baseline: alerts are recorded but not sent. Alerts are sent only
  after the run commits.
- `usage_ledger`: unique idempotency key per billable unit
  (`push_reverify:{project}:{revision}`, `pr_check:{repo}:{pr}:{head}:{input_hash}`).
  A duplicate claim skips the work; cost is written to the claimed row.
- `pr_check_runs`: a check result for one PR head SHA, with input hash, status
  current/stale, `superseded_by_sha` and reason, and `publish_status`.
  A `pull_request` opened/synchronize webhook or a check at a newer head marks
  earlier runs stale.

## Not done, on purpose

- No GitHub Checks API write. `publish_status` is always `not_published` with
  a reason until it is tested against a real GitHub App installation.
- No sandboxed test execution for PRs (ADR-0003, blocked on staging).
- PR checks are advisory: nothing blocks a merge until the engine benchmark is
  labelled and approved.
- Customer refresh tokens may be presented once more within 20 seconds of
  rotation while their replacement is unused (the replacement is then revoked).
  Found by the browser suite: a reload mid-refresh dropped the new cookie and
  replay detection signed the user out. Any other replay still revokes the
  family; operator tokens stay strict.
