"""The frozen founder-answer set: the reader's kept answers still give the figures a careful
person reads from the founder's words, and none reaches the run wrong and unasked."""
from __future__ import annotations

import copy
from pathlib import Path

import pytest

from packs.market_research_next import quantity_set as qs

HOME = Path(__file__).parent / "tests" / "treadle" / "quantities"
SET = qs.load(HOME / "answer_set.json")
KEPT = qs.load(HOME / "readings.json")["readings"]
BASELINE = qs.load(HOME / "baseline.json")
CASES = {case["id"]: case for case in SET["cases"]}


def _scored(case_id: str, raws=None) -> list[dict]:
    return qs.run(CASES[case_id], qs.Recorded(copy.deepcopy(KEPT[case_id] if raws is None else raws)))


# --- the set itself
def test_every_case_has_a_kept_reading_and_a_baseline_for_each_step_and_figure():
    for case in SET["cases"]:
        steps = [case["expected"], *(s["expected"] for s in case["steps"])]
        assert len(KEPT[case["id"]]) == len(steps) == len(BASELINE[case["id"]]), case["id"]
        assert all(raw and isinstance(raw.get("quantities"), list) for raw in KEPT[case["id"]]), case["id"]
        for expected, kept in zip(steps, BASELINE[case["id"]]):
            assert set(expected) == set(kept) and set(expected) <= set(qs.FIGURES), case["id"]


def test_the_set_is_not_the_briefs_the_product_was_tuned_on():
    from test_treadle_no_eval_leak import EVAL_WORDS
    for case in SET["cases"]:
        said = " ".join([case["description"], *case["answers"].values()]).lower()
        assert not [w for w in EVAL_WORDS if w in said], case["id"]


# --- the measure
@pytest.mark.parametrize("case_id", sorted(CASES))
def test_the_kept_reading_gives_no_figure_worse_than_its_baseline(case_id):
    now = qs.table({case_id: _scored(case_id)})
    assert qs.worse(now, BASELINE) == []
    # A figure that got better means the baseline is out of date:
    # .venv/bin/python scripts/treadle_quantity_set.py --update
    assert qs.better(now, BASELINE) == []


def test_no_figure_in_the_whole_set_reaches_the_run_wrong_and_unasked():
    count = qs.totals(qs.table({case_id: _scored(case_id) for case_id in CASES}))
    assert count["wrong"] == 0 and count["missing"] == 0
    assert count["right"] >= 70          # of 71; the other is asked about on the review page


def test_other_readings_of_the_same_words_hold_the_figure_each_is_there_for():
    held = qs.variants(SET["cases"], qs.load(HOME / "variants.json")["variants"])
    assert len(held) >= 7 and [(v["case"], v["unmet"]) for v in held if v["unmet"]] == []


def test_the_set_notices_the_regressions_it_was_written_against(monkeypatch):
    # Each is a fault the 2026-12-06 review found, put back for the length of one scoring.
    from packs.market_research_next import quantity

    def broken() -> list[str]:
        now = qs.table({case_id: _scored(case_id) for case_id in CASES})
        held = qs.variants(SET["cases"], qs.load(HOME / "variants.json")["variants"])
        return qs.worse(now, BASELINE) + [u for v in held for u in v["unmet"]]

    assert broken() == []
    for name, value in (("_sums", lambda *a, **k: False),                      # a total added to the lines it sums
                        ("_find", lambda quote, text: None)):             # no quote found, so nothing typed is kept
        with monkeypatch.context() as patch:
            patch.setattr(quantity, name, value)
            assert broken(), name
    with monkeypatch.context() as patch:                                  # a yearly cost read as a monthly one
        patch.setattr(quantity.Quantity, "monthly", lambda self: self.amount)
        assert broken()
    with monkeypatch.context() as patch:                                  # corrections ignored
        patch.setattr(quantity, "_settle", lambda items: ([q for q in items if not quantity._is_correction(q)], {}))
        assert broken()


# --- the scorer catches what it is for
def test_a_reading_with_a_figure_missing_is_scored_as_asked_or_missing_never_right():
    raws = copy.deepcopy(KEPT["window-round"])
    raws[0]["quantities"] = [q for q in raws[0]["quantities"] if q.get("kind") != "capacity"]
    verdicts = _scored("window-round", raws)[0]["verdicts"]
    assert verdicts["price"] == "right" and verdicts["capacity"] in ("right", "asked", "missing")
    assert qs.judged("capacity", 2160, None, False) == "missing" and qs.judged("capacity", 2160, None, True) == "asked"


def test_a_reading_that_mislabels_a_period_is_put_right_by_the_founders_words():
    # The reader calls the yearly insurance monthly; the words say a year, and they stand.
    raws = copy.deepcopy(KEPT["pie-stall"])
    for q in raws[0]["quantities"]:
        if q.get("kind") == "fixed_cost" and q.get("period") == "year":
            q["period"] = "month"
    assert _scored("pie-stall", raws)[0]["verdicts"]["fixed_costs"] == "right"


def test_a_wrong_figure_with_no_question_is_the_verdict_that_fails_the_set():
    assert qs.judged("fixed_costs", 1250, 2550.0, False) == "wrong"
    assert qs.judged("fixed_costs", 1250, 2550.0, True) == "asked"
    assert qs.judged("unit_cost", None, 3.3, False) == "wrong" and qs.judged("unit_cost", None, None, False) == "right"
    assert qs.judged("price", {"amount": 30, "unit": "guest night", "sign": "£"}, (30.0, "night-guest", "£"), False) == "right"
    assert qs.judged("price", {"amount": 30, "unit": "guest night", "sign": "£"}, (30.0, "guest", "£"), False) == "wrong"
    assert qs.judged("goal", {"yearly": 18000, "basis": "take_home"}, (18000, "revenue"), False) == "wrong"
    now = {"a": [{"price": "wrong", "goal": "asked"}]}
    assert qs.worse(now, {"a": [{"price": "wrong", "goal": "right"}]}) == ["a step 0 price: wrong (was wrong)",
                                                                           "a step 0 goal: asked (was right)"]
    assert qs.better({"a": [{"goal": "right"}]}, {"a": [{"goal": "asked"}]}) == ["a step 0 goal: right (was asked)"]


def test_a_reader_that_cannot_be_reached_is_reported_as_that():
    steps = qs.run(CASES["pie-stall"], lambda system, user: None)
    assert steps[0]["available"] is False and steps[0]["raw"] is None


def test_the_scorecard_prints_one_line_a_step_and_the_totals():
    text = qs.printed({"pie-stall": _scored("pie-stall")})
    assert text.splitlines()[0].startswith("pie-stall") and "price right (4.5 pie)" in text
    assert text.splitlines()[-1].startswith("right 5")
