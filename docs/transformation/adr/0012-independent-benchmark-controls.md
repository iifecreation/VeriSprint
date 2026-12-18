# ADR-0012: Independent benchmark — enforce independence in code, not only in the protocol

- **Status:** Accepted (tooling implemented; no cases or labels exist)
- **Date:** 2026-12-17
- **Related:** ADR-0008 (release gates), `apps/api/evals/v3/holdout/README.md` (protocol `v3-holdout-1`),
  ADR-0011 (engine code digest, verdict input manifests)

## Context

Enforcement may only be considered after the engine passes a blind, repository-separated benchmark labelled by two
independent humans. No AI may write the labels, and nobody may tune the engine against it. The tooling for that
benchmark already existed:
- a case builder that refuses answer-like fields and development repositories;
- reviewer packets without engine input;
- label checks, Cohen's kappa and adjudication;
- predictions before label sealing;
- a citation audit after sealing;
- scoring with Wilson bounds;
- an end-to-end rehearsal.

Comparing the protocol text with the code showed that several of its rules were **written but not enforced**:

| Protocol rule | What the code did |
|---|---|
| Freeze the engine commit before predicting | Optional. `score` checked it only "if set"; `predict` recorded `HEAD` even with uncommitted engine changes, so predictions could come from code that is no commit at all. |
| Any engine change after the freeze invalidates the run | Not detectable. Each `predict` overwrote the last, so predict → change → predict left no trace. |
| ≥ 5 repositories, ≥ 3 languages | Only in a JSON schema that nothing validated. A single-repository set could be scored. |
| Two independent human reviewers, no AI labels | No record of who labelled, or of their independence. |
| Developers must not read the holdout | Enforced only by convention. |

An empty holdout also reported "labels ready to seal" from `check-labels`, because 0 of 0 cases looked complete.

## Decision

`scripts/v3_release_gate.py` now enforces these rules:

1. **Freeze on a clean tree.** `predict` refuses without `engine_commit_frozen`, when `HEAD` differs from it, or when
   any engine file has uncommitted changes. Engine files are `app/`, the gate and benchmark scripts and
   `pyproject.toml`; untracked files count. Predictions record the engine code digest (ADR-0011) and, per case, the
   status, evidence level and a hash of the verdict's input manifest. `score` refuses if no engine was frozen.
2. **Prediction run log.** Each `predict` appends `{engine_commit, engine_code_digest, predictions_sha256}` to
   `prediction_runs.jsonl`. The gate `single_engine_commit` passes only if every run used the frozen commit and the
   same code digest. Re-running the same frozen engine is harmless (it is deterministic); a run from any other engine
   fails the holdout.
3. **People and attestations.** The manifest must name `reviewer_a`, `reviewer_b` and `adjudicator`:
   - each by a stable pseudonymous id, never an email;
   - three different people;
   - each attesting `labelled_without_ai_assistance` and `not_an_engine_developer`.

   `seal` refuses without this. The builder's manifest draft leaves these fields as `TO FILL` / `TO CONFIRM`.
   **Limit:** an attestation is a person's statement, not proof. The tooling makes the claim explicit, attributable
   and required; it cannot detect a reviewer who lies.
4. **Independent notes.** Identical substantive notes (≥ 40 characters, ignoring case and spacing) from both
   reviewers on one case are a label problem, which blocks sealing. Copied or co-generated labels typically show
   this; independent reviewers do not write the same sentence. Short notes are ignored.
5. **Manifest validation.** `score` validates the manifest against `manifest.schema.json` (gate `manifest_valid`).
   The schema now requires `engine_commit_frozen` (a 40-hex commit) and `reviewers`.
6. **Repository separation on the scored set.** The gates are `repositories_scored` ≥ 5, `languages_scored` ≥ 3,
   and `max_repository_share` ≤ 0.40. Wilson bounds treat cases as independent; cases from one repository share
   authors, conventions and failure modes, so a set dominated by one repository measures that repository. The 40%
   cap is new: the protocol had a repository count but no concentration limit.
7. **Breakdowns.** These are reported, not gated: the evidence level behind each predicted `verified`, and each
   repository's cases, false approvals and correct `verified`s.
8. **Contamination guard.** `tests/test_holdout_contamination.py` parses every Python file under `app/`,
   `scripts/`, `tests/` and `evals/`. It fails if any file outside the holdout tooling contains a string that
   locates the holdout (a bare `holdout` path segment or a `…/holdout/…` path); prose and docstrings are ignored.
   The development benchmark already refuses `--corpus holdout`.
9. An empty or missing `cases.json` is a label problem.

## What this phase did not do, and why

- **No cases were built and no labels were written.** The benchmark needs ≥ 5 licensed repositories never used in
  development, a curator, two reviewers and an adjudicator, all human and none of them me. Writing cases or labels
  myself would make the benchmark dependent on the engine's developer, which is exactly what it exists to exclude.
- **No engine change was made in this phase**, and no threshold was relaxed. Development and legacy benchmark verdicts
  are unchanged.

## Evidence

- Holdout tests: 23 pass. They cover the rehearsal, labels, builder and contamination guard, including:
  - every freeze refusal (no freeze, wrong `HEAD`, dirty tree);
  - dirty-tree detection in a scratch git repository (modified and untracked engine files; non-engine files ignored);
  - a second engine in the run log failing `single_engine_commit`;
  - missing, false and duplicated attestations;
  - identical notes;
  - a complete manifest validating and each missing field being named;
  - the separation gates passing at 5 even repositories and failing at 63% concentration or 1 language;
  - an empty holdout never being ready.
- Dry run on the real, empty holdout: `predict` refuses (no cases), `check-labels` says not ready, `seal` refuses
  (no predictions), `score` refuses (not sealed). The freeze refusal also fired for real during development, because
  this worktree has uncommitted engine changes.
- Full suite 725 passed; mypy and the CI ruff gates are clean; dev/legacy verdicts unchanged; fault injection 0
  verified.

## Rollback

Revert `scripts/v3_release_gate.py`, `manifest.schema.json`, the builder draft fields and the tests. Doing so removes
the enforcement and leaves the protocol as prose. Nothing in the application depends on these files.
