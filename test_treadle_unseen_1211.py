"""What two sets of made-up businesses written by strangers to the code showed (2026-12-10,
out/spectrum-1208/unseen-1211): each cause, held by the rule that a figure is used when
code can check it against the founder's words and asked when it cannot."""
from __future__ import annotations

from packs.market_research_next import quantity
from packs.market_research_next import quantity_reader as qr


class Model:
    def __init__(self, answer):
        self.answer = answer

    def __call__(self, system, user):
        return self.answer


def _asked(answers, typed, description="A small business."):
    reading = qr.read(answers, description, model=Model({"quantities": typed}))
    shown = qr.payload(answers, description, reading)
    ctx = qr._context(answers, description, list(reading.quantities))
    return reading, [k for q in shown["questions"] for k in (q.get("covers") or [q["key"]])], qr._figures(ctx)


# --- a unit in any script
def test_a_unit_in_another_script_is_kept_and_never_raises():
    assert quantity._unit("колеса") == "колеса"
    assert quantity._unit("Kazán") == "kazán"
    assert quantity._unit("dog days") == "dog-day"
    answers = {"service_capacity": "Два поста, 2 поста работают. До 40 машин в день."}
    typed = [{"kind": "count", "amount": 2, "of": "поста", "said": "2 поста", "field": "service_capacity"}]
    reading = qr.read(answers, "Шиномонтаж.", model=Model({"quantities": typed}))
    assert reading.available
    assert [q["of"] for q in reading.quantities] == ["поста"]


def test_a_count_whose_unit_has_no_letters_is_refused_not_raised():
    answers = {"service_capacity": "2 x 40 a day"}
    typed = [{"kind": "count", "amount": 2, "of": "×", "said": "2 x 40", "field": "service_capacity"}]
    reading = qr.read(answers, "", model=Model({"quantities": typed}))
    assert reading.available and not reading.quantities and reading.refused


# --- a figure refused beside figures kept is asked
LALOMANU = {"business_model": "It is 120 tala per person per night.",
            "fixed_costs": "We pay four girls from the village, 250 tala each every week. "
                           "Electricity about 400 tala every month."}
LALOMANU_READ = [
    {"kind": "price", "amount": 120, "currency": "WST", "per": "person night", "said": "120 tala per person per night"},
    {"kind": "fixed_cost", "amount": 250, "currency": "WST", "period": "week", "label": "girls",
     "said": "4 girls from the village, 250 tala each every week", "field": "fixed_costs"},
    {"kind": "fixed_cost", "amount": 400, "currency": "WST", "period": "month", "label": "electricity",
     "said": "Electricity about 400 tala every month", "field": "fixed_costs"}]


def test_a_cost_line_whose_words_cannot_be_found_is_asked_and_not_dropped_in_silence():
    reading, asked, _ = _asked(LALOMANU, LALOMANU_READ)
    assert any(r.startswith("fixed_cost ") for r in reading.refused)
    assert "fixed_costs" in asked


BEIRUT = {"business_model": "Zirconia crown $45.",
          "unit_economics": "One zirconia disc is $90 and gives me around 15 crowns. "
                            "Stain, glaze, burs, maybe $1.5 per crown on top."}
BEIRUT_READ = [
    {"kind": "price", "amount": 45, "currency": "USD", "per": "crown", "said": "Zirconia crown $45"},
    {"amount": 90, "currency": "USD", "per": "disc", "label": "zirconia disc", "said": "One zirconia disc is $90",
     "field": "unit_economics"},
    {"kind": "unit_cost", "amount": 1.5, "currency": "USD", "per": "crown", "said": "$1.5 per crown"}]


def test_a_figure_the_reader_gave_no_kind_is_asked_by_the_answer_it_came_from():
    reading, asked, _ = _asked(BEIRUT, BEIRUT_READ)
    assert any(r.startswith("unit_cost ") for r in reading.refused)
    assert "unit_cost" in asked


