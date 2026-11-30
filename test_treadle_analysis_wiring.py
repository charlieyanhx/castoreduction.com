"""The pack's own wiring around the analysis sections: what a figure must cite, what a
rerun is told, and what the number review may send back for repair. Offline."""
from __future__ import annotations

import pytest

from datetime import date

from packs.market_research_next import REPORT_ORDER, _model_review, number_review
from packs.market_research_next.analysis import base
from packs.market_research_next.research import _ground_metrics
from treadle.core.section import SectionResult


def _read(url, content, ok=True):
    return {"source": "read_page", "count": 1 if ok else 0, "error": "" if ok else "page answered 403",
            "skeleton": False, "payload": {"url": url, "content": content} if ok else None}


def test_a_figure_stays_only_when_its_page_was_fetched_and_is_dated_this_run():
    material = {"evidence": [_read("https://www.census.gov/data/clinics/",
                                   "There were 38,000 clinics in 2022.")],
                "hits": [{"link": "https://ibisworld.com/report"}]}
    metrics = {"figures": [
        {"name": "clinics", "value": 38000, "source_url": "https://www.census.gov/data/clinics",
         "retrieved_at": "2019-01-01"},
        {"name": "invented", "value": 9e9, "source_url": "https://made-up.example/x"},
        {"name": "no source", "value": 1}]}
    out = _ground_metrics("market_size", metrics, material)
    assert [f["name"] for f in out["figures"]] == ["clinics"]
    assert out["figures"][0]["retrieved_at"] == date.today().isoformat()
    assert out["figures_unsupported"] == 2
    assert metrics["figures"][0]["retrieved_at"] == "2019-01-01"   # input left alone


def test_a_competitor_keeps_its_name_but_a_site_only_when_seen():
    material = [{"url": "https://www.jane.app/features"}]
    out = _ground_metrics("competitive_landscape", {"competitors": [
        {"name": "Jane App", "url": "https://jane.app", "kind": "direct"},
        {"name": "Cliniko", "url": "https://cliniko.com", "kind": "direct"}]}, material)
    assert [(c["name"], c["url"]) for c in out["competitors"]] == [
        ("Jane App", "https://jane.app"), ("Cliniko", None)]


def test_a_rerun_shows_the_model_what_the_review_found():
    seen = {}

    def model(system, user, **kwargs):
        seen["system"], seen["user"] = system, user
        return {"ok": True}

    base.call_model("Write it.", {"a": 1}, model=model)
    assert "previous_attempt_review_issues" not in seen["user"]
    with base.repairing(["five_forces: a sub-factor was missing"]):
        base.call_model("Write it.", {"a": 1}, model=model)
    assert "a sub-factor was missing" in seen["user"]
    assert "previous_attempt_review_issues" in seen["system"]
    base.call_model("Write it.", {"a": 1}, model=model)        # and only during the rerun
    assert "previous_attempt_review_issues" not in seen["user"]


def _section(text):
    return {"title": "t", "narrative": text, "findings": [], "assumptions": [],
            "uncertainties": [], "metrics": {}}


def test_number_review_sends_back_research_sections_only():
    claim = "The serviceable market for independent physiotherapy clinics in Ontario is {}."
    result = {"prep": {}, "market_size": _section(claim.format("$4.2M")),
              "revenue": _section(claim.format("$9.8M")),
              "five_forces": _section(claim.format("$1.1M"))}
    issues = number_review(result)
    assert issues and all(set(i.repair) <= set(REPORT_ORDER) for i in issues)


def test_the_model_review_may_only_name_planned_sections(monkeypatch):
    import treadle.llm

    monkeypatch.setattr(treadle.llm, "call_json", lambda *a, **k: {"issues": [
        {"code": "x", "message": "fix it", "repair": ["five_forces"]}]})
    verdicts = (SectionResult("market_size", "ok"),)
    # An unplanned target is dropped; the finding stays on the page as unresolved instead
    # of failing the whole review (2026-11-13: one bad answer marked a report incomplete).
    issues = _model_review({"prep": {}}, verdicts)
    assert [(i.code, i.repair) for i in issues] == [("x", ())]


