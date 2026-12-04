"""The check a report passes on its way to the founder: what the calculator could not read,
and figures the report states two ways, said in the report and kept with the run."""
from __future__ import annotations

from packs.market_research_next import delivery_check
from packs.market_research_next.print import disclosures
from treadle.run import Report


def _fig(key, value, unit, basis="calculated"):
    return {"key": key, "label": key, "value": value, "unit": unit, "formula": "", "basis": basis}


PRICED = [_fig("price", 40.0, "$ per session", "founder"), _fig("unit_cost", 4.0, "$ per session"),
          _fig("unit_margin", 36.0, "$ per session"), _fig("fixed_costs_month", 2000.0, "$ per month"),
          _fig("break_even_month", 56, "sessions"), _fig("capacity_year", 2000.0, "sessions per year")]


def report(facts, figures=PRICED, years=()):
    result = {"prep": {"venture": {"customer_inputs": {"intake": {"facts": facts}}}},
              "revenue": {"title": "Revenue", "narrative": "", "metrics": {"economics": list(figures),
                                                                           "years": list(years)}}}
    return Report(type="t", result=result, sections=None)


def codes(found):
    return [f["code"] for f in found]


FACTS = {"business_model": "$40 a session.", "unit_economics": "about $4 a session in materials",
         "fixed_costs": "Studio $1,500, insurance $300, software $200.",
         "service_capacity": "8 sessions a day, 5 days a week, 50 weeks a year",
         "success_target": "$5,000 a month in sales"}


def test_a_report_whose_figures_were_all_read_raises_nothing():
    figures = PRICED + [_fig("target_revenue", 60000.0, "$ per year", "founder")]
    assert delivery_check.check(report(FACTS, figures), text="Break-even is 56 sessions a month.") == []


def test_a_price_the_calculator_could_not_read_is_said_with_the_founders_words():
    found = delivery_check.check(report({**FACTS, "business_model": "£30 a night per guest"}, figures=[]), text="")
    first = found[0]
    assert first["code"] == "unread_price" and first["severity"] == "critical" and first["audience"] == "founder"
    assert "£30 a night per guest" in first["message"]
    # The cost of one sale is not reported unread as well: the price finding covers it.
    assert "unread_cost_of_one_sale" not in codes(found)


def test_costs_the_founder_says_are_not_worked_out_are_not_called_unread():
    facts = {**FACTS, "fixed_costs": "not sure yet, the lease is like $900", "monthly_cost_estimate": ""}
    figures = [f for f in PRICED if f["key"] != "fixed_costs_month"]
    assert "unread_monthly_costs" not in codes(delivery_check.check(report(facts, figures), text=""))


def test_revenue_rows_that_count_another_unit_than_the_price_are_flagged_with_the_ratio():
    figures = [_fig("price", 20.0, "$ per desk", "founder"), _fig("fixed_costs_month", 900.0, "$ per month")]
    facts = {"business_model": "$20 per desk per month.", "constraints": "usually 4 desks a team",
             "success_target": "50 paying teams by the end of 2028"}
    years = [{"year": "1", "units": 25, "unit": "team", "price": 240.0, "revenue": 6000.0}]
    found = delivery_check.check(report(facts, figures, years), text="")
    mismatch = next(f for f in found if f["code"] == "units_mismatch")
    assert mismatch["severity"] == "critical" and "4 desks a team" in mismatch["message"]


def test_years_past_stated_capacity_are_flagged():
    years = [{"year": "1", "units": 1500, "unit": "session", "price": 40.0, "revenue": 60000.0},
             {"year": "2", "units": 3000, "unit": "session", "price": 40.0, "revenue": 120000.0}]
    found = delivery_check.check(report(FACTS, years=years), text="")
    over = next(f for f in found if f["code"] == "years_over_capacity")
    assert "150%" in over["message"] and "Year 2" in over["message"]


