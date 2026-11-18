"""The short JSON path must work on the current Claude models, not only the older ones.

Before 2026-11-17 every call sent temperature 0 and read content[0].text. Claude 4.7 and
later reject any temperature but the default, and a model that always thinks puts its
thinking block first, so an all-Claude run would have failed at every section. These run
on a fake client and spend nothing.
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from treadle import llm


def _reply(*blocks, stop="end_turn"):
    fake = MagicMock()
    fake.messages.create.return_value = SimpleNamespace(
        content=list(blocks), stop_reason=stop, model="served",
        usage=SimpleNamespace(input_tokens=11, output_tokens=7))
    return fake


def _text(text):
    return SimpleNamespace(type="text", text=text)


def _call(fake, model, max_tokens=300):
    with patch("anthropic.Anthropic", return_value=fake):
        out = llm._call_anthropic("sys", "usr", max_tokens, model)
    return out, fake.messages.create.call_args.kwargs


@pytest.mark.parametrize("model", ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"])
def test_a_current_model_gets_no_temperature_and_room_to_think(model):
    (text, _, _), sent = _call(_reply(_text('{"ok": true}')), model)
    assert "temperature" not in sent
    assert sent["thinking"] == {"type": "adaptive"}
    assert sent["output_config"] == {"effort": llm.JSON_EFFORT}
    assert sent["max_tokens"] == 300 + llm.THINKING_ROOM
    assert text == '{"ok": true}'


def test_an_older_model_keeps_temperature_zero_and_its_own_limit():
    _, sent = _call(_reply(_text("{}")), "claude-haiku-4-5")
    assert sent["temperature"] == 0 and sent["max_tokens"] == 300
    assert "thinking" not in sent and "output_config" not in sent


def test_the_answer_is_read_past_the_thinking_block():
    thinking = SimpleNamespace(type="thinking", thinking="", signature="sig")
    (text, i, o), _ = _call(_reply(thinking, _text('{"a": '), _text("1}")), "claude-opus-5-5")
    assert (text, i, o) == ('{"a": 1}', 11, 7)


def test_room_to_think_stays_under_the_non_streaming_cap():
    _, sent = _call(_reply(_text("{}")), "claude-opus-5-5", max_tokens=15000)
    assert sent["max_tokens"] == llm._NON_STREAMING_CAP
    _, sent = _call(_reply(_text("{}")), "claude-opus-5-5", max_tokens=25000)
    assert sent["max_tokens"] == 25000  # never below what the caller asked for


def test_a_cut_off_or_refused_answer_is_logged():
    with patch.object(llm.log, "warning") as warned:
        (text, _, _), _ = _call(_reply(stop="refusal"), "claude-sonnet-5-5")
    assert text == "" and "refusal" in warned.call_args.args


def test_current_models_are_priced():
    for model in ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"):
        assert llm.PRICING[model]["input"] > 0 and llm.PRICING[model]["output"] > 0
