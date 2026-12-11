"""Step 8 part 3: the founder's own pay, and break-even without and with it (2026-12-10).

A cost is the founder's own pay only where the reader and the founder's own words agree;
never a published wage. Cases from a pre-review of what today's code got wrong in silence
(out/spectrum-1208/step8/pay-tests.md). Every business here is made up."""
from __future__ import annotations

from packs.market_research_next.analysis import economics, founder_costs

SAID = "£50 a session. Each session costs me about £10. Rent £800 a month."
BASE = [
    {"kind": "price", "amount": 50, "currency": "GBP", "per": "session", "said": "£50 a session"},
    {"kind": "unit_cost", "amount": 10, "currency": "GBP", "per": "session", "said": "Each session costs me about £10"},
    {"kind": "fixed_cost", "amount": 800, "currency": "GBP", "period": "month", "label": "rent", "said": "Rent £800 a month"},
]


def context(said, quantities, **facts):
    return {"prep": {"venture": {"customer_inputs": {"description": said, "intake": {
        "facts": facts, "quantities": quantities}}}}}


def pay_line(amount, quote, own=True, period="month", **more):
    return {"kind": "fixed_cost", "amount": amount, "currency": "GBP", "period": period, "said": quote,
            **({"owner_pay": True} if own else {}), **more}


def found(said_more, extra, **facts):
    ctx = context(SAID + " " + said_more, BASE + extra, **facts)
    return {f["key"]: f for f in economics.figures(ctx)["figures"]}, ctx


def unpaid(figs):
    return figs["break_even_month"]["label"].endswith(economics.UNPAID)


def test_the_founders_own_pay_named_many_ways_gives_break_even_without_and_with_it():
    for quote, amount, without, with_pay in [("my wage £2,000 a month", 2000, 20, 70),
                                              ("I take £1,500 a month", 1500, 20, 58),
                                              ("salary for me £2,000 a month", 2000, 20, 70),
                                              ("I pay myself £2,000 a month", 2000, 20, 70)]:
        figs, _ = found(quote[0].upper() + quote[1:] + ".", [pay_line(amount, quote)])
        assert figs["owner_pay_month"]["value"] == amount, quote
        assert figs["break_even_month_without_owner_pay"]["value"] == without, quote
        assert figs["break_even_month_with_owner_pay"]["value"] == with_pay, quote
        assert figs["break_even_month"]["value"] == with_pay and not unpaid(figs), quote


def test_pay_said_by_the_year_or_the_week_is_a_month_of_it():
    figs, _ = found("I pay myself £24,000 a year.", [pay_line(24000, "I pay myself £24,000 a year", period="year")])
    assert figs["owner_pay_month"]["value"] == 2000 and figs["break_even_month_with_owner_pay"]["value"] == 70


def test_someone_elses_wage_is_never_the_founders_pay():
    for words in ("My assistant's wage £1,200 a month.", "Our wages for two baristas £1,200 a month."):
        quote = words.rstrip(".")
        figs, ctx = found(words, [pay_line(1200, quote, own=False)])
        assert "owner_pay_month" not in figs and unpaid(figs), words
        assert figs["break_even_month"]["value"] == 50


def test_the_founders_pay_is_shown_back_on_the_review_page_as_its_own_line():
    from packs.market_research_next.quantity import founder_numbers, readback

    _, ctx = found("My salary of £2,000 a month.", [pay_line(2000, "My salary of £2,000 a month")])
    lines = {l["what"]: l for l in readback(founder_numbers(ctx))}
    assert lines["Your own pay"]["read"].startswith("£2,000 a month, read as your own pay")


def test_a_correction_of_the_founders_pay_is_still_their_pay():
    figs, _ = found("My wage £2,000 a month. Correction: the wage is £2,500 a month now.",
                    [pay_line(2000, "My wage £2,000 a month", label="wage"),
                     pay_line(2500, "the wage is £2,500 a month now", own=False, field="number_corrections", label="wage")],
                    number_corrections="the wage is £2,500 a month now")
    assert figs["owner_pay_month"]["value"] == 2500 and not unpaid(figs)
    assert figs["break_even_month_with_owner_pay"]["value"] == 83


def test_the_label_follows_the_lines_the_figures_use():
    # The older reader's lines carry no mark: no split is made from them.
    figs, _ = found("", [])
    assert "break_even_month_without_owner_pay" not in figs


def test_drawings_software_is_not_pay():
    figs, _ = found("Drawings software £40 a month.", [pay_line(40, "Drawings software £40 a month", own=False)])
    assert unpaid(figs) and "owner_pay_month" not in figs


def test_a_goal_of_pay_with_no_pay_line_is_the_founders_pay():
    goal = {"kind": "goal_pay", "amount": 2000, "currency": "GBP", "period": "month", "said": "I want to take home £2,000 a month"}
    figs, _ = found("I want to take home £2,000 a month.", [goal])
    assert figs["owner_pay_month"]["value"] == 2000
    assert figs["break_even_month_without_owner_pay"]["value"] == 20
    assert figs["break_even_month_with_owner_pay"]["value"] == 70


def test_a_pay_line_and_a_goal_of_pay_are_never_added_in_silence():
    goal = {"kind": "goal_pay", "amount": 2000, "currency": "GBP", "period": "month", "said": "I want to take home £2,000 a month"}
    figs, ctx = found("My wage £2,000 a month. I want to take home £2,000 a month.",
                      [pay_line(2000, "My wage £2,000 a month"), goal])
    assert "sales_for_take_home" not in figs                  # was 120: the pay counted twice
    assert figs["owner_pay_month"]["value"] == 2000 and figs["break_even_month_with_owner_pay"]["value"] == 70
    assert any("on top of the pay is not said" in t for t in founder_costs.checks(ctx))


def test_a_sole_trader_who_says_nothing_of_pay_is_shown_before_any_pay():
    figs, _ = found("", [])
    assert unpaid(figs) and figs["break_even_month"]["value"] == 20 and "owner_pay_month" not in figs


def test_my_salary_of_and_other_phrasings_rest_on_the_readers_mark_not_a_word_list():
    for quote in ("My salary of £2,000 a month", "Drawings of £2,000 a month for me", "£2,000 a month to live on"):
        figs, _ = found(quote + ".", [pay_line(2000, quote)])
        assert figs["owner_pay_month"]["value"] == 2000 and not unpaid(figs), quote