def test_a_malformed_finding_is_skipped_and_the_rest_kept(monkeypatch):
    import treadle.llm

    monkeypatch.setattr(treadle.llm, "call_json", lambda *a, **k: {"issues": [
        {"code": "", "message": "no code"}, "not an issue",
        {"code": "tam", "message": "Figures differ", "repair": ["market_size"]}]})
    issues = _model_review({"prep": {}}, (SectionResult("market_size", "ok"),))
    assert [(i.code, i.repair) for i in issues] == [("tam", ("market_size",))]


def test_an_unusable_review_is_asked_again_once_then_fails_with_a_reason(monkeypatch):
    import treadle.llm
    from packs.market_research_next import ReviewError

    answers = iter([{"_parse_error": True}, {"issues": []}])
    monkeypatch.setattr(treadle.llm, "call_json", lambda *a, **k: next(answers))
    assert _model_review({"prep": {}}, (SectionResult("market_size", "ok"),)) == ()
    monkeypatch.setattr(treadle.llm, "call_json", lambda *a, **k: {"_parse_error": True})
    try:
        _model_review({"prep": {}}, (SectionResult("market_size", "ok"),))
    except ReviewError as exc:
        assert "no usable answer" in str(exc) and exc.safe_to_record
    else:
        raise AssertionError("an unusable review passed")


def test_the_smoke_runs_false_alarms_are_not_conflicts():
    """Measured 2026-10-28: a street address and a walk/drive radius stated in two
    sections cost a whole correction round."""
    from packs.market_research_next.analysis.consistency import _REVIEWED, find_number_conflicts

    texts = {
        "competitive_landscape": "a catchment of a 10-minute walk or approximately 2-mile "
                                 "drive for walk-in coffee customers on NW 23rd Avenue.",
        "target_personas": "Residents within a 10-minute walk or 2-mile drive of the coffee shop.",
        "differentiators": "competitors such as Barista (823 NW 23rd Ave) and Case Study "
                           "Coffee (1422 NW 23rd Ave)."}
    assert find_number_conflicts(texts, _REVIEWED) == []
    assert find_number_conflicts(texts) == []


def test_the_scorecards_unfixable_conflicts_are_not_raised():
    """Measured 2026-11-02: every one of these was two different things sharing only unit
    words (month, tier, rate, plan), and repairing them used up all five runs' rounds."""
    from packs.market_research_next.analysis.consistency import _REVIEWED, find_number_conflicts

    pairs = [
        ("Jane App's pricing starts at approximately $54 per month for its Starter tier.",
         "Jane App's Balance tier at $59 USD per month and Practice tier at $79 USD per month"),
        ("An assumed dog-ownership rate of 18% to 25% is used as an illustrative scenario",
         "around $25 for a 30-minute walk. Wag! extracts an estimated 40% take rate"),
        ("$5 per plan at an assumed 2 plans per subscriber per month ($10/month)",
         "annual plans at $49.00 per year, equivalent to $4.08 per month"),
    ]
    for a, b in pairs:
        found = find_number_conflicts({"revenue": a, "summary": b}, _REVIEWED)
        assert [c for c in found if c["confidence"] >= 0.8] == [], (a, b)
    real = find_number_conflicts({"revenue": "Jane App Starter costs $54 per month for solo practitioners.",
                                  "summary": "Jane App Starter costs $64 per month for solo practitioners."},
                                 _REVIEWED)
    assert [(c["value_a"], c["value_b"]) for c in real if c["confidence"] >= 0.8] == [(54.0, 64.0)]


def test_a_dataset_figure_stays_only_when_its_tool_returned_data():
    material = {"evidence": [
        {"source": "acs_demographics", "count": 1, "error": "", "skeleton": False,
         "payload": {"households": 1761}},
        {"source": "bls_cex_spend", "count": 0, "error": "timeout", "skeleton": False},
        {"source": "extract_structured", "count": 1, "error": "", "skeleton": False}]}
    figures = [
        {"name": "households", "kind": "customer_count", "value": 1761, "source_url": None,
         "source_tool": "acs_demographics"},
        {"name": "food spend", "kind": "price", "value": 3945, "source_tool": "bls_cex_spend"},
        {"name": "parsed", "kind": "price", "value": 6, "source_tool": "extract_structured"}]
    out = _ground_metrics("market_size", {"figures": figures}, material)
    assert [f["name"] for f in out["figures"]] == ["households"]
    kept = out["figures"][0]
    assert kept["source_url"] == "https://data.census.gov/"
    assert "Census" in kept["source_title"] and out["figures_unsupported"] == 2