def test_a_refused_line_keeps_the_kind_the_reader_gave_it_whatever_answer_it_is_in():
    answers = {"business_model": "£12 a cake.",
               "unit_economics": "each cake £4 in ingredients, plus rent of six hundred pounds a month"}
    typed = [{"kind": "price", "amount": 12, "currency": "GBP", "per": "cake", "said": "£12 a cake"},
             {"kind": "unit_cost", "amount": 4, "currency": "GBP", "per": "cake", "said": "each cake £4 in ingredients"},
             {"kind": "fixed_cost", "amount": 600, "currency": "GBP", "period": "month", "label": "rent",
              "said": "rent £600 a month", "field": "unit_economics"}]
    reading, asked, _ = _asked(answers, typed)
    assert any(r.startswith("fixed_cost ") for r in reading.refused)
    assert "fixed_costs" in asked


# --- weeks counted in words code cannot read around them
def _capacity_asked(text, typed_weeks=None):
    answers = {"business_model": "38 lei/kg.", "service_capacity": text}
    item = {"kind": "capacity", "amount": 60, "of": "kg", "period": "day", "days_a_week": 7,
            "said": text.split(",")[0], "field": "service_capacity"}
    if typed_weeks:
        item["weeks_a_year"] = typed_weeks
    typed = [{"kind": "price", "amount": 38, "currency": "RON", "per": "kg", "said": "38 lei/kg"}, item]
    _, asked, _ = _asked(answers, typed)
    return "capacity" in asked


def test_weeks_counted_in_another_language_ask_the_capacity():
    # The words round the count say whether the weeks are worked, shut or a course's
    # length ("cierro 3 semanas", "cada 2 semanas"), and code reads them in English only.
    assert _capacity_asked("60 kg a day, 7 days a week, socotim 30 de saptamani", 30)
    assert _capacity_asked("60 kg a day, 7 days a week, socotim 30 de saptamani")
    assert _capacity_asked("60 kg a day, 7 days a week, cierro 3 semanas en agosto", 49)


def test_weeks_counted_in_english_are_read_and_not_asked_for_that():
    assert not _capacity_asked("60 kg a day, 7 days a week, 30 weeks a year", 30)


# --- several rates or prices for one thing, nothing saying which
def test_two_daily_capacities_for_different_days_are_asked_not_one_kept():
    answers = {"business_model": "Zirconia crown $45.",
               "service_capacity": "The milling machine does max 12 crowns a day. We work Monday to Friday full "
                                   "and Saturday half day, so 6 on Saturday."}
    typed = [{"kind": "price", "amount": 45, "currency": "USD", "per": "crown", "said": "Zirconia crown $45"},
             {"kind": "capacity", "amount": 12, "of": "crown", "period": "day",
              "said": "max 12 crowns a day", "field": "service_capacity"},
             {"kind": "capacity", "amount": 6, "of": "crown", "period": "day",
              "said": "6 on Saturday", "field": "service_capacity"}]
    _, asked, _ = _asked(answers, typed)
    assert "capacity" in asked


def test_two_daily_capacities_for_two_seasons_are_asked():
    answers = {"business_model": "£10 a wash.", "service_capacity": "12 a day in winter, 20 a day in summer."}
    typed = [{"kind": "price", "amount": 10, "currency": "GBP", "per": "wash", "said": "£10 a wash"},
             {"kind": "capacity", "amount": 12, "of": "wash", "period": "day", "said": "12 a day in winter",
              "field": "service_capacity"},
             {"kind": "capacity", "amount": 20, "of": "wash", "period": "day", "said": "20 a day in summer",
              "field": "service_capacity"}]
    _, asked, _ = _asked(answers, typed)
    assert "capacity" in asked


def test_one_daily_capacity_said_twice_is_not_asked():
    answers = {"business_model": "£18 a repair.",
               "service_capacity": "I can do about 12 repairs a day, Tuesday to Saturday. 12 a day is my most."}
    typed = [{"kind": "price", "amount": 18, "currency": "GBP", "per": "repair", "said": "£18 a repair"},
             {"kind": "capacity", "amount": 12, "of": "repair", "period": "day", "days_a_week": 5,
              "said": "about 12 repairs a day", "field": "service_capacity"}]
    _, asked, _ = _asked(answers, typed)
    assert "capacity" not in asked


