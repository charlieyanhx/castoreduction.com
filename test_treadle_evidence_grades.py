"""Evidence grades worked out in code from where a figure came from (step 10, 2026-12-11).

GRADE's four levels and its reasons for lowering one, adapted for business sources
(packs/market_research_next/analysis/evidence.py). Every business and figure here is made up.
"""
from __future__ import annotations

import pytest

from packs.market_research_next.analysis import evidence as E
from treadle import facts


def _figure(**kw) -> dict:
    return {"kind": "customer_count", "name": "Households", "value": 4200, "unit": "households",
            "geography": "Pinebrook", "source_url": None, "source_tool": None, **kw}


def test_a_census_table_a_tool_returned_is_high():
    grade = E.of_market_figure(_figure(source_tool="acs_income_distribution",
                                       source_url="https://data.census.gov/"))
    assert (grade.level, grade.origin.how, grade.origin.tier) == (E.HIGH, E.TABLE, facts.FILED)
    assert grade.words() == "High"


def test_a_count_code_made_over_the_business_area_is_a_table():
    grade = E.of_market_figure(_figure(trade_area=True, source_url="https://www.nomisweb.co.uk/"))
    assert grade.level == E.HIGH


def _read(**kw) -> dict:
    """A figure research.py kept because its value was on a page read in the run."""
    return _figure(retrieved_at="2026-12-01", **kw)


def test_an_official_page_read_is_the_record_itself_and_high():
    grade = E.of_market_figure(_read(source_url="https://www.stats.gov.uk/households"))
    assert (grade.level, grade.origin.how) == (E.HIGH, E.PAGE)


def test_an_unrecognised_site_read_once_is_low_and_says_both_reasons():
    grade = E.of_market_figure(_read(source_url="https://teafacts-example.net/uk"))
    assert grade.level == E.LOW
    assert grade.words() == "Low (a website whose standing is not known; one source only)"


def test_a_forum_or_a_storefront_falls_to_very_low_and_says_only_what_lowered_it():
    for url in ("https://www.reddit.com/r/tea", "https://www.marketdataforecast.com/tea"):
        grade = E.of_market_figure(_read(source_url=url))
        assert grade.level == E.VERY_LOW and "one source only" in grade.words()


def test_a_figure_with_no_mark_of_a_page_read_or_a_tool_is_a_search_result():
    for raw in (_figure(source_url="https://www.stats.gov.uk/x"),
                _figure(source_url="https://www.stats.gov.uk/x", source_tool="web_search"),
                _figure(source_url="https://www.stats.gov.uk/x", retrieved_at="")):
        grade = E.of_market_figure(raw)
        assert (grade.level, grade.origin.how) == (E.LOW, E.SNIPPET), raw


def test_a_stamp_before_the_check_was_made_strict_does_not_prove_a_page_read():
    grade = E.of_market_figure(_figure(source_url="https://www.ons.gov.uk/x", retrieved_at="2026-11-02"))
    assert (grade.level, grade.origin.how) == (E.LOW, E.SNIPPET)
    assert grade.words() == "Low (a search result, its page not opened)"


def test_a_company_relations_page_or_the_maps_wiki_is_not_the_record_itself():
    for url in ("https://ir.bigcorp-example.com/q3", "https://wiki.openstreetmap.org/x"):
        assert E.of_market_figure(_read(kind="market_value", source_url=url)).level == E.MODERATE, url


def test_a_tools_name_beside_another_address_is_the_writers_label_not_a_table():
    grade = E.of_market_figure(_read(source_url="https://teafacts-example.net/uk",
                                     source_tool="census_business_counts"))
    assert grade.origin.how == E.PAGE and grade.level == E.LOW


def test_other_figures_of_the_same_kind_never_count_as_a_second_source():
    first = _read(source_url="https://teafacts-example.net/uk")
    assert E.market_figures({"market_size": {"metrics": {"figures": [
        first, _read(source_url="https://www.ons.gov.uk/x")]}}})[0][1].level == E.LOW


def test_the_floor_holds_at_very_low():
    assert E.lowered(E.LOW, 7) == E.VERY_LOW
    assert E.lowered(E.HIGH, 0) == E.HIGH
    assert E.lowered(None, 2) is None


def _rival(**kw) -> dict:
    return {"competitor": "Ferngate Candles", "url": "https://ferngate-example.com/",
            "tiers": [{"name": "Jar", "price": 30.0, "currency": "USD"}], "source_urls": [],
            "source_domains": ["ferngate-example.com"], "confidence": "medium",
            "conflict": False, "verified": True, **kw}


def test_a_rivals_own_page_is_the_record_of_its_own_prices():
    grade = E.of_rival_prices(_rival())
    assert (grade.level, grade.origin.how) == (E.HIGH, E.PAGE)


def test_a_rival_price_read_on_someone_elses_page_is_one_source_of_some_standing():
    grade = E.of_rival_prices(_rival(source_domains=["shopcompare-example.com"]))
    assert grade.level == E.LOW


