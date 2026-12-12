"""The open rows unseen sets C and D left (2026-12-11), each settled by structure, by the
reader's label shown back, or by asking: never by a list of words for what a figure is.
Made-up businesses and figures throughout."""
from __future__ import annotations

from packs.market_research_next import quantity_reader as qr
from packs.market_research_next.quantity import FounderNumbers, accepted, readback

BOAT = {
    "business_model": "TOP 450 one person for the day, lunch is included.",
    "unit_economics": "Lunch for one guest about TOP 25. Fuel is TOP 380 for the day, the same if 3 guests or 10.",
    "fixed_costs": "Licence TOP 3,000 every year. Mooring TOP 150 each month.",
    "service_capacity": "Boat takes 10 guests. One trip a day, Monday to Saturday, for 15 weeks.",
    "success_target": "We want TOP 300,000 coming in from one season.",
}
PRICE = dict(kind="price", amount=450, currency="TOP", per="person day", said="TOP 450 one person for the day",
             field="business_model")
LUNCH = dict(kind="unit_cost", amount=25, currency="TOP", per="guest", said="Lunch for one guest about TOP 25",
             field="unit_economics")
FUEL = dict(kind="fixed_cost", amount=380, currency="TOP", period="day", label="fuel", said="Fuel is TOP 380 for the day",
            field="unit_economics")
LICENCE = dict(kind="fixed_cost", amount=3000, currency="TOP", period="year", label="licence",
               said="Licence TOP 3,000 every year", field="fixed_costs")
MOORING = dict(kind="fixed_cost", amount=150, currency="TOP", period="month", label="mooring",
               said="Mooring TOP 150 each month", field="fixed_costs")
SEATS = dict(kind="count", amount=10, of="guest", said="Boat takes 10 guests", field="service_capacity")
CAP = dict(kind="capacity", amount=10, of="person day", period="day", days_a_week=6, weeks_a_year=15,
           said="Boat takes 10 guests. One trip a day, Monday to Saturday, for 15 weeks", field="service_capacity")
GOAL = dict(kind="goal_sales", amount=300000, currency="TOP", period="year", said="TOP 300,000 coming in from one season",
            field="success_target")
ITEMS = [PRICE, LUNCH, FUEL, LICENCE, MOORING, SEATS, CAP, GOAL]


def _numbers(answers, items):
    kept, ratios, refused = accepted(items, {"description": "", **answers})
    return FounderNumbers(tuple(kept), tuple(ratios), tuple(refused)), refused


def _asked(answers, items):
    numbers, refused = _numbers(answers, items)
    return {q["key"]: q for q in qr.questions(answers, "", numbers, None, refused)}


# --- amounts in the capacity answer no reading quotes
def test_weeks_shut_said_in_another_language_are_asked():
    answers = {**BOAT, "service_capacity": "1 team (2 men) = 2 kitchens/night. Nights ma-to. Kesäloma 4 vko + joulu 1 vko, closed."}
    cap = dict(kind="capacity", amount=2, of="kitchen", period="day", said="2 kitchens/night", field="service_capacity")
    team = dict(kind="count", amount=2, of="man", said="1 team (2 men)", field="service_capacity")
    answers["business_model"] = "Basic kitchen 480e alv 0%."
    price = dict(kind="price", amount=480, currency="EUR", per="kitchen", said="Basic kitchen 480e", field="business_model")
    asked = _asked(answers, [price, LICENCE, MOORING, GOAL, cap, team])
    assert "capacity" in asked


def test_a_count_multiplied_into_a_rate_the_reader_left_out_is_asked():
    answers = {**BOAT, "service_capacity": "6 shearers x ~280/day avg. ~120 shearing days a yr all up."}
    cap = dict(kind="capacity", amount=280, of="sheep", period="day", days_open_a_year=120,
               said="~280/day avg. ~120 shearing days a yr", field="service_capacity")
    asked = _asked(answers, [PRICE, LUNCH, LICENCE, MOORING, GOAL, cap])
    assert "capacity" in asked