def test_a_former_price_and_the_price_now_for_one_unit_are_asked_not_the_first_taken():
    answers = {"business_model": "Last crop dem gi wi 9,500 a box, dis crop dem seh 8,000. So 8,000 it is fi now."}
    typed = [{"kind": "price", "amount": 9500, "currency": "JMD", "per": "box", "said": "9,500 a box"},
             {"kind": "price", "amount": 8000, "currency": "JMD", "per": "box", "said": "8,000"}]
    _, asked, _ = _asked(answers, typed)
    assert "price" in asked


def test_a_price_now_and_a_price_later_for_one_unit_are_asked():
    answers = {"business_model": "$95 a tray now, $120 a tray once I'm known."}
    typed = [{"kind": "price", "amount": 95, "currency": "USD", "per": "tray", "said": "$95 a tray now"},
             {"kind": "price", "amount": 120, "currency": "USD", "per": "tray", "said": "$120 a tray once I'm known"}]
    _, asked, _ = _asked(answers, typed)
    assert "price" in asked


def test_one_price_said_in_two_currencies_is_not_asked_for_that():
    answers = {"business_model": "£40 a kit (about €46)."}
    typed = [{"kind": "price", "amount": 40, "currency": "GBP", "per": "kit", "said": "£40 a kit"},
             {"kind": "price", "amount": 46, "currency": "EUR", "per": "kit", "said": "€46"}]
    _, asked, figures = _asked(answers, typed)
    assert "price" not in asked and figures["price"][0] == 40


def test_two_prices_for_two_units_are_not_asked_for_that_alone():
    answers = {"business_model": "Full tray $95, feed like 10-12 people. Half tray $55."}
    typed = [{"kind": "price", "amount": 95, "currency": "USD", "per": "full tray", "said": "Full tray $95"},
             {"kind": "price", "amount": 55, "currency": "USD", "per": "half tray", "said": "Half tray $55"}]
    _, asked, figures = _asked(answers, typed)
    assert "price" not in asked and figures["price"][0] == 95


# --- a cost paid in some months of the year only
def test_a_monthly_cost_paid_only_in_named_months_is_asked():
    answers = {"fixed_costs": "Zoom Business ₱1,100/month. FB ads ₱15k a month pero during review season lang, "
                              "Feb to May at Aug to Nov."}
    typed = [{"kind": "fixed_cost", "amount": 1100, "currency": "PHP", "period": "month", "label": "Zoom",
              "said": "Zoom Business ₱1,100/month", "field": "fixed_costs"},
             {"kind": "fixed_cost", "amount": 15000, "currency": "PHP", "period": "month", "label": "FB ads",
              "said": "FB ads ₱15k a month", "field": "fixed_costs"}]
    reading, asked, _ = _asked(answers, typed)
    assert "fixed_costs" in asked
    assert any("months" in r for r in reading.refused)


def test_a_monthly_cost_the_reader_says_is_paid_in_part_of_the_year_is_asked():
    answers = {"fixed_costs": "Аренда киоска 30 000 в месяц, только летом. Телефон 2 000 в месяц."}
    typed = [{"kind": "fixed_cost", "amount": 30000, "currency": "RUB", "period": "month", "label": "аренда",
              "months_a_year": 3, "said": "Аренда киоска 30 000 в месяц, только летом", "field": "fixed_costs"},
             {"kind": "fixed_cost", "amount": 2000, "currency": "RUB", "period": "month", "label": "телефон",
              "said": "Телефон 2 000 в месяц", "field": "fixed_costs"}]
    _, asked, _ = _asked(answers, typed)
    assert "fixed_costs" in asked


def test_months_named_without_a_span_ask_nothing():
    for text, said in (("Rent £900 a month, may go up in March.", "Rent £900 a month"),
                       ("Jul and Aug I close but rent is still £1,100 a month.", "rent is still £1,100 a month")):
        amount = 900 if "900" in said else 1100
        typed = [{"kind": "fixed_cost", "amount": amount, "currency": "GBP", "period": "month", "label": "rent",
                  "said": said, "field": "fixed_costs"}]
        _, asked, figures = _asked({"fixed_costs": text}, typed)
        assert "fixed_costs" not in asked and figures["fixed_costs"] == amount, text


