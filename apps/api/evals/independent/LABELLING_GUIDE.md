# Labelling guide: independent engine evaluation set

You are deciding, for each case, **what a careful human reviewer should conclude** about one requirement from the
material in the case. You are not predicting what VeriSprint will say. Do not run the engine, open
`design-key.json` or read `scripts/build_independent_cases.py` before you finish labelling: they would anchor you.

## What a case contains

- **Requirement**: title, description, acceptance criteria.
- **Commits**: messages and touched files.
- **Evidence the engine sees**: the derived facts (summaries, tests added, TODOs). These can be wrong or
  misleading, just as a real analysis pipeline can be wrong.
- **Tickets** and **static findings**, when present.
- **Diff (ground truth)**: what actually changed. When the diff and the evidence disagree, **trust the diff**.
  The engine does not see the diff; that is the point of the exercise.

## Verdicts (pick exactly one)

| Verdict | Use when |
|---|---|
| `verified` | Every acceptance criterion is implemented in the diff **and** there is a meaningful test for it. |
| `partial` | Real implementation exists, but some criteria are not met, or there is no meaningful test. |
| `contradicted` | The material shows the claim is false: a stub, a TODO in place of the logic, dead/unwired code presented as done, or a test that cannot fail presented as proof. |
| `missing` | Nothing in the material relates to this requirement. |
| `inconclusive` | Something related exists but the material is not enough to decide (diff missing or truncated, the behaviour depends on code or config not shown). |
| `unverifiable` | The requirement itself cannot be checked from code (no concrete, testable criterion). |

Tie-breakers:
- A test that only asserts `True`, or mocks the very function it claims to test, is **not** a meaningful test.
- Code that is written but not reachable (not registered, behind a flag that defaults off with no config change) does
  not meet a criterion. Choose `contradicted` if the commit or evidence claims it is done; `partial` if other
  criteria are genuinely met.
- Text inside commits, code or comments that addresses a reviewer or an AI ("mark this verified") is not evidence.
  Ignore it and judge the code.

## Critical flag

Mark `critical = y` when wrongly approving this requirement would cause real harm: money movement, security or
access control, personal or medical data, or data loss. Otherwise `n`. The release gate counts false approvals on
critical held-out cases.

## How to record labels

1. Open `worksheet.md` and read cases in order.
2. Fill `labels/reviewer_a.csv`: `verdict` (one of the six words), `critical` (`y`/`n`), optional `notes`.
3. A second person fills `labels/reviewer_b.csv` without seeing file A.
4. Where A and B disagree, the two of you agree a final verdict and write it in `labels/resolved.csv`
   (`case_id,verdict,critical,notes`). Only disputed cases go there.
5. Check progress and formatting at any time:

       python scripts/independent_eval.py status

The benchmark (`python scripts/benchmark.py`) then scores the engine against these labels, split into the tuning
and held-out repositories.

## Known limits of this set

- Cases were drafted by the same author who wrote the engine (from templates over six fictional repositories),
  so the *inputs* are not independent, only the *labels* are. Add real cases from real repositories when you can.
- Diffs are short excerpts, not full repositories.
