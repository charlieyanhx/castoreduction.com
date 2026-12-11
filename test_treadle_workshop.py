"""The workshop on a new report: the analyst reads the printed report, a rewrite recomposes
the verdict and plans with the founder's notes, and a re-run starts a new report from the
corrected survey answers, paid from the report's pool.

No model is called: the analyst, the composing pass and the run are stand-ins.
"""
from __future__ import annotations

import dataclasses
import gzip
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from packs.market_research_next import compose
from packs.market_research_next.customer_pipeline import customer_report, serialize_customer_report
from treadle.run import Report

FIXTURES = Path(__file__).resolve().parent / "tests" / "treadle" / "print" / "fixtures"
DESCRIPTION = "A neighbourhood coffee shop in Portland selling espresso and pastries to commuters."
INTAKE = {"confirmed": True, "facts": {"geography": "Portland, Oregon", "business_model": "Coffee sold per cup"},
          "unknowns": ["fixed_costs", "constraints"], "unanswered": ["fixed_costs", "constraints"]}


def _report() -> Report:
    raw = json.loads(gzip.open(FIXTURES / "coffee-shop-portland.json.gz", "rt", encoding="utf-8").read())
    raw.pop("fixture")
    for key in ("stale", "disclosures", "open_inputs"):
        raw[key] = tuple(raw.get(key) or ())
    return Report(**raw)


def _result() -> dict:
    return serialize_customer_report(_report())


def _composition(**data) -> dict:
    base = {"available": True, "verdict": "Test before committing", "headline": "A new headline.",
            "rationale": "", "deciding_question": "", "figures_to_check": [], "short_answer": "Rewritten.",
            "how_to_find_out": [], "first_90_days": None, "estimate": None, "written_by": "stub"}
    return {"title": compose.LABEL, "narrative": "Rewritten.", "findings": [], "assumptions": [],
            "uncertainties": [], "metrics": {}, "data": {**base, **data}}