def test_a_capacity_whose_every_number_is_read_is_not_asked():
    assert "capacity" not in _asked(BOAT, ITEMS)


# --- what the read-back spells out
def test_the_capacity_is_shown_back_with_its_year():
    numbers, _ = _numbers(BOAT, ITEMS)
    line = next(l for l in readback(numbers) if l["what"] == "Capacity")
    assert "900 a year" in line["read"]           # 10 a day x 6 days x 15 weeks


def test_the_price_used_is_shown_back_as_one_of_several_given():
    answers = {**BOAT, "business_model": "a one bed flat might be 350, a full 3 bed semi can be 1200 plus"}
    flat = dict(kind="price", amount=350, currency="GBP", per="one bed flat", said="a one bed flat might be 350",
                field="business_model")
    semi = dict(kind="price", amount=1200, currency="GBP", per="3 bed semi", said="a full 3 bed semi can be 1200",
                field="business_model")
    numbers, _ = _numbers(answers, [flat, semi])
    line = next(l for l in readback(numbers) if l["what"] == "Price")
    assert "the first of 2 prices" in line["read"] and "1,200" in line["read"]


def test_a_goal_said_as_a_rate_of_sales_is_shown_back_as_a_rate():
    answers = {**BOAT, "success_target": "20 trips a week by next year"}
    goal = dict(kind="goal_count", amount=20, of="trip", period="week", said="20 trips a week", field="success_target")
    numbers, _ = _numbers(answers, [PRICE, goal])
    line = next(l for l in readback(numbers) if l["what"] == "Goal")
    assert "a week" in line["read"] and "1,040 a year" in line["read"]


# --- paid in one currency, spending in another
def test_a_figure_in_another_currency_than_the_rest_is_asked_in_the_business_currency():
    answers = {"business_model": "The universities pay us about 540 USD for each student we register.",
               "unit_economics": "Courier around 7 JD for each student.",
               "fixed_costs": "Office rent 3000 JD yearly. Secretary 250 JD monthly.",
               "service_capacity": "We can follow maybe 150 students in one year.",
               "success_target": "2000 JD net profit monthly for myself."}
    items = [dict(kind="price", amount=540, currency="USD", per="student", said="about 540 USD for each student",
                  field="business_model"),
             dict(kind="unit_cost", amount=7, currency="JOD", per="student", said="Courier around 7 JD for each student",
                  field="unit_economics"),
             dict(kind="fixed_cost", amount=3000, currency="JOD", period="year", label="office rent",
                  said="Office rent 3000 JD yearly", field="fixed_costs"),
             dict(kind="fixed_cost", amount=250, currency="JOD", period="month", label="secretary",
                  said="Secretary 250 JD monthly", field="fixed_costs"),
             dict(kind="capacity", amount=150, of="student", period="year", said="maybe 150 students in one year",
                  field="service_capacity"),
             dict(kind="goal_pay", amount=2000, currency="JOD", period="month", said="2000 JD net profit monthly",
                  field="success_target")]
    asked = _asked(answers, items)
    assert asked["price"].get("currency")
    assert "fixed_costs" not in asked


# --- sent by the coordinating session from unseen sets E and F (2026-12-11)
def test_the_first_of_several_prices_is_the_first_the_founder_said_not_the_first_listed():
    answers = {"business_model": "Yon blòk glas 10 kilo se 250 goud, menm pri pou tout moun. "
                                 "Nou fè ti sache glas tou a 10 goud, men se blòk yo ki fè lajan an."}
    sachet = dict(kind="price", amount=10, currency="HTG", per="sache glas", said="ti sache glas tou a 10 goud",
                  field="business_model")
    block = dict(kind="price", amount=250, currency="HTG", per="blòk glas", said="Yon blòk glas 10 kilo se 250 goud",
                 field="business_model")
    numbers, _ = _numbers(answers, [sachet, block])          # the reader listed the sachet first
    assert numbers.price().amount == 250


