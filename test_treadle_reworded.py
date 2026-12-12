"""The same business, said another way, gives the same figures
(packs/market_research_next/reworded.py), and the holes that rule found on 2026-12-09."""
import json
import logging
from pathlib import Path

import pytest

from packs.market_research_next import day_names, line_set, quantity_reader, reworded, said_amount
from packs.market_research_next.quantity import accepted

HOME = Path(__file__).parent / "tests" / "treadle" / "lines"


@pytest.fixture(scope="module")
def result():
    logging.disable(logging.CRITICAL)
    try:
        return reworded.run(line_set.load(HOME / "cases.json")["cases"], line_set.load(HOME / "answers.json")["answers"])
    finally:
        logging.disable(logging.NOTSET)


def test_no_rewording_changes_a_figure_or_leaves_one_with_no_question(result):
    assert result["made"] >= 250 and result["unread"] == []           # every business has a recording to reword
    serious = [h for h in result["holes"] if h["kind"] in reworded.SERIOUS]
    assert serious == [], reworded.printed({"made": result["made"], "holes": serious})


def test_a_figure_that_does_change_is_caught():
    # The control: the same rule, on a rewording that is not one. "£4" to "£5" is another price.
    case = {**CASE, "expect": []}
    raws = {"reach": {"ways": []}, **RAWS}
    before = reworded.held(case, raws)
    other, other_raws = reworded.apply(case, raws, lambda t: t.replace("£4", "£5"))
    other_raws["quantity"]["quantities"][0]["amount"] = 5
    after = reworded.held(other, other_raws)
    assert before["price"][0] == 4 and after["price"][0] == 5
    assert reworded._kind({"price": (before["price"], after["price"])}, after) == "figure"
    # A pound in a thousand is a change, and a figure lost with its question asked is "asks more".
    assert not reworded._alike(1000, 1001) and reworded._alike(0.1 + 0.2, 0.3)
    assert reworded._kind({"price": ((4, "pie", "£"), None), "asked": ([], ["price"])}, {"price": None, "asked": ["price"]}) == "asks more"
    assert reworded._kind({"asked": (["price"], [])}, {"price": None, "asked": []}) == "unasked"
    assert reworded._kind({"asked": (["goal"], [])}, {"goal": (1, "revenue"), "asked": []}) == "asks less"
    # A rewording that breaks the engine is recorded, not raised.
    assert "raised" in reworded.held({"answers": None, "description": None}, {})


def test_a_rewording_does_not_change_what_is_meant():
    r = reworded.REWORDINGS
    assert r["code before"]("A$5 or US$5, and $9") == "A$5 or US$5, and $9"          # whose dollar is not ours to say
    assert r["money in words"]("€0.14 a word") == "€0.14 a word"
    assert r["per month"]("a year ago I paid £5 a month") == "a year ago I paid £5 per month"
    assert r["monthly"]("a day off, 20 a day") == "a day off, 20 daily"
    assert r["days in Spanish"]("Saturdays are busy; open Saturday") == "Saturdays are busy; open Sábado"
    assert "capitals" not in r and "about" not in r


def test_a_rewording_changes_which_questions_are_asked_only_where_the_baseline_holds_it(result):
    kept = json.loads((HOME / "reworded.json").read_text(encoding="utf-8"))["questions"]
    assert reworded.beyond(result, kept) == []


@pytest.mark.parametrize("n, words", [(7, "seven"), (40, "forty"), (99, "ninety-nine"), (250, "two hundred and fifty"),
                                      (1500, "one thousand five hundred"), (2025, "two thousand and twenty-five"),
                                      (180000, "one hundred and eighty thousand"), (1200000, "one million two hundred thousand")])
def test_a_number_spelled_out_is_read_back_as_itself(n, words):
    assert reworded.spelled(n) == words and said_amount.numbers_in(words) == {float(n)}


CASE = {"id": "made-up", "description": "A stall selling pies.",
        "answers": {"business_model": "£4 a pie.", "fixed_costs": "Pitch £1,200 a year, gas £30 a month.",
                    "service_capacity": "90 pies a day, Friday to Sunday."}}
RAWS = {"quantity": {"quantities": [{"kind": "price", "amount": 4, "currency": "GBP", "per": "pie", "said": "£4 a pie"},
                                    {"kind": "fixed_cost", "amount": 1200, "currency": "GBP", "period": "year", "said": "Pitch £1,200 a year"}]}}


