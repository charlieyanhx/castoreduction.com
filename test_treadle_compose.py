"""The composing pass (packs/market_research_next/compose.py), added 2026-11-20.

It writes the report's short answer, a labelled estimate where no published figure sized
the market, and a step for each open question. Code owns the estimate's arithmetic and its
disclaimer; every number the model writes must come from its input; it never fails a run.
"""
from __future__ import annotations

import pytest

from packs.market_research_next import build_report_type, compose
from packs.market_research_next.render import render_html
from treadle.run import Report

NOT_ENOUGH = "Not enough evidence to judge"

BASE = {"customers": 10000.0, "unit": "households", "geography": "1.5 km around Kingston",
        "citations": [{"title": "Census households"}], "price": 34.0, "per": "candle",
        "currency": "USD"}
QUESTION = "How many shops reorder each month is unknown."


def _context(base: dict | None = BASE) -> dict:
    return {"prep": {"venture": {"customer_inputs": {"intake": {"facts": {
                "business_model": "Retail $34 a candle, sold at markets."}}}}},
            "sizing": {"narrative": "", "uncertainties": ["No published market size."],
                       "data": {"anchor_method": None, "base": base}},
            "pricing": {"narrative": "Rivals sell at $28 and $40.",
                        "uncertainties": [QUESTION]}}


def _answer(**overrides) -> dict:
    # The verdict is the rule's (verdict.py): with no figures to work break-even from, this
    # made-up shop is "Not enough evidence to judge". An answer may repeat it, never change it.
    answer = {"verdict": NOT_ENOUGH,
              "headline": "Rivals sell between $28 and $40, and repeat orders are not yet counted.",
              "rationale": "Market sales show demand. Reorders are unmeasured. A count of shops decides it.",
              "deciding_question": "How many shops reorder each month.",
              "figures_to_check": [],
              "short_answer": "Worth testing at markets first. Rivals sell between $28 and $40.",
              "market_estimate": {"buyers_share": {"low": 0.05, "high": 0.2,
                                                   "reason": "Candles are an occasional gift."},
                                  "purchases_per_year": {"low": 1, "high": 3,
                                                         "reason": "Bought for holidays."}},
              "how_to_find_out": [{"question": QUESTION, "step": "Ask each shop on Faire."},
                                  {"question": "A question nobody asked", "step": "Ignore."}]}
    return {**answer, **overrides}


class Writer:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, *, system: str, user: str) -> dict:
        self.calls.append(user)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def test_code_works_out_the_estimate_and_writes_its_disclaimer():
    share = {"low": 0.05, "high": 0.2, "reason": "Occasional gift."}
    buys = {"low": 1.0, "high": 3.0, "reason": "Holidays."}
    found = compose.estimate(BASE, share, buys, "USD")
    assert (found["low"], found["high"]) == (17000.0, 204000.0)
    assert found["headline"] == "Estimate, not a sourced figure: about $17K to $200K a year."
    for said in ("no published source gave", "10,000 households", "Census households",
                 "$34 per candle", "5% to 20%", "each buys 1 to 3 candles a year", "the range halves"):
        assert said in found["text"]
    assert found["text"] == " ".join([found["headline"], *found["lines"]])


def test_a_usable_answer_gives_short_answer_estimate_and_steps():
    writer = Writer(_answer())
    data = compose.produce(_context(), model=writer)["data"]
    assert data["available"] and len(writer.calls) == 1
    assert data["short_answer"].startswith("Worth testing")
    assert data["estimate"]["high"] == 204000.0
    # Only the report's own open questions get a step.
    assert data["how_to_find_out"] == {QUESTION: "Ask each shop on Faire."}


def test_an_invented_number_in_the_short_answer_is_sent_back_once():
    invented = _answer(short_answer="About 4,700 shops in the state could stock it.")
    writer = Writer(invented, _answer())
    data = compose.produce(_context(), model=writer)["data"]
    assert data["available"] and len(writer.calls) == 2
    assert "previous_answer_rejected" in writer.calls[1] and "4,700" in writer.calls[1]
    assert "4,700" not in data["short_answer"]


