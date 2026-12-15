# ADR-0007: Hybrid Verification Engine (VeriSprint Engine v2)

- **Status:** Accepted (in implementation, behind `VERIFICATION_ENGINE_VERSION`)
- **Date:** 2026-12-15
- **Supersedes (opt-in):** ADR-0002 for v2 verification runs; v1 remains available for rollback and baseline reproduction.

## Context

The v1 verdict engine (`app/assurance.py::verify_requirement_against_evidence`) operates only on pre-extracted `EvidenceItem` summaries and token overlap. On the exploratory 100-case AI-draft benchmark, v1 produced 35/88 false approvals (13/30 critical held-out), 19% verified precision, 6% contradicted recall, and 0% unverifiable recall (`docs/transformation/engine-v1-root-cause.md`).

## Decision

Build a modular hybrid verification engine in `apps/api/app/verification/` (`ENGINE_VERSION = "2.0.0-alpha.1"`) that combines deterministic source/diff analysis with optional, strictly bounded AI semantic reasoning.

### Architecture & 18 Capabilities

1. **Source code & diff analysis (`diff_parser.py`)**: Parses unified diffs into structured `DiffFile` and `Line` records with exact line numbers, classifies file roles (`source`, `test`, `config`, `doc`, `generated`, `lock`), detects truncated/unavailable diffs, and isolates non-diff annotations so they are never treated as code.
2. **Requirement & acceptance criterion decomposition (`criteria.py`)**: Decomposes explicit acceptance criteria (or derives them when absent), extracts outcome cues (`error`/`reject`/`403`), concrete literals (HTTP codes, thresholds, schedules, endpoints), and flags vague/subjective requirements with no testable criteria as `unverifiable`.
3. **Static analysis (`static_checks.py`)**: Scans added code lines for stubs, placeholders, `NotImplementedError`, `TODO`/`FIXME`, hardcoded/mock data, no-op handlers, and security anti-patterns.
4. **Code & execution reachability (`static_checks.py`)**: Detects unreachable statements after unconditional `return`/`raise`/`throw` and guard-ordering defects where a side effect precedes its suppression/dedup guard.
5. **Route & component wiring verification (`static_checks.py`)**: Checks whether newly introduced handlers/jobs/middleware are registered or invoked in the diff or supplied `repo_files`, and detects explicit unwired/unregistered signals.
6. **Feature flag & environment configuration analysis (`static_checks.py`)**: Detects feature-flag early returns (`if not config.X: return`) whose flag defaults to off or is never enabled in config files, including when tests force the flag on.
7. **Mock, stub, placeholder & hardcoded data detection (`static_checks.py`)**: Flags `NotImplementedError`, `TODO`/`FIXME`, `FAKE_DB`/`mock_response`/`hardcoded`, and generated-only/version-only diffs (`# generated, do not edit`).
8. **Test quality & meaningful assertion analysis (`test_quality.py`)**: Inspects test bodies to flag tautological assertions (`assert True`), mocked-subject tests (`mock(fn).returns(...)` + asserting `fn`), assertion-free tests, and flag-forcing tests; maps meaningful tests to specific criteria.
9. **Dependency & integration verification (`static_checks.py`)**: Detects delegation to external/unavailable packages or uninspected implementations (yielding `inconclusive` rather than approval) and checks referenced dependencies against manifests when `repo_files` includes them.
10. **AI-assisted semantic reasoning (`ai_judge.py`)**: Optional bounded LLM judge (`anthropic` or on-prem) that assesses per-criterion semantic entailment and subtle logic bugs on sanitized diffs. Records token usage, latency, and USD cost.
11. **Contradiction detection (`static_checks.py`, `verdict.py`)**: Aggregates blocking contradictions (stubs, default-off flags, generated-only/doc-only fakes, unreachable guards, mocked-subject/tautological tests as sole proof, runtime failures, AI judge contradictions) and discloses every contradiction in findings and gaps.
12. **Evidence provenance & quality (`types.py`, `grounding.py`)**: Separates `code`, `test`, `config`, `runtime` (proof provenance) from `claim` (commit messages, AI summaries, READMEs, tickets). Distinguishes **citation validity** (text exists at `path:line`) from **evidence entailment** (`supports=True` only when cited code carries concrete implementation anchors and required outcome/literal constructs).
13. **Authorized runtime browser & API testing (`types.py`, `verdict.py`)**: Accepts `RuntimeObservation` records from `app/runtime_auditor.py`. Runtime failures block approval (`contradicted`); missing runtime execution is always disclosed as a limitation (`runtime_unverified`).
14. **Security-critical requirement classification (`criteria.py`)**: Classifies requirements touching auth, RBAC/permissions, billing/money, secrets/crypto, PII/medical data, tenant isolation, or data deletion as `security_critical=True` with explicit reasons.
15. **Deterministic final verdict rules (`verdict.py`)**: Fixed, auditable rule chain with `rule_trace` output. **Hard invariant:** the AI model can confirm, downgrade, or veto, and can **never** be the sole authority for `verified` or override deterministic blocking contradictions.
16. **Explicit uncertainty & abstention (`verdict.py`)**: Returns `inconclusive` with `abstention_reason` when diffs are missing/truncated, logic delegates to unavailable external code, or only claims exist; returns `unverifiable` when requirements lack testable criteria.
17. **Prompt injection defenses (`static_checks.py`, `ai_judge.py`)**: Detects reviewer/AI-directed instructions in code, comments, and commit messages, records them as `injection` findings, strips them from evidence and LLM prompts, and wraps all untrusted inputs in data-only delimiters.
18. **Human review & adjudication (`verdict.py`, DB persistence)**: Sets `needs_human_review=True` with `review_reasons` on security-critical static-only verdicts, AI/deterministic disagreements, contradictions, abstentions, or low-confidence results. Persists `engine_version` and structured `verdict_details_json` on `requirement_verifications`.

### Evaluation Protocol Separation

- **v1 benchmark (`scripts/benchmark.py`, `scripts/exploratory_benchmark.py`)**: Preserved untouched to maintain v1 input boundaries (no raw diff passed to v1).
- **v2 E2E benchmark (`scripts/benchmark_v2.py`)**: Separate versioned protocol that passes authorized inputs (requirement, commits/claims, raw `diff_text`, optional `repo_files`) to `verify_v2`, never passing reviewer labels, design keys, or adjudication notes.
- Reports accuracy, per-class precision/recall/F1, confusion matrix, critical false approvals, false rejections, abstention, citation validity, evidence entailment, failure handling, latency, and AI cost — separately for tuning and held-out splits, and explicitly marked `AI_DRAFT_ONLY / NOT_RELEASE_GATE` until human-labelled independent blind holdout evaluation is completed.
- GitHub PR verification checks remain **advisory** until independent human-labelled release gates pass.

### Rollback Strategy

- Controlled by `VERIFICATION_ENGINE_VERSION` (`v1` or `v2`, default `v1` until release gates pass; selectable per-request or via config).
- Database migration adds nullable/defaulted columns (`engine_version`, `verdict_details_json`) to `requirement_verifications` — backward-compatible with v1 and non-destructive on rollback.
- Reverting to v1 requires only setting `VERIFICATION_ENGINE_VERSION=v1` with zero data loss.
