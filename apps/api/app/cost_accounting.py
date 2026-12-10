"""
Phase 4 Per-Audit Cost Accounting:
Tracks compute duration, scanned repository volume, runtime probes, and LLM
token usage for every assurance run so pricing and per-audit caps are grounded
in measured unit economics rather than guesswork.
"""
from __future__ import annotations

# Conservative unit cost rates (USD) for internal COGS accounting:
COMPUTE_USD_PER_MS = 0.000002          # $0.002 / second of worker compute
STORAGE_SCAN_USD_PER_MB = 0.00005      # $0.05 / GB of diff/object scan
RUNTIME_PROBE_USD_PER_CALL = 0.0001    # $0.0001 / sandboxed HTTP probe
LLM_INPUT_USD_PER_TOKEN = 3.0 / 1_000_000
LLM_OUTPUT_USD_PER_TOKEN = 15.0 / 1_000_000


def estimate_audit_cost_usd(
    *,
    duration_ms: int,
    bytes_scanned: int = 0,
    probes_executed: int = 0,
    llm_input_tokens: int = 0,
    llm_output_tokens: int = 0,
) -> float:
    """Compute a deterministic USD cost estimate for one verification or audit run."""
    compute_cost = max(0, duration_ms) * COMPUTE_USD_PER_MS
    scan_cost = (max(0, bytes_scanned) / (1024 * 1024)) * STORAGE_SCAN_USD_PER_MB
    probe_cost = max(0, probes_executed) * RUNTIME_PROBE_USD_PER_CALL
    token_cost = (
        max(0, llm_input_tokens) * LLM_INPUT_USD_PER_TOKEN
        + max(0, llm_output_tokens) * LLM_OUTPUT_USD_PER_TOKEN
    )
    return round(compute_cost + scan_cost + probe_cost + token_cost, 6)
