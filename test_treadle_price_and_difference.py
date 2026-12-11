"""Where the business sits against its rivals, with no strategy picked (2026-12-11, step 9).

A model picked cost leadership, differentiation or focus for every business, rated its own
confidence and six stuck-in-the-middle flags, and positioning and go-to-market inherited the
pick. Nothing measured stood behind any of it. The section now shows the founder's price
beside each rival's confirmed price, the founder's own costs, and what the founder's own words
say sets the business apart. Every business, place and figure below is made up.
"""
from __future__ import annotations

import json

from packs.market_research_next import document
from packs.market_research_next.analysis import (generic_strategy, go_to_market, positioning, registry,
                                                 strategy_legacy, structure)
from test_treadle_structure import SHARE, context, judged, priced, tier


def _position(**kwargs):
    return structure.price_position(context(**kwargs))


# --------------------------------------------------------------------------- price
def test_the_price_lines_count_each_way_and_name_what_was_not_compared():
    position = _position(listed=[judged("Brindle Beans"), judged("Copper Kettle", buyers="some")],
                         competitors=[priced("Brindle Beans", tier(3.6)), priced("Copper Kettle", tier(4.5)),
                                      priced("Grove Roasters", tier(12.0, unit="per bag"))])
    assert generic_strategy.price_lines(position) == [
        "The founder's price is £4 per coffee.",
        "Of the 2 rivals priced on the same footing, 1 charges more than the founder and 1 charges less.",
        "Not compared: Grove Roasters, priced by another unit (bag, against the founder's coffee)."]


def test_a_substitute_is_shown_and_said_not_to_be_counted():
    position = _position(listed=[judged("Brindle Beans"), judged("Tin Can Drinks", offer="different")],
                         competitors=[priced("Brindle Beans", tier(3.6)), priced("Tin Can Drinks", tier(1.5))])
    lines = generic_strategy.price_lines(position)
    assert lines[1:] == ["The one rival priced on the same footing charges less than the founder.",
                         generic_strategy.SUBSTITUTES_SHOWN]


def test_a_position_of_substitutes_only_is_said_and_never_crashes():
    ctx = context(listed=[judged("Tin Can Drinks", offer="different")],
                  competitors=[priced("Tin Can Drinks", tier(1.5))])
    position = structure.price_position(ctx)
    assert generic_strategy.price_lines(position)[1] == \
        "No rival is priced on the same footing as the founder; only substitutes are."
    html = generic_strategy.render_data({"version": 2, "price": position, "cost": [], "difference": None})
    assert "Tin Can Drinks" in html
    assert positioning.price_sentence(position).endswith("only substitutes are.")


def test_a_price_not_measured_says_why():
    assert generic_strategy.price_lines(_position(facts={})) == \
        ["Price against rivals: not measured, as the founder's answers give no price."]
    assert generic_strategy.price_lines(_position(competitors=[])) == \
        ["Price against rivals: not measured, as no rival's price was confirmed."]


def test_the_table_shows_each_rivals_price_and_the_gap():
    ctx = context(listed=[judged("Brindle Beans")], competitors=[priced("Brindle Beans", tier(3.6))])
    data = {"version": 2, "price": structure.price_position(ctx), "cost": [], "difference": None}
    html = generic_strategy.render_data(data)
    assert "<td>Brindle Beans</td><td>Direct rival</td><td>Flat white</td><td>£3.60 per coffee</td>" \
           "<td>The founder charges £0.40 more.</td>" in html
    named = context(competitors=[priced("Brew: The Cafe", tier(3.6))])
    data = {"version": 2, "price": structure.price_position(named), "cost": [], "difference": None}
    assert "<td>Brew: The Cafe</td><td>Not graded</td><td>Flat white</td><td>£3.60 per coffee</td>" \
        in generic_strategy.render_data(data)
    assert "The founder&#x27;s answers give no cost figure to show." in html


# --------------------------------------------------------------------------- cost
def test_the_costs_are_the_founders_figures_with_their_basis():
    rows = generic_strategy._costs(context())
    assert [r["key"] for r in rows] == ["price", "unit_cost", "unit_margin_share", "fixed_costs_month"]
    html = generic_strategy.render_data({"version": 2, "price": _position(), "cost": rows, "difference": None})
    assert "<td>Margin as a share of price</td><td>70%</td><td>Worked out</td>" in html
    assert "Rivals&#x27; costs are not known, so whether this business can sell for less than its " \
           "rivals and still cover its costs is not measured" in html


