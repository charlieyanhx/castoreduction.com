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


#: The same founder with no figure of their own for a month of costs: "about £1,300 a month"
#: agrees with one of two readings of the fixed costs and so settles which (2026-12-08). The
#: tests of what happens when the readers disagree need a founder who has not said.
UNSETTLED = {**ANSWERS, "monthly_cost_estimate": "more than I would like"}


def _session(answers=ANSWERS):
    session = {"survey_version": "2026-10", "extracted": {}, "original_description": DESCRIPTION}
    intake.apply_form_answers(session, answers)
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
    # The reader is tried again later rather than the failure being remembered as a reading,
    # but not on every load of the page.
    model = Model()
    intake.read_quantities(session, model=model)
    assert model.calls == 0
    session["quantities_reading"]["tried_at"] -= 3600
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


# --- review 2026-12-06
def test_a_changed_answer_that_was_not_read_again_does_not_ship_the_old_figures():
    session = _session()
    intake.read_quantities(session, model=Model())
    intake.apply_form_answers(session, {**ANSWERS, "business_model":
                                        "£45 a night per guest in season, £30 a night per guest off season"})
    intake.mark_confirmed(session)                     # the review page's reading never happened
    record = session["intake_record"]
    assert record["quantities"] == []
    context = {"prep": {"venture": {"customer_inputs": {"description": DESCRIPTION, "intake": record}}}}
    assert not founder_numbers(context)


def test_corrections_are_never_dropped_to_make_room_and_a_repeat_is_not_read_again():
    session, model = _session(), Model()
    intake.add_number_corrections(session, ["£35 a night per guest"], model=model)
    intake.add_number_corrections(session, ["£35 a night per guest"], model=model)
    assert model.calls == 1 and session["number_corrections"] == ["£35 a night per guest"]
    session["number_corrections"] = [f"line {i} is £{i}" for i in range(intake._MAX_CORRECTIONS)]
    with pytest.raises(ValueError):
        intake.add_number_corrections(session, ["one more is £5"], model=model)
    assert len(session["number_corrections"]) == intake._MAX_CORRECTIONS


def test_a_session_from_before_the_survey_is_not_read_for_quantities():
    session = {"extracted": {"business_model": "They charge about thirty pounds a night."}}
    model = Model()
    assert intake.read_quantities(session, model=model) is None and model.calls == 0


def test_what_the_readers_disagreed_on_before_a_correction_is_kept_with_the_session():
    missed = {"quantities": [q for q in READ["quantities"] if q.get("label") != "insurance"]}
    session, model = _session(UNSETTLED), Model(missed)
    first = intake.read_quantities(session, model=model)
    assert [q["key"] for q in first["questions"]] == ["fixed_costs"] and session["numbers_asked"] == ["fixed_costs"]
    model.answer = {"quantities": missed["quantities"] + [
        {"kind": "fixed_cost", "amount": 1300, "currency": "GBP", "period": "month", "label": "rent",
         "said": "rent is £1,300 a month"}]}
    after = intake.add_number_corrections(session, ["rent is £1,300 a month"], model=model)
    assert [q["key"] for q in after["questions"]] == ["fixed_costs"]      # one line does not settle the sum