def test_a_rewording_is_made_in_the_answers_and_in_every_quote_from_them():
    case, raws = reworded.apply(CASE, RAWS, reworded.REWORDINGS["pounds after"])
    assert case["answers"]["business_model"] == "4 pounds a pie." and case["answers"]["fixed_costs"].startswith("Pitch 1,200 pounds a year")
    assert [q["said"] for q in raws["quantity"]["quantities"]] == ["4 pounds a pie", "Pitch 1,200 pounds a year"]
    assert RAWS["quantity"]["quantities"][0]["said"] == "£4 a pie"                       # the kept answers are not touched
    case, _ = reworded.apply(CASE, RAWS, reworded.REWORDINGS["days in Spanish"])
    assert case["answers"]["service_capacity"] == "90 pies a day, Viernes to Domingo."
    assert reworded.apply(CASE, RAWS, reworded.REWORDINGS["thousands as k"]) is None     # nothing here to reword
    case, _ = reworded.apply(CASE, RAWS, reworded.REWORDINGS["money in words"])
    assert case["answers"]["fixed_costs"] == "Pitch one thousand two hundred pounds a year, gas thirty pounds a month."


# --- the holes the set found, each from its cause
@pytest.mark.parametrize("text", [
    "from about GBP 400 for a porch to GBP 7,000 for a barn", "from about £ 400 for a porch to £ 7,000 for a barn",
    "from about 400 pounds for a porch to 7,000 pounds for a barn", "from about roughly £400 for a porch to £7,000 for a barn",
    "400 pounds to 7,000 pounds", "£400 - £7,000", "USD 400 to USD 7,000", "from about gbp 400 for a porch to gbp 7,000 for a barn",
    "400 to 7,000 pounds", "£400 to 7,000 a job",
])
def test_a_range_is_a_range_however_its_money_is_marked(text):
    assert [(a, b) for a, b, _, _ in said_amount.ranges(text, "GBP")] == [(400, 7000)]


@pytest.mark.parametrize("text", [
    "I pay 12 pounds to 14 staff", "Fee 30 pounds to 5 clients", "I pay 5 pounds to 8 staff",     # an amount, to a number of people
    "5 to try 8", "200 dollars all to 300",                # a word that is also some currency's code is a word
    "from about try 400 for a porch to try 7,000 for a barn",
])
def test_a_mark_of_money_counts_only_where_it_is_one(text):
    assert said_amount.ranges(text, "GBP") == []


def test_a_range_marked_with_a_code_is_refused_as_a_price():
    words = {"business_model": "They run from about GBP 400 for a porch to GBP 7,000 for a barn."}
    kept, _, refused = accepted([
        {"kind": "price", "amount": 400, "currency": "GBP", "per": "porch", "said": "GBP 400 for a porch"},
        {"kind": "price", "amount": 7000, "currency": "GBP", "per": "barn", "said": "GBP 7,000 for a barn"}], words)
    assert not kept and len(refused) == 2 and all("range" in r for r in refused)


def test_a_count_of_homes_is_a_count():
    said = "120 homes paying by the end of next year"
    kept, _, _ = accepted([{"kind": "goal_count", "amount": 120, "of": "home", "said": said}], {"success_target": said})
    assert [(q.amount, q.of) for q in kept] == [(120, "home")]


@pytest.mark.parametrize("said, amount, of", [
    ("I want to take home 1,800 pounds a month", 1800, "pound"), ("900 dollars a week", 900, "dollar"),
    ("40 euros", 40, "euro")])
def test_money_is_never_the_thing_a_count_is_of(said, amount, of):
    kept, _, _ = accepted([{"kind": "goal_count", "amount": amount, "of": of, "said": said}], {"success_target": said})
    assert kept == []


@pytest.mark.parametrize("text, weeks", [
    ("38 weeks a year", 38), ("38 weeks every year", 38), ("38 weeks per year", 38), ("38 weeks of the year", 38),
    ("38 weeks in the year", 38), ("38 weeks yearly", 38), ("38 weeks/year", 38), ("48 working weeks each year", 48)])
def test_weeks_of_the_year_are_read_however_the_year_is_said(text, weeks):
    assert int(day_names._WEEKS_A_YEAR.search(text).group(1)) == weeks


def test_weeks_that_are_not_weeks_of_the_year():
    for text in ("3 weeks ago", "every 2 weeks", "38 weeks pregnant", "a year of 6 weeks' notice"):
        assert day_names._WEEKS_A_YEAR.search(text) is None, text


