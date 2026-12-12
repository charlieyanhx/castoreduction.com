"""Yearly revenue from what the founder stated, worked out in code."""
from __future__ import annotations

import pytest

from packs.market_research_next import day_names
from packs.market_research_next.analysis import revenue_plan


def context(figures=(), geography="", quantities=None, **facts):
    """The founder's answers, with the typed records a reader gives for them: every figure
    the plan uses is the typed reading, checked against these words (one reader per figure)."""
    facts = {**facts, **({"geography": geography} if geography else {})}
    intake = {"facts": facts, **({"quantities": list(quantities)} if quantities else {})}
    return {"prep": {"venture": {"customer_inputs": {"intake": intake}}},
            "market_size": {"metrics": {"figures": list(figures)}}}


def typed(kind, amount, said, field, **more):
    """One raw reader record: `said` is the founder's words, verbatim from `field`."""
    return {"kind": kind, "amount": amount, "said": said, "field": field, **more}


def usd(kind, amount, said, field, **more):
    return typed(kind, amount, said, field, currency="USD", **more)


def gbp(kind, amount, said, field, **more):
    return typed(kind, amount, said, field, currency="GBP", **more)


def count(value, unit="households", place="1.5 km around Lincoln Park", area=True):
    return {"kind": "customer_count", "name": "Count", "value": value, "unit": unit,
            "geography": place, "source_url": "https://data.census.gov/", "trade_area": area}


# The goal is a rate of sales alone: a money goal said beside it is a second goal, and the
# one said first is the founder's (quantity.FounderNumbers.goal).
CAFE = context(success_target="Roughly 200 drinks a day in the first year.",
               service_capacity="About 300 drinks a day at most with two baristas.",
               business_model="Pay per item: drinks and pastries.",
               unit_economics="A $6 latte costs about $1.40 in beans, milk and cup.",
               quantities=[typed("goal_count", 200, "Roughly 200 drinks a day", "success_target", of="drink", period="day"),
                           typed("capacity", 300, "About 300 drinks a day at most", "service_capacity",
                                 of="drink", period="day"),
                           usd("price", 6, "A $6 latte", "unit_economics", per="latte"),
                           usd("unit_cost", 1.40, "costs about $1.40", "unit_economics", per="latte")])
CLINICS = context([count(50883.0, "establishments", "United States", False)],
                  geography="United States first, then Canada.",
                  success_target="100 paying clinics in the first year.",
                  business_model="Subscription: $39 per practitioner per month.",
                  service_capacity="Software, so effectively unlimited clinics.",
                  quantities=[typed("goal_count", 100, "100 paying clinics", "success_target", of="clinic"),
                              usd("price", 39, "$39 per practitioner per month", "business_model",
                                  per="practitioner", period="month")])
SMALL = context([count(250.0, "establishments", "United States", False)],
                geography="United States", success_target="100 clinics in the first year.",
                business_model="$39 per clinic per month.",
                quantities=[typed("goal_count", 100, "100 clinics", "success_target", of="clinic"),
                            usd("price", 39, "$39 per clinic per month", "business_model", per="clinic", period="month")])
VISITS = context(success_target="$6,000 in revenue.", business_model="$110 a visit.",
                 quantities=[usd("goal_sales", 6000, "$6,000 in revenue", "success_target"),
                             usd("price", 110, "$110 a visit", "business_model", per="visit")])
USERS = context(success_target="$120,000 in the first year.", business_model="$10 per user per month.",
                quantities=[usd("goal_sales", 120000, "$120,000 in the first year", "success_target", period="year"),
                            usd("price", 10, "$10 per user per month", "business_model", per="user", period="month")])


def rows(plan):
    return [(r["year"], r["units"], r["price"], r["revenue"]) for r in plan["years"]]


