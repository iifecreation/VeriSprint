"""
Provider-agnostic LLM client.

Every LLM-backed feature in VeriSprint (diff analysis, Confidence Scores,
Repo Chat, Ticket Drift Detection, report drafting) calls the two primitives
at the bottom of this module — `_complete_json` and `_complete_text` — rather
than talking to Anthropic directly. That's what makes the Private/On-Prem LLM
option (spec Section 5.11) real rather than cosmetic: switching
`LLM_PROVIDER=openai_compatible` re-points every one of those call sites at a
self-hosted server without touching a single business-logic function.

Providers:
  - "anthropic" (default): the Claude API, or a private VPC/Bedrock-style
    endpoint via ANTHROPIC_BASE_URL — how most security-conscious Claude
    customers actually run "on-prem".
  - "openai_compatible": a self-hosted server (vLLM, Ollama, LM Studio,
    text-generation-webui, ...) that exposes an OpenAI-style
    `/chat/completions` endpoint, for customers who cannot send code to any
    third-party API at all.

Neither branch ever fabricates a result on failure — a malformed or
unparseable model response raises, it does not fall back to a canned answer.
"""
import json
import logging
from functools import lru_cache

import anthropic
import httpx

from app.config import get_settings
from app.llm_usage import note_call

settings = get_settings()
logger = logging.getLogger(__name__)
EMBEDDING_DIMENSIONS = 1536


@lru_cache
def _anthropic_client() -> anthropic.Anthropic:
    kwargs: dict = {"api_key": settings.anthropic_api_key or None}
    if settings.anthropic_base_url:
        kwargs["base_url"] = settings.anthropic_base_url
    return anthropic.Anthropic(**kwargs)


def _require_on_prem_config() -> None:
    if not settings.on_prem_llm_base_url or not settings.on_prem_llm_model:
        raise RuntimeError(
            "LLM_PROVIDER=openai_compatible requires ON_PREM_LLM_BASE_URL and "
            "ON_PREM_LLM_MODEL to be set (ON_PREM_LLM_API_KEY if your server requires auth)."
        )


def _openai_compatible_headers() -> dict:
    headers = {"Content-Type": "application/json"}
    if settings.on_prem_llm_api_key:
        headers["Authorization"] = f"Bearer {settings.on_prem_llm_api_key}"
    return headers


class LLMIncompleteResponse(RuntimeError):
    """Claude stopped before finishing (hit max_tokens or declined). Raised
    instead of returning a half-written answer, so callers mark the job
    failed with a clear reason rather than storing truncated output."""


def _anthropic_text(response) -> str:
    # Thinking counts against max_tokens on current models, so a too-small
    # cap truncates the visible answer — check why generation stopped.
    if response.stop_reason == "max_tokens":
        raise LLMIncompleteResponse("Claude hit max_tokens before finishing the response")
    if response.stop_reason == "refusal":
        category = getattr(getattr(response, "stop_details", None), "category", None)
        raise LLMIncompleteResponse(f"Claude declined the request (category: {category})")
    text = next((b.text for b in response.content if b.type == "text"), None)
    if text is None:
        raise LLMIncompleteResponse("Claude returned no text content")
    return text


def _openai_compatible_text(body: dict) -> str:
    """Same rule as `_anthropic_text` for OpenAI-compatible servers: a cut-off
    or filtered answer is an error, never a result (R01)."""
    choice = (body.get("choices") or [{}])[0]
    reason = choice.get("finish_reason")
    if reason == "length":
        raise LLMIncompleteResponse("The on-prem model hit max_tokens before finishing the response")
    if reason == "content_filter":
        raise LLMIncompleteResponse("The on-prem model's content filter stopped the response")
    content = (choice.get("message") or {}).get("content")
    if not content:
        raise LLMIncompleteResponse("The on-prem model returned no text content")
    return content