def test_weeks_not_worked_are_not_the_weeks_worked():
    # "closed 4 weeks of the year" read as four weeks' work cut a year to a thirteenth (review, 2026-12-09).
    for text in ("closed 4 weeks of the year", "2 weeks every year we shut", "6 weeks a year off", "holiday 5 weeks per year",
                 "59 weeks a year", "0 weeks a year"):
        assert day_names.weeks_a_year_said(text) is None, text
    assert day_names.weeks_a_year_said("open 48 weeks a year, closed 4 weeks") == 48
    assert day_names.weeks_a_year_said("8 clubs a week, in term time only, which is 38 weeks every year") == 38
    rate = {"kind": "capacity", "amount": 30, "of": "cut", "period": "week", "said": "30 cuts a week"}
    kept, _, _ = accepted([rate], "30 cuts a week. Closed 4 weeks of the year.")
    assert kept[0].weeks_a_year is None and kept[0].yearly() == 30 * 52


def test_an_answer_wholly_in_words_is_still_asked_about():
    assert quantity_reader._has_number("From about three hundred and fifty pounds for a flat")
    assert quantity_reader._has_number("£4 a pie") and quantity_reader._has_number("twelve a head")
    assert quantity_reader._has_number("one pound fifty a pint") and quantity_reader._has_number("ten percent of each sale")
    assert not quantity_reader._has_number("No one pays yet") and not quantity_reader._has_number("It depends on the job")


# --- a reading says which model made it
def test_a_reading_keeps_the_model_that_served_it(monkeypatch):
    from packs.market_research_next import reach_reader
    from treadle import llm

    def call(system, user, max_tokens, model, json_mode=True, **_):
        llm._note_served("flash-made-up-2", model)
        return '{"quantities": [], "ways": []}', 1, 1

    monkeypatch.setattr(llm, "_call_gemini", call)
    monkeypatch.setattr(llm, "backend_configured", lambda name: True)
    numbers = quantity_reader.read({"business_model": "£4 a pie."}, "A stall.", [])
    where = reach_reader.read({"business_model": "£4 a pie."}, "A stall.")
    assert numbers.read_by == where.read_by == "flash-made-up-2"
    assert numbers.as_dict()["read_by"] == "flash-made-up-2" and where.as_dict()["read_by"] == "flash-made-up-2"
    assert quantity_reader.served_by() == ""                                     # read once
    # A reader stood in for says nothing of a model, and a reading left over is not taken for it.
    stood_in = quantity_reader.read({"business_model": "£4 a pie."}, "A stall.", [], model=lambda s, u: {"quantities": []})
    assert stood_in.read_by == "" and "read_by" not in stood_in.as_dict()
    read = line_set.read({"answers": {"business_model": "£4 a pie."}, "description": "A stall."},
                         reach_reader.gemini_model, quantity_reader.gemini_model)
    assert read["read_by"] == {"reach": "flash-made-up-2", "quantity": "flash-made-up-2"}


def test_a_reader_asked_outside_a_report_run_still_has_a_time_limit():
    # The survey asks its readers outside a run; with no limit a hung call never came back.
    from treadle import llm

    assert not llm.bounded_execution_active()
    assert llm._gemini_http_options() == {"http_options": {"timeout": 120_000}}


def test_a_throttled_reader_asks_the_same_model_again_before_another(monkeypatch):
    from unittest.mock import Mock
    from treadle import llm

    asked, slept = [], []

    throttled = [2]

    def answer(model, **_):
        asked.append(model)
        if len(asked) <= throttled[0]:
            raise RuntimeError("429 RESOURCE_EXHAUSTED")
        return Mock(text="{}", usage_metadata=None, model_version=model)

    client = Mock()
    client.models.generate_content.side_effect = answer
    monkeypatch.setattr(llm, "_gemini_client", lambda: client)
    monkeypatch.setattr(llm, "_gemini_rate_gate", lambda m: None)
    monkeypatch.setattr(llm.time, "sleep", slept.append)
    llm._call_gemini("s", "u", 10, "gemini-3.5-flash", same_model_waits=(5.0, 15.0))
    assert asked == ["gemini-3.5-flash"] * 3 and slept == [5.0, 15.0]
    # With its waits used up, and for every other caller, the next model is asked as before.
    asked.clear(), slept.clear()
    throttled[0] = 1
    llm._call_gemini("s", "u", 10, "gemini-3.5-flash")
    assert asked[0] == "gemini-3.5-flash" and asked[1] != "gemini-3.5-flash" and slept == []
    assert quantity_reader.SAME_MODEL_WAITS and sum(quantity_reader.SAME_MODEL_WAITS) <= 60
