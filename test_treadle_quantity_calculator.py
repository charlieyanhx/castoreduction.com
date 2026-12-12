"""The calculator uses the founder's typed quantities first: each shape that left a report
without a figure on 2026-12-02, typed, gives the figure."""
from __future__ import annotations

from packs.market_research_next.analysis import economics, founder_costs, revenue_plan, sizing, vat
from packs.market_research_next.quantity import founder_numbers


def context(said, quantities, **facts):
    return {"prep": {"venture": {"customer_inputs": {"description": said, "intake": {
        "facts": facts, "quantities": quantities}}}}}


def figures(ctx):
    return {f["key"]: f for f in economics.figures(ctx)["figures"]}


CLUB = ("£45 a day per child, that's what parents pay. snacks and craft stuff about £3 a child a day. "
        "hall hire £1,400 a month, insurance £600 a year, two helpers £1,800 a month, rates I don't know yet. "
        "licensed for 24 children, monday to friday, so about 480 child days a month. want £12k a month coming in")
CLUB_TYPED = [
    {"kind": "price", "amount": 45, "currency": "GBP", "per": "child day", "vat": "included", "said": "£45 a day per child"},
    {"kind": "unit_cost", "amount": 3, "currency": "GBP", "per": "child day", "said": "snacks and craft stuff about £3 a child a day"},
    {"kind": "fixed_cost", "amount": 1400, "currency": "GBP", "period": "month", "label": "hall hire", "said": "hall hire £1,400 a month"},
    {"kind": "fixed_cost", "amount": 600, "currency": "GBP", "period": "year", "label": "insurance", "said": "insurance £600 a year"},
    {"kind": "fixed_cost", "amount": 1800, "currency": "GBP", "period": "month", "label": "two helpers", "said": "two helpers £1,800 a month"},
    {"kind": "fixed_cost", "label": "rates", "said": "rates I don't know yet"},
    {"kind": "capacity", "amount": 480, "of": "child day", "period": "month", "said": "so about 480 child days a month"},
    {"kind": "goal_sales", "amount": 12000, "currency": "GBP", "period": "month", "said": "want £12k a month coming in"},
]


def test_a_price_per_day_per_person_is_read_and_everything_after_it_is_worked_out():
    # The words alone gave no price, margin or break-even for this shape.
    found = figures(context(CLUB, CLUB_TYPED))
    assert found["price"]["value"] == 45 and found["unit_margin"]["value"] == 42
    assert found["fixed_costs_month"]["value"] == 3250                 # 1,400 + 50 + 1,800
    assert found["break_even_month"]["value"] == 78                    # 3,250 / 42 = 77.4
    assert found["capacity_year"]["value"] == 480 * 12
    assert found["target_revenue"]["value"] == 144000
    assert "break_even_month_after_vat" in found                       # VAT basis read from the price


def test_a_cost_the_founder_cannot_price_is_named_and_left_out():
    told = founder_costs.checks(context(CLUB, CLUB_TYPED))
    assert any("rates" in t and "Not priced yet" in t for t in told)


def test_vat_basis_and_the_threshold_come_from_the_typed_price_and_goal():
    ctx = context(CLUB, CLUB_TYPED)
    assert vat.basis(ctx) == "included"
    assert any("£144,000" in t and "£90,000" in t for t in vat.checks(ctx))


def test_capacity_in_batches_is_converted_to_the_unit_sold():
    said = "$12 a jar. one batch is 48 jars. i can do 3 batches a week"
    ctx = context(said, [
        {"kind": "price", "amount": 12, "currency": "USD", "per": "jar", "said": "$12 a jar"},
        {"kind": "capacity", "amount": 3, "of": "batch", "period": "week", "said": "i can do 3 batches a week"},
        {"ratio": True, "amount": 48, "unit": "jar", "per": "batch", "said": "one batch is 48 jars"}])
    assert revenue_plan.stated_capacity(ctx, "jar")["yearly"] == 3 * 52 * 48


