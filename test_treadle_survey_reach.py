"""The survey reads how the business reaches its customers once, keeps it with the answers
it was read from, and hands it to the run (intake.read_reach, reach.py)."""
from __future__ import annotations

import pytest

import intake
from packs.market_research_next import reach

ANSWERS = {"business_model": "£45 a class.", "delivery_mode": "At the workshop for now. Perhaps kits by post next year.",
           "geography": "Workshop in Ludlow, people come from about 8 miles around."}
DESCRIPTION = "Weekend woodturning classes in a small workshop."
READ = {"ways": [
    {"moves": "customer", "where": "point", "names": ["Ludlow"], "distance": {"amount": 8, "unit": "miles"},
     "when": "now", "buyers": "public", "present": "residents", "said": "At the workshop for now", "field": "delivery_mode"},
    {"moves": "goods", "where": None, "names": [], "when": "planned", "buyers": "public", "present": "residents",
     "said": "Perhaps kits by post next year", "field": "delivery_mode"}],
    "sells": "woodturning classes", "currency": "GBP", "country": "GB"}


@pytest.fixture(autouse=True)
def isolated_survey_database(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBS_DB_PATH", str(tmp_path / "survey.sqlite"))


class Model:
    def __init__(self, answer=READ):
        self.answer, self.calls = answer, 0

    def __call__(self, system, user):
        self.calls += 1
        return self.answer


def _session(answers=ANSWERS):
    session = {"survey_version": "2026-10", "extracted": {}, "original_description": DESCRIPTION}
    intake.apply_form_answers(session, answers)
    return session


def test_the_answers_are_read_once_and_the_record_rides_with_the_run():
    session, model = _session(), Model()
    intake.read_reach(session, model=model)
    intake.read_reach(session, model=model)
    assert model.calls == 1                                   # the same words are not sent twice
    record = intake.intake_record(session)
    found = reach.accepted(record["reach"], {"description": DESCRIPTION, **record["facts"]})
    assert [(w.moves, w.where, w.names, round(w.km, 1), w.unit) for w in found.ways] == [
        ("customer", "point", ("Ludlow",), 12.9, "mi")]
    assert [w.moves for w in found.planned()] == ["goods"] and found.sells == "woodturning classes"
    # And a tool reading the run's context finds it there.
    context = {"prep": {"venture": {"customer_inputs": {"description": DESCRIPTION, "intake": record}}}}
    assert reach.of(context).channel() == "in_person"


def test_a_changed_answer_is_read_again_and_the_old_reading_never_rides_on():
    session, model = _session(), Model()
    intake.read_reach(session, model=model)
    intake.apply_form_answers(session, {**ANSWERS, "geography": "Workshop in Bridgnorth."})
    # Changed and not yet read again: the reading of the old words is not the record.
    assert "reach" not in intake.intake_record(session)
    intake.read_reach(session, model=model)
    assert model.calls == 2


def test_a_reader_that_cannot_be_reached_leaves_no_record_and_the_survey_stands():
    session = _session()
    assert intake.read_reach(session, model=Model(None))["available"] is False
    assert "reach" not in intake.intake_record(session)


def test_a_survey_from_before_the_founders_own_words_were_kept_is_not_read():
    session = {"survey_version": "2026-01", "extracted": {"delivery_mode": "in person"}}
    assert intake.read_reach(session, model=Model()) is None
