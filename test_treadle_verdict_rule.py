"""The verdict chosen in code from the founder's figures and the grade of demand evidence
(packs/market_research_next/verdict.py, step 10, 2026-12-11).

One made-up business per row of the table, each condition alone, the five cases the plan
names (break-even beyond capacity, no capacity given, no price, demand only the founder's
belief, everything sourced), and businesses whose figures the real calculator works out.
No model and no network anywhere.
"""
from __future__ import annotations

import gzip
import json
import re
from pathlib import Path

import pytest

from packs.market_research_next import evidence_reader as R
from packs.market_research_next import verdict as V
from packs.market_research_next.analysis import economics, number_guard
from packs.market_research_next.analysis.base import second_person
from packs.market_research_next.compose import _refused_in_print

FIXTURES = sorted(Path(__file__).parent.glob("tests/treadle/print/fixtures/*.json.gz"))


def _f(key: str, value: float, unit: str = "", label: str = "", basis: str = "calculated", formula: str = "") -> dict:
    return {"key": key, "label": label or key, "value": value, "unit": unit, "basis": basis, "formula": formula}


#: A made-up candle stall: $30 a candle, $12 to make, $900 a month fixed, 50 a month to
#: break even, room for 200 a month.
STALL = [_f("price", 30, "$ per candle", basis="founder"), _f("unit_cost", 12, "$ per candle", basis="founder"),
         _f("unit_margin", 18, "$ per candle"), _f("fixed_costs_month", 900, "$ per month"),
         _f("break_even_month", 50, "candles", "Break-even a month"),
         _f("capacity_year", 2400, "candles"), _f("break_even_share_of_capacity", 0.25, "fraction")]
PAID = {"rung": "paid", "state": "read", "quote": "sold 80 candles at the Fernhill market",
        "field": "customer_evidence", "count": 80, "buyers": "strangers"}
RIVAL = {"competitor": "Wickstone", "url": "https://wickstone-example.com/",
         "tiers": [{"name": "Jar", "price": 32.0}], "source_domains": ["wickstone-example.com"],
         "conflict": False, "verified": True, "confidence": "medium"}
RIVAL_2 = {**RIVAL, "competitor": "Ember Lane", "url": "https://emberlane-example.com/",
           "source_domains": ["emberlane-example.com"]}
TWO = (RIVAL, RIVAL_2)


def _with(*more: dict, drop: tuple[str, ...] = ()) -> list[dict]:
    keys = {f["key"] for f in more} | set(drop)
    return [f for f in STALL if f["key"] not in keys] + list(more)


def _judge(monkeypatch, figures: list[dict], demand: dict | None, rivals=TWO, critical=()) -> dict:
    monkeypatch.setattr(economics, "figures", lambda context: {"figures": figures})
    return V.of({"pricing": {"data": {"competitors": list(rivals)}}}, demand, critical)


def _codes(v: dict) -> list[str]:
    return [c["code"] for c in v["conditions"]]


# --------------------------------------------------------------------------- each row
def test_row_7_everything_sourced_and_within_capacity_is_proceed(monkeypatch):
    v = _judge(monkeypatch, STALL, PAID)
    assert (v["verdict"], v["row"], v["conditions"]) == (V.PROCEED, 7, [])
    assert v["rule_version"] == V.RULE_VERSION
    assert v["basis"][0] == "Break-even needs 50 candles a month, 25.0% of the most the founder says can be made."


def test_row_1_no_price_is_not_enough_evidence_and_says_what_no_usable_figure_exists_for(monkeypatch):
    v = _judge(monkeypatch, [_f("fixed_costs_month", 900, "$ per month")], PAID)
    assert (v["verdict"], v["row"]) == (V.NOT_ENOUGH, 1)
    assert v["basis"][0] == ("Break-even could not be worked out: the report holds no usable figure for a price, "
                             "the cost of one sale.")


def test_row_1_a_sale_that_costs_its_price_is_called_a_likely_misreading_not_a_failed_plan(monkeypatch):
    v = _judge(monkeypatch, _with(_f("unit_margin", -2, "$ per candle"), drop=("break_even_month",)), PAID)
    assert (v["verdict"], v["row"]) == (V.NOT_ENOUGH, 1)
    assert "more often a misreading than a plan" in v["basis"][0]


@pytest.mark.parametrize("critical", [["The price could not be read."], "The price could not be read."])
def test_row_1_a_critical_finding_of_the_delivery_check_leaves_the_economics_unworked(monkeypatch, critical):
    v = _judge(monkeypatch, STALL, PAID, critical=critical)
    assert (v["verdict"], v["row"]) == (V.NOT_ENOUGH, 1)
    assert v["basis"][0].endswith(" The price could not be read.")


