"""A venture priced in pounds is sized in pounds, from pound figures only.

Sizing read every money figure as US dollars and dropped any other, so the UK trade area's
household spend in GBP was thrown away and a refill shop in Cardiff got no size
(2026-11-19). Dollars must still never be mixed into a pound venture, nor pounds into a
dollar one.
"""
from __future__ import annotations

from datetime import datetime, timezone

from packs.market_research_next import render
from packs.market_research_next.analysis import sizing
from test_treadle_analysis_market import checked, context, market, places

NOW = datetime(2026, 11, 19, tzinfo=timezone.utc)


def homes(value=418):
    return {"name": "Households within 1.5 km", "kind": "customer_count", "value": value,
            "unit": "households", "geography": "1.5 km around Cowbridge Road East, Canton, Cardiff",
            "year": 2021, "source_url": "https://www.nomisweb.co.uk/datasets/c2021ts041",
            "source_title": "Office for National Statistics, Census 2021", "trade_area": True}


def spend(value=3832.4, unit="GBP per household per year"):
    return {"name": "Household spend on food and non-alcoholic beverages", "kind": "broader_spend",
            "value": value, "unit": unit, "geography": "United Kingdom", "year": 2025,
            "source_url": "https://www.ons.gov.uk/peoplepopulationandcommunity/x",
            "source_title": "Office for National Statistics, Family Spending", "trade_area": True}


def us_spend():
    return {**spend(4142.0, "USD per household per year"), "name": "Household spend on all food",
            "source_url": "https://www.bls.gov/cex/", "trade_area": False}


def sized(*figures, facts, quantities=None, **upstream):
    ctx = context({}, facts, market_size=market(*figures), quantities=quantities, **upstream)
    return checked(sizing, sizing.produce(ctx, now=NOW))


POUNDS = {"business_model": "Refill shop; most baskets are £8 to £15."}
DOLLARS = {"business_model": "Subscription: $12 per month."}


def test_a_pound_venture_gets_a_ceiling_in_pounds_from_uk_figures():
    section = sized(homes(), spend(), facts=POUNDS)
    limit = section["data"]["ceiling"]
    assert limit["value"] == round(418 * 3832.4, 2)
    assert section["metrics"]["currency"] == "GBP" and section["data"]["currency"] == "GBP"
    assert "£1.6M" in section["narrative"] and "$" not in section["narrative"]


def test_a_pound_price_gives_a_tam_in_pounds():
    section = sized(homes(), spend(), facts={"business_model": "Members pay £12 per month."},
                    quantities=[{"kind": "price", "amount": 12, "currency": "GBP", "per": "member",
                                 "period": "month", "said": "Members pay £12 per month",
                                 "field": "business_model"}],
                    competitor_count=places(4))
    data = section["data"]
    assert data["anchor_method"] == "bottom_up"
    assert data["methods"]["bottom_up"]["tam"]["value"] == 418 * 144
    assert "in GBP" in section["narrative"] and "£" in section["narrative"]
    assert "$" not in section["narrative"]


def test_dollar_figures_are_not_mixed_into_a_pound_venture():
    section = sized(homes(), us_spend(), facts=POUNDS)
    assert section["data"]["ceiling"] is None
    assert any("not in GBP" in w for w in section["data"]["warnings"])


def test_a_figure_with_no_currency_is_not_taken_as_pounds():
    unmarked = {**spend(), "unit": "per household per year", "trade_area": False,
                "name": "Household spend on food"}
    section = sized(homes(), unmarked, facts=POUNDS)
    assert section["data"]["ceiling"] is None


def test_pound_figures_are_still_not_mixed_into_a_dollar_venture():
    section = sized(homes(), spend(), facts=DOLLARS)
    assert section["data"]["ceiling"] is None
    assert any("not in USD" in w for w in section["data"]["warnings"])
    assert section["metrics"]["currency"] == "USD"


def test_a_dollar_price_does_not_size_a_pound_venture():
    mixed = {"business_model": "Refill shop; baskets about £10.", "pricing": "$12 per month"}
    assert sizing.venture_currency(context({}, mixed)) == "GBP"
    assert sizing.founder_price(context({}, mixed), "GBP")[0] is None


def test_with_no_sign_written_the_code_owned_uk_spend_decides():
    ctx = context({}, {"business_model": "Refill shop"}, market_size=market(homes(), spend()))
    assert sizing.venture_currency(ctx) == "GBP"
    assert sizing.venture_currency(context({}, {"business_model": "Refill shop"})) == "USD"


def test_money_is_written_in_its_own_currency():
    assert sizing.money(1_602_000, "GBP") == "£1.6M" and sizing.money(950, "GBP") == "£950"
    assert sizing.money(1_234_567) == "$1.2M"


def test_the_key_figures_show_a_pound_venture_its_uk_spend_in_pounds():
    result = context({}, POUNDS, market_size=market(homes(), spend()))
    rows = render._market_rows(result)
    shown = {name: value for name, value, _ in rows}
    assert shown["Household spend on food and non-alcoholic beverages"] == "£3.8K"
    assert shown["Households within 1.5 km"] == "418 households"
