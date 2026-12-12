"""The standard economics of a venture, worked out in code from what the founder stated.

Examples are written for these tests, not taken from any eval brief. Every figure is the
typed reading of the founder's words (plan item "one reader per figure"): each context
carries the records a reader gives for its answers, each quoting the answer verbatim.
"""
from __future__ import annotations

import pytest

from packs.market_research_next import quantity_reader as qr
from packs.market_research_next.analysis import economics


def context(quantities=None, **facts):
    return qr._context(facts, "", quantities)


def _money(kind, amount, per, said, field, cur, **more):
    return {"kind": kind, "amount": amount, "currency": cur, **({"per": per} if per else {}),
            "said": said, "field": field, **more}


def price(amount, per, said, field="business_model", cur="USD", **more):
    return _money("price", amount, per, said, field, cur, **more)


def cost(amount, per, said, field="unit_economics", cur="USD", **more):
    return _money("unit_cost", amount, per, said, field, cur, **more)


def share(fraction, said, field="unit_economics"):
    return {"kind": "unit_cost", "share": fraction, "said": said, "field": field}


def fixed(amount, label, said, field="fixed_costs", cur="USD", **more):
    return {"kind": "fixed_cost", "amount": amount, "currency": cur, "label": label, "said": said,
            "field": field, **more}


def capacity(amount, of, period, said, field="service_capacity", **more):
    return {"kind": "capacity", "amount": amount, "of": of, "period": period, "said": said, "field": field, **more}


def goal(amount, said, period="year", cur="USD", kind="goal_sales", field="success_target"):
    return {"kind": kind, "amount": amount, "currency": cur, "period": period, "said": said, "field": field}


def values(result):
    return {f["key"]: f["value"] for f in result["figures"]}


def test_a_stated_unit_cost_and_price_give_the_margin():
    out = values(economics.figures(context(
        [price(50, "lesson", "$50 per lesson"),
         cost(12, "lesson", "Each lesson costs us about $12 in room hire")],
        business_model="Lessons at $50 per lesson.",
        unit_economics="Each lesson costs us about $12 in room hire.")))
    assert (out["price"], out["unit_cost"], out["unit_margin"]) == (50, 12, 38)
    assert out["unit_margin_share"] == pytest.approx(0.76)


def test_an_itemised_unit_cost_is_added_up_and_the_charge_left_out():
    out = values(economics.figures(context(
        [cost(2.10, None, "Paper $2.10"), cost(0.90, None, "ink $0.90"), cost(3.00, None, "postage $3.00"),
         price(15, None, "We charge $15", field="unit_economics")],
        unit_economics="Paper $2.10, ink $0.90, postage $3.00. We charge $15.")))
    assert out["unit_cost"] == pytest.approx(6.0) and out["price"] == 15
    assert out["unit_margin"] == pytest.approx(9.0)


def test_an_average_price_said_without_a_verb_is_not_a_cost():
    # 2026-11-30 demo run: "Average job $85, parts about $15 a job." read as a $100 cost
    # and a margin of -$15, so the report's charts said each job lost money.
    out = values(economics.figures(context(
        [price(89, "tune-up", "tune-up $89"), price(25, "repair", "flat repair $25"),
         price(85, "job", "The average job is about $85"), cost(15, "job", "parts about $15 a job")],
        business_model="Pay per job: tune-up $89, flat repair $25. The average job is about $85.",
        unit_economics="Average job $85, parts about $15 a job.")))
    assert (out["unit_cost"], out["unit_margin"]) == (15, 70)


def test_a_total_given_before_its_parts_is_the_unit_cost():
    out = values(economics.figures(context(
        [price(10, "item", "£10 per item", cur="GBP"),
         {"ratio": True, "amount": 1, "unit": "hire", "per": "item", "said": "Hire at £10 per item",
          "field": "business_model"},
         cost(3.20, "hire", "Each hire costs us about £3.20", cur="GBP"),
         cost(2.00, None, "cleaning £2.00", cur="GBP"), cost(1.20, None, "wear £1.20", cur="GBP")],
        business_model="Hire at £10 per item.",
        unit_economics="Each hire costs us about £3.20: cleaning £2.00, wear £1.20.")))
    assert out["unit_cost"] == pytest.approx(3.2)


_LESSONS = [price(50, "lesson", "$50 per lesson"), cost(10, "lesson", "Each lesson costs us about $10"),
            fixed(3000, "rent", "Rent $3,000"), fixed(1000, "insurance", "insurance $1,000")]