def test_a_goal_in_teams_is_priced_through_the_desks_each_team_has():
    # One team was priced as one desk: revenue a quarter of what the founder's own figures say.
    said = "$20 per desk per month. usually 4 desks a team. 50 paying teams by the end of 2028"
    ctx = context(said, [
        {"kind": "price", "amount": 20, "currency": "USD", "per": "desk", "period": "month", "said": "$20 per desk per month"},
        {"kind": "goal_count", "amount": 50, "of": "team", "by": "end of 2028", "said": "50 paying teams by the end of 2028"},
        {"ratio": True, "amount": 4, "unit": "desk", "per": "team", "said": "usually 4 desks a team"}],
        business_model="$20 per desk per month.", success_target="50 paying teams by the end of 2028")
    assert sizing.founder_price(ctx)[0] == 240 and sizing.priced_per(ctx) == "desk"
    first = revenue_plan.plan(ctx)["years"][0]
    assert (first["unit"], first["price"], first["units"]) == ("team", 960.0, 25)   # ramp to 50, 4 desks each
    assert "4 desks a team" in first["basis"]


def test_later_years_stop_at_the_founders_own_limit_on_customers():
    said = "$20 per desk per month. 300 paying desks by the end of 2028. we can support maybe 200 desks before we hire"
    ctx = context(said, [
        {"kind": "price", "amount": 20, "currency": "USD", "per": "desk", "period": "month", "said": "$20 per desk per month"},
        {"kind": "goal_count", "amount": 300, "of": "desk", "by": "end of 2028", "said": "300 paying desks by the end of 2028"},
        {"kind": "ceiling", "amount": 200, "of": "desk", "said": "we can support maybe 200 desks before we hire"}])
    years = revenue_plan.plan(ctx)["years"]
    assert max(y["units"] for y in years) <= 200
    assert any("stated limit of 200 desks" in y["basis"] for y in years)


def test_a_typed_take_home_goal_is_pay_not_sales():
    said = "$90 a visit. supplies $10 a visit. van $700 a month. take home $4,000 a month"
    ctx = context(said, [
        {"kind": "price", "amount": 90, "currency": "USD", "per": "visit", "said": "$90 a visit"},
        {"kind": "unit_cost", "amount": 10, "currency": "USD", "per": "visit", "said": "supplies $10 a visit"},
        {"kind": "fixed_cost", "amount": 700, "currency": "USD", "period": "month", "label": "van", "said": "van $700 a month"},
        {"kind": "goal_pay", "amount": 4000, "currency": "USD", "period": "month", "said": "take home $4,000 a month"}])
    found = figures(ctx)
    assert found["sales_for_take_home"]["value"] == 59 and "target_revenue" not in found      # 58.75, as whole sales


def test_a_refused_quantity_gives_no_figure_and_is_never_read_from_the_words_instead():
    # One reader per figure: a typed amount its own quote does not hold is refused, and the
    # words are not read a second time to stand in for it (the review page asks).
    said = "$90 a visit"
    typed = [{"kind": "price", "amount": 95, "currency": "USD", "per": "visit", "said": "$90 a visit"}]   # wrong amount
    ctx = context(said, typed, business_model="$90 a visit")
    assert economics.price(ctx) is None
    assert founder_numbers(ctx).refused