def test_the_statement_uses_an_before_a_vowel():
    from packs.market_research_next.analysis.positioning import assemble

    def fields(category):
        texts = {"target_customer": "locals", "need": "want coffee", "product": "Cafe One",
                 "category": category, "key_benefit": "brews well", "primary_competitor": "X",
                 "key_differentiator": "roasts in house", "strategy": "focus"}
        return {k: {"text": v, "from": ["prep"]} for k, v in texts.items()}

    assert "is an in-person cafe that" in assemble(fields("in-person cafe"))
    assert "is a neighbourhood cafe that" in assemble(fields("neighbourhood cafe"))


def test_incomplete_upstream_is_one_plain_sentence():
    from packs.market_research_next.analysis import base

    context = {"pricing": {"research_status": "partial"}, "sizing": {"research_status": "partial"},
               "competitive_landscape": {"research_status": "completed"},
               "multi_perspective": {"research_status": "simulated"}}
    notes = base.incomplete_upstream(
        context, ("pricing", "sizing", "competitive_landscape", "multi_perspective", "pricing"))
    assert len(notes) == 1
    assert base.section_label("pricing") in notes[0] and base.section_label("sizing") in notes[0]
    assert "simulated (" + base.section_label("multi_perspective") + ")" in notes[0]
    assert "carry that limit" not in notes[0] and "_" not in notes[0]
    assert base.incomplete_upstream(context, ("competitive_landscape",)) == []


def test_number_pairs_go_to_the_reviewer_and_open_no_round_on_their_own(monkeypatch):
    """Measured 2026-11-02: 13 rounds were opened by figure pairs that measured
    different things. The reviewer now judges them inside its existing call."""
    import json as _json
    import treadle.llm
    from packs.market_research_next import consistency_review

    claim = "The serviceable market for independent physiotherapy clinics in Ontario is {}."
    result = {"prep": {}, "market_size": _section(claim.format("$4.2M")),
              "revenue": _section(claim.format("$9.8M"))}
    seen = {}

    def reviewer(system, user, **kwargs):
        seen["system"], seen["user"] = system, _json.loads(user)
        return {"issues": []}

    monkeypatch.setattr(treadle.llm, "call_json", reviewer)
    verdicts = (SectionResult("market_size", "ok"), SectionResult("revenue", "ok"))
    assert consistency_review(result, verdicts) == ()
    candidates = seen["user"]["candidate_number_conflicts"]
    assert candidates and set(candidates[0]["sections"]) == {"market_size", "revenue"}
    assert "word-overlap check" in seen["system"]


def test_the_reviewer_gets_no_candidate_rule_when_the_check_finds_nothing(monkeypatch):
    import json as _json
    import treadle.llm
    from packs.market_research_next import consistency_review

    seen = {}
    monkeypatch.setattr(treadle.llm, "call_json", lambda system, user, **k: (
        seen.update(system=system, user=_json.loads(user)) or {"issues": []}))
    consistency_review({"prep": {}, "market_size": _section("No figures here.")},
                       (SectionResult("market_size", "ok"),))
    assert "candidate_number_conflicts" not in seen["user"]
    assert "word-overlap" not in seen["system"]


