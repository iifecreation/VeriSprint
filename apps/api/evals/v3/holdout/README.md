# Engine v3 blind holdout (protocol `v3-holdout-1`)

This directory holds the **only** evaluation that can gate engine v3 for enforcement. It is
empty on purpose: no case here may be written, seen or labelled by anyone who worked on the
engine, and the engine's developers (human or AI) must not read the cases or labels before the
evaluated engine commit is frozen.

## Why a new set

The original 100 cases (`evals/independent/`) are synthetic fragments of 2–3 lines whose wiring
and test behaviour are stated in comments, and whose labels are AI drafts. The v3 dev corpus
(`evals/v3/dev/`) was written by the engine's designer. Neither is independent. See
`docs/transformation/engine-v2-root-cause.md` and ADR-0008.

## Requirements

1. **Repository separation.** At least 5 real repositories (licence permitting), at least 3
   languages, none used in `evals/v3/dev/`, the legacy cases, or engine development. A case's whole
   repository at the evaluated commit is the input; no hand-written fragments.
2. **Size.** At least 150 cases, at least 40 labelled `verified`, and at least 80 that are critical
   (auth, access control, money, secrets, personal data) **and not** `verified`. With 0 false approvals
   in n such cases the 95% Wilson upper bound is 3.84/(n+3.84): 73 is the least that can reach 5%, and
   80 leaves margin for disputed or dropped cases. A suggested split is ~90 critical negatives,
   ~20 non-critical negatives and ~40 genuinely working features, spread over every verdict type and
   over auth, permissions, billing, storage, frontend-to-backend, jobs and configuration.
3. **Inputs only.** `cases.json` holds, per case: requirement title/description/acceptance
   criteria, repository + base/head commits, executed test results produced by actually running the
   project's test suite at head, and any authorised runtime observations. No labels, rationale,
   expected verdicts or reviewer notes.
   **Building `cases.json`:** use `python scripts/build_holdout_cases.py SPEC.json --manifest-draft draft.json`.
   The spec names local clones, base/head commits, the requirement as written, and optionally a JUnit report.
   You produce that report by running the suite at `head` through the runtime runner or CI; the builder
   itself never runs repository code. The builder then reads:
   - `git diff`;
   - the whole tree at `head`, through production's tarball reader, so completeness rules match production;
   - commit messages, as untrusted claims;
   - the test report, with the runner's JUnit parser.

   It refuses a spec with any answer-like field (verdict, label, expected, notes, rationale, critical, …) and any
   repository already used in `evals/v3/dev/`. The manifest draft leaves the licence and never-used-in-development
   attestations for the curator to confirm. Output is deterministic: the same spec gives the same `cases_sha256`.
