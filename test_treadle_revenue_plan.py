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
    first, second, _ = revenue_plan.plan(CAFE)["years"]
    assert "$450,000" in first["basis"]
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
    plan = revenue_plan.plan(context(success_target="$6,000 in revenue.", business_model="$110 a visit."))
    assert all("up_to" not in r and "most they could be" not in r["basis"] for r in plan["years"])


def test_later_years_never_pass_the_customers_there_are():
    small = context([count(250.0, "establishments", "United States", False)],
                    geography="United States", success_target="100 clinics in the first year.",
                    business_model="$39 per clinic per month.")
    plan = revenue_plan.plan(small)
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
    # Year 1 is under the 250 counted, so nothing was held back: the count is the most.
    assert not any("Held" in r["basis"] for r in revenue_plan.plan(small)["years"])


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
    assert rows(plan)[0][1] == 4000 and max(r["up_to"]["units"] for r in plan["years"][1:]) == 6240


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


def test_money_said_by_the_week_or_month_is_a_year_of_that_rate():
    # Read as the whole year until 2026-11-18, then dropped until 2026-12-01.
    assert revenue_plan.money_target("£2,500 per week by the summer") == 130000
    assert revenue_plan.money_target("£8k a month coming in, so £96k a year") == 96000
    assert revenue_plan.money_target("$450,000 in year one") == 450000
    # Someone else's take is not the founder's target.
    assert revenue_plan.money_target("make what my friend makes, about $8k a month") is None


# --- a goal for pay, not sales (2026-12-01: a month's take-home became year 1's revenue)
WINDOWS = context(success_target="Take home $4,000 a month by next spring.",
                  business_model="$50 a house for a standard clean.",
                  unit_economics="Water, soap and fuel about $10 a house.",
                  fixed_costs="Van $600, insurance $100, software $50, phone $50.",
                  service_capacity="8 houses a day, 5 days a week.")


def test_a_take_home_goal_is_pay_not_sales():
    goal = revenue_plan.read_target("Take home $4,000 a month by next spring.")
    assert (goal["basis"], goal["period"], goal["yearly"]) == ("take_home", "month", 48000)
    assert revenue_plan.money_target("Take home $4,000 a month by next spring.") is None
    assert revenue_plan.read_target("$60k profit in year two")["basis"] == "take_home"
    assert revenue_plan.read_target("$60k in sales in year two")["basis"] == "revenue"


def test_a_take_home_goal_is_not_shown_as_a_forecast_of_sales():
    # The sales it needs are a figure (test_treadle_economics), never a "Year 1" row.
    plan = revenue_plan.plan(WINDOWS)
    assert plan["years"] == [] and "pay and not sales" in plan["reason"]


def test_a_take_home_goal_with_no_costs_gives_no_rows_and_says_why():
    plan = revenue_plan.plan(context(success_target="Take home $4,000 a month.",
                                     business_model="$50 a house."))
    assert plan["years"] == [] and "pay and not sales" in plan["reason"]


def test_later_years_multiply_the_year_one_row_as_shown():
    plan = revenue_plan.plan(context(success_target="$6,000 in revenue.",
                                     business_model="$110 a visit."))
    units = [r["units"] for r in plan["years"]]
    assert units == [units[0]] * 3      # the rounded row above, held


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



def test_a_count_by_the_end_of_a_named_year_ramps_through_year_one():
    plan = revenue_plan.plan(context(success_target="250 paying teams by end of 2028.",
                                     business_model="$30 per team per month."))
    assert plan["years"][0]["units"] == 125 and "ramp" in plan["years"][0]["basis"]


def test_later_years_after_a_ramp_say_what_they_multiply():
    plan = revenue_plan.plan(context(success_target="250 paying teams by end of 2028.",
                                     business_model="$30 per team per month."))
    second = plan["years"][1]
    assert second["units"] == 250 and "250 teams reached by the end of year 1" in second["basis"]


# --- capacity shapes found on fresh briefs (2026-12-01)
def _cap(said, unit="cut", **more):
    return revenue_plan.stated_capacity(context(service_capacity=said, **more), unit)


def test_days_a_week_are_read_as_words_and_as_a_range_of_weekdays():
    assert _cap("8 cuts a day, five days a week")["yearly"] == 8 * 5 * 52
    assert _cap("8 cuts a day, open wednesday to sunday")["yearly"] == 8 * 5 * 52
    assert _cap("8 cuts a day, Mon-Sat")["yearly"] == 8 * 6 * 52


def test_a_rate_each_counts_the_people_named_and_is_left_out_when_they_are_not():
    assert _cap("about 10 cuts a day each when busy, me and Robin, open tuesday to saturday")["yearly"] == 10 * 2 * 5 * 52
    assert _cap("10 cuts a day each, the three of us, 5 days a week")["yearly"] == 10 * 3 * 5 * 52
    assert _cap("10 cuts a day each") is None