# --- review 2026-12-06
def test_a_price_by_the_week_or_the_day_is_a_price_for_a_week_or_a_day_of_the_thing():
    # "67 dogs a month" was the wrong unit, not the wrong number: it is 67 dog-weeks. Made
    # a month of every day, "£32 a day per dog" became £973 a dog (second review).
    said = "$40 a week per dog. food about $10 a week per dog. rent $2,000 a month"
    ctx = context(said, [
        {"kind": "price", "amount": 40, "currency": "USD", "per": "dog", "period": "week", "said": "$40 a week per dog"},
        {"kind": "unit_cost", "amount": 10, "currency": "USD", "per": "dog", "said": "food about $10 a week per dog"},
        {"kind": "fixed_cost", "amount": 2000, "currency": "USD", "period": "month", "label": "rent", "said": "rent $2,000 a month"}])
    found = figures(ctx)
    assert economics.price(ctx) == (40.0, "dog-week", "$") and found["unit_margin"]["value"] == 30
    assert found["break_even_month"]["value"] == 67 and found["break_even_month"]["unit"] == "dog-weeks"
    daily = context("£32 a day per dog. treats about £6 a dog a day. rent £2,000 a month. about 400 dog days a month", [
        {"kind": "price", "amount": 32, "currency": "GBP", "per": "dog", "period": "day", "said": "£32 a day per dog"},
        {"kind": "unit_cost", "amount": 6, "currency": "GBP", "per": "dog", "period": "day", "said": "treats about £6 a dog a day"},
        {"kind": "fixed_cost", "amount": 2000, "currency": "GBP", "period": "month", "label": "rent", "said": "rent £2,000 a month"},
        {"kind": "capacity", "amount": 400, "of": "dog day", "period": "month", "said": "about 400 dog days a month"}])
    found = figures(daily)
    assert economics.price(daily) == (32.0, "dog-day", "£") and found["unit_margin"]["value"] == 26
    assert found["break_even_month"]["value"] == 77 and found["capacity_year"]["value"] == 4800
    yearly = context("$390 per seat per year. hosting $1,000 a month", [
        {"kind": "price", "amount": 390, "currency": "USD", "per": "seat", "period": "year", "said": "$390 per seat per year"},
        {"kind": "unit_cost", "amount": 6, "currency": "USD", "per": "seat", "said": "$390 per seat per year"}])
    assert economics.price(yearly) == (32.5, "seat", "$")


# --- step 8, part 1 (2026-12-10): charging by the hour, worked through, with no day assumed
TUTOR = ("I charge $60 an hour for maths tutoring. Materials are about $2 an hour. Room hire $400 a month "
         "and software $50 a month. I can teach 25 hours a week, 40 weeks a year. I want $45,000 a year in sales.")
TUTOR_TYPED = [
    {"kind": "price", "amount": 60, "currency": "USD", "per": "hour", "said": "$60 an hour"},
    {"kind": "unit_cost", "amount": 2, "currency": "USD", "per": "hour", "said": "Materials are about $2 an hour"},
    {"kind": "fixed_cost", "amount": 400, "currency": "USD", "period": "month", "label": "Room hire", "said": "Room hire $400 a month"},
    {"kind": "fixed_cost", "amount": 50, "currency": "USD", "period": "month", "label": "software", "said": "software $50 a month"},
    {"kind": "capacity", "amount": 25, "of": "hour", "period": "week", "weeks_a_year": 40,
     "said": "I can teach 25 hours a week, 40 weeks a year"},
    {"kind": "goal_sales", "amount": 45000, "currency": "USD", "period": "year", "said": "I want $45,000 a year in sales"},
]


def test_a_price_by_the_hour_gives_every_figure_in_hours():
    found = figures(context(TUTOR, TUTOR_TYPED))
    assert found["price"]["value"] == 60 and found["unit_margin"]["value"] == 58
    assert found["fixed_costs_month"]["value"] == 450
    assert found["break_even_month"]["value"] == 8                     # 450 / 58 = 7.8, a whole hour up
    assert found["capacity_year"]["value"] == 25 * 40                  # the founder's own weeks
    assert found["target_revenue"]["value"] == 45000
    assert abs(found["target_share_of_capacity"]["value"] - 45000 / 60 / 1000) < 1e-9
    # By the week there are no days, so there is no break-even a day.
    assert "break_even_day" not in found
    assert "hour" in found["break_even_month"]["unit"]


def test_hours_a_day_with_the_days_said_give_a_working_day():
    typed = [*TUTOR_TYPED[:4], {"kind": "capacity", "amount": 5, "of": "hour", "period": "day", "days_a_week": 5,
                                "weeks_a_year": 40, "said": "5 hours a day, 5 days a week, 40 weeks a year"}]
    said = TUTOR.replace("I can teach 25 hours a week, 40 weeks a year.", "5 hours a day, 5 days a week, 40 weeks a year.")
    found = figures(context(said, typed))
    assert found["capacity_year"]["value"] == 5 * 5 * 40
    assert abs(found["break_even_day"]["value"] - 8 * 12 / 200) < 1e-9


# --- step 8, part 2 (2026-12-10): what is paid once before opening
VAN = ("£90 a clean. Supplies about £6 a clean. Van lease £300 a month, insurance £80 a month. "
       "To get going I need the pressure washer, £1,800 bought outright, and a £500 deposit on the van.")
