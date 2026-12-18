# ADR-0015: Engine v3 pilot (prepared, not started)

- **Status:** Prepared. The pilot is off and nobody is enrolled. Starting it is the owner's decision.
- **Date:** 2026-12-18
- **Related:** ADR-0008 (engine v3), ADR-0011 (stored verdicts), ADR-0013 (verdict contract), `runbooks/pilot.md`

The detailed wording of Phase 10 was not available, only its one-line summary: prepare a pilot, do not activate. It was
read as: make a small, reversible trial of engine v3 possible, define when it must stop, and check what is still missing.

## What was wrong

Shadow mode existed, but could not be used for a pilot:

- **It was all or nothing.** One switch ran v3 for every workspace. There was no way to name participants.
- **It ran inside the customer's request**, so it made their verification slower, used their monthly AI budget, and shared
  their database transaction.
- **A crash left no trace.** The run was logged and no row was stored, so failure rates could not be counted.
- Nothing defined when to stop, and nothing checked whether the environment was ready.

## Decision

1. **Two settings are needed.** `VERIFICATION_V3_SHADOW=true` and the workspace's id in
   `VERIFICATION_V3_PILOT_WORKSPACES`. An empty list means nobody. There is no wildcard, and a mistyped id stops startup.
2. **Shadow runs are a separate background job** (`app/verification/pilot.py`). It is queued in the same transaction as the
   customer's verdicts and runs after they are committed. One job runs at a time per worker process.
3. **No AI calls in the pilot**, whatever the other settings say.
4. **Switching off is enough to stop.** The job checks the settings again when it starts, so queued work is dropped.
5. **Crashes are stored** as sealed `blocked` results. Each verdict gets at most one shadow result, even if a job repeats.
6. **The report cannot approve anything** (`scripts/pilot_report.py`). Its outcomes are `stop`, `insufficient_data` and
   `review`. A human's decision in the review queue counts as ground truth; disagreement with the primary engine does not.
7. **The readiness check is read-only** (`scripts/pilot_preflight.py`). What it cannot establish is `unconfirmed`, never a pass.

## Evidence

- 20 pilot tests. Removing each of eight safeguards in turn made a test fail (the repeat-job test had to be strengthened
  first, because it passed without the row lock).
- Local rehearsal (`pilot/rehearsal-local.json`): real Postgres, Redis and worker; GitHub stubbed; one synthetic workspace.
  Five of five results recorded. After switching off, five queued verdicts were dropped, nothing new was queued, and no
  customer verdict changed.
- Readiness check on the development machine with a blank plan: **NOT READY** (8 pass, 5 fail, 11 unconfirmed).

None of this shows how v3 performs on a real repository, or that the pilot works on staging or production.

## Limits

- Human reviewers see the primary verdict first, so their labels may lean towards it. The blind holdout is still required.
- No false approvals in a small sample proves little. The report gives the 95% upper bound: 0 in 10 still allows 26%;
  about 300 reviewed v3 approvals without an error are needed to get below 1%.
- `lost` in the report includes jobs still waiting, so read it when the queue is empty.
- The lock is per worker process: several workers can each run one shadow job.
- Each job makes extra GitHub requests (one comparison and one repository download) on the participant's installation.
- The stop limits are proposals. The owner has to agree them before the start.
- The plan's confirmations are only checked for being filled in, not for being true.

## Rollback

Set `VERIFICATION_V3_SHADOW=false` and restart the API and workers; settings are read at startup. Customer verdicts need no
change. There is no migration to undo. Stored shadow results stay, and are removed when the workspace's data is erased.
