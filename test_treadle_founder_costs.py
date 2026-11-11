"""The fixed costs a founder stated, worked out in code so two runs read the same lines."""
from __future__ import annotations

from packs.market_research_next.analysis import founder_costs


def context(**facts):
    return {"prep": {"venture": {"customer_inputs": {"intake": {"facts": facts}}}}}


CAFE = context(
    monthly_cost_estimate=("About $28,000 a month: rent $7,500, two baristas and a manager about "
                           "$14,000, beans and milk $4,000, utilities and the rest $2,500."),
    fixed_costs="Rent $7,500 a month, salaries about $14,000 a month, equipment lease $600 a month.",
    unit_economics="A $6 latte costs about $1.40 in beans, milk and cup.")


def test_both_answers_merge_and_ingredients_stay_in_the_unit_cost():
    lines = founder_costs.fixed_lines(CAFE)
    assert sorted(line["amount"] for line in lines) == [600, 2500, 7500, 14000]
    assert sum(line["amount"] for line in lines) == 24600


def test_with_no_unit_cost_ingredients_are_a_monthly_cost():
    facts = context(monthly_cost_estimate="About $5,000 a month: rent $3,000, beans $2,000.")
    assert sum(line["amount"] for line in founder_costs.fixed_lines(facts)) == 5000


def test_a_total_with_no_breakdown_is_one_line_beside_what_else_is_priced():
    # Summing only what is priced would leave out the two developers.
    facts = context(monthly_cost_estimate="About $9,000 a month: two developers and hosting.",
                    fixed_costs="Developer time and about $400 a month in subscriptions.")
    assert [(l["name"], l["amount"]) for l in founder_costs.fixed_lines(facts)] == [
        ("two developers and hosting", 9000), ("Developer time and", 400)]


def test_lines_joined_by_and_are_read_apart():
    facts = context(monthly_cost_estimate=("About $2,000 a month in total: rent is $5,000 and "
                                           "salaries are $10,000."))
    assert [(l["name"], l["amount"]) for l in founder_costs.fixed_lines(facts)] == [
        ("rent", 5000), ("salaries", 10000)]


def test_a_yearly_amount_is_not_a_monthly_line():
    facts = context(monthly_cost_estimate=("About $5,000 a month: rent $3,000, staff $2,000, "
                                           "insurance $1,200 a year."))
    assert sum(line["amount"] for line in founder_costs.fixed_lines(facts)) == 5000


def test_no_answer_gives_no_lines():
    assert founder_costs.fixed_lines(context()) == []
    assert founder_costs.fixed_lines({}) == []


def test_two_costs_of_the_same_amount_are_both_kept():
    facts = context(monthly_cost_estimate=("About $2,200 a month: rent $1,200, insurance $500, "
                                           "payroll $500."))
    assert sum(line["amount"] for line in founder_costs.fixed_lines(facts)) == 2200


def test_an_amount_in_thousands_is_read_in_thousands():
    facts = context(monthly_cost_estimate="About $2,300 a month: rent $2k, utilities $300.")
    assert sum(line["amount"] for line in founder_costs.fixed_lines(facts)) == 2300


def test_only_monthly_amounts_are_lines():
    facts = context(monthly_cost_estimate=("About $5,000 a month: rent $3,000, staff $2,000, "
                                           "fit-out $30,000 one time, cleaning $200 a week, "
                                           "total $5,000."))
    assert sum(line["amount"] for line in founder_costs.fixed_lines(facts)) == 5000


# --- fix round after Gate 2 (2026-11-10)
def test_an_itemised_list_stands_when_the_estimate_has_no_breakdown():
    facts = context(monthly_cost_estimate="About $3,000 a month.",
                    fixed_costs="Rent $2,000, software $400, insurance $600.")
    assert sum(l["amount"] for l in founder_costs.fixed_lines(facts)) == 3000


def test_an_amount_in_brackets_is_a_detail_of_its_line_not_another_line():
    facts = context(monthly_cost_estimate="About $1,500 a month.",
                    fixed_costs="Rent $1,000. Software $500 (2 x $250).")
    assert sum(l["amount"] for l in founder_costs.fixed_lines(facts)) == 1500


def test_pounds_are_read_like_dollars():
    facts = context(monthly_cost_estimate="About £2,000 a month.",
                    fixed_costs="Rent £1,500, staff £500.")
    assert sum(l["amount"] for l in founder_costs.fixed_lines(facts)) == 2000


def test_a_total_that_does_not_match_its_items_is_pointed_out():
    facts = context(monthly_cost_estimate="About $1,000 a month.",
                    fixed_costs="Rent $3,000, staff $2,000.")
    told = founder_costs.checks(facts)
    assert any("$1,000" in t and "$5,000" in t for t in told)


def test_a_breakdown_that_adds_up_raises_nothing():
    assert founder_costs.checks(CAFE) == []


def test_a_revenue_target_below_yearly_fixed_costs_is_pointed_out():
    facts = context(monthly_cost_estimate="About £2,000 a month.",
                    fixed_costs="Rent £1,500, staff £500.", success_target="£10,000 in revenue.")
    assert any("£10,000" in t and "£24,000" in t for t in founder_costs.checks(facts))


def test_a_target_that_covers_its_costs_raises_nothing():
    facts = context(monthly_cost_estimate="About $2,000 a month.",
                    fixed_costs="Rent $1,500, staff $500.", success_target="$90,000 in revenue.")
    assert founder_costs.checks(facts) == []


# --- no eval words (2026-11-11): per-sale costs come from the founder's own unit-cost answer
def test_a_per_sale_cost_is_found_by_the_founders_own_unit_cost_words():
    facts = context(monthly_cost_estimate=("About $9,000 a month: rent $4,000, staff $3,000, "
                                           "flour and butter $2,000."),
                    unit_economics="A loaf sells for $8 and costs $2 in flour and butter.")
    assert sorted(l["amount"] for l in founder_costs.fixed_lines(facts)) == [3000, 4000]


def test_the_founders_fixed_cost_answer_is_trusted_even_when_words_repeat():
    facts = context(monthly_cost_estimate="About $5,000 a month.",
                    fixed_costs="Rent $4,000, hosting $1,000.",
                    unit_economics="About $3 per customer for hosting.")
    assert sum(l["amount"] for l in founder_costs.fixed_lines(facts)) == 5000
