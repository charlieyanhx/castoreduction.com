"""One author for the report's body (packs/market_research_next/author.py): it writes a
text for each part from the notes, the figures and the verdict; every number it writes is
one it was given; and where it has no usable answer the report reads as it did before."""
from __future__ import annotations

import json

from packs.market_research_next import author
from packs.market_research_next.render import render_html
from treadle.run import Report

NOTE = {"findings": [], "assumptions": [], "uncertainties": [], "metrics": {}}


#: The founder's figures as the survey's reader types them, quoting the answers verbatim:
#: figures are read only from these records (one reader per figure, 2026-12-11).
TYPED = [
    {"kind": "price", "amount": 34, "currency": "USD", "per": "candle", "said": "Retail $34 a candle",
     "field": "business_model"},
    {"kind": "unit_cost", "amount": 10, "currency": "USD", "per": "candle", "said": "Wax and jar cost about $10 a candle",
     "field": "unit_economics"},
    {"kind": "fixed_cost", "amount": 1800, "currency": "USD", "period": "month", "label": "studio",
     "said": "Studio $1,800 a month", "field": "fixed_costs"},
    {"kind": "fixed_cost", "amount": 95, "currency": "USD", "period": "month", "label": "insurance",
     "said": "insurance $95 a month", "field": "fixed_costs"},
]


def _context() -> dict:
    return {"prep": {"venture": {"customer_inputs": {"intake": {"facts": {
                "business_model": "Retail $34 a candle, sold at markets.",
                "unit_economics": "Wax and jar cost about $10 a candle.",
                "fixed_costs": "Studio $1,800 a month, insurance $95 a month."}, "quantities": TYPED}}}},
            "pricing": {**NOTE, "title": "Pricing", "narrative": "Rivals sell at $28 and $40.",
                        "findings": ["Two rivals publish prices."]},
            "target_personas": {**NOTE, "title": "Personas", "narrative": "Gift buyers at weekend markets."},
            "customer_voice": {**NOTE, "title": "Voice", "narrative": "Buyers ask for refills."},
            "composition": {"data": {"available": True, "verdict": "Test before committing",
                                     "rationale": "The margin is healthy and demand is unproven.",
                                     "deciding_question": "Whether market buyers come back."}}}


def _answer(**parts) -> dict:
    words = ("The business sells candles at markets and the research found steady interest among the people "
             "who buy gifts there, though nothing yet shows that they return for a second purchase after the first "
             "one, which is the question the verdict turns on and the first thing to settle.")
    return {"parts": {part: parts.get(part, words) for part in author.PARTS}}


class Writer:
    model_name = "fake-author"

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, *, system: str, user: str) -> dict:
        self.calls.append(json.loads(user))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def test_the_author_is_given_the_notes_the_figures_and_the_verdict_and_writes_each_part():
    writer = Writer(_answer(competition="Rivals publish prices of $28 and $40 against the founder's $34, as the table beside this text shows. "
                                        "The business sits between them, and what sets it apart is the refill that buyers ask for, which "
                                        "neither rival offers at the markets where it sells and which the notes record more than once."))
    data = author.produce(_context(), model=writer)["data"]
    assert data["available"] and set(data["parts"]) == set(author.PARTS) and data["written_by"] == "fake-author"
    sent = writer.calls[0]
    assert set(sent) >= {"founder_answers", "worked_out_figures", "verdict", "notes", "parts_to_write"}
    assert sent["verdict"]["verdict"] == "Test before committing"
    assert set(sent["notes"]) == {"pricing", "target_personas", "customer_voice"}     # not the plan, the verdict or itself
    assert any(f["label"] == "Price" and f["value"] == 34 for f in sent["worked_out_figures"])


def test_a_number_that_was_not_in_what_the_author_was_given_is_sent_back_and_then_left_out():
    bad = _answer(size="About 4,700 shops could stock it. " + _answer()["parts"]["size"])
    writer = Writer(bad, _answer())
    data = author.produce(_context(), model=writer)["data"]
    assert data["available"] and "4,700" not in json.dumps(data["parts"]) and "salvaged" not in data
    assert "4,700" in writer.calls[1]["previous_answer_rejected"] and data["rejections"]
    # Sent twice and wrong twice: the sentence is left out and the rest stands.
    data = author.produce(_context(), model=Writer(bad, bad))["data"]
    assert data["available"] and data["salvaged"] and data["sentences_left_out"] == 1
    assert "4,700" not in data["parts"]["size"] and "steady interest" in data["parts"]["size"]