def test_a_break_even_restated_with_another_value_is_flagged_but_another_figure_is_not():
    text = ("Break-even is 56 sessions a month.\nAt the goal, break-even work rises to 125 sessions a month, "
            "with the 125 sessions a month the goal requires.\nOne section says break-even needs 70 sessions a month.")
    figures = PRICED + [_fig("sales_for_take_home", 125.0, "sessions per month")]
    found = [f for f in delivery_check.check(report(FACTS, figures), text=text) if f["code"] == "break_even_restated"]
    assert len(found) == 1 and "70" in found[0]["message"] and "56" in found[0]["message"]


def test_a_fixed_cost_total_said_two_ways_is_flagged_and_one_cost_line_is_not():
    text = ("Monthly fixed costs total $1,800 across three lines.\n"
            "Hiring an assistant adds a fixed cost of $1,500 per month.\n"
            "The fixed costs include Sam's $1,700 wage.")
    found = [f for f in delivery_check.check(report(FACTS), text=text) if f["code"] == "fixed_costs_restated"]
    assert len(found) == 1 and "1,800" in found[0]["message"] and "2,000" in found[0]["message"]


def test_a_founders_amount_shown_in_another_currency_is_flagged():
    figures = [_fig("price", 24.0, "£ per cut", "founder")]
    found = delivery_check.check(report({"business_model": "£24 a cut"}, figures),
                                 text="Hold the $24 price on the board.")
    assert "wrong_currency" in codes(found)


def test_a_vat_threshold_other_than_the_current_one_is_flagged_and_a_goal_beside_it_is_not():
    figures = [_fig("price", 30.0, "£ per class", "founder")]
    text = ("The £114,000 goal is above the £90,000 VAT registration threshold.\n"
            "Registration is mandatory once turnover exceeds £85,000, so VAT applies.")
    found = [f for f in delivery_check.check(report({"business_model": "£30 a class"}, figures), text=text)
             if f["code"] == "vat_threshold"]
    assert len(found) == 1 and "£85,000" in found[0]["message"]


def test_engine_words_on_the_page_are_kept_for_us_and_not_told_to_the_founder():
    text = "Rivals were counted (competitive_landscape).\nThe goal is pay: never show it as revenue."
    found = delivery_check.check(report(FACTS), text=text)
    assert {"section_key_shown", "instruction_shown"} <= set(codes(found))
    assert all(f["audience"] == "internal" for f in found if f["code"] in ("section_key_shown", "instruction_shown"))


def test_what_the_founder_is_told_is_recorded_with_the_run_and_printed_as_a_disclosure():
    after = delivery_check.checked(report({**FACTS, "business_model": "£30 a night per guest"}, figures=[]))
    record = after.execution[delivery_check.KEY]
    assert record["ok"] is False and record["findings"]
    told = delivery_check.told(after)
    critical = delivery_check.told(after, "critical")
    assert critical == told[:len(critical)] and "price answer" in critical[0]   # most important first
    items = dict(disclosures.sections({}, has_map=False, test_brief=False, unread=tuple(told)))
    assert disclosures.UNREAD in items and "£30 a night per guest" in items[disclosures.UNREAD]


def test_the_messages_never_address_the_reader_as_you():
    # A report that says "you" breaks a house rule and is not printed at all.
    import re
    after = delivery_check.checked(report({**FACTS, "business_model": "£30 a night per guest"}, figures=[]))
    for message in delivery_check.told(after):
        assert not re.search(r"\byou(?:r|rs)?\b", re.sub(r'"[^"]*"', "", message), re.I), message


def test_a_check_that_breaks_never_hides_the_others(monkeypatch):
    def broken(*args):
        raise RuntimeError("boom")
    monkeypatch.setattr(delivery_check, "CHECKS", (broken, delivery_check.coverage))
    found = delivery_check.check(report({**FACTS, "business_model": "£30 a night per guest"}, figures=[]), text="")
    assert "unread_price" in codes(found)
