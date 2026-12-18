# ADR-0013: One versioned verdict contract, and read-only live checks of the integrations

- **Status:** Accepted (contract implemented; live checks found three configuration faults that are still open)
- **Date:** 2026-12-18
- **Related:** ADR-0002 (statuses), ADR-0008 (evidence levels, advisory), ADR-0011 (stored verdicts)

The brief's detailed Phase 8 wording could not be recovered. This ADR follows its recorded summary: one versioned
contract, live tests of Resend and the GitHub App when available, Stripe disabled.

## Context

The same stored verdicts gave different answers depending on where they were read:

| Question | Surfaces disagreed |
|---|---|
| What is coverage? | Project page, report and push alerts: (verified + half of partial) / total. Delivery overview: verified / total. Report and web text say "requirements verified". |
| Does this need a human? | API: only v3 verdicts, plus `blocked`. Review queue: any engine, but not `blocked`. MCP: ignored the engine's flag, so an agent could be told no approval was needed. |
| Which verdict is the latest? | The overview joined on the newest timestamp, so two verdicts in one transaction were both counted. |
| Which version is this? | Webhook and MCP payloads carried no version. |

## Decision

`app/verification/contract.py` (`CONTRACT_VERSION = "1.0.0"`) is the only place that defines labels, the basis of a
`verified`, review needs, the latest verdict and coverage. The API, delivery overview, report snapshots, review queue,
MCP tools, push snapshots and webhook alerts use it.

- **Coverage is verified / total.** Partial is reported separately. **Displayed coverage falls for any project with
  partial requirements**, although no verdict changed.
- **Review** is needed when any engine asked for it or v3 abstained. A manual verdict is already a human decision. MCP
  may be stricter than the contract, never less strict.
- **Latest** breaks a timestamp tie in favour of the human verdict.
- **Compatibility.** Existing fields keep their raw values (for example `pending`). The contract's view is added beside
  them, with `contract_version` and `enforcement: advisory`. Report `schema_version` is now 2; stored reports are
  immutable and keep version 1 and their old percentage.
- **History.** Regression diffs recompute both sides from stored statuses, so the new definition does not raise a false
  coverage drop.

## Live checks

`scripts/integration_live_check.py` makes only GET requests. It sends nothing, creates nothing, mints no installation
token, never contacts Stripe and prints no secrets. Run on 2026-12-18 with the development credentials
(`benchmark/integration-live-phase8.json`):

| Check | Result |
|---|---|
| GitHub App id, key and slug | pass |
| Recent webhook deliveries | pass: 50 of 50 answered 200 |
| GitHub permissions | **fail**: pull requests is read-only; `workers/pr_policy.py` adds labels and requests reviewers |
| GitHub events | **fail**: not subscribed to `pull_request_review` or `deployment_status`, so their handlers never run |
| Resend key | pass |
| Resend sender domain | **fail**: `EMAIL_FROM` uses a domain that is not registered in the account (one other domain is verified) |
| Stripe | on hold: no key configured, not contacted |
| Reading a repository, delivering an email | **not tested** |

These are faults in external configuration, so no code change fixes them and none was made. They describe the development
credentials; production was not checked.

## Evidence

- `tests/test_verdict_contract.py` reads one project through the API, overview, report, review queue and MCP and requires
  the same coverage and the same review list. It covers v2 and v3 flags, an abstention, unchecked and outdated
  requirements, a timestamp tie and a retired requirement.
- `tests/test_integration_live_check.py` covers the checker without network access.
- Full suite: 734 passed. Development and legacy benchmark verdicts and evidence levels: unchanged.

## Limits

- Slack and webhook alert payloads use the contract but have no cross-surface test and were not sent live.
- VeriSprint does not publish GitHub check runs; `PrCheckRun` stays `not_published`.

## Rollback

Revert `contract.py` and its call sites together. There is no migration. Reports created meanwhile keep schema version 2.