@pytest.mark.parametrize("guess", [
    {"buyers_share": {"low": 0.2, "high": 1.5, "reason": "x"},
     "purchases_per_year": {"low": 1, "high": 2, "reason": "x"}},
    {"buyers_share": {"low": 0.01, "high": 0.5, "reason": "x"},
     "purchases_per_year": {"low": 1, "high": 2, "reason": "x"}},
    {"buyers_share": {"low": 0.1, "high": 0.2, "reason": ""},
     "purchases_per_year": {"low": 1, "high": 2, "reason": "x"}},
])
def test_an_indefensible_range_is_never_shown(guess):
    writer = Writer(*[_answer(market_estimate=guess)] * compose.ATTEMPTS)
    data = compose.produce(_context(), model=writer)["data"]
    # The range is never shown, and it no longer costs the reader the verdict (2026-12-01).
    assert data["available"] and data["estimate"] is None and data["salvaged"]
    assert data["verdict"] == NOT_ENOUGH


def test_no_estimate_without_a_sourced_count_and_the_founders_price():
    data = compose.produce(_context(base=None), model=Writer(_answer()))["data"]
    assert data["available"] and data["estimate"] is None


def test_the_pass_never_fails_the_report_and_the_rules_verdict_stands_with_no_model():
    down = [RuntimeError("provider down")] * compose.ATTEMPTS
    data = compose.produce(_context(), model=Writer(*down))["data"]
    assert data["available"] and data["words"] == "code" and data["written_by"] is None
    assert data["verdict"] == NOT_ENOUGH and data["headline"] == NOT_ENOUGH + "."
    assert data["short_answer"] == data["rationale"] == " ".join(data["rule"]["basis"])
    assert (data["reason"], data["detail"]) == ("no usable answer", "RuntimeError")
    assert data["rejections"] == [f"attempt {n}: RuntimeError" for n in (1, 2, 3)]
    assert data["rule_version"] == data["rule"]["rule_version"]
    compose.validate({"data": data})


def test_the_report_shows_the_composition_where_the_template_puts_it():
    composed = compose.produce(_context(), model=Writer(_answer()))
    result = {"pricing": {"title": "Pricing", "narrative": "Rivals sell at $28 and $40.",
                          "findings": [], "assumptions": [], "uncertainties": [QUESTION],
                          "metrics": {}},
              "composition": composed}
    html = render_html(Report(type="example", result=result, sections=None))
    assert "<p class='lead'>Worth testing at markets first." in html
    assert "<strong>Estimate, not a sourced figure: about $17K to $200K a year.</strong>" in html
    assert "<li>The founder&#x27;s price: $34 per candle.</li>" in html
    assert "<th>How to find out</th>" in html and "Ask each shop on Faire." in html
    # A question without a step is listed, never given a placeholder step.
    assert "Not yet" not in html
    plain = render_html(Report(type="example", result={"pricing": result["pricing"]},
                               sections=None))
    assert "How to find out" not in plain and "class='lead'" not in plain


def test_the_pass_runs_last_and_only_beside_a_real_or_named_composer():
    keys = [s.key for s in build_report_type().sections({"description": "x"})]
    assert keys[-1] == "composition"
    last = build_report_type().sections({"description": "x"})[-1]
    # every section but the map data, which no writer and not the composer reads
    assert "site_map" in keys and "site_map" not in last.optional
    assert set(last.optional) == set(keys) - {"prep", "composition", "site_map"}
    injected = build_report_type(prep_model=lambda **_: {})
    assert "composition" not in [s.key for s in injected.sections({"description": "x"})]
    named = build_report_type(prep_model=lambda **_: {}, compose_model=lambda **_: {})
    assert [s.key for s in named.sections({"description": "x"})][-1] == "composition"


# --------------------------------------------------------------------------- 30/60/90
PLAN = {"days_1_30": ["Ask each shop on Faire how often it reorders.", ""],
        "days_31_60": ["Run a two week pre-order page for 4,700 buyers."],
        "days_61_90": ["Set the wholesale price once the answers are in."]}


def test_the_plan_keeps_actions_and_drops_an_invented_number():
    data = compose.produce(_context(), model=Writer(_answer(first_90_days=PLAN)))["data"]
    assert data["first_90_days"] == {
        "days_1_30": ["Ask each shop on Faire how often it reorders."],
        "days_31_60": [],
        "days_61_90": ["Set the wholesale price once the answers are in."]}


