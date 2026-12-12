"""The fixed costs a founder stated, worked out in code so two runs read the same lines."""
from __future__ import annotations

import pytest

from packs.market_research_next import quantity_reader as qr
from packs.market_research_next.analysis import founder_costs

#: Every figure is the typed reading of the founder's words (plan item "one reader per
#: figure"): each context carries the records a reader gives, quoting the answers verbatim.
ESTIMATE = "monthly_cost_estimate"


def context(quantities=None, **facts):
    return qr._context(facts, "", quantities)


def cost_line(amount, label, said, field="fixed_costs", cur="USD", **more):
    return {"kind": "fixed_cost", "amount": amount, "currency": cur, "label": label, "said": said,
            "field": field, **more}


def total(facts, quantities):
    return sum(l["amount"] for l in founder_costs.fixed_lines(context(quantities, **facts)))


CAFE = context(
    [cost_line(7500, "rent", "rent $7,500", ESTIMATE),
     cost_line(14000, "two baristas and a manager", "two baristas and a manager about $14,000", ESTIMATE),
     cost_line(4000, "beans and milk", "beans and milk $4,000", ESTIMATE),
     cost_line(2500, "utilities and the rest", "utilities and the rest $2,500", ESTIMATE),
     cost_line(7500, "rent", "Rent $7,500 a month", period="month"),
     cost_line(14000, "salaries", "salaries about $14,000 a month", period="month"),
     cost_line(600, "equipment lease", "equipment lease $600 a month", period="month"),
     {"kind": "price", "amount": 6, "currency": "USD", "per": "latte", "said": "A $6 latte", "field": "unit_economics"},
     {"kind": "unit_cost", "amount": 1.40, "currency": "USD", "per": "latte",
      "said": "costs about $1.40 in beans, milk and cup", "field": "unit_economics"}],
    monthly_cost_estimate=("About $28,000 a month: rent $7,500, two baristas and a manager about "
                           "$14,000, beans and milk $4,000, utilities and the rest $2,500."),
    fixed_costs="Rent $7,500 a month, salaries about $14,000 a month, equipment lease $600 a month.",
    unit_economics="A $6 latte costs about $1.40 in beans, milk and cup.")


def test_both_answers_merge_and_ingredients_stay_in_the_unit_cost():
    # One reader per figure (2026-12-11): the estimate's own lines stand beside the items of
    # the other answer, and the one said again is counted once. Beans and milk are also in
    # the cost of each sale: nothing reads the words a second time to take them out, so the
    # line stands and the review page asks which it is.
    from packs.market_research_next import quantity_reader
    from packs.market_research_next.quantity import founder_numbers

    lines = founder_costs.fixed_lines(CAFE)
    assert sorted(line["amount"] for line in lines) == [600, 2500, 4000, 7500, 14000]
    answers = CAFE["prep"]["venture"]["customer_inputs"]["intake"]["facts"]
    asked = quantity_reader.questions(answers, "", founder_numbers(CAFE))
    assert any(q["key"] == "fixed_costs" and "beans" in q["ask"] for q in asked)


def test_with_no_unit_cost_ingredients_are_a_monthly_cost():
    # The reader lists the items of an estimate and leaves its total out (quantity_reader.SYSTEM).
    facts = dict(monthly_cost_estimate="About $5,000 a month: rent $3,000, beans $2,000.")
    assert total(facts, [cost_line(3000, "rent", "rent $3,000", ESTIMATE),
                         cost_line(2000, "beans", "beans $2,000", ESTIMATE)]) == 5000


def test_a_total_with_no_breakdown_is_one_line_beside_what_else_is_priced():
    # Summing only what is priced would leave out the two developers.
    facts = context([cost_line(9000, "two developers and hosting", "About $9,000 a month: two developers and hosting",
                               ESTIMATE, period="month"),
                     cost_line(400, "subscriptions", "about $400 a month in subscriptions", period="month")],
                    monthly_cost_estimate="About $9,000 a month: two developers and hosting.",
                    fixed_costs="Developer time and about $400 a month in subscriptions.")
    assert [(l["name"], l["amount"]) for l in founder_costs.fixed_lines(facts)] == [
        ("two developers and hosting", 9000), ("subscriptions", 400)]


