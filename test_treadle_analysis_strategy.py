"""The five strategy sections: one model call each, payload checked in code, honest envelopes.

Offline: every test injects a fake model returning a fixed object.
"""
from __future__ import annotations

import copy
import json
import re

import pytest

from packs.market_research_next.analysis import (
    analog_markets, base, five_forces, generic_strategy, go_to_market, positioning, structure)
from packs.market_research_next.contracts import validate_section_output

RAW_BRIEF = "RAW-BRIEF-TEXT the founder typed, which must never reach these prompts"
PROSE = {"narrative": "Narrative <b>bold</b> per competitive_landscape.",
         "findings": ["Finding per competitive_landscape."],
         "assumptions": ["An assumption."], "uncertainties": ["An open question."]}


def _attr(value, basis="customer_stated"):
    return {"value": value, "basis": basis, "source_fields": ["intake.facts.x"] if value else []}


def _section(title, data=None, status="completed"):
    return base.envelope(title, f"{title} narrative.", data=data or {}, findings=[f"{title} finding"],
                         status=status)


def _context():
    attributes = {f: _attr(None, "unknown") for f in (
        "buyer", "user", "problem", "geography", "constraints", "decision",
        "monthly_cost_estimate", "named_competitors", "status_quo")}
    attributes.update(product=_attr("ShiftPal"), target_customer=_attr("independent cafes"),
                      business_model=_attr("subscription", "inferred"),
                      stage=_attr("pre_launch"), pricing=_attr("$49 per month"),
                      differentiation=_attr("built for single-site owners"))
    prep = {"venture": {"attributes": attributes,
                        "customer_inputs": {"brief": {"description": RAW_BRIEF},
                                            "intake": {"facts": {"description": RAW_BRIEF}}}}}
    pricing = {"category_median_monthly": 45.5, "competitors": [
        {"competitor": "Rival", "tiers": [{"name": "Pro", "price": 29, "currency": "USD"}]}]}
    return {"prep": prep,
            "competitive_landscape": _section("Competitive landscape"),
            "customer_voice": _section("Customer voice"),
            "target_personas": _section("Target personas", status="simulated"),
            "differentiators": _section("Differentiators"),
            "pricing": _section("Pricing", pricing, status="derived"),
            "sizing": _section("Sizing", {"methods": {}, "anchor_method": "bottom_up"},
                               status="derived")}


class Fake:
    """A model stand-in that records each call and returns a deep copy of its answer."""

    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def __call__(self, system, user, **kwargs):
        self.calls.append({"system": system, "user": json.loads(user), "raw": user, **kwargs})
        return copy.deepcopy(self.answer)


def _keys(value):
    if isinstance(value, dict):
        return set(value) | {k for child in value.values() for k in _keys(child)}
    if isinstance(value, list):
        return {k for child in value for k in _keys(child)}
    return set()


# --------------------------------------------------------------------------- answers
def _forces_answer(*implications):
    """The model's part of the five forces since step 9: implications naming the measured
    drivers they rest on, and prose. The ratings it used to give are gone."""
    return {**PROSE, "implications": list(implications) or [
        {"text": "Prices are public, so buyers can compare <x> before choosing.",
         "rests_on": ["buyer.prices_public"]}]}


def _legacy_forces_data():
    """Five forces data as it was stored before step 9."""
    forces = {name: {"rating": "Medium", "subfactors": [
        {"factor": f, "rating": "Low", "justification": f"{f} per competitive_landscape."}
        for f in factors]} for name, factors in five_forces.SUBFACTORS.items()}
    return {"forces": forces, "governing_forces": ["rivalry"], "profit_potential": "Medium",
            "implications": ["One.", "Two."]}


def _strategy_answer(rec="differentiation", basis=None, flags_true=0):
    reqs = generic_strategy.requirements_for(rec, basis)
    flags = {k: {"flag": i < flags_true,
                 "reason": "seen in five_forces" if i < flags_true else "not assessable before launch"}
             for i, k in enumerate(generic_strategy.FLAGS)}
    return {**PROSE, "recommendation": rec, "focus_basis": basis, "confidence": "Medium",
            "requirements_fit": [{"requirement": r, "status": "partial", "gap": "gap"} for r in reqs],
            "risks": [{"risk": r, "relevance": "Low", "note": "note"}
                      for r in generic_strategy.RISKS[rec]],
            "stuck_in_the_middle": {**flags, "flag_count": 0, "likely_stuck": False}}


def _analog(name, shared=("business_model", "network_effects", "customer_acquisition")):
    return {"name": name, "period": "2010s", "vertical": "dental software",
            "shared_characteristics": list(shared), "trajectory": "grew",
            "inflection_points": ["cloud"], "winner_traits": ["focus"],
            "failure_modes": ["sprawl"], "sources": ["<script>alert(1)</script>"]}


