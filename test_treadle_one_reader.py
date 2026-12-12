"""One reader per figure (plan item 1a). Every figure the calculators use is the typed
reading of the founder's words, checked against those words; nothing is read from the
words a second time to stand in for it or to compare it with. Where the typed reading
gives no figure, there is no figure, and the review page asks."""
from __future__ import annotations

import pytest

from packs.market_research_next import quantity_reader as qr, quantity_set
from packs.market_research_next.analysis import economics, founder_costs, revenue_plan

DESCRIPTION = "A made-up dog grooming van round one town."
ANSWERS = {
    "business_model": "We charge $65 per groom, nails included.",
    "unit_economics": "shampoo and towels cost about $7 a groom",
    "fixed_costs": "van lease $420 a month, insurance $90 a month",
    "service_capacity": "6 grooms a day, 5 days a week",
    "success_target": "$80,000 in sales in year one",
}
TYPED = [
    {"kind": "price", "amount": 65, "currency": "USD", "per": "groom", "said": "$65 per groom",
     "field": "business_model"},
    {"kind": "unit_cost", "amount": 7, "currency": "USD", "per": "groom",
     "said": "shampoo and towels cost about $7 a groom", "field": "unit_economics"},
    {"kind": "fixed_cost", "amount": 420, "currency": "USD", "period": "month", "label": "van lease",
     "said": "van lease $420 a month", "field": "fixed_costs"},
    {"kind": "fixed_cost", "amount": 90, "currency": "USD", "period": "month", "label": "insurance",
     "said": "insurance $90 a month", "field": "fixed_costs"},
    {"kind": "capacity", "amount": 6, "of": "groom", "period": "day", "days_a_week": 5,
     "said": "6 grooms a day, 5 days a week", "field": "service_capacity"},
    {"kind": "goal_sales", "amount": 80000, "currency": "USD", "period": "year",
     "said": "$80,000 in sales in year one", "field": "success_target"},
]


def _ctx(answers, quantities):
    return qr._context(answers, DESCRIPTION, quantities)


def _reading(quantities, refused=()):
    return {"quantities": list(quantities), "refused": list(refused), "available": True}


def test_the_typed_reading_gives_every_figure():
    figures = qr._figures(_ctx(ANSWERS, TYPED))
    assert figures["price"] == (65.0, "groom", "$")
    assert figures["unit_cost"] == 7.0
    assert figures["fixed_costs"] == 510.0
    assert figures["capacity"] == 6 * 5 * 52
    assert figures["goal"] == (80000, "revenue")


@pytest.mark.parametrize("figure", ["price", "unit_cost", "fixed_costs", "capacity", "goal"])
def test_with_no_typed_reading_no_figure_is_read_from_the_words(figure):
    # The words hold every figure, plainly. With no typed reading the calculators give
    # none: no second reader stands in.
    assert qr._figures(_ctx(ANSWERS, None))[figure] is None


def test_the_calculators_read_nothing_from_the_words_alone():
    ctx = _ctx(ANSWERS, None)
    assert economics.price(ctx) is None
    assert economics.unit_cost(ctx, "groom", 65.0) is None
    assert founder_costs.fixed_lines(ctx) == []
    assert revenue_plan.stated_capacity(ctx, "groom") is None
    assert revenue_plan.goal_of(ctx) is None
    assert revenue_plan.item_price(ctx) is None
    assert revenue_plan.money_target_of(ctx) is None
    assert revenue_plan.plan(ctx) == {"years": [], "reason": revenue_plan.NO_TARGET}


def test_a_figure_read_and_checked_is_shown_back_and_not_asked():
    shown = qr.payload(ANSWERS, DESCRIPTION, _reading(TYPED))
    assert shown["questions"] == []
    assert {line["what"] for line in shown["lines"]} >= {"Price", "Cost of each sale", "Fixed costs"}


def test_no_question_names_a_second_reading_of_the_words():
    # A typed price the wording would read another way is not asked "two ways": there is
    # one reading, and its read-back line is the founder's to confirm.
    typed = [dict(q) for q in TYPED]
    typed[0] = {**typed[0], "per": "groom", "said": "We charge $65 per groom"}
    asked = qr.payload({**ANSWERS, "business_model": "We charge $65 per groom, or $55 a groom for regulars."},
                       DESCRIPTION, _reading(typed))["questions"]
    assert not any("wording" in q["ask"] or "two ways" in q["ask"] for q in asked)


def test_an_answer_with_a_number_and_no_figure_read_is_asked():
    # The reader gave no cost of a sale; the answer holds one. Asked, never filled in from
    # the words.
    typed = [q for q in TYPED if q["kind"] != "unit_cost"]
    asked = {q["key"]: q for q in qr.payload(ANSWERS, DESCRIPTION, _reading(typed))["questions"]}
    assert "unit_cost" in asked
    assert "could not read a figure" in asked["unit_cost"]["ask"]
    assert qr._figures(_ctx(ANSWERS, typed))["unit_cost"] is None