def test_a_rival_whose_prices_disagree_is_lowered_and_says_how():
    grade = E.of_rival_prices(_rival(conflict=True))
    assert grade.words() == "Moderate (two different prices found for the same item)"


def test_a_price_no_read_page_showed_is_graded_as_a_models_word():
    grade = E.of_rival_prices(_rival(verified=False, confidence="none", source_domains=[]))
    assert (grade.level, grade.origin.how) == (E.VERY_LOW, E.MODEL)
    assert E.of_rival_prices(_rival(verified="false")).origin.how == E.MODEL


def test_two_research_houses_are_one_source_for_a_rivals_price():
    grade = E.of_rival_prices(_rival(source_domains=["statista.com", "ibisworld.com"]))
    assert "one source only" in grade.words()


def test_a_tier_with_no_number_for_a_price_is_no_price():
    assert E.of_rival_prices(_rival(tiers=[{"name": "Jar", "price": ""}])) is None


def test_a_rival_with_no_price_has_no_price_grade():
    assert E.of_rival_prices(_rival(tiers=[], verified=False)) is None


def _priced(*competitors) -> dict:
    return {"pricing": {"data": {"competitors": list(competitors)}}}


def test_rival_prices_are_indirect_for_the_founders_price_and_one_rival_is_imprecise():
    one = E.of_price_claim(_priced(_rival()))
    assert one.level == E.LOW
    assert [r for r, _ in one.downgrades] == [E.INDIRECTNESS, E.IMPRECISION]
    two = E.of_price_claim(_priced(_rival(), _rival(competitor="Oakmere", url="https://oakmere-example.com/",
                                                    source_domains=["oakmere-example.com"])))
    assert two.level == E.MODERATE
    assert "rivals' prices, not what buyers would pay for this offer" in two.words()
    same_twice = E.of_price_claim(_priced(_rival(), _rival()))
    assert same_twice.level == E.LOW and "one rival's price confirmed" in same_twice.words()


def test_a_confirmed_price_outranks_an_unconfirmed_entry_for_the_same_rival():
    assert E.of_price_claim(_priced(_rival(verified=False), _rival())).level == E.LOW


def test_the_size_of_the_market_rests_on_what_the_sizing_used_and_its_weakest():
    census = _figure(source_tool="census_business_counts", source_url="https://www.census.gov/programs-surveys/cbp.html")
    mill = _read(kind="market_value", source_url="https://www.marketdataforecast.com/tea")
    stored = {"market_size": {"metrics": {"figures": [census, mill]}}}
    sized = lambda *urls: {**stored, "sizing": {"data": {"anchor_method": "top_down", "methods": {
        "top_down": {"tam": {"citations": [{"url": u} for u in urls]}}}}}}
    assert E.of_market_size(stored) is None
    assert E.of_market_size(sized(census["source_url"])).level == E.HIGH
    assert E.of_market_size(sized(census["source_url"], mill["source_url"])).level == E.VERY_LOW
    assert E.of_market_size(sized("https://nowhere-example.org/x")).origin.how == E.SNIPPET
    assert E.claims(stored, None)[-1]["words"] == "No published figure sized the market"


def test_the_price_claim_rests_only_on_confirmed_prices():
    unconfirmed = _rival(competitor="Oakmere", verified=False)
    assert E.of_price_claim(_priced(unconfirmed)) is None
    assert E.confirmed_rivals(_priced(_rival(), unconfirmed)) == 1


def test_no_rival_price_found_gives_no_price_grade():
    assert E.of_price_claim(_priced(_rival(tiers=[]))) is None
    assert E.of_price_claim({}) is None


def test_the_map_count_is_moderate_and_lower_when_the_map_stopped():
    assert E.of_rival_count({"competitor_count": {"data": {"count": 6, "count_is_floor": False}}}).level == E.MODERATE
    capped = E.of_rival_count({"competitor_count": {"data": {"count": 20, "count_is_floor": True}}})
    assert capped.level == E.LOW and "may be more" in capped.words()
    assert E.of_rival_count({}) is None
    unsaid = E.of_rival_count({"competitor_count": {"data": {"count": 4}}})
    assert unsaid.level == E.LOW and "not recorded" in unsaid.words()
    assert E.of_rival_count({"competitor_count": {"data": {"count": -3}}}) is None


def test_a_survival_rate_is_an_official_table_for_every_trade_so_indirect():
    held = {"label": "New businesses still open", "value": "78.2% after one year",
            "source": {"name": "Bureau of Labor Statistics", "url": "https://www.bls.gov/bdm/", "year": 2024}}
    grade = E.of_survival(held)
    assert grade.level == E.MODERATE and "every trade" in grade.words()


def test_the_founders_plan_figures_are_not_graded_and_are_said_not_to_be_checked():
    grade = E.of_founder_figure({"key": "price", "value": 34.0, "basis": "founder"})
    assert grade.level is None and grade.words() == "The founder's plan figure, not checked"
    assert grade.origin.tier == facts.STATED