def test_later_years_hold_at_year_one_with_the_stated_capacity_as_the_most():
    # Until 2026-12-10 year 2 was halfway to capacity and year 3 at it: "by year 3" was
    # nobody's figure. The two things known are year 1 and the capacity.
    plan = revenue_plan.plan(CAFE)
    assert rows(plan) == [("1", 73000, 6.0, 438000.0), ("2", 73000, 6.0, 438000.0), ("3", 73000, 6.0, 438000.0)]
    assert "up_to" not in plan["years"][0]
    assert [y["up_to"]["units"] for y in plan["years"][1:]] == [109500, 109500]
    assert plan["years"][1]["up_to"]["revenue"] == 657000.0 and "stated capacity" in plan["years"][1]["up_to"]["limit"]
    assert "The most they could be is 109,500 " in plan["years"][1]["basis"] and " a year: the stated capacity of" in plan["years"][1]["basis"]


def test_the_same_answers_always_give_the_same_rows():
    assert revenue_plan.plan(CAFE) == revenue_plan.plan(CAFE)


def test_year_one_says_it_is_the_founders_and_later_years_say_they_are_assumed():
    first, second, _ = revenue_plan.plan(USERS)["years"]
    assert "$120,000" in first["basis"]
    assert "Assumed" in second["basis"]


def test_a_customer_target_uses_the_yearly_price_and_states_the_floor():
    plan = revenue_plan.plan(CLINICS)
    assert rows(plan)[0] == ("1", 100, 468.0, 46800.0)
    assert "one practitioner" in plan["years"][0]["basis"]


def test_later_years_are_not_multiples_of_year_one():
    # "Twice year 1" and "three times year 1" were numbers nobody gave (step 7).
    assert [r[1] for r in rows(revenue_plan.plan(CLINICS))] == [100, 100, 100]
    later = revenue_plan.plan(CLINICS)["years"][1:]
    assert all(r["basis"].startswith("Assumed: sales hold at year 1") for r in later)
    assert not any("twice" in r["basis"] or "three times" in r["basis"] for r in later)


def test_with_no_limit_known_later_years_have_no_upper_figure():
    plan = revenue_plan.plan(VISITS)
    assert plan["years"]
    assert all("up_to" not in r and "most they could be" not in r["basis"] for r in plan["years"])


def test_later_years_never_pass_the_customers_there_are():
    plan = revenue_plan.plan(SMALL)
    assert [r[1] for r in rows(plan)] == [100, 100, 100]
    # Every customer counted is a cap on the rows, and no forecast: "at most" the whole
    # market was shown as a year's revenue (a review, 2026-12-10).
    assert not any("up_to" in y or "most they could be" in y["basis"] for y in plan["years"])


def test_year_one_above_the_customers_counted_is_refused_and_a_limit_below_it_is_said_as_that():
    from packs.market_research_next.analysis.revenue_plan import _held

    one, two, three = _held(300, "desk", 240.0, "300 desks.", 200, "the founder's stated limit of 200 desks",
                            own=True, a_year=False)
    assert (two["units"], three["units"]) == (200, 200) and "up_to" not in two
    assert two["basis"].startswith("Assumed: sales hold at the founder's stated limit of 200 desks, which year 1 is above")
    # The most is never rounded up past what was said.
    assert _held(100.4, "cut", 10.0, "x", 100.6, "the stated capacity", own=True)[1].get("up_to") is None
    assert _held(100, "cut", 10.0, "x", 250.9, "the stated capacity", own=True)[1]["up_to"]["units"] == 250


def test_a_target_bigger_than_the_market_gives_no_rows_and_says_why():
    plan = revenue_plan.plan(context(
        [count(51962.0)], success_target="10 million subscribers in the first year.",
        business_model="Customers pay $5 per meal plan, one at a time.",
        quantities=[typed("goal_count", 10_000_000, "10 million subscribers", "success_target", of="subscriber"),
                    usd("price", 5, "$5 per meal plan", "business_model", per="meal plan")]))
    assert plan["years"] == []
    assert "10,000,000" in plan["reason"] and "51,962" in plan["reason"]


def test_a_daily_target_above_capacity_gives_no_rows_and_says_why():
    plan = revenue_plan.plan(context(
        success_target="400 drinks a day.", service_capacity="About 300 drinks a day at most.",
        unit_economics="A $6 latte costs about $1.40.",
        quantities=[typed("goal_count", 400, "400 drinks a day", "success_target", of="drink", period="day"),
                    typed("capacity", 300, "About 300 drinks a day at most", "service_capacity", of="drink", period="day"),
                    usd("price", 6, "A $6 latte", "unit_economics", per="latte")]))
    assert plan["years"] == []
    assert "300" in plan["reason"]


