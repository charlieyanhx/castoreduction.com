"""The verdict compared the founder with a rival price the rival does not charge.

MEASURED 2026-11-20 across the six beta reports:

- clinic: "$24 a month dearer than Jane App's lowest plan, AI Scribe at $15". AI Scribe is
  an add-on; code picked the cheapest tier. Cliniko's "2 to 5 practitioners" is a flat
  $95, so the founder's $39 per practitioner is dearer from 3 practitioners, and no
  sentence said so.
- coffee: "Barista charges $4.50 to $5.00 for lattes", though the pricing section found
  no published Barista price.
- bike: Tyred.io's cheapest tier set against the founder's full service; a writer's
  choice, so the writers are told to match a tier by name or give the range.

Code now places the founder's price among a rival's plans, never only against the
cheapest, reads seat bands, and drops a sentence that names a rival with a price it does
not publish.
"""
from __future__ import annotations

from packs.market_research_next import compose
from packs.market_research_next.analysis import number_guard, pricing, rival_prices


def _tier(name, price, kind="plan", billing="monthly"):
    return {"name": name, "price": price, "monthly_price": price if billing == "monthly" else None,
            "currency": "USD", "billing_model": billing, "unit": None, "features": [],
            "kind": kind}


def _rival(name, *tiers, verified=True):
    return {"competitor": name, "verified": verified, "tiers": list(tiers)}


JANE = _rival("Jane App", _tier("Balance", 59), _tier("Practice", 79), _tier("Thrive", 99),
              _tier("AI Scribe", 15, kind="add_on"), _tier("Insurance Billing", 20, kind="add_on"))
CLINIKO = _rival("Cliniko", _tier("1 practitioner", 45), _tier("2 to 5 practitioners", 95),
                 _tier("6 to 8 practitioners", 145))


def test_an_add_on_is_never_the_plan_compared():
    told = " ".join(pricing._placed("Your price of $39 a month", 39, "$", JANE, per_seat=False))
    assert "AI Scribe" not in told and "Insurance Billing" not in told
    assert "Balance" in told and "cheaper" in told


def test_a_price_between_plans_names_the_plans_either_side():
    rival = _rival("Rival", _tier("Starter", 29), _tier("Team", 49), _tier("Scale", 99))
    told = " ".join(pricing._placed("Your price of $39 a month", 39, "$", rival, per_seat=False))
    assert "between" in told and "Starter" in told and "Team" in told
    assert "lowest plan" not in told


def test_a_seat_band_says_from_how_many_seats_the_founder_is_dearer():
    told = " ".join(pricing._placed("Your price of $39 a month", 39, "$", CLINIKO, per_seat=True))
    assert "2 to 5 practitioners" in told and "from 3" in told and "$117" in told


def test_the_extractor_is_asked_to_mark_add_ons():
    assert '"kind": "plan|add_on"' in pricing._SYSTEM
    tier = pricing._clean_tier({"name": "AI Scribe", "price": 15, "billing_model": "monthly",
                                "kind": "add_on"}, "Jane App", [])
    assert tier["kind"] == "add_on"
    assert pricing._clean_tier({"name": "X", "price": 1, "billing_model": "monthly"},
                               "Y", [])["kind"] == "plan"


CONTEXT = {"pricing": {"data": {"competitors": [
    _rival("Tyred.io Leeds", _tier("Standard Service", 49.99, billing="per_unit"),
           _tier("Essential Service", 99.99, billing="per_unit")),
    _rival("Barista", verified=False)], "category_median_monthly": None}}}


def test_a_sentence_naming_a_rival_keeps_only_prices_it_publishes():
    check = rival_prices.Check(CONTEXT, keys={85.0, 95.0})
    assert check.wrong("Barista charges $4.50 to $5.00 for lattes.") == [
        "Barista charges $4.50 to $5.00 for lattes."]
    assert check.wrong("Tyred.io charges £49.99 to £99.99, against the founder's £85.") == []
    assert check.wrong("Tyred.io charges £59 for a service.") != []
    assert check.wrong("The founder charges £85 for a full service.") == []
    # The gap between a published price and the founder's own is theirs to state.
    assert check.wrong("Tyred.io's essential tier is £14.99 dearer than this.") == []


def test_without_pricing_the_check_lets_everything_through():
    assert rival_prices.Check({}, keys=set()).wrong("Barista charges $4.50.") == []


def test_the_short_answer_is_sent_back_for_an_unpublished_rival_price():
    ask = {"market_size": {"base": None}, "open_questions": []}
    allowed = number_guard.Allowed({4.5, 5.0})
    raw = {"verdict": "Not enough evidence to judge", "headline": "Weekday demand is not yet measured.",
           "rationale": "Weekend sales show interest. Weekday trade is unknown.",
           "deciding_question": "Whether weekday trade matches the weekend.",
           "short_answer": "Barista charges $4.50 to $5.00 for lattes. Test the weekday trade."}
    try:
        compose.parse(raw, ask, allowed, rival_prices.Check(CONTEXT, keys=set()))
    except ValueError as exc:
        assert "Barista" in str(exc)
    else:
        raise AssertionError("the short answer kept a price Barista does not publish")


def test_writers_are_told_to_match_a_tier_or_give_the_range():
    from packs.market_research_next import author, writer_prompt
    # The author too, since phase 2: it writes the part on competition a reader is shown.
    for prompt in (writer_prompt.SYSTEM, compose._SYSTEM, author._SYSTEM):
        assert "same name" in prompt and "range" in prompt


def test_the_built_report_drops_unpublished_rival_prices_from_every_section():
    """2026-11-20 fresh runs: the writers never see pricing (landscape runs before it, the
    strategy sections take another path), so the check runs once more where every section
    is gathered."""
    from packs.market_research_next import document
    from treadle.run import Report

    pricing_data = {**CONTEXT["pricing"]["data"], "founder_comparison": [
        "Cliniko charges a flat $95 a month for 2 to 5 practitioners; at your price, 3 cost "
        "$117 a month, so you are dearer from 3."]}
    result = {"pricing": {"narrative": "", "data": pricing_data},
              "differentiators": {
                  "narrative": "Barista charges $4.50 for a latte. The shop is small.",
                  "findings": ["Tyred.io charges £49.99 to £99.99.", "Barista sells at $5.00."]},
              "five_forces": {"narrative": "From 3 practitioners the founder pays $117 a "
                                           "month against Barista's flat rate.", "data": {}}}
    doc = document.build(Report(type="market_research_next", result=result,
                                sections={"sections": [{"key": k} for k in result]}))
    shown = {s["key"]: s for p in doc["parts"] for s in p["sections"]}
    assert shown["differentiators"]["narrative"] == "The shop is small."
    assert shown["differentiators"]["findings"] == ["Tyred.io charges £49.99 to £99.99."]
    assert "$117" in shown["five_forces"]["narrative"]