def test_no_plan_is_shown_when_the_answer_has_none():
    data = compose.produce(_context(), model=Writer(_answer()))["data"]
    assert data["first_90_days"] is None


def test_the_plan_sits_under_how_to_launch():
    composed = compose.produce(_context(), model=Writer(_answer(first_90_days=PLAN)))
    result = {"go_to_market": {"title": "Go to market", "narrative": "Sell at markets.",
                               "findings": [], "assumptions": [], "uncertainties": [],
                               "metrics": {}},
              "composition": composed}
    html = render_html(Report(type="example", result=result, sections=None))
    launch = html[html.index('<h2 id="launch">'):]
    assert "The first 90 days (30/60/90 plan)" in launch
    assert "<h4>First 30 days</h4><ul><li>Ask each shop on Faire" in launch
    assert "Days 31 to 60" not in launch   # an emptied period is not shown


def test_a_share_held_as_a_fraction_may_be_written_as_a_whole_percent(monkeypatch):
    from packs.market_research_next.analysis import economics

    monkeypatch.setattr(economics, "figures", lambda ctx: {"figures": [
        {"key": "break_even_share_of_capacity", "label": "Break-even as a share of capacity",
         "value": 0.3232, "unit": "fraction"}]})
    said = _answer(short_answer="Worth testing. Break-even needs 32% of capacity.")
    data = compose.produce(_context(), model=Writer(said))["data"]
    assert data["available"] and "32%" in data["short_answer"]


def test_a_malformed_answer_is_asked_for_again_not_given_up_on():
    """2026-11-20 fresh clinic run: one JSONDecodeError left the report with no short
    answer, because a parse failure was treated like a provider outage."""
    import json

    bad = json.JSONDecodeError("Expecting ',' delimiter", 'Here is the JSON: {"short', 18)
    writer = Writer(bad, _answer())
    data = compose.produce(_context(), model=writer)["data"]
    assert data["available"] and len(writer.calls) == 2
    assert "previous_answer_rejected" in writer.calls[1]


@pytest.mark.parametrize("change, said", [
    ({"verdict": "Looks promising"}, "verdict must be exactly one of"),        # parsed alone, with no rule
    ({"headline": "Rivals sell at $99 and the business should do well."}, "not in the input"),
    ({"rationale": "Your price is above the rivals'. Demand is unproven."}, "third person"),
    ({"headline": " ".join(["word"] * 30)}, "too long"),
    ({"deciding_question": ""}, "deciding_question is required"),
])
def test_the_verdict_is_held_to_the_short_answers_rules(change, said):
    with pytest.raises(ValueError, match=said):
        compose.parse(_answer(**change), compose.payload(_context()), _allowed())


def test_a_verdict_on_the_scale_with_its_reasons_is_kept():
    out = compose.parse(_answer(figures_to_check=["Fixed costs appear as $28 and $40."]),
                        compose.payload(_context()), _allowed())
    assert out["verdict"] in compose.VERDICTS and out["headline"].startswith("Rivals sell")
    assert out["figures_to_check"] == ["Fixed costs appear as $28 and $40."]


def test_a_short_answer_in_the_second_person_is_sent_back():
    with pytest.raises(ValueError, match="third person"):
        compose.parse(_answer(short_answer="Your idea is worth testing. Rivals sell at $28."),
                      compose.payload(_context()), _allowed())


def _allowed():
    from packs.market_research_next.analysis import number_guard
    ask = compose.payload(_context())
    return number_guard.Allowed(number_guard.given_by(ask), number_guard.values_in(ask["founder_answers"]))



# --- the verdict went missing from a live report (2026-12-01)
def test_the_composing_pass_has_room_to_think_and_answer():
    # Thinking counts against max_tokens and cannot be turned off; answers used 3,700 to
    # 4,100 of the old 6,000.
    assert compose._model().max_tokens == compose.MAX_TOKENS == 16000


def test_a_missing_verdict_keeps_why_for_whoever_reads_the_run():
    stopped = ValueError("PREP model did not finish: max_tokens")
    data = compose.produce(_context(), model=Writer(*[stopped] * compose.ATTEMPTS))["data"]
    assert data["available"] and data["words"] == "code" and "max_tokens" in data["detail"]