def test_the_founder_is_never_addressed_and_a_dash_is_not_punctuation():
    writer = Writer(_answer(launch="You should book a stall first. " + _answer()["parts"]["launch"]), _answer())
    data = author.produce(_context(), model=writer)["data"]
    assert data["available"] and "third person" in writer.calls[1]["previous_answer_rejected"]
    dashed = _answer(win=_answer()["parts"]["win"].replace("there, though", "there — though"))
    assert "—" not in author.produce(_context(), model=Writer(dashed))["data"]["parts"]["win"]


def test_a_part_with_too_little_left_is_dropped_and_no_answer_at_all_never_fails_the_report():
    thin = _answer(size="About 4,700 shops could stock it.")
    data = author.produce(_context(), model=Writer(thin, thin))["data"]
    assert data["available"] and "size" not in data["parts"] and "customers" in data["parts"]
    down = author.produce(_context(), model=Writer(RuntimeError("down"), RuntimeError("down")))
    assert down["data"]["available"] is False and down["data"]["rejections"]
    author.validate(down)


def _report(with_author: bool) -> str:
    result = _context()
    if with_author:
        result[author.KEY] = author.produce(_context(), model=Writer(_answer(
            customers="The buyers are people choosing gifts at weekend markets, and what they ask for is a refill. "
                      "Nothing in the notes shows a second purchase yet, which is the question the verdict rests on, "
                      "and it is the first thing the launch plan sets out to settle before anything else is spent.")))
    return render_html(Report(type="example", result=result, sections=None))


def test_a_part_the_author_wrote_opens_with_that_text_and_its_sections_notes_are_not_shown():
    before, after = _report(False), _report(True)
    assert "Gift buyers at weekend markets." in before and "Buyers ask for refills." in before
    assert "Who buys, and why" not in before
    customers = after[after.index('<h2 id="customers">'):after.index('<h2 id="competition">')]
    assert "Who buys, and why" in customers and "choosing gifts at weekend markets" in customers
    assert "Gift buyers at weekend markets." not in after and "Buyers ask for refills." not in after
    assert "Two rivals publish prices." not in after            # a section's list was the author's note too


def test_with_no_author_the_report_reads_as_it_did():
    result = {**_context(), author.KEY: author._envelope({"available": False, "reason": "no usable answer"})}
    assert render_html(Report(type="example", result=result, sections=None)) == _report(False)


def test_the_author_is_no_step_of_the_workflow_and_a_research_section_is_never_handed_the_verdict():
    import pytest

    from packs.market_research_next import build_report_type, contracts

    # It writes after the last check has read the notes (customer_pipeline), so the
    # workflow that makes the notes does not run it.
    assert [s.key for s in build_report_type(compose_model=Writer()).sections({"description": "x"})][-1] == "composition"
    assert author.KEY not in contracts.task_contracts((), compose=True)
    with pytest.raises(ValueError):
        # Whatever else is wrong with this input, a research section is never given it.
        contracts.validate_section_input("pricing", {"prep": {}, "composition": _context()["composition"]})


def test_the_author_writes_every_customer_report_unless_switched_off(monkeypatch):
    # Phase 2 (docs/treadle/PHASE2_DESIGN_2026-12-12.md): on by default since step 10, with
    # one switch to turn it off, read as tiering reads LLM_TIERING.
    monkeypatch.setenv("TREADLE_PREP_MODEL", "claude-opus-5-5")
    monkeypatch.delenv("TREADLE_AUTHOR", raising=False)
    assert author.chosen() is not None
    for on in ("1", "on", "yes", ""):
        monkeypatch.setenv("TREADLE_AUTHOR", on)
        assert author.chosen() is not None, on
    for off in ("0", "off", "OFF", "false", "no", " no "):
        monkeypatch.setenv("TREADLE_AUTHOR", off)
        assert author.chosen() is None, off


CLAIM = "The largest rival nearby charges 64 a visit and holds nine hundred reviews."
KEPT = "Two rivals nearby publish what they charge, and both sell single visits."
OVERREACH = "Every one of the founder's regulars has already paid for a second visit in advance."


def research_with_a_claim(key, context, *, issues=()):
    from treadle.execution_limits import charge_model_call

    charge_model_call()
    return {"title": key, "narrative": f"{KEPT} {CLAIM}", "findings": [], "assumptions": [],
            "uncertainties": [], "metrics": {}}