def test_a_correction_that_moves_a_sum_far_is_measured_against_the_first_reading():
    # The fixed costs were read as $510; a correction typed on the review page makes them
    # $1,500. The move is put to the founder, measured against the typed reading of the
    # survey's own answers.
    correction = "fixed costs are $1,500 a month in total"
    typed = TYPED + [{"kind": "fixed_cost", "amount": 1500, "currency": "USD", "period": "month",
                      "label": "all costs", "said": correction, "field": "number_corrections"}]
    asked = qr.payload(ANSWERS, DESCRIPTION, _reading(typed), [correction], open_before=[])["questions"]
    moved = [q for q in asked if q["key"] == "fixed_costs"]
    assert moved and "from $510 to $1,500" in moved[0]["ask"]


def test_a_goal_said_as_a_rate_of_sales_is_a_rate_not_customers():
    typed = [q for q in TYPED if q["kind"] != "goal_sales"] + [
        {"kind": "goal_count", "amount": 20, "of": "groom", "period": "week",
         "said": "20 grooms a week", "field": "success_target"}]
    answers = {**ANSWERS, "success_target": "20 grooms a week by the summer"}
    assert qr._figures(_ctx(answers, typed))["goal"] == (1040, "groom")
    met = revenue_plan.goal_met(_ctx(answers, typed))
    assert met["kind"] == "rate" and met["units"] == 1040


@pytest.mark.parametrize("name", [
    "_COSTS", "_BARE_CHARGE", "_AVERAGE", "_CHANNEL", "_CHANNEL_AFTER", "_TAKES", "_TAKES_SHARE", "_FEE_SHARE",
    "_MEMBERSHIP", "_MEMBERS", "_SEAT_MONTH", "_FOUNDER_PAY", "_TYPICAL", "_PER_VISIT", "_HIRE",
    "_unit_cost_said"])
def test_the_wording_patterns_of_economics_are_gone(name):
    assert not hasattr(economics, name)


@pytest.mark.parametrize("name", ["_LINE", "_said_lines", "_lines", "_estimate", "fits", "nearer"])
def test_the_wording_patterns_of_the_fixed_costs_are_gone(name):
    assert not hasattr(founder_costs, name)


@pytest.mark.parametrize("name", ["_PRICE_SAID", "_CHARGE", "_capacity_rates", "read_target", "money_target",
                                  "_customers", "_rate", "monthly_tiers", "_tier_price", "starting_volume"])
def test_the_wording_patterns_of_the_plan_are_gone(name):
    assert not hasattr(revenue_plan, name)


def test_a_sign_printed_for_the_business_matches_the_sign_the_founder_wrote():
    # "$" written in Toronto is printed "CA$" by design (money.before); which dollar it is
    # is the currency check's to say. A pound is not a dollar.
    want = {"amount": 89, "unit": "home", "sign": "$"}
    assert quantity_set.matches("price", want, (89.0, "home", "CA$"))
    assert quantity_set.matches("price", want, (89.0, "home", "$"))
    assert not quantity_set.matches("price", want, (89.0, "home", "£"))
    assert not quantity_set.matches("price", {**want, "sign": "CA$"}, (89.0, "home", "A$"))


# --- what the second reader caught, now caught from the one reading (a review, 2026-12-11)
from packs.market_research_next.quantity import FounderNumbers, accepted  # noqa: E402

BREAD = {"business_model": "Sourdough loaves, £7 a loaf at the market", "service_capacity": "about 120 loaves a week",
         "success_target": "£30k in sales in the first year", "unit_economics": "about £2.50 a loaf",
         "fixed_costs": "Pitch fee £40 a week"}
PRICE = dict(kind="price", amount=7, currency="GBP", per="loaf", said="£7 a loaf", field="business_model")
CAP = dict(kind="capacity", amount=120, of="loaf", period="week", said="about 120 loaves a week", field="service_capacity")
GOAL = dict(kind="goal_sales", amount=30000, currency="GBP", period="year", said="£30k in sales in the first year",
            field="success_target")
COST = dict(kind="unit_cost", amount=2.5, currency="GBP", per="loaf", said="about £2.50 a loaf", field="unit_economics")
FEE = dict(kind="fixed_cost", amount=40, currency="GBP", period="week", label="pitch", said="Pitch fee £40 a week",
           field="fixed_costs")


def _asked(answers, items, description="", corrections=(), open_before=None):
    words = {"description": description, **answers, **({"number_corrections": "\n".join(corrections)} if corrections else {})}
    kept, ratios, refused = accepted(items, words)
    numbers = FounderNumbers(tuple(kept), tuple(ratios), tuple(refused))
    facts = {**answers, **({"number_corrections": "\n".join(corrections)} if corrections else {})}
    return {q["key"]: q for q in qr.questions(facts, description, numbers, open_before, refused)}


def test_the_bread_stall_asks_nothing_when_everything_is_read():
    assert _asked(BREAD, [PRICE, CAP, GOAL, COST, FEE]) == {}