def test_an_unfinished_answer_is_asked_for_again_and_the_second_one_stands():
    writer = Writer(ValueError("PREP model did not finish: max_tokens"), _answer())
    data = compose.produce(_context(), model=writer)["data"]
    assert data["available"] and data["verdict"] == NOT_ENOUGH


# --- two of three live reports had no verdict (2026-12-01): one fault cost the whole answer
def test_a_dropped_connection_is_tried_again():
    data = compose.produce(_context(), model=Writer(ConnectionError("reset"), _answer()))["data"]
    assert data["available"] and "salvaged" not in data


def test_a_figure_to_check_that_fails_a_check_is_left_out_not_the_verdict():
    answer = _answer(figures_to_check=["Rivals sell at $28 and $40.", "One rival charges $999 a month."])
    writer = Writer(answer)
    data = compose.produce(_context(), model=writer)["data"]
    assert data["available"] and len(writer.calls) == 1
    assert data["figures_to_check"] == ["Rivals sell at $28 and $40."]


def test_the_last_answer_keeps_its_verdict_when_only_its_short_answer_fails():
    long = " ".join(["Rivals sell between $28 and $40."] * 9)
    bad = _answer(short_answer=long + " About 4,700 shops could stock it.")
    data = compose.produce(_context(), model=Writer(*[bad] * compose.ATTEMPTS))["data"]
    assert data["available"] and data["salvaged"]
    assert "4,700" not in data["short_answer"]
    assert len(data["short_answer"]) <= 1000 and data["verdict"] == NOT_ENOUGH


def test_an_answer_that_chooses_its_own_verdict_is_sent_back_and_the_rules_verdict_stands():
    bad = _answer(verdict="Proceed")
    writer = Writer(*[bad] * compose.ATTEMPTS)
    data = compose.produce(_context(), model=writer)["data"]
    assert len(writer.calls) == compose.ATTEMPTS and "the verdict is given" in data["rejections"][0]
    assert data["available"] and data["salvaged"] and data["verdict"] == NOT_ENOUGH


def test_a_sentence_naming_another_verdict_is_sent_back_then_left_out():
    said = "Rivals sell between $28 and $40. The shop can proceed as planned."
    data = compose.produce(_context(), model=Writer(*[_answer(rationale=said)] * compose.ATTEMPTS))["data"]
    assert "names a verdict other than" in data["rejections"][0]
    assert "proceed" not in data["rationale"].replace(NOT_ENOUGH, "")
    assert data["rationale"].startswith("Rivals sell between $28 and $40.")
    assert compose.contradicts("Proceed with conditions: the lease.", "Proceed") == ["Proceed with conditions: the lease."]
    assert compose.contradicts("Proceed with conditions: the lease.", "Proceed with conditions") == []
    assert compose.contradicts("Do not proceed: break-even is beyond capacity.", "Do not proceed") == []
    assert compose.contradicts("Worth testing before committing.", NOT_ENOUGH) == []
    # The old scale's labels are ordinary words now; "proceeds" is money.
    assert compose.contradicts("A cheap test before committing to a lease would settle demand.", NOT_ENOUGH) == []
    assert compose.contradicts("The proceeds of the first month cover rent.", "Proceed with conditions") == []
    assert compose.contradicts("The founder should not proceed until costs fall.", "Do not proceed") == []
    assert compose.contradicts("The founder should not proceed without a deposit.", "Proceed") != []
    assert compose.contradicts("Before proceeding, sign the lease.", NOT_ENOUGH) != []


def test_steps_and_the_plan_name_no_other_verdict():
    answer = _answer(first_90_days={"days_1_30": ["Proceed with the lease and the fit-out.", "Ask five shops."]},
                     how_to_find_out=[{"question": QUESTION, "step": "Proceed with wholesale at once."}])
    data = compose.produce(_context(), model=Writer(answer))["data"]
    assert data["first_90_days"]["days_1_30"] == ["Ask five shops."]
    assert QUESTION not in data["how_to_find_out"]


def test_a_rewrite_with_no_usable_answer_is_withheld_and_the_words_stand():
    down = [RuntimeError("provider down")] * compose.ATTEMPTS
    data = compose.produce(_context(), model=Writer(*down), notes="Say more about weekdays.")["data"]
    assert not data["available"] and data["reason"] == "no usable answer"


