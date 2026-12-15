# VeriSprint independent evaluation: AI-assisted label handoff

## Status and provenance
All 100 supplied cases have a proposed verdict, critical flag and case-specific rationale. These are **AI-assisted draft labels**, not independent human ground truth. The source guide, worksheet, cases and blank CSV schemas were used. The design key was not opened, the engine was not run, and the case inputs were not edited. No actual engine accuracy, pass rate, precision, recall, citation validity or false approval rate has been measured.

The guide explicitly requires a person to label the cases and preferably a second blind human reviewer. Do not copy these labels into both official reviewers or mark the benchmark as passed. This ZIP deliberately uses a different name from the official reviewer CSVs.

## Files
- VeriSprint_reviewer_a_AI_draft.csv: exact required headers `case_id,verdict,critical,notes`, 100 rows in source order, one of six allowed verdicts and y/n flags. Every note explicitly identifies AI-assisted provenance.
- label_summary.json: label distribution and case-set SHA (not model performance metrics).
- REVIEW_PRIORITY.md: rubric interpretation and ambiguity requiring human attention.
- RUN_REAL_BENCHMARK_PROMPT.md: instructions to the coding agent to run the actual verification engine and report honest metrics after labels are approved.
- original_empty_templates/: copies of the uploaded reviewer templates for reference only; **do not overwrite reviews in the repository with these blank copies**.

## How to return the benchmark to your repository
1. Extract this ZIP into a temporary directory (not over existing labels).
2. Put `VeriSprint_reviewer_a_AI_draft.csv` in `apps/api/evals/independent/ai_drafts/` as a working reference. Keep the original cases.json, worksheet and design-key files unchanged.
3. Reviewer A should independently read the worksheet and choose verdict/critical before comparing with the draft. Use the draft afterward as a checklist for rationale and unresolved issues. Save the human-reviewed result in `apps/api/evals/independent/labels/reviewer_a.csv`. Record actual reviewer and method; if the draft was consulted before independent labeling, disclose AI assistance. Do not impersonate a human reviewer or claim blindness.
4. Reviewer B should label from the worksheet without seeing A or the AI draft; save to `labels/reviewer_b.csv`. Compare only once both reviews are locked. Record jointly agreed verdict and critical flag for discrepant cases in `labels/resolved.csv`; do not fabricate disagreements or agreement.
5. In the repository working directory where the documented scripts exist, run:
   ```bash
   python scripts/independent_eval.py status
   python scripts/benchmark.py
   ```
   Discover/confirm these scripts and flags from the actual repo. Confirm the benchmark exercises the current real engine; do not use the designer key, mocks, expected verdicts or precomputed scores as engine outputs.
6. Report actual split-specific metrics and evidence, with release commit, config, sample sizes, blocked cases and errors. Keep the held-out split locked; do not tune against it. If all held-out cases were exposed to implementers, create a fresh blinded holdout before making a release claim.
7. The prior release gate requires human-reviewed independent labels and genuine engine runs. Even excellent performance here is not a production certification. The 100 cases are synthetic excerpts; real repositories and broader validation are still needed.

## If you want to run an AI-only dry run now
Ask the coding agent to implement or use a separate explicit exploratory mode that loads the draft CSV without writing to the official label files and produces an `AI_DRAFT_ONLY / NOT_RELEASE_GATE` report. Do not bypass or weaken the release gate. If no such mode exists, keep official benchmark status blocked until human review.