# --------------------------------------------------------------------------- difference
def _said(value, basis="customer_stated", description="", **answers):
    ctx = context()
    venture = ctx["prep"]["venture"]
    venture["attributes"] = {"differentiation": {"value": value, "basis": basis}}
    facts = venture["customer_inputs"]["intake"]["facts"]
    facts["description"] = description
    facts.update(answers)
    return generic_strategy.difference(ctx)


SAID = "the only cart with oat milk at no extra cost"


def test_the_founders_own_sentence_holding_the_difference_is_quoted():
    found = _said("The only cart with oat milk at no extra cost.",
                  description="A coffee cart at Marlow Cross. We are THE ONLY CART WITH OAT MILK AT NO EXTRA "
                              "COST! Open from six.")
    assert found == {"said": "We are THE ONLY CART WITH OAT MILK AT NO EXTRA COST!", "in": "description"}


def test_a_difference_is_quoted_only_where_the_founder_wrote_it():
    # A reader's paraphrase is not the founder's words.
    assert _said("serves plant milk at no charge", description=f"A cart, {SAID}.") is None
    # Nor is the field a reader may have filled under the same name.
    assert _said(SAID, description="A coffee cart.", differentiation=SAID) is None
    assert _said(SAID, basis="inferred", description=f"A cart, {SAID}.") is None
    assert _said("", description="A cart.") is None


def test_a_short_difference_a_rivals_feature_or_a_denial_is_not_the_founders_claim():
    assert _said("fast", description="Breakfast rolls and fast coffee.") is None
    assert _said("same day delivery to the door", description="A cart.",
                 named_competitors="Rival Co already offers same day delivery to the door.") is None
    assert _said("cheaper than the station cafe", description="We are not cheaper than the station cafe.") is None
    assert _said("oat milk at no extra", description="Goat milk at no extra cost.") is None


def test_the_difference_is_said_to_be_untested_or_absent():
    found = {"said": "We are the only cart with oat milk at no extra cost.", "in": "description"}
    assert generic_strategy.difference_line(found) == \
        "“We are the only cart with oat milk at no extra cost.” " + generic_strategy.DIFFERENCE_UNTESTED
    assert generic_strategy.difference_line(None) == generic_strategy.NO_DIFFERENCE


# --------------------------------------------------------------------------- the data
def test_validate_refuses_blocks_code_did_not_make():
    good = {"version": 2, "price": _position(competitors=[]), "cost": [], "difference": None}
    generic_strategy.validate_data(good)
    for broken in ({**good, "price": {**good["price"], "not_measured": None}},
                   {**good, "price": {**good["price"], "not_measured": "felt cheaper"}},
                   {**good, "cost": [{"key": "vibes"}]},
                   {**good, "difference": {"said": "x"}},
                   {**good, "price": None}):
        try:
            generic_strategy.validate_data(broken)
        except ValueError:
            continue
        raise AssertionError(f"accepted {broken}")


# --------------------------------------------------------------------------- wiring
def test_neither_section_waits_on_a_picked_strategy():
    assert registry.REQUIRES["generic_strategy"] == ()
    assert "generic_strategy" not in registry.REQUIRES["positioning"]
    assert "generic_strategy" not in positioning.REQUIRED


def test_go_to_market_is_handed_the_statement_and_the_price_never_a_strategy():
    assert go_to_market._DATA_FIELDS["positioning"] == ("statement", "price_position")
    assert "its strategy" not in go_to_market._SYSTEM


def test_a_stored_strategy_section_keeps_its_old_heading_and_a_new_one_gets_the_new():
    old = {"recommendation": "focus"}
    block = {"narrative": "n", "findings": [], "data": old}
    shown = document._section_block("generic_strategy", block, {})
    assert shown["title"] == strategy_legacy.STORED_TITLES["generic_strategy"]
    new = document._section_block("generic_strategy", {**block, "data": {"version": 2}}, {})
    assert new["title"] == "Price and difference (where the business sits against rivals)"
    assert document._section_block("positioning", {**block, "data": {"version": 2}}, {})["title"] == \
        "Positioning statement"


