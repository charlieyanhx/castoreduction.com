"""The frozen sizing set: the market-size writer's kept figures still give the sizing the
figures they gave when they were kept, and the trade's own takings are still told from a
customer's. No model is asked."""
from __future__ import annotations

import copy
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

from packs.market_research_next import reach, research
from packs.market_research_next import size_set as ss
from packs.market_research_next.analysis import service_area, share, sizing

ROOT = Path(__file__).parent
HOME = ROOT / "tests" / "treadle" / "sizing"
CASES = {case["id"]: case for case in ss.load(HOME / "cases.json")["cases"]}
KEPT = ss.load(HOME / "answers.json")["answers"]
BASELINE = ss.load(HOME / "baseline.json")
VARIANTS = ss.load(HOME / "variants.json")["variants"]
TRADE_CHECKS = {"takings filed", "sellers filed", "takings shown", "sellers shown"}


@pytest.fixture(autouse=True)
def no_model_is_asked(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("the frozen set asked a model: the suite replays kept answers only")

    import treadle.llm
    monkeypatch.setattr(treadle.llm, "_call_gemini", refuse)
    monkeypatch.setattr(treadle.llm, "call_json", refuse)


def _scored(case_id: str) -> list[dict]:
    """The kept answers of one case, sized by today's code."""
    return ss.score([CASES[case_id]], lambda case, n: ss.Recorded([copy.deepcopy(KEPT[case][n])]))[case_id]


def _figure(kind: str, value: float, page: int, name: str, unit: str = "GBP per year") -> dict:
    """A figure as a writer files it, from one of the refill shop's two pages."""
    return {"name": name, "kind": kind, "value": value, "unit": unit, "geography": "United Kingdom", "year": 2024,
            "source_url": CASES["refill-shop"]["pages"][page]["url"], "source_tool": None,
            "source_title": "A page that was read", "retrieved_at": None}


TURNOVER = _figure("seller_takings", 182000, 1, "Average turnover of a refill shop")
SHOPS = _figure("seller_count", 1250, 1, "Refill and zero-waste shops in the country", "shops")


def _refill(*figures: dict, **more) -> dict:
    return ss.run(CASES["refill-shop"], ss.Recorded([{"metrics": {"figures": list(figures)}, **more}]))


# --- the set itself
def test_every_case_has_a_kept_answer_and_a_baseline_for_each_pass_check_and_figure():
    assert len(CASES) >= 4
    for case in CASES.values():
        assert len(KEPT[case["id"]]) == ss.PASSES == len(BASELINE[case["id"]]), case["id"]
        for raw, held in zip(KEPT[case["id"]], BASELINE[case["id"]]):
            assert raw["metrics"]["figures"] and all(isinstance(f, dict) for f in raw["metrics"]["figures"]), case["id"]
            assert TRADE_CHECKS <= set(held["checks"]) <= set(ss.CHECKS), case["id"]
            assert ("write-up" in held["checks"]) == ("narrative" in raw), case["id"]
            assert set(held["figures"]) == set(ss.FIGURES), case["id"]
        assert set(case["expect"]) == {"seller_takings", "seller_count", "not_takings"}, case["id"]
        assert case["pages"] and all(set(page) == {"url", "text"} for page in case["pages"]), case["id"]


def test_a_case_counted_by_code_holds_its_customers_and_sellers_over_the_same_areas():
    counted = [case for case in CASES.values() if case["area"]]
    assert len(counted) >= 2
    for case in counted:
        figure = case["area"][0]
        assert figure["trade_area"] is True and figure["over"] == "reach", case["id"]
        assert service_area.same(figure["areas"], case["map"]["areas"]), case["id"]


def test_every_address_in_the_kept_files_is_a_made_up_one():
    for path in sorted(HOME.glob("*.json")):
        text = path.read_text(encoding="utf-8")
        real = [url for url in re.findall(r"https?://[^\s\"'<>)\]]+", text)
                if not re.match(r"https://[a-z0-9-]+\.example(?:/|$)", url)]
        assert real == [], f"{path.name} holds an address that is not an .example one"
        assert not re.search(r"[\w.+-]+@[\w-]+\.\w+", text), f"{path.name} holds an email address"


# --- the measure
@pytest.mark.parametrize("case_id", sorted(CASES))
def test_the_kept_answer_gives_no_worse_check_and_the_same_figures(case_id):
    passes = _scored(case_id)
    assert all(one["available"] for one in passes)
    now = ss.table({case_id: passes})
    assert ss.worse(now, BASELINE) == []
    # A figure that moved is a fault, or a change that is meant; a check that got better
    # means the baseline is out of date. For either that is meant:
    # .venv/bin/python scripts/treadle_size_set.py --update
    assert ss.moved(now, BASELINE) == []
    assert ss.better(now, BASELINE) == []


def test_other_ways_to_file_the_same_figures_give_what_each_is_there_for():
    held = ss.variants(list(CASES.values()), VARIANTS)
    assert len(held) >= 5 and [(v["case"], v["unmet"]) for v in held if v["unmet"]] == []


def test_the_set_notices_the_faults_it_is_there_for(monkeypatch):
    def broken() -> list[str]:
        now = ss.table({case_id: _scored(case_id) for case_id in CASES})
        held = ss.variants(list(CASES.values()), VARIANTS)
        return ss.worse(now, BASELINE) + ss.moved(now, BASELINE) + [u for v in held for u in v["unmet"]]

    assert broken() == []
    for module, name, value in (
            (reach, "sells_to_firms", lambda record: False),       # a customer's takings pass for the trade's
            (sizing, "_TAKINGS", re.compile(r"(?!x)x")),           # one seller's takings are not known as that
            (sizing, "ceiling", lambda figures, customers: None),  # no upper limit is worked out
            (share, "even", lambda found: None),                   # no even split among the sellers
            (service_area, "same", lambda one, other: False),      # customers and sellers never share an area
            (research, "_on_page", lambda value, text: True),      # a number is taken without being on its page
            (research, "_with_area", lambda area, figures: list(figures or []))):   # code's own count is dropped
        with monkeypatch.context() as patch:
            patch.setattr(module, name, value)
            assert broken(), name


# --- the scorer catches what it is for
def test_the_trades_figures_filed_as_the_trades_are_right_and_are_shown():
    one = _refill(TURNOVER, SHOPS)
    assert one["available"] and one["checks"] == dict.fromkeys(sorted(TRADE_CHECKS, key=ss.CHECKS.index), "right")
    assert one["figures"]["trade_takings"] == 182000 and one["figures"]["trade_sellers"] == 1250
    assert one["figures"]["customers"] == 9400 and one["figures"]["sellers"] == 3
    assert one["figures"]["customers_per_seller"] == 2350 and one["figures"]["even_share"] == 0.25
    assert set(one["figures"]) == set(ss.FIGURES) and one["lines"]


def test_another_figure_in_the_place_of_the_trades_takings_is_wrong_and_none_is_missing():
    spend = _figure("seller_takings", 412, 0, "Average household spending on cleaning materials")
    one = _refill(spend, SHOPS)
    assert one["checks"]["takings filed"] == "wrong" and one["checks"]["takings shown"] == "wrong"
    none = _refill(SHOPS)
    assert none["checks"]["takings filed"] == "missing" and none["checks"]["takings shown"] == "missing"
    assert none["checks"]["sellers filed"] == "right" and none["checks"]["sellers shown"] == "right"
    held = {"a": [{"checks": {"takings shown": "right", "sellers shown": "missing"}, "figures": {}}]}
    now = {"a": [{"checks": {"takings shown": "wrong", "sellers shown": "right", "new": "wrong"}, "figures": {}}]}
    assert ss.worse(now, held) == ["a pass 1 takings shown: wrong (was right)"]
    assert ss.better(now, held) == ["a pass 1 sellers shown: right (was missing)"]
    assert ss.worse(now, {}) == [] and ss.totals(now) == {"right": 1, "missing": 0, "wrong": 2}


def test_a_figure_that_is_not_its_baselines_is_reported_as_moved():
    held = {"a": [{"checks": {}, "figures": {"market": 100.0, "sellers": 3, "anchor": "bottom_up", "even_share": None}}]}
    same = {"a": [{"checks": {}, "figures": {"market": 100.00000001, "sellers": 3, "anchor": "bottom_up",
                                             "even_share": None, "not held before": 5}}]}
    assert ss.moved(same, held) == []
    now = {"a": [{"checks": {}, "figures": {"market": 120.0, "sellers": None, "anchor": None, "even_share": 0.25}}]}
    assert ss.moved(now, held) == ["a pass 1 market: 120 (was 100)", "a pass 1 sellers: none (was 3)",
                                   "a pass 1 anchor: none (was bottom_up)", "a pass 1 even_share: 0.25 (was none)"]
    assert ss.moved(now, {}) == []


def test_a_write_up_that_states_a_share_to_win_is_wrong_and_one_not_kept_is_not_scored():
    assert "write-up" not in _refill(TURNOVER, SHOPS)["checks"]
    plain = _refill(TURNOVER, SHOPS, narrative="There are 1,250 shops, and the average one turns over £182,000.")
    assert plain["checks"]["write-up"] == "right"
    share_said = _refill(TURNOVER, SHOPS, narrative="The shop could capture 5% of local households.")
    assert share_said["checks"]["write-up"] == "wrong"
    som = _refill(TURNOVER, SHOPS, narrative="The market is small.", findings=["The obtainable market is modest."])
    assert som["checks"]["write-up"] == "wrong"


def test_a_writer_that_cannot_be_reached_is_reported_as_that():
    one = ss.run(CASES["planner-online"], lambda system, user: None)
    assert one == {"raw": None, "available": False, "checks": {}, "figures": {}, "lines": []}
    assert ss.printed({"planner-online": [one]}).splitlines()[0] == "planner-online pass 1: the writer gave no answer"


def test_the_writer_is_sent_the_real_prompt_and_the_market_size_contract():
    asked = []

    def writer(system: str, user: str) -> dict:
        asked.append((system, json.loads(user)))
        return {"metrics": {"figures": [TURNOVER, SHOPS]}}

    ss.run(CASES["refill-shop"], writer)
    (system, body), = asked
    assert system == research._SYSTEM and body["section_key"] == "market_size"
    assert body["metrics_contract"] == research.METRICS_CONTRACTS["market_size"]
    assert [item["payload"]["url"] for item in body["external_research"]["evidence"]] == \
        [page["url"] for page in CASES["refill-shop"]["pages"]]
    # What the case expects is never sent.
    assert not {"expect", "not_takings", "seller_takings"} & _keys(body)


def _keys(value) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for inner in value.values() for k in _keys(inner)}
    if isinstance(value, list):
        return {k for inner in value for k in _keys(inner)}
    return set()