class Check:
    """The last check: strikes each of its quotes wherever it is asked to read one."""

    def __init__(self, *quotes):
        self.quotes, self.asked = quotes, []

    def __call__(self, *, system: str, user: str) -> dict:
        ask = json.loads(user)
        self.asked.append(ask)
        return {"strike": [{"quote": q, "kind": "unsourced", "why": "nothing kept says so"}
                           for q in self.quotes if q in ask["text"]]}


def _run(**kwargs):
    import test_treadle_compose as composing_tests
    import test_treadle_customer_pipeline as fixture
    from copy import deepcopy
    from packs.market_research_next.customer_pipeline import run_customer_pipeline

    return run_customer_pipeline(
        fixture.DESCRIPTION, intake=deepcopy(fixture.INTAKE), analysis=False, prep_model=fixture.fixture_prep_model,
        business_model=fixture.fixture_business_model, research=kwargs.pop("research", fixture.fixture_research),
        review=fixture.clean_review, compose_model=Writer(composing_tests._answer()), **kwargs)


def test_a_whole_run_with_the_author_on_stores_its_body_and_prints_as_it_did_without():
    from packs.market_research_next.customer_pipeline import customer_report

    result = _run(author_model=Writer(_answer()))
    stored = result["_treadle"]["result"]
    assert stored[author.KEY]["data"]["available"] and set(stored[author.KEY]["data"]["parts"]) == set(author.PARTS)
    assert result["_treadle"]["execution"]["author"]["available"] is True
    # This fixture's venture has no name, so its cover is refused with or without the
    # author: what matters here is that the author's text adds nothing print refuses.
    plain = _run()
    assert author.KEY not in plain["_treadle"]["result"]
    assert result["_treadle_status"] == "complete" and result["_print"] == plain["_print"]
    html = render_html(customer_report(result))
    body = html[html.index('<h2 id="your_business">'):html.index('<h2 id="unknowns">')]
    assert "steady interest among the people" in body and "danger" not in body      # the notes are not the reader's text
    assert "danger" in html[html.index('<h2 id="appendix">'):]     # the simulated views are not the author's, and stay


# --- found by the first real run, 2026-12-08: the last check took 14 of the author's 123
# sentences. Six were copied from notes the check went on to cut for the same reason: the
# author had written first. Now each text is checked against what it was written from, in
# order: the notes against what the run kept, then the author's text against the notes.
def test_the_author_writes_from_notes_the_last_check_has_already_read():
    writer, check = Writer(_answer()), Check(CLAIM)
    result = _run(research=research_with_a_claim, author_model=writer, audit_model=check)
    given = json.dumps(writer.calls[0]["notes"])
    assert CLAIM not in given and KEPT in given
    assert CLAIM not in json.dumps(result["_treadle"]["result"])


def test_the_authors_text_is_read_once_against_exactly_what_the_author_was_given():
    words = _answer()["parts"]["customers"]
    # The struck sentence goes back once (test_treadle_author_rewrite.py) and is written the
    # same way again: it goes.
    writer = Writer(_answer(customers=f"{words} {OVERREACH}"), {"parts": {"customers": f"{words} {OVERREACH}"}})
    check = Check(OVERREACH)
    result = _run(research=research_with_a_claim, author_model=writer, audit_model=check)
    part = result["_treadle"]["result"][author.KEY]["data"]["parts"]["customers"]
    assert OVERREACH not in part and "steady interest" in part
    first = next(ask for ask in check.asked if "notes" in ask)
    assert first["notes"] == writer.calls[0]["notes"] and OVERREACH in first["text"]
    assert KEPT not in first["text"]                       # the notes are what it is read against, not read again
    record = result["_treadle"]["execution"]["author"]
    assert record["removed"] == 1 and record["check"]["struck"][0]["quote"] == OVERREACH
    assert record["rewrite"]["accepted"] == ["customers"] and "failed" not in record["rewrite"]
    # The notes' own check keeps its own record, and no reading of the notes saw the author.
    assert result["_treadle"]["execution"]["audit"]["removed"] == 0