def test_no_target_gives_no_rows_and_names_what_is_missing():
    plan = revenue_plan.plan(context(business_model="We take 20% of each booking."))
    assert plan["years"] == []
    assert "target" in plan["reason"]


def test_a_money_target_divides_by_the_price():
    assert rows(revenue_plan.plan(USERS))[0] == ("1", 1000, 120.0, 120000.0)


def test_a_count_in_thousands_is_read_in_thousands():
    plan = revenue_plan.plan(context(
        success_target="2k subscribers in year one.", business_model="$10 a month.",
        quantities=[typed("goal_count", 2000, "2k subscribers", "success_target", of="subscriber"),
                    usd("price", 10, "$10 a month", "business_model", period="month")]))
    assert rows(plan)[0][1] == 2000


def test_a_target_that_cannot_be_read_is_left_to_the_writer():
    # One reader per figure (2026-12-11): words with no typed goal are no target stated.
    assert revenue_plan.plan(context(success_target="Be the best in town.")) == {
        "years": [], "reason": revenue_plan.NO_TARGET}
    # A goal with no price to put against it is left to the writer.
    assert revenue_plan.plan(context(
        success_target="100 clinics, somehow.",
        quantities=[typed("goal_count", 100, "100 clinics", "success_target", of="clinic")])) is None


def test_a_cap_is_mentioned_only_on_a_year_it_held_back():
    assert not any("Held" in r["basis"] for r in revenue_plan.plan(CLINICS)["years"])
    # Year 1 is under the 250 counted, so nothing was held back: the count is the most.
    assert not any("Held" in r["basis"] for r in revenue_plan.plan(SMALL)["years"])


# --- fix round after Gate 2 (2026-11-10): general rules, not these briefs' wording
def test_the_price_is_what_the_founder_charges_not_what_a_unit_costs():
    plan = revenue_plan.plan(context(
        success_target="$90,000 in revenue.", business_model="Room rental, $30 an hour.",
        unit_economics="About $5 per hour to clean and light. We charge $30 per hour.",
        quantities=[usd("goal_sales", 90000, "$90,000 in revenue", "success_target"),
                    usd("price", 30, "$30 an hour", "business_model", per="room hour"),
                    usd("unit_cost", 5, "About $5 per hour to clean and light", "unit_economics", per="room hour"),
                    usd("price", 30, "We charge $30 per hour", "unit_economics", per="room hour")]))
    assert rows(plan)[0] == ("1", 3000, 30.0, 90000.0)


def test_we_charge_in_the_unit_cost_answer_is_the_price():
    plan = revenue_plan.plan(context(
        success_target="$60,000 in revenue.", unit_economics="Each class costs us $4. We charge $20 per class.",
        quantities=[usd("goal_sales", 60000, "$60,000 in revenue", "success_target"),
                    usd("unit_cost", 4, "Each class costs us $4", "unit_economics", per="class"),
                    usd("price", 20, "We charge $20 per class", "unit_economics", per="class")]))
    assert rows(plan)[0][2] == 20.0


# The price is per room-hour in the founder's words: "$50 an hour" beside "120 room-hours"
# ties no hour to a room-hour, and the review page asks.
STUDIO = dict(business_model="Studio hire, $50 a room-hour.",
              service_capacity="2 rooms open 60 hours a week. So 120 room-hours a week.")
STUDIO_READ = [usd("price", 50, "$50 a room-hour", "business_model", per="room hour"),
               typed("count", 2, "2 rooms", "service_capacity", of="room"),
               typed("capacity", 60, "open 60 hours a week", "service_capacity", of="hour", period="week"),
               typed("capacity", 120, "120 room-hours a week", "service_capacity", of="room hour", period="week")]


def test_a_money_target_above_capacity_gives_no_rows_and_says_why():
    plan = revenue_plan.plan(context(
        success_target="$500,000 in revenue.", **STUDIO,
        quantities=[usd("goal_sales", 500000, "$500,000 in revenue", "success_target"), *STUDIO_READ]))
    assert plan["years"] == []
    assert "$500,000" in plan["reason"] and "$312,000" in plan["reason"]