def test_break_even_comes_from_fixed_costs_and_the_margin():
    out = values(economics.figures(context(
        _LESSONS,
        business_model="Lessons at $50 per lesson.",
        unit_economics="Each lesson costs us about $10.",
        monthly_cost_estimate="About $4,000 a month.",
        fixed_costs="Rent $3,000, insurance $1,000.")))
    assert out["fixed_costs_month"] == 4000 and out["fixed_costs_year"] == 48000
    assert out["break_even_month"] == 100 and out["break_even_year"] == 1200
    # No days were said, so there is no break-even a day: 365 calendar days was nobody's figure.
    assert "break_even_day" not in out


_STUDIO = dict(business_model="Studio hire, $40 an hour.",
               fixed_costs="Rent $2,100, staff $1,400.",
               monthly_cost_estimate="About $3,500 a month.",
               service_capacity="Open 50 hours a week.")
_STUDIO_READ = [price(40, "hour", "$40 an hour"), fixed(2100, "rent", "Rent $2,100"),
                fixed(1400, "staff", "staff $1,400"), capacity(50, "hour", "week", "Open 50 hours a week")]


def test_capacity_gives_the_most_revenue_and_the_share_break_even_needs():
    out = values(economics.figures(context(
        _STUDIO_READ + [cost(5, "hour", "About $5 per hour to run")],
        **_STUDIO, unit_economics="About $5 per hour to run. We charge $40 per hour.")))
    assert out["capacity_year"] == 2600 and out["revenue_at_capacity_year"] == 104000
    assert out["break_even_month"] == 100
    assert out["break_even_share_of_capacity"] == pytest.approx(100 / (2600 / 12), rel=0.01)


def test_a_revenue_target_is_set_against_capacity_and_fixed_costs():
    out = values(economics.figures(context(
        _STUDIO_READ + [goal(150000, "$150,000 in the first year")],
        **_STUDIO, success_target="$150,000 in the first year.")))
    assert out["target_revenue"] == 150000
    assert out["target_over_capacity"] == 150000 - 104000
    assert "target_below_fixed_costs" not in out


def test_churn_and_acquisition_cost_in_words_alone_give_no_lifetime():
    # The word-pattern reader is gone (step 8): it took "annual churn 20%" as monthly and a
    # rival's rate as the founder's. Lifetime figures come from the typed reading only
    # (test_treadle_lifetime.py).
    out = values(economics.figures(context(
        business_model="Subscription, $30 a month.",
        unit_economics="Each box costs $22 to make and ship.",
        acquisition_channels="Paid social; about $50 per new subscriber.",
        constraints="Monthly churn is about 10%.")))
    assert "lifetime_margin" not in out and "acquisition_cost" not in out


def test_every_figure_says_how_it_was_worked_out():
    result = economics.figures(context([price(50, "lesson", "$50 per lesson"),
                                        cost(12, "lesson", "Each lesson costs us about $12")],
                                       business_model="Lessons at $50 per lesson.",
                                       unit_economics="Each lesson costs us about $12."))
    assert result["figures"]
    for figure in result["figures"]:
        assert figure["formula"] and figure["basis"] in ("founder", "calculated")


def test_nothing_stated_gives_no_figures():
    assert economics.figures(context())["figures"] == []
    assert economics.figures({})["figures"] == []


def test_a_subscriptions_break_even_is_paying_customers_not_days():
    out = {f["key"]: f for f in economics.figures(context(
        [price(30, None, "Subscription, $30 a month", period="month"),
         cost(20, None, "Each box costs $20 to make and ship"),
         fixed(1500, "rent", "Rent $1,500"), fixed(500, "software", "software $500")],
        business_model="Subscription, $30 a month.",
        unit_economics="Each box costs $20 to make and ship.",
        monthly_cost_estimate="About $2,000 a month.",
        fixed_costs="Rent $1,500, software $500."))["figures"]}
    assert out["break_even_month"]["value"] == 200
    assert out["break_even_month"]["unit"] == "paying customers"
    assert "break_even_day" not in out and "break_even_year" not in out


_SESSIONS = dict(unit_economics="Each session costs us about $4. The average session is about $20.")
_SESSIONS_READ = [cost(4, "session", "Each session costs us about $4"),
                  price(20, "session", "The average session is about $20", field="unit_economics")]


def test_a_price_given_as_an_average_is_the_price():
    out = values(economics.figures(context(
        _SESSIONS_READ + [fixed(1000, "rent", "Rent $1,000"), fixed(200, "insurance", "insurance $200")],
        **_SESSIONS, fixed_costs="Rent $1,000, insurance $200.", monthly_cost_estimate="About $1,200 a month.")))
    assert (out["price"], out["unit_margin"], out["break_even_month"]) == (20, 16, 75)


