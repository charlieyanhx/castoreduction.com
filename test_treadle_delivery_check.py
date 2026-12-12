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


def report(facts, figures=PRICED, years=(), quantities=None):
    intake = {"facts": facts, **({"quantities": list(quantities)} if quantities else {})}
    result = {"prep": {"venture": {"customer_inputs": {"intake": intake}}},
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
    # One reader per figure (2026-12-11): "not sure yet" beside an amount is no longer read
    # from the words as costs not worked out; the reader types the $900 line and the review
    # page shows it back. Asked there, the founder says they do not know yet: the costs are
    # not worked out, no break-even is given, and the answer is not called unread.
    from packs.market_research_next.quantity import ANSWER_PREFIX, NOT_KNOWN

    facts = {**FACTS, "fixed_costs": "not sure yet, the lease is like $900", "monthly_cost_estimate": "",
             ANSWER_PREFIX + "fixed_costs": NOT_KNOWN}
    lease = {"kind": "fixed_cost", "amount": 900, "currency": "USD", "label": "lease",
             "said": "the lease is like $900", "field": "fixed_costs"}
    figures = [f for f in PRICED if f["key"] != "fixed_costs_month"]
    found = codes(delivery_check.check(report(facts, figures, quantities=[lease]), text=""))
    assert "unread_monthly_costs" not in found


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


# --- review 2026-12-06: each of these was a false finding, said to the founder as a fact
import dataclasses  # noqa: E402

UK = [_fig("price", 40.0, "£ per visit", "founder"), _fig("unit_cost", 8.0, "£ per visit"),
      _fig("unit_margin", 32.0, "£ per visit"), _fig("fixed_costs_month", 440.0, "£ per month"),
      _fig("break_even_month", 14, "visits"), _fig("capacity_year", 1500.0, "visits per year")]
UK_FACTS = {"business_model": "£40 a visit.", "unit_economics": "about £8 a visit",
            "fixed_costs": "van £300, phone £40, insurance £100.", "service_capacity": "6 visits a day, 5 days a week",
            "success_target": "£6,000 a month in sales"}


def _found(text, facts=UK_FACTS, figures=UK, **sections):
    r = report(facts, figures + [_fig("target_revenue", 72000.0, "£ per year", "founder")])
    r.result.update(sections)
    return delivery_check.check(r, text=text)


def test_an_answer_with_a_number_but_no_figure_of_that_kind_is_not_called_unread():
    no_price = {**UK_FACTS, "business_model": "A 12-week coaching programme for new managers."}
    figures = [f for f in UK if f["key"] not in ("price", "unit_cost", "unit_margin", "break_even_month")]
    assert "unread_price" not in codes(_found("", no_price, figures))
    a_limit = {**UK_FACTS, "service_capacity": "between us we can look after maybe 200 clients before we hire"}
    without = [f for f in UK if f["key"] != "capacity_year"]
    assert "unread_capacity" not in codes(_found("", a_limit, without))
    assert "unread_capacity" in codes(_found("", UK_FACTS, without))            # a rate, and not read
    assert "unread_price" in codes(_found("", UK_FACTS, []))                    # a price, and not read


def test_two_names_for_one_unit_are_not_a_mismatch_and_plurals_are_spelled():
    figures = [_fig("price", 79.0, "$ per inspector", "founder")]
    years = [{"year": 1, "units": 40, "unit": "paying inspector seats", "revenue": 37920}]
    assert codes(delivery_check.units(report({"business_model": "$79 per inspector per month"}, figures, years).result,
                                      {f["key"]: f for f in figures}, years)) == []
    figures = [_fig("price", 12.0, "$ per batch", "founder"), _fig("capacity_year", 100.0, "batches per year")]
    years = [{"year": 1, "units": 300, "unit": "batch", "revenue": 3600}]
    told = delivery_check.bounds({}, {f["key"]: f for f in figures}, years)[0]["message"]
    assert "300 batches" in told and "batchs" not in told


def test_a_number_said_of_something_else_in_the_sentence_is_not_a_second_break_even():
    assert codes(_found("Break-even needs 14 visits a month, while a busy rival may handle 60 visits a month.")) == []
    assert codes(_found("Break-even is 30 visits a month.")) == ["break_even_restated"]


def test_a_rivals_price_the_research_found_is_not_the_founders_in_the_wrong_currency():
    rival = {"pricing": {"title": "Pricing", "data": {"competitors": [
        {"competitor": "A US chain", "url": "https://example.test/chain", "tiers": [{"price": 40, "currency": "USD"}]}]}}}
    assert codes(_found("A US chain charges $40 a visit.", **rival)) == []
    assert codes(_found("The founder charges $40 a visit.")) == ["wrong_currency"]
    # The report's own wording, or a number that is not a price, excuses nothing.
    own = {"go_to_market": {"title": "Plan", "data": {"steps": ["Week 1: charge $40 a visit to the first ten customers."],
                                                       "reach": {"currency": "USD", "visits": 40}}},
           "composition": {"data": {"first_90_days": {"weeks": "Charge $40 a visit."}}}}
    assert codes(_found("Week 1: charge $40 a visit.", **own)) == ["wrong_currency"]


def test_an_unread_answer_is_still_called_unread_however_its_figure_is_written():
    for said in ("30 GBP a visit", "EUR 30 a visit", "30/visit", "30.50 a visit", "I charge 30 for a visit"):
        assert "unread_price" in codes(_found("", {**UK_FACTS, "business_model": said}, [])), said
    without = [f for f in UK if f["key"] != "capacity_year"]
    for said in ("20 customers daily", "20 customers/day", "20 clients weekly"):
        assert "unread_capacity" in codes(_found("", {**UK_FACTS, "service_capacity": said}, without)), said


def test_the_rule_is_checked_however_it_is_put_and_a_fact_about_the_business_is_not():
    for said in ("VAT is mandatory for businesses whose turnover exceeds £85,000.",
                 "Register for VAT as soon as turnover exceeds £85,000.",
                 "VAT applies once rolling 12-month taxable turnover exceeds £85,000.",
                 "If the founder's turnover exceeds £85,000 they must register for VAT.",
                 "The VAT threshold, currently £85,000, is some way off.",
                 "Turnover that exceeds the £85,000 VAT threshold triggers registration."):
        assert codes(_found(said)) == ["vat_threshold"], said
    for said in ("If demand holds, the founder's turnover exceeds £110,000 in year two, which is past the VAT threshold.",
                 "The founder must register for VAT because turnover exceeds £110,000 in year two.",
                 "Once the shop opens, the founder's turnover exceeds £110,000, so VAT applies."):
        assert codes(_found(said)) == [], said


def test_a_number_that_is_not_a_price_or_a_rate_is_not_an_unread_one():
    figures = [f for f in UK if f["key"] not in ("price", "unit_cost", "unit_margin", "break_even_month")]
    for said in ("Bookings from 9 a.m. to 5 p.m. every day", "Our rates are fair; we cover 3 towns",
                 "I take 6 a day on average", "The first 2 visits are free"):
        assert "unread_price" not in codes(_found("", {**UK_FACTS, "business_model": said}, figures)), said
    without = [f for f in UK if f["key"] != "capacity_year"]
    assert "unread_capacity" not in codes(_found("", {**UK_FACTS, "service_capacity": "open 5 days a week"}, without))


def test_customers_counted_at_a_year_of_a_weekly_price_are_not_a_mismatch():
    figures = {"price": _fig("price", 5.0, "$ per member-week", "founder")}
    years = [{"year": 1, "units": 100, "unit": "member", "price": 260.0, "revenue": 26000}]
    assert delivery_check.units({}, figures, years) == []
    wrong = [{"year": 1, "units": 100, "unit": "member", "price": 5.0, "revenue": 500}]
    assert codes(delivery_check.units({}, figures, wrong)) == ["units_mismatch"]


def test_more_than_a_number_is_still_a_number_said_of_break_even():
    assert codes(_found("Break-even needs more than 60 visits a month.")) == ["break_even_restated"]


def test_a_thing_and_a_time_of_it_are_not_two_names_for_one_unit():
    assert delivery_check._same_thing("paying inspector seats", "inspector")
    assert not delivery_check._same_thing("room night", "room")


def test_only_a_statement_of_the_vat_threshold_is_checked_as_one():
    assert codes(_found("The founder's year 2 turnover exceeds £110,000, so VAT registration follows.")) == []
    assert codes(_found("The VAT deregistration threshold of £88,000 is not relevant yet.")) == []
    assert codes(_found("VAT registration is required once turnover exceeds £85,000.")) == ["vat_threshold"]
    assert codes(_found("The VAT threshold of £85,000 applies.")) == ["vat_threshold"]


def test_a_section_of_the_wrong_shape_never_loses_the_finished_report():
    for broken in ([1], "failed", None):
        r = Report(type="t", result={"prep": {}, "revenue": broken}, sections=None)
        after = delivery_check.checked(r)
        assert delivery_check.KEY in after.execution


def test_a_report_that_could_not_be_printed_is_not_recorded_as_checked(monkeypatch):
    monkeypatch.setattr(delivery_check, "printed_text", lambda report: "")
    record = delivery_check.checked(report(FACTS)).execution[delivery_check.KEY]
    assert record["ok"] is False and record["ran"] is False


def test_what_the_last_steps_left_undone_is_said_to_the_reader():
    base = report(FACTS, PRICED + [_fig("target_revenue", 60000.0, "$ per year", "founder")])
    clean = dataclasses.replace(base, execution={"audit": {"ok": True, "unresolved": 0, "removed": 3}})
    assert delivery_check.check(clean, text="") == []
    # Only what is printed is counted, and it is placed by its heading, never quoted: the
    # check's record also holds text no reader sees.
    struck = [{"quote": "The largest rival in the town holds 900 reviews online."},
              {"quote": "It first opened on the high street in 2019."},
              {"quote": "pre_launch base 2% x 1/(1 + 2/10), clamped to [0.5%, 25%]."}]
    page = "Competitors\nThe largest rival in the town holds 900 reviews online. It first opened on the high street in 2019."
    failed = dataclasses.replace(base, execution={"audit": {
        "ok": False, "unresolved": 3, "failures": ["APITimeoutError"], "verdict_sentences_removed": 1, "struck": struck}})
    found = delivery_check.check(failed, text=page)
    assert codes(found) == ["last_check_unfinished", "last_check_unresolved", "verdict_trimmed"]
    told = " ".join(f["message"] for f in found)
    assert "did not finish" in told and "2 statements" in told and "under: Competitors." in told
    assert "900 reviews" not in told and "clamped" not in told
    assert delivery_check.told(dataclasses.replace(failed, execution={
        **failed.execution, delivery_check.KEY: {"findings": found}}), "critical") == []     # not a figure to check
    # A check whose removals could not be applied is said as that, not as one that did not finish.
    withheld = dataclasses.replace(base, execution={"audit": {"ok": True, "withheld": True, "struck": struck}})
    found = delivery_check.check(withheld, text=page)
    assert codes(found) == ["last_check_not_applied"] and "did not finish" not in found[0]["message"]
    assert "could not be applied" in found[0]["message"] and "2 statements" in found[0]["message"]
    base.result["composition"] = {"data": {"available": True, "verdict": "Go", "salvaged": "untraced number"}}
    assert codes(delivery_check.check(base, text="")) == ["verdict_salvaged"]


def test_a_founders_answer_the_page_cannot_carry_is_not_quoted_into_it():
    for said, shown in (("£32 a day per dog — that includes VAT", "£32 a day per dog, that includes VAT"),
                        ("£32 a day per dog, n/a for puppies", None)):
        found = _found("", {**UK_FACTS, "business_model": said}, [])
        message = next(f["message"] for f in found if f["code"] == "unread_price")
        assert "—" not in message and delivery_check._printable(message)
        assert (shown in message) if shown else ("(\"" not in message)


def test_a_double_quote_in_one_quoted_answer_cannot_unquote_the_next():
    from packs.market_research_next.print import RULES
    from treadle.print.check import Result, _text_rules
    facts = {**UK_FACTS, "business_model": "$30 a visit, 6\" blade", "service_capacity": "6 dogs a day, you bet"}
    told = [f["message"] for f in _found("", facts, []) if f["code"].startswith("unread_")]
    assert len(told) >= 2 and all(m.count(chr(34)) == 2 for m in told)
    seen = Result()
    _text_rules("Disclosures", "What this report could not read or check " + " ".join(told), RULES, seen)
    assert seen.ok, seen.errors
