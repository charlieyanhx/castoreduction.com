"""Yearly revenue from what the founder stated, worked out in code."""
from __future__ import annotations

from packs.market_research_next.analysis import revenue_plan


def context(figures=(), geography="", **facts):
    facts = {**facts, **({"geography": geography} if geography else {})}
    return {"prep": {"venture": {"customer_inputs": {"intake": {"facts": facts}}}},
            "market_size": {"metrics": {"figures": list(figures)}}}


def count(value, unit="households", place="1.5 km around Lincoln Park", area=True):
    return {"kind": "customer_count", "name": "Count", "value": value, "unit": unit,
            "geography": place, "source_url": "https://data.census.gov/", "trade_area": area}


CAFE = context(success_target="Around $450,000 in the first year, roughly 200 drinks a day.",
               service_capacity="About 300 drinks a day at most with two baristas.",
               business_model="Pay per item: drinks and pastries.",
               unit_economics="A $6 latte costs about $1.40 in beans, milk and cup.")
CLINICS = context([count(50883.0, "establishments", "United States", False)],
                  geography="United States first, then Canada.",
                  success_target="100 paying clinics in the first year.",
                  business_model="Subscription: $39 per practitioner per month.",
                  service_capacity="Software, so effectively unlimited clinics.")


def rows(plan):
    return [(r["year"], r["units"], r["price"], r["revenue"]) for r in plan["years"]]


def test_a_daily_target_climbs_to_the_stated_capacity():
    assert rows(revenue_plan.plan(CAFE)) == [("1", 73000, 6.0, 438000.0),
                                             ("2", 91250, 6.0, 547500.0),
                                             ("3", 109500, 6.0, 657000.0)]


def test_the_same_answers_always_give_the_same_rows():
    assert revenue_plan.plan(CAFE) == revenue_plan.plan(CAFE)


def test_year_one_says_it_is_the_founders_and_later_years_say_they_are_assumed():
    first, second, _ = revenue_plan.plan(CAFE)["years"]
    assert "$450,000" in first["basis"]
    assert "Assumed" in second["basis"]


def test_a_customer_target_uses_the_yearly_price_and_states_the_floor():
    plan = revenue_plan.plan(CLINICS)
    assert rows(plan)[0] == ("1", 100, 468.0, 46800.0)
    assert "one practitioner" in plan["years"][0]["basis"]


def test_with_no_capacity_later_years_are_a_fixed_assumption():
    assert [r[1] for r in rows(revenue_plan.plan(CLINICS))] == [100, 200, 300]
    assert all("Assumed" in r["basis"] for r in revenue_plan.plan(CLINICS)["years"][1:])


def test_later_years_never_pass_the_customers_there_are():
    small = context([count(250.0, "establishments", "United States", False)],
                    geography="United States", success_target="100 clinics in the first year.",
                    business_model="$39 per clinic per month.")
    assert [r[1] for r in rows(revenue_plan.plan(small))] == [100, 200, 250]


def test_a_target_bigger_than_the_market_gives_no_rows_and_says_why():
    plan = revenue_plan.plan(context([count(51962.0)],
                                     success_target="10 million subscribers in the first year.",
                                     business_model="Customers pay $5 per meal plan, one at a time."))
    assert plan["years"] == []
    assert "10,000,000" in plan["reason"] and "51,962" in plan["reason"]


def test_a_daily_target_above_capacity_gives_no_rows_and_says_why():
    plan = revenue_plan.plan(context(success_target="400 drinks a day.",
                                     service_capacity="About 300 drinks a day at most.",
                                     unit_economics="A $6 latte costs about $1.40."))
    assert plan["years"] == []
    assert "300" in plan["reason"]


def test_no_target_gives_no_rows_and_names_what_is_missing():
    plan = revenue_plan.plan(context(business_model="We take 20% of each booking."))
    assert plan["years"] == []
    assert "target" in plan["reason"]


def test_a_money_target_divides_by_the_price():
    plan = revenue_plan.plan(context(success_target="$120,000 in the first year.",
                                     business_model="$10 per user per month."))
    assert rows(plan)[0] == ("1", 1000, 120.0, 120000.0)


def test_a_count_in_thousands_is_read_in_thousands():
    plan = revenue_plan.plan(context(success_target="2k subscribers in year one.",
                                     business_model="$10 a month."))
    assert rows(plan)[0][1] == 2000


def test_a_target_that_cannot_be_read_is_left_to_the_writer():
    assert revenue_plan.plan(context(success_target="Be the best in town.")) is None
    assert revenue_plan.plan(context(success_target="100 clinics, somehow.")) is None


def test_a_cap_is_mentioned_only_on_a_year_it_held_back():
    assert not any("Held" in r["basis"] for r in revenue_plan.plan(CLINICS)["years"])
    small = context([count(250.0, "establishments", "United States", False)],
                    geography="United States", success_target="100 clinics in the first year.",
                    business_model="$39 per clinic per month.")
    _, second, third = revenue_plan.plan(small)["years"]
    assert "Held" not in second["basis"] and "Held" in third["basis"]


