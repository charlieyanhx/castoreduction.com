"""A run records the model that answered, and a cached answer is never another model's."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import Mock, patch

from treadle import llm


def _gemini(model_version):
    response = SimpleNamespace(text='{"ok":true}', model_version=model_version,
                               usage_metadata=SimpleNamespace(prompt_token_count=1,
                                                              candidates_token_count=1))
    client = Mock()
    client.models.generate_content.return_value = response
    return client


def test_the_model_gemini_served_is_recorded_not_the_one_asked_for():
    # 2026-11-03: "gemini-3.5-flash" was served by gemini-3.6-flash, and runs never knew.
    with patch.object(llm, "_gemini_client", return_value=_gemini("gemini-3.6-flash")), \
         patch.object(llm, "_gemini_rate_gate"):
        llm._call_gemini("system", "user", 10, "gemini-3.5-flash")
    assert llm._served("gemini-3.5-flash") == "gemini-3.6-flash"
    assert llm._served("gemini-3.5-flash") == "gemini-3.5-flash"  # read once, then cleared


def test_without_a_served_name_the_model_asked_for_stands():
    with patch.object(llm, "_gemini_client", return_value=_gemini(None)), \
         patch.object(llm, "_gemini_rate_gate"):
        llm._call_gemini("system", "user", 10, "gemini-3.5-flash")
    assert llm._served("gemini-3.5-flash") == "gemini-3.5-flash"


def test_a_cached_answer_belongs_to_the_backend_and_model_that_gave_it(monkeypatch):
    monkeypatch.setattr(llm, "_backend_and_model", lambda: ("gemini", "gemini-3.5-flash"))
    on_gemini = llm._cache_key("system", "user", None, "reasoning")
    monkeypatch.setattr(llm, "_backend_and_model", lambda: ("anthropic", "claude-opus-5-5"))
    assert llm._cache_key("system", "user", None, "reasoning") != on_gemini


def test_a_cached_answer_is_counted(monkeypatch):
    import treadle.cache

    monkeypatch.setattr(treadle.cache, "get", lambda key: {"ok": True})
    monkeypatch.setattr(llm, "_backend_and_model", lambda: ("gemini", "gemini-3.5-flash"))
    before = llm.usage.cache_hits
    assert llm.call_json("system", "user") == {"ok": True}
    assert llm.usage.cache_hits == before + 1
    assert llm.usage.summary()["cache_hits"] == before + 1