def test_the_largest_comparable_capacity_is_used():
    plan = revenue_plan.plan(context(
        success_target="$200,000 in revenue.", **STUDIO,
        quantities=[usd("goal_sales", 200000, "$200,000 in revenue", "success_target"), *STUDIO_READ]))
    assert rows(plan)[0][1] == 4000 and max(r["up_to"]["units"] for r in plan["years"][1:]) == 6240


def test_a_tier_mix_is_not_read_and_the_first_tier_stands():
    # One reader per figure (2026-12-11): no typed figure holds a mix of tiers, so the price
    # the reader gave first stands, and the review page shows it back to confirm. Until then
    # the wording weighted the tiers at the mix ($20 a month, $240 a year).
    plan = revenue_plan.plan(context(
        success_target="200 paying customers in year one.",
        business_model="Basic $10 a month, Plus $30 a month. About 50% Basic and 50% Plus.",
        quantities=[typed("goal_count", 200, "200 paying customers", "success_target", of="customer"),
                    usd("price", 10, "Basic $10 a month", "business_model", period="month", label="Basic"),
                    usd("price", 30, "Plus $30 a month", "business_model", period="month", label="Plus")]))
    assert rows(plan)[0] == ("1", 200, 120.0, 24000.0)
    assert "50%" not in plan["years"][0]["basis"]


def test_a_count_reached_by_month_twelve_ramps_through_year_one():
    plan = revenue_plan.plan(context(
        success_target="400 subscribers by the end of month 12.", business_model="Subscription, $20 a month.",
        quantities=[typed("goal_count", 400, "400 subscribers by the end of month 12", "success_target",
                          of="subscriber", by="the end of month 12"),
                    usd("price", 20, "$20 a month", "business_model", period="month")]))
    first = plan["years"][0]
    assert (first["units"], first["revenue"]) == (200, 48000.0)
    assert "ramp" in first["basis"]


def test_pounds_are_read_like_dollars():
    plan = revenue_plan.plan(context(
        success_target="£30,000 in revenue.", business_model="Lessons at £25 per lesson.",
        quantities=[gbp("goal_sales", 30000, "£30,000 in revenue", "success_target"),
                    gbp("price", 25, "£25 per lesson", "business_model", per="lesson")]))
    assert rows(plan)[0] == ("1", 1200, 25.0, 30000.0)
    assert "£" in plan["years"][0]["basis"]


# --- a goal for pay, not sales (2026-12-01: a month's take-home became year 1's revenue)
WINDOWS = context(success_target="Take home $4,000 a month by next spring.",
                  business_model="$50 a house for a standard clean.",
                  unit_economics="Water, soap and fuel about $10 a house.",
                  fixed_costs="Van $600, insurance $100, software $50, phone $50.",
                  service_capacity="8 houses a day, 5 days a week.",
                  quantities=[usd("goal_pay", 4000, "Take home $4,000 a month", "success_target", period="month"),
                              usd("price", 50, "$50 a house", "business_model", per="house"),
                              usd("unit_cost", 10, "Water, soap and fuel about $10 a house", "unit_economics", per="house"),
                              usd("fixed_cost", 600, "Van $600", "fixed_costs", label="van"),
                              usd("fixed_cost", 100, "insurance $100", "fixed_costs", label="insurance"),
                              usd("fixed_cost", 50, "software $50", "fixed_costs", label="software"),
                              usd("fixed_cost", 50, "phone $50", "fixed_costs", label="phone"),
                              typed("capacity", 8, "8 houses a day, 5 days a week", "service_capacity",
                                    of="house", period="day", days_a_week=5)])


def test_a_take_home_goal_is_not_shown_as_a_forecast_of_sales():
    # The sales it needs are a figure (test_treadle_economics), never a "Year 1" row.
    plan = revenue_plan.plan(WINDOWS)
    assert plan["years"] == [] and "pay and not sales" in plan["reason"]


