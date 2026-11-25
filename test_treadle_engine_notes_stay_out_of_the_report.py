"""Notes the engine writes for itself reach the founder's report.

MEASURED 2026-11-20 on all six beta reports, and on nearly every saved run in
out/treadle-scorecard, the rendered page shows:

    "Winnable share: pre launch base 2% x 1/(1 + 1/10) x medium saturation 1, clamped ..."
    "Code checks that each analog names real structural characteristics, ..."
    "Support review excluded 1 unsupported, uncertain, or dependent records. ..."
    "A community archive lookup failed, so this list may be incomplete."
    "Business-object expansion reached its call budget; ... partial input."

and the founder's pricing answer twice in a row, once in the narrative ("The founder
states: ...") and again under it ("Founder's stated pricing: ..."), with ".;" where an
answer ending in a full stop met the "; " joining the next one.

The first five are notes for us; the open questions are the founder's to-do list. The
winnable share is a real figure, so it stays, said as a share and why, not as the formula.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from packs.market_research_next import document
from packs.market_research_next.analysis import (
    analog_markets, community_discovery, pricing, sizing)
from packs.market_research_next.render import render_html
from treadle.run import Report

ENGINE_TEXT = ("Winnable share:", "x 1/(1 +", "saturation 1, clamped", "Code checks that",
               "Support review excluded", "archive lookup failed", "Business-object expansion",
               "Treat the accepted object", "Founder's stated pricing:", ".; ")
RUNS = sorted(Path("out/treadle-scorecard").glob("*/report.json"))


def _report(result: dict) -> Report:
    return Report(type="market_research_next", result=result, sections={"sections": []})


@pytest.mark.skipif(not RUNS, reason="no saved runs in out/treadle-scorecard")
@pytest.mark.parametrize("path", RUNS, ids=lambda p: p.parent.name[:8])
def test_a_saved_run_renders_without_engine_text(path):
    html = render_html(Report(**json.loads(path.read_text())))
    assert [t for t in ENGINE_TEXT if t in html] == []


def test_engine_notes_are_not_open_questions():
    result = {
        "analog_markets": {"uncertainties": [analog_markets.UNVERIFIED_SHARING, "Real gap."]},
        "community_discovery": {"uncertainties": [community_discovery.ARCHIVE_FAILED]},
        "prep": {"business_context": {"limitations": [
            "Support review excluded 2 unsupported, uncertain, or dependent records. Their "
            "claims must not be used as research premises.",
            "Business-object expansion reached its call budget; supplied details may remain "
            "uncaptured. Treat the accepted object as partial input.",
            "The founder did not say when year one starts."]}},
    }
    sections = {"sections": [{"key": k} for k in ("analog_markets", "community_discovery")]}
    found = [g["what"] for g in document.gaps(Report(type="market_research_next",
                                                     result=result, sections=sections))]
    assert "Real gap." in found
    assert "The founder did not say when year one starts." in found
    assert [g for g in found if any(t in g for t in ENGINE_TEXT)] == []


def test_the_founder_price_is_shown_once_by_the_section():
    html = pricing.render_data({"founder_price_text": "Basic tune £45", "competitors": []})
    assert "Basic tune £45" not in html and "not stated a price" not in html


def test_answers_ending_in_a_full_stop_join_as_sentences():
    assert pricing._joined([("Pricing", "Basic tune £45."), ("Unit economics", "Parts £16")]) \
        == "Pricing: Basic tune £45. Unit economics: Parts £16."


def test_the_winnable_share_is_a_sentence_not_the_formula():
    share = {"value": 0.0182, "rationale": "pre_launch base 2% x 1/(1 + 1/10) x medium "
             "saturation 1, clamped to [0.5%, 25%]; competitor count from Google Places."}
    text = sizing.share_text(share)
    assert "1.8%" in text and "x 1/(1" not in text and "clamped" not in text


def test_the_sizing_table_says_how_in_words_not_the_formula():
    method = {"tam": {"value": 1000.0, "confidence": "medium", "formula":
                      "TAM = comparable_price x positioning_factor x customers", "citations": []},
              "sam": {"value": 300.0}, "som": {"value": 6.0}}
    empty = {"tam": {"value": None, "citations": []}}
    data = {"methods": {"top_down": empty, "bottom_up": empty, "value_theory": method},
            "som_share": {"value": None}, "warnings": [], "currency": "USD"}
    html = sizing.render_data(data)
    assert "positioning_factor" not in html and "TAM =" not in html
    assert "scaled by how the founder&#x27;s price compares" in html


def test_a_section_that_addresses_the_founder_as_you_is_sent_back():
    from packs.market_research_next.analysis import base
    assert "third person" in base.reader_problem({"narrative": "Your price is above the rivals'."})
    assert base.reader_problem({"findings": ['The founder said "you get it in an hour".']}) is None
    assert base.reader_problem({"narrative": "The founder's price is above the rivals'."}) is None


def test_the_writers_are_told_to_write_in_the_third_person():
    from packs.market_research_next import compose, writer_prompt
    from packs.market_research_next.analysis import base
    for prompt in (writer_prompt.SYSTEM, base.READER_RULE, compose._SYSTEM):
        assert "third person" in prompt.lower()
    assert "your pricing" not in writer_prompt.SYSTEM and 'say "your answers"' not in writer_prompt.SYSTEM


def test_an_em_dash_is_sent_back_and_never_reaches_the_open_questions():
    from packs.market_research_next.analysis import base
    from packs.market_research_next.document import _texts
    assert "em dash" in base.reader_problem({"uncertainties": ["Buyers by type—gift shops and inns."]})
    assert _texts(["Buyers by type — gift shops and inns."]) == ["Buyers by type, gift shops and inns."]