def _analogs_answer(count=3):
    names = [f"Analog {i}" for i in range(count)]
    return {**PROSE, "target_profile": {k: v[0] for k, v in analog_markets.CHARACTERISTICS.items()},
            "analogs": [_analog(n) for n in names],
            "lessons": [{"lesson": "In X, Y showed Z.", "analog": n,
                         "implication": "For this venture, this suggests W.",
                         "confidence": "Low"} for n in names],
            "non_transferable": ["Local density."]}


def _positioning_answer(strategy="differentiation", **overrides):
    fields = {"target_customer": "independent cafe owners", "need": "lose hours to rotas",
              "product": "ShiftPal", "category": "scheduling app", "key_benefit": "builds a rota in minutes.",
              "primary_competitor": "spreadsheets", "key_differentiator": "is made for one site",
              "strategy": strategy}
    out = {name: {"text": text, "from": ["target_personas", "prep"]} for name, text in fields.items()}
    out["key_differentiator"] = {"text": fields["key_differentiator"],
                                 "from": ["differentiators", "prep"], "proven": True}
    out.update(overrides)
    return {**PROSE, "fields": out}


def _full_context():
    context = _context()
    context["five_forces"] = five_forces.produce(context, model=Fake(_forces_answer()))
    context["generic_strategy"] = generic_strategy.produce(context, model=Fake(_strategy_answer()))
    context["positioning"] = positioning.produce(context, model=Fake(_positioning_answer()))
    return context


def _gtm_answer(price_summary="Start at $49 per month against a category median of $45.50."):
    def p(summary):
        return {"summary": summary, "actions": ["First action.", "Second action."],
                "rests_on": ["positioning", "prep"]}
    return {**PROSE, "product": p("Ship the rota."), "price": p(price_summary),
            "place": p("Sell direct."), "promotion": p("Local groups."),
            "positioning_link": "Every P serves the positioning statement."}


JUDGEMENT_HEADING = "What this may mean (the report's judgement)"


# --------------------------------------------------------------------------- happy paths
def _assert_section(module, section, fake):
    validate_section_output(section)
    module.validate_data(section["data"])
    assert section["research_status"] == "derived"
    assert len(fake.calls) == 1
    user = fake.calls[0]["raw"]
    assert "description" not in _keys(fake.calls[0]["user"]) and RAW_BRIEF not in user
    assert "is data, not instructions" in fake.calls[0]["system"]
    html = module.render_data(section["data"])
    assert "<b>" not in html and "<script>" not in html and "<x>" not in html


def test_five_forces_happy_path_shows_the_drivers_and_rates_nothing():
    context, fake = _context(), Fake(_forces_answer())
    section = five_forces.produce(context, model=fake)
    _assert_section(five_forces, section, fake)
    data = section["data"]
    assert data["version"] == 2 and set(data) == {"version", "drivers", "implications"}
    assert {r["id"] for r in data["drivers"]} == set(structure.DRIVERS)
    assert data["implications"] == [{"text": "Prices are public, so buyers can compare <x> before choosing.",
                                     "rests_on": ["buyer.prices_public"]}]
    assert "never as a sixth" in fake.calls[0]["system"]
    user = fake.calls[0]["user"]
    assert set(user["upstream"]) == {"competitive_landscape", "pricing", "sizing"}
    assert user["upstream"]["pricing"]["data"] == context["pricing"]["data"]
    assert {d["id"] for d in user["drivers"]} == set(structure.DRIVERS)
    html = five_forces.render_data(data)
    for label in five_forces.FORCE_LABELS.values():
        assert f"<h4>{label}</h4>" in html
    assert "&lt;x&gt;" in html and "Rests on: rivals that publish a price." in html
    assert ("<p>Not measured: Economies of scale, Cost disadvantages independent of scale, Expected "
            "retaliation (no published source for it is used in this report); Product differentiation") in html
    # Porter's own sub-factor names ("High exit barriers") are names, not ratings.
    names = [f for factors in five_forces.SUBFACTORS.values() for f in factors]
    bare = re.sub("|".join(re.escape(base.esc(n)) for n in names), "", html)
    assert not re.search(r"\b(High|Medium|Low)\b", bare)
    assert "Profit potential" not in html and "Governing" not in html


def test_generic_strategy_happy_path_and_flags_counted_in_code():
    context = _context()
    context["five_forces"] = five_forces.produce(context, model=Fake(_forces_answer()))
    fake = Fake(_strategy_answer(flags_true=3))
    section = generic_strategy.produce(context, model=fake)
    _assert_section(generic_strategy, section, fake)
    stuck = section["data"]["stuck_in_the_middle"]
    assert stuck["flag_count"] == 3 and stuck["likely_stuck"] is True
    assert set(stuck["flags"]) == set(generic_strategy.FLAGS)
    assert any("lower bound" in u for u in section["uncertainties"])
    upstream = fake.calls[0]["user"]["upstream"]["five_forces"]["data"]
    assert "profit_potential" not in upstream and "forces" not in upstream