def _complete_json(system: str, user: str, schema: dict, max_tokens: int = 16000) -> dict:
    """Ask the configured LLM provider for a response matching `schema`, and return the parsed dict."""
    if settings.llm_provider == "openai_compatible":
        _require_on_prem_config()
        resp = httpx.post(
            f"{settings.on_prem_llm_base_url.rstrip('/')}/chat/completions",
            headers=_openai_compatible_headers(),
            json={
                "model": settings.on_prem_llm_model,
                "max_tokens": max_tokens,
                "response_format": {"type": "json_object"},
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            f"{system}\n\nRespond with ONLY a single JSON object matching this "
                            f"JSON Schema, no prose, no markdown fences:\n{json.dumps(schema)}"
                        ),
                    },
                    {"role": "user", "content": user},
                ],
            },
            timeout=120,
        )
        resp.raise_for_status()
        content = _openai_compatible_text(resp.json())
        try:
            return json.loads(content)
        except json.JSONDecodeError as exc:
            raise LLMIncompleteResponse("The on-prem model returned malformed JSON") from exc

    response = _anthropic_client().messages.create(
        model=settings.anthropic_model,
        max_tokens=max_tokens,
        output_config={"format": {"type": "json_schema", "schema": schema}},
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    note_call(settings.anthropic_model, getattr(response, "usage", None))
    return json.loads(_anthropic_text(response))


def _complete_text(system: str, user: str, max_tokens: int = 16000) -> str:
    """Ask the configured LLM provider for a plain-text response."""
    if settings.llm_provider == "openai_compatible":
        _require_on_prem_config()
        resp = httpx.post(
            f"{settings.on_prem_llm_base_url.rstrip('/')}/chat/completions",
            headers=_openai_compatible_headers(),
            json={
                "model": settings.on_prem_llm_model,
                "max_tokens": max_tokens,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            },
            timeout=120,
        )
        resp.raise_for_status()
        return _openai_compatible_text(resp.json())

    response = _anthropic_client().messages.create(
        model=settings.anthropic_model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    note_call(settings.anthropic_model, getattr(response, "usage", None))
    return _anthropic_text(response)


# ---------------------------------------------------------------------------
# Step 3: diff analysis -> EvidenceItems
# ---------------------------------------------------------------------------

EVIDENCE_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {
            "type": "string",
            "description": "One or two plain-English sentences describing what this commit actually does.",
        },
        "evidence_items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {
                        "type": "string",
                        "enum": [
                            "test_added",
                            "test_missing",
                            "todo_found",
                            "dead_code",
                            "call_graph_change",
                            "risk",
                        ],
                    },
                    "description": {"type": "string"},
                    "file_path": {"type": "string"},
                    "line_range": {"type": "string"},
                },
                "required": ["kind", "description"],
                "additionalProperties": False,
            },
        },
        "ticket_key": {
            "type": ["string", "null"],
            "description": "A ticket key (e.g. ENG-123) mentioned in the commit message, if any.",
        },
    },
    "required": ["summary", "evidence_items", "ticket_key"],
    "additionalProperties": False,
}


def analyze_commit_diff(commit_message: str, diff: str) -> dict:
    """Step 3: turn a commit's diff + message into a plain-English summary + structured EvidenceItems."""
    max_diff_chars = 60_000
    truncated = diff[:max_diff_chars]
    truncation_note = "\n\n[diff truncated for analysis]" if len(diff) > max_diff_chars else ""

    return _complete_json(
        system=(
            "You are a senior engineer reviewing a single commit for an engineering "
            "visibility tool. Read the commit message and diff, then report factually: "
            "what changed, whether tests were added or are conspicuously missing for the "
            "changed logic, any TODOs/FIXMEs introduced, any code that looks newly dead, "
            "and any call-graph-relevant changes (new callers/callees, changed signatures). "
            "Be conservative — only report what the diff actually shows."
        ),
        user=f"Commit message:\n{commit_message}\n\nDiff:\n{truncated}{truncation_note}",
        schema=EVIDENCE_SCHEMA,
    )


# ---------------------------------------------------------------------------
# Step 4: ConfidenceScore engine
# ---------------------------------------------------------------------------

CONFIDENCE_SCHEMA = {
    "type": "object",
    "properties": {
        "score": {"type": "integer", "description": "0-100 confidence the ticket's claimed work is actually done."},
        "rationale": {"type": "string", "description": "1-3 sentences citing the specific evidence that drove the score."},
    },
    "required": ["score", "rationale"],
    "additionalProperties": False,
}


def score_ticket_confidence(ticket_title: str, ticket_status: str, evidence: list[dict]) -> dict:
    evidence_text = "\n".join(
        f"- [{e['kind']}] {e['description']}" + (f" ({e['file_path']})" if e.get("file_path") else "")
        for e in evidence
    ) or "(no evidence found — no commits are linked to this ticket)"

    return _complete_json(
        system=(
            "You score how confident a PM should be that a ticket's claimed work is "
            "actually done, based only on the evidence extracted from linked commits. "
            "Missing tests for new logic, TODOs, or no linked commits at all should lower "
            "the score. Cite the specific evidence in your rationale — never speculate "
            "beyond what's given."
        ),
        user=f"Ticket: {ticket_title}\nStatus: {ticket_status}\n\nEvidence from linked commits:\n{evidence_text}",
        schema=CONFIDENCE_SCHEMA,
    )


