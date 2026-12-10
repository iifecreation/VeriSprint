# ADR-0002: Verdicts are decided by deterministic rules over cited evidence; the model only interprets

Status: accepted (Phase 0); guard implemented Phase 1, full engine Phase 3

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
