"""The line set (packs/market_research_next/line_set.py): made-up businesses along the
lines every business sits on. The suite scores the readers' kept answers offline: no
check may be worse than its baseline, the set covers every point of every line, and the
scoring itself says what it should of readings made up here."""
import json
from pathlib import Path

import pytest

from packs.market_research_next import line_set
from treadle import run_files

HOME = Path(__file__).parent / "tests" / "treadle" / "lines"


@pytest.fixture(scope="module")
def kept():
    cases = line_set.load(HOME / "cases.json")["cases"]
    answers = line_set.load(HOME / "answers.json")["answers"]
    return cases, answers, line_set.score(cases, answers)


def test_every_point_of_every_line_has_a_business_and_every_business_is_on_every_line(kept):
    cases, _, _ = kept
    assert line_set.problems(cases) == []
    assert len(line_set.survey_lines()) == 19 and len(line_set.LINES) == 22


def test_a_set_that_is_not_whole_says_what_is_missing(kept):
    cases, _, _ = kept
    one = json.loads(json.dumps(cases[0]))
    one["at"]["reach"] = "the moon"
    one["expect"] = [{"line": "weather", "check": "ways", "want": []}, {"line": "reach", "check": "mood", "want": 1}]
    said = line_set.problems([one, one])
    assert any("used twice" in s for s in said) and any("no point on the line 'reach'" in s for s in said)
    assert any("names the line 'weather'" in s for s in said) and any("names the check 'mood'" in s for s in said)
    assert any(s == "no case sits at 'the world' on the line 'reach'" for s in said)


def test_no_check_is_worse_than_its_baseline(kept):
    _, _, results = kept
    baseline = line_set.load(HOME / "baseline.json")
    assert line_set.worse(line_set.table(results), baseline["verdicts"]) == []
    assert line_set.totals(results) == baseline["totals"]
    assert line_set.by_layer(results) == baseline["by_layer"]


def test_every_business_was_read_by_both_readers(kept):
    cases, answers, _ = kept
    for case in cases:
        assert isinstance(answers[case["id"]]["reach"], dict) and isinstance(answers[case["id"]]["quantity"], dict), case["id"]


def test_the_result_is_said_line_by_line_with_each_failure_under_its_layer(kept):
    cases, _, results = kept
    lines = line_set.by_line(cases, results)
    assert list(lines) == line_set.survey_lines()
    assert lines["language"]["held"] is False and lines["reach"]["held"] is True
    assert sum(len(p["cases"]) for p in lines["reach"]["points"].values()) == len(cases)
    said = line_set.printed(cases, results)
    assert "[the record holds nothing for this line]" in said
    # The failures are listed when there are any: the set itself had none left by 2026-12-09.
    failed = any(e["verdict"] in ("missing", "wrong") for entries in results.values() for e in entries)
    assert ("FAILURES" in said) == failed
    for entries in results.values():
        for entry in entries:
            assert ("layer" in entry) == (entry["verdict"] in ("missing", "wrong"))
            assert entry.get("layer", run_files.RULE) in run_files.LAYERS


# ------------------------------------------------------------------ the scoring, on readings made up here
CASE = {"id": "made-up", "description": "A stall selling pies.",
        "answers": {"delivery_mode": "People come to the stall.", "geography": "Otley market, West Yorkshire.",
                    "business_model": "£4 a pie.", "fixed_costs": "Pitch £100 a month, gas £30 a month.",
                    "success_target": "£2,000 a month in sales."},
        "expect": [{"line": "reach", "check": "ways", "want": [["customer", "point", "now"]]},
                   {"line": "country", "check": "country", "want": "GB"},
                   {"line": "reach", "check": "method", "want": ["catchment"]},
                   {"line": "how charged", "check": "price", "want": {"amount": 4, "unit": "pie", "sign": "£"}},
                   {"line": "scale", "check": "fixed_costs", "want": 130},
                   {"line": "what the founder wants", "check": "goal", "want": {"yearly": 24000, "basis": "revenue"}},
                   {"line": "reach", "check": "place", "want": {"name": "Otley", "near": [53.90, -1.69]}}]}