@pytest.fixture
def workshop(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBS_DB_PATH", str(tmp_path / "jobs.sqlite"))
    monkeypatch.setenv("HTTP_CACHE_PATH", str(tmp_path / "http.sqlite"))
    monkeypatch.setenv("CASTOR_ENV", "production")
    monkeypatch.setenv("SESSION_SECRET", "test-treadle-workshop-owner")
    import cache
    import jobs
    monkeypatch.setattr(cache, "DB", tmp_path / "cache.sqlite")
    jobs._reset_for_tests()
    import api
    client = TestClient(api.app, base_url="https://testserver")
    owner = client.get("/auth/me").json()["owner"]
    result = _result()

    def seed():
        jid = jobs.create("plan", {"description": DESCRIPTION, "pipeline": "treadle", "intake": INTAKE},
                          owner_id=owner)
        jobs.update(jid, state="complete", result=result)
        return jid

    yield client, seed
    client.close()
    jobs._reset_for_tests()


# ------------------------------------------------------------------------------ pure parts
def test_a_correction_replaces_the_answer_and_is_no_longer_unknown():
    from routes.jobs import corrected_intake

    out = corrected_intake(INTAKE, {"geography": "Seattle", "fixed_costs": "Rent 2,000 a month"})
    assert out["facts"] == {"geography": "Seattle", "business_model": "Coffee sold per cup",
                            "fixed_costs": "Rent 2,000 a month"}
    assert out["unknowns"] == ["constraints"] and out["unanswered"] == ["constraints"]
    assert INTAKE["facts"]["geography"] == "Portland, Oregon"          # not mutated
    assert corrected_intake(INTAKE, {}) is INTAKE


def test_notes_reach_the_composing_pass_but_their_numbers_do_not():
    report = _report()
    seen = []

    def writer(system, user):
        seen.append((system, json.loads(user)))
        old = report.result["composition"]["data"]
        # Clean words with no verdict of their own (code chooses it now), so the only fault
        # left is the number that came from the note.
        return {k: old.get(k) for k in ("figures_to_check", "how_to_find_out", "first_90_days")} | {
            "headline": "Weekday trade is not yet measured.", "rationale": "Weekday trade is unknown.",
            "deciding_question": "Whether weekday trade matches the weekend.", "market_estimate": None,
            "short_answer": "The founder puts rent at 7777 a month."}

    out = compose.produce(dict(report.result), model=writer, notes="(1) Rent is 7777 a month.")
    system, body = seen[0]
    assert "founder_notes" in body and "7777" in body["founder_notes"]
    assert "founder_notes are the founder's remarks" in system
    # The number came only from the note, so the answer is asked for again; in the end the
    # sentence carrying it is dropped, and the number never reaches the report.
    from packs.market_research_next import compose as composing
    shown = {k: v for k, v in out["data"].items() if k not in ("rejections", "salvaged", "detail")}
    assert len(seen) == composing.ATTEMPTS and "7777" not in json.dumps(shown)
    # Sent back for that number each time: the record of why says so, and is never printed.
    assert all("7777" in why for why in out["data"]["rejections"])


def test_no_notes_leaves_the_composing_prompt_as_it_was():
    seen = []
    compose.produce(dict(_report().result), model=lambda system, user: seen.append((system, user)) or {})
    assert "founder_notes" not in seen[0][0] and "founder_notes" not in json.loads(seen[0][1])


def test_a_recomposition_keeps_the_previous_one_and_never_mutates():
    from report.rewrite_treadle import HISTORY, recompose

    result = _result()
    before = json.dumps(result, sort_keys=True)
    with patch.object(compose, "produce", return_value=_composition()) as produce:
        out = recompose(result, "(1) Lead with the lease.", "Founder: shorter plan please")
    assert json.dumps(result, sort_keys=True) == before
    assert not out.withheld and out.receipt["verdict"] == "Test before committing"
    assert "Lead with the lease" in produce.call_args.kwargs["notes"]
    assert "shorter plan" in produce.call_args.kwargs["notes"]
    assert customer_report(out.result).result["composition"]["data"]["headline"] == "A new headline."
    assert out.result[HISTORY][0] == result["_treadle"]["result"]["composition"]
    # Every research section is the one it was.
    for key, value in result["_treadle"]["result"].items():
        if key != "composition":
            assert out.result["_treadle"]["result"][key] == value


def test_an_unwritten_composition_is_withheld():
    from report.rewrite_treadle import recompose

    with patch.object(compose, "produce", return_value=_composition(available=False)):
        out = recompose(_result(), "(1) A note.", "")
    assert out.withheld and out.result is None


def test_the_analyst_links_exhibits_and_keeps_no_dead_citations():
    from report import workshop_treadle

    def call(*_a, **_k):
        return SimpleNamespace(text="Break-even is in [Exhibit 2].", model="m", stop_reason="end",
                               in_tok=1, out_tok=1, cache_read=0, cache_write=0)
    with patch("llm.cost_usd", return_value=0.0):
        out = workshop_treadle.answer("Exhibit 2: Break-even\n", "", [], [], "When?", call=call)
    assert out["citations"] == [] and not out["refused"]


# ------------------------------------------------------------------------------ the routes
def _enabled():
    return patch("llm.backend_configured", return_value=True), \
        patch("llm.paid_backend_allowed", return_value=True)


def test_the_page_carries_the_workshop_with_every_survey_question(workshop):
    client, seed = workshop
    jid = seed()
    page = client.get(f"/jobs/{jid}/report.html").text
    assert 'class="ws no-print"' in page and "/workshop.js" in page
    assert 'kind: "treadle"' in page
    assert '"geography": "NW 23rd Avenue, Portland' in page
    assert '"geography": "Location"' in page


def test_the_pool_opens_and_a_chat_turn_reads_the_report(workshop):
    client, seed = workshop
    jid = seed()
    st = client.get(f"/jobs/{jid}/iteration").json()
    assert st["workshop"]["balance"] == 10                  # a free report's included credits
    a, b = _enabled()
    with a, b, patch("report.workshop_treadle.answer",
                     return_value={"text": "See [Exhibit 1].", "citations": [], "refused": False,
                                   "usd": 0.01}) as answer:
        r = client.post(f"/jobs/{jid}/chat", json={"message": "What decides it?"})
    assert r.status_code == 200, r.text
    assert r.json()["balance"] == 9
    report_text = answer.call_args.args[0]
    assert "Exhibit 1:" in report_text and "## Part 1:" in report_text
    assert answer.call_args.args[1] == DESCRIPTION


def test_a_partial_report_can_be_asked_about(workshop):
    # e2e 2026-11-23: a partial report's chat answered 409 "state=error" while its pool,
    # credits and re-run were offered on the same page.
    client, seed = workshop
    import jobs
    jid = seed()
    jobs.update(jid, state="error", error="CustomerPipelineIncomplete: Some sections could not be finished.",
                result={**jobs.get(jid)["result"], "_treadle_status": "incomplete"})
    assert client.get(f"/jobs/{jid}/iteration").json()["workshop"]["balance"] == 10
    a, b = _enabled()
    with a, b, patch("report.workshop_treadle.answer",
                     return_value={"text": "See [Exhibit 1].", "citations": [], "refused": False,
                                   "usd": 0.01}):
        r = client.post(f"/jobs/{jid}/chat", json={"message": "What decides it?"})
    assert r.status_code == 200, r.text
    assert "state=" not in r.text


def test_a_rewrite_recomposes_and_refunds_when_withheld(workshop):
    client, seed = workshop
    jid = seed()
    client.get(f"/jobs/{jid}/iteration")
    assert client.post(f"/jobs/{jid}/rewrite", json={}).status_code == 422   # nothing to go on
    client.post(f"/jobs/{jid}/notes", json={"section": "Summary", "quote": "", "comment": "Stress the lease."})
    with patch.object(compose, "produce", return_value=_composition(available=False)):
        r = client.post(f"/jobs/{jid}/rewrite", json={})
    assert r.json()["withheld"] and r.json()["balance"] == 10
    with patch.object(compose, "produce", return_value=_composition()):
        r = client.post(f"/jobs/{jid}/rewrite", json={})
    assert r.json()["ok"] and r.json()["balance"] == 0
    import jobs
    stored = customer_report(jobs.get(jid)["result"])
    assert stored.result["composition"]["data"]["headline"] == "A new headline."


def test_a_rerun_starts_a_new_report_from_corrected_answers(workshop):
    client, seed = workshop
    jid = seed()
    import iteration
    iteration.endow(jid, paid=True)                          # 30 credits: enough for a re-run
    from report.rerun_treadle import items
    found = items(customer_report(jobs_result(jid)))
    assumed, asked = found["assumptions"][0], found["questions"][0]
    client.patch(f"/jobs/{jid}/input-edits", json={"field": "geography", "value": "Seattle"})
    client.patch(f"/jobs/{jid}/input-edits", json={"field": assumed["key"], "value": "Open six days a week."})
    client.patch(f"/jobs/{jid}/input-edits", json={"field": asked["key"], "value": "We counted 140 a day."})
    client.post(f"/jobs/{jid}/notes", json={"section": "Summary", "quote": "", "comment": "Rent is higher."})
    with patch("routes.research.launch_report") as launch, \
            patch("packs.market_research_next.customer_pipeline.validate_customer_pipeline_config"):
        r = client.post(f"/jobs/{jid}/revise")
    assert r.status_code == 200, r.text
    new = r.json()["job_id"]
    assert new != jid and r.json()["previous_job_id"] == jid
    _, owner, brief, intake, geo = launch.call_args.args
    assert intake["facts"]["geography"] == "Seattle" and geo is None
    assert brief.startswith(DESCRIPTION) and "Rent is higher." in brief and "geography: Seattle" in brief
    assert f'The report assumed: "{assumed["text"]}" The founder: Open six days a week.' in brief
    assert f'The report asked: "{asked["text"]}" The founder\'s answer: We counted 140 a day.' in brief
    assert "a:" not in brief and "q:" not in brief                  # keys never reach the run
    assert set(intake["facts"]) <= set(__import__("survey_questions").FIELDS)
    assert iteration.balance(new) == 10 and iteration.balance(jid) == 0
    assert iteration.get_state(jid)["revised_to"] == new
    # The new report opened with what moved, and is not endowed again when it is first read.
    iteration.endow(new, paid=False)
    assert iteration.balance(new) == 10
    assert client.get(f"/jobs/{new}/iteration").status_code == 409   # no report yet while it runs
    assert client.post(f"/jobs/{jid}/revise").status_code == 409

    # A run that dies with nothing to read gives it all back.
    launch.call_args.kwargs["failed"](RuntimeError("boom"))
    assert iteration.balance(jid) == 30 and iteration.balance(new) == 0
    assert iteration.get_state(jid)["status"] == "draft"


def jobs_result(jid):
    import jobs
    return jobs.get(jid)["result"]


def test_the_rerun_lists_business_assumptions_and_answerable_questions():
    from report.rerun_treadle import items

    found = items(_report())
    texts = [a["text"] for a in found["assumptions"]]
    assert texts and not any("subreddit" in t.lower() or "Google" in t for t in texts)   # method notes out
    assert len({a["key"] for a in found["assumptions"]}) == len(found["assumptions"])
    questions = found["questions"]
    assert questions and all(q["key"].startswith("q:") for q in questions)
    firsts = [bool(q["how"]) for q in questions]
    assert firsts == sorted(firsts, reverse=True)                  # the ones with a step lead


def test_a_long_correction_is_refused(workshop):
    client, seed = workshop
    jid = seed()
    r = client.patch(f"/jobs/{jid}/input-edits", json={"field": "geography", "value": "x" * 2001})
    assert r.status_code == 422


def test_a_rerun_needs_the_credits(workshop):
    client, seed = workshop
    jid = seed()
    with patch("routes.research.launch_report", side_effect=AssertionError("ran")), \
            patch("packs.market_research_next.customer_pipeline.validate_customer_pipeline_config"):
        r = client.post(f"/jobs/{jid}/revise")
    assert r.status_code == 402 and r.json()["cost"] == 20 and r.json()["balance"] == 10