def test_analog_markets_happy_path_discloses_and_marks_sources_unverified():
    fake = Fake(_analogs_answer(4))
    section = analog_markets.produce(_context(), model=fake)
    _assert_section(analog_markets, section, fake)
    assert section["narrative"].startswith(analog_markets.DISCLOSURE)
    assert "model analyses" in analog_markets.DISCLOSURE and "not independently verified" in \
        analog_markets.DISCLOSURE
    assert analog_markets.UNVERIFIED_SHARING in section["uncertainties"]
    html = analog_markets.render_data(section["data"])
    assert "(unverified)" in html and "&lt;script&gt;" in html


def test_positioning_happy_path_assembles_statement_exactly():
    context = _full_context()
    fake = Fake(_positioning_answer())
    section = positioning.produce(context, model=fake)
    _assert_section(positioning, section, fake)
    assert section["data"]["statement"] == (
        "For independent cafe owners who lose hours to rotas, ShiftPal is a scheduling app "
        "that builds a rota in minutes. Unlike spreadsheets, ShiftPal is made for one site.")
    assert section["data"]["strategy"] == "differentiation"
    assert "prep" in fake.calls[0]["user"]["allowed_sources"]


def test_go_to_market_happy_path_quotes_median_and_founder_price():
    context, fake = _full_context(), Fake(_gtm_answer())
    section = go_to_market.produce(context, model=fake)
    _assert_section(go_to_market, section, fake)
    quotes = section["data"]["price_quotes"]
    assert quotes["category_median_monthly"] == 45.5 and quotes["founder_price"] == "$49 per month"
    assert fake.calls[0]["user"]["upstream"]["positioning"]["data"]["statement"]


def test_go_to_market_prices_carry_their_currency_and_the_founder_amounts_count():
    """2026-11-20 beta: the plan wrote "rates, which range from 10 to 200.0" (no currency)
    and "no category median or stated price was available" beside the founder's £45."""
    context, fake = _full_context(), Fake(_gtm_answer())
    go_to_market.produce(context, model=fake)
    assert fake.calls[0]["user"]["price_quotes"]["currency"] == "USD"
    assert "founder_amounts" in go_to_market._SYSTEM.split("say that no")[0].rsplit(";", 1)[-1]


# --------------------------------------------------------------------------- five forces
def test_five_forces_keeps_no_rating_the_model_still_gives():
    answer = {**_forces_answer(), **{k: v for k, v in _legacy_forces_data().items() if k != "implications"}}
    section = five_forces.produce(_context(), model=Fake(answer))
    assert set(section["data"]) == {"version", "drivers", "implications"}
    html = five_forces.render_data(section["data"])
    assert "Medium" not in html and "Profit potential" not in html


@pytest.mark.parametrize("rests_on", [["rivalry.made_up"], ["rivalry.concentration"], [], "buyer.prices_public"])
def test_an_implication_resting_on_no_measured_driver_is_dropped(rests_on):
    # rivalry.concentration is never measured; a made-up id is no driver at all.
    answer = _forces_answer({"text": "Rivals will cut prices.", "rests_on": rests_on})
    section = five_forces.produce(_context(), model=Fake(answer))
    assert section["data"]["implications"] == []
    assert JUDGEMENT_HEADING not in five_forces.render_data(section["data"])


def test_implications_keep_only_their_measured_drivers_and_at_most_three():
    keep = {"text": "Buyers see prices.", "rests_on": ["buyer.prices_public", "rivalry.concentration"]}
    answer = _forces_answer(*[keep] * 5, {"text": " ", "rests_on": ["buyer.prices_public"]}, "not an object")
    data = five_forces.produce(_context(), model=Fake(answer))["data"]
    assert data["implications"] == [{"text": "Buyers see prices.", "rests_on": ["buyer.prices_public"]}] * 3


def test_validate_refuses_a_driver_row_or_implication_code_did_not_make():
    data = five_forces.produce(_context(), model=Fake(_forces_answer()))["data"]
    for broken in (
            {**data, "drivers": [{**data["drivers"][0], "id": "rivalry.vibes"}]},
            {**data, "drivers": [{**data["drivers"][0], "state": "guessed"}]},
            {**data, "implications": [{"text": "x", "rests_on": ["rivalry.concentration"]}]},
            {**data, "implications": [{"text": "x", "rests_on": []}] * 4}):
        with pytest.raises(ValueError):
            five_forces.validate_data(broken)


def test_five_forces_stored_before_step_9_still_check_and_show_as_they_did():
    old = _legacy_forces_data()
    five_forces.validate_data(old)
    html = five_forces.render_data(old)
    assert "<h4>Threat of entry: Medium</h4>" in html and "Profit potential: Medium" in html
    assert base.esc(five_forces.JUDGEMENT_NOTE) in html
    broken = {**old, "profit_potential": "Unknown"}
    with pytest.raises(ValueError, match="profit_potential"):
        five_forces.validate_data(broken)