def test_row_2_break_even_beyond_capacity_is_do_not_proceed_whatever_the_demand(monkeypatch):
    v = _judge(monkeypatch, _with(_f("capacity_year", 375, "candles"), _f("break_even_share_of_capacity", 1.6)), PAID)
    assert (v["verdict"], v["row"]) == (V.DO_NOT, 2)
    assert v["basis"][0] == ("Break-even needs 50 candles a month, 160.0% of the most the founder says can be made, "
                             "so the plan as stated cannot cover its costs.")


def test_row_3_demand_only_the_founders_belief_is_not_enough_evidence(monkeypatch):
    v = _judge(monkeypatch, STALL, {"rung": "belief", "state": "read", "quote": "people will love it",
                                    "buyers": "not_said"})
    assert (v["verdict"], v["row"], v["demand"]["grade"]) == (V.NOT_ENOUGH, 3, "Very low")
    assert v["test"] == {"claim": "demand", "text": "Take paid orders or deposits before committing. The mark "
                                                    "to reach is the break-even of 50 candles a month."}
    assert _judge(monkeypatch, STALL, {**PAID, "rung": "intent"})["row"] == 3


def test_row_4_evidence_given_and_not_read_is_said_to_be_unread(monkeypatch):
    v = _judge(monkeypatch, STALL, {"rung": None, "state": R.NOT_READ})
    assert (v["verdict"], v["row"]) == (V.NOT_ENOUGH, 4) and "could not be read" in v["basis"][1]


def test_row_5_no_evidence_of_demand_given_is_not_enough_evidence(monkeypatch):
    v = _judge(monkeypatch, STALL, {"rung": None, "state": R.NONE_GIVEN})
    assert (v["verdict"], v["row"]) == (V.NOT_ENOUGH, 5) and "No evidence of demand" in v["basis"][1]


def test_row_6_no_capacity_given_is_never_proceed(monkeypatch):
    v = _judge(monkeypatch, _with(drop=("capacity_year", "break_even_share_of_capacity")), PAID)
    assert (v["verdict"], v["row"], _codes(v)) == (V.CONDITIONS, 6, ["capacity_unknown"])
    assert v["test"]["text"] == "State the most the business can sell or serve in a month."


def test_every_row_of_the_table_is_reached():
    seen = {V.decide(state, demand, found)[1] for state, demand, found in (
        ({"state": V.UNWORKED}, PAID, []), ({"state": V.BEYOND}, PAID, []), ({"state": V.WITHIN}, {"rung": "intent"}, []),
        ({"state": V.WITHIN}, {"state": R.NOT_READ}, []), ({"state": V.WITHIN}, {"state": R.NONE_GIVEN}, []),
        ({"state": V.WITHIN}, PAID, [{"code": "x"}]), ({"state": V.WITHIN}, PAID, []))}
    assert seen == set(range(1, 8))
    assert V.OUTCOMES == ("Proceed", "Proceed with conditions", "Do not proceed", "Not enough evidence to judge")


# --------------------------------------------------------------------------- conditions
@pytest.mark.parametrize("figures, demand, rivals, code", [
    (_with(_f("starting_volume_month", 20, "candles"), _f("break_even_covered_at_start", 0.4)), PAID, TWO,
     "start_below_break_even"),
    (_with(_f("capacity_year", 2400, "candles", formula="stated capacity over a year, counted as every day of the "
              "year or of the weeks given, since the days worked were not said")), PAID, TWO, "capacity_days_unsaid"),
    (_with(_f("break_even_month_after_hire", 260, "candles", "Break-even a month after the planned hire")), PAID, TWO,
     "hire_beyond_capacity"),
    (_with(_f("target_over_capacity", 5000, "$ per year")), PAID, TWO, "goal_beyond_capacity"),
    (_with(_f("take_home_share_of_capacity", 1.2)), PAID, TWO, "goal_beyond_capacity"),
    (_with(_f("target_below_fixed_costs", 800, "$ per year")), PAID, TWO, "goal_below_fixed_costs"),
    (_with(_f("break_even_month", 50, "candles", "Break-even a month, before any pay for the founder")), PAID,
     TWO, "founder_unpaid"),
    (STALL, {**PAID, "rung": "letter", "count": None}, TWO, "letter_only"),
    (STALL, {**PAID, "count": 12}, TWO, "demand_below_break_even"),
    (STALL, {**PAID, "count": None}, TWO, "demand_uncounted"),
    (STALL, {**PAID, "buyers": "known"}, TWO, "demand_from_known_buyers"),
    (STALL, {**PAID, "buyers": "not_said"}, TWO, "demand_buyers_unsaid"),
    (STALL, PAID, (), "price_unconfirmed"),
    (STALL, PAID, (RIVAL,), "price_thin"),
])
def test_each_condition_alone_makes_proceed_with_conditions(monkeypatch, figures, demand, rivals, code):
    v = _judge(monkeypatch, figures, demand, rivals)
    assert (v["verdict"], _codes(v)) == (V.CONDITIONS, [code])
    assert not any(b.startswith("Conditions: ") for b in v["basis"])
    assert v["test"]["text"] == v["conditions"][0]["step"]


