"""The survey reads the founder's numbers once, keeps them on the record the run receives,
shows them back, and takes corrections in the founder's words."""
from __future__ import annotations

import pytest

import intake
from packs.market_research_next import quantity_reader as qr
from packs.market_research_next.analysis import economics
from packs.market_research_next.quantity import founder_numbers

ANSWERS = {
    "status_quo": "they book a chain hotel out by the ring road",
    "monthly_cost_estimate": "about £1,300 a month all told",
    "customer_evidence": "a dozen friends of friends have stayed and said they'd come back",
    "named_competitors": "the two B&Bs on Fore Street",
    "success_target": "want £6k a month coming in by next summer",
    "business_model": "£30 a night per guest, that's what people pay, all in.",
    "delivery_mode": "in person",
    "geography": "the harbour end of town, walking distance of the quay",
    "service_capacity": "8 beds, open friday to sunday, so about 400 guest nights a month max",
    "scalability": "could open the attic room, that's two more beds",
    "acquisition_channels": "the booking sites and a sign on the quay",
    "unit_economics": "linen and breakfast maybe £6 a guest",
    "fixed_costs": "rent £1,200 a month, insurance £600 a year, council tax I don't know yet",
    "constraints": "the council wants a fire certificate for more than six beds",
}
DESCRIPTION = "A small guesthouse by the harbour, three rooms, open most of the year."
READ = {"quantities": [
    {"kind": "price", "amount": 30, "currency": "GBP", "per": "guest night", "vat": "included",
     "said": "£30 a night per guest", "field": "business_model"},
    {"kind": "unit_cost", "amount": 6, "currency": "GBP", "per": "guest", "said": "linen and breakfast maybe £6 a guest"},
    {"ratio": True, "amount": 1, "unit": "guest", "per": "guest night", "said": "£30 a night per guest"},
    {"kind": "fixed_cost", "amount": 1200, "currency": "GBP", "period": "month", "label": "rent", "said": "rent £1,200 a month"},
    {"kind": "fixed_cost", "amount": 600, "currency": "GBP", "period": "year", "label": "insurance", "said": "insurance £600 a year"},
    {"kind": "capacity", "amount": 400, "of": "guest night", "period": "month", "said": "about 400 guest nights a month max"},
    {"kind": "goal_sales", "amount": 6000, "currency": "GBP", "period": "month", "said": "want £6k a month coming in"},
]}


@pytest.fixture(autouse=True)
def isolated_survey_database(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBS_DB_PATH", str(tmp_path / "survey.sqlite"))


class Model:
    def __init__(self, answer=READ):
        self.answer, self.calls = answer, 0

    def __call__(self, system, user):
        self.calls += 1
        return self.answer


def _session():
    session = {"survey_version": "2026-10", "extracted": {}, "original_description": DESCRIPTION}
    intake.apply_form_answers(session, ANSWERS)
    return session


# --- on the session and in the record
def test_the_reading_is_kept_on_the_session_and_not_repeated_for_the_same_words():
    session, model = _session(), Model()
    first = intake.read_quantities(session, model=model)
    again = intake.read_quantities(session, model=model)
    assert model.calls == 1 and first["read"] == again["read"] == 7
    assert len(session["quantities"]) == 7 and session["quantities_reading"]["available"]


def test_a_changed_answer_is_read_again():
    session, model = _session(), Model()
    intake.read_quantities(session, model=model)
    intake.apply_form_answers(session, {**ANSWERS, "fixed_costs": "rent £1,300 a month"})
    intake.read_quantities(session, model=model)
    assert model.calls == 2


def test_the_record_the_run_receives_carries_the_quantities_and_the_calculator_reads_them():
    session = _session()
    intake.read_quantities(session, model=Model())
    intake.mark_confirmed(session)
    record = session["intake_record"]
    assert len(record["quantities"]) == 7
    # As the run sees it: the brief is copied whole into prep.venture.customer_inputs.
    context = {"prep": {"venture": {"customer_inputs": {"description": session["final_description"],
                                                         "intake": record}}}}
    numbers = founder_numbers(context)
    assert len(numbers.quantities) == 6 and len(numbers.ratios) == 1
    # A price per night per guest: the words alone gave no price at all (2026-12-02).
    assert economics.price(context) == (30.0, "guest-night", "£")
    found = {f["key"]: f for f in economics.figures(context)["figures"]}
    assert found["unit_margin"]["value"] == 24 and found["fixed_costs_month"]["value"] == 1250
    assert found["break_even_month"]["value"] == 53                 # 1,250 / 24 = 52.1
    assert found["capacity_year"]["value"] == 4800


def test_a_correction_is_kept_as_the_founders_words_in_the_record_and_read_again():
    session, model = _session(), Model()
    intake.read_quantities(session, model=model)
    model.answer = {"quantities": [
        {"kind": "price", "amount": 35, "currency": "GBP", "per": "guest night", "said": "£35 a night per guest"}]}
    shown = intake.add_number_corrections(session, ["£35 a night per guest", "  ", 7], model=model)
    # The corrected figure is settled: the words still say £30, and that is not asked again.
    assert not any(q["key"] == "price" for q in shown["questions"])
    assert model.calls == 2 and shown["corrections"] == ["£35 a night per guest"]
    assert any(line["read"].startswith("£35") for line in shown["lines"])
    intake.mark_confirmed(session)
    record = session["intake_record"]
    assert record["facts"]["number_corrections"] == "£35 a night per guest"
    context = {"prep": {"venture": {"customer_inputs": {"intake": record}}}}
    assert economics.price(context)[0] == 35.0


def test_an_unreachable_reader_leaves_the_words_to_be_read_as_before():
    session = _session()
    shown = intake.read_quantities(session, model=Model(None))
    assert shown["available"] is False and session["quantities"] == []
    intake.mark_confirmed(session)
    context = {"prep": {"venture": {"customer_inputs": {"intake": session["intake_record"]}}}}
    assert not founder_numbers(context)
    # The reader is tried again next time rather than the failure being remembered as a reading.
    model = Model()
    intake.read_quantities(session, model=model)
    assert model.calls == 1


# --- the routes
def test_the_form_routes_read_the_numbers_once_both_groups_are_in_and_take_corrections(monkeypatch):
    from fastapi.testclient import TestClient
    import api as api_mod

    model = Model()
    monkeypatch.setattr(qr, "gemini_model", model)
    client = TestClient(api_mod.app)
    owner = client.get("/auth/me").json()["owner"]
    sid = intake.start_session(owner_id=owner)["session_id"]
    r = client.post(f"/intake/{sid}/form", json={"answers": ANSWERS, "survey_version": "2026-10"})
    assert r.status_code == 200, r.text
    numbers = r.json()["numbers"]
    assert numbers and numbers["read"] == 7 and model.calls == 1
    assert {line["what"] for line in numbers["lines"]} >= {"Price", "Fixed costs", "Capacity", "Goal"}
    # Reloading the page does not read again.
    again = client.get(f"/intake/{sid}/form").json()["numbers"]
    assert again["read"] == 7 and model.calls == 1
    # A correction, in the founder's words.
    model.answer = {"quantities": [
        {"kind": "price", "amount": 35, "currency": "GBP", "per": "guest night", "said": "£35 a night per guest"}]}
    r = client.post(f"/intake/{sid}/numbers", json={"corrections": ["£35 a night per guest"]})
    assert r.status_code == 200, r.text
    assert any(line["read"].startswith("£35") for line in r.json()["numbers"]["lines"])
    assert client.post(f"/intake/{sid}/numbers", json={"corrections": 5}).status_code == 400