def test_lines_joined_by_and_are_read_apart():
    facts = context([cost_line(5000, "rent", "rent is $5,000", ESTIMATE),
                     cost_line(10000, "salaries", "salaries are $10,000", ESTIMATE)],
                    monthly_cost_estimate=("About $2,000 a month in total: rent is $5,000 and "
                                           "salaries are $10,000."))
    assert [(l["name"], l["amount"]) for l in founder_costs.fixed_lines(facts)] == [
        ("rent", 5000), ("salaries", 10000)]


def test_a_yearly_amount_is_a_twelfth_of_it_each_month():
    # Dropped until 2026-12-01; counted in full when said "for the year".
    facts = dict(monthly_cost_estimate=("About $5,000 a month: rent $3,000, staff $2,000, "
                                        "insurance $1,200 a year."))
    assert total(facts, [cost_line(3000, "rent", "rent $3,000", ESTIMATE),
                         cost_line(2000, "staff", "staff $2,000", ESTIMATE),
                         cost_line(1200, "insurance", "insurance $1,200 a year", ESTIMATE, period="year")]) == 5100
    said = dict(fixed_costs="Rent $900, permit $600 for the year, phone $50.")
    assert total(said, [cost_line(900, "rent", "Rent $900"),
                        cost_line(600, "permit", "permit $600 for the year", period="year"),
                        cost_line(50, "phone", "phone $50")]) == 1000


def test_no_answer_gives_no_lines():
    assert founder_costs.fixed_lines(context()) == []
    assert founder_costs.fixed_lines({}) == []


def test_two_costs_of_the_same_amount_are_both_kept():
    facts = dict(monthly_cost_estimate=("About $2,200 a month: rent $1,200, insurance $500, "
                                        "payroll $500."))
    assert total(facts, [cost_line(1200, "rent", "rent $1,200", ESTIMATE),
                         cost_line(500, "insurance", "insurance $500", ESTIMATE),
                         cost_line(500, "payroll", "payroll $500", ESTIMATE)]) == 2200


def test_an_amount_in_thousands_is_read_in_thousands():
    facts = dict(monthly_cost_estimate="About $2,300 a month: rent $2k, utilities $300.")
    assert total(facts, [cost_line(2000, "rent", "rent $2k", ESTIMATE),
                         cost_line(300, "utilities", "utilities $300", ESTIMATE)]) == 2300


def test_a_one_off_cost_is_no_line_and_a_weekly_one_is_its_month():
    facts = dict(monthly_cost_estimate=("About $5,000 a month: rent $3,000, staff $2,000, "
                                        "fit-out $30,000 one time, cleaning $120 a week, "
                                        "total $5,000."))
    assert total(facts, [cost_line(3000, "rent", "rent $3,000", ESTIMATE),
                         cost_line(2000, "staff", "staff $2,000", ESTIMATE),
                         {"kind": "startup_cost", "amount": 30000, "currency": "USD", "label": "fit-out",
                          "said": "fit-out $30,000 one time", "field": ESTIMATE},
                         cost_line(120, "cleaning", "cleaning $120 a week", ESTIMATE, period="week")]) == 5520


# --- shapes found against fresh briefs (2026-12-01)
def test_a_cost_named_after_its_amount_is_a_line():
    facts = context([cost_line(800, "lease", "Lease $800"), cost_line(40, "phone", "phone $40"),
                     cost_line(90, "repairs", "$90 put aside for repairs"), cost_line(60, "ads", "ads $60")],
                    fixed_costs="Lease $800, phone $40, $90 put aside for repairs, ads $60.")
    lines = founder_costs.fixed_lines(facts)
    assert sum(line["amount"] for line in lines) == 990
    assert any("repairs" in line["name"] for line in lines)


