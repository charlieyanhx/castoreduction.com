"""Four review-page faults met preparing paid tests on unseen set F (2026-12-11), each with
the rule it now follows. Made-up businesses and figures throughout."""
from __future__ import annotations

from packs.market_research_next import quantity_reader as qr
from packs.market_research_next.quantity import ANSWER_PREFIX, FounderNumbers, accepted, readback


def _numbers(answers, items):
    kept, ratios, refused = accepted(items, {"description": "", **answers})
    return FounderNumbers(tuple(kept), tuple(ratios), tuple(refused)), refused


def _asked(answers, items):
    numbers, refused = _numbers(answers, items)
    return {q["key"]: q for q in qr.questions(answers, "", numbers, None, refused)}


# --- 1. "every 3 months" is not divided twice
def test_a_cost_every_three_months_is_a_third_of_it_a_month_whatever_months_the_reader_adds():
    said = "the tasting evening hall 1,500 every 3 months"
    for months in (None, 4):
        record = dict(kind="fixed_cost", amount=1500, currency="ILS", period="month", label="tasting evening hall",
                      said=said, field=ANSWER_PREFIX + "fixed_costs", **({"months_a_year": months} if months else {}))
        numbers, refused = _numbers({ANSWER_PREFIX + "fixed_costs": said}, [record])
        assert not refused and round(numbers.fixed_costs()[0][0]["amount"]) == 500, months


def test_a_survey_cost_every_three_months_is_not_asked_as_paid_in_some_months_only():
    said = "Tasting evening hall 1,500 every 3 months."
    record = dict(kind="fixed_cost", amount=1500, currency="ILS", period="month", label="tasting evening hall",
                  months_a_year=4, said="Tasting evening hall 1,500 every 3 months", field="fixed_costs")
    numbers, refused = _numbers({"fixed_costs": said}, [record])
    assert not refused and round(numbers.fixed_costs()[0][0]["amount"]) == 500


# --- 2. a goal "a season" is asked for a year, with a way out, never the same question again
def test_a_goal_for_a_season_is_asked_for_a_year_with_a_way_out():
    answers = {"success_target": "$60,000 a season in sales"}
    goal = dict(kind="goal_sales", amount=60000, currency="BBD", period="year", said="$60,000 a season in sales",
                field="success_target")
    asked = _asked(answers, [goal])
    assert "a year" in asked["goal"]["ask"] and "I don't know yet" in asked["goal"]["ask"]


def test_the_founders_answer_for_a_season_again_gets_the_year_question_not_the_same_one():
    text = "$60,000 a season in sales, the season is middle December to middle April"
    answers = {"success_target": "$60,000 a season in sales", ANSWER_PREFIX + "goal": text}
    goal = dict(kind="goal_sales", amount=60000, currency="BBD", period="year", said="$60,000 a season in sales",
                field=ANSWER_PREFIX + "goal")
    asked = _asked(answers, [goal])
    assert "a year" in asked["goal"]["ask"] and "We could not check a figure" not in asked["goal"]["ask"]


# --- 3. the answer to a unit question, "one tour carries up to 11 heads", is that conversion
def test_the_answer_to_a_unit_question_with_a_count_per_thing_is_that_conversion():
    answers = {ANSWER_PREFIX + "units_tour": "No. One tour carries up to 11 heads."}
    record = dict(kind="capacity", amount=11, of="head", per="tour", said="carries up to 11 heads",
                  field=ANSWER_PREFIX + "units_tour")
    numbers, _ = _numbers(answers, [record])
    assert [(r.amount, r.unit, r.per) for r in numbers.ratios] == [(11, "head", "tour")]
    assert not numbers.of_kind("capacity")


def test_the_read_back_never_prints_none():
    answers = {"service_capacity": "11 heads a tour"}
    record = dict(kind="capacity", amount=11, of="head", per="tour", said="11 heads a tour", field="service_capacity")
    numbers, _ = _numbers(answers, [record])
    assert all("None" not in line["read"] for line in readback(numbers))