WAY = {"moves": "customer", "where": "point", "names": ["Otley market"], "within": "West Yorkshire", "when": "now",
       "buyers": "public", "present": "residents", "said": "People come to the stall", "field": "delivery_mode"}
REACH = {"ways": [WAY], "sells": "pies", "currency": "GBP", "country": "GB"}
NUMBERS = {"quantities": [
    {"kind": "price", "amount": 4, "currency": "GBP", "per": "pie", "said": "£4 a pie"},
    {"kind": "fixed_cost", "amount": 100, "currency": "GBP", "period": "month", "label": "pitch", "said": "Pitch £100 a month"},
    {"kind": "fixed_cost", "amount": 30, "currency": "GBP", "period": "month", "label": "gas", "said": "gas £30 a month"},
    {"kind": "goal_sales", "amount": 2000, "currency": "GBP", "period": "month", "said": "£2,000 a month in sales"}]}


def verdicts(entries):
    return {f"{e['line']} / {e['check']}": (e["verdict"], e.get("layer")) for e in entries}


def test_a_failure_is_printed_under_its_layer_with_what_was_wanted_and_got():
    # On a reading made up here: the set itself may have no failure to print.
    other = {**CASE, "expect": [{**e, "want": {**e["want"], "amount": 5}} if e["check"] == "price" else e
                                for e in CASE["expect"]]}
    results = {CASE["id"]: line_set.run(other, {"reach": REACH, "quantity": NUMBERS})}
    said = line_set.printed([other], results)
    assert "FAILURES" in said and "how charged / price" in said
    assert any(e.get("layer") in run_files.LAYERS for e in results[CASE["id"]])


def test_a_right_reading_is_right_and_the_map_is_left_out_unless_it_was_asked():
    got = verdicts(line_set.run(CASE, {"reach": REACH, "quantity": NUMBERS}))
    assert "reach / place" not in got
    assert set(got.values()) == {("right", None)}, got
    near = verdicts(line_set.run(CASE, {"reach": REACH, "quantity": NUMBERS}, {"place": [53.91, -1.70]}))
    assert near["reach / place"] == ("right", None)
    far = verdicts(line_set.run(CASE, {"reach": REACH, "quantity": NUMBERS}, {"place": [34.05, -118.24]}))
    assert far["reach / place"] == ("wrong", "tool")
    none = verdicts(line_set.run(CASE, {"reach": REACH, "quantity": NUMBERS}, {"place": None}))
    assert none["reach / place"] == ("missing", "tool")
    unnamed = verdicts(line_set.run(CASE, {"reach": REACH, "quantity": NUMBERS}, {"place": None, "unnamed": True}))
    assert unnamed["reach / place"] == ("missing", "reader")