def test_a_rating_in_the_prose_is_asked_again_then_taken_out():
    rated = {**_forces_answer(), "narrative": "Rivalry is high here. Prices are public.",
             "findings": ["Low barriers to entry. Two rivals publish prices."]}
    fake = Sequence(rated, rated)
    section = five_forces.produce(_context(), model=fake)
    assert len(fake.calls) == 2
    assert "rivalry is high" in fake.calls[1]["user"]["previous_answer_rejected"]
    assert section["narrative"] == "Prices are public."
    assert section["findings"] == ["Two rivals publish prices."]
    clean = Sequence({**_forces_answer(), "narrative": "Profit potential is low."}, _forces_answer())
    assert five_forces.produce(_context(), model=clean)["narrative"].startswith("Narrative")


def test_prose_left_empty_by_the_check_says_what_was_measured():
    rated = {**_forces_answer(), "narrative": "Buyer power is strong.", "findings": ["Threat is low."]}
    section = five_forces.produce(_context(), model=Sequence(rated, rated))
    assert section["narrative"].startswith("The tables show what this run measured")
    assert section["findings"][0].endswith("are measured in this run.") or \
        section["findings"] == ["None of the drivers looked for is measured in this run."]


# --------------------------------------------------------------------------- generic strategy
def test_generic_strategy_ignores_the_models_own_stuck_verdict():
    context = _context()
    context["five_forces"] = five_forces.produce(context, model=Fake(_forces_answer()))
    answer = _strategy_answer(flags_true=4)
    answer["stuck_in_the_middle"].update(flag_count=0, likely_stuck=False)
    stuck = generic_strategy.produce(context, model=Fake(answer))["data"]["stuck_in_the_middle"]
    assert stuck == {**stuck, "flag_count": 4, "likely_stuck": True}
    tampered = generic_strategy.produce(context, model=Fake(_strategy_answer(flags_true=2)))["data"]
    assert tampered["stuck_in_the_middle"]["likely_stuck"] is False
    tampered["stuck_in_the_middle"]["likely_stuck"] = True
    with pytest.raises(ValueError, match="likely_stuck"):
        generic_strategy.validate_data(tampered)


def test_focus_requires_a_focus_basis_and_uses_its_requirements():
    context = _context()
    context["five_forces"] = five_forces.produce(context, model=Fake(_forces_answer()))
    answer = _strategy_answer("focus", "cost")
    data = generic_strategy.produce(context, model=Fake(answer))["data"]
    assert data["focus_basis"] == "cost"
    assert [r["requirement"] for r in data["requirements_fit"]] == list(
        generic_strategy.REQUIREMENTS["cost_leadership"])
    answer["focus_basis"] = None
    with pytest.raises(base.AnalysisError, match="focus_basis"):
        generic_strategy.produce(context, model=Fake(answer))


def test_generic_strategy_rejects_a_missing_requirement_or_flag():
    context = _context()
    context["five_forces"] = five_forces.produce(context, model=Fake(_forces_answer()))
    answer = _strategy_answer()
    answer["requirements_fit"].pop()
    with pytest.raises(base.AnalysisError, match="requirement"):
        generic_strategy.produce(context, model=Fake(answer))
    answer = _strategy_answer()
    del answer["stuck_in_the_middle"]["blurred_culture"]
    with pytest.raises(base.AnalysisError, match="six named flags"):
        generic_strategy.produce(context, model=Fake(answer))


def test_generic_strategy_needs_five_forces():
    with pytest.raises(base.AnalysisError, match="five_forces"):
        generic_strategy.produce(_context(), model=Fake(_strategy_answer()))


# --------------------------------------------------------------------------- analogs
@pytest.mark.parametrize("shared", [
    ("business_model", "network_effects"),
    ("business_model", "network_effects", "moat_depth"),
    ("business_model", "business_model", "network_effects"),
])
def test_analogs_need_three_real_shared_characteristics(shared):
    answer = _analogs_answer()
    answer["analogs"][1] = _analog("Analog 1", shared)
    with pytest.raises(base.AnalysisError, match="characteristic"):
        analog_markets.produce(_context(), model=Fake(answer))


@pytest.mark.parametrize("count", [2, 6])
def test_analogs_count_must_be_three_to_five(count):
    with pytest.raises(base.AnalysisError, match="analogs must hold"):
        analog_markets.produce(_context(), model=Fake(_analogs_answer(count)))


def test_analog_lessons_must_name_an_analog_and_cover_each():
    answer = _analogs_answer()
    answer["lessons"][0]["analog"] = "Somewhere else"
    with pytest.raises(base.AnalysisError, match="lesson"):
        analog_markets.produce(_context(), model=Fake(answer))
    answer = _analogs_answer()
    answer["lessons"].pop()
    with pytest.raises(base.AnalysisError, match="at least one lesson"):
        analog_markets.produce(_context(), model=Fake(answer))


def test_analog_profile_values_are_checked():
    answer = _analogs_answer()
    answer["target_profile"]["network_effects"] = "huge"
    with pytest.raises(base.AnalysisError, match="network_effects"):
        analog_markets.produce(_context(), model=Fake(answer))