# --- from the review of this change (2026-12-11)
def test_two_subtotals_that_each_agree_with_their_own_answer_ask_nothing_and_do_not_raise():
    answers = {**BOAT, "fixed_costs": "Rent 800, staff 400, so 1,200 a month",
               "monthly_cost_estimate": "Van 300, phone 50, so 350"}
    est = [dict(kind="fixed_cost", amount=a, currency="TOP", period="month", label=n, said=w, field="monthly_cost_estimate")
           for a, n, w in ((300, "van", "Van 300"), (50, "phone", "phone 50"), (350, "all", "so 350"))]
    fix = [dict(kind="fixed_cost", amount=a, currency="TOP", period="month", label=n, said=w, field="fixed_costs")
           for a, n, w in ((800, "rent", "Rent 800"), (400, "staff", "staff 400"), (1200, "all", "so 1,200 a month"))]
    for items in ([PRICE, CAP, GOAL, *est, *fix], [PRICE, CAP, GOAL, *fix, *est]):
        asked = _asked(answers, items)            # raised StopIteration with one listing order
        assert "fixed_costs" not in asked or "1,200" not in asked["fixed_costs"]["ask"]


def test_a_price_in_one_money_beside_every_other_figure_in_another_is_asked():
    answers = {"business_model": "about 540 USD for each student", "unit_economics": "Courier 7 JD for each student"}
    items = [dict(kind="price", amount=540, currency="USD", per="student", said="about 540 USD for each student",
                  field="business_model"),
             dict(kind="unit_cost", amount=7, currency="JOD", per="student", said="Courier 7 JD for each student",
                  field="unit_economics")]
    assert _asked(answers, items)["price"].get("currency")


def test_one_price_said_in_two_moneys_is_not_asked_for_its_money():
    answers = {"business_model": "£40 a kit (about €46)."}
    items = [dict(kind="price", amount=40, currency="GBP", per="kit", said="£40 a kit", field="business_model"),
             dict(kind="price", amount=46, currency="EUR", per="kit", said="€46", field="business_model")]
    asked = _asked(answers, items)
    assert not asked.get("price", {}).get("currency")


def test_a_sales_goal_and_a_pay_goal_are_two_goals_not_rivals():
    answers = {**BOAT, "success_target": "TOP 300,000 in sales, and to keep TOP 80,000 for us"}
    pay = dict(kind="goal_pay", amount=80000, currency="TOP", period="year", said="to keep TOP 80,000",
               field="success_target")
    sales = dict(GOAL, said="TOP 300,000 in sales")
    assert "goal" not in _asked(answers, [PRICE, LUNCH, LICENCE, MOORING, SEATS, CAP, sales, pay])


def test_one_goal_said_by_the_month_and_by_the_year_is_one_goal():
    answers = {**BOAT, "success_target": "TOP 4,000 a month, so about TOP 50,000 a year"}
    month = dict(kind="goal_sales", amount=4000, currency="TOP", period="month", said="TOP 4,000 a month",
                 field="success_target")
    year = dict(kind="goal_sales", amount=50000, currency="TOP", period="year", said="about TOP 50,000 a year",
                field="success_target")
    assert "goal" not in _asked(answers, [PRICE, LUNCH, LICENCE, MOORING, SEATS, CAP, month, year])


def test_covers_per_night_is_a_rate_not_one_for_each_of_several_nights():
    for said, quote in (("40 covers per night, Tuesday to Saturday.", "40 covers per night"),
                        ("Each night we can do 40 covers, Tuesday to Saturday.", "Each night we can do 40 covers")):
        cap = dict(kind="capacity", amount=40, of="cover", period="day", days_a_week=5, said=quote,
                   field="service_capacity")
        kept, _, refused = accepted([cap], {"service_capacity": said})
        assert kept and not refused, said


