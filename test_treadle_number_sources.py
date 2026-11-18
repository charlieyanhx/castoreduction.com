"""Where each number a reader sees can be checked: the page it was read from, a name in
code's data, or a share shown as a share. Examples are written for these tests."""
from __future__ import annotations

import sys
from pathlib import Path

from packs.market_research_next.analysis import sizing
from packs.market_research_next.research import _number_sources

sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
import treadle_number_audit as audit  # noqa: E402


def material(*pages):
    return {"evidence": [{"source": "read_page", "payload": {"url": url, "content": text}}
                         for url, text in pages]}


def test_each_number_names_the_page_it_was_read_from():
    section = {"narrative": "The district has about 8,412 households and 19,030 residents.",
               "findings": ["Rents rose 4.2% last year."], "assumptions": [], "uncertainties": []}
    sources = _number_sources(section, material(
        ("https://stats.example.org/district", "Households: 8412. Population 19,030."),
        ("https://news.example.org/rents", "rents up 4.2 per cent")))
    assert {s["number"]: s["url"] for s in sources} == {
        "8,412": "https://stats.example.org/district", "19,030": "https://stats.example.org/district"}


def test_a_search_snippet_is_not_a_page_read():
    section = {"narrative": "About 8,412 households.", "findings": [], "assumptions": [],
               "uncertainties": []}
    snippet = {"evidence": [{"source": "web_search", "payload": {"url": "https://x.example",
                                                                 "content": "8,412 households"}}]}
    assert _number_sources(section, snippet) == []


def test_a_share_prints_as_a_percent_not_zero():
    figure = {"kind": "other", "unit": "fraction", "value": 0.367}
    assert sizing._shown(figure) == "36.7%"
    assert sizing._shown({"kind": "customer_count", "unit": "people", "value": 12500}) == "12,500"


def report(**sections):
    base = {"prep": {"venture": {"customer_inputs": {"intake": {"facts": {"x": "We charge $30."}}}}}}
    return {"result": {**base, **sections}}


def test_the_audit_counts_a_name_a_page_and_a_status_code_for_what_they_are():
    marks = audit.trace(report(
        places={"data": {"other_places": [{"address": "214 Mill Lane, Townsville"}]},
                "narrative": "A rival trades at 214 Mill Lane. Its page answered 503.",
                "findings": [], "assumptions": [], "uncertainties": []},
        market={"narrative": "The area holds 8,412 households.", "findings": [],
                "assumptions": [], "uncertainties": [],
                "number_sources": [{"number": "8,412", "url": "https://stats.example.org"}]},
        other={"narrative": "Sales reach 7,777 a year.", "findings": [], "assumptions": [],
               "uncertainties": []}))
    origins = {m["number"]: m["origin"] for m in marks}
    assert origins == {"214": "label", "8,412": "read", "7,777": "untraced"}


def test_the_audit_reads_the_founders_raw_words_and_one_step_in_a_sentence():
    base = report(
        plan={"narrative": "Shops of 1-20 staff. A 60/40 mix of plans. 3 of 24 testers left "
                           "(12.5%). The cut of $40 at 15% is $6 a sale. Sales reach 7,777.",
              "findings": [], "assumptions": [], "uncertainties": []},
        codes={"narrative": "Rivals sell B2B under NAICS 512240.", "findings": [],
               "assumptions": [], "uncertainties": []})
    base["result"]["brief"] = {"description": "For shops of 1-20 staff. About 60% Basic, 40% Plus."}
    origins = {m["number"]: m["origin"] for m in audit.trace(base)}
    assert origins["20"] == "founder" and origins["60"] == "founder"
    assert origins["12.5%"] == "arith" and origins["$6"] == "arith"
    assert origins["7,777"] == "untraced"
    assert "2B" not in origins and "512240" not in origins


def test_a_shortfall_written_with_a_minus_traces_to_code():
    marks = audit.trace(report(gap={"data": {"gap": -2.25}, "narrative": "It falls short by -$2.25.",
                                    "findings": [], "assumptions": [], "uncertainties": []}))
    assert [m["origin"] for m in marks] == ["data"]