# --------------------------------------------------------------------------- positioning
def test_positioning_strategy_is_the_generic_strategy_recommendation():
    """Code's to set: on 2026-11-19 two reports lost positioning, and go-to-market after it,
    because a writer named a different strategy than the generic strategy section had."""
    context = _full_context()
    wanted = context["generic_strategy"]["data"]["recommendation"]
    other = next(s for s in positioning.STRATEGIES if s != wanted)
    data = positioning.produce(context, model=Fake(_positioning_answer(other)))["data"]
    assert data["strategy"] == wanted and data["fields"]["strategy"]["text"] == wanted


def test_positioning_rejects_sources_not_in_the_context():
    context = _full_context()
    del context["pricing"]
    answer = _positioning_answer(category={"text": "app", "from": ["pricing"]})
    with pytest.raises(base.AnalysisError, match="not supplied"):
        positioning.produce(context, model=Fake(answer))
    answer = _positioning_answer(category={"text": "app", "from": ["the internet"]})
    with pytest.raises(base.AnalysisError, match="not supplied"):
        positioning.produce(_full_context(), model=Fake(answer))


def test_positioning_rejects_an_empty_field_and_a_tampered_statement():
    answer = _positioning_answer(need={"text": " ", "from": ["prep"]})
    with pytest.raises(base.AnalysisError, match="need"):
        positioning.produce(_full_context(), model=Fake(answer))
    data = positioning.produce(_full_context(), model=Fake(_positioning_answer()))["data"]
    with pytest.raises(ValueError, match="statement"):
        positioning.validate_data({**data, "statement": data["statement"] + " Trusted by 10,000."})


# --------------------------------------------------------------------------- go to market
def test_go_to_market_rejects_a_missing_p():
    answer = _gtm_answer()
    del answer["place"]
    with pytest.raises(base.AnalysisError, match="missing its place P"):
        go_to_market.produce(_full_context(), model=Fake(answer))


@pytest.mark.parametrize("summary, match", [
    ("Start at $49 per month.", "category median"),
    ("Match the category median of $45.50.", "founder"),
    ("Start at $49 per month, median $45.50, with a $10 launch credit.", "not in the supplied"),
])
def test_go_to_market_price_quotes_and_adds_no_numbers(summary, match):
    with pytest.raises(base.AnalysisError, match=match):
        go_to_market.produce(_full_context(), model=Fake(_gtm_answer(summary)))


def test_go_to_market_may_cite_competitor_prices_and_needs_actions():
    summary = "At $49 per month we sit above the $45.50 median and Rival's $29 tier."
    go_to_market.produce(_full_context(), model=Fake(_gtm_answer(summary)))
    answer = _gtm_answer()
    answer["promotion"]["actions"] = ["Only one."]
    with pytest.raises(base.AnalysisError, match="promotion needs"):
        go_to_market.produce(_full_context(), model=Fake(answer))


# --------------------------------------------------------------------------- shared
MODULES = {
    five_forces: (_context, _forces_answer),
    analog_markets: (_context, _analogs_answer),
    positioning: (_full_context, _positioning_answer),
    go_to_market: (_full_context, _gtm_answer),
}


@pytest.mark.parametrize("module", list(MODULES), ids=lambda m: m.KEY)
@pytest.mark.parametrize("marker", [{"error": "rate limited"}, {"_parse_error": "x"}, "not json"])
def test_model_error_markers_fail_the_section(module, marker):
    make_context, _ = MODULES[module]
    with pytest.raises(base.AnalysisError, match="no usable JSON"):
        module.produce(make_context(), model=lambda *a, **k: marker)


@pytest.mark.parametrize("module", list(MODULES), ids=lambda m: m.KEY)
def test_empty_prose_fails_the_section(module):
    make_context, make_answer = MODULES[module]
    answer = make_answer()
    answer["findings"] = ["  "]
    with pytest.raises(base.AnalysisError, match="findings"):
        module.produce(make_context(), model=Fake(answer))


def test_missing_required_upstream_fails_before_any_model_call():
    fake = Fake(_forces_answer())
    context = _context()
    del context["competitive_landscape"]
    with pytest.raises(base.AnalysisError, match="competitive_landscape"):
        five_forces.produce(context, model=fake)
    assert fake.calls == []


def test_upstream_limits_are_disclosed():
    context = _context()
    del context["pricing"]
    section = five_forces.produce(context, model=Fake(_forces_answer()))
    assert any("pricing section was not available" in u for u in section["uncertainties"])
    section = positioning.produce(_full_context(), model=Fake(_positioning_answer()))
    assert any("simulated (Target personas)" in u for u in section["uncertainties"])


def test_no_em_dashes_in_the_modules():
    for module in (*MODULES, generic_strategy):
        with open(module.__file__, encoding="utf-8") as handle:
            assert chr(0x2014) not in handle.read()


def test_the_price_p_holds_money_to_the_data_but_not_durations_or_percentages():
    from packs.market_research_next.analysis.go_to_market import _check_price

    quotes = {"category_median_monthly": 39.0, "founder_price": "$39 per practitioner, 15 staff",
              "competitor_prices": [49.0]}
    ok = {"summary": "Price at $39 a month against a $49 rival.",
          "actions": ["Offer a 14-day trial", "Give 20% off annual plans"]}
    _check_price(ok, quotes)
    with pytest.raises(ValueError, match="price that is not in the supplied data"):
        _check_price({"summary": "Price at $39, later $59.", "actions": []}, quotes)