def test_the_payload_of_the_price_section_is_the_blocks_and_says_what_each_prints():
    from test_treadle_analysis_strategy import Fake, _strategy_answer

    ctx = context(listed=[judged("Brindle Beans")], competitors=[priced("Brindle Beans", tier(3.6))], share=SHARE)
    fake = Fake(_strategy_answer())
    generic_strategy.produce(ctx, model=fake)
    blocks = fake.calls[0]["user"]["blocks"]
    assert blocks["price"]["said"][0] == "The founder's price is £4 per coffee."
    assert blocks["cost"]["said"] == [generic_strategy.COST_UNMEASURED]
    assert blocks["difference"]["said"] == [generic_strategy.NO_DIFFERENCE]
    assert "cost leadership" in fake.calls[0]["system"]          # named only to be forbidden
    assert json.loads(fake.calls[0]["raw"])["venture"]


def test_the_strategy_sections_see_the_map_count_the_rivals_were_graded_from():
    for key in ("five_forces", "generic_strategy", "positioning", "analog_markets"):
        assert "competitor_count" in registry.OPTIONAL[key], key


def test_go_to_market_takes_a_strategy_label_out_of_its_link_and_prose():
    from test_treadle_analysis_strategy import Sequence, _full_context, _gtm_answer

    named = {**_gtm_answer(), "positioning_link": "A differentiation strategy runs through every P.",
             "narrative": "Cost leadership is the aim. Sell at markets."}
    fake = Sequence(named, named)
    section = go_to_market.produce(_full_context(), model=fake)
    assert "differentiation strategy" in fake.calls[1]["user"]["previous_answer_rejected"]
    assert section["data"]["positioning_link"] == go_to_market.LINK_FALLBACK
    assert section["narrative"] == "Sell at markets."


def test_a_positioning_field_that_names_a_strategy_is_refused():
    import pytest

    from packs.market_research_next.analysis import base
    from test_treadle_analysis_strategy import Fake, _full_context, _positioning_answer

    named = _positioning_answer(category={"text": "cost leadership coffee cart", "from": ["prep"]})
    with pytest.raises(base.AnalysisError, match="category"):
        positioning.produce(_full_context(), model=Fake(named))


def test_a_proof_quote_from_an_unverified_claim_proves_nothing():
    from test_treadle_analysis_strategy import Fake, _full_context, _positioning_answer

    context = _full_context()
    context["differentiators"] = {**context["differentiators"], "narrative": "n.", "findings": [
        "The claim that it is the only rota app built for one site is not verified.",
        "It is the only rota app", "built for a single site."]}
    for quote in ("the only rota app built for one site", "the only rota app built for a single site"):
        field = {"text": "is made for one site", "from": ["differentiators"], "proven": True, "proof_quote": quote}
        data = positioning.produce(context, model=Fake(_positioning_answer(key_differentiator=field)))["data"]
        assert data["fields"]["key_differentiator"]["proven"] is False, quote


def test_a_whole_report_with_the_new_sections_renders():
    from treadle.run import Report

    from packs.market_research_next.render import render_html
    from test_treadle_analysis_strategy import Fake, _full_context, _gtm_answer

    context = _full_context()
    context["go_to_market"] = go_to_market.produce(context, model=Fake(_gtm_answer()))
    for thin in ("pricing", "sizing"):          # the shared fixture holds less than their pages need
        del context[thin]
    sections = [{"key": k, "status": "ok"} for k in ("five_forces", "generic_strategy", "positioning",
                                                     "go_to_market")]
    page = render_html(Report("market_research_next", context, {"sections": sections}))
    assert "Price and difference" in page and "Positioning statement" in page
    assert "Geoffrey Moore" in page and "Recommended strategy" not in page


def test_a_denial_anywhere_before_it_or_an_answer_about_customers_is_not_the_claim():
    assert _said("cheaper than the big chains", description="We're not really cheaper than the big chains.") is None
    assert _said("cheaper than the big chains",
                 description="Nobody is cheaper than the big chains, but we are.") is None
    assert _said("beans roasted daily in house", description="A cart.",
                 customers="Customers want beans roasted daily in house.") is None
    assert _said("beans roasted daily in house", description="A cart.",
                 business_model="£3 a cup, beans roasted daily in house.") == \
        {"said": "£3 a cup, beans roasted daily in house.", "in": "business_model"}
