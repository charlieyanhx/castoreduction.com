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


# --- review 2026-12-06
COSTS = {"fixed_costs": "rent £1,200 a month, van £300 a month, phone £40 a month"}
RENT = {"kind": "fixed_cost", "amount": 1200, "currency": "GBP", "period": "month", "label": "rent", "said": "rent £1,200 a month"}
VAN = {"kind": "fixed_cost", "amount": 300, "currency": "GBP", "period": "month", "label": "van", "said": "van £300 a month"}
PHONE = {"kind": "fixed_cost", "amount": 40, "currency": "GBP", "period": "month", "label": "phone", "said": "phone £40 a month"}
DEARER = {**RENT, "amount": 1300, "said": "rent is £1,300 a month"}


def _asked(model_answer, corrections=(), open_before=None):
    reading = qr.read(COSTS, "A mobile valeting round.", list(corrections), model=Model({"quantities": model_answer}))
    return [q["key"] for q in qr.payload(COSTS, "A mobile valeting round.", reading, list(corrections), open_before)["questions"]]


def test_the_answer_a_figure_came_from_is_set_by_code_not_by_the_reader():
    lied = [{**RENT, "field": "monthly_cost_estimate"}]
    reading = qr.read(COSTS, "", model=Model({"quantities": lied}))
    assert reading.quantities[0]["field"] == "fixed_costs"
    fixed = qr.read(COSTS, "", ["rent is £1,300 a month"], model=Model({"quantities": [DEARER]}))
    assert fixed.quantities[0]["field"] == qr.CORRECTIONS_FIELD


def test_one_corrected_line_settles_the_sum_only_if_the_readers_agreed_before():
    # The two readers agree on 1,540; the founder then corrects the rent: nothing to ask.
    assert _asked([RENT, VAN, PHONE]) == []
    assert _asked([RENT, VAN, PHONE, DEARER], ["rent is £1,300 a month"], open_before=[]) == []
    # The reader missed the phone, so the sum was asked about; correcting the rent alone
    # does not settle a sum that was never agreed.
    assert _asked([RENT, VAN]) == ["fixed_costs"]
    assert _asked([RENT, VAN, DEARER], ["rent is £1,300 a month"], open_before=["fixed_costs"]) == ["fixed_costs"]
    # Nor does a total typed unasked: whether it is the whole figure is read from its words,
    # so a sum the readers never agreed on is still put to the founder.
    total = {"kind": "fixed_cost", "amount": 1640, "currency": "GBP", "period": "month", "label": "all costs",
             "said": "fixed costs are £1,640 a month in total"}
    assert _asked([RENT, VAN, total], ["fixed costs are £1,640 a month in total"], open_before=["fixed_costs"]) == ["fixed_costs"]


def test_a_correction_that_moves_a_sum_a_long_way_is_put_to_the_founder():
    # The readers agreed on 1,540. A forgotten £60 is taken as typed; a correction that
    # trebles the figure, or wipes it, is confirmed first, however its words were read.
    small = {"kind": "fixed_cost", "amount": 60, "currency": "GBP", "period": "month", "said": "insurance £60 a month"}
    assert _asked([RENT, VAN, PHONE, small], ["I forgot insurance £60 a month"], open_before=[]) == []
    def after(text, amount):
        big = {"kind": "fixed_cost", "amount": amount, "currency": "GBP", "period": "month", "said": f"£{amount:,} a month"}
        reading = qr.read(COSTS, "A mobile valeting round.", [text], model=Model({"quantities": [RENT, VAN, PHONE, big]}))
        return qr.payload(COSTS, "A mobile valeting round.", reading, [text], [])

    # Read as one more line (3,280) or as the whole figure (2,400): far from 1,540 either way.
    for text, amount in (("actually it's £1,740 a month overall", 1740), ("actually my fixed costs are £2,400 a month", 2400)):
        asked = after(text, amount)["questions"]
        assert [q["key"] for q in asked] == ["fixed_costs"] and "Your corrections change" in asked[0]["ask"], text
    # The whole figure, a little above what was read: taken as typed, and shown.
    near = after("actually my fixed costs are £1,740 a month", 1740)
    assert near["questions"] == [] and any(l["read"].startswith("£1,740 a month across 1 item") for l in near["lines"])