def test_one_sale_against_a_break_even_of_fifty_is_not_proceed(monkeypatch):
    v = _judge(monkeypatch, STALL, {**PAID, "quote": "sold 1 candle to a neighbour", "count": 1})
    assert v["verdict"] == V.CONDITIONS and "demand_below_break_even" in _codes(v)
    assert "The sales the founder reports so far, 1, are fewer than" in " ".join(c["text"] for c in v["conditions"])


def test_the_founders_stated_mix_of_sales_is_the_plan_set_against_capacity(monkeypatch):
    blended = _f("break_even_month_blended", 230, "candles", "Break-even a month at the stated mix")
    v = _judge(monkeypatch, _with(blended), PAID)
    assert (v["verdict"], v["row"]) == (V.DO_NOT, 2)
    assert "at the founder's stated mix of sales" in v["basis"][0]


def test_a_member_target_that_brings_break_even_within_capacity_is_a_condition(monkeypatch):
    v = _judge(monkeypatch, _with(_f("capacity_year", 375, "candles"), _f("break_even_share_of_capacity", 1.6),
                                  _f("break_even_month_with_members", 20, "candles")), PAID)
    assert (v["verdict"], _codes(v)) == (V.CONDITIONS, ["members_needed"])


def test_a_member_target_whose_fees_alone_cover_the_fixed_costs_is_a_condition_not_do_not_proceed(monkeypatch):
    v = _judge(monkeypatch, _with(_f("capacity_year", 360, "candles"), _f("break_even_share_of_capacity", 1.6667), _f("membership_revenue_month", 1200)), PAID)
    assert (v["verdict"], _codes(v)) == (V.CONDITIONS, ["members_needed"])
    assert v["basis"][0].endswith("with the founder's member target met it needs none: the members' fees cover the fixed costs.")


def test_the_start_is_set_against_the_break_even_of_the_stated_mix(monkeypatch):
    v = _judge(monkeypatch, _with(_f("break_even_month_blended", 80.4, "candles"), _f("starting_volume_month", 60, "candles"),
                                  _f("break_even_covered_at_start", 1.2)), PAID)
    assert "start_below_break_even" in _codes(v) and "the break-even of 81;" in v["conditions"][0]["text"]


def test_cases_the_plan_may_not_meet_are_said_and_do_not_move_the_verdict(monkeypatch):
    v = _judge(monkeypatch, _with(_f("break_even_month_after_vat", 230.2, "candles",
                                     "Break-even a month once VAT is charged, before any pay for the founder"),
                                  _f("break_even_month_all_wholesale", 400, "candles",
                                     "Break-even a month if every sale is wholesale")), PAID)
    assert (v["verdict"], v["row"]) == (V.PROCEED, 7)
    assert v["basis"][-1] == ("In cases the plan may not meet: Break-even once VAT is charged needs 231 candles a month, "
                              "more than the most the founder says can be made. Break-even if every sale is wholesale "
                              "needs 400 candles a month, more than the most the founder says can be made.")


def test_an_answer_read_and_holding_no_evidence_is_said_to_hold_none(monkeypatch):
    v = _judge(monkeypatch, STALL, {"rung": None, "state": R.NONE_FOUND})
    assert (v["verdict"], v["row"]) == (V.NOT_ENOUGH, 5) and "gives no evidence" in v["basis"][1]


def test_figures_the_calculator_could_not_work_out_are_not_called_missing(monkeypatch):
    def broken(context):
        raise KeyError("price")
    monkeypatch.setattr(economics, "figures", broken)
    v = V.of({}, PAID)
    assert v["row"] == 1 and v["basis"][0] == "The founder's figures could not be worked out, so break-even was not worked out."
    assert v["test"]["text"] == "Check the founder's figures and work out break-even again."