def test_the_price_called_the_usual_one_is_not_shown_as_the_first_of_several():
    answers = {"business_model": "Blow dry 120, mani-pedi 150, average bill per visit 180"}
    items = [dict(kind="price", amount=a, currency="AED", per=u, said=w, field="business_model")
             for a, u, w in ((120, "blow dry", "Blow dry 120"), (150, "mani-pedi", "mani-pedi 150"),
                             (180, "visit", "average bill per visit 180"))]
    numbers, _ = _numbers(answers, items)
    line = next(l for l in readback(numbers) if l["what"] == "Price")
    assert "180" in line["read"] and "first of" not in line["read"]


def test_a_rate_per_shift_for_each_of_several_things_is_still_asked():
    for said, quote, amount, of in (
            ("Each groomer does 6 dogs per shift, one shift a day, Monday to Friday.",
             "Each groomer does 6 dogs per shift", 6, "dog"),
            ("Per van we do 12 drops each morning.", "Per van we do 12 drops each morning", 12, "drop"),
            ("Each chair can do 2 cuts per hour.", "Each chair can do 2 cuts per hour", 2, "cut")):
        cap = dict(kind="capacity", amount=amount, of=of, period="day", said=quote, field="service_capacity")
        kept, _, refused = accepted([cap], {"service_capacity": said})
        assert not kept and refused[0].startswith("capacity given for each"), (said, refused)


def test_someone_elses_goal_over_the_same_period_is_a_rival_however_close():
    answers = {**BOAT, "success_target": "My cousin clears TOP 80,000 a year doing this. I would be happy with "
                                         "TOP 70,000 a year."}
    cousin = dict(kind="goal_pay", amount=80000, currency="TOP", period="year", said="clears TOP 80,000 a year",
                  field="success_target")
    own = dict(kind="goal_pay", amount=70000, currency="TOP", period="year", said="happy with TOP 70,000 a year",
               field="success_target")
    assert _asked(answers, [PRICE, LUNCH, LICENCE, MOORING, SEATS, CAP, cousin, own])["goal"].get("rival")


# --- a cost by the day with no days said: one question per line, its answer that line's
from packs.market_research_next.quantity import ANSWER_PREFIX, day_key  # noqa: E402


def _with_answer(key, text, record=None, items=ITEMS, answers=BOAT):
    answers = {**answers, ANSWER_PREFIX + key: text}
    extra = [dict(record, said=record.get("said", text), field=ANSWER_PREFIX + key)] if record else []
    return answers, items + extra


def test_each_cost_by_the_day_with_no_days_has_its_own_question():
    crew = dict(kind="fixed_cost", amount=200, currency="TOP", period="day", label="deckhand",
                said="Deckhand TOP 200 for the day", field="fixed_costs")
    answers = {**BOAT, "fixed_costs": BOAT["fixed_costs"] + " Deckhand TOP 200 for the day."}
    numbers, refused = _numbers(answers, ITEMS + [crew])
    asked = {q["key"]: q for q in qr.questions(answers, "", numbers, None, refused)}
    days = [k for k in asked if k.startswith("days_")]
    assert len(days) == 2 and "fixed_costs" not in asked
    assert all(asked[k].get("days") for k in days)


def test_an_answer_that_does_not_name_the_cost_still_puts_that_line_right_and_keeps_the_rest():
    numbers, _ = _numbers(BOAT, ITEMS)
    fuel = next(q for q, _ in numbers.fixed_cost_lines() if q.period == "day")
    key = day_key(fuel)
    answers, items = _with_answer(key, "TOP 34,200 a year",
                                  dict(kind="fixed_cost", amount=34200, currency="TOP", period="year"))
    numbers, refused = _numbers(answers, items)
    month = sum(l["amount"] for l in numbers.fixed_costs()[0])
    assert round(month, 2) == round(3000 / 12 + 150 + 34200 / 12, 2)
    asked = {q["key"] for q in qr.questions(answers, "", numbers, None, refused)}
    assert key not in asked and "fixed_costs" not in asked      # no "your corrections change" question


