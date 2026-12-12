"""R01: a cut-off, refused or empty model answer is an error, never a result,
for both the Anthropic API and on-prem OpenAI-compatible servers."""
from types import SimpleNamespace

import httpx
import pytest

from app.integrations import llm_client
from app.integrations.llm_client import LLMIncompleteResponse, _anthropic_text


def _msg(stop_reason, text="ok", category=None):
    content = [SimpleNamespace(type="text", text=text)] if text is not None else []
    return SimpleNamespace(stop_reason=stop_reason, content=content,
                           stop_details=SimpleNamespace(category=category) if category else None)


def test_anthropic_stop_reasons():
    assert _anthropic_text(_msg("end_turn", "done")) == "done"
    with pytest.raises(LLMIncompleteResponse, match="max_tokens"):
        _anthropic_text(_msg("max_tokens", '{"summary": "half'))
    with pytest.raises(LLMIncompleteResponse, match="declined.*cyber"):
        _anthropic_text(_msg("refusal", None, category="cyber"))
    with pytest.raises(LLMIncompleteResponse, match="no text"):
        _anthropic_text(_msg("end_turn", None))


@pytest.mark.parametrize(("choice", "match"), [
    ({"finish_reason": "length", "message": {"content": '{"summary": "half'}}, "max_tokens"),
    ({"finish_reason": "content_filter", "message": {"content": ""}}, "content filter"),
    ({"finish_reason": "stop", "message": {"content": ""}}, "no text"),
    ({"finish_reason": "stop", "message": {"content": "{not json"}}, "malformed JSON"),
])
def test_on_prem_incomplete_answers_raise(monkeypatch, choice, match):
    monkeypatch.setattr(llm_client.settings, "llm_provider", "openai_compatible")
    monkeypatch.setattr(llm_client.settings, "on_prem_llm_base_url", "http://llm.internal.test")
    monkeypatch.setattr(llm_client.settings, "on_prem_llm_model", "local-model")
    monkeypatch.setattr(llm_client, "_require_on_prem_config", lambda: None)
    req = httpx.Request("POST", "http://llm.internal.test/chat/completions")
    monkeypatch.setattr(llm_client.httpx, "post", lambda *a, **k: httpx.Response(200, json={"choices": [choice]}, request=req))
    call = (lambda: llm_client._complete_json("s", "u", {"type": "object"})) if match == "malformed JSON" else None
    with pytest.raises(LLMIncompleteResponse, match=match):
        (call or (lambda: llm_client._complete_text("s", "u")))()
    if match != "malformed JSON":
        with pytest.raises(LLMIncompleteResponse, match=match):
            llm_client._complete_json("s", "u", {"type": "object"})


def test_on_prem_complete_answer_is_returned(monkeypatch):
    monkeypatch.setattr(llm_client.settings, "llm_provider", "openai_compatible")
    monkeypatch.setattr(llm_client.settings, "on_prem_llm_base_url", "http://llm.internal.test")
    monkeypatch.setattr(llm_client, "_require_on_prem_config", lambda: None)
    req = httpx.Request("POST", "http://llm.internal.test/chat/completions")
    monkeypatch.setattr(llm_client.httpx, "post", lambda *a, **k: httpx.Response(
        200, json={"choices": [{"finish_reason": "stop", "message": {"content": '{"a": 1}'}}]}, request=req))
    assert llm_client._complete_json("s", "u", {"type": "object"}) == {"a": 1}