def test_a_monthly_cost_with_one_month_named_is_not_asked_for_that():
    answers = {"fixed_costs": "Rent £400 a month. Insurance £420 a year, paid in March."}
    typed = [{"kind": "fixed_cost", "amount": 400, "currency": "GBP", "period": "month", "label": "rent",
              "said": "Rent £400 a month", "field": "fixed_costs"},
             {"kind": "fixed_cost", "amount": 420, "currency": "GBP", "period": "year", "label": "insurance",
              "said": "Insurance £420 a year", "field": "fixed_costs"}]
    _, asked, figures = _asked(answers, typed)
    assert "fixed_costs" not in asked and figures["fixed_costs"] == 435


def test_a_cost_refused_as_another_kind_in_the_cost_of_a_sale_asks_that_cost():
    typed = [BEIRUT_READ[0],
             {"kind": "startup_cost", "amount": 90, "currency": "USD", "label": "zirconia disc",
              "said": "One zirconia disc is $90", "field": "unit_economics"},
             BEIRUT_READ[2]]
    reading, asked, _ = _asked(BEIRUT, typed)
    assert any(r.startswith("startup_cost ") for r in reading.refused)
    assert "unit_cost" in asked


# --- the review of 2026-12-10, each finding as a test
def _answered(key, text, typed, answers=None):
    answers = {**(answers or {})}
    reading = qr.read(answers, "", model=Model({"quantities": typed}), answered={key: text})
    shown = qr.payload(answers, "", reading, [], None, {key: text})
    return reading, [k for q in shown["questions"] for k in (q.get("covers") or [q["key"]])]


def test_the_founders_answer_about_a_part_year_cost_is_taken_not_asked_again():
    text = "Rent £600 a month, plus the pitch £80 a month from April to October."
    typed = [{"kind": "fixed_cost", "amount": 600, "currency": "GBP", "period": "month", "label": "rent",
              "said": "Rent £600 a month", "field": qr.ANSWER_PREFIX + "fixed_costs"},
             {"kind": "fixed_cost", "amount": 80, "currency": "GBP", "period": "month", "label": "pitch",
              "said": "the pitch £80 a month from April to October", "field": qr.ANSWER_PREFIX + "fixed_costs",
              "months_a_year": 7}]
    reading, asked = _answered("fixed_costs", text, typed)
    assert "fixed_costs" not in asked and not reading.refused
    ctx = qr._context(quantity.correction_fields((), {"fixed_costs": text}), "", list(reading.quantities))
    assert abs(qr._figures(ctx)["fixed_costs"] - (600 + 80 * 7 / 12)) < 0.01


def test_the_founders_answer_about_weeks_in_their_language_is_taken_not_asked_again():
    text = "60 kg pe zi, 6 zile pe saptamana, 30 de saptamani pe an."
    typed = [{"kind": "capacity", "amount": 60, "of": "kg", "period": "day", "days_a_week": 6, "weeks_a_year": 30,
              "said": "60 kg pe zi", "field": qr.ANSWER_PREFIX + "capacity"}]
    reading, asked = _answered("capacity", text, typed)
    assert "capacity" not in asked and not reading.refused


def test_a_cost_beside_a_part_year_one_is_not_refused_with_it():
    answers = {"fixed_costs": "Rent £600 a month, plus the pitch £80 a month from April to October."}
    typed = [{"kind": "fixed_cost", "amount": 600, "currency": "GBP", "period": "month", "label": "rent",
              "said": "Rent £600 a month", "field": "fixed_costs"},
             {"kind": "fixed_cost", "amount": 80, "currency": "GBP", "period": "month", "label": "pitch",
              "said": "the pitch £80 a month", "field": "fixed_costs"}]
    reading, asked, _ = _asked(answers, typed)
    assert "fixed_costs" in asked
    assert [r for r in reading.refused if "some months" in r] and not [r for r in reading.refused if "Rent" in r]
    assert "startup_costs" not in asked