def test_a_stated_limit_is_still_capacity():
    out = values(economics.figures(context(
        _SESSIONS_READ + [capacity(50, "session", "week", "We can run 50 sessions a week")],
        **_SESSIONS, service_capacity="We can run 50 sessions a week.")))
    assert out["capacity_year"] == 2600 and "starting_volume_month" not in out


def test_a_cost_per_visit_is_not_taken_off_a_price_per_item():
    # 2026-11-18: "£9 a visit" off "£4 per plant" gave a margin of -£5 in Key figures.
    facts = context([price(4, "item", "£4 per item per month plus VAT", cur="GBP", period="month", vat="excluded"),
                     cost(9, "visit", "Each visit costs about £9 in fuel and parking", cur="GBP")],
                    business_model="£4 per item per month plus VAT, minimum 15.",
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
_MOBILE_READ = [price(30, "clean", "Small clean £30", cur="GBP"), price(90, "clean", "full clean £90", cur="GBP"),
                price(60, "job", "Average job comes out around £60", field="unit_economics", cur="GBP"),
                cost(5, "job", "Supplies average about £5 a job", cur="GBP"),
                cost(3, "job", "fuel maybe £3 a job", cur="GBP"), share(0.02, "card fees 2%")]


def test_an_average_that_comes_out_around_a_price_is_the_price():
    out = values(economics.figures(context(_MOBILE_READ, **_MOBILE)))
    assert out["price"] == 60


def test_a_card_fee_percent_is_part_of_the_cost_of_one_sale():
    out = values(economics.figures(context(_MOBILE_READ, **_MOBILE)))
    assert out["unit_cost"] == pytest.approx(5 + 3 + 0.02 * 60)
    assert out["unit_margin"] == pytest.approx(60 - 9.2)


def test_the_share_of_capacity_a_money_target_needs_is_worked_out():
    out = values(economics.figures(context(
        [price(50, "job", "The average job is about £50", field="unit_economics", cur="GBP"),
         capacity(10, "job", "day", "We can do 10 jobs a day, 5 days a week, 50 weeks a year",
                  days_a_week=5, weeks_a_year=50),
         goal(75000, "£75,000 in year two", cur="GBP")],
        business_model="Pay per job.", unit_economics="The average job is about £50.",
        service_capacity="We can do 10 jobs a day, 5 days a week, 50 weeks a year.",
        success_target="£75,000 in year two.")))
    assert out["target_share_of_capacity"] == pytest.approx(75000 / 50 / 2500)


def test_a_target_is_not_called_first_year_when_the_founder_said_otherwise():
    figures = economics.figures(context([goal(75000, "£75,000 in year two", cur="GBP")],
                                        business_model="Pay per job.",
                                        success_target="£75,000 in year two."))["figures"]
    label = next(f["label"] for f in figures if f["key"] == "target_revenue")
    assert "First-year" not in label


# ------------------------------------------------------------------ 2026-11-20 beta review
def labels(result):
    return {f["key"]: f["label"] for f in result["figures"]}


def test_a_total_given_after_its_parts_is_not_added_to_them():
    """Six parts then "about $10 all in" read as $20 a unit: the parts plus their own total."""
    out = values(economics.figures(context(
        [price(12, "bar", "$12 a bar"), cost(1.50, None, "Oils $1.50"), cost(0.50, None, "lye $0.50"),
         cost(1.00, None, "mould wear $1.00"), cost(1.00, None, "wrap $1.00"),
         cost(4, "bar", "About $4 a bar all in")],
        business_model="Soap at $12 a bar.",
        unit_economics="Oils $1.50, lye $0.50, mould wear $1.00, wrap $1.00. About $4 a bar all in.")))
    assert out["unit_cost"] == pytest.approx(4.0)


def test_break_even_a_day_counts_the_days_worked():
    out = values(economics.figures(context(
        [price(60, "repair", "£60 per repair", cur="GBP"), cost(20, "repair", "Parts cost about £20 a repair", cur="GBP"),
         fixed(1200, "workshop", "Workshop £1,200", cur="GBP"), fixed(400, "insurance", "insurance £400", cur="GBP"),
         capacity(6, "repair", "day", "I can do 6 repairs a day, 4 days a week, 46 weeks a year",
                  days_a_week=4, weeks_a_year=46)],
        business_model="Repairs at £60 per repair.",
        unit_economics="Parts cost about £20 a repair.",
        fixed_costs="Workshop £1,200, insurance £400.",
        service_capacity="I can do 6 repairs a day, 4 days a week, 46 weeks a year.")))
    assert out["break_even_month"] == pytest.approx(40)
    assert out["break_even_day"] == pytest.approx(40 * 12 / (4 * 46), rel=0.001)


def test_without_working_days_there_is_no_break_even_a_day():
    out = values(economics.figures(context(
        [price(8, "juice", "$8 per juice"), cost(3, "juice", "A juice costs about $3 in fruit and cup"),
         fixed(3000, "rent", "Rent $3,000"), fixed(4300, "staff", "staff $4,300")],
        business_model="Juices at $8 per juice.",
        unit_economics="A juice costs about $3 in fruit and cup.",
        fixed_costs="Rent $3,000, staff $4,300.")))
    assert "break_even_day" not in out and out["break_even_month"] == 1460


def test_a_monthly_seat_price_has_no_daily_or_yearly_break_even():
    out = values(economics.figures(context(
        [price(25, "user", "$25 per user per month", period="month"),
         cost(5, "user", "Hosting costs about $5 per user"),
         fixed(6000, "developers", "Developers $6,000"), fixed(400, "tools", "tools $400")],
        business_model="Subscription, $25 per user per month.",
        unit_economics="Hosting costs about $5 per user.",
        fixed_costs="Developers $6,000, tools $400.")))
    assert out["break_even_month"] == pytest.approx(320)
    assert "break_even_day" not in out and "break_even_year" not in out


def test_break_even_says_when_it_leaves_out_the_founders_pay():
    classes = [price(15, "class", "£15 per class", cur="GBP"), cost(5, "class", "Each class costs £5", cur="GBP"),
               fixed(800, "hall hire", "Hall hire £800", cur="GBP"), fixed(100, "insurance", "insurance £100", cur="GBP")]
    without = labels(economics.figures(context(
        classes + [fixed(1100, "instructor wages", "instructor wages £1,100", cur="GBP")],
        business_model="Classes at £15 per class.", unit_economics="Each class costs £5.",
        fixed_costs="Hall hire £800, insurance £100, instructor wages £1,100.")))
    assert "before any pay for the founder" in without["break_even_month"]
    assert "before any pay for the founder" in without["fixed_costs_month"]
    paid = labels(economics.figures(context(
        classes + [fixed(1100, "my wage", "my wage £1,100", cur="GBP", owner_pay=True)],
        business_model="Classes at £15 per class.", unit_economics="Each class costs £5.",
        fixed_costs="Hall hire £800, insurance £100, my wage £1,100.")))
    assert "founder" not in paid["break_even_month"]


def test_two_channel_prices_give_each_channel_and_no_mix():
    # The marketplace's 10% is the reader's unit cost of a share; the wholesale margin is
    # the typed second price less the cost of one sale at it. The mix of sales between the
    # channels is no typed figure: no blended margin is worked out from words.
    out = values(economics.figures(context(
        [price(40, "print", "Retail $40 a print"), price(20, "print", "Wholesale $20", channel="wholesale"),
         share(0.10, "a marketplace that takes 10%", field="business_model"),
         cost(8, "print", "Paper and ink about $8 a print all in"),
         fixed(2000, "studio", "Studio $2,000"), fixed(1000, "assistant", "assistant $1,000")],
        business_model="Retail $40 a print. Wholesale $20, through a marketplace that takes 10%.",
        unit_economics="Paper and ink about $8 a print all in.",
        fixed_costs="Studio $2,000, assistant $1,000.",
        success_target="Sell 3,000 prints next year, about a quarter wholesale.")))
    assert out["wholesale_price"] == 20
    assert out["wholesale_margin"] == pytest.approx(20 * 0.9 - 8)
    assert out["break_even_month_all_wholesale"] == pytest.approx(3000 / 10)
    assert "blended_margin" not in out and "break_even_month_blended" not in out


def test_a_planned_hire_is_run_through_break_even():
    out = values(economics.figures(context(
        [price(20, "walk", "£20 per walk", cur="GBP"), cost(4, "walk", "Each walk costs £4", cur="GBP"),
         fixed(300, "van", "Van £300", cur="GBP"), fixed(100, "insurance", "insurance £100", cur="GBP"),
         fixed(1200, "my wage", "my wage £1,200", cur="GBP", owner_pay=True),
         fixed(1600, "second walker", "roughly £1,600 a month", field="scalability", cur="GBP", period="month")],
        business_model="Walks at £20 per walk.", unit_economics="Each walk costs £4.",
        fixed_costs="Van £300, insurance £100, my wage £1,200.",
        scalability="Take on a second walker at about 120 walks a month, roughly £1,600 a month.")))
    assert out["planned_hire_cost"] == 1600
    assert out["fixed_costs_month_after_hire"] == pytest.approx(3200)
    assert out["break_even_month_after_hire"] == pytest.approx(200)
    assert "planned_hire_at" not in out        # "at about 120 walks" is no typed figure


# --- a goal for pay, not sales (2026-12-01)
_HOUSES = dict(business_model="$50 a house for a standard clean.",
               unit_economics="Water, soap and fuel about $10 a house.",
               fixed_costs="Van $600, insurance $100, software $50, phone $50.")
_HOUSES_READ = [price(50, "house", "$50 a house"), cost(10, "house", "Water, soap and fuel about $10 a house"),
                fixed(600, "van", "Van $600"), fixed(100, "insurance", "insurance $100"),
                fixed(50, "software", "software $50"), fixed(50, "phone", "phone $50")]


def test_a_take_home_goal_gives_the_sales_a_month_that_leave_it():
    windows = context(_HOUSES_READ + [
        goal(4000, "Take home $4,000 a month", period="month", kind="goal_pay"),
        capacity(8, "house", "day", "8 houses a day, 5 days a week", days_a_week=5)],
        **_HOUSES, success_target="Take home $4,000 a month by next spring.",
        service_capacity="8 houses a day, 5 days a week.")
    found = {f["key"]: f for f in economics.figures(windows)["figures"]}
    assert found["target_take_home"]["value"] == 4000
    assert found["sales_for_take_home"]["value"] == 120
    assert "target_revenue" not in found
    assert round(found["take_home_share_of_capacity"]["value"], 3) == round(1440 / (8 * 5 * 52), 3)


def test_a_sales_target_says_what_the_founder_keeps_at_it():
    # 2026-12-01: a sales goal was read as if it were income.
    ctx = context(_HOUSES_READ + [goal(6000, "$6,000 a month in sales", period="month")],
                  **_HOUSES,
                  success_target="$6,000 a month in sales.")
    found = {f["key"]: f for f in economics.figures(ctx)["figures"]}
    # 6,000 / 50 x 40 = 4,800 kept from sales, less 800 of fixed costs.
    assert found["kept_at_target"]["value"] == 4000


_ALL_IN = dict(business_model="£40 a session, VAT included.",
               unit_economics="About £4 a session in materials.",
               fixed_costs="Rent £1,000, insurance £100, software £100.")
_ALL_IN_READ = [price(40, "session", "£40 a session, VAT included", cur="GBP", vat="included"),
                cost(4, "session", "About £4 a session in materials", cur="GBP"),
                fixed(1000, "rent", "Rent £1,000", cur="GBP"), fixed(100, "insurance", "insurance £100", cur="GBP"),
                fixed(100, "software", "software £100", cur="GBP")]


def test_vat_comes_off_what_is_kept_when_prices_include_it_over_the_threshold():
    ctx = context(_ALL_IN_READ + [goal(9000, "£9k a month coming in", period="month", cur="GBP")],
                  **_ALL_IN, success_target="£9k a month coming in.")
    found = {f["key"]: f for f in economics.figures(ctx)["figures"]}
    # 108,000 a year / 40 = 2,700 sessions; each keeps 36 - 40/6; a month less 1,200 rent etc.
    assert round(found["kept_at_target"]["value"], 2) == round(2700 * (36 - 40 / 6) / 12 - 1200, 2)
    assert "after VAT" in found["kept_at_target"]["formula"]


# --- price shapes found against fresh briefs (2026-12-01)
SEATS = context(
    [price(45, "seat", "$45 per team member seat per month", period="month"),
     price(450, "seat", "$450 a year if they pay up front", period="year", channel="annual"),
     cost(5, "seat", "call it $5 a seat"),
     fixed(300, "hosting", "Hosting $300"), fixed(2000, "developer", "developer $2,000"),
     fixed(50, "support tool", "support tool $50"), fixed(150, "ads", "ads $150")],
    business_model="$45 per team member seat per month, or $450 a year if they pay up front.",
    unit_economics="Payment fees and storage, call it $5 a seat.",
    fixed_costs="Hosting $300, developer $2,000, support tool $50, ads $150.")


def test_a_price_billed_two_ways_with_a_long_unit_is_one_seat_price():
    from packs.market_research_next.analysis import sizing
    assert sizing.founder_price(SEATS)[0] == 540
    found = {f["key"]: f for f in economics.figures(SEATS)["figures"]}
    # 2,500 / (45 - 5) = 62.5, so 63 paying seats a month, and no "seats a day".
    assert found["break_even_month"]["value"] == 63
    assert "break_even_day" not in found and "break_even_year" not in found


def test_tiers_are_still_not_one_price():
    from packs.market_research_next.analysis import sizing
    tiers = {"prep": {"venture": {"customer_inputs": {"intake": {"facts": {
        "business_model": "Starter $39 a month, Pro $99 a month."}}}}}}
    assert sizing.founder_price(tiers)[0] is None


def test_break_even_is_a_whole_number_of_sales():
    ctx = context([price(50, "house", "$50 a house"), cost(10, "house", "About $10 a house"),
                   fixed(600, "van", "Van $600"), fixed(105, "insurance", "insurance $105")],
                  business_model="$50 a house.", unit_economics="About $10 a house.",
                  fixed_costs="Van $600, insurance $105.")
    found = {f["key"]: f for f in economics.figures(ctx)["figures"]}
    assert found["break_even_month"]["value"] == 18   # 705 / 40 = 17.6


_JARS = [price(12, "jar", "$12 a jar at the market"), cost(2.80, "jar", "fruit and sugar about $2.80 a jar"),
         cost(0.45, None, "lid and label 45 cents")]


def test_a_cost_in_cents_or_pence_is_part_of_the_cost_of_one_sale():
    # 2026-12-01: "label 65 cents" beside "$3.10" was left out of the cost.
    ctx = context(_JARS, business_model="$12 a jar at the market.",
                  unit_economics="fruit and sugar about $2.80 a jar, lid and label 45 cents")
    assert round(economics.unit_cost(ctx, "jar", 12.0), 2) == 3.25


# --- shapes found against fresh briefs, second round (2026-12-01)
_JOBS = {"business_model": "$90 a clean for a standard house.",
         "unit_economics": "soap and pads maybe $6 a house. fuel about $9 a stop. card fees 3%",
         "fixed_costs": "Van $500, insurance $120, phone $40.",
         "service_capacity": "5 houses a day, 5 days a week."}
_JOBS_READ = [price(90, "clean", "$90 a clean"),
              {"ratio": True, "amount": 1, "unit": "house", "per": "clean",
               "said": "$90 a clean for a standard house", "field": "business_model"},
              cost(6, "house", "soap and pads maybe $6 a house"), cost(9, "stop", "fuel about $9 a stop"),
              share(0.03, "card fees 3%"),
              fixed(500, "van", "Van $500"), fixed(120, "insurance", "insurance $120"), fixed(40, "phone", "phone $40"),
              capacity(5, "house", "day", "5 houses a day, 5 days a week", days_a_week=5)]
#: The founder's yes to the review page's "Is one clean one stop?": nothing in the answers
#: ties a stop to a clean, so the one reader leaves it to be asked.
_ONE_STOP = {"number_answer_units_stop": "One clean is one stop."}
JOBS = context(_JOBS_READ, **_JOBS, **_ONE_STOP)


def test_a_cost_said_in_another_word_for_the_sale_is_the_cost_of_one_sale():
    found = {f["key"]: f for f in economics.figures(JOBS)["figures"]}
    assert round(found["unit_cost"]["value"], 2) == 17.70           # 6 + 9 + 3% of 90
    assert found["break_even_month"]["value"] == 10                 # 660 / 72.30 = 9.13


def test_a_cost_in_a_word_nothing_ties_to_the_sale_gives_no_cost_until_asked():
    # One reader: "a stop" is tied to "a clean" by the founder's answer, never by a word
    # pattern. Unanswered, there is no cost of one sale and no break-even.
    found = {f["key"] for f in economics.figures(context(_JOBS_READ, **_JOBS))["figures"]}
    assert "price" in found and "unit_cost" not in found and "break_even_month" not in found


def test_a_stated_count_keeps_a_cost_unit_apart_from_the_sale():
    from packs.market_research_next.analysis import revenue_plan
    facts = {"business_model": "£5 per tank per month.",
             "unit_economics": "each visit costs us about £12, 2 visits a month",
             "service_capacity": "30 visits a week"}
    ctx = {"prep": {"venture": {"customer_inputs": {"intake": {"facts": facts}}}}}
    assert not revenue_plan.same_sale(ctx, "visit", "tank")
    assert not revenue_plan.same_sale(JOBS, "client", "clean")
    assert not revenue_plan.same_sale(JOBS, "hour", "clean")
    assert revenue_plan.same_sale(JOBS, "house", "clean") and revenue_plan.same_sale(JOBS, "stop", "clean")


def test_a_wholesale_price_said_before_the_word_gives_its_own_break_even():
    ctx = context(
        _JARS + [price(7, "jar", "$7 a jar wholesale to shops", channel="wholesale"),
                 fixed(900, "kitchen", "Kitchen $900"), fixed(100, "stall", "stall $100"),
                 fixed(50, "insurance", "insurance $50"), goal(9000, "$9k a month in sales", period="month")],
        business_model="$12 a jar at the market and online, $7 a jar wholesale to shops",
        unit_economics="fruit and sugar about $2.80 a jar, lid and label 45 cents",
        fixed_costs="Kitchen $900, stall $100, insurance $50.",
        success_target="$9k a month in sales, mostly wholesale")
    found = {f["key"]: f for f in economics.figures(ctx)["figures"]}
    assert found["wholesale_price"]["value"] == 7
    assert round(found["break_even_month_all_wholesale"]["value"]) == 280     # 1,050 / 3.75
    # Sold at two prices, the target has no single answer for what it leaves.
    assert "kept_at_target" not in found


def test_a_sum_of_items_is_worked_out_and_one_stated_total_is_the_founders():
    found = {f["key"]: f for f in economics.figures(JOBS)["figures"]}
    assert found["fixed_costs_month"]["basis"] == "calculated"


def test_prices_that_include_vat_give_the_margin_and_break_even_once_it_is_charged():
    found = {f["key"]: f for f in economics.figures(context(_ALL_IN_READ, **_ALL_IN))["figures"]}
    assert round(found["margin_after_vat"]["value"], 2) == round(36 - 40 / 6, 2)
    assert found["break_even_month_after_vat"]["value"] == 41            # 1,200 / 29.33 = 40.9


def test_a_share_someone_takes_of_each_sale_is_part_of_its_cost():
    ctx = context([price(80, "visit", "$80 a visit"), cost(5, "visit", "supplies maybe $5 a visit"),
                   share(0.025, "the card reader takes 2.5%")],
                  business_model="$80 a visit.", unit_economics="supplies maybe $5 a visit. the card reader takes 2.5%")
    assert economics.unit_cost(ctx, "visit", 80.0) == 7.0
    # The same fee quoted by two records is one fee, counted once, not twice.
    ctx = context([price(80, "visit", "$80 a visit"), cost(5, "visit", "supplies $5 a visit"),
                   share(0.025, "card fees take 2.5%"), share(0.025, "take 2.5%")],
                  business_model="$80 a visit.", unit_economics="supplies $5 a visit, card fees take 2.5%")
    assert economics.unit_cost(ctx, "visit", 80.0) == 7.0


def test_a_yearly_option_said_without_a_period_is_the_same_seat_price():
    from packs.market_research_next.analysis import sizing
    ctx = context([price(20, "desk", "$20 per desk per month", period="month"),
                   price(200, "desk", "$200 a desk if they pay for the year", period="year", channel="annual")],
                  business_model="$20 per desk per month, or $200 a desk if they pay for the year.")
    assert sizing.founder_price(ctx)[0] == 240
    tiers = {"prep": {"venture": {"customer_inputs": {"intake": {"facts": {
        "business_model": "$20 per desk per month, enterprise is $900."}}}}}}
    assert sizing.founder_price(tiers)[0] is None


def test_a_price_said_again_in_the_cost_answer_is_not_a_cost():
    ctx = context(
        [price(12, "jar", "$12 a jar at the market"), price(7, "jar", "$7 a jar wholesale to shops", channel="wholesale"),
         cost(0.80, "jar", "the jar is 80 cents"), cost(0.20, "jar", "the label 20 cents"),
         cost(2, "jar", "fruit about $2"),
         fixed(600, "kitchen", "Kitchen $600"), fixed(100, "stall", "stall $100"), fixed(50, "insurance", "insurance $50")],
        business_model="$12 a jar at the market. $7 a jar wholesale to shops. about half and half by jars.",
        unit_economics="$12 retail, $7 wholesale. per jar: the jar is 80 cents, the label 20 cents, fruit about $2.",
        fixed_costs="Kitchen $600, stall $100, insurance $50.")
    found = {f["key"]: f for f in economics.figures(ctx)["figures"]}
    assert found["unit_cost"]["value"] == 3.0 and found["unit_margin"]["value"] == 9.0
    assert found["wholesale_margin"]["value"] == 4.0
    # "about half and half" is no typed figure: no share of sales and no blended margin.
    assert "wholesale_share" not in found and "blended_margin" not in found


def test_a_cost_at_or_above_the_price_gives_no_margin_and_no_break_even():
    ctx = context([price(10, "box", "$10 a box"), cost(14, "box", "each box costs us about $14 to make"),
                   fixed(500, "rent", "Rent $500"), fixed(50, "phone", "phone $50")],
                  business_model="$10 a box.", unit_economics="each box costs us about $14 to make",
                  fixed_costs="Rent $500, phone $50.")
    keys = {f["key"] for f in economics.figures(ctx)["figures"]}
    assert "price" in keys
    assert "unit_margin" not in keys and "break_even_month" not in keys


def test_a_target_sold_at_two_prices_gives_its_share_of_capacity_at_each():
    ctx = context([price(12, "jar", "$12 a jar at the market"),
                   price(6, "jar", "$6 a jar wholesale to shops", channel="wholesale"),
                   cost(3, "jar", "about $3 a jar"), fixed(900, "kitchen", "Kitchen $900"), fixed(100, "stall", "stall $100"),
                   capacity(500, "jar", "month", "500 jars a month"),
                   goal(4800, "$4,800 a month in sales", period="month")],
                  business_model="$12 a jar at the market, $6 a jar wholesale to shops",
                  unit_economics="about $3 a jar", fixed_costs="Kitchen $900, stall $100.",
                  service_capacity="500 jars a month", success_target="$4,800 a month in sales, mostly wholesale")
    found = {f["key"]: f for f in economics.figures(ctx)["figures"]}
    assert round(found["target_share_of_capacity"]["value"], 2) == 0.8                 # 400 of 500
    assert round(found["target_share_of_capacity_all_wholesale"]["value"], 2) == 1.6   # 800 of 500


# --- review 2026-12-06
def test_a_cost_that_equals_a_price_is_still_a_cost_unless_it_is_said_as_a_price():
    ctx = context([price(20, "class", "$20 a class"), price(5, "booking fee", "a $5 booking fee"),
                   cost(5, "class", "$5 for materials per class"), cost(2, None, "$2 for the room")],
                  business_model="$20 a class plus a $5 booking fee.",
                  unit_economics="$5 for materials per class, $2 for the room.")
    assert economics.unit_cost(ctx, "class", 20.0) == 7


# --- found by scripts/treadle_figures.py on a stored report, 2026-12-06
def test_a_price_said_in_the_cost_answer_is_the_price_and_not_one_of_the_costs():
    said = context([price(120, "walk", "£120 per walk is the price", field="unit_economics", cur="GBP"),
                    cost(40, "walk", "£40 is paid to the guide", cur="GBP")],
                   business_model="Pay per walk", unit_economics="£120 per walk is the price, £40 is paid to the guide.")
    by_key = {f["key"]: f["value"] for f in economics.figures(said)["figures"]}
    assert (by_key["price"], by_key["unit_cost"], by_key["unit_margin"]) == (120, 40, 80)


# --- a second pass over every answer set on the machine, 2026-12-07
def test_a_subscription_is_not_also_a_membership_beside_itself():
    said = {"prep": {"venture": {"customer_inputs": {"description": "", "intake": {"facts": {
        "business_model": "Subscription, $26 a month for one 12 lb box.", "success_target": "2,000 active subscribers by the end of month 12."},
        "quantities": [{"kind": "price", "amount": 26, "currency": "USD", "per": "box", "said": "$26 a month for one 12 lb box"}]}}}}}
    made = {f["key"]: f for f in economics.figures(said)["figures"]}
    assert "price" in made and not any(key.startswith("member") for key in made)


def test_a_unit_is_made_plural_as_a_reader_would_write_it():
    assert [economics.many(u) for u in ("box", "class", "lunch", "jar", "person-session")] == [
        "boxes", "classes", "lunches", "jars", "person-sessions"]


# --- found by the first real run with one author, 2026-12-08: four notes and the author all
# wrote that the goal "needs 195.5955 lessons a month". Break-even was made a whole sale on
# 2026-12-01 for the same reason; the goal had not been.
def test_the_sales_a_goal_needs_are_whole_sales_as_break_even_is():
    from test_treadle_quantity_calculator import context

    said = "$90 a visit. supplies $10 a visit. van $700 a month. take home $4,000 a month. I can do 100 visits a month"
    found = {f["key"]: f for f in economics.figures(context(said, [
        {"kind": "price", "amount": 90, "currency": "USD", "per": "visit", "said": "$90 a visit"},
        {"kind": "unit_cost", "amount": 10, "currency": "USD", "per": "visit", "said": "supplies $10 a visit"},
        {"kind": "fixed_cost", "amount": 700, "currency": "USD", "period": "month", "label": "van", "said": "van $700 a month"},
        {"kind": "goal_pay", "amount": 4000, "currency": "USD", "period": "month", "said": "take home $4,000 a month"},
        {"kind": "capacity", "amount": 100, "per": "visit", "period": "month", "said": "100 visits a month"}]))["figures"]}
    assert found["sales_for_take_home"]["value"] == 59                 # (4,000 + 700) / 80 is 58.75
    assert "whole" in found["sales_for_take_home"]["formula"]
    # And what follows from it is worked out from the whole number, so the three agree.
    assert found["revenue_for_take_home"]["value"] == 59 * 12 * 90
    if "take_home_share_of_capacity" in found:
        assert found["take_home_share_of_capacity"]["value"] == pytest.approx(59 * 12 / found["capacity_year"]["value"])
