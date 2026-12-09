"""The frozen rival sets: the writer's kept answers still give each made-up rival the label a
careful person gives it, with its quote found in what was read, and the judge's kept answers
still put each made-up map place in or out of its trade. No model is asked."""
from __future__ import annotations

import copy
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

from packs.market_research_next import research
from packs.market_research_next import rival_set as rs
from packs.market_research_next.analysis import competitor_count, rivals

ROOT = Path(__file__).parent
HOME = ROOT / "tests" / "treadle" / "rivals"
CASES = {case["id"]: case for case in rs.load(HOME / "cases.json")["cases"]}
TRADES = {trade["id"]: trade for trade in rs.load(HOME / "places.json")["trades"]}
KEPT = rs.load(HOME / "answers.json")["answers"]
JUDGED = rs.load(HOME / "judgements.json")["answers"]
BASELINE = rs.load(HOME / "baseline.json")
VARIANTS = rs.load(HOME / "variants.json")["variants"]


@pytest.fixture(autouse=True)
def no_model_is_asked(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("the frozen set asked a model: the suite replays kept answers only")

    import treadle.llm
    monkeypatch.setattr(treadle.llm, "_call_gemini", refuse)
    monkeypatch.setattr(treadle.llm, "call_json", refuse)


def _writer(case_id: str) -> list[dict]:
    """The kept answers of one case, graded by today's code."""
    return rs.score([CASES[case_id]], lambda case, n: rs.Recorded(copy.deepcopy(KEPT[case][n])))[case_id]


def _judge(trade_id: str) -> list[dict]:
    """The kept answers about one trade's places, read by today's code."""
    return rs.judged([TRADES[trade_id]], lambda trade, n: rs.Recorded([copy.deepcopy(JUDGED[trade][n])]))[trade_id]


def _entry(name: str, quote: str, url: str | None, **answers) -> dict:
    return {"name": name, "url": url, "channel": "in_person", "need": "same", "offer": "same", "buyers": "same",
            "why": "It sells the same thing to the same people.", "quote": quote, "quote_url": url, **answers}


def _answer(*entries: dict) -> dict:
    return {"narrative": "", "findings": [], "metrics": {"competitors": list(entries)}}


HALDEN = ("Halden Refills", "We sell washing-up liquid, laundry liquid and hand soap by weight.",
          "https://haldenrefills.example/")


# --- the sets themselves
def test_every_case_has_kept_answers_and_a_baseline_for_each_pass_and_each_expected_rival():
    assert len(CASES) >= 4
    for case in CASES.values():
        assert len(KEPT[case["id"]]) == rs.PASSES == len(BASELINE["rivals"][case["id"]]), case["id"]
        for answers, held in zip(KEPT[case["id"]], BASELINE["rivals"][case["id"]]):
            assert answers and all(isinstance(a["metrics"]["competitors"], list) for a in answers), case["id"]
            assert set(held["labels"]) == set(case["expect"]), case["id"]
            assert all(isinstance(held[k], int) for k in ("listed", "quotes", "found")), case["id"]
        assert rs.NOW in case["expect"] and set(case["expect"].values()) <= set(rivals.LABELS), case["id"]
        assert case["pages"] and all(set(page) == {"url", "text"} for page in case["pages"]), case["id"]


def test_every_trade_has_a_kept_judgement_and_a_baseline_for_each_pass_and_each_place():
    assert len(TRADES) >= 4 and sum(len(t["places"]) for t in TRADES.values()) >= 28
    for trade in TRADES.values():
        names = [place["name"] for place in trade["places"]]
        assert len(set(names)) == len(names), trade["id"]
        assert len(JUDGED[trade["id"]]) == rs.PASSES == len(BASELINE["places"][trade["id"]]), trade["id"]
        assert all(isinstance(raw["places"], list) for raw in JUDGED[trade["id"]]), trade["id"]
        assert all(set(held) == set(names) for held in BASELINE["places"][trade["id"]]), trade["id"]
        for place in trade["places"]:
            # The judge will be shown the type words and the website: each place keeps both.
            assert set(rs.PLACE_FIELDS) | {"expect"} <= set(place), place["name"]
            assert isinstance(place["types"], list) and all(isinstance(t, str) for t in place["types"])
            assert place["category"] is None or isinstance(place["category"], str)
            assert place["website"] is None or re.fullmatch(r"https://[a-z]+\.example/\S*", place["website"])
            assert place["expect"] in (competitor_count.SAME, competitor_count.SIMILAR, competitor_count.DIFFERENT)


def test_the_places_hold_the_hard_shapes_the_map_gives():
    places = [place for trade in TRADES.values() for place in trade["places"]]
    kinds = {place["category"] for place in places}
    assert {"corporate_office", "gift_shop", "dog_park", None} <= kinds
    assert any(p["category"] is None and p["expect"] == "different" for p in places)
    assert any(p["category"] is None and p["website"] is None and p["expect"] == "same" for p in places)
    assert sum(p["expect"] == "similar" for p in places) >= 4


def test_every_address_in_the_kept_files_is_a_made_up_one():
    for path in sorted(HOME.glob("*.json")):
        text = path.read_text(encoding="utf-8")
        real = [url for url in re.findall(r"https?://[^\s\"'<>)\]]+", text)
                if not re.match(r"https://[a-z0-9-]+\.example(?:/|$)", url)]
        assert real == [], f"{path.name} holds an address that is not an .example one"
        assert not re.search(r"[\w.+-]+@[\w-]+\.\w+", text), f"{path.name} holds an email address"


def test_the_places_are_not_the_trades_the_product_was_tuned_on():
    # The places were written for this set. The writer's four cases were made the day
    # before it was frozen, and two of them are in trades the eval briefs are in too.
    from test_treadle_no_eval_leak import EVAL_WORDS
    said = json.dumps([[t["trade"], t["places"]] for t in TRADES.values()]).lower()
    assert not [word for word in EVAL_WORDS if word in said]


# --- the measure
@pytest.mark.parametrize("case_id", sorted(CASES))
def test_the_kept_answers_give_no_rival_a_worse_label_and_find_no_fewer_quotes(case_id):
    now = rs.table({case_id: _writer(case_id)})
    assert rs.worse(now, BASELINE["rivals"]) == []
    # A result that got better means the baseline is out of date:
    # .venv/bin/python scripts/treadle_rival_set.py --update
    assert rs.better(now, BASELINE["rivals"]) == []
    assert [(p["listed"], p["quotes"]) for p in now[case_id]] == \
        [(p["listed"], p["quotes"]) for p in BASELINE["rivals"][case_id]]


@pytest.mark.parametrize("trade_id", sorted(TRADES))
def test_the_kept_judgements_put_no_place_on_the_worse_side(trade_id):
    passes = _judge(trade_id)
    assert all(one["available"] for one in passes)
    now = rs.place_table({trade_id: passes})
    assert rs.places_worse(now, BASELINE["places"]) == []
    assert rs.places_better(now, BASELINE["places"]) == []


def test_other_answers_about_the_same_pages_get_the_label_each_is_there_for():
    held = rs.variants(list(CASES.values()), VARIANTS)
    assert len(held) >= 9 and [(v["case"], v["unmet"]) for v in held if v["unmet"]] == []


def test_the_set_notices_the_faults_it_is_there_for(monkeypatch):
    def broken() -> list[str]:
        now = rs.table({case_id: _writer(case_id) for case_id in CASES})
        held = rs.variants(list(CASES.values()), VARIANTS)
        return rs.worse(now, BASELINE["rivals"]) + [u for v in held for u in v["unmet"]]

    assert broken() == []
    for module, name, value in (
            (rivals, "_found", lambda *a, **k: (None, None)),      # no quote is found anywhere
            (rivals, "label", lambda *a, **k: rivals.DIRECT),      # every rival is a direct one
            (rivals, "access", lambda *a, **k: rivals.SAME),       # how a rival is reached is not measured
            (rivals, "_on_the_map", lambda context: ([], "km")),   # the map's count is not read
            (rivals, "_parts", lambda quote: [quote]),             # a quote with words left out is not found
            (rivals, "_says_nothing", lambda quote, name: False),  # a name alone passes for a quote
            (research, "_all_text", lambda material: [])):         # search results are not read for quotes
        with monkeypatch.context() as patch:
            patch.setattr(module, name, value)
            assert broken(), name


# --- the writer's scorer catches what it is for
def test_a_quote_written_nowhere_is_asked_about_once_and_then_left_ungraded():
    case = {**CASES["refill-shop"], "expect": {"Halden Refills": "direct"}}
    reworded = _answer(_entry(HALDEN[0], "Halden sells every cleaning liquid by the gram.", HALDEN[2]))
    one = rs.run(case, rs.Recorded([reworded]))
    assert (one["calls"], one["quotes"], one["found"]) == (2, 1, 0)
    assert one["labels"] == {"Halden Refills": "ungraded"} and one["got"] == {"Halden Refills": "ungraded"}
    held = {"refill-shop": [{"listed": 1, "quotes": 1, "found": 1, "labels": {"Halden Refills": "right"}}]}
    assert rs.worse(rs.table({"refill-shop": [one]}), held) == [
        "refill-shop pass 1: 0 quotes found (was 1)", "refill-shop pass 1 Halden Refills: ungraded (was right)"]


def test_the_second_answer_stands_when_the_first_was_asked_about():
    case = {**CASES["refill-shop"], "expect": {"Halden Refills": "direct"}}
    asked = []

    def writer(system: str, user: str) -> dict:
        asked.append((system, json.loads(user)))
        return _answer(_entry(HALDEN[0], "Halden sells by the gram." if len(asked) == 1 else HALDEN[1], HALDEN[2]))

    one = rs.run(case, writer)
    assert one["calls"] == 2 and one["found"] == 1 and one["labels"] == {"Halden Refills": "right"}
    assert len(one["raws"]) == 2 and asked[0][0] == research._SYSTEM
    assert asked[1][0] == research._SYSTEM + research._REASK
    assert "Halden Refills" in asked[1][1]["previous_answer_rejected"]
    assert asked[0][1]["metrics_contract"] == research.METRICS_CONTRACTS["competitive_landscape"]


def test_a_rival_left_out_is_missed_and_a_seller_that_is_no_rival_may_be_left_out():
    case = {**CASES["refill-shop"], "expect": {"Halden Refills": "direct", "Posted Refills Co": "close",
                                               "Tidy Bottle Supplies": "not_a_competitor", rs.NOW: "status_quo"}}
    one = rs.run(case, rs.Recorded([_answer(_entry(*HALDEN, buyers="some"))]))
    assert one["labels"] == {"Halden Refills": "wrong", "Posted Refills Co": "missed",
                             "Tidy Bottle Supplies": "right", rs.NOW: "missed"}
    assert one["got"]["Halden Refills"] == "close" and one["got"]["Posted Refills Co"] is None
    assert rs.label_verdict("direct", {"label": "direct"}) == "right"
    assert rs.label_verdict("direct", {"label": "ungraded"}) == "ungraded"
    assert rs.label_verdict("not_a_competitor", {"label": "close"}) == "wrong"


def test_a_better_and_a_worse_result_are_told_from_the_baseline():
    held = {"a": [{"listed": 2, "quotes": 2, "found": 1, "labels": {"x": "missed", "y": "right"}}]}
    now = {"a": [{"listed": 2, "quotes": 2, "found": 2, "labels": {"x": "right", "y": "wrong", "new": "wrong"}}]}
    assert rs.worse(now, held) == ["a pass 1 y: wrong (was right)"]
    assert rs.better(now, held) == ["a pass 1: 2 quotes found (was 1)", "a pass 1 x: right (was missed)"]
    assert rs.worse(now, {}) == [] and rs.better(now, {}) == []
    assert rs.totals(now) == {"right": 1, "ungraded": 0, "missed": 0, "wrong": 2, "listed": 2, "quotes": 2, "found": 2}


def test_a_writer_that_cannot_be_reached_is_reported_as_that():
    one = rs.run(CASES["planner-online"], lambda system, user: None)
    assert one["available"] is False and one["raws"] == [] and one["listed"] == 0
    assert one["labels"][rs.NOW] == "missed"


def test_two_passes_that_label_a_rival_differently_are_counted():
    case = {**CASES["refill-shop"], "expect": {"Halden Refills": "direct"}}
    passes = [rs.run(case, rs.Recorded([_answer(_entry(*HALDEN, buyers=buyers))])) for buyers in ("same", "some")]
    assert rs.agreement({"refill-shop": passes}) == {"agree": 0, "differ": 1}
    assert rs.agreement({"refill-shop": [passes[0], passes[0]]}) == {"agree": 1, "differ": 0}
    text = rs.printed({"refill-shop": passes})
    assert text.splitlines()[0] == "refill-shop pass 1: 1 listed, 1 quotes given, 1 found, 1 call"
    assert "WRONG    Halden Refills: labelled close" in text
    assert text.splitlines()[-1].startswith("labels: right 1, ungraded 0, missed 0, wrong 1")


# --- the judge's scorer catches what it is for
def test_the_judge_is_shown_each_place_and_never_the_expected_answer():
    trade, seen = TRADES["locksmith"], []

    def judge(system: str, user: str, **kwargs) -> dict:
        seen.append(user)
        return {"places": []}

    one = rs.judge(trade, judge)
    assert one["available"] and len(seen) == 1 and '"expect"' not in seen[0]
    assert all(place["name"] in seen[0] and place["why"] not in seen[0] for place in trade["places"])
    # Nothing set aside: every place is counted, which is right only for the ones in the trade.
    assert {one["verdicts"][p["name"]] for p in trade["places"] if p["expect"] == "different"} == {"wrong"}
    assert {one["verdicts"][p["name"]] for p in trade["places"] if p["expect"] == "similar"} == {"near"}
    assert {one["verdicts"][p["name"]] for p in trade["places"] if p["expect"] == "same"} == {"right"}


def test_an_answer_given_to_the_wrong_place_is_scored_as_worse():
    trade = TRADES["pet-grooming"]
    right = {"places": [{"n": n, "offer": place["expect"], "why": "what it is"}
                        for n, place in enumerate(trade["places"], start=1) if place["expect"] != "same"]}
    held = rs.place_table({trade["id"]: [rs.judge(trade, rs.Recorded([right]))]})
    assert set(held[trade["id"]][0].values()) == {"right"}
    shifted = {"places": [{**item, "n": item["n"] - 1} for item in right["places"]]}
    now = rs.place_table({trade["id"]: [rs.judge(trade, rs.Recorded([shifted]))]})
    assert rs.places_worse(now, held) and rs.places_better(now, held) == []
    assert rs.places_better(held, now) and rs.place_totals(held) == {"right": len(trade["places"]), "near": 0, "wrong": 0}
    assert rs.place_verdict("same", "similar") == "near" and rs.place_verdict("similar", "same") == "near"
    assert rs.place_verdict("different", "similar") == "wrong" and rs.place_verdict("same", "different") == "wrong"


def test_a_judge_that_cannot_be_reached_is_reported_as_that():
    trade = TRADES["music-lessons"]
    one = rs.judge(trade, lambda system, user, **kwargs: None)
    assert one["available"] is False and one["raw"] is None and one["verdicts"] == {}
    text = rs.printed_places([trade], {trade["id"]: [one, one]})
    assert text.splitlines()[0] == "music-lessons pass 1: the judge gave no answer"
    assert rs.place_agreement({trade["id"]: [one, one]}) == {"agree": 0, "differ": 0}


def test_the_judges_scorecard_names_each_place_it_got_wrong():
    trade = TRADES["computer-repair"]
    passes = [rs.judge(trade, rs.Recorded([{"places": []}])), _judge("computer-repair")[0]]
    text = rs.printed_places([trade], {trade["id"]: passes})
    assert "WRONG  Northmere Systems Group Head Office" in text and "said same, expected different" in text
    assert text.splitlines()[-1].startswith("places: right ")


# --- the command
def test_the_command_scores_the_kept_answers_and_asks_no_model(monkeypatch, capsys):
    spec = importlib.util.spec_from_file_location("treadle_rival_set", ROOT / "scripts" / "treadle_rival_set.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    monkeypatch.setattr(sys, "argv", ["treadle_rival_set.py"])
    assert script.main() == 0
    said = capsys.readouterr().out
    assert not re.search(r"WORSE|MOVED|DOES NOT HOLD", said)
    assert len(re.findall(r"(?m)^variant \S+ +holds$", said)) == len(VARIANTS)
    monkeypatch.setattr(sys, "argv", ["treadle_rival_set.py", "--part", "judge", "--case", "locksmith"])
    assert script.main() == 0
    assert capsys.readouterr().out.startswith("locksmith pass 1:")
