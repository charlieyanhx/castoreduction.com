"""What the engine holds for the country a business is in, and what it says when it holds
nothing (packs/market_research_next/coverage.py). Every business here is made up."""
from __future__ import annotations

import pytest

from packs.market_research_next import coverage, research
from packs.market_research_next.analysis import trade_area, vat
from packs.market_research_next.print import disclosures
from test_treadle_trade_area import Tools


def business(country=None, currency=None, where="point", moves="customer", quantities=None, **facts):
    # A place comes with how far its customers are and where the survey found it on the map.
    record = {"ways": [{"moves": moves, "where": where, "names": ["Mill Lane, a town"], "source": "ticked",
                        **({"km": 2} if where == "point" else {})}],
              "currency": currency, "country": country, "spots": {"Mill Lane, a town": [45.5, -122.7]}}
    return {"prep": {"venture": {"attributes": {"product": {"value": "Coffee shop", "basis": "customer_stated"}},
                                 "customer_inputs": {"description": "A coffee shop.",
                                                     "intake": {"facts": facts, "reach": record,
                                                                **({"quantities": quantities} if quantities else {})}}}}}


def test_the_country_is_the_one_on_the_survey_record_and_nothing_else():
    assert coverage.country(business("de")) == "DE" and coverage.country(business("US")) == "US"
    assert coverage.country(business()) is None and coverage.country({}) is None
    assert coverage.country(business("Germany")) is None and coverage.country(business("ZZ")) is None


@pytest.mark.parametrize("country", ["DE", "IN", "CA", "AU", "JP"])
def test_a_business_in_a_country_with_no_area_data_is_not_run_through_the_us_census(country):
    # Anywhere that was not the UK was looked up in the United States census.
    tools = Tools()
    assert trade_area.figures(business(country), registry=tools) == [] and not tools.asked


def test_a_us_business_and_one_with_no_country_on_record_are_counted_as_before():
    for where in ("US", None):
        tools = Tools()
        found = trade_area.figures(business(where), registry=tools)
        assert [f["kind"] for f in found] == ["customer_count", "broader_spend"] and "tracts_in_catchment" in tools.asked


@pytest.mark.parametrize("country,offered", [("US", True), (None, True), ("DE", False), ("GB", False), ("IN", False)])
def test_tools_that_hold_one_countrys_data_are_offered_to_a_business_in_that_country(country, offered):
    tools = research.tools_for("market_size", business(country))
    assert ("acs_demographics" in tools) is offered and ("bls_cex_spend" in tools) is offered
    assert "geocode_address" in tools and "poi_competition" in tools            # these cover the world
    assert set(research._SEARCH_TOOLS) <= set(tools)
    assert research.tools_for("competitive_landscape", business(country)) == list(research._SEARCH_TOOLS)


def test_uk_tax_rules_are_for_a_business_in_the_uk():
    assert vat.applies(business("GB", "GBP"))
    assert vat.applies(business("GB", business_model="24 pounds a cut"))        # no sign written
    assert not vat.applies(business("IE", "EUR", business_model="£24 a cut for visitors from the north"))
    assert not vat.applies(business("EG", "EGP", business_model="£24 a cut"))   # another country's pound
    assert not vat.applies(business("US", "USD"))


def test_with_no_country_on_record_the_currency_then_the_founders_pound_sign_decides():
    assert vat.applies(business(None, "GBP"))
    assert vat.applies(business(business_model="£24 a cut")) and not vat.applies(business(business_model="$24 a cut"))


def test_a_business_over_the_uk_threshold_in_another_country_is_not_told_the_uk_rule():
    said = {"business_model": "£30 a cut, all in.", "success_target": "£150,000 a year in sales"}

    def read(currency):
        # The figures as the survey's reader types them, in the business's own pound.
        return [{"kind": "price", "amount": 30, "currency": currency, "per": "cut", "vat": "included",
                 "said": "£30 a cut, all in", "field": "business_model"},
                {"kind": "goal_sales", "amount": 150000, "currency": currency, "period": "year",
                 "said": "£150,000 a year in sales", "field": "success_target"}]

    assert any("£90,000" in t for t in vat.checks(business("GB", "GBP", quantities=read("GBP"), **said)))
    assert vat.checks(business("GI", "GIP", quantities=read("GIP"), **said)) == []


def test_what_is_not_held_for_a_country_is_said_plainly():
    told = coverage.limits(business("DE", "EUR"))
    assert len(told) == 3 and all("Germany" in t for t in told)
    assert "households" in told[0] and "tax" in told[1].lower() and "still trading" in told[2]
    assert chr(8212) not in " ".join(told)                  # no long dash in product copy
    # A business that sells across the country has no area to count in: the tax line, and
    # that no record of new businesses staying open is held (survival.py, 2026-12-10).
    assert len(coverage.limits(business("DE", "EUR", where="country", moves="goods"))) == 2
    assert [("tax" in t.lower()) for t in coverage.limits(business("US", "USD"))] == [True]
    assert coverage.limits(business("GB", "GBP")) == [] and coverage.limits(business()) == [] and coverage.limits({}) == []


def test_the_report_carries_the_statement_in_its_disclosures():
    items = dict(disclosures.sections(business("DE", "EUR"), has_map=False, test_brief=False))
    assert "Germany" in items[coverage.TITLE]
    assert coverage.TITLE not in dict(disclosures.sections(business("GB", "GBP"), has_map=False, test_brief=False))
    assert coverage.TITLE not in dict(disclosures.sections({}, has_map=False, test_brief=False))