def test_with_no_verdict_from_the_rule_the_model_is_not_asked(monkeypatch):
    def broken(*a, **k):
        raise KeyError("figures")
    monkeypatch.setattr(compose.rule, "of", broken)
    writer = Writer(_answer())
    data = compose.produce(_context(), model=writer)["data"]
    assert not data["available"] and writer.calls == []


def test_a_rewrite_keeps_the_demand_reading_and_does_not_read_again():
    calls = []

    def reader(system, user):
        calls.append(system)
        if "numbered phrases" in system:
            return {"phrases": [{"index": 0, "rung": "paid", "buyers": "strangers"}]}
        return {"evidence": [{"rung": "paid", "quote": "sold 40 candles at the Ashby market", "buyers": "strangers"}]}
    context = _context()
    context["prep"]["venture"]["customer_inputs"]["intake"]["facts"]["customer_evidence"] = (
        "I sold 40 candles at the Ashby market last spring.")
    first = compose.produce(context, model=Writer(_answer()), demand_model=reader)
    assert len(calls) == 2 and first["data"]["rule"]["demand"]["rung"] == "paid"
    again = compose.produce({**context, "composition": first}, model=Writer(_answer()), notes="Shorter.",
                            demand_model=reader)
    assert len(calls) == 2 and again["data"]["rule"]["demand"] == first["data"]["rule"]["demand"]


def test_a_kept_rule_that_is_not_whole_or_not_the_verdict_shown_is_refused():
    data = compose.produce(_context(), model=Writer(_answer()))["data"]
    compose.validate({"data": data})
    assert compose.rule_of(data)
    for broken in ({"rule": None}, {"rule": {**data["rule"], "test": "x"}}, {"rule": {**data["rule"], "basis": "x"}},
                   {"verdict": "Proceed"}):
        bad = {**data, **broken}
        assert compose.rule_of(bad) is None
        with pytest.raises(ValueError):
            compose.validate({"data": bad})


def test_the_model_is_given_the_rules_verdict_and_writes_no_verdict_of_its_own():
    writer = Writer(_answer())
    compose.produce(_context(), model=writer)
    import json
    sent = json.loads(writer.calls[0])
    assert sent["verdict"]["outcome"] == NOT_ENOUGH and sent["verdict"]["reasons"] and sent["verdict"]["step"]
    assert '"verdict": one of' not in compose._SYSTEM and "is decided" in compose._SYSTEM


# --- review 2026-12-06
def test_a_salvaged_rationale_says_where_it_stands_that_reasons_were_left_out():
    # The sentences with figures are the ones that fail: what is left can read as the
    # opposite of the verdict it sits under. The verdict is kept, and the reader is told
    # at the reasons themselves, whether one sentence went or three.
    for rationale in ("Break-even needs 4,700 sales a month. The shop can proceed as planned.",
                      "Break-even needs 4,700 sales a month. Rivals sell 9,100 a month. "
                      "Costs run to $88,000 a year. The shop can proceed as planned."):
        thin = _answer(rationale=rationale.replace("can proceed as planned", "can open as planned"))
        data = compose.produce(_context(), model=Writer(*[thin] * compose.ATTEMPTS))["data"]
        assert data["available"] and data["verdict"] == NOT_ENOUGH and data["salvaged"]
        assert data["rationale"] == "The shop can open as planned. " + compose.REASONS_LEFT_OUT


def test_a_rationale_with_nothing_left_takes_the_reasons_the_rule_wrote():
    thin = _answer(rationale="Break-even needs 4,700 sales a month. The shop can proceed as planned.")
    data = compose.produce(_context(), model=Writer(*[thin] * compose.ATTEMPTS))["data"]
    assert data["verdict"] == NOT_ENOUGH and data["rationale"] == " ".join(data["rule"]["basis"])


def test_a_headline_too_long_keeps_its_opening_clauses_whole_or_gives_way_to_the_verdict():
    filler = " ".join(["Rivals sell between $28 and $40."] * 9)
    long = _answer(headline="Worth testing before any money goes in, " + " ".join(["worth"] * 40) + ".", short_answer=filler)
    data = compose.produce(_context(), model=Writer(*[long] * compose.ATTEMPTS))["data"]
    assert data["available"] and data["headline"] == "Worth testing before any money goes in."
    one = _answer(headline=" ".join(["worth"] * 60) + ".", short_answer=filler)
    data = compose.produce(_context(), model=Writer(*[one] * compose.ATTEMPTS))["data"]
    assert data["available"] and data["headline"] == data["verdict"] + "."


