"""The standard economics of a venture, worked out in code from what the founder stated.

Examples are written for these tests, not taken from any eval brief.
"""
from __future__ import annotations

import pytest

from packs.market_research_next.analysis import economics


def context(**facts):
    return {"prep": {"venture": {"customer_inputs": {"intake": {"facts": facts}}}}}


def values(result):
    return {f["key"]: f["value"] for f in result["figures"]}


def test_a_stated_unit_cost_and_price_give_the_margin():
    out = values(economics.figures(context(
        business_model="Lessons at $50 per lesson.",
        unit_economics="Each lesson costs us about $12 in room hire.")))
    assert (out["price"], out["unit_cost"], out["unit_margin"]) == (50, 12, 38)
    assert out["unit_margin_share"] == pytest.approx(0.76)


def test_an_itemised_unit_cost_is_added_up_and_the_charge_left_out():
    out = values(economics.figures(context(
        unit_economics="Paper $2.10, ink $0.90, postage $3.00. We charge $15.")))
    assert out["unit_cost"] == pytest.approx(6.0) and out["price"] == 15
    assert out["unit_margin"] == pytest.approx(9.0)


def test_a_total_given_before_its_parts_is_the_unit_cost():
    out = values(economics.figures(context(
        business_model="Hire at £10 per item.",
        unit_economics="Each hire costs us about £3.20: cleaning £2.00, wear £1.20.")))
    assert out["unit_cost"] == pytest.approx(3.2)


def test_break_even_comes_from_fixed_costs_and_the_margin():
    out = values(economics.figures(context(
        business_model="Lessons at $50 per lesson.",
        unit_economics="Each lesson costs us about $10.",
        monthly_cost_estimate="About $4,000 a month.",
        fixed_costs="Rent $3,000, insurance $1,000.")))
    assert out["fixed_costs_month"] == 4000 and out["fixed_costs_year"] == 48000
    assert out["break_even_month"] == 100 and out["break_even_year"] == 1200
    assert out["break_even_day"] == pytest.approx(100 / 30, rel=0.01)


def test_capacity_gives_the_most_revenue_and_the_share_break_even_needs():
    out = values(economics.figures(context(
        business_model="Studio hire, $40 an hour.",
        unit_economics="About $5 per hour to run. We charge $40 per hour.",
        fixed_costs="Rent $2,100, staff $1,400.",
        monthly_cost_estimate="About $3,500 a month.",
        service_capacity="Open 50 hours a week.")))
    assert out["capacity_year"] == 2600 and out["revenue_at_capacity_year"] == 104000
    assert out["break_even_month"] == 100
    assert out["break_even_share_of_capacity"] == pytest.approx(100 / (2600 / 12), rel=0.01)


def test_a_revenue_target_is_set_against_capacity_and_fixed_costs():
    out = values(economics.figures(context(
        business_model="Studio hire, $40 an hour.",
        fixed_costs="Rent $2,100, staff $1,400.",
        monthly_cost_estimate="About $3,500 a month.",
        service_capacity="Open 50 hours a week.",
        success_target="$150,000 in the first year.")))
    assert out["target_revenue"] == 150000
    assert out["target_over_capacity"] == 150000 - 104000
    assert "target_below_fixed_costs" not in out


def test_churn_and_acquisition_cost_give_lifetime_margin_and_its_gap():
    out = values(economics.figures(context(
        business_model="Subscription, $30 a month.",
        unit_economics="Each box costs $22 to make and ship.",
        acquisition_channels="Paid social; about $50 per new subscriber.",
        constraints="Monthly churn is about 10%.")))
    assert out["unit_margin"] == 8 and out["lifetime_months"] == pytest.approx(10)
    assert out["lifetime_margin"] == pytest.approx(80)
    assert out["acquisition_cost"] == 50 and out["lifetime_margin_less_acquisition"] == pytest.approx(30)


def test_every_figure_says_how_it_was_worked_out():
    result = economics.figures(context(business_model="Lessons at $50 per lesson.",
                                       unit_economics="Each lesson costs us about $12."))
    for figure in result["figures"]:
        assert figure["formula"] and figure["basis"] in ("founder", "calculated")


def test_nothing_stated_gives_no_figures():
    assert economics.figures(context())["figures"] == []
    assert economics.figures({})["figures"] == []


def test_a_subscriptions_break_even_is_paying_customers_not_days():
    out = {f["key"]: f for f in economics.figures(context(
        business_model="Subscription, $30 a month.",
        unit_economics="Each box costs $20 to make and ship.",
        monthly_cost_estimate="About $2,000 a month.",
        fixed_costs="Rent $1,500, software $500."))["figures"]}
    assert out["break_even_month"]["value"] == 200
    assert out["break_even_month"]["unit"] == "paying customers"
    assert "break_even_day" not in out and "break_even_year" not in out
