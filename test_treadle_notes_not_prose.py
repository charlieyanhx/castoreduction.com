"""The sections write notes for the one author, not prose for a reader (phase 2,
docs/treadle/PHASE2_DESIGN_2026-12-12.md, step 5).

One author writes every part a reader is shown; each section's text is a note it writes
from. So the prompts that told sixteen writers how to agree with each other ("use the
upstream section's fact", "set the price only as the pricing section does", "take market
size from the sizing section") go, and so does a model's prose about tables code built.
What stays is what keeps a fact true: a rival's price is one it publishes, code's figures
are used as computed, the founder is never "you". Every business here is made up.
"""
from __future__ import annotations

import pytest

from packs.market_research_next import author, writer_prompt
from packs.market_research_next.analysis import (analog_markets, base, five_forces, generic_strategy,
                                                 go_to_market, positioning, registry)
from test_treadle_author import Writer, _answer, _context
from test_treadle_structure import context, judged, priced, tier


def test_the_price_and_difference_section_asks_no_model_and_prints_its_blocks_own_words():
    ctx = context(listed=[judged("Brindle Beans")], competitors=[priced("Brindle Beans", tier(3.6))])
    section = generic_strategy.produce(ctx)
    assert section["research_status"] == "derived" and section["narrative"] == generic_strategy.NARRATIVE
    assert section["findings"][0] == "The founder's price is £4 per coffee."
    assert generic_strategy.COST_UNMEASURED in section["findings"]
    assert section["findings"][-1] == generic_strategy.NO_DIFFERENCE
    assert "generic_strategy" in registry.COMPUTED and not hasattr(generic_strategy, "_SYSTEM")


@pytest.mark.parametrize("module", [five_forces, positioning, go_to_market, analog_markets], ids=lambda m: m.KEY)
def test_a_data_section_is_not_asked_for_a_narrative_and_needs_none(module):
    assert '"narrative"' not in module._SYSTEM
    with_none = module._prose({"findings": ["A finding."], "assumptions": [], "uncertainties": [],
                               "analogs": []})
    assert with_none["narrative"] == ""
    # Sent one anyway, it is not what the section prints: code's own sentence is.
    sent = module._prose({"narrative": "Rivalry is high.", "findings": ["A finding."], "assumptions": [],
                          "uncertainties": [], "analogs": []})
    assert sent["narrative"] == ""


def test_the_research_writer_writes_notes_and_no_rule_about_agreeing_with_another_section():
    rules = writer_prompt.SYSTEM
    assert "notes for the report's author" in rules and "at most 120 words" in rules
    for gone in ("only as the pricing section does", "Other sections take market size numbers",
                 "When an upstream section states a fact", "state them in the narrative", "cite the section"):
        assert gone not in rules, gone
    # What keeps a fact true stays.
    for kept in ("State a rival's price only", "tier with the same name", "do not recompute them",
                 "Never write you or your", "Never apply a share, rate, price"):
        assert kept in rules, kept


def test_the_author_is_told_the_rules_the_sections_it_took_over_were_held_to():
    # The strategy sections' label rule (step 9) and the pricing rule on tiers reach the
    # author as rules in its prompt. The labels' pattern is not a gate on its text: under
    # review it struck sound sentences ("The main threat is low footfall in January").
    rules = author._SYSTEM
    assert "rate no competitive force" in rules and "cost leadership" in rules
    assert "tier with the same name" in rules and "range of prices" in rules
    sound = _answer(win="The main threat is low footfall in January, when the markets close early. "
                        + _answer()["parts"]["win"])
    data = author.produce(_context(), model=Writer(sound))["data"]
    assert data["parts"]["win"].startswith("The main threat is low footfall")


def test_a_part_read_from_its_sections_prints_no_line_twice():
    from packs.market_research_next import document

    ctx = context(listed=[judged("Brindle Beans")], competitors=[priced("Brindle Beans", tier(3.6))])
    section = generic_strategy.produce(ctx)
    shown = document._section_block("generic_strategy", section, {})
    table = generic_strategy.render_data(section["data"])
    assert section["findings"] and all(base.esc(f) in table for f in section["findings"])
    assert shown["findings"] == []                      # every one is in the table already
    assert shown["narrative"] == generic_strategy.NARRATIVE
    kept = document._section_block("generic_strategy", {**section, "findings": ["A note the table does not hold."]}, {})
    assert kept["findings"] == ["A note the table does not hold."]