# --- fix round after Gate 2 (2026-11-10): general rules, not these briefs' wording
def test_the_price_is_what_the_founder_charges_not_what_a_unit_costs():
    plan = revenue_plan.plan(context(success_target="$90,000 in revenue.",
                                     business_model="Room rental, $30 an hour.",
                                     unit_economics="About $5 per hour to clean and light. We charge $30 per hour."))
    assert rows(plan)[0] == ("1", 3000, 30.0, 90000.0)


def test_we_charge_in_the_unit_cost_answer_is_the_price():
    plan = revenue_plan.plan(context(success_target="$60,000 in revenue.",
                                     unit_economics="Each class costs us $4. We charge $20 per class."))
    assert rows(plan)[0][2] == 20.0


def test_a_money_target_above_capacity_gives_no_rows_and_says_why():
    plan = revenue_plan.plan(context(success_target="$500,000 in revenue.",
                                     business_model="Studio hire, $50 an hour.",
                                     service_capacity="2 rooms open 60 hours a week. So 120 room-hours a week."))
    assert plan["years"] == []
    assert "$500,000" in plan["reason"] and "$312,000" in plan["reason"]


def test_the_largest_comparable_capacity_is_used():
    plan = revenue_plan.plan(context(success_target="$200,000 in revenue.",
                                     business_model="Studio hire, $50 an hour.",
                                     service_capacity="Open 60 hours a week. So 120 room-hours a week."))
    assert rows(plan)[0][1] == 4000 and max(r[1] for r in rows(plan)) == 6240


def test_a_tier_mix_gives_a_weighted_price():
    plan = revenue_plan.plan(context(success_target="200 paying customers in year one.",
                                     business_model="Basic $10 a month, Plus $30 a month. About 50% Basic and 50% Plus."))
    assert rows(plan)[0] == ("1", 200, 240.0, 48000.0)
    assert "$20 a month" in plan["years"][0]["basis"]


def test_a_count_reached_by_month_twelve_ramps_through_year_one():
    plan = revenue_plan.plan(context(success_target="400 subscribers by the end of month 12.",
                                     business_model="Subscription, $20 a month."))
    first = plan["years"][0]
    assert (first["units"], first["revenue"]) == (200, 48000.0)
    assert "ramp" in first["basis"]


def test_pounds_are_read_like_dollars():
    plan = revenue_plan.plan(context(success_target="£30,000 in revenue.",
                                     business_model="Lessons at £25 per lesson."))
    assert rows(plan)[0] == ("1", 1200, 25.0, 30000.0)
    assert "£" in plan["years"][0]["basis"]


def test_a_monthly_amount_is_not_a_yearly_revenue_target():
    # "clears $8k a month" is a month's take, and often profit, not a year's revenue.
    assert revenue_plan.money_target("make what my friend makes, about $8k a month") is None
    assert revenue_plan.money_target("£2,500 per week by the summer") is None
    assert revenue_plan.money_target("$450,000 in year one") == 450000


def test_someone_elses_figure_is_not_the_founders_target():
    # 2026-11-18: "my old boss reckons ... turns over about £1.2m" became the target.
    said = "60 clients by the end of year two. My old boss reckons the branch turns over about £1.2m a year."
    assert revenue_plan.money_target(said) is None
    assert revenue_plan.money_target("He clears about $90,000 a year, and I want £120k in year one.") == 120000


# --- capacity shapes (2026-11-19): "5 a day" was read as 5 x 365 whatever else was said
def test_days_a_week_and_weeks_a_year_bound_a_daily_rate():
    cap = revenue_plan.stated_capacity(context(
        service_capacity="We can do 8 cuts a day, 5 days a week, 50 weeks a year."), "cut")
    assert cap["yearly"] == 8 * 5 * 50


def test_a_rate_for_each_resource_is_multiplied_by_how_many_there_are():
    cap = revenue_plan.stated_capacity(context(
        service_capacity="Each chair can do 8 cuts a day, 5 days a week, 50 weeks a year.",
        fixed_costs="Two chairs rented at £400 each."), "cut")
    assert cap["yearly"] == 2 * 8 * 5 * 50


def test_a_rate_for_each_resource_with_no_count_states_no_capacity():
    assert revenue_plan.stated_capacity(context(
        service_capacity="Each chair can do 8 cuts a day."), "cut") is None


def test_an_amount_in_a_cost_sentence_is_not_the_price():
    """2026-11-20, live: "Shampoo and products cost about £4 a dog" was read as the price,
    so the margin came out at nothing and the target needed thousands of visits."""
    said = context(business_model=("Full groom is £45. Shampoo and products cost about £4 a dog. "
                                   "Most visits are £45 a dog."))
    assert revenue_plan.item_price(said) == (45.0, "dog", "£")
    only_cost = context(business_model="Products cost about £4 a dog.")
    assert revenue_plan.item_price(only_cost) is None