# ---------------------------------------------------------------------------
# Ticket Drift Detector
# ---------------------------------------------------------------------------

DRIFT_SCHEMA = {
    "type": "object",
    "properties": {
        "drifted": {
            "type": "boolean",
            "description": "True only if the real shipped evidence covers meaningfully more/different scope than the acceptance criteria describe.",
        },
        "explanation": {
            "type": "string",
            "description": "1-3 sentences, phrased as a question to the PM, citing the specific evidence that expanded scope. Empty string if drifted is false.",
        },
    },
    "required": ["drifted", "explanation"],
    "additionalProperties": False,
}


def detect_ticket_drift(ticket_title: str, acceptance_criteria: str, evidence: list[dict]) -> dict:
    evidence_text = "\n".join(
        f"- [{e['kind']}] {e['description']}" + (f" ({e['file_path']})" if e.get("file_path") else "")
        for e in evidence
    ) or "(no evidence yet)"

    return _complete_json(
        system=(
            "You compare a ticket's stated acceptance criteria against the real evidence of "
            "what was shipped for it, and flag only genuine, meaningful scope drift — not "
            "reasonable implementation detail. Be conservative: most tickets do NOT drift. "
            "Frame any drift you do find as a question for the PM, never an accusation."
        ),
        user=(
            f"Ticket: {ticket_title}\n\n"
            f"Acceptance criteria:\n{acceptance_criteria}\n\n"
            f"Evidence of what was actually shipped:\n{evidence_text}"
        ),
        schema=DRIFT_SCHEMA,
    )


# ---------------------------------------------------------------------------
# Report drafting (sprint rollup / investor update / onboarding doc / client portal)
# ---------------------------------------------------------------------------

REPORT_SYSTEM_PROMPTS = {
    "sprint_rollup": (
        "You write a stakeholder-facing sprint rollup: what actually shipped vs. what was "
        "planned, grounded strictly in the evidence and tickets given. Note any planned "
        "tickets that show no shipped evidence. Plain English, no code shown, no fabricated "
        "detail beyond what's provided."
    ),
    "investor_update": (
        "You draft the 'what we built' section of a monthly investor update from verified "
        "engineering activity. Plain English for a non-technical reader, confident but "
        "accurate — describe only what the evidence actually shows, in terms of outcomes "
        "and capabilities delivered, not implementation detail."
    ),
    "client_portal": (
        "You write a client-facing proof-of-work summary for an agency's client. Plain "
        "English, no code or technical jargon, no internal ticket IDs unless the client "
        "would recognize them. Describe only what the evidence actually shows was delivered."
    ),
    "onboarding_doc": (
        "You write onboarding documentation for a new engineer joining this codebase: how "
        "it's structured, what changed recently and why, based strictly on the file paths, "
        "commit summaries, and evidence given. Do not invent structure or history that "
        "isn't reflected in the provided material."
    ),
}


def draft_report(report_type: str, title: str, context: str) -> str:
    system = REPORT_SYSTEM_PROMPTS.get(report_type)
    if system is None:
        raise ValueError(f"Unknown report_type: {report_type}")
    return _complete_text(
        system=system,
        user=f"{title}\n\n{context}",
    )


# ---------------------------------------------------------------------------
# Embeddings & Repo Chat
# ---------------------------------------------------------------------------


def embed_text(text: str) -> list[float] | None:
    """
    Generate a 1536-dim embedding vector using an OpenAI-compatible `/embeddings`
    endpoint when configured, or return None so callers degrade cleanly.
    """
    api_key = settings.embedding_api_key or settings.on_prem_llm_api_key
    base_url = settings.embedding_base_url or (
        "https://api.openai.com/v1" if settings.embedding_api_key else settings.on_prem_llm_base_url
    )
    if not base_url or (base_url.startswith("https://api.openai.com") and not api_key):
        return None

    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    try:
        resp = httpx.post(
            f"{base_url.rstrip('/')}/embeddings",
            headers=headers,
            json={"model": settings.embedding_model, "input": text[:8000]},
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json().get("data") or []
        if not data:
            return None
        vector = data[0].get("embedding")
        if not isinstance(vector, list) or len(vector) != EMBEDDING_DIMENSIONS:
            return None
        return [float(x) for x in vector]
    except Exception:
        logger.warning("Embedding generation failed; falling back to lexical retrieval", exc_info=True)
        return None
