# Engine v3 pilot runbook

Status (2026-12-18): **not started, and not ready to start.** Nobody is enrolled. Design and limits: ADR-0015.

The pilot runs engine v3 on the verdicts of a few named workspaces and records what it would have said. Customers never see
those results. It is exploratory: it cannot replace the blind evaluation or justify enforcement.

## 1. Before starting

| Needed | Who |
|---|---|
| The code committed, reviewed and running on staging | Engineering |
| The open integration faults fixed: GitHub App permission and event subscriptions, sender domain in Resend | Owner |
| `VERIFICATION_SEAL_KEY` (32 bytes or more), `OPERATOR_ALERT_EMAIL` and `SENTRY_DSN` set | Owner |
| A backup of the pilot's database restored and compared (`backup-restore.md`) | Operations |
| Switching off rehearsed on staging | Operations |
| One to three workspaces that agreed, in writing, to VeriSprint reading the whole repository for this trial | Owner |
| A named person who looks at the report every working day and can switch the pilot off | Owner |
| The stop rules below agreed or changed, before any result is seen | Owner |

Copy `../pilot/plan.template.json` to a place outside the repository and record the confirmations there. Then check the
integrations and readiness in the pilot's environment:

```bash
PYTHONPATH=$PWD python scripts/integration_live_check.py --json /secure/live.json
```

```bash
PYTHONPATH=$PWD python scripts/pilot_preflight.py --plan /secure/plan.json --integrations /secure/live.json
```

Start only if it prints `READY FOR THE OWNER TO START`, and the owner says so.

## 2. Start

Set the participants' ids first, with the switch still off, and run the readiness check. Then set
`VERIFICATION_V3_SHADOW=true` and restart the API and workers. Leave `VERIFICATION_ENGINE_VERSION` at `v1` or `v2`.

## 3. Every working day

```bash
PYTHONPATH=$PWD python scripts/pilot_report.py --since <start date>
```

Open the cases listed under `to_read` and have a person review the primary verdicts in the review queue: without reviews,
the report can only say `insufficient_data`.

## 4. Stop

Stop at once when the report says `stop` (exit code 2), a participant withdraws, or the named person is away.

| Proposed stop rule | Limit |
|---|---|
| v3 would have approved something a human rejected | more than 0 |
| A stored verdict fails its integrity seal | any |
| A pilot workspace was shown a v3 verdict | any |
| A shadow run was charged for AI | any |
| Engine crashes (from 50 runs) | over 2% |
| Verdicts that never got a result (from 50 verdicts, queue empty) | over 5% |
| Slowest 5% of runs (from 50 runs) | over 120 seconds |

To stop: set `VERIFICATION_V3_SHADOW=false` and restart the API and workers. Queued jobs do nothing from then on. To remove
one participant, take their id off the list and restart. Then check that a new verification adds no shadow result.

## 5. End

`review` means at least 100 human-reviewed verdicts and no stop rule met: it is time to read the results, not an approval.
The release gate (`scripts/v3_release_gate.py`) and its independent blind evaluation still decide everything after that.
