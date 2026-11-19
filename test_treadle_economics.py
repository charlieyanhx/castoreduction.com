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


def test_a_price_given_as_an_average_is_the_price():
    out = values(economics.figures(context(
        unit_economics="Each session costs us about $4. The average session is about $20.",
        fixed_costs="Rent $1,000, insurance $200.", monthly_cost_estimate="About $1,200 a month.")))
    assert (out["price"], out["unit_margin"], out["break_even_month"]) == (20, 16, 75)


def test_a_membership_beside_a_per_use_price_gives_its_revenue_and_a_break_even_range():
    out = values(economics.figures(context(
        business_model="Pay per class. Membership $10 a month for 50% off.",
        unit_economics="Each class costs us about $2. Average class is about $12.",
        fixed_costs="Rent $1,500, staff $500.", monthly_cost_estimate="About $2,000 a month.",
        success_target="300 members in the first year.")))
    assert out["membership_revenue_month"] == 3000
    assert "break_even_month_with_members" not in out  # members alone cover the fixed costs
    out = values(economics.figures(context(
        business_model="Pay per class. Membership $10 a month for 50% off.",
        unit_economics="Each class costs us about $2. Average class is about $12.",
        fixed_costs="Rent $1,500, staff $500.", monthly_cost_estimate="About $2,000 a month.",
        success_target="100 members in the first year.")))
    assert out["membership_revenue_month"] == 1000 and out["member_discount"] == 0.5
    # members buying nothing: 1,000 / 10; every class a member's at $6 - $2: 1,000 / 4
    assert out["break_even_month_with_members"] == 100
    assert out["break_even_month_all_members"] == 250


def test_a_membership_with_no_discount_has_one_break_even():
    out = values(economics.figures(context(
        business_model="Pay per class. Membership $10 a month.",
        unit_economics="Each class costs us about $2. Average class is about $12.",
        fixed_costs="Rent $1,500, staff $500.", monthly_cost_estimate="About $2,000 a month.",
        success_target="100 members.")))
    assert out["break_even_month_with_members"] == 100
    assert "break_even_month_all_members" not in out and "member_discount" not in out


def test_a_hedged_starting_estimate_is_not_capacity():
    out = values(economics.figures(context(
        unit_economics="Each session costs us about $4. The average session is about $20.",
        fixed_costs="Rent $1,000, insurance $200.", monthly_cost_estimate="About $1,200 a month.",
        service_capacity="Six rooms. Maybe 30 sessions a week at first.")))
    assert "capacity_year" not in out and "break_even_share_of_capacity" not in out
    assert out["starting_volume_month"] == pytest.approx(130)
    assert out["break_even_covered_at_start"] == pytest.approx(130 / 75, abs=1e-4)


def test_a_stated_limit_is_still_capacity():
    out = values(economics.figures(context(
        unit_economics="Each session costs us about $4. The average session is about $20.",
        service_capacity="We can run 50 sessions a week.")))
    assert out["capacity_year"] == 2600 and "starting_volume_month" not in out


def test_a_cost_per_visit_is_not_taken_off_a_price_per_item():
    # 2026-11-18: "£9 a visit" off "£4 per plant" gave a margin of -£5 in Key figures.
    facts = context(business_model="£4 per item per month plus VAT, minimum 15.",
                    unit_economics="Each visit costs about £9 in fuel and parking.")
    keys = {f["key"] for f in economics.figures(facts)["figures"]}
    assert "price" in keys and "unit_margin" not in keys


def test_a_monthly_cost_per_client_is_not_the_cost_to_win_one():
    facts = context(business_model="£4 per item per month.",
                    unit_economics="Replacing stock is about £12 a client a month.")
    assert "acquisition_cost" not in {f["key"] for f in economics.figures(facts)["figures"]}


# --- price shapes (2026-11-19): a mobile service brief's break-even fell to the writer
_MOBILE = dict(business_model="Pay per job. Small clean £30, full clean £90.",
               unit_economics=("Average job comes out around £60. Supplies average about £5 a "
                               "job, fuel maybe £3 a job, card fees 2%."))


def test_an_average_that_comes_out_around_a_price_is_the_price():
    out = values(economics.figures(context(**_MOBILE)))
    assert out["price"] == 60


def test_a_card_fee_percent_is_part_of_the_cost_of_one_sale():
    out = values(economics.figures(context(**_MOBILE)))
    assert out["unit_cost"] == pytest.approx(5 + 3 + 0.02 * 60)
    assert out["unit_margin"] == pytest.approx(60 - 9.2)


def test_the_share_of_capacity_a_money_target_needs_is_worked_out():
    out = values(economics.figures(context(
        business_model="Pay per job.", unit_economics="The average job is about £50.",
        service_capacity="We can do 10 jobs a day, 5 days a week, 50 weeks a year.",
        success_target="£75,000 in year two.")))
    assert out["target_share_of_capacity"] == pytest.approx(75000 / 50 / 2500)


def test_a_target_is_not_called_first_year_when_the_founder_said_otherwise():
    figures = economics.figures(context(business_model="Pay per job.",
                                        success_target="£75,000 in year two."))["figures"]
    label = next(f["label"] for f in figures if f["key"] == "target_revenue")
    assert "First-year" not in label