def test_a_take_home_goal_with_no_costs_gives_no_rows_and_says_why():
    plan = revenue_plan.plan(context(
        success_target="Take home $4,000 a month.", business_model="$50 a house.",
        quantities=[usd("goal_pay", 4000, "Take home $4,000 a month", "success_target", period="month"),
                    usd("price", 50, "$50 a house", "business_model", per="house")]))
    assert plan["years"] == [] and "pay and not sales" in plan["reason"]


def test_later_years_multiply_the_year_one_row_as_shown():
    units = [r["units"] for r in revenue_plan.plan(VISITS)["years"]]
    assert units == [units[0]] * 3      # the rounded row above, held


# --- capacity shapes (2026-11-19): "5 a day" was read as 5 x 365 whatever else was said
def _cap(said, quantities, unit="cut", **more):
    return revenue_plan.stated_capacity(context(service_capacity=said, quantities=quantities, **more), unit)


def _rate(said, quote, amount, **more):
    """A capacity of cuts a day, quoted from `said`."""
    return _cap(said, [typed("capacity", amount, quote, "service_capacity", of="cut", period="day", **more)])


def test_days_a_week_and_weeks_a_year_bound_a_daily_rate():
    said = "We can do 8 cuts a day, 5 days a week, 50 weeks a year."
    assert _rate(said, "8 cuts a day, 5 days a week, 50 weeks a year", 8, days_a_week=5,
                 weeks_a_year=50)["yearly"] == 8 * 5 * 50


def test_a_rate_for_each_resource_counted_in_another_answer_is_asked():
    # One reader per figure (2026-12-11): a capacity for each of several is multiplied by a
    # count in its own answer only (quantity._each); with the chairs counted in the costs
    # answer it is asked, never kept for one chair. Until then the wording counted the two
    # chairs (2 x 8 x 5 x 50).
    cap = _cap("Each chair can do 8 cuts a day, 5 days a week, 50 weeks a year.",
               [typed("capacity", 8, "Each chair can do 8 cuts a day, 5 days a week, 50 weeks a year",
                      "service_capacity", of="cut", period="day", days_a_week=5, weeks_a_year=50),
                gbp("fixed_cost", 400, "Two chairs rented at £400 each", "fixed_costs", label="chair rent")],
               fixed_costs="Two chairs rented at £400 each.")
    assert cap is None


def test_a_rate_for_each_resource_with_no_count_is_asked():
    # One reader per figure (2026-12-11): a capacity for each of several with no count of
    # them is asked (quantity._each), as a cost for each is.
    assert _rate("Each chair can do 8 cuts a day.", "Each chair can do 8 cuts a day", 8) is None


# --- capacity shapes found on fresh briefs (2026-12-01)
def test_days_a_week_are_read_as_words_and_as_a_range_of_weekdays():
    assert _rate("8 cuts a day, five days a week", "8 cuts a day, five days a week", 8,
                 days_a_week=5)["yearly"] == 8 * 5 * 52
    assert _rate("8 cuts a day, open wednesday to sunday", "8 cuts a day, open wednesday to sunday", 8,
                 days_a_week=5)["yearly"] == 8 * 5 * 52
    assert _rate("8 cuts a day, Mon-Sat", "8 cuts a day, Mon-Sat", 8, days_a_week=6)["yearly"] == 8 * 6 * 52


def test_a_rate_each_with_the_people_named_but_not_counted_is_asked():
    # One reader per figure (2026-12-11): "me and Robin" holds no number for the reader to
    # count, and "the three of us" is another number after the rate's own words, whose
    # "each" code cannot place (quantity._each): both are asked, never kept for one person.
    # Until then the wording multiplied by two and by three.
    said = "about 10 cuts a day each when busy, me and Robin, open tuesday to saturday"
    assert _rate(said, said, 10, days_a_week=5) is None
    said = "10 cuts a day each, the three of us, 5 days a week"
    assert _cap(said, [typed("capacity", 10, said, "service_capacity", of="cut", period="day", days_a_week=5),
                       typed("count", 3, "the three of us", "service_capacity", of="person")]) is None