def test_an_answer_typed_into_a_questions_box_is_kept_as_that_figure_and_settles_it(monkeypatch):
    from fastapi.testclient import TestClient
    import api as api_mod

    missed = {"quantities": [q for q in READ["quantities"] if q.get("label") != "insurance"]}
    model = Model(missed)
    monkeypatch.setattr(qr, "gemini_model", model)
    client = TestClient(api_mod.app)
    sid = intake.start_session(owner_id=client.get("/auth/me").json()["owner"])["session_id"]
    first = client.post(f"/intake/{sid}/form", json={"answers": UNSETTLED, "survey_version": "2026-10"}).json()["numbers"]
    assert [q["key"] for q in first["questions"]] == ["fixed_costs"]
    model.answer = {"quantities": missed["quantities"] + [
        {"kind": "fixed_cost", "amount": 1250, "currency": "GBP", "period": "month", "said": "£1,250 a month"}]}
    after = client.post(f"/intake/{sid}/numbers", json={"corrections": [
        {"key": "fixed_costs", "text": "it comes to £1,250 a month"}]}).json()["numbers"]
    assert after["questions"] == [] and after["corrections"] == ["it comes to £1,250 a month"]
    assert any(l["what"] == "Fixed costs" and l["read"].startswith("£1,250") for l in after["lines"])
    session = intake.get_session(sid)
    intake.mark_confirmed(session)
    record = session["intake_record"]
    assert record["facts"]["number_answer_fixed_costs"] == "it comes to £1,250 a month"
    context = {"prep": {"venture": {"customer_inputs": {"description": DESCRIPTION, "intake": record}}}}
    found = {f["key"]: f for f in economics.figures(context)["figures"]}
    assert found["fixed_costs_month"]["value"] == 1250
    # A second answer to the same question takes the first one's place.
    intake.add_number_corrections(session, [{"key": "fixed_costs", "text": "make that £1,300 a month"}], model=Model(missed))
    assert session["number_answers"] == {"fixed_costs": "make that £1,300 a month"}


def test_a_correction_typed_again_is_the_latest_word_once_more():
    session, model = _session(), Model()
    for text in ("rent is £900 a month", "rent is £1,000 a month", "rent is £900 a month"):
        intake.add_number_corrections(session, [text], model=model)
    assert session["number_corrections"] == ["rent is £1,000 a month", "rent is £900 a month"]
    assert model.calls == 3


def test_a_correction_gives_way_when_the_answer_it_corrected_is_changed_again():
    session, model = _session(), Model()
    intake.read_quantities(session, model=model)
    corrected = {"quantities": READ["quantities"] + [
        {"kind": "price", "amount": 45, "currency": "GBP", "per": "guest night", "said": "£45 a night per guest",
         "field": "number_corrections"},
        {"kind": "fixed_cost", "amount": 1300, "currency": "GBP", "period": "month", "label": "rent",
         "said": "rent is £1,300 a month", "field": "number_corrections"}]}
    model.answer = corrected
    intake.add_number_corrections(session, ["actually £45 a night per guest", "rent is £1,300 a month"], model=model)
    assert len(session["number_corrections"]) == 2
    # The founder goes back and changes the price answer itself: that is now the later word
    # on the price; the correction to the rent, an answer they did not touch, stands.
    model.answer = {"quantities": [
        {"kind": "price", "amount": 50, "currency": "GBP", "per": "guest night", "said": "£50 a night per guest"},
        *[q for q in corrected["quantities"] if q.get("kind") != "price"]]}
    intake.apply_form_answers(session, {**ANSWERS, "business_model": "£50 a night per guest, all in."})
    shown = intake.read_quantities(session, model=model)
    assert session["number_corrections"] == ["rent is £1,300 a month"]
    assert any(l["what"] == "Price" and l["read"].startswith("£50") for l in shown["lines"])
    intake.mark_confirmed(session)
    context = {"prep": {"venture": {"customer_inputs": {"description": DESCRIPTION, "intake": session["intake_record"]}}}}
    assert economics.price(context)[0] == 50.0
    assert {f["key"]: f["value"] for f in economics.figures(context)["figures"]}["fixed_costs_month"] == 1350


# --- a check question must be answered before a report starts (the owner's call, 2026-12-07)
MISSED = {"quantities": [q for q in READ["quantities"] if q.get("label") != "insurance"]}


def _surveyed(monkeypatch, model):
    from fastapi.testclient import TestClient
    import api as api_mod

    monkeypatch.setattr(qr, "gemini_model", model)
    client = TestClient(api_mod.app)
    sid = intake.start_session(owner_id=client.get("/auth/me").json()["owner"])["session_id"]
    numbers = client.post(f"/intake/{sid}/form", json={"answers": UNSETTLED, "survey_version": "2026-10"}).json()["numbers"]
    # These tests are about the figures. How customers get it is a question of its own on
    # the same page (test_treadle_survey_reach.py), ticked here so that it is not the one
    # holding the report.
    ticked = client.post(f"/intake/{sid}/reach", json={"country": "GB", "ways": [
        {"moves": "customer", "where": "point", "names": ["the harbour end of town"], "km": 2}]})
    assert ticked.status_code == 200, ticked.text
    return client, sid, numbers