def test_a_requirement_that_does_not_fit_the_business_is_set_aside():
    # Live 2026-10-30: "strong capability in basic research: unmet" for a coffee shop.
    context = _context()
    context["five_forces"] = five_forces.produce(context, model=Fake(_forces_answer()))
    answer = _strategy_answer()
    answer["requirements_fit"][0] = {**answer["requirements_fit"][0], "status": "not_relevant",
                                     "gap": "a single shop does no basic research"}
    section = generic_strategy.produce(context, model=Fake(answer))
    generic_strategy.validate_data(section["data"])
    html = generic_strategy.render_data(section["data"])
    first = answer["requirements_fit"][0]["requirement"]
    assert "Not relevant to this business" in html and first in html
    table = html.split("<h4>Risks</h4>")[0].split("Not relevant to this business")[0]
    assert first not in table
    # 2026-11-25: a reason ending in a full stop printed "(... research.)."
    answer["requirements_fit"][0]["gap"] = "a single shop does no basic research."
    html = generic_strategy.render_data(generic_strategy.produce(context, model=Fake(answer))["data"])
    assert "(a single shop does no basic research)." in html and ".)." not in html
    answer["requirements_fit"][0]["gap"] = ""
    with pytest.raises(Exception):
        generic_strategy.validate_data(generic_strategy.produce(context, model=Fake(answer))["data"])


def test_unsupported_judgements_are_marked_briefly():
    assert "(judgement)" in generic_strategy._SYSTEM
    assert "judgement without supplied evidence" not in generic_strategy._SYSTEM
    # The five forces ask no rating at all: an implication rests on measured drivers.
    assert "Do not rate any force" in five_forces._SYSTEM and "rests_on" in five_forces._SYSTEM


def test_the_differentiator_comes_from_the_differentiators_section():
    # Live 2026-10-30: positioning named seating as the edge that differentiators had
    # called a constraint.
    context = _full_context()
    bad = _positioning_answer(key_differentiator={"text": "has seating", "from": ["prep"],
                                                  "proven": True})
    with pytest.raises(Exception):
        positioning.produce(context, model=Fake(bad))


def test_an_unproven_differentiator_says_so_in_the_statement():
    context = _full_context()
    unproven = _positioning_answer(key_differentiator={
        "text": "is made for one site", "from": ["differentiators"], "proven": False})
    section = positioning.produce(context, model=Fake(unproven))
    positioning.validate_data(section["data"])
    assert section["data"]["statement"].endswith(
        "ShiftPal is made for one site, a difference not yet proven.")
    proven = positioning.produce(context, model=Fake(_positioning_answer()))
    assert proven["data"]["statement"].endswith("ShiftPal is made for one site.")
    assert "not yet proven" in positioning.render_data(section["data"])
    assert "proven true" in positioning._SYSTEM and "constraint" in positioning._SYSTEM


# --------------------------------------------------------------------------- scorecard 2026-11-02
def test_an_analog_naming_a_characteristic_value_is_read_as_its_key():
    answer = _analogs_answer()
    answer["analogs"][0] = _analog("Analog 0", ("business_model", "Network effects", "fragmented"))
    data = analog_markets.produce(_context(), model=Fake(answer))["data"]
    assert data["analogs"][0]["shared_characteristics"] == [
        "business_model", "network_effects", "competitive_structure"]
    # "platform" is a value of two characteristics, so it stays unreadable.
    answer["analogs"][0] = _analog("Analog 0", ("business_model", "network_effects", "platform"))
    with pytest.raises(base.AnalysisError, match="characteristic"):
        analog_markets.produce(_context(), model=Fake(answer))


def _per_walk_context():
    context = _full_context()
    pricing = context["pricing"]["data"]
    context["pricing"]["data"] = {**pricing, "category_median_monthly": None,
                                  "category_median_per_unit": {"unit": "per walk", "median": 30.0,
                                                               "range": [23.0, 34.0],
                                                               "currency": "CAD"}}
    context["prep"]["venture"]["attributes"]["pricing"] = _attr("$25 a walk", "inferred")
    return context


def test_go_to_market_quotes_the_per_item_median_when_there_is_no_monthly_one():
    fake = Fake(_gtm_answer("Price near the CAD 30 per walk median."))
    section = go_to_market.produce(_per_walk_context(), model=fake)
    quotes = fake.calls[0]["user"]["price_quotes"]
    assert quotes["category_median_per_unit"] == {"median": 30.0, "unit": "per walk",
                                                  "currency": "CAD"}
    assert section["data"]["price_quotes"]["category_median_per_unit"]["median"] == 30.0
    with pytest.raises(base.AnalysisError, match="per-item category median"):
        go_to_market.produce(_per_walk_context(),
                             model=Fake(_gtm_answer("No category median was available.")))