def test_the_reviewer_cannot_send_prep_or_a_computed_section_back(monkeypatch):
    # PREP rebuilds the whole report, and computed sections own their figures: a reviewer
    # finding about them stays on the page as unresolved, with nothing sent back.
    import treadle.llm
    from treadle.core.section import SectionResult

    monkeypatch.setattr(treadle.llm, "call_json", lambda *a, **k: {"issues": [
        {"code": "tam", "message": "TAM differs", "repair": ["sizing", "prep"]},
        {"code": "voice", "message": "Quote differs", "repair": ["customer_voice", "prep"]}]})
    verdicts = tuple(SectionResult(key, "ok", "") for key in ("prep", "sizing", "customer_voice"))
    issues = _model_review({"prep": {}}, verdicts)
    assert [(i.code, i.repair) for i in issues] == [("tam", ()), ("voice", ("customer_voice",))]


# --- a figure counts only from a page actually read, and its value must be on it (2026-11-12)
def test_a_figure_seen_only_in_a_search_result_is_not_kept():
    material = {"evidence": [{"source": "web_search", "count": 1, "error": "", "skeleton": False,
                              "payload": [{"url": "https://grandview.example/r",
                                           "snippet": "valued at USD 59.9 billion"}]}]}
    figure = {"name": "market", "kind": "market_value", "value": 59.9, "unit": "USD billion",
              "source_url": "https://grandview.example/r"}
    assert _ground_metrics("market_size", {"figures": [figure]}, material)["figures"] == []


def test_a_figure_from_a_page_that_failed_to_load_is_not_kept():
    material = {"evidence": [_read("https://a.example/r", "", ok=False)],
                "steps": [{"tool": "read_page", "args": {"url": "https://a.example/r"}, "ok": False}]}
    figure = {"name": "market", "kind": "market_value", "value": 5e9, "source_url": "https://a.example/r"}
    assert _ground_metrics("market_size", {"figures": [figure]}, material)["figures"] == []


def test_a_figure_whose_value_is_not_on_its_page_is_not_kept():
    material = {"evidence": [_read("https://a.example/r", "The market was worth $12.0 billion.")]}
    figure = {"name": "market", "kind": "market_value", "value": 59.9, "unit": "USD billion",
              "source_url": "https://a.example/r"}
    out = _ground_metrics("market_size", {"figures": [figure]}, material)
    assert out["figures"] == [] and out["figures_unsupported"] == 1


@pytest.mark.parametrize("value, unit, page", [
    (59.9, "USD billion", "valued at USD 59.9 billion in 2024"),
    (59_900_000_000, "USD", "valued at $59.9B in 2024"),
    (0.141, "fraction", "growing at a CAGR of 14.1% to 2030"),
    (50883, "establishments", "50,883 establishments"),
])
def test_a_figure_written_another_way_on_its_page_is_kept(value, unit, page):
    material = {"evidence": [_read("https://a.example/r", page)]}
    figure = {"name": "x", "kind": "market_value", "value": value, "unit": unit,
              "source_url": "https://a.example/r"}
    assert len(_ground_metrics("market_size", {"figures": [figure]}, material)["figures"]) == 1


def test_a_dataset_figure_must_be_a_value_its_tool_returned():
    material = {"evidence": [{"source": "acs_demographics", "count": 1, "error": "",
                              "skeleton": False, "payload": {"households": 1761}}]}
    figures = [{"name": "households", "kind": "customer_count", "value": 1761,
                "source_tool": "acs_demographics"},
               {"name": "made up", "kind": "customer_count", "value": 9000,
                "source_tool": "acs_demographics"}]
    out = _ground_metrics("market_size", {"figures": figures}, material)
    assert [f["name"] for f in out["figures"]] == ["households"]


def test_the_reviewer_is_not_sent_the_map_shapes(monkeypatch):
    # 2026-11-30: the saved map was 15.9 million of a report's 16 million characters; the
    # reviewer was sent all of it, hit its 90 seconds and the provider's quota, twice.
    import json
    import treadle.llm

    sent = {}

    def record(system, user, **kwargs):
        sent["user"] = user
        return {"issues": []}

    monkeypatch.setattr(treadle.llm, "call_json", record)
    _model_review({"prep": {}, "market_size": {"narrative": "sized"},
                   "site_map": {"data": {"features": ["x" * 1000] * 100}}},
                  (SectionResult("market_size", "ok"),))
    report = json.loads(sent["user"])["report"]
    assert "site_map" not in report and report["market_size"] == {"narrative": "sized"}