# --- 4. the read-back shows each figure once
def test_the_capacity_answered_on_the_review_page_is_the_only_capacity_line_shown():
    answers = {"service_capacity": "8 places in a day, Sunday to Thursday",
               ANSWER_PREFIX + "capacity": "8 places a day, Sunday to Thursday, so 5 days a week, about 48 weeks a year"}
    items = [dict(kind="price", amount=300, currency="ILS", per="place", said="300 a place", field="service_capacity"),
             dict(kind="capacity", amount=8, of="place", period="day", days_a_week=5, said="8 places in a day",
                  field="service_capacity"),
             dict(kind="capacity", amount=8, of="place", period="day", days_a_week=5, weeks_a_year=48,
                  said="8 places a day", field=ANSWER_PREFIX + "capacity")]
    answers["service_capacity"] = "300 a place. 8 places in a day, Sunday to Thursday"
    numbers, _ = _numbers(answers, items)
    lines = [l for l in readback(numbers) if l["what"] == "Capacity"]
    assert len(lines) == 1 and "1,920 a year" in lines[0]["read"]


def test_a_worked_out_price_does_not_repeat_the_same_words():
    answers = {"business_model": "I take 20% of each 400 booking"}
    items = [dict(kind="commission", share=0.2, per="booking", said="20% of each 400 booking", field="business_model"),
             dict(kind="sale_value", amount=400, currency="GBP", per="booking", said="20% of each 400 booking",
                  field="business_model")]
    numbers, _ = _numbers(answers, items)
    said = [l["said"] for l in readback(numbers) if l["what"].startswith("Price")]
    assert said and all("; " not in s for s in said)


def test_an_answered_capacity_in_a_unit_the_price_is_not_per_is_shown_alone():
    answers = {"business_model": "12% of what the restaurant pays, about 110 a bottle",
               "service_capacity": "8 places in a day, Sunday to Thursday",
               ANSWER_PREFIX + "capacity": "8 places a day, Sunday to Thursday, so 5 days a week, about 48 weeks a year"}
    items = [dict(kind="price", amount=110, currency="ILS", per="bottle", said="about 110 a bottle", field="business_model"),
             dict(kind="capacity", amount=8, of="place", period="day", days_a_week=5, said="8 places in a day",
                  field="service_capacity"),
             dict(kind="capacity", amount=8, of="place", period="day", days_a_week=5, weeks_a_year=48,
                  said="8 places a day", field=ANSWER_PREFIX + "capacity")]
    numbers, _ = _numbers(answers, items)
    lines = [l for l in readback(numbers) if l["what"] == "Capacity"]
    assert len(lines) == 1 and "1,920 a year" in lines[0]["read"]


def test_a_cost_every_two_months_in_a_season_keeps_its_season_and_is_asked():
    said = "Pest control TOP 300 every 2 months, March to October only."
    record = dict(kind="fixed_cost", amount=300, currency="TOP", period="month", months_a_year=8, label="pest control",
                  said="Pest control TOP 300 every 2 months", field="fixed_costs")
    numbers, refused = _numbers({"fixed_costs": said}, [record])
    assert refused and "some months" in refused[0]
    # Typed as the founder's answer it stands with its season: four payments, 100 a month.
    answer = dict(record, field=ANSWER_PREFIX + "fixed_costs")
    numbers, refused = _numbers({ANSWER_PREFIX + "fixed_costs": said}, [answer])
    assert not refused and round(numbers.fixed_costs()[0][0]["amount"]) == 100


def test_a_cost_said_for_a_season_asks_for_the_months_costs_in_all():
    answers = {"fixed_costs": "Rent TOP 800 a month. Two students every season, TOP 1,750 between them."}
    items = [dict(kind="fixed_cost", amount=800, currency="TOP", period="month", label="rent", said="Rent TOP 800 a month",
                  field="fixed_costs"),
             dict(kind="fixed_cost", amount=1750, currency="TOP", period="month", label="students",
                  said="Two students every season, TOP 1,750 between them", field="fixed_costs")]
    asked = _asked(answers, items)
    assert "in a month in all" in asked["fixed_costs"]["ask"] and "for a whole year" not in asked["fixed_costs"]["ask"]


def test_months_named_after_a_span_are_read_when_the_reader_gives_none():
    said = "Pest control TOP 300 every 2 months, March to October only."
    record = dict(kind="fixed_cost", amount=300, currency="TOP", period="month", label="pest control",
                  said="Pest control TOP 300 every 2 months", field="fixed_costs")
    _, refused = _numbers({"fixed_costs": said}, [record])
    assert refused and "some months" in refused[0]
    # A span over the whole year with nothing named after it stands, as before.
    record = dict(record, said="Pest control TOP 300 every 2 months")
    numbers, refused = _numbers({"fixed_costs": "Pest control TOP 300 every 2 months."}, [record])
    assert not refused and round(numbers.fixed_costs()[0][0]["amount"]) == 150