def test_months_named_inside_a_cost_s_own_words_are_part_of_the_year():
    answers = {"fixed_costs": "Rent £900 a month. Extra staff £1,500 a month in July and August."}
    typed = [{"kind": "fixed_cost", "amount": 900, "currency": "GBP", "period": "month", "label": "rent",
              "said": "Rent £900 a month", "field": "fixed_costs"},
             {"kind": "fixed_cost", "amount": 1500, "currency": "GBP", "period": "month", "label": "staff",
              "said": "Extra staff £1,500 a month", "field": "fixed_costs"}]
    _, asked, _ = _asked(answers, typed)
    assert "fixed_costs" in asked


def test_month_words_that_are_not_a_part_of_the_year_ask_nothing():
    for text, said in (("Ads £300 a month, may drop in June.", "Ads £300 a month"),
                       ("Rent here may be £900 a month.", "Rent here may be £900 a month"),
                       ("Loyer 800 € par mois, ouvert sept jours sur sept.", "Loyer 800 € par mois"),
                       ("Rent £800 a month, lease Jan to Dec.", "Rent £800 a month")):
        cur = "EUR" if "€" in text else "GBP"
        amount = 300 if "300" in said else 900 if "900" in said else 800
        typed = [{"kind": "fixed_cost", "amount": amount, "currency": cur, "period": "month", "label": "rent",
                  "said": said, "field": "fixed_costs"}]
        _, asked, _ = _asked({"fixed_costs": text}, typed)
        assert "fixed_costs" not in asked, text


def test_a_months_count_given_as_text_is_read():
    assert quantity._part_of_the_year("3") and not quantity._part_of_the_year("12")


def test_a_unit_in_an_inflecting_script_matches_the_founders_ending():
    answers = {"business_model": "Стрижка 1500 рублей за человека."}
    typed = [{"kind": "price", "amount": 1500, "currency": "RUB", "per": "человек", "said": "1500 рублей за человека"}]
    reading = qr.read(answers, "", model=Model({"quantities": typed}))
    assert not reading.refused and reading.quantities


def test_words_keep_their_vowel_signs():
    assert quantity._unit("किलो") == "किलो" and quantity._unit("किलो") != quantity._unit("केला")


def test_korean_days_and_weeks_are_still_read():
    from packs.market_research_next import day_names
    assert day_names.counted("120일 영업", 120)
    assert day_names.weeks_in_other_words("주 5일, 연 48주 근무") == [48.0]


def test_a_price_with_and_without_vat_is_one_price():
    answers = {"business_model": "£100 a session plus VAT, so £120 a session to the client."}
    typed = [{"kind": "price", "amount": 100, "currency": "GBP", "per": "session", "vat": "excluded",
              "said": "£100 a session plus VAT"},
             {"kind": "price", "amount": 120, "currency": "GBP", "per": "session", "vat": "included",
              "said": "£120 a session to the client"}]
    _, asked, _ = _asked(answers, typed)
    assert "price" not in asked


def test_weeks_counted_in_english_that_no_reading_placed_ask_the_capacity():
    text = ("My processing and delivery capacity is eight cords per week, working Monday, Wednesday and Friday "
            "only. I operate from the first week of May through the last week of November, which I count as 30 weeks.")
    answers = {"business_model": "$358.00 per cord.", "service_capacity": text}
    item = {"kind": "capacity", "amount": 8, "of": "cord", "period": "week", "days_a_week": 3,
            "said": "eight cords per week, working Monday, Wednesday and Friday only", "field": "service_capacity"}
    price = {"kind": "price", "amount": 358, "currency": "CAD", "per": "cord", "said": "$358.00 per cord"}
    _, asked, _ = _asked(answers, [price, item])
    assert "capacity" in asked
    reading, _, _ = _asked(answers, [price, {**item, "weeks_a_year": 30}])
    assert not reading.refused and reading.quantities[1]["weeks_a_year"] == 30