4. **Two independent human reviewers.** Each labels every case alone in `labels/reviewer_a.csv` and
   `labels/reviewer_b.csv` (`case_id,verdict,critical,notes`) following
   `evals/independent/LABELLING_GUIDE.md`, with access to the full repository and the ability to
   run it. Disagreements are adjudicated into `labels/resolved.csv` by a third person; inter-rater
   agreement (Cohen's kappa) is reported.

   Tooling in `scripts/v3_release_gate.py`:
   - **`packets`** writes `labels/packets/reviewer_{a,b}.md` plus a CSV template for each reviewer. The packets
     hold the requirement, repository and commits only, never the diff text, claims or engine output. Each
     reviewer gets a different, reproducible case order.
   - **`check-labels`** lists every problem in the label files: repeated or unknown case IDs, invalid verdicts,
     `critical` values other than y/n, and cases a reviewer left out. It also reports kappa for verdicts and,
     separately, for the critical flag.
   - **`adjudication-sheet`** writes `labels/adjudication.csv`, listing only the disagreements with both
     reviewers' notes, for the third person. A disagreement on the critical flag alone counts as a disagreement.
   - **`seal`** refuses until `check-labels` passes, meaning both reviewers labelled every case and every
     disagreement is resolved.
   - **`score`** fails the `every_case_labelled` gate if any case in `cases.json` has no final label, so a hard
     case cannot drop out of the scored set by going unlabelled.
5. **Freeze, then seal, then score.** Order is fixed:
   1. freeze the engine commit (`engine_commit_frozen` in `manifest.json`);
   2. run predictions: `python scripts/v3_release_gate.py predict` (writes `predictions.json`,
      reading `cases.json` only);
   3. seal labels: `python scripts/v3_release_gate.py seal` (records sha256 of the label files);
   4. score: `python scripts/v3_release_gate.py score` (after step 5).
   5. citation audit: `python scripts/v3_release_gate.py audit-sheet` lists, for every criterion the
      engine called satisfied in a case it verified, the cited lines (without the engine's own relevance
      labels). A reviewer answers `yes`/`no` per criterion ("taken together, do these lines show the
      criterion implemented?") and per line, saves `labels/citation_audit.csv`, then
      `python scripts/v3_release_gate.py seal-audit`. This comes after step 3 because it shows engine
      output; the verdict labels are already sealed by then.
   Any change to the engine after step 1 invalidates the run; a new holdout is needed for the next
   candidate (the old one becomes a development set).
6. **Independence controls, enforced by the tooling (ADR-0012).**
   - **Freeze.** `predict` refuses unless `engine_commit_frozen` is set and equals `HEAD`, and no engine file has
     uncommitted changes. Engine files are `app/`, `scripts/v3_release_gate.py`, `scripts/benchmark_v3.py` and
     `pyproject.toml`; untracked files count. `score` refuses predictions when no engine was ever frozen.
   - **Run log.** Every `predict` run is appended to `prediction_runs.jsonl`, with the engine commit and the
     engine's code digest. `single_engine_commit` fails if the holdout was ever predicted by a different engine:
     predicting, changing the engine and predicting again is tuning against the holdout.
   - **People.** `manifest.json` names `reviewers.reviewer_a`, `reviewer_b` and `adjudicator` by stable
     pseudonymous ids (not emails), three different people. Each attests `labelled_without_ai_assistance` and
     `not_an_engine_developer`. `seal` refuses without these, and `score` validates the whole manifest against
     `manifest.schema.json`.
   - **Independent notes.** `check-labels` treats identical substantive notes (40+ characters) from both reviewers
     on one case as a problem. That case must be relabelled independently.
   - **Contamination guard.** `tests/test_holdout_contamination.py` fails if any code, script or test outside the
     holdout tooling names the holdout's path.

## Release gates (all must pass)

| gate | threshold |
|---|---|
| critical false approvals (labelled critical, not `verified`, predicted `verified`) | **0**, with 95% Wilson upper bound ≤ 5% (needs ≥ 73 critical negatives; 80 required) |
| all false approvals | ≤ 2% (95% upper bound ≤ 5%) |
| `verified` precision | ≥ 0.95 |
| `verified` recall | ≥ 0.80 (an engine that never verifies must not pass) |
| independently re-validated citation rate | ≥ 0.99 |
| satisfied criteria with a valid supporting citation | 100% |
| criteria behind a `verified` whose cited lines a reviewer judged to show the criterion (citation audit) | ≥ 0.95, every one audited |
| stage-failure fault injection | 0 verified |
| two-reviewer coverage | 100% of cases in `cases.json` (`every_case_labelled`); disputed cases resolved |
| kappa between reviewers | ≥ 0.6 (else the labelling guide is revised and labelling repeated) |
| manifest valid (schema, attestations, three different people) | yes |
| single engine commit across every `predict` run | yes |
| repositories in the scored set | ≥ 5 |
| languages in the scored set | ≥ 3 |
| largest repository's share of scored cases | ≤ 40% (cases from one repository are not independent of each other) |

`score` also prints, outside the gates, the evidence level behind every predicted `verified` (runtime,
executed test, test, static) and each repository's cases, false approvals and correct `verified`s.

Passing the gates permits a reviewed code change that allows `VERIFICATION_ENFORCEMENT` to take a
value other than `advisory`. Until then every engine — v1, v2 and v3 — is advisory.