def test_a_report_cannot_start_while_a_check_question_is_open(monkeypatch):
    # The two readers disagree on the fixed costs. Left unanswered, the run used one of
    # the two readings as if it were settled, and the report said nothing of the doubt.
    client, sid, numbers = _surveyed(monkeypatch, Model(MISSED))
    assert [q["key"] for q in numbers["questions"]] == ["fixed_costs"]
    for commit in (False, True):
        refused = client.post(f"/intake/{sid}/confirm", json={"commit": commit})
        assert refused.status_code == 409
        body = refused.json()["detail"]
        assert body["open"] == ["fixed_costs"] and "fixed costs" in body["message"]
    assert not intake.get_session(sid).get("confirmed")           # and the draft is not spent


def test_an_answer_with_a_figure_opens_the_way(monkeypatch):
    model = Model(MISSED)
    client, sid, _ = _surveyed(monkeypatch, model)
    model.answer = {"quantities": MISSED["quantities"] + [
        {"kind": "fixed_cost", "amount": 1250, "currency": "GBP", "period": "month", "said": "£1,250 a month"}]}
    client.post(f"/intake/{sid}/numbers", json={"corrections": [{"key": "fixed_costs", "text": "it comes to £1,250 a month"}]})
    assert client.post(f"/intake/{sid}/confirm", json={"commit": False}).status_code == 200


def test_i_dont_know_yet_is_an_answer_and_the_report_works_out_nothing_from_that_figure(monkeypatch):
    client, sid, _ = _surveyed(monkeypatch, Model(MISSED))
    after = client.post(f"/intake/{sid}/numbers", json={"corrections": [
        {"key": "fixed_costs", "text": "I don't know yet"}]}).json()["numbers"]
    assert after["questions"] == []
    line = next(l for l in after["lines"] if l["what"] == "Fixed costs")
    assert "not known yet" in line["read"].lower()
    confirmed = client.post(f"/intake/{sid}/confirm", json={"commit": False})
    assert confirmed.status_code == 200
    record = confirmed.json()["intake_record"]
    context = {"prep": {"venture": {"customer_inputs": {"description": DESCRIPTION, "intake": record}}}}
    made = {f["key"] for f in economics.figures(context)["figures"]}
    assert "price" in made and not made & {"fixed_costs_month", "break_even_month"}
    from packs.market_research_next.analysis import founder_costs
    assert "not worked out yet" in founder_costs.unknown_costs(context)


def test_an_answer_no_figure_can_be_read_from_leaves_the_question_open(monkeypatch):
    client, sid, _ = _surveyed(monkeypatch, Model(MISSED))
    after = client.post(f"/intake/{sid}/numbers", json={"corrections": [
        {"key": "fixed_costs", "text": "what I said before"}]}).json()["numbers"]
    assert [q["key"] for q in after["questions"]] == ["fixed_costs"]
    assert client.post(f"/intake/{sid}/confirm", json={"commit": False}).status_code == 409


def test_nothing_is_required_of_a_founder_when_the_reader_could_not_be_reached(monkeypatch):
    client, sid, numbers = _surveyed(monkeypatch, Model(None))
    assert not numbers["available"] and numbers["questions"] == []
    assert client.post(f"/intake/{sid}/confirm", json={"commit": False}).status_code == 200