def test_a_cost_said_per_weekday_is_a_weekly_cost():
    facts = dict(fixed_costs="Workshop $700, pitch fee $25 a Sunday, software $30.")
    assert round(total(facts, [cost_line(700, "workshop", "Workshop $700"),
                               cost_line(25, "pitch fee", "pitch fee $25 a Sunday", period="week"),
                               cost_line(30, "software", "software $30")]), 2) == round(730 + 25 * 52 / 12, 2)


def test_the_founders_own_monthly_figure_replaces_the_rate_before_it():
    facts = context([cost_line(700, "rent", "Rent $700"),
                     cost_line(25, "pitch fee", "pitch fee $25 a Sunday", period="week"),
                     cost_line(100, "pitch fee", "so $100"), cost_line(30, "software", "software $30")],
                    fixed_costs="Rent $700, pitch fee $25 a Sunday so $100, software $30.")
    lines = founder_costs.fixed_lines(facts)
    assert sum(line["amount"] for line in lines) == 830
    assert [line["name"] for line in lines].count("pitch fee") == 1


# --- fix round after Gate 2 (2026-11-10)
def test_an_itemised_list_stands_when_the_estimate_has_no_breakdown():
    facts = dict(monthly_cost_estimate="About $3,000 a month.",
                 fixed_costs="Rent $2,000, software $400, insurance $600.")
    assert total(facts, [cost_line(3000, "all costs", "About $3,000 a month", ESTIMATE, period="month"),
                         cost_line(2000, "rent", "Rent $2,000"), cost_line(400, "software", "software $400"),
                         cost_line(600, "insurance", "insurance $600")]) == 3000


def test_an_amount_in_brackets_is_a_detail_of_its_line_not_another_line():
    facts = dict(monthly_cost_estimate="About $1,500 a month.",
                 fixed_costs="Rent $1,000. Software $500 (2 x $250).")
    assert total(facts, [cost_line(1500, "all costs", "About $1,500 a month", ESTIMATE, period="month"),
                         cost_line(1000, "rent", "Rent $1,000"), cost_line(500, "software", "Software $500")]) == 1500


_POUNDS = dict(monthly_cost_estimate="About £2,000 a month.", fixed_costs="Rent £1,500, staff £500.")
_POUNDS_READ = [cost_line(2000, "all costs", "About £2,000 a month", ESTIMATE, cur="GBP", period="month"),
                cost_line(1500, "rent", "Rent £1,500", cur="GBP"), cost_line(500, "staff", "staff £500", cur="GBP")]


def test_pounds_are_read_like_dollars():
    assert total(_POUNDS, _POUNDS_READ) == 2000


def test_a_total_that_does_not_match_its_items_is_pointed_out():
    facts = context([cost_line(1000, "all costs", "About $1,000 a month", ESTIMATE, period="month"),
                     cost_line(3000, "rent", "Rent $3,000"), cost_line(2000, "staff", "staff $2,000")],
                    monthly_cost_estimate="About $1,000 a month.",
                    fixed_costs="Rent $3,000, staff $2,000.")
    told = founder_costs.checks(facts)
    assert any("$1,000" in t and "$5,000" in t for t in told)


def test_a_breakdown_that_adds_up_raises_nothing():
    assert founder_costs.checks(CAFE) == []


def test_a_revenue_target_below_yearly_fixed_costs_is_pointed_out():
    facts = context(_POUNDS_READ + [{"kind": "goal_sales", "amount": 10000, "currency": "GBP",
                                     "said": "£10,000 in revenue", "field": "success_target"}],
                    **_POUNDS, success_target="£10,000 in revenue.")
    assert any("£10,000" in t and "£24,000" in t for t in founder_costs.checks(facts))