def test_an_author_whose_text_stops_the_report_printing_is_left_out(monkeypatch):
    from packs.market_research_next import audit
    from treadle.run import Report

    report = Report(type="t", result=_context(), sections=None)
    monkeypatch.setattr(audit, "_prints", lambda r: author.KEY not in r.result)
    after = author.added(report, Writer(_answer()))
    assert author.KEY not in after.result and after.execution["author"]["withheld"] is True
    assert author.added(report, None) is report


# --- found by the first real run, 2026-12-08: the body was accepted and then print refused
# the report, because the author had copied an engine's note into its text.
def test_text_the_printed_report_would_refuse_is_sent_back_before_it_is_accepted():
    leaked = _answer(customers="The search found one community, though a community archive lookup failed, so the list may be "
                               "incomplete. " + _answer()["parts"]["customers"])
    writer = Writer(leaked, _answer())
    data = author.produce(_context(), model=writer)["data"]
    assert data["available"] and "archive lookup failed" not in json.dumps(data["parts"])
    assert "printed report refuses" in writer.calls[1]["previous_answer_rejected"]
    # Sent back and written the same way again: that sentence is left out, the part stands.
    data = author.produce(_context(), model=Writer(leaked, leaked))["data"]
    assert data["salvaged"] and "archive lookup failed" not in data["parts"]["customers"]
    assert "steady interest" in data["parts"]["customers"]


def test_the_verdict_is_held_to_the_printed_reports_rules_too():
    import pytest

    from packs.market_research_next import compose

    with pytest.raises(ValueError, match="printed report refuses"):
        compose._checked("headline", "Worth testing, though an archive lookup failed along the way.", _allowed(), None)
    assert compose._kept("Demand is unproven. An archive lookup failed here.", _allowed(), None) == "Demand is unproven."


def _allowed():
    from packs.market_research_next.analysis import number_guard

    return number_guard.Allowed(set(), set())


def test_what_the_check_and_the_author_spent_is_kept_with_the_run():
    # The workflow's receipt counts the sections' calls. These two run after it, and until
    # now no run said what they had cost.
    from treadle.llm import get_usage

    class Paid(Writer):
        def __call__(self, *, system: str, user: str) -> dict:
            get_usage().add("claude-opus-5-5", 1000, 200)
            return super().__call__(system=system, user=user)

    class PaidCheck(Check):
        def __call__(self, *, system: str, user: str) -> dict:
            get_usage().add("claude-opus-5-5", 500, 50)
            return super().__call__(system=system, user=user)

    done = _run(research=research_with_a_claim, author_model=Paid(_answer()), audit_model=PaidCheck())["_treadle"]["execution"]
    assert done["author"]["spent"] == {"calls": 2, "input_tokens": 1500, "output_tokens": 250,
                                       "usd": done["author"]["spent"]["usd"]} and done["author"]["spent"]["usd"] > 0
    assert done["audit"]["spent"]["calls"] >= 1 and done["audit"]["spent"]["input_tokens"] == 500 * done["audit"]["spent"]["calls"]
    assert "spent" not in _run()["_treadle"]["execution"].get("audit", {})          # nothing paid, nothing claimed


# --- found by the free replay of the real run under the new order, 2026-12-08
def test_the_author_is_given_the_plan_and_the_steps_printed_beside_its_text():
    # Given the verdict's reasons and not its plan, the author told the founder to ask one
    # pool where the 90-day plan printed under it said to ask all three.
    context = _context()
    context["composition"]["data"].update(
        first_90_days={"weeks": [{"when": "Weeks 1 to 4", "what": "Ask every market for a stall."}]},
        how_to_find_out={"steps": [{"what": "Whether buyers return", "how": "Offer a refill card."}]},
        figures_to_check=["A list code keeps: not the author's."])
    verdict = author.payload(context)["verdict"]
    assert "Ask every market for a stall." in json.dumps(verdict) and "Offer a refill card." in json.dumps(verdict)
    assert "figures_to_check" not in verdict and "available" not in verdict


def test_a_note_the_engine_wrote_about_its_own_pass_is_not_given_to_the_author():
    # The layout already leaves these out of what a reader is shown (document._engine_note).
    # Handed one, the author reworded it past the printed report's own rule.
    from packs.market_research_next.analysis.community_discovery import ARCHIVE_FAILED

    context = _context()
    context["customer_voice"] = {**context["customer_voice"], "uncertainties": [ARCHIVE_FAILED, "No buyer was asked about refills."]}
    notes = author.payload(context)["notes"]["customer_voice"]
    assert notes["uncertainties"] == ["No buyer was asked about refills."]
