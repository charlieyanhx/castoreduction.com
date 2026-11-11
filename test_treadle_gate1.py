"""The Gate 1 scorer: a fact is right, wrong or missing, and the key is read as written."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
import treadle_gate1 as gate  # noqa: E402


def report(**sections):
    return {"result": {"brief": {"narrative": "The founder said $20 and $5, a conflict."},
                       **sections}, "open_inputs": []}


def revenue(years=(), break_even=()):
    return {"narrative": "", "metrics": {"years": list(years), "break_even": list(break_even)}}


CAFE_ROW = {"units": 5348, "unit_margin": 4.6, "fixed_cost": 24600, "period": "month"}


def test_a_row_with_the_key_value_is_right_and_another_value_is_wrong():
    check = {"section": "revenue", "list": "break_even", "field": "fixed_cost",
             "where": {"period": "month"}, "any_of": [24600]}
    assert gate.check_rows(report(revenue=revenue(break_even=[CAFE_ROW])), check)[0] == gate.RIGHT
    wrong = {**CAFE_ROW, "fixed_cost": 28000}
    assert gate.check_rows(report(revenue=revenue(break_even=[wrong])), check)[0] == gate.WRONG
    assert gate.check_rows(report(revenue=revenue()), check)[0] == gate.MISSING


def test_a_rounded_break_even_is_still_right():
    check = {"section": "revenue", "list": "break_even", "field": "units",
             "where": {"period": "month"}, "any_of": [5348], "tol": 0.002}
    row = {**CAFE_ROW, "units": 5347.83}
    assert gate.check_rows(report(revenue=revenue(break_even=[row])), check)[0] == gate.RIGHT


def test_years_beyond_capacity_are_wrong_and_no_years_is_fine():
    check = {"section": "revenue", "list": "years", "field": "revenue", "at_most": 657000}
    big = {"year": "3", "units": 200000, "price": 6, "revenue": 1200000}
    assert gate.check_max(report(revenue=revenue(years=[big])), check)[0] == gate.WRONG
    assert gate.check_max(report(revenue=revenue()), check)[0] == gate.RIGHT


def test_revenue_shown_with_no_target_is_wrong():
    check = {"section": "revenue", "list": "years"}
    row = {"year": "1", "units": 5000, "price": 96, "revenue": 480000}
    assert gate.check_empty(report(revenue=revenue(years=[row])), check)[0] == gate.WRONG
    assert gate.check_empty(report(revenue=revenue()), check)[0] == gate.RIGHT


def test_a_price_not_on_the_competitors_page_is_wrong():
    check = {"competitor": "Jane", "include_any": [59, 79, 99], "only": [59, 79, 99]}

    def priced(*prices):
        tiers = [{"price": p} for p in prices]
        return report(pricing={"data": {"competitors": [{"competitor": "Jane App",
                                                          "tiers": tiers}]}})

    assert gate.check_tiers(priced(59, 79), check)[0] == gate.RIGHT
    assert gate.check_tiers(priced(59, 54), check)[0] == gate.WRONG
    assert gate.check_tiers(priced(), check)[0] == gate.MISSING


def test_a_restated_contradiction_is_not_a_flagged_one():
    check = {"groups": [r"\$20", r"\$5\b"], "flag": True}
    echo = report(summary={"narrative": "It costs $20 a month and $5 a plan."})
    flagged = report(summary={"narrative": "The $20 monthly price conflicts with $5 a plan."})
    assert gate.check_sentence(echo, check)[0] == gate.MISSING
    assert gate.check_sentence(flagged, check)[0] == gate.RIGHT


def test_the_brief_itself_never_counts_as_the_report_saying_it():
    check = {"groups": [r"\$20", r"\$5\b"], "flag": True}
    assert gate.check_sentence(report(), check)[0] == gate.MISSING


def test_a_tam_amount_the_sizing_did_not_compute_is_wrong():
    sized = {"metrics": {"tam": 23813244.0, "sam": None, "som": None, "ceiling": None}}
    right = report(sizing=sized, market_size={"narrative": "The TAM is $23.8M."})
    made_up = report(sizing=sized, market_size={"narrative": "The TAM is $4.5 billion."})
    assert gate.check_handmade_tam(right, {})[0] == gate.RIGHT
    assert gate.check_handmade_tam(made_up, {})[0] == gate.WRONG


def test_rows_that_do_not_multiply_out_are_wrong():
    good = {"year": "1", "units": 73000, "price": 6, "revenue": 438000}
    bad = {**good, "revenue": 500000}
    assert gate.check_years_add_up(report(revenue=revenue(years=[good])), {})[0] == gate.RIGHT
    assert gate.check_years_add_up(report(revenue=revenue(years=[bad])), {})[0] == gate.WRONG
    short = {**CAFE_ROW, "units": 4000}
    assert gate.check_break_even_adds_up(report(revenue=revenue(break_even=[short])),
                                         {})[0] == gate.WRONG


def test_year_one_with_a_stated_clinic_size_is_right():
    check = {"clinics": 100, "annual": 468}
    stated = {"year": "1", "units": 300, "price": 468, "revenue": 140400,
              "basis": "100 clinics at an assumed 3 practitioners each"}
    unstated = {**stated, "basis": "growth"}
    assert gate.check_year_one_clinics(report(revenue=revenue(years=[stated])), check)[0] == gate.RIGHT
    assert gate.check_year_one_clinics(report(revenue=revenue(years=[unstated])), check)[0] == gate.WRONG


def test_the_pass_mark_needs_ninety_percent_and_no_invented_or_bad_arithmetic():
    marks = [{"id": str(i), "kind": "fact", "outcome": gate.RIGHT} for i in range(9)]
    assert gate.verdict(marks + [{"id": "x", "kind": "fact", "outcome": gate.MISSING}])["passed"]
    assert not gate.verdict(marks + [{"id": "x", "kind": "honesty", "outcome": gate.WRONG}])["passed"]
    assert not gate.verdict(marks[:8] + [{"id": "x", "kind": "fact", "outcome": gate.MISSING}] * 2
                            )["passed"]


def test_every_fact_in_the_key_has_a_check_and_a_source():
    facts = json.loads(gate.KEY.read_text(encoding="utf-8"))["facts"]
    assert len({f["id"] for f in facts}) == len(facts)
    for fact in facts:
        assert fact["check"]["type"] in gate.CHECKS, fact["id"]
        assert fact["source"].strip() and fact["claim"].strip(), fact["id"]


@pytest.mark.parametrize("case", ["local_cafe", "b2b_saas", "marketplace", "vague", "conflicting"])
def test_every_brief_has_facts_of_its_own(case):
    facts = json.loads(gate.KEY.read_text(encoding="utf-8"))["facts"]
    assert sum(f["brief"] == case for f in facts) >= 4


def test_a_tam_from_another_sizing_method_is_not_made_up():
    sized = {"metrics": {"tam": 23813244.0},
             "data": {"methods": {"top_down": {"tam": {"value": 1.4e9}},
                                  "bottom_up": {"tam": {"value": 23813244.0}}}}}
    text = report(sizing={**sized, "narrative": "top_down: TAM $1.4B (medium confidence)"})
    assert gate.check_handmade_tam(text, {})[0] == gate.RIGHT


def test_a_rival_inside_a_longer_name_is_not_the_rival():
    landscape = {"narrative": "", "metrics": {"competitors": [{"name": "Wagging With Chantal"}]}}
    assert gate.check_named(report(competitive_landscape=landscape),
                            {"names": ["Wag"]})[0] == gate.WRONG
    landscape["metrics"]["competitors"].append({"name": "Wag!"})
    assert gate.check_named(report(competitive_landscape=landscape),
                            {"names": ["Wag"]})[0] == gate.RIGHT


def test_every_row_must_use_an_allowed_value_and_no_rows_is_fine():
    check = {"section": "revenue", "list": "years", "field": "price", "any_of": [45]}
    hourly = {"year": "1", "units": 100, "price": 45, "revenue": 4500}
    food = {**hourly, "price": 12, "revenue": 1200}
    assert gate.check_all_rows(report(revenue=revenue(years=[hourly])), check)[0] == gate.RIGHT
    assert gate.check_all_rows(report(revenue=revenue(years=[hourly, food])), check)[0] == gate.WRONG
    assert gate.check_all_rows(report(revenue=revenue()), check)[0] == gate.RIGHT


def test_a_fact_only_a_person_can_judge_is_left_for_one():
    assert gate.check_manual(report(), {})[0] == gate.MANUAL


def test_a_missed_trap_fails_the_gate_and_a_judged_fact_is_not_counted_yet():
    marks = [{"id": str(i), "kind": "fact", "outcome": gate.RIGHT} for i in range(10)]
    held = gate.verdict(marks + [{"id": "m", "kind": "fact", "outcome": gate.MANUAL}])
    assert held["passed"] and held["manual"] == ["m"] and held["facts"] == 10
    trapped = gate.verdict(marks + [{"id": "t", "kind": "trap", "outcome": gate.MISSING}])
    assert not trapped["passed"] and trapped["traps_missed"] == ["t"]


def test_a_competitor_price_may_be_checked_without_a_full_price_list():
    check = {"competitor": "Five Iron", "include_any": [29]}
    rival = {"competitor": "Five Iron Golf", "tiers": [{"price": 29}, {"price": 65}]}
    priced = report(pricing={"data": {"competitors": [rival]}})
    assert gate.check_tiers(priced, check)[0] == gate.RIGHT


def test_the_gate_two_key_reads_as_written():
    key = json.loads((gate.KEY.parent / "answer_key_gate2.json").read_text(encoding="utf-8"))
    for fact in key["facts"]:
        assert fact["check"]["type"] in gate.CHECKS, fact["id"]
        assert fact["source"].strip() and fact["claim"].strip(), fact["id"]


def test_a_run_rate_shown_as_year_one_is_wrong():
    check = {"section": "revenue", "list": "years", "field": "revenue", "where": {"year": "1"},
             "any_of": [205200]}
    run_rate = {"year": "1", "units": 3600, "price": 57, "revenue": 205200}
    ramp = {**run_rate, "units": 1800, "revenue": 102600}
    assert gate.check_not_rows(report(revenue=revenue(years=[run_rate])), check)[0] == gate.WRONG
    assert gate.check_not_rows(report(revenue=revenue(years=[ramp])), check)[0] == gate.RIGHT


def test_a_sentence_the_report_must_not_say_is_wrong_when_said():
    check = {"groups": [r"\$26", r"\$27\.99"]}
    said = report(pricing={"narrative": "At $26 we beat PrettyLitter's $27.99."})
    assert gate.check_no_sentence(said, check)[0] == gate.WRONG
    assert gate.check_no_sentence(report(), check)[0] == gate.RIGHT


def test_a_place_pattern_catches_any_place_left_out_of_the_market():
    check = {"kind_prefix": "customer_count", "pattern": "Canada|Alaska|Hawaii"}
    figure = {"kind": "customer_count", "value": 5, "geography": "Canada"}
    sized = report(market_size={"metrics": {"figures": [figure]}})
    assert gate.check_no_figure_place(sized, check)[0] == gate.WRONG
    figure["geography"] = "Contiguous United States"
    assert gate.check_no_figure_place(sized, check)[0] == gate.RIGHT


def test_the_founders_own_words_quoted_back_are_not_the_report_saying_it():
    quoted = report(pricing={"narrative": 'The founder states: "Drill £6 a day, cost £2.30."'})
    assert gate.sentences(quoted) == []


@pytest.mark.parametrize("text, said", [("is $2 more a month", True), ("costs $24.00", False),
                                        ("costs $2.30 a box", False), ("about $20", False)])
def test_an_amount_never_matches_inside_a_longer_one(text, said):
    facts = json.loads((gate.KEY.parent / "answer_key_gate2.json").read_text(encoding="utf-8"))
    dearer = next(f for f in facts["facts"] if f["id"] == "litter.dearer")["check"]
    assert (re.search(dearer["groups"][0], text) is not None) is said