def test_a_target_that_covers_its_costs_raises_nothing():
    facts = context([cost_line(2000, "all costs", "About $2,000 a month", ESTIMATE, period="month"),
                     cost_line(1500, "rent", "Rent $1,500"), cost_line(500, "staff", "staff $500"),
                     {"kind": "goal_sales", "amount": 90000, "currency": "USD", "said": "$90,000 in revenue",
                      "field": "success_target"}],
                    monthly_cost_estimate="About $2,000 a month.",
                    fixed_costs="Rent $1,500, staff $500.", success_target="$90,000 in revenue.")
    assert founder_costs.fixed_lines(facts)
    assert founder_costs.checks(facts) == []


# --- no eval words (2026-11-11): per-sale costs come from the founder's own unit-cost answer
def test_a_per_sale_cost_is_found_by_the_founders_own_unit_cost_words():
    facts = context([cost_line(4000, "rent", "rent $4,000", ESTIMATE), cost_line(3000, "staff", "staff $3,000", ESTIMATE),
                     cost_line(2000, "flour and butter", "flour and butter $2,000", ESTIMATE),
                     {"kind": "price", "amount": 8, "currency": "USD", "per": "loaf", "said": "A loaf sells for $8",
                      "field": "unit_economics"},
                     {"kind": "unit_cost", "amount": 2, "currency": "USD", "per": "loaf",
                      "said": "costs $2 in flour and butter", "field": "unit_economics"}],
                    monthly_cost_estimate=("About $9,000 a month: rent $4,000, staff $3,000, "
                                           "flour and butter $2,000."),
                    unit_economics="A loaf sells for $8 and costs $2 in flour and butter.")
    # One reader per figure (2026-12-11): nothing reads the words a second time to take it
    # out, so the line stands and the review page asks (quantity_reader._total_apart).
    from packs.market_research_next import quantity_reader
    from packs.market_research_next.quantity import founder_numbers

    answers = facts["prep"]["venture"]["customer_inputs"]["intake"]["facts"]
    asked = quantity_reader.questions(answers, "", founder_numbers(facts))
    assert any(q["key"] == "fixed_costs" for q in asked)


def test_the_founders_fixed_cost_answer_is_trusted_even_when_words_repeat():
    facts = dict(monthly_cost_estimate="About $5,000 a month.",
                 fixed_costs="Rent $4,000, hosting $1,000.",
                 unit_economics="About $3 per customer for hosting.")
    assert total(facts, [cost_line(5000, "all costs", "About $5,000 a month", ESTIMATE, period="month"),
                         cost_line(4000, "rent", "Rent $4,000"), cost_line(1000, "hosting", "hosting $1,000"),
                         {"kind": "unit_cost", "amount": 3, "currency": "USD", "per": "customer",
                          "said": "About $3 per customer for hosting", "field": "unit_economics"}]) == 5000


# --- costs not worked out (2026-11-18): one named cost is not all of them
def test_a_hedged_cost_answer_with_one_amount_is_read_and_shown_back():
    # One reader: "not sure yet ... like $700" gives a figure, and the typed line is shown
    # back on the review page for the founder to confirm or correct. No hedge in the words
    # second-guesses it (this test said "not worked out" while the wording reader stood).
    said = "not sure yet, the lease on the kit is like $700"
    facts = context([cost_line(700, "kit lease", "the lease on the kit is like $700", ESTIMATE)],
                    monthly_cost_estimate=said)
    assert [l["amount"] for l in founder_costs.fixed_lines(facts)] == [700]
    assert founder_costs.unknown_costs(facts) is None
    # Unread, it gives no line and is not called unknown either: the review page asks for it.
    assert founder_costs.fixed_lines(context(monthly_cost_estimate=said)) == []


def test_a_cost_named_with_no_amount_says_the_costs_are_not_known():
    facts = context([{"kind": "fixed_cost", "currency": "USD", "label": "kit lease",
                      "said": "the lease on the kit", "field": ESTIMATE}],
                    monthly_cost_estimate="not sure yet, the lease on the kit, no figure")
    said = founder_costs.unknown_costs(facts)
    assert said is not None and "kit lease" in said and "not worked out" in said
    assert founder_costs.fixed_lines(facts) == []
    assert said in founder_costs.checks(facts)


