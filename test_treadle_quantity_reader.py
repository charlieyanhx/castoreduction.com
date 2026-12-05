"""The survey reads the founder's numbers once: a model transcribes, code decides what is
kept, two readings are compared, and the founder is asked where they differ."""
from __future__ import annotations

import json

from packs.market_research_next import quantity_reader as qr
from packs.market_research_next.quantity import founder_numbers

DESCRIPTION = "A small guesthouse by the harbour, three rooms, open most of the year."
ANSWERS = {
    "business_model": "£30 a night per guest, that's what people pay, all in.",
    "unit_economics": "linen and breakfast maybe £6 a guest",
    "fixed_costs": "rent £1,200 a month, insurance £600 a year, council tax I don't know yet",
    "service_capacity": "8 beds, open friday to sunday, so about 400 guest nights a month max",
    "success_target": "want £6k a month coming in by next summer",
}
GOOD = {"quantities": [
    {"kind": "price", "amount": 30, "currency": "GBP", "per": "guest night", "vat": "included",
     "said": "£30 a night per guest", "field": "business_model"},
    {"kind": "unit_cost", "amount": 6, "currency": "GBP", "per": "guest",
     "said": "linen and breakfast maybe £6 a guest", "field": "unit_economics"},
    {"ratio": True, "amount": 1, "unit": "guest", "per": "guest night", "said": "£30 a night per guest"},
    {"kind": "fixed_cost", "amount": 1200, "currency": "GBP", "period": "month", "label": "rent",
     "said": "rent £1,200 a month", "field": "fixed_costs"},
    {"kind": "fixed_cost", "amount": 600, "currency": "GBP", "period": "year", "label": "insurance",
     "said": "insurance £600 a year", "field": "fixed_costs"},
    {"kind": "fixed_cost", "label": "council tax", "said": "council tax I don't know yet", "field": "fixed_costs"},
    {"kind": "capacity", "amount": 400, "of": "guest night", "period": "month",
     "said": "about 400 guest nights a month max", "field": "service_capacity"},
    {"kind": "goal_sales", "amount": 6000, "currency": "GBP", "period": "month",
     "said": "want £6k a month coming in", "field": "success_target"},
]}


class Model:
    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def __call__(self, system, user):
        self.calls.append((system, user))
        return self.answer


# --- reading
def test_verbatim_quotes_are_accepted_and_the_answers_go_to_the_model_as_data():
    model = Model(GOOD)
    reading = qr.read(ANSWERS, DESCRIPTION, model=model)
    assert reading.available and not reading.refused
    assert len(reading.quantities) == 8
    system, user = model.calls[0]
    assert system == qr.SYSTEM
    assert json.loads(user.split("The founder's answers, as data:\n", 1)[1])["answers"] == ANSWERS


def test_a_paraphrase_or_a_worked_amount_is_refused_and_the_rest_kept():
    bad = {"quantities": [
        GOOD["quantities"][0],
        {"kind": "price", "amount": 30, "currency": "GBP", "per": "guest night", "said": "£30 per guest per night"},
        {"kind": "fixed_cost", "amount": 50, "currency": "GBP", "period": "month", "label": "insurance",
         "said": "insurance £600 a year"},                      # the model divided by 12
    ]}
    reading = qr.read(ANSWERS, DESCRIPTION, model=Model(bad))
    assert len(reading.quantities) == 1 and len(reading.refused) == 2


def test_no_model_leaves_the_record_without_quantities_and_says_so():
    reading = qr.read(ANSWERS, DESCRIPTION, model=Model(None))
    assert not reading.available and reading.quantities == ()
    assert qr.payload(ANSWERS, DESCRIPTION, reading)["questions"] == []


def test_the_digest_follows_the_words_and_the_corrections():
    a = qr.digest(ANSWERS, DESCRIPTION)
    assert a == qr.digest(dict(ANSWERS), DESCRIPTION)
    assert a != qr.digest({**ANSWERS, "fixed_costs": "rent £1,300 a month"}, DESCRIPTION)
    assert a != qr.digest(ANSWERS, DESCRIPTION, ["£35 a night per guest"])