def test_the_founders_own_total_stands_over_the_one_worked_out():
    said = "7 cuts a day, 5 days a week. so like 140 a month"
    assert _cap(said, [typed("capacity", 7, "7 cuts a day, 5 days a week", "service_capacity",
                             of="cut", period="day", days_a_week=5),
                       typed("capacity", 140, "140 a month", "service_capacity", of="cut", period="month")]
                )["yearly"] == 140 * 12
    said = "4 cuts a day, 5 days a week, so 20 a week if full"
    assert _cap(said, [typed("capacity", 4, "4 cuts a day, 5 days a week", "service_capacity",
                             of="cut", period="day", days_a_week=5),
                       typed("capacity", 20, "20 a week if full", "service_capacity", of="cut", period="week")]
                )["yearly"] == 20 * 52


def test_an_amount_in_a_cost_sentence_is_not_the_price():
    """2026-11-20, live: "Shampoo and products cost about £4 a dog" was read as the price,
    so the margin came out at nothing and the target needed thousands of visits."""
    words = "Full groom is £45 a dog. Shampoo and products cost about £4 a dog."
    cost = gbp("unit_cost", 4, "Shampoo and products cost about £4 a dog", "business_model", per="dog")
    said = context(business_model=words, quantities=[gbp("price", 45, "Full groom is £45 a dog", "business_model",
                                                         per="dog"), cost])
    assert revenue_plan.item_price(said) == (45.0, "dog", "£")
    only_cost = context(business_model="Products cost about £4 a dog.",
                        quantities=[gbp("unit_cost", 4, "Products cost about £4 a dog", "business_model", per="dog")])
    assert revenue_plan.item_price(only_cost) is None


def test_a_count_by_the_end_of_a_named_year_ramps_through_year_one():
    assert TEAMS["years"][0]["units"] == 125 and "ramp" in TEAMS["years"][0]["basis"]


def test_later_years_after_a_ramp_say_what_they_multiply():
    second = TEAMS["years"][1]
    assert second["units"] == 250 and "250 teams reached by the end of year 1" in second["basis"]


TEAMS = revenue_plan.plan(context(
    success_target="250 paying teams by end of 2028.", business_model="$30 per team per month.",
    quantities=[typed("goal_count", 250, "250 paying teams by end of 2028", "success_target", of="team",
                      by="end of 2028"),
                usd("price", 30, "$30 per team per month", "business_model", per="team", period="month")]))


# --- review 2026-12-06
def test_month_to_month_is_not_a_range_of_weekdays():
    assert day_names.days_a_week_said("we rent the unit month to month") is None
    assert day_names.days_a_week_said("a monthly to yearly plan, sunny to wet") is None
    assert day_names.days_a_week_said("open sat to sun") == 2
    assert day_names.days_a_week_said("Tues-Sat") == 5
    assert day_names.days_a_week_said("thurs through mondays") == 5


def test_a_range_of_days_is_the_days_worked_whatever_else_is_said():
    assert day_names.days_a_week_said("6 a day, Monday to Friday, no weekends") == 5
    assert day_names.days_a_week_said("Tuesday to Saturday, closed Sundays") == 5


# --- found by scripts/treadle_figures.py on a stored report, 2026-12-06
def test_an_amount_the_founder_calls_the_price_is_the_price_wherever_it_is_said():
    """"£120 per walk is the price, £40 is paid to the guide" sat in the cost answer, where
    an amount per item is otherwise a cost: no price was read, and the report had no figure."""
    for words, price, cost in (
            ("£120 per walk is the price, £40 is paid to the guide.", "£120 per walk is the price",
             "£40 is paid to the guide"),
            ("The price is £120 per walk, and £40 goes to the guide.", "The price is £120 per walk",
             "£40 goes to the guide"),
            ("Our price is about £120 a walk.", "Our price is about £120 a walk", None)):
        read = [gbp("price", 120, price, "unit_economics", per="walk")]
        read += [gbp("unit_cost", 40, cost, "unit_economics", per="walk")] if cost else []
        said = context(business_model="Pay per walk", unit_economics=words, quantities=read)
        assert revenue_plan.item_price(said) == (120.0, "walk", "£"), words