def test_the_founders_expected_sales_are_a_claim_about_the_market_at_the_lowest():
    assert E.of_founder_figure({"key": "starting_volume_month", "value": 40}).level == E.VERY_LOW


def test_a_reason_that_finds_the_grade_at_the_floor_is_not_said():
    grade = E.graded(E.Origin(facts.INFERRED, E.MODEL), (E.IMPRECISION, "one source only", 1))
    assert grade.words() == "Very low (not shown on any page read)"
    assert E.weakest([E.graded(E.Origin(facts.FILED, E.TABLE)), grade]) is grade


def test_a_malformed_stored_report_is_graded_as_having_nothing():
    for broken in ({"market_size": "x"}, {"pricing": "x"}, {"competitor_count": "x"},
                   {"market_size": {"metrics": {"figures": 5}}}, {"pricing": {"data": {"competitors": ["x", 3]}}}):
        assert E.market_figures(broken) == [] and E.rivals_priced(broken) == []
        assert E.of_rival_count(broken) is None and E.of_price_claim(broken) is None
    assert E.of_rival_prices(_rival(tiers=5)) is None
    assert E.of_demand({"rung": ["paid"]}).level is None
    assert E.of_founder_figure({"key": ["price"]}).level is None
    assert E.of_market_figure("x").origin.how == E.SNIPPET


def test_an_origin_uses_the_tier_words_and_no_other():
    with pytest.raises(ValueError):
        E.Origin("believed", E.PAGE)
    with pytest.raises(ValueError):
        E.Origin(facts.OBSERVED, "rumour")


def test_every_printed_word_keeps_the_house_rules():
    from packs.market_research_next.analysis.base import second_person

    words = [E.LEGEND, *E._STANDING_WORDS.values(), E.RIVALS_NOT_BUYERS, E.ONE_SOURCE, E.PRICES_DISAGREE,
             E.ONE_RIVAL, E.MAP_STOPPED, E.MAP_MAY_HAVE_STOPPED, E.EVERY_TRADE, E.FROM_KNOWN,
             E.NOT_ESTABLISHED, E.PLAN_FIGURE, E.PLAN_FIGURES, *E.START_WORDS.values(),
             E._NO_RIVAL_PRICE, E._NO_MARKET_FIGURE, E._NO_COUNT,
             *(row[k] for row in E.claims({}, None) for k in ("claim", "rests_on", "words", "role"))]
    for text in words:
        assert "—" not in text and "_" not in text
        assert not second_person({"narrative": text})
    assert "GRADE" in E.LEGEND and "convention" in E.LEGEND and "No grade is raised" in E.LEGEND


def test_a_stored_report_is_graded_without_a_model():
    result = {"market_size": {"metrics": {"figures": [
        _figure(source_tool="census_business_counts", source_url="https://www.census.gov/programs-surveys/cbp.html"),
        _read(kind="market_value", source_url="https://www.marketdataforecast.com/tea")]}}}
    grades = [g.level for _, g in E.market_figures(result)]
    assert grades == [E.HIGH, E.VERY_LOW]
    assert all(set(g.as_dict()) >= {"level", "how", "words"} for _, g in E.market_figures(result))


def test_the_founders_answers_and_the_pricing_median_cited_by_the_sizing_are_not_published_figures():
    census = _figure(source_tool="census_business_counts", source_url="https://www.census.gov/programs-surveys/cbp.html")
    result = lambda cited: {"market_size": {"metrics": {"figures": [census]}}, "sizing": {"data": {
        "anchor_method": "bottom_up", "methods": {"bottom_up": {"tam": {"citations": cited}}}}}}
    founder = {"url": "", "source_type": "founder"}
    median = {"url": "", "source_type": "section"}
    assert E.of_market_size(result([founder, median, {"url": census["source_url"], "source_type": "web"}])).level == E.HIGH
    assert E.of_market_size(result([founder, median])) is None
    missing = E.of_market_size(result([{"url": "https://teafacts-example.net/uk", "source_type": "web"}]))
    assert missing.level == E.VERY_LOW and "standing is not known" in missing.words()


def test_a_stamp_not_written_as_a_day_proves_no_page_read():
    for stamp in ("Nov 20, 2026", "soon", "2026-11-13", 20261201):
        assert E.of_market_figure(_figure(source_url="https://www.ons.gov.uk/x", retrieved_at=stamp)).origin.how == E.SNIPPET
    assert E.of_market_figure(_figure(source_url="https://www.ons.gov.uk/x", retrieved_at="2026-11-14")).origin.how == E.PAGE
    from packs.market_research_next.analysis import source_quality
    assert source_quality.official(123) is False


def test_every_grade_below_high_says_why_it_started_there():
    assert E.of_demand({"rung": "paid", "buyers": "strangers"}).words() == "Moderate (the founder's own account)"
    assert E.of_founder_figure({"key": "starting_volume_month"}).words() == "Very low (the founder's own account)"