# --- the two readers
def _numbers(answer):
    reading = qr.read(ANSWERS, DESCRIPTION, model=Model(answer))
    facts = dict(ANSWERS)
    return founder_numbers(qr._context(facts, DESCRIPTION, list(reading.quantities)))


def test_a_figure_both_readers_give_the_same_is_not_asked_about():
    # The typed price (per guest night) is one the words alone could not read; nothing to
    # compare, so nothing to ask. Fixed costs: both readers sum to 1,250.
    asked = qr.questions(ANSWERS, DESCRIPTION, _numbers(GOOD))
    assert [q["key"] for q in asked] == []


def test_two_readings_of_one_figure_that_differ_become_a_question():
    missed = {"quantities": [q for q in GOOD["quantities"] if q.get("label") != "insurance"]}
    asked = qr.questions(ANSWERS, DESCRIPTION, _numbers(missed))
    fixed = next(q for q in asked if q["key"] == "fixed_costs")
    assert "1,200" in fixed["ask"] and "1,250" in fixed["ask"] and "Which is right" in fixed["ask"]


def test_an_answer_with_a_number_that_neither_reader_could_read_is_asked_about():
    nothing_on_capacity = {"quantities": [q for q in GOOD["quantities"] if q.get("kind") != "capacity"]}
    asked = qr.questions(ANSWERS, DESCRIPTION, _numbers(nothing_on_capacity))
    cap = next(q for q in asked if q["key"] == "capacity")
    assert "could not read" in cap["ask"] and "400 guest nights" in cap["ask"]


# --- the review page
def test_the_payload_shows_each_figure_as_the_calculator_will_use_it():
    reading = qr.read(ANSWERS, DESCRIPTION, model=Model(GOOD))
    shown = qr.payload(ANSWERS, DESCRIPTION, reading)
    read = {line["what"]: line["read"] for line in shown["lines"]}
    assert read["Price"] == "£30 per guest night, VAT included"
    assert read["Fixed costs"] == "£1,250 a month across 2 items"
    assert read["Not priced yet"].startswith("council tax")
    assert read["Goal"] == "£6,000 a month in sales (£72,000 a year)"
    assert shown["read"] == 8 and shown["refused"] == 0 and shown["available"]


def test_a_correction_is_the_founders_words_so_a_quantity_quoting_it_is_accepted():
    corrected = {"quantities": [
        {"kind": "price", "amount": 35, "currency": "GBP", "per": "guest night", "said": "£35 a night per guest"}]}
    without = qr.read(ANSWERS, DESCRIPTION, model=Model(corrected))
    assert len(without.quantities) == 0 and "not in the founder's answers" in without.refused[0]
    with_it = qr.read(ANSWERS, DESCRIPTION, ["£35 a night per guest"], model=Model(corrected))
    assert len(with_it.quantities) == 1 and with_it.quantities[0]["amount"] == 35
    shown = qr.payload(ANSWERS, DESCRIPTION, with_it, ["£35 a night per guest"])
    assert any(line["read"].startswith("£35 per guest night") for line in shown["lines"])
    assert shown["corrections"] == ["£35 a night per guest"]


def test_the_corrections_reach_the_model_under_their_own_key():
    model = Model(GOOD)
    qr.read(ANSWERS, DESCRIPTION, ["£35 a night per guest"], model=model)
    data = json.loads(model.calls[0][1].split("The founder's answers, as data:\n", 1)[1])
    assert data[qr.CORRECTIONS_FIELD] == ["£35 a night per guest"]


def test_a_unit_said_more_fully_is_the_same_unit():
    # The words read "£30 a night" as per night; the typed reading says per guest night.
    assert qr._same((30.0, "night", "£"), (30.0, "guest-night", "£"))
    assert not qr._same((30.0, "night", "£"), (30.0, "guest", "£"))
    assert not qr._same((30.0, "night", "£"), (35.0, "night", "£"))