def test_an_answer_no_figure_is_read_from_keeps_the_question_open_with_a_way_out():
    numbers, _ = _numbers(BOAT, ITEMS)
    key = day_key(next(q for q, _ in numbers.fixed_cost_lines() if q.period == "day"))
    answers, items = _with_answer(key, "6 days a week, 15 weeks a year")
    numbers, refused = _numbers(answers, items)
    asked = {q["key"]: q for q in qr.questions(answers, "", numbers, None, refused)}
    assert key in asked and "I don't know yet" in asked[key]["ask"]
    answers = {**answers, ANSWER_PREFIX + key: "I don't know yet"}
    numbers, refused = _numbers(answers, items)
    assert key not in {q["key"] for q in qr.questions(answers, "", numbers, None, refused)}


def test_a_whole_fixed_costs_answer_does_not_swallow_a_line_answer():
    numbers, _ = _numbers(BOAT, ITEMS)
    key = day_key(next(q for q, _ in numbers.fixed_cost_lines() if q.period == "day"))
    whole = "Licence TOP 3,000 a year, mooring TOP 150 a month, fuel TOP 380 for the day"
    answers = {**BOAT, ANSWER_PREFIX + "fixed_costs": whole, ANSWER_PREFIX + key: "TOP 34,200 a year"}
    items = ITEMS + [
        dict(kind="fixed_cost", amount=3000, currency="TOP", period="year", label="licence",
             said="Licence TOP 3,000 a year", field=ANSWER_PREFIX + "fixed_costs"),
        dict(kind="fixed_cost", amount=150, currency="TOP", period="month", label="mooring",
             said="mooring TOP 150 a month", field=ANSWER_PREFIX + "fixed_costs"),
        dict(kind="fixed_cost", amount=380, currency="TOP", period="day", label="fuel",
             said="fuel TOP 380 for the day", field=ANSWER_PREFIX + "fixed_costs"),
        dict(kind="fixed_cost", amount=34200, currency="TOP", period="year", said="TOP 34,200 a year",
             field=ANSWER_PREFIX + key)]
    numbers, refused = _numbers(answers, items)
    month = sum(l["amount"] for l in numbers.fixed_costs()[0])
    # The fuel in the whole answer is a line of its own, asked about under its own key: never
    # every day of the year in silence.
    fuel = next(q for q, _ in numbers.fixed_cost_lines() if "fuel" in q.said.lower())
    asked = {q["key"] for q in qr.questions(answers, "", numbers, None, refused)}
    # The whole answer is the founder's word on every line, so the fuel is its line now,
    # still by the day with no days: asked under its own words, not left every day.
    assert fuel.period == "day" and day_key(fuel) in asked and "fixed_costs" not in asked
    assert round(month, 2) == round(250 + 150 + 380 * 365 / 12, 2)


def test_the_two_agronomists_are_asked_and_their_answer_is_used():
    answers = {**BOAT, "fixed_costs": "SMS platform 120 000 Frw par mois. Two agronomists, part-time: each comes "
                                      "3 days a week and we pay 15 000 Frw per day."}
    wage = dict(kind="fixed_cost", amount=15000, currency="RWF", period="day", label="agronomists",
                said="we pay 15 000 Frw per day", field="fixed_costs")
    items = [PRICE, LUNCH, CAP, GOAL, wage,
             dict(kind="fixed_cost", amount=120000, currency="RWF", period="month", label="SMS platform",
                  said="SMS platform 120 000 Frw par mois", field="fixed_costs"),
             dict(kind="count", amount=2, of="agronomists", said="Two agronomists", field="fixed_costs")]
    numbers, refused = _numbers(answers, items)
    key = day_key(next(q for q, _ in numbers.fixed_cost_lines() if q.period == "day"))
    asked = {q["key"]: q for q in qr.questions(answers, "", numbers, None, refused)}
    assert key in asked and "how many" in asked[key]["ask"]
    answers, items = _with_answer(key, "both together 312 000 Frw a month",
                                  dict(kind="fixed_cost", amount=312000, currency="RWF", period="month"),
                                  items=items, answers=answers)
    numbers, _ = _numbers(answers, items)
    assert round(sum(l["amount"] for l in numbers.fixed_costs()[0])) == 120000 + 312000