@pytest.mark.parametrize("quote, printed", [
    ('a regular said "you should open a shop"', "a regular said 'you should open a shop'"),
    ("\u201cyou will love it\u201d \u2014 a customer", "'you will love it', a customer"),
    ("'til the fair", "'til the fair"), ('"sold 80 candles"', "sold 80 candles")])
def test_the_founders_quote_keeps_its_own_edges(quote, printed):
    assert V._quoted(quote) == printed


def test_a_founder_who_says_what_they_will_take_home_is_not_said_to_be_unpaid(monkeypatch):
    v = _judge(monkeypatch, _with(_f("break_even_month", 50, "candles", "Break-even a month, before any pay for the founder"),
                                  _f("target_take_home", 2000, "$ per month", basis="founder")), PAID)
    assert "founder_unpaid" not in _codes(v)


def test_a_ticked_rung_is_said_to_be_ticked(monkeypatch):
    v = _judge(monkeypatch, STALL, {**R.confirmed("preorder", "30 deposits"), "buyers": "strangers"})
    assert "as the founder ticked it" in v["basis"][1]


# --------------------------------------------------------------------------- numbers and words
@pytest.mark.parametrize("share, shown", [(1.0004, "more than 100%"), (0.9996, "nearly 100%"), (0.005, "0.5%"),
                                          (0.25, "25.0%"), (1.6, "160.0%"), (1.005, "100.5%")])
def test_a_percent_never_contradicts_which_side_of_capacity_it_is(share, shown):
    assert V._pct(share) == shown


def test_a_subscriptions_break_even_is_a_standing_count_of_payers(monkeypatch):
    v = _judge(monkeypatch, [_f("price", 30, "$ per month", basis="founder"), _f("unit_cost", 20, "$ per month"),
                             _f("unit_margin", 10), _f("fixed_costs_month", 2000),
                             _f("break_even_month", 200, "paying customers")], PAID)
    assert v["basis"][0].startswith("Break-even needs 200 paying customers at any one time;")


def test_malformed_figures_and_readings_are_judged_as_having_nothing(monkeypatch):
    v = _judge(monkeypatch, _with(_f("break_even_share_of_capacity", float("nan"))), {"rung": ["paid"], "state": "read"})
    assert v["verdict"] in V.OUTCOMES and v["demand"]["rung"] is None

    def broken(context):
        raise KeyError("price")
    monkeypatch.setattr(economics, "figures", broken)
    assert V.of({}, PAID)["row"] == 1


QUOTES = ['a regular said "you should open a shop" and bought 37',
          "“you will love it” — a customer who paid",
          "sold " + "candles at the fair, " * 20]


@pytest.mark.parametrize("quote", QUOTES)
def test_the_founders_quote_prints_within_the_house_rules(monkeypatch, quote):
    v = _judge(monkeypatch, STALL, {**PAID, "quote": quote, "count": None})
    sentence = v["basis"][1]
    assert not second_person({"narrative": sentence}), sentence
    assert not _refused_in_print(sentence), sentence
    assert "—" not in sentence and len(sentence) < 400
    allowed = number_guard.Allowed(number_guard.given_by(STALL) | {25.0}, number_guard.values_in(quote))
    assert number_guard.untraced(sentence, allowed) == []


def _texts(v: dict) -> list[str]:
    return [*v["basis"], v["test"]["text"], *(c["text"] for c in v["conditions"]), *(c["step"] for c in v["conditions"]),
            *(row[k] for row in v["evidence"] for k in ("words", "rests_on", "claim", "role"))]


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.name.split(".")[0])
def test_every_stored_fixture_gets_a_verdict_from_its_result_alone(path):
    v = V.of(json.load(gzip.open(path, "rt"))["result"])
    assert v["verdict"] in V.OUTCOMES and v["basis"] and v["test"]["text"]
    for text in _texts(v):
        assert "—" not in text and not re.search(r"\b[a-z]+_[a-z]+\b", text), text
        assert not second_person({"narrative": text}), text
        assert not _refused_in_print(text), text


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.name.split(".")[0])
def test_no_number_in_the_reasons_is_one_the_figures_do_not_give(path):
    result = json.load(gzip.open(path, "rt"))["result"]
    figures = economics.figures(result)["figures"]
    shares = {f["value"] * 100 for f in figures if isinstance(f.get("value"), (int, float)) and 0 < f["value"] < 10}
    v = V.of(result, {"rung": "paid", "state": "read", "buyers": "strangers", "count": None})
    allowed = number_guard.Allowed(number_guard.given_by(figures) | shares | {100.0}, set())
    for text in v["basis"] + [v["test"]["text"]] + [c["step"] for c in v["conditions"]]:
        assert number_guard.untraced(text, allowed) == [], text