def test_an_amount_per_item_in_the_cost_answer_is_still_not_a_price_unless_called_one():
    # "We are charged £3 a parcel" is a cost: who is charged is not something code can tell.
    for words, quote, amount in (("£4 per plant is what the compost costs.", "£4 per plant", 4),
                                 ("The guide is paid £40 a walk.", "The guide is paid £40 a walk", 40),
                                 ("£40 per walk goes to the guide. The price is on the website.",
                                  "£40 per walk goes to the guide", 40),
                                 ("We are charged £3 a walk by the booking site.", "We are charged £3 a walk", 3)):
        read = [gbp("unit_cost", amount, quote, "unit_economics", per="plant" if "plant" in quote else "walk")]
        assert revenue_plan.item_price(context(business_model="Pay per walk", unit_economics=words,
                                               quantities=read)) is None, words


# --- a second pass over every answer set on the machine, 2026-12-07
def _typed(quantities, **facts):
    return {"prep": {"venture": {"customer_inputs": {"description": "", "intake": {"facts": facts, "quantities": quantities}}}}}


def test_the_plan_uses_the_price_and_capacity_the_figures_use():
    """A price per person-session was read by the wording as per session, the capacity put
    in sessions, and the report said the target needed four times what could be served
    while its own figures said a third."""
    said = _typed([{"kind": "price", "amount": 18, "currency": "GBP", "per": "person session", "said": "£18 a session per person"},
                   {"kind": "capacity", "amount": 480, "of": "person session", "period": "month", "said": "480 person sessions a month"},
                   {"kind": "goal_sales", "amount": 3000, "currency": "GBP", "period": "month", "said": "£3k a month in sales"}],
                  business_model="£18 a session per person, tea included",
                  service_capacity="12 people a session, two sessions a day, weekdays only, so about 480 person sessions a month",
                  success_target="£3k a month in sales by next autumn")
    planned = revenue_plan.plan(said)
    assert planned["reason"] is None and planned["years"][0]["unit"] == "person-session"
    assert planned["years"][0]["units"] == 2000 and planned["years"][0]["revenue"] == 36000


def test_a_goal_for_the_end_of_year_two_is_not_reached_in_month_twelve():
    said = _typed([{"kind": "price", "amount": 35, "currency": "GBP", "per": "seat", "period": "month", "said": "£35 per seat a month"},
                   {"kind": "goal_count", "amount": 600, "of": "seat", "by": "end of year two", "said": "600 seats by the end of year two"}],
                  business_model="£35 per seat a month", success_target="600 seats by the end of year two.")
    one, two, three = revenue_plan.plan(said)["years"]
    assert (one["units"], two["units"], three["units"]) == (150, 450, 600)
    assert "end of year 2" in one["basis"] and "month 12" not in one["basis"]


STARTER = {"kind": "price", "amount": 39, "currency": "USD", "per": "subscription", "period": "month",
           "said": "Starter $39 a month"}
PRO = {"kind": "price", "amount": 99, "currency": "USD", "per": "subscription", "period": "month", "said": "Pro $99 a month"}
SUBSCRIBERS = {"kind": "goal_count", "amount": 300, "of": "customer", "by": "month 12",
               "said": "300 paying customers by month 12"}


def _tiers(read):
    return _typed(read, business_model="Subscription. Starter $39 a month, Pro $99 a month. I expect about 70% Starter and 30% Pro.",
                  success_target="300 paying customers by month 12.")


def test_tiers_with_a_stated_mix_are_not_priced_at_the_mix():
    # One reader per figure (2026-12-11): no typed figure holds the mix ("about 70% Starter
    # and 30% Pro"), so the first tier the founder states stands and is shown back to
    # confirm. Until then year 1 was priced at the mix ($684 a year).
    first = revenue_plan.plan(_tiers([STARTER, PRO, SUBSCRIBERS]))["years"][0]
    assert first["price"] == 39 * 12 and "70% Starter" not in first["basis"]


def test_which_tier_stands_does_not_depend_on_the_order_the_reader_listed_them():
    assert revenue_plan.plan(_tiers([PRO, STARTER, SUBSCRIBERS]))["years"][0]["price"] == 39 * 12