def test_the_read_back_says_a_cost_by_the_day_runs_every_day_until_answered():
    numbers, _ = _numbers(BOAT, ITEMS)
    line = next(l for l in readback(numbers) if l["what"] == "Fixed costs")
    assert "every day of the year" in line["said"]


def test_an_answer_read_again_by_the_day_keeps_the_question_under_the_lines_own_key():
    numbers, _ = _numbers(BOAT, ITEMS)
    key = day_key(next(q for q, _ in numbers.fixed_cost_lines() if q.period == "day"))
    answers, items = _with_answer(key, "Fuel TOP 380 a day, on trip days",
                                  dict(kind="fixed_cost", amount=380, currency="TOP", period="day",
                                       said="Fuel TOP 380 a day"))
    numbers, refused = _numbers(answers, items)
    asked = {q["key"] for q in qr.questions(answers, "", numbers, None, refused)}
    assert key in asked and len([k for k in asked if k.startswith("days_")]) == 1
    answers = {**answers, ANSWER_PREFIX + key: "TOP 34,200 a year"}
    items = items + [dict(kind="fixed_cost", amount=34200, currency="TOP", period="year", said="TOP 34,200 a year",
                          field=ANSWER_PREFIX + key)]
    numbers, refused = _numbers(answers, items)
    assert key not in {q["key"] for q in qr.questions(answers, "", numbers, None, refused)}


def test_a_day_answer_said_as_a_total_is_that_lines_figure_not_a_total_of_all():
    numbers, _ = _numbers(BOAT, ITEMS)
    key = day_key(next(q for q, _ in numbers.fixed_cost_lines() if q.period == "day"))
    text = "TOP 380 on each trip day, about 90 trip days, so TOP 34,200 a year"
    answers, items = _with_answer(key, text, dict(kind="fixed_cost", amount=34200, currency="TOP", period="year",
                                                  said="so TOP 34,200 a year"))
    numbers, refused = _numbers(answers, items)
    asked = {q["key"] for q in qr.questions(answers, "", numbers, None, refused)}
    assert "fixed_costs" not in asked and key not in asked


def test_only_a_cost_is_read_from_a_day_answer_and_its_refusals_ask_nothing_more():
    numbers, _ = _numbers(BOAT, ITEMS)
    key = day_key(next(q for q, _ in numbers.fixed_cost_lines() if q.period == "day"))
    answers, items = _with_answer(key, "TOP 34,200 a year", dict(kind="unit_cost", amount=34200, currency="TOP",
                                                                  per="guest", said="TOP 34,200 a year"))
    numbers, refused = _numbers(answers, items)
    assert not [q for q in numbers.unit_costs() if q.amount == 34200]
    asked = {q["key"] for q in qr.questions(answers, "", numbers, None, refused)}
    assert "fixed_costs" not in asked and "unit_cost" not in asked and key in asked


def test_two_lines_alike_are_two_questions_and_a_rewording_keeps_their_names():
    from packs.market_research_next.quantity import Quantity, day_keys

    a = Quantity(kind="fixed_cost", amount=300, currency="TOP", period="day", field="fixed_costs", order=5,
                 said="Seasonal pickers are paid TOP 300 a day each during the harvest")
    b = Quantity(kind="fixed_cost", amount=300, currency="TOP", period="day", field="fixed_costs", order=9,
                 said="Seasonal pickers are paid TOP 300 a day each during the planting")
    keys = day_keys([a, b])
    assert keys[id(a)] != keys[id(b)]
    # The name is the answer and the amount, not the words: "three hundred" is the same line.
    c = Quantity(kind="fixed_cost", amount=300, currency="TOP", period="day", field="fixed_costs", order=7,
                 said="Seasonal pickers are paid TOP three hundred a day each during the harvest")
    assert day_key(c) == keys[id(a)]