def test_the_other_figures_can_be_declared_not_known_too():
    from packs.market_research_next import quantity
    from packs.market_research_next.analysis import revenue_plan

    def context(**unknown):
        facts = {**ANSWERS, **{quantity.ANSWER_PREFIX + key: text for key, text in unknown.items()}}
        return {"prep": {"venture": {"customer_inputs": {"description": DESCRIPTION, "intake": {
            "facts": facts, "quantities": READ["quantities"]}}}}}

    assert economics.price(context()) is not None and revenue_plan.goal_of(context()) is not None
    assert economics.price(context(price="not sure yet")) is None
    assert economics.unit_cost(context(unit_cost="no idea"), "guest-night", 30) is None
    assert revenue_plan.stated_capacity(context(capacity="I don't know yet"), "guest-night") is None
    assert revenue_plan.goal_of(context(goal="I don’t know")) is None
    assert revenue_plan.plan(context(goal="I don’t know"))["years"] == []
    # A figure typed beside the doubt is a figure: "not sure, about £900 a month" is £900.
    assert not quantity.not_known(context(fixed_costs="not sure, about £900 a month"), "fixed_costs")


def test_a_cost_the_reader_missed_is_asked_and_the_answer_is_the_figure_used():
    # The reader missed the insurance: £1,200 typed. Nothing reads the words a second time
    # to fill it in (one reader per figure), and the founder's "about £1,300 a month all
    # told" does not stand in for it: the amount in the cost answer that no record quotes
    # is asked about.
    session = _session()
    first = intake.read_quantities(session, model=Model(MISSED))
    (asked,) = first["questions"]
    assert asked["key"] == "fixed_costs" and asked["uncovered"]
    assert "rent £1,200 a month, insurance £600 a year" in asked["ask"]
    (line,) = [l for l in first["lines"] if l["what"] == "Fixed costs"]
    assert line["read"].startswith("£1,200 a month")
    # The founder types each item, as asked; the answer is read and is the figure used.
    answer = "rent £1,200 a month, insurance £600 a year"
    after = intake.add_number_corrections(session, [{"key": "fixed_costs", "text": answer}], model=Model({"quantities": [
        {"kind": "fixed_cost", "amount": 1200, "currency": "GBP", "period": "month", "label": "rent",
         "said": "rent £1,200 a month", "field": "number_corrections"},
        {"kind": "fixed_cost", "amount": 600, "currency": "GBP", "period": "year", "label": "insurance",
         "said": "insurance £600 a year", "field": "number_corrections"}]}))
    assert after["questions"] == []
    intake.mark_confirmed(session)
    context = {"prep": {"venture": {"customer_inputs": {"description": DESCRIPTION, "intake": session["intake_record"]}}}}
    assert {f["key"]: f["value"] for f in economics.figures(context)["figures"]}["fixed_costs_month"] == 1250


def test_an_answer_is_read_once_and_a_correction_does_not_change_how_the_rest_was_read():
    # The reader does not give the same answer twice. Found in a browser, 2026-12-08: the
    # founder said yes to "Is one hour one lesson?", the save read everything again, the
    # price came back per "hour student", and the yes no longer tied anything. What was read
    # from an answer stands until that answer changes; only what was typed since is read.
    session, model = _session(UNSETTLED), Model(MISSED)
    intake.read_quantities(session, model=model)
    before = [q for q in session["quantities"] if q.get("kind") == "price"]
    relabelled = [{**q, "per": "guest"} if q.get("kind") == "price" else q for q in MISSED["quantities"]]
    model.answer = {"quantities": relabelled + [
        {"kind": "fixed_cost", "amount": 1250, "currency": "GBP", "period": "month", "said": "£1,250 a month"}]}
    after = intake.add_number_corrections(session, [{"key": "fixed_costs", "text": "it comes to £1,250 a month"}], model=model)
    assert [q for q in session["quantities"] if q.get("kind") == "price"] == before      # still per guest night
    assert after["questions"] == [] and any(l["read"].startswith("£1,250") for l in after["lines"])
    # A changed answer is read again, whole.
    intake.apply_form_answers(session, {**UNSETTLED, "business_model": "£35 a night per guest, all in."})
    model.answer = {"quantities": [{"kind": "price", "amount": 35, "currency": "GBP", "per": "guest night", "said": "£35 a night per guest"}]}
    intake.read_quantities(session, model=model)
    assert [q["amount"] for q in session["quantities"] if q.get("kind") == "price"] == [35]