# --------------------------------------------------------------------------- the real calculator
def _business(quantities, **facts) -> dict:
    """The answers and the typed records a reader gives for them, each quoting the answer
    verbatim: the calculator reads its figures from these alone (one reader per figure)."""
    from packs.market_research_next import quantity_reader as qr

    return qr._context(facts, "", quantities)


def _usd(kind, amount, said, field, **more):
    return {"kind": kind, "amount": amount, "currency": "USD", "said": said, "field": field, **more}


def test_a_studio_the_calculator_works_out_is_judged_on_its_own_figures():
    result = _business([_usd("price", 40, "$40 an hour", "business_model", per="hour"),
                        _usd("unit_cost", 5, "About $5 per hour to run", "unit_economics", per="hour"),
                        _usd("fixed_cost", 2100, "Rent $2,100", "fixed_costs", label="rent"),
                        _usd("fixed_cost", 1400, "staff $1,400", "fixed_costs", label="staff"),
                        {"kind": "capacity", "amount": 50, "of": "hour", "period": "week",
                         "said": "Open 50 hours a week", "field": "service_capacity"}],
                       business_model="Studio hire, $40 an hour.",
                       unit_economics="About $5 per hour to run. We charge $40 per hour.",
                       fixed_costs="Rent $2,100, staff $1,400.", monthly_cost_estimate="About $3,500 a month.",
                       service_capacity="Open 50 hours a week.")
    v = V.of(result, PAID)
    assert v["economics"]["state"] == V.WITHIN and v["verdict"] in (V.PROCEED, V.CONDITIONS)


def test_a_subscription_the_calculator_works_out_has_no_capacity_to_test():
    result = _business([_usd("price", 30, "Subscription, $30 a month", "business_model", period="month"),
                        _usd("unit_cost", 20, "Each box costs $20 to make and ship", "unit_economics"),
                        _usd("fixed_cost", 1500, "Rent $1,500", "fixed_costs", label="rent"),
                        _usd("fixed_cost", 500, "software $500", "fixed_costs", label="software")],
                       business_model="Subscription, $30 a month.",
                       unit_economics="Each box costs $20 to make and ship.",
                       monthly_cost_estimate="About $2,000 a month.", fixed_costs="Rent $1,500, software $500.")
    v = V.of(result, PAID)
    assert v["economics"]["state"] == V.CAPACITY_UNKNOWN and "200 paying customers at any one time" in v["basis"][0]


def test_a_cost_above_the_price_the_calculator_drops_is_never_proceed():
    result = _business([_usd("price", 50, "$50 per lesson", "business_model", per="lesson"),
                        _usd("unit_cost", 60, "Each lesson costs us about $60", "unit_economics", per="lesson"),
                        _usd("fixed_cost", 3000, "Rent $3,000", "fixed_costs", label="rent")],
                       business_model="Lessons at $50 per lesson.", unit_economics="Each lesson costs us about $60.",
                       fixed_costs="Rent $3,000.", monthly_cost_estimate="About $3,000 a month.")
    assert V.of(result, PAID)["row"] == 1


def test_a_membership_the_calculator_works_out_is_judged_on_sessions_alone():
    # One reader: a membership is no typed figure, so the calculator gives no member
    # break-even and the rule never reaches "members_needed". Break-even on sessions alone,
    # 200 a month, is beyond 40 sessions a week (about 173 a month): do not proceed.
    # (While the wording reader stood, the member target brought it to 100, within capacity.)
    result = _business([_usd("price", 10, "Membership $10 a month", "business_model", per="membership", period="month"),
                        _usd("price", 12, "Average session is about $12", "unit_economics", per="session"),
                        _usd("unit_cost", 2, "Each session costs us about $2", "unit_economics", per="session"),
                        _usd("fixed_cost", 1500, "Rent $1,500", "fixed_costs", label="rent"),
                        _usd("fixed_cost", 500, "staff $500", "fixed_costs", label="staff"),
                        {"kind": "capacity", "amount": 40, "of": "session", "period": "week",
                         "said": "We can run 40 sessions a week", "field": "service_capacity"}],
                       business_model="Pay per session. Membership $10 a month for 50% off.",
                       unit_economics="Each session costs us about $2. Average session is about $12.",
                       fixed_costs="Rent $1,500, staff $500.", monthly_cost_estimate="About $2,000 a month.",
                       success_target="100 members in the first year.", service_capacity="We can run 40 sessions a week.")
    v = V.of(result, PAID)
    assert v["economics"]["state"] == V.BEYOND and v["verdict"] == V.DO_NOT
    assert "members_needed" not in _codes(v)