def test_a_goal_read_as_a_count_of_customers_is_a_goal_read_not_one_to_ask_about():
    answers = {"business_model": "$19 a month per instructor", "success_target": "300 paying instructors by the end of next year"}
    typed = [{"kind": "price", "amount": 19, "currency": "USD", "per": "instructor", "period": "month", "said": "$19 a month per instructor"},
             {"kind": "goal_count", "amount": 300, "of": "paying instructors", "by": "by the end of next year",
              "said": "300 paying instructors by the end of next year"}]
    reading = qr.read(answers, "A diary app for driving instructors.", model=Model({"quantities": typed}))
    shown = qr.payload(answers, "A diary app for driving instructors.", reading)
    assert shown["questions"] == []
    assert {l["what"]: l["read"] for l in shown["lines"]}["Goal"] == "300 paying instructors by the end of next year"


def test_a_figure_read_in_a_unit_nothing_ties_to_the_price_is_asked_about_as_that():
    answers = {"business_model": "£35 an hour per student", "unit_economics": "worksheets about 50p a lesson",
               "service_capacity": "5 lessons a day, Monday to Thursday"}
    typed = [{"kind": "price", "amount": 35, "currency": "GBP", "per": "student hour", "said": "£35 an hour per student"},
             {"kind": "unit_cost", "amount": 0.5, "currency": "GBP", "per": "lesson", "said": "50p a lesson"},
             {"kind": "capacity", "amount": 5, "of": "lesson", "period": "day", "said": "5 lessons a day"}]
    reading = qr.read(answers, "Maths tutoring online.", model=Model({"quantities": typed}))
    asked = {q["key"]: q["ask"] for q in qr.payload(answers, "Maths tutoring online.", reading)["questions"]}
    assert set(asked) == {"unit_cost", "capacity"}
    assert all("per lesson" in a and "per student hour" in a and "could not read" not in a for a in asked.values())


# --- found by scripts/treadle_figures.py on a stored report, 2026-12-06
def test_costs_read_in_a_unit_nothing_ties_to_the_price_are_asked_about_even_when_the_wording_gives_a_number():
    # The typed costs are per bundle and per customer, the price per order: they cannot be
    # added. The wording reader's first "costs about £22" then stood as the whole cost of a
    # sale, both readings "agreed" on it, and nothing was asked.
    answers = {"business_model": "Customers pay a one-time price per order, with a typical order of about £65.",
               "unit_economics": "The flagship bundle costs about £22 delivered. Returns cost about £6 on average. That leaves about £37 per order before ads. Ads cost about £21 per customer."}
    typed = [{"kind": "price", "amount": 65, "currency": "GBP", "per": "order", "said": "typical order of about £65"},
             {"kind": "unit_cost", "amount": 22, "currency": "GBP", "per": "bundle", "said": "costs about £22 delivered"},
             {"kind": "unit_cost", "amount": 6, "currency": "GBP", "per": "bundle", "said": "Returns cost about £6 on average"},
             {"kind": "unit_cost", "amount": 21, "currency": "GBP", "per": "customer", "said": "Ads cost about £21 per customer"}]
    reading = qr.read(answers, "An online shop.", model=Model({"quantities": typed}))
    asked = {q["key"]: q["ask"] for q in qr.payload(answers, "An online shop.", reading)["questions"]}
    assert "unit_cost" in asked and "per bundle" in asked["unit_cost"] and "per order" in asked["unit_cost"]
    # And the calculator works out no cost of a sale from it, as the question says.
    from packs.market_research_next.analysis import economics
    made = {f["key"] for f in economics.figures(qr._context(answers, "An online shop.", list(reading.quantities)))["figures"]}
    assert "price" in made and not made & {"unit_cost", "unit_margin", "break_even_month"}


# --- a second pass over every answer set on the machine, 2026-12-07
def _read(answers, typed, description="A small business."):
    reading = qr.read(answers, description, model=Model({"quantities": typed}))
    ctx = qr._context(answers, description, list(reading.quantities))
    return qr._figures(ctx), {q["key"]: q["ask"] for q in qr.payload(answers, description, reading)["questions"]}, ctx


