# ADR-0002: Verdicts are decided by deterministic rules over cited evidence; the model only interprets

Status: accepted (Phase 0); guard implemented Phase 1; rule-based engine implemented Phase 3 (`app/assurance.py::verify_requirement_against_evidence`)

## Context
Baseline finding E1: `verify_requirement_against_evidence` returns `verified` (78) for a commit whose
message and file names match the requirement, with no evidence items and no diff content. The confidence
pipeline averages an evidence formula with an LLM claim-match score. Both let wording, not observed
behaviour, drive a verdict, and the CI eval only measures the matcher on self-authored text.

## Decision
1. Verdict statuses: `verified`, `partial`, `contradicted`, `missing`, `inconclusive`, `not_assessed`,
   `not_applicable` (spec VS-02).
2. Only these evidence kinds count as implementation proof: findings from diff analysis tied to a file
   path in the commit, tests added/changed, deterministic check results, and runtime observations.
   Commit messages, PR titles, ticket text and claims are **claims**, never proof.
3. `verified` requires every mandatory acceptance criterion to have at least one proof item and no
   contradicting evidence or failing critical check. Otherwise `partial`, `missing` (only when the
   search scope is complete) or `inconclusive`.
4. The model may extract assertions, map evidence to criteria and explain gaps. It may only cite evidence
   IDs that exist; unknown IDs are dropped and logged.
5. Any optional numeric score must show its formula, denominator and missing evidence.

## Consequences
- Some results that were `verified` become `inconclusive`. That is intended: no false approvals.
- The eval dataset must be rebuilt with independently labelled cases that include claim-only commits.

## Implementation notes (Phase 3)
- Statuses produced: `verified`, `partial`, `contradicted`, `missing`, `inconclusive`, plus `unverifiable`
  (kept for requirements with no checkable terms) and `not_assessed` (set when a baseline or edit
  changes a requirement). `not_applicable` is not produced yet.
- `missing` only when the indexed history is non-empty and nothing matches; no history is `inconclusive`.
- `contradicted` when the only implementation evidence is a placeholder/TODO/dead-code signal, or a
  high/critical placeholder finding sits on a matched file. Real proof plus such a signal is `partial`.
- Proof excludes documentation files (README, `*.md`, `docs/`): found in the browser check, where a README
  mentioning refunds had made a stub-only requirement `partial`.
- Stricter than decision 3: `verified` also needs at least one matching test change.
- Score = checks passed / checks (one per acceptance criterion with proof, one for test evidence); the
  formula and denominator are written into the rationale.
- Open findings are passed in by the verify endpoint and the audit worker.
- **Eval caveat:** 8 dataset cases were relabelled by the author under these definitions (fields
  `previous_expected_status`, `label_basis`; 4 → `contradicted`, 4 → `inconclusive`), and their score bands
  moved to 0–10. The 100% exact accuracy is therefore not independent evidence. Consequence 2 (an
  independently labelled dataset) is still open.
- Evidence matching is still token overlap against analysed evidence; the model-assisted mapping of
  decision 4 is not built.