def test_a_readers_miss_is_the_readers_and_a_refusal_by_code_is_a_rules():
    # The reader read the stall as a business that travels: its own answer did not hold what was wanted.
    posted = {**REACH, "ways": [{**WAY, "moves": "business", "where": "region"}]}
    got = verdicts(line_set.run(CASE, {"reach": posted, "quantity": NUMBERS}))
    assert got["reach / ways"] == ("wrong", "reader")
    assert got["reach / method"] == ("wrong", "reader")                # the method follows the way read: one fault, the reader's
    # The ways right and the method wrong is the choice of method: the orchestrator's.
    state = line_set.seen(CASE, {"reach": REACH, "quantity": NUMBERS})
    assert line_set.layer("method", ["market"], state, {"reach": REACH}, "reach", None,
                          [["customer", "point", "now"]]) == "orchestrator"
    # A reader that gave the wrong currency is the reader's, for the figures as for the record.
    dollars = line_set.seen(CASE, {"reach": {**REACH, "currency": "USD"}, "quantity": NUMBERS})
    assert line_set.layer("figure_currency", "GBP", dollars, {"reach": {**REACH, "currency": "USD"}}, "money") == "reader"
    assert line_set.layer("figure_currency", "EUR", state, {"reach": REACH}, "money") == "reader"
    assert line_set.layer("figure_currency", "GBP", dollars, {"reach": REACH}, "money") == "rule"
    # The reader held the goal, written as another language writes a thousand, which code
    # does not find in the answer: refused by a rule, and so asked of the founder.
    worded = {"quantities": [*NUMBERS["quantities"][:3],
                             {"kind": "goal_sales", "amount": 2000, "currency": "GBP", "period": "month",
                              "said": "2.000 im Monat"}]}
    in_words = {**CASE, "answers": {**CASE["answers"], "success_target": "2.000 im Monat."}}
    got = verdicts(line_set.run(in_words, {"reach": REACH, "quantity": worded}))
    assert got["what the founder wants / goal"][0] == "asked"
    # Said in words, it is found: "two thousand pounds" was refused until 2026-12-09.
    worded["quantities"][-1]["said"] = "Two thousand pounds a month in sales"
    in_words = {**CASE, "answers": {**CASE["answers"], "success_target": "Two thousand pounds a month in sales."}}
    got = verdicts(line_set.run(in_words, {"reach": REACH, "quantity": worded}))
    assert got["what the founder wants / goal"] == ("right", None)
    # One line of two read, where the founder's words hold both: the review page asks, so it is settled there.
    short = {"quantities": [q for q in NUMBERS["quantities"] if q.get("label") != "gas"]}
    got = verdicts(line_set.run(CASE, {"reach": REACH, "quantity": short}))
    assert got["scale / fixed_costs"] == ("asked", None)
    # What tells the two apart is the reader's own answer: a sum is held when its lines add up to it.
    assert line_set._raw_holds("fixed_costs", 130, {"quantity": NUMBERS}) is True
    assert line_set._raw_holds("fixed_costs", 130, {"quantity": short}) is False
    assert line_set._raw_holds("price", None, {"quantity": short}) is False and line_set._raw_holds("price", None, {"quantity": {}}) is True
    # A cost said for each of two is held when the reader gave the cost and the two.
    each = {"quantities": [{"kind": "fixed_cost", "amount": 300, "period": "month"}, {"kind": "count", "amount": 2},
                           {"kind": "fixed_cost", "amount": 180, "per": "rider", "period": "month"}]}
    assert line_set._raw_holds("fixed_costs", 660, {"quantity": each}) is True
    assert line_set._raw_holds("fixed_costs", 480, {"quantity": each}) is True and line_set._raw_holds("fixed_costs", 900, {"quantity": each}) is False
    # A capacity or a goal said for a day or a month is held when it comes to the year's figure by the reader's own fields.
    daily = {"quantities": [{"kind": "capacity", "amount": 12, "period": "day", "days_a_week": 5},
                            {"kind": "goal_sales", "amount": 2000, "period": "month"}]}
    assert line_set._raw_holds("capacity", 3120, {"quantity": daily}) is True
    assert line_set._raw_holds("capacity", 4380, {"quantity": daily}) is False
    assert line_set._raw_holds("goal", {"yearly": 24000, "basis": "revenue"}, {"quantity": daily}) is True
    assert line_set._raw_holds("goal", {"yearly": 48, "basis": "revenue"}, {"quantity": daily}) is False


def test_a_way_wanted_anywhere_does_not_take_the_place_of_one_wanted_somewhere():
    got = {("goods", "point", "now"), ("goods", "country", "now")}
    assert line_set._ways_match(got, [["goods", None, "now"], ["goods", "country", "now"]])
    assert line_set._ways_match(got, [["goods", "country", "now"], ["goods", None, "now"]])
    assert not line_set._ways_match(got, [["goods", "country", "now"]])
    assert not line_set._ways_match(got, [["goods", "country", "now"], ["goods", "region", "now"]])


def test_a_wrong_country_is_not_softened_by_a_question_about_something_else():
    asking = {"reach": line_set.reach.Reach(), "reach_asked": [{"ask": "Where are these customers?"}], "figures_asked": []}
    assert line_set.judged("country", "GB", "US", asking) == "wrong"
    assert line_set.judged("ways", [["customer", "point", "now"]], [["goods", "?", "now"]], asking) == "asked"


def test_a_price_wanted_with_no_sign_is_judged_on_its_amount_and_unit():
    state = line_set.seen(CASE, {"reach": REACH, "quantity": NUMBERS})
    assert line_set.judged("price", {"amount": 4, "unit": "pie"}, [4.0, "pie", "anything"], state) == "right"
    assert line_set.judged("price", {"amount": 5, "unit": "pie"}, [4.0, "pie", "£"], state) == "wrong"