def test_days_the_reader_gives_a_cost_by_the_day_that_its_words_do_not_say_close_nothing():
    numbers, _ = _numbers(BOAT, ITEMS)
    key = day_key(next(q for q, _ in numbers.fixed_cost_lines() if q.period == "day"))
    answers, items = _with_answer(key, "TOP 380 a day, only on trip days",
                                  dict(kind="fixed_cost", amount=380, currency="TOP", period="day",
                                       days_a_week=6, weeks_a_year=15, said="TOP 380 a day, only on trip days"))
    numbers, refused = _numbers(answers, items)
    assert key in {q["key"] for q in qr.questions(answers, "", numbers, None, refused)}
    # Said in its words, they stand and the cost is that year.
    answers, items = _with_answer(key, "TOP 380 a day, 6 days a week, 15 weeks a year",
                                  dict(kind="fixed_cost", amount=380, currency="TOP", period="day",
                                       days_a_week=6, weeks_a_year=15))
    numbers, refused = _numbers(answers, items)
    assert key not in {q["key"] for q in qr.questions(answers, "", numbers, None, refused)}
    assert round(sum(l["amount"] for l in numbers.fixed_costs()[0]), 2) == round(3000 / 12 + 150 + 380 * 6 * 15 / 12, 2)


def test_an_answer_about_a_costs_days_is_dropped_when_the_answer_it_is_about_changes():
    import intake

    session = {"number_answers": {"days_unit_economics_380": "TOP 34,200 a year", "price": "TOP 450"},
               "number_corrections": [], "numbers_answers_seen": {"unit_economics": "Fuel is TOP 380 for the day."}}
    corrections, answered = intake._corrections_still_standing(
        session, {"unit_economics": "Fuel is TOP 400 for the day."})
    assert "days_unit_economics_380" not in answered and answered.get("price") == "TOP 450"


def test_a_correction_to_one_of_two_alike_costs_never_passes_its_answer_to_the_other():
    answers = {**BOAT, "fixed_costs": "Driver TOP 200 for the day. Helper TOP 200 for the day."}
    driver = dict(kind="fixed_cost", amount=200, currency="TOP", period="day", label="driver",
                  said="Driver TOP 200 for the day", field="fixed_costs")
    helper = dict(kind="fixed_cost", amount=200, currency="TOP", period="day", label="helper",
                  said="Helper TOP 200 for the day", field="fixed_costs")
    base = [PRICE, LUNCH, CAP, GOAL, driver, helper]
    numbers, _ = _numbers(answers, base)
    first, second = (k for _, _, k in numbers.daily_lines())
    answers = {**answers, ANSWER_PREFIX + first: "TOP 12,000 a year", ANSWER_PREFIX + second: "TOP 3,000 a year",
               "number_corrections": "The driver is now TOP 220 for the day"}
    items = base + [
        dict(kind="fixed_cost", amount=12000, currency="TOP", period="year", said="TOP 12,000 a year",
             field=ANSWER_PREFIX + first),
        dict(kind="fixed_cost", amount=3000, currency="TOP", period="year", said="TOP 3,000 a year",
             field=ANSWER_PREFIX + second),
        dict(kind="fixed_cost", amount=220, currency="TOP", period="day", label="driver",
             said="The driver is now TOP 220 for the day", field="number_corrections")]
    numbers, _ = _numbers(answers, items)
    lines = {name: q for q, name in numbers.fixed_cost_lines()}
    helper_now = next(q for n, q in lines.items() if "helper" in str(n).lower())
    assert helper_now.amount == 3000                      # its own answer, never the driver's 12,000