def test_a_total_its_items_do_not_add_up_to_is_asked():
    answers = {**BREAD, "fixed_costs": "", "monthly_cost_estimate": "About £3,200 a month: rent 1,800, staff 900"}
    lines = [dict(kind="fixed_cost", amount=a, currency="GBP", period="month", label=n, said=s,
                  field="monthly_cost_estimate")
             for a, n, s in ((3200, "all costs", "About £3,200 a month"), (1800, "rent", "rent 1,800"),
                             (900, "staff", "staff 900"))]
    assert "fixed_costs" in _asked(answers, [PRICE, CAP, GOAL, COST, *lines])


def test_an_all_in_cost_that_does_not_add_up_is_asked():
    answers = {**BREAD, "unit_economics": "Flour and stuff about £2.50 a loaf, bags 30p, so call it £3 all in"}
    costs = [dict(kind="unit_cost", amount=2.5, currency="GBP", per="loaf", said="Flour and stuff about £2.50 a loaf",
                  field="unit_economics"),
             dict(kind="unit_cost", amount=0.3, currency="GBP", per="loaf", said="bags 30p", field="unit_economics"),
             dict(kind="unit_cost", amount=3, currency="GBP", per="loaf", said="so call it £3 all in",
                  field="unit_economics")]
    assert "unit_cost" in _asked(answers, [PRICE, CAP, GOAL, FEE, *costs])


@pytest.mark.parametrize("said, read", [
    ("Pitch fee £40 a week, kitchen rent £650 a month, insurance £30",
     [FEE, dict(kind="fixed_cost", amount=30, currency="GBP", label="insurance", said="insurance £30", field="fixed_costs")]),
    ("Alquiler 700€ al mes, la luz unos 90€, gestoría 60€",
     [dict(kind="fixed_cost", amount=700, currency="EUR", period="month", label="alquiler", said="Alquiler 700€ al mes",
           field="fixed_costs"),
      dict(kind="fixed_cost", amount=60, currency="EUR", period="month", label="gestoría", said="gestoría 60€",
           field="fixed_costs")]),
    ("Two van leases at £420 each a month",
     [dict(kind="fixed_cost", amount=420, currency="GBP", period="month", label="van leases",
           said="van leases at £420", field="fixed_costs")]),
])
def test_a_line_the_reader_left_out_is_asked(said, read):
    assert "fixed_costs" in _asked({**BREAD, "fixed_costs": said}, [PRICE, CAP, GOAL, COST, *read])


def test_a_total_the_reader_left_out_as_told_is_not_asked():
    # The reader is told to leave the founder's own total out when the items are listed.
    answers = {**BREAD, "fixed_costs": "Pitch fee £40 a week, insurance £30 a month, so about £203 a month"}
    read = [FEE, dict(kind="fixed_cost", amount=30, currency="GBP", period="month", label="insurance",
                      said="insurance £30 a month", field="fixed_costs")]
    assert "fixed_costs" not in _asked(answers, [PRICE, CAP, GOAL, COST, *read])


def test_a_correction_that_moves_an_open_sum_far_is_asked():
    correction = "costs went up, about £1,740 a month now"
    answers = {**BREAD, "fixed_costs": "Pitch fee £40 a week, kitchen rent £650 a month"}
    read = [FEE, dict(kind="fixed_cost", amount=650, currency="GBP", period="month", label="kitchen rent",
                      said="kitchen rent £650 a month", field="fixed_costs"),
            dict(kind="fixed_cost", amount=1740, currency="GBP", period="month", label="costs",
                 said=correction, field="number_corrections")]
    asked = _asked(answers, [PRICE, CAP, GOAL, COST, *read], corrections=[correction], open_before=["fixed_costs"])
    assert "fixed_costs" in asked and "change your" in asked["fixed_costs"]["ask"]


def test_a_price_in_another_answer_is_a_rival_whichever_is_listed_first():
    old = dict(kind="price", amount=9, currency="GBP", per="loaf", said="used to sell at £9 a loaf", field="description")
    asked = _asked(BREAD, [old, PRICE, CAP, GOAL, COST, FEE], "I used to sell at £9 a loaf in the deli")
    assert asked["price"].get("rival")


def test_a_goal_in_another_answer_is_a_rival():
    cousin = dict(kind="goal_sales", amount=80000, currency="GBP", period="year", said="clears £80k a year",
                  field="description")
    asked = _asked(BREAD, [cousin, PRICE, CAP, GOAL, COST, FEE], "My cousin clears £80k a year doing this")
    assert asked["goal"].get("rival")


def test_a_goal_read_as_pay_or_sales_is_shown_back_as_which():
    from packs.market_research_next.quantity import readback

    answers = {**BREAD, "success_target": "I want to take home £25,000 a year"}
    goal = dict(kind="goal_sales", amount=25000, currency="GBP", period="year", said="take home £25,000 a year",
                field="success_target")
    kept, ratios, refused = accepted([PRICE, CAP, goal, COST, FEE], answers)
    line = next(line for line in readback(FounderNumbers(tuple(kept), tuple(ratios))) if line["what"] == "Goal")
    assert "in sales" in line["read"]