def test_a_label_in_the_authors_strategy_text_goes_back_once_and_only_one_still_there_is_cut():
    # Re-check of the review, 2026-12-12: as a prompt rule alone, "Rivalry is high" could
    # reach a reader under "How to compete". The labels' pattern finds it, and it goes back
    # with the rule as the check's strikes do; a sound sentence the pattern also catches is
    # reworded, not lost; what is still labelled after the rewrite goes.
    from packs.market_research_next.analysis import labels
    from treadle.run import Report
    from test_treadle_author_rewrite import Check

    rated = "Rivalry is high among the stalls, so the business should compete on its refill."
    honest = "Two rivals sell at the same market; how hard they compete on price is not measured."
    words = _answer()["parts"]["win"]
    assert labels.found(rated) and not labels.found(honest)
    report = Report(type="example", result=_context(), sections=None)
    writer = Writer(_answer(win=f"{words} {rated}"), {"parts": {"win": f"{words} {honest}"}})
    after = author.added(report, writer, Check())
    sent = writer.calls[1]["struck"]
    assert sent == [{"part": "win", "sentence": rated, "kind": "label", "why": sent[0]["why"],
                     "rule": author.STRUCK_BECAUSE["label"]}]
    win = after.result[author.KEY]["data"]["parts"]["win"]
    assert honest in win and rated not in win
    record = after.execution[author.KEY]
    assert record["labelled"] == {"win": [rated]} and record["removed"] == 0
    # Written the same way again: it goes, and the part stands.
    writer = Writer(_answer(win=f"{words} {rated}"), {"parts": {"win": f"{words} {rated}"}})
    after = author.added(report, writer, Check())
    assert after.result[author.KEY]["data"]["parts"]["win"] == words
    # A part code never labelled is not read for labels.
    writer = Writer(_answer(customers=f"{words} {rated}"))
    after = author.added(report, writer, Check())
    assert rated in after.result[author.KEY]["data"]["parts"]["customers"] and len(writer.calls) == 1


def test_a_rewrite_that_drops_only_the_label_keeps_the_rest_of_its_sentence():
    # Re-check of the review, 2026-12-12: the first label finding was kept for the last cut,
    # and the sound claim a rewrite kept from its sentence was cut with it.
    from treadle.run import Report
    from test_treadle_author_rewrite import Check

    rated = "Rivalry is high among the stalls, so the business should compete on its refill scheme."
    kept = "The business should compete on its refill scheme."
    words = _answer()["parts"]["win"]
    report = Report(type="example", result=_context(), sections=None)
    writer = Writer(_answer(win=f"{words} {rated}"), {"parts": {"win": f"{words} {kept}"}})
    after = author.added(report, writer, Check())
    assert after.result[author.KEY]["data"]["parts"]["win"] == f"{words} {kept}"


def test_a_label_counts_only_in_its_own_part_and_a_sentence_struck_twice_is_sent_with_both_reasons():
    from treadle.run import Report
    from test_treadle_author_rewrite import Check

    rated = "Rivalry is high among the stalls, so the business should compete on its refill scheme."
    words = _answer()["parts"]["win"]
    report = Report(type="example", result=_context(), sections=None)
    # The same sentence in a part code never labelled is not struck there.
    writer = Writer(_answer(win=f"{words} {rated}", competition=f"{words} {rated}"),
                    {"parts": {"win": words + " Two rivals sell at the same market."}})
    after = author.added(report, writer, Check())
    assert [s["part"] for s in writer.calls[1]["struck"]] == ["win"]
    assert rated in after.result[author.KEY]["data"]["parts"]["competition"]
    # Struck by the check and labelled too: the rewrite is told both reasons.
    writer = Writer(_answer(win=f"{words} {rated}"), {"parts": {"win": words + " Two rivals sell at the same market."}})
    author.added(report, writer, Check(rated))
    assert sorted(s["kind"] for s in writer.calls[1]["struck"]) == ["founder", "label"]