def test_the_scorecard_prints_each_pass_with_its_checks_figures_and_what_the_report_would_say():
    text = ss.printed({"refill-shop": [_refill(TURNOVER, SHOPS), _refill(SHOPS)]})
    lines = text.splitlines()
    assert lines[0] == ("refill-shop pass 1: takings filed right | sellers filed right | "
                        "takings shown right | sellers shown right")
    assert "customers 9,400, sellers 3, customers_per_seller 2,350" in lines[1]
    assert "takings filed MISSING" in text and "    > 9,400 households were counted" in text
    assert lines[-1] == "checks: right 6, missing 2, wrong 0"


# --- the command
def test_the_command_scores_the_kept_answers_and_asks_no_model(monkeypatch, capsys):
    spec = importlib.util.spec_from_file_location("treadle_size_set", ROOT / "scripts" / "treadle_size_set.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    monkeypatch.setattr(sys, "argv", ["treadle_size_set.py"])
    assert script.main() == 0
    said = capsys.readouterr().out
    assert not re.search(r"WORSE|MOVED|DOES NOT HOLD", said)
    assert len(re.findall(r"(?m)^variant \S+ +holds$", said)) == len(VARIANTS)
    monkeypatch.setattr(sys, "argv", ["treadle_size_set.py", "--case", "refill-shop"])
    assert script.main() == 0
    assert capsys.readouterr().out.startswith("refill-shop pass 1:")