def test_a_case_in_the_wrong_shape_is_said_and_a_calculator_that_raises_is_a_finding(monkeypatch):
    bad = {**CASE, "expect": [{"line": "reach", "check": "ways", "want": [["customer", "point"]]},
                              {"line": "how charged", "check": "price", "want": 4},
                              {"line": "reach", "check": "area", "want": "maybe"},
                              {"line": "scale", "check": "fixed_costs", "want": 130},
                              {"line": "scale", "check": "fixed_costs", "want": 130}, "not a record"]}
    said = line_set.problems([bad])
    assert sum("is not in its shape" in s for s in said) == 3
    assert any("'scale / fixed_costs' is expected twice" in s for s in said) and any("is not a record" in s for s in said)
    assert any("no description or no answers" in s for s in line_set.problems([{"id": "x", "expect": []}]))

    def broken(context):
        raise ZeroDivisionError("a price of nought")

    monkeypatch.setattr(line_set.quantity_reader, "_figures", broken)
    got = verdicts(line_set.run(CASE, {"reach": REACH, "quantity": NUMBERS}))
    assert got["how charged / price"] == ("wrong", "rule") and got["reach / ways"] == ("right", None)


def test_a_reader_that_could_not_be_reached_is_a_tools_fault_and_never_a_misreading():
    got = verdicts(line_set.run(CASE, {"reach": None, "quantity": None}))
    assert got["reach / ways"] == ("missing", "tool") and got["country / country"] == ("missing", "tool")
    # The figures are still read from the founder's words by code: right, with no reader.
    assert got["how charged / price"] == ("right", None)
    # In words too, since the patterns read every answer in its plain form (plain.py).
    worded = {**CASE, "answers": {**CASE["answers"], "business_model": "Four pounds a pie."}}
    assert verdicts(line_set.run(worded, {"reach": None, "quantity": None}))["how charged / price"] == ("right", None)
    # Said in a way no pattern knows, and with no reader to read it: missing, and the tool's.
    silent = {**CASE, "answers": {**CASE["answers"], "business_model": "A fiver a pie, give or take."}}
    assert verdicts(line_set.run(silent, {"reach": None, "quantity": None}))["how charged / price"] == ("missing", "tool")


def test_a_figure_that_should_not_be_made_is_wrong_when_one_is_made():
    quoted = {**CASE, "expect": [{"line": "how charged", "check": "price", "want": None}]}
    assert verdicts(line_set.run(quoted, {"reach": REACH, "quantity": NUMBERS}))["how charged / price"] == ("wrong", "reader")
    none = {"quantities": NUMBERS["quantities"][1:]}
    free = {**quoted, "answers": {**CASE["answers"], "business_model": "Every job is quoted."}}
    assert verdicts(line_set.run(free, {"reach": REACH, "quantity": none}))["how charged / price"][0] == "right"


def test_a_check_dropped_from_a_business_is_worse_than_its_baseline():
    now = line_set.table({"made-up": line_set.run(CASE, {"reach": REACH, "quantity": NUMBERS})})
    before = {"made-up": [{**now["made-up"][0], "money / currency": "right", "reach / place": "right"}]}
    assert line_set.worse(now, before) == ["made-up: 'money / currency' is no longer checked"]
    assert line_set.worse(now, now) == []
    # A gap already known is not a failure of the suite; one that is new is.
    known = {"made-up": [{**now["made-up"][0], "how charged / price": "wrong"}]}
    assert line_set.worse(known, known) == []
    assert line_set.worse(known, now) == ["made-up: 'how charged / price' is wrong (was right)"]
    assert line_set.better(now, known) == ["made-up step 0 how charged / price: right (was wrong)"]


def test_reading_a_case_keeps_each_readers_raw_answer():
    raws = line_set.read(CASE, lambda system, user: REACH, lambda system, user: NUMBERS)
    assert raws == {"reach": REACH, "quantity": NUMBERS}
    assert line_set.read(CASE, lambda s, u: None, lambda s, u: None) == {"reach": None, "quantity": None}