def test_a_headline_with_nothing_left_does_not_cost_the_verdict():
    bad = _answer(headline="About 4,700 shops could stock it.")
    data = compose.produce(_context(), model=Writer(*[bad] * compose.ATTEMPTS))["data"]
    assert data["available"] and data["salvaged"] and data["headline"] == data["verdict"] + "."


def test_the_note_that_reasons_were_left_out_is_said_once():
    echoed = _answer(rationale="Break-even needs 4,700 sales a month. The shop can proceed. " + compose.REASONS_LEFT_OUT)
    data = compose.produce(_context(), model=Writer(*[echoed] * compose.ATTEMPTS))["data"]
    assert data["rationale"].count(compose.REASONS_LEFT_OUT) == 1


def test_what_a_salvage_left_out_is_kept_with_the_composition():
    long = " ".join(["Rivals sell between $28 and $40."] * 9)
    bad = _answer(short_answer=long, figures_to_check=["Rivals sell at $28 and $40.", "About 4,700 shops stock it."])
    data = compose.produce(_context(), model=Writer(*[bad] * compose.ATTEMPTS))["data"]
    assert data["available"] and data["salvaged"] and data["figures_left_out"] == 1


def test_a_deciding_question_with_nothing_left_is_left_out_not_borrowed():
    bad = _answer(deciding_question="Will about 4,700 shops stock it?")
    data = compose.produce(_context(), model=Writer(*[bad] * compose.ATTEMPTS))["data"]
    assert data["available"] and data["salvaged"] and data["deciding_question"] == ""


# --- every rejection is kept, not only the last (2026-12-06, docs/treadle/RUN_RECORD_PLAN.md)
def test_every_rejection_is_kept_in_order_not_only_the_last():
    writer = Writer(ConnectionError("reset"), ValueError("PREP model did not finish: max_tokens"),
                    _answer(verdict="Maybe"))
    data = compose.produce(_context(), model=writer)["data"]
    assert data["available"] and data["salvaged"] and "verdict" in data["salvaged"]
    first, second, third = data["rejections"]
    assert first == "attempt 1: ConnectionError"
    assert second.startswith("attempt 2: ValueError") and "max_tokens" in second
    assert third.startswith("attempt 3:") and "verdict" in third


def test_an_answer_that_stood_after_a_rejection_says_what_was_rejected_first():
    bad = _answer(short_answer="Rivals sell at $28 and $40. About 4,700 shops could stock it.")
    data = compose.produce(_context(), model=Writer(bad, _answer()))["data"]
    assert data["available"] and "salvaged" not in data
    (only,) = data["rejections"]
    assert only.startswith("attempt 1:") and "4,700" in only


def test_an_answer_that_passed_at_once_carries_no_rejections():
    assert "rejections" not in compose.produce(_context(), model=Writer(_answer()))["data"]


def test_each_attempts_answer_is_kept_in_the_runs_own_folder_and_not_in_the_report(tmp_path, monkeypatch):
    import json

    from treadle import run_files
    monkeypatch.setenv("CASTOR_TRANSCRIPT_DIR", str(tmp_path))
    folder = run_files.begin("job-9")
    try:
        bad = _answer(short_answer="Rivals sell at $28 and $40. About 4,700 shops could stock it.")
        result = compose.produce(_context(), model=Writer(bad, _answer()))
    finally:
        run_files.end()
    kept = [json.loads(line) for line in (folder / "compose.jsonl").read_text().splitlines()]
    assert [k["attempt"] for k in kept] == [1, 2]
    assert kept[0]["outcome"] == "rejected" and "4,700" in kept[0]["reason"]
    assert "4,700" in kept[0]["answer"]["short_answer"]          # the answer that was turned down
    assert kept[1]["outcome"] == "accepted" and kept[1]["reason"] == ""
    assert "could stock it" not in json.dumps(result["data"])     # the reason, never the answer