def test_a_cost_answer_with_no_amount_at_all_is_not_known():
    facts = context(monthly_cost_estimate="No idea yet.")
    assert "not worked out" in founder_costs.unknown_costs(facts)


def test_an_estimate_is_not_an_unknown_cost():
    assert founder_costs.unknown_costs(context(monthly_cost_estimate="About $4,000 a month.")) is None
    assert founder_costs.unknown_costs(CAFE) is None


def test_a_hedge_beside_a_listed_breakdown_leaves_the_breakdown_to_be_used():
    facts = context([cost_line(2000, "rent", "Rent $2,000"), cost_line(3000, "wages", "wages $3,000")],
                    monthly_cost_estimate="Not sure of the total.",
                    fixed_costs="Rent $2,000, wages $3,000.")
    assert founder_costs.unknown_costs(facts) is None


def test_no_cost_answer_is_not_called_unknown():
    assert founder_costs.unknown_costs(context()) is None


# --- review 2026-11-18: a hedged estimate is still an estimate
def test_a_hedged_total_is_an_estimate():
    for said in ("not sure, around $4,000 a month", "I don't know exactly, roughly $4,000 a month all in"):
        assert founder_costs.unknown_costs(context(monthly_cost_estimate=said)) is None, said


def test_a_hedged_list_of_costs_is_not_unknown():
    assert founder_costs.unknown_costs(context(monthly_cost_estimate="unsure, rent $2,000, staff $3,000")) is None


def test_a_target_in_millions_is_read_in_millions():
    facts = context(_POUNDS_READ + [{"kind": "goal_sales", "amount": 1200000, "currency": "GBP",
                                     "said": "£1.2m in revenue by year three", "field": "success_target"}],
                    **_POUNDS, success_target="£1.2m in revenue by year three.")
    assert founder_costs.fixed_lines(facts)
    assert founder_costs.checks(facts) == []


def test_two_of_a_cost_at_a_price_each_count_twice():
    facts = dict(fixed_costs="Two vehicle leases at £300 each, insurance £100, phone £20.")
    assert total(facts, [{"kind": "count", "amount": 2, "of": "vehicle lease", "said": "Two vehicle leases",
                          "field": "fixed_costs"},
                         cost_line(300, "vehicle leases", "vehicle leases at £300 each", cur="GBP"),
                         cost_line(100, "insurance", "insurance £100", cur="GBP"),
                         cost_line(20, "phone", "phone £20", cur="GBP")]) == 720


# --- found by scripts/treadle_figures.py on a stored report, 2026-12-06
def test_a_total_said_first_is_not_added_to_the_parts_that_follow_it():
    said = ("About £90 a month: roughly £55 for the till system and about £30 for the card reader. "
            "Add the phone at about £5 a month.")
    lines = founder_costs.fixed_lines(context(
        [cost_line(90, "all costs", "About £90 a month", cur="GBP", period="month"),
         cost_line(55, "till system", "roughly £55 for the till system", cur="GBP"),
         cost_line(30, "card reader", "about £30 for the card reader", cur="GBP"),
         cost_line(5, "phone", "Add the phone at about £5 a month", cur="GBP", period="month")], fixed_costs=said))
    assert sum(line["amount"] for line in lines) == 90 and len(lines) == 3


def test_an_opening_amount_the_rest_do_not_add_up_to_stays_a_line():
    said = "About £400 a month: roughly £55 for the till system and about £30 for the card reader."
    assert total(dict(fixed_costs=said), [
        cost_line(400, "all costs", "About £400 a month", cur="GBP", period="month"),
        cost_line(55, "till system", "roughly £55 for the till system", cur="GBP"),
        cost_line(30, "card reader", "about £30 for the card reader", cur="GBP")]) == 485