def test_the_founders_own_total_stands_over_the_one_worked_out():
    assert _cap("7 cuts a day, 5 days a week. so like 140 a month")["yearly"] == 140 * 12
    assert _cap("4 cuts a day, 5 days a week, so 20 a week if full")["yearly"] == 20 * 52


# --- review 2026-12-06: the words for pay count only where they govern the amount
def test_words_about_profit_or_a_living_do_not_turn_a_sales_goal_into_pay():
    for said in ("$200k revenue in year one, with a 15% profit margin.",
                 "$120k in sales, enough to make a living.",
                 "$8k a month coming in, net of refunds.",
                 "$10k a month in sales, a clear target."):
        assert revenue_plan.read_target(said)["basis"] == "revenue", said
        assert revenue_plan.money_target(said), said


def test_pay_said_of_the_amount_is_still_pay():
    for said in ("I want to clear $50k a year.", "net $5,000 a month", "$5k a month net",
                 "pay myself $3,000 a month", "a salary of $40k", "$4k a month in my pocket",
                 "$40k a year as my salary", "$60k profit in year two",
                 "enough to live on, say $3k a month take-home"):
        assert revenue_plan.read_target(said)["basis"] == "take_home", said


def test_month_to_month_is_not_a_range_of_weekdays():
    assert revenue_plan._days_a_week("we rent the unit month to month") is None
    assert revenue_plan._days_a_week("a monthly to yearly plan, sunny to wet") is None
    assert revenue_plan._days_a_week("open sat to sun") == 2
    assert revenue_plan._days_a_week("Tues-Sat") == 5
    assert revenue_plan._days_a_week("thurs through mondays") == 5


def test_money_said_as_sales_is_sales_whatever_else_the_sentence_says():
    assert revenue_plan.read_target("$5,000 a month in sales so I can pay myself")["basis"] == "revenue"
    assert revenue_plan.read_target("an income of $4k a month for the business")["basis"] == "revenue"
    assert revenue_plan.read_target("$4k a month for me")["basis"] == "take_home"


def test_pay_words_after_a_comma_are_about_something_else():
    for said in ("$10k a month, me and Sam run it", "$10k a month, profit will follow", "$20k a month, wages included",
                 "$50k a year, wages for two staff", "$10k a month, a salary for my helper"):
        assert revenue_plan.read_target(said)["basis"] == "revenue", said
    for said in ("$3,000 a month would be a good living", "$2k a month to live on", "$2k a month, enough for me"):
        assert revenue_plan.read_target(said)["basis"] == "take_home", said


def test_a_range_of_days_is_the_days_worked_whatever_else_is_said():
    assert revenue_plan._days_a_week("6 a day, Monday to Friday, no weekends") == 5
    assert revenue_plan._days_a_week("Tuesday to Saturday, closed Sundays") == 5


# --- found by scripts/treadle_figures.py on a stored report, 2026-12-06
def test_an_amount_the_founder_calls_the_price_is_the_price_wherever_it_is_said():
    """"£120 per walk is the price, £40 is paid to the guide" sat in the cost answer, where
    an amount per item is otherwise a cost: no price was read, and the report had no figure."""
    said = context(business_model="Pay per walk", unit_economics="£120 per walk is the price, £40 is paid to the guide.")
    assert revenue_plan.item_price(said) == (120.0, "walk", "£")
    for words in ("The price is £120 per walk, and £40 goes to the guide.", "Our price is about £120 a walk."):
        assert revenue_plan.item_price(context(business_model="Pay per walk", unit_economics=words)) == (120.0, "walk", "£"), words


def test_an_amount_per_item_in_the_cost_answer_is_still_not_a_price_unless_called_one():
    # "We are charged £3 a parcel" is a cost: who is charged is not something code can tell.
    for words in ("£4 per plant is what the compost costs.", "The guide is paid £40 a walk.",
                  "£40 per walk goes to the guide. The price is on the website.", "We are charged £3 a walk by the booking site."):
        assert revenue_plan.item_price(context(business_model="Pay per walk", unit_economics=words)) is None, words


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


def test_tiers_with_a_stated_mix_are_priced_at_the_mix_whichever_tier_was_read_first():
    said = _typed([{"kind": "price", "amount": 39, "currency": "USD", "per": "subscription", "period": "month", "said": "Starter $39 a month"},
                   {"kind": "price", "amount": 99, "currency": "USD", "per": "subscription", "period": "month", "said": "Pro $99 a month"},
                   {"kind": "goal_count", "amount": 300, "of": "customer", "by": "month 12", "said": "300 paying customers by month 12"}],
                  business_model="Subscription. Starter $39 a month, Pro $99 a month. I expect about 70% Starter and 30% Pro.",
                  success_target="300 paying customers by month 12.")
    first = revenue_plan.plan(said)["years"][0]
    assert first["price"] == 684 and "70% Starter" in first["basis"]