WASH = {"business_model": "£60 a wash, that is what people pay",
        "unit_economics": "shampoo and cloths maybe £4 a car. fuel maybe £5 a stop. the card reader takes 3%",
        "service_capacity": "6 cars a day, 5 days a week. so like 120 a month"}
WASH_READ = [{"kind": "price", "amount": 60, "currency": "GBP", "per": "wash", "said": "£60 a wash"},
             {"kind": "unit_cost", "amount": 4, "currency": "GBP", "per": "car", "said": "£4 a car"},
             {"kind": "unit_cost", "amount": 5, "currency": "GBP", "per": "stop", "said": "£5 a stop"},
             {"kind": "unit_cost", "share": 0.03, "said": "the card reader takes 3%"},
             {"kind": "capacity", "amount": 6, "of": "car", "period": "day", "days_a_week": 5, "said": "6 cars a day"},
             {"kind": "capacity", "amount": 120, "of": "car", "period": "month", "said": "120 a month"}]


def test_two_readers_that_agree_on_a_figure_stand_though_its_unit_is_named_another_way():
    # The typed costs are per car and per stop, the price per wash: no ratio ties them. But
    # the wording reader, which checks the unit in its own way, reads the same total from
    # the same answer. Two readings that agree are not asked about, and are not thrown away.
    figures, asked, _ = _read(WASH, WASH_READ)
    assert figures["unit_cost"] == 10.8 and figures["capacity"] == 1440
    assert "unit_cost" not in asked and "capacity" not in asked


def test_two_readers_that_do_not_agree_give_no_figure_and_a_question():
    typed = [q if q.get("said") != "£5 a stop" else {**q, "amount": 50, "said": "£50 a stop"} for q in WASH_READ]
    answers = {**WASH, "unit_economics": WASH["unit_economics"].replace("£5 a stop", "£50 a stop")}
    typed[4:] = [{"kind": "capacity", "amount": 9, "of": "car", "period": "day", "days_a_week": 5, "said": "9 cars a day"}]
    figures, asked, _ = _read({**answers, "service_capacity": "9 cars a day on a good day, 5 days a week. so like 120 a month"}, typed)
    assert figures["capacity"] is None and "capacity" in asked and "per car" in asked["capacity"]


def test_costs_that_add_up_to_the_price_or_more_are_put_to_the_founder():
    # A month of supplier costs read as the cost of one order made a sale cost a hundred times its price.
    answers = {"business_model": "about £65 an order", "unit_economics": "the supplier is £22 an order, and £6,100 an order in a busy month"}
    typed = [{"kind": "price", "amount": 65, "currency": "GBP", "per": "order", "said": "£65 an order"},
             {"kind": "unit_cost", "amount": 22, "currency": "GBP", "per": "order", "said": "£22 an order"},
             {"kind": "unit_cost", "amount": 6100, "currency": "GBP", "per": "order", "said": "£6,100 an order"}]
    figures, asked, _ = _read(answers, typed)
    assert "unit_cost" in asked and "£65" in asked["unit_cost"] and "6,122" in asked["unit_cost"]


def test_one_price_named_two_ways_is_one_price():
    # "$79 per inspector seat": the typed reading says seat, the wording stops at inspector.
    answers = {"business_model": "£79 per inspector seat per month"}
    typed = [{"kind": "price", "amount": 79, "currency": "GBP", "per": "seat", "period": "month", "said": "£79 per inspector seat per month"}]
    _, asked, _ = _read(answers, typed)
    assert "price" not in asked
    # Two different amounts are still two readings.
    two = {"business_model": "Pay per job. Basic tune £45, full service £85. The average job comes out around £75."}
    _, asked, _ = _read(two, [{"kind": "price", "amount": 45, "currency": "GBP", "per": "job", "said": "Basic tune £45"}])
    assert "price" in asked
    # And two things are not one phrase: a night and a guest are asked about, as before.
    assert not qr._one_phrase((30.0, "night", "£"), (30.0, "guest", "£"),
                              founder_numbers(qr._context({"business_model": "£30 a night per guest"}, "", [
                                  {"kind": "price", "amount": 30, "currency": "GBP", "per": "guest night", "said": "£30 a night per guest"}])).price())
