"""One author for the report's body (packs/market_research_next/author.py): it writes a
text for each part from the notes, the figures and the verdict; every number it writes is
one it was given; and where it has no usable answer the report reads as it did before."""
from __future__ import annotations

import json

from packs.market_research_next import author
from packs.market_research_next.render import render_html
from treadle.run import Report

NOTE = {"findings": [], "assumptions": [], "uncertainties": [], "metrics": {}}


def _context() -> dict:
    return {"prep": {"venture": {"customer_inputs": {"intake": {"facts": {
                "business_model": "Retail $34 a candle, sold at markets.",
                "unit_economics": "Wax and jar cost about $10 a candle.",
                "fixed_costs": "Studio $1,800 a month, insurance $95 a month."}}}}},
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


def test_the_author_runs_last_after_the_verdict_and_only_where_a_model_is_named_for_it():
    from packs.market_research_next import build_report_type

    plain = [s.key for s in build_report_type(compose_model=Writer()).sections({"description": "x"})]
    assert plain[-1] == "composition" and author.KEY not in plain
    pack = build_report_type(compose_model=Writer(), author_model=Writer())
    nodes = pack.sections({"description": "x"})
    assert [n.key for n in nodes][-2:] == ["composition", author.KEY]
    assert "composition" in nodes[-1].optional and nodes[-1].consumes == ("prep",)
    # And no author without a verdict to write back from.
    assert author.KEY not in [s.key for s in build_report_type(compose=False, author_model=Writer()).sections({"description": "x"})]


def test_only_the_author_may_be_handed_the_verdict():
    import pytest

    from packs.market_research_next import contracts

    verdict = {"composition": _context()["composition"]}
    with pytest.raises(ValueError):
        # Whatever else is wrong with this input, a research section is never given it.
        contracts.validate_section_input("pricing", {"prep": {}, **verdict})
    assert author.KEY in contracts.task_contracts((), compose=True, author=True)
    assert author.KEY not in contracts.task_contracts((), compose=True)


def test_a_customer_run_gets_the_author_only_when_it_is_switched_on(monkeypatch):
    import pytest

    import packs.market_research_next.customer_pipeline as pipeline

    def build_seen(switch):
        seen = {}

        def capture(**kwargs):
            seen.update(kwargs)
            raise RuntimeError("stop after the build")

        monkeypatch.setattr(pipeline, "validate_customer_pipeline_config", lambda: None)
        monkeypatch.setattr(pipeline, "build_report_type", capture)
        monkeypatch.setenv("TREADLE_PREP_MODEL", "claude-opus-5-5")
        monkeypatch.setenv("TREADLE_AUTHOR", switch)
        with pytest.raises(RuntimeError, match="stop after the build"):
            pipeline.run_customer_pipeline("A van that cleans carpets in Bath.")
        return seen

    assert build_seen("")["author_model"] is None            # a second paid pass is asked for, never assumed
    assert build_seen("1")["author_model"] is not None


def test_a_whole_run_with_the_author_on_stores_its_body_and_prints_as_it_did_without():
    import test_treadle_compose as composing_tests
    import test_treadle_customer_pipeline as pipeline_tests
    from packs.market_research_next.customer_pipeline import customer_report

    result = pipeline_tests.run_fixture(compose_model=Writer(composing_tests._answer()), author_model=Writer(_answer()))
    stored = result["_treadle"]["result"]
    assert stored[author.KEY]["data"]["available"] and set(stored[author.KEY]["data"]["parts"]) == set(author.PARTS)
    states = {v["key"]: v["status"] for v in result["_treadle"]["sections"]["sections"]}
    assert states[author.KEY] == "ok" and states["composition"] == "ok"
    # This fixture's venture has no name, so its cover is refused with or without the
    # author: what matters here is that the author's text adds nothing print refuses.
    plain = pipeline_tests.run_fixture(compose_model=Writer(composing_tests._answer()))
    assert result["_treadle_status"] == "complete" and result["_print"] == plain["_print"]
    html = render_html(customer_report(result))
    body = html[html.index('<h2 id="your_business">'):html.index('<h2 id="unknowns">')]
    assert "steady interest among the people" in body and "danger" not in body      # the notes are not the reader's text
    assert "danger" in html[html.index('<h2 id="appendix">'):]     # the simulated views are not the author's, and stay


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