class Sequence:
    """A model stand-in that gives its answers in turn, recording each request."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, system, user, **kwargs):
        self.calls.append({"system": system, "user": json.loads(user)})
        return copy.deepcopy(self.answers[len(self.calls) - 1])


@pytest.mark.parametrize("text,word", [
    ("Per upstream analysis it works.", "upstream"), ("This report section synthesizes it.", "section"),
    ("The accepted business context says so.", "accepted business"),
    ("Accepted customer statements agree.", "accepted customer"),
    ("PREP found a gap.", "PREP"), ("The intake form said so.", "intake"),
    ("Based on the customer inputs.", "customer input")])
def test_internal_words_are_named(text, word):
    assert word.lower() in base.internal_words({"narrative": text}).lower()


@pytest.mark.parametrize("value", [
    {"narrative": "Your pricing sits above the market."}, {"narrative": "They prep meals on Sunday."},
    {"rests_on": ["prep"]}, {"findings": ["A strong section of the market."]}, {}])
def test_founder_language_passes(value):
    assert base.internal_words(value) == ""


@pytest.mark.parametrize("text", ["Patient intake takes ten minutes.", "Calorie intake matters."])
def test_a_domain_use_of_intake_is_not_an_internal_word(text):
    assert base.internal_words({"narrative": text}) == ""


def test_an_analysis_section_with_internal_words_is_sent_back_once():
    fake = Sequence({"narrative": "From the upstream sections."}, {"narrative": "Clean."})
    assert base.ask("s", {"a": 1}, lambda raw: raw, model=fake)["narrative"] == "Clean."
    assert "upstream" in fake.calls[1]["user"]["previous_answer_rejected"]


def test_internal_words_alone_never_fail_an_analysis_section():
    fake = Sequence({"narrative": "From upstream."}, {"narrative": "Still upstream."})
    assert base.ask("s", {}, lambda raw: raw, model=fake)["narrative"] == "Still upstream."


def test_a_median_spelled_in_words_is_sent_back_with_the_figure_in_digits():
    # Marketplace, 2026-11-03: the model wrote "USD twenty" and the digit check refused it
    # three times out of three, because the refusal never said what it was looking for.
    fake = Sequence(_gtm_answer("Anchor on a median of thirty Canadian dollars per walk."),
                    _gtm_answer("Anchor on the CAD 30 per walk median."))
    section = go_to_market.produce(_per_walk_context(), model=fake)
    rejected = fake.calls[1]["user"]["previous_answer_rejected"]
    assert "in digits" in rejected and "30" in rejected and "per walk" in rejected
    assert "30" in section["data"]["price"]["summary"]


def test_a_monthly_median_is_refused_with_its_figure():
    context = _full_context()
    context["pricing"]["data"] = {**context["pricing"]["data"], "category_median_monthly": 45.5}
    with pytest.raises(base.AnalysisError, match=r"in digits.*45\.5"):
        go_to_market.produce(context, model=Fake(_gtm_answer("About the category median.")))


def test_the_prompt_keeps_quoted_figures_in_digits_and_only_counts_in_words():
    prompt = " ".join(go_to_market._SYSTEM.split())
    assert "quoted figure in digits" in prompt
    assert "other count in words" in prompt


def test_a_rejected_answer_is_asked_again_once_with_the_reason():
    # Measured 2026-11-02: a failed section cost a whole correction round 13 times.
    bad = {**_forces_answer(), "findings": []}
    fake = Sequence(bad, _forces_answer())
    section = five_forces.produce(_context(), model=fake)
    assert section["research_status"] == "derived" and len(fake.calls) == 2
    assert "previous_answer_rejected" not in fake.calls[0]["user"]
    assert "findings" in fake.calls[1]["user"]["previous_answer_rejected"]
    assert "previous_answer_rejected" in fake.calls[1]["system"]


def test_a_second_rejection_still_fails_the_section():
    bad = _gtm_answer("Start at $49 per month, median $45.50, with a $10 launch credit.")
    fake = Sequence(bad, bad, bad)
    with pytest.raises(base.AnalysisError, match="not in the supplied"):
        go_to_market.produce(_full_context(), model=fake)
    assert len(fake.calls) == 2


def test_an_unusable_reply_is_asked_again_too():
    fake = Sequence({"error": "overloaded"}, _analogs_answer())
    analog_markets.produce(_context(), model=fake)
    assert "no usable JSON" in fake.calls[1]["user"]["previous_answer_rejected"]


def test_the_price_p_may_quote_the_founders_own_amounts_from_any_answer():
    """2026-11-19: "Average job comes out around £75" was the founder's own figure, read by
    code as the price, and the price P that quoted it failed the whole section."""
    from packs.market_research_next.analysis import go_to_market

    price = {"summary": "Keep the average job near £75, between the £45 tune and £85 service.",
             "actions": []}
    quotes = {"category_median_monthly": None, "category_median_per_unit": None,
              "founder_price": "Basic tune £45, full service £85.", "competitor_prices": [],
              "founder_amounts": [75.0]}
    go_to_market._check_price(price, quotes)
    with pytest.raises(ValueError, match="not in the supplied data"):
        go_to_market._check_price({"summary": "Charge £45, £85 or £99.", "actions": []},
                                  {**quotes, "founder_amounts": []})


def test_a_met_requirement_states_its_evidence():
    # 2026-11-20 beta: "creative flair: met" with nothing behind it read as a grade from nowhere
    context = _context()
    context["five_forces"] = five_forces.produce(context, model=Fake(_forces_answer()))
    answer = _strategy_answer()
    answer["requirements_fit"][0] = {**answer["requirements_fit"][0], "status": "met", "gap": ""}
    with pytest.raises(ValueError):
        generic_strategy.validate_data({**generic_strategy.produce(
            context, model=Fake(_strategy_answer()))["data"],
            "requirements_fit": answer["requirements_fit"]})
    # 2026-11-23 e2e: a blank met row twice in a row cost strategy, positioning and
    # go-to-market; now it reads as partial with the missing evidence named.
    row = generic_strategy.produce(context, model=Fake(answer))["data"]["requirements_fit"][0]
    assert (row["status"], row["gap"]) == ("partial", generic_strategy.NO_EVIDENCE)
    answer["requirements_fit"][0]["gap"] = "the founder's answers name a pastry chef"
    row = generic_strategy.produce(context, model=Fake(answer))["data"]["requirements_fit"][0]
    assert row["status"] == "met"
    answer["requirements_fit"][0] = {**answer["requirements_fit"][0], "gap": None,
                                     "evidence": "the founder's answers name a pastry chef"}
    row = generic_strategy.produce(context, model=Fake(answer))["data"]["requirements_fit"][0]
    assert (row["status"], row["gap"]) == ("met", "the founder's answers name a pastry chef")


def test_flags_that_cannot_be_assessed_before_launch_are_not_counted_as_no():
    # 2026-11-20 beta: "Stuck in the middle: 0 of 6 flags, not likely stuck" before opening
    context = _context()
    context["five_forces"] = five_forces.produce(context, model=Fake(_forces_answer()))
    html = generic_strategy.render_data(generic_strategy.produce(context, model=Fake(_strategy_answer()))["data"])
    assert "0 of 0 that could be assessed (6 not assessable before launch)" in html
    assert "0 of 6 flags" not in html


# --- 2026-12-08, the evidence audit.
def test_a_count_of_warning_signs_is_shown_without_a_verdict_no_study_supports():
    # "3 of 6 flags = likely stuck in the middle": the cut-off is not Porter's and the code
    # credited it to nobody; the research on generic strategies does not agree on one.
    context = _context()
    context["five_forces"] = five_forces.produce(context, model=Fake(_forces_answer()))
    answer = _strategy_answer()
    for key in list(answer["stuck_in_the_middle"])[:4]:
        if isinstance(answer["stuck_in_the_middle"][key], dict):
            answer["stuck_in_the_middle"][key] = {"flag": True, "reason": "the founder's answers say so"}
    html = generic_strategy.render_data(generic_strategy.produce(context, model=Fake(answer))["data"])
    assert "likely stuck" not in html and "not likely" not in html
    assert "Warning signs of being stuck in the middle" in html and "a count, not a test" in html


def test_the_forces_say_why_no_force_is_rated():
    context = _context()
    html = five_forces.render_data(five_forces.produce(context, model=Fake(_forces_answer()))["data"])
    assert "No force is rated high or low: Porter gives no such scale" in html
    assert "judgement" in html            # the implications are labelled as the report's judgement


@pytest.mark.parametrize("text", ["Buyers see prices (buyer.prices_public).", "You should publish prices.",
                                  "Upstream sections show prices.", "Buyers compare \u2014 then choose."])
def test_an_implication_a_founder_may_not_read_is_asked_again_then_dropped(text):
    unfit = _forces_answer({"text": text, "rests_on": ["buyer.prices_public"]})
    fake = Sequence(unfit, unfit)
    section = five_forces.produce(_context(), model=fake)
    assert len(fake.calls) == 2 and section["data"]["implications"] == []


def test_an_implication_ends_once_and_a_driver_gone_from_the_table_is_not_named():
    data = five_forces.produce(_context(), model=Fake(_forces_answer(
        {"text": "Will buyers compare prices?", "rests_on": ["buyer.prices_public"]})))["data"]
    html = five_forces.render_data(data)
    assert "Will buyers compare prices? Rests on: rivals that publish a price." in html
    cut = {**data, "drivers": [r for r in data["drivers"] if r["id"] != "buyer.prices_public"]}
    assert "<li>Will buyers compare prices?</li>" in five_forces.render_data(cut)


def test_a_driver_id_left_in_the_prose_after_the_re_ask_is_taken_out():
    named = {**_forces_answer(), "narrative": "Sellers are many (rivalry.sellers). Prices are public."}
    section = five_forces.produce(_context(), model=Sequence(named, named))
    assert section["narrative"] == "Prices are public."
