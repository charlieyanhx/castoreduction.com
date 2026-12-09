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


def test_a_reader_that_cannot_be_reached_leaves_no_record_and_the_founder_is_asked_to_tick():
    session = _session()
    assert intake.read_reach(session, model=Model(None))["available"] is False
    assert "reach" not in intake.intake_record(session)
    assert [q["key"] for q in intake.reach_payload(session)["questions"]] == ["reach"]


def test_a_survey_from_before_the_founders_own_words_were_kept_is_not_read():
    session = {"survey_version": "2026-01", "extracted": {"delivery_mode": "in person"}}
    assert intake.read_reach(session, model=Model()) is None


# --- shown back, corrected by ticks, and held until an open question is answered
UNPLACED = {"ways": [READ["ways"][0], {"moves": "goods", "where": None, "names": [], "when": "now", "buyers": "business",
                                      "present": "residents", "said": "£45 a class", "field": "business_model"}],
            "sells": "woodturning classes"}
TICKED = [{"moves": "customer", "where": "point", "names": ["Ludlow"], "km": 12.9, "unit": "mi"},
          {"moves": "goods", "where": "country", "names": ["UK"], "buyers": "business"}]


def test_the_reading_is_shown_back_with_what_is_still_to_be_answered():
    session = _session()
    intake.read_reach(session, model=Model())
    shown = intake.reach_payload(session)
    assert shown["available"] and not shown["questions"] and shown["sells"] == "woodturning classes"
    assert shown["lines"][0] == {"what": "Customers come to you", "read": "at Ludlow, from about 8 miles around",
                                 "said": "At the workshop for now"}
    assert shown["lines"][1]["what"].startswith("Later, not yet")
    asked = _session()
    intake.read_reach(asked, model=Model(UNPLACED))
    assert [q["key"] for q in intake.reach_payload(asked)["questions"]] == ["reach"]


def test_ticks_are_the_founders_own_answer_and_stand_over_any_reading():
    session = _session()
    intake.read_reach(session, model=Model(UNPLACED))
    shown = intake.set_reach(session, TICKED)
    assert shown["ticked"] and not shown["questions"]
    record = intake.intake_record(session)["reach"]
    assert [(w["moves"], w["where"], w["source"]) for w in record["ways"]] == [
        ("customer", "point", "ticked"), ("goods", "country", "ticked")]
    assert record["sells"] == "woodturning classes"             # what was read and not corrected is kept
    # A later change to the words does not undo what the founder ticked.
    intake.apply_form_answers(session, {**ANSWERS, "geography": "Workshop in Ludlow, near the castle."})
    assert intake.intake_record(session)["reach"]["ways"][1]["where"] == "country"
    with pytest.raises(ValueError, match="names no place"):
        intake.set_reach(session, [{"moves": "customer", "where": "point", "names": []}])
    with pytest.raises(ValueError, match="at least one way"):
        intake.set_reach(session, [])


def _surveyed(monkeypatch, answer):
    from fastapi.testclient import TestClient
    import api as api_mod
    from packs.market_research_next import reach_reader

    monkeypatch.setattr(reach_reader, "gemini_model", Model(answer))
    client = TestClient(api_mod.app)
    sid = intake.start_session(owner_id=client.get("/auth/me").json()["owner"])["session_id"]
    full = {**{k: "not sure yet" for k in ("status_quo", "monthly_cost_estimate", "customer_evidence", "named_competitors",
                                           "success_target", "service_capacity", "scalability", "acquisition_channels",
                                           "unit_economics", "fixed_costs", "constraints")}, **ANSWERS}
    shown = client.post(f"/intake/{sid}/form", json={"answers": full, "survey_version": "2026-10"}).json()
    return client, sid, shown


def test_the_review_page_is_sent_the_reading_and_a_report_waits_for_an_open_question(monkeypatch):
    client, sid, shown = _surveyed(monkeypatch, UNPLACED)
    assert [q["key"] for q in shown["reach"]["questions"]] == ["reach"]
    assert client.get(f"/intake/{sid}/form").json()["reach"]["lines"]
    refused = client.post(f"/intake/{sid}/confirm", json={"commit": False})
    assert refused.status_code == 409 and refused.json()["detail"]["open"] == ["reach"]
    assert "how the business reaches its customers" in refused.json()["detail"]["message"]
    saved = client.post(f"/intake/{sid}/reach", json={"ways": TICKED})
    assert saved.status_code == 200 and saved.json()["reach"]["ticked"] and not saved.json()["reach"]["questions"]
    assert client.post(f"/intake/{sid}/confirm", json={"commit": False}).status_code == 200
    bad = client.post(f"/intake/{sid}/reach", json={"ways": [{"moves": "customer", "where": "point", "names": []}]})
    assert bad.status_code == 400 and "names no place" in bad.json()["detail"]


def test_a_clear_reading_holds_nothing_up_and_with_no_reading_the_founder_ticks(monkeypatch):
    client, sid, shown = _surveyed(monkeypatch, READ)
    assert shown["reach"]["available"] and not shown["reach"]["questions"]
    assert client.post(f"/intake/{sid}/confirm", json={"commit": False}).status_code == 200
    # No reader could be reached. Nothing reads the founder's sentences any more, so a
    # report with no record would look nowhere near them: they are asked to tick, which
    # needs no reader.
    client, sid, shown = _surveyed(monkeypatch, None)
    assert [q["key"] for q in shown["reach"]["questions"]] == ["reach"] and not shown["reach"]["lines"]
    assert client.post(f"/intake/{sid}/confirm", json={"commit": False}).status_code == 409
    assert client.post(f"/intake/{sid}/reach", json={"ways": TICKED}).status_code == 200
    assert client.post(f"/intake/{sid}/confirm", json={"commit": False}).status_code == 200


def test_a_way_with_no_place_is_sent_to_the_page_to_be_placed_and_cannot_be_saved_without_one(monkeypatch):
    # Found by walking the page, 2026-12-08: the editor was filled with the placed ways
    # only, so saving what was on the page "answered" the question and dropped the way the
    # question was about.
    session = _session()
    intake.read_reach(session, model=Model(UNPLACED))
    shown = intake.reach_payload(session)
    assert [(w["moves"], w.get("where")) for w in shown["ways"]] == [("customer", "point"), ("goods", None)]
    with pytest.raises(ValueError, match="where"):
        intake.set_reach(session, shown["ways"])            # sent back as it came: not an answer
    assert not session.get("reach_ticked")