VAN_TYPED = [
    {"kind": "price", "amount": 90, "currency": "GBP", "per": "clean", "said": "£90 a clean"},
    {"kind": "unit_cost", "amount": 6, "currency": "GBP", "per": "clean", "said": "Supplies about £6 a clean"},
    {"kind": "fixed_cost", "amount": 300, "currency": "GBP", "period": "month", "label": "Van lease", "said": "Van lease £300 a month"},
    {"kind": "fixed_cost", "amount": 80, "currency": "GBP", "period": "month", "label": "insurance", "said": "insurance £80 a month"},
    {"kind": "startup_cost", "amount": 1800, "currency": "GBP", "label": "pressure washer", "said": "the pressure washer, £1,800 bought outright"},
    {"kind": "startup_cost", "amount": 500, "currency": "GBP", "label": "van deposit", "said": "a £500 deposit on the van"},
]


def test_costs_paid_once_are_shown_and_never_spread_over_the_months():
    found = figures(context(VAN, VAN_TYPED))
    assert found["startup_costs"]["value"] == 2300 and found["startup_costs"]["basis"] == "calculated"
    assert found["sales_to_repay_startup"]["value"] == 28            # 2,300 / 84 = 27.4, a whole clean up
    assert found["fixed_costs_month"]["value"] == 380                 # the one-off costs are not in it


def test_a_cost_paid_once_needs_words_that_say_so_or_a_question_that_asked_for_it():
    from packs.market_research_next.quantity import ANSWER_PREFIX, accepted

    rec = {"kind": "startup_cost", "amount": 1200, "currency": "GBP", "label": "chairs", "said": "chairs £1,200"}
    kept, _, refused = accepted([rec], "Chairs £1,200.")
    assert not kept and refused == ["startup_cost not said to be paid once: 'chairs £1,200'"]
    kept, _, _ = accepted([{**rec, "field": ANSWER_PREFIX + "startup_costs"}], {ANSWER_PREFIX + "startup_costs": "Chairs £1,200."})
    assert [q.amount for q in kept] == [1200] and kept[0].period is None
    # A cost with a period of its own is not paid once.
    kept, _, refused = accepted([{**rec, "amount": 50, "said": "set-up fee £50 a month"}], "A set-up fee £50 a month.")
    assert not kept and refused[0].startswith("startup_cost said with a period")


def test_none_is_an_answer_and_blank_shows_nothing():
    from packs.market_research_next.quantity import ANSWER_PREFIX

    plain = VAN_TYPED[:4]
    assert "startup_costs" not in figures(context(VAN, plain))
    found = figures(context(VAN, plain, **{ANSWER_PREFIX + "startup_costs": "none"}))
    assert found["startup_costs"]["value"] == 0 and found["startup_costs"]["formula"] == "stated: none"
    assert "sales_to_repay_startup" not in found


def test_the_review_page_invites_costs_paid_once_and_does_not_wait_on_them():
    from packs.market_research_next import quantity_reader as qr
    from packs.market_research_next.quantity import ANSWER_PREFIX, founder_numbers

    answers = {"business_model": "£90 a clean."}
    numbers = founder_numbers(context(VAN, VAN_TYPED[:1], **answers))
    asked = qr.invited(answers, numbers)
    assert [q["key"] for q in asked] == ["startup_costs"] and asked[0]["optional"]
    assert "startup_costs" not in {q["key"] for q in qr.questions(answers, VAN, numbers)}
    # Once answered, or once a cost paid once is read, it is not invited again.
    assert qr.invited({**answers, ANSWER_PREFIX + "startup_costs": "none"}, numbers) == []
    assert qr.invited(answers, founder_numbers(context(VAN, VAN_TYPED, **answers))) == []


def test_not_knowing_the_costs_paid_once_is_told_to_the_reader():
    from packs.market_research_next.analysis import founder_costs
    from packs.market_research_next.quantity import ANSWER_PREFIX

    told = founder_costs.checks(context(VAN, VAN_TYPED[:4], **{ANSWER_PREFIX + "startup_costs": "I don't know yet"}))
    assert any("paid once before opening" in t for t in told)
