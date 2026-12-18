"""What AI calls cost, in one place: prices, a spend total, and a hand-off to the metrics store (ADR-0014).

Every path that calls a hosted model prices it here, by the model that answered. A model with no known price is
charged at the highest known rate, so an unlisted model can only be over-counted against a budget, never free.
"""
from __future__ import annotations

import logging
import threading
from collections import deque
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# USD per million tokens (input, output). Source: Anthropic first-party pricing as of 2026-11.
PRICES: dict[str, tuple[float, float]] = {
    "claude-fable-5-2": (8.0, 40.0), "claude-fable-5-1": (10.0, 50.0), "claude-fable-5": (10.0, 50.0),
    "claude-opus-5-5": (4.0, 20.0), "claude-opus-5": (5.0, 25.0), "claude-opus-4-8": (5.0, 25.0),
    "claude-opus-4-7": (5.0, 25.0), "claude-opus-4-6": (5.0, 25.0),
    "claude-sonnet-5-5": (2.0, 10.0), "claude-sonnet-5": (2.0, 10.0), "claude-sonnet-4-6": (3.0, 15.0),
    "claude-haiku-5-5": (0.10, 0.50), "claude-haiku-4-5": (1.0, 5.0),
}
# Prompts above this many input tokens are billed at the second rate.
LONG_PROMPT: dict[str, tuple[int, tuple[float, float]]] = {"claude-haiku-5-5": (100_000, (0.50, 2.50))}
_HIGHEST = max(PRICES.values())


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    rate = PRICES.get(model, _HIGHEST)
    if model in LONG_PROMPT and input_tokens > LONG_PROMPT[model][0]:
        rate = LONG_PROMPT[model][1]
    return (max(0, input_tokens) * rate[0] + max(0, output_tokens) * rate[1]) / 1_000_000


def worst_case_usd(model: str, prompt_chars: int, max_tokens: int) -> float:
    """The most one call can cost: a dense 2.5 characters per token in, and every allowed token out."""
    return cost_usd(model, int(prompt_chars / 2.5) + 1, max_tokens)


@dataclass
class AISpend:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    usd: float = 0.0

    def add(self, *, calls: int, input_tokens: int, output_tokens: int, usd: float) -> None:
        self.calls += calls
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.usd += usd

    def copy(self) -> AISpend:
        return AISpend(self.calls, self.input_tokens, self.output_tokens, self.usd)

    def since(self, earlier: AISpend) -> AISpend:
        return AISpend(self.calls - earlier.calls, self.input_tokens - earlier.input_tokens,
                       self.output_tokens - earlier.output_tokens, self.usd - earlier.usd)


class BilledCallError(RuntimeError):
    """A call that produced no usable answer but was billed (cut off, declined or malformed output)."""

    def __init__(self, message: str, *, model: str, input_tokens: int, output_tokens: int) -> None:
        super().__init__(message)
        self.model, self.input_tokens, self.output_tokens = model, input_tokens, output_tokens


class AIBudgetReached(RuntimeError):
    """Raised instead of calling a model when the remaining budget could not cover the call."""


# --- hosted-model calls outside verification (commit analysis, confidence, drift, chat, reports) --------------------
# Those calls are synchronous and run in worker threads, so they leave a note here and the async caller that awaited
# them writes it to the metrics store (`flush`). Bounded: with nobody flushing, the oldest notes are dropped.
@dataclass(frozen=True)
class CallNote:
    model: str
    input_tokens: int
    output_tokens: int
    usd: float


_notes: deque[CallNote] = deque(maxlen=1000)
_lock = threading.Lock()


def note_call(model: str, usage: object) -> None:
    """Record a hosted-model response's usage. Takes the SDK usage object; never raises into the caller."""
    try:
        tin = sum(int(getattr(usage, k, 0) or 0) for k in
                  ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        tout = int(getattr(usage, "output_tokens", 0) or 0)
    except (TypeError, ValueError):
        return
    if tin or tout:
        with _lock:
            _notes.append(CallNote(model, tin, tout, cost_usd(model, tin, tout)))


def drain() -> list[CallNote]:
    with _lock:
        out = list(_notes)
        _notes.clear()
    return out


async def flush() -> None:
    """Write noted calls as `llm_*` points for the operator metrics page. Not attributed to a workspace: several jobs
    share the process, and a wrong attribution would be worse than none."""
    notes = drain()
    if not notes:
        return
    from app.observability import record_metric
    await record_metric(metric_name="llm_calls", value=float(len(notes)))
    await record_metric(metric_name="llm_input_tokens", value=float(sum(n.input_tokens for n in notes)))
    await record_metric(metric_name="llm_output_tokens", value=float(sum(n.output_tokens for n in notes)))
    await record_metric(metric_name="llm_cost_usd", value=round(sum(n.usd for n in notes), 6))
