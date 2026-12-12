"""What fourteen unseen made-up businesses showed on 2026-12-10, each from its cause.

One rule runs through them: a figure is used when code can check it against the founder's
own words, and is asked of the founder when it cannot. Nothing is filled in silence.

- more ways an amount is written are recognised ("7 500 zł", "R2m", "forty grand", "a
  tenner", "45c"), so fewer figures have to be asked;
- a count of weeks or days the reader gives stands where the answer says that number of
  that unit ("I work 46 weeks", "80 spraying days");
- a figure given for each of several is multiplied by the one count of them the founder
  gives, and a cost with no such count is asked, never taken once;
- a figure for several of its periods is that ("every two months", "a fortnight");
- a price the founder calls the usual one is the price, whichever was listed first;
- a figure the gate refused, or one only the older reader gives, is asked.
"""
import pytest

from packs.market_research_next import day_names, plain, said_amount
from packs.market_research_next.analysis import revenue_plan
from packs.market_research_next.quantity import _spanned, accepted, founder_numbers, readback
from test_treadle_days_and_each import context
from test_treadle_quantity_reader import _cost, _read


# --- how an amount is written
@pytest.mark.parametrize("text, want", [
    ("7 500 zł a month", [7500]), ("wood 1 250 + 3 400 zł", [1250, 3400]), ("R2m a year", [2e6]),
    ("forty grand a year", [40000]), ("about a grand.", [1000]), ("2 grand in rent", [2000]),
    ("a tenner a board", [10]), ("a fiver", [5]), ("45c a unit", [0.45]),
    # and what is not one
    ("a grand opening", []), ("3 grand pianos", [3]), ("a 5m walk", [5]), ("45cm wide", [45]),
    ("in 2026 120 homes", [2026, 120]), ("6 days 100 cuts", [6, 100]), ("45 c", [45]),
])
def test_an_amount_is_read_as_founders_write_it(text, want):
    assert [value for value, _, _ in said_amount.spans(text)] == pytest.approx(want)


def test_a_short_period_after_a_slash_is_the_period():
    assert plain.plain("$79/mo per member, $290/mth + GST, $9,600/yr, 20 a wk") == (
        "$79 a month per member, $290 a month + GST, $9,600 a year, 20 a week")
    # A day's name in another language is not a week in the gate's eyes: it is left alone there.
    assert plain.periods("8 Inspektionen am Tag, Montag bis Freitag.") == "8 Inspektionen am Tag, Montag bis Freitag."


# --- the reader's count of weeks and days, where the answer says it
@pytest.mark.parametrize("text, weeks, said", [
    ("Call it 30 weeks.", 30, True), ("I work 46 weeks", 46, True), ("46 working weeks", 46, True),
    ("an invoice every 2 weeks", 2, False), ("booked 6 weeks ahead", 6, False), ("I take 4 weeks off", 4, False),
    ("started 3 weeks ago", 3, False), ("130 weeks", 30, False), ("46 weeks", 30, False),
])
def test_weeks_said_without_a_year_are_weeks_worked_only_as_they_are_said(text, weeks, said):
    assert day_names.weeks_said(text, weeks) is said


def _hours(answer, weeks):
    item = {"kind": "capacity", "amount": 40, "of": "hour", "period": "week", "weeks_a_year": weeks, "field": "service_capacity",
            "said": "About 40 hours a week"}
    kept, _, _ = accepted([item], {"service_capacity": answer})
    return kept[0].yearly()


def test_the_readers_weeks_stand_only_where_the_answer_says_them():
    assert _hours("About 40 hours a week. I work 46 weeks.", 46) == 40 * 46
    # The reader's own guess, with nothing in the answer to rest on, is not taken.
    assert _hours("About 40 hours a week.", 46) == 40 * 52
    # Weeks off are not weeks worked: the reader's six is not the year.
    assert _hours("About 40 hours a week. I take 6 weeks off.", 6) == 40 * 52


def test_a_count_of_days_with_one_word_between_is_a_count_of_days():
    assert day_names.counted("200 acres a day. Reckon on 80 spraying days a year", 80)
    assert not day_names.counted("80 covers most days", 80)
    assert not day_names.counted("80 seats", 80)


@pytest.mark.parametrize("text, named", [("solo se renta sábados y domingos", True), ("samedis et dimanches", True),
                                         ("Montag bis Freitag", True), ("we are ready for lunch", False)])
def test_days_named_in_the_plural_in_another_language_are_days_named(text, named):
    assert day_names.named(text) is named


# --- a figure given for each of several
def _costs(items, said):
    numbers = founder_numbers(context(items, said))
    return [line["amount"] for line in numbers.fixed_costs()[0]], numbers


def test_a_cost_for_each_is_multiplied_by_the_one_thing_counted_in_its_own_sentence():
    said = "3 kitchen hands, 40k each monthly. Gas around 20k monthly."
    items = [{"kind": "count", "amount": 3, "of": "kitchen hand", "said": "3 kitchen hands"},
             {"kind": "fixed_cost", "amount": 40000, "currency": "NGN", "period": "month", "said": "40k each monthly"},
             {"kind": "fixed_cost", "amount": 20000, "currency": "NGN", "period": "month", "said": "Gas around 20k monthly"}]
    amounts, numbers = _costs(items, said)
    assert sorted(amounts) == [20000, 120000]
    assert "3 at ₦40,000" in next(line["said"] for line in readback(numbers) if line["what"] == "Fixed costs")


def test_a_count_in_another_sentence_multiplies_nothing_and_the_cost_is_refused():
    said = "We have 3 ovens. Cleaners 40k each monthly."
    items = [{"kind": "count", "amount": 3, "of": "oven", "said": "3 ovens"},
             {"kind": "fixed_cost", "amount": 40000, "currency": "NGN", "period": "month", "said": "Cleaners 40k each monthly"}]
    kept, _, refused = accepted(items, said)
    assert [q.kind for q in kept] == ["count"]
    assert refused == ["fixed_cost given for each of several, with no one count of them beside it: 'Cleaners 40k each monthly'"]


def test_a_cost_by_the_hour_with_no_count_of_hours_is_not_a_cost_for_a_month():
    said = "A bookkeeper 20 hrs a week at £30 an hour."
    cost = {"kind": "fixed_cost", "amount": 30, "currency": "GBP", "per": "hour", "period": "month", "said": "£30 an hour"}
    kept, _, refused = accepted([cost], said)
    assert not kept and refused[0].startswith("fixed_cost given for each hour")
    # And the founder is asked for the month's figure, in words that say why.
    _, asked, _ = _read({"fixed_costs": said}, [cost])
    assert "given for each of several" in asked["fixed_costs"] and "£30 an hour" in asked["fixed_costs"]


def test_each_month_is_a_month_and_not_each_of_several():
    amounts, _ = _costs([_cost(250, "Storage is £250 each month")], "Storage is £250 each month.")
    assert amounts == [250]


def test_a_capacity_for_each_of_several_is_that_for_all_of_them():
    said = "Three boats. Each boat is out about 4 trips a week."
    items = [{"kind": "count", "amount": 3, "of": "boat", "said": "Three boats"},
             {"kind": "capacity", "amount": 4, "of": "trip", "per": "boat", "period": "week",
              "said": "Each boat is out about 4 trips a week"}]
    kept, _, refused = accepted(items, said)
    capacity = next(q for q in kept if q.kind == "capacity")
    assert not refused and capacity.times == 3 and capacity.yearly() == 3 * 4 * 52
    # With no count of boats it is asked, as a cost for each of several is: standing as said
    # for one boat it was wrong in silence once nothing read the words a second time
    # (one reader per figure, 2026-12-11).
    kept, _, refused = accepted(items[1:], "Each boat is out about 4 trips a week.")
    assert not kept and refused[0].startswith("capacity given for each boat")


# --- a figure for several of its periods
@pytest.mark.parametrize("words, span", [
    ("the electric is about €180 every two months", ("month", 2)), ("every other week", ("week", 2)),
    ("$150 a fortnight", ("week", 2)), ("paid fortnightly", ("week", 2)), ("rent £900 a quarter", ("month", 3)),
    ("£900 quarterly", ("month", 3)), ("a quarter of the takings", None), ("£60 every month", None),
])
def test_the_words_say_when_a_figure_is_for_several_of_its_periods(words, span):
    assert _spanned(words) == span


@pytest.mark.parametrize("said, amount, month", [
    ("The electric is about €180 every two months", 180, 90), ("Mowing is €150 a fortnight", 150, 325),
    ("Rent is €900 a quarter", 900, 300),
])
def test_a_cost_for_several_periods_is_a_month_of_it(said, amount, month):
    cost = {"kind": "fixed_cost", "amount": amount, "currency": "EUR", "period": "month", "said": said}
    amounts, numbers = _costs([cost], said + ".")
    assert amounts == pytest.approx([month])
    assert f"€{month} a month, from €{amount} every" in next(l["said"] for l in readback(numbers) if l["what"] == "Fixed costs")


# --- the price the founder calls the usual one
def _prices(said, *items):
    return founder_numbers(context([{"kind": "price", "currency": "GBP", **item} for item in items], said)).price().amount


def test_the_price_called_the_usual_one_is_the_price_whichever_was_listed_first():
    trim = {"amount": 18, "per": "trim", "said": "A trim is £18"}
    colour = {"amount": 60, "per": "colour", "said": "a colour £60"}
    usual = {"amount": 45, "per": "visit", "said": "A usual visit comes to £45"}
    assert _prices("A trim is £18, a colour £60. A usual visit comes to £45.", trim, colour, usual) == 45
    # None called the usual one: the first stands, as before.
    assert _prices("A trim is £18, a colour £60.", trim, colour) == 18
    # A figure the founder takes back for their own average.
    peak = {"amount": 140, "per": "night", "said": "£140 a night in August"}
    season = {"amount": 105, "per": "night", "said": "averaged over the season it is £105 a night"}
    assert _prices("£140 a night in August. No, averaged over the season it is £105 a night.", peak, season) == 105


# --- a figure nobody could check is asked
def test_a_figure_the_gate_refused_is_asked_and_not_filled_from_the_wording():
    # The reader understood it; code cannot find 40,000 in these words, and refuses it.
    answers = {"success_target": "Forty big ones a year in sales, from 50 regulars."}
    goal = {"kind": "goal_sales", "amount": 40000, "currency": "GBP", "period": "year", "said": "Forty big ones a year in sales"}
    _, asked, _ = _read(answers, [goal])
    assert asked["goal"].startswith("We could not check a figure for your") and "Forty big ones" in asked["goal"]


def test_a_refused_cost_is_asked_even_where_the_founders_own_total_would_agree():
    # One reader per figure: no second reading of the words counts the two leases, so the
    # founder's "about £3,200" settles nothing. The refused lease is asked, and the sum is
    # the lines read, never filled in.
    answers = {"fixed_costs": "Two van leases at £420 each, wages £2,250, insurance £140",
               "monthly_cost_estimate": "About £3,200 a month once both vans are going"}
    read = [_cost(420, "Two van leases at £420 each"), _cost(2250, "wages £2,250"), _cost(140, "insurance £140")]
    for estimate in (answers["monthly_cost_estimate"], ""):
        figures, asked, _ = _read({**answers, "monthly_cost_estimate": estimate}, read)
        assert figures["fixed_costs"] == 2390 and "given for each of several" in asked["fixed_costs"]


def test_a_figure_the_reader_did_not_give_is_asked_and_not_read_from_the_words():
    # The typed reader read the answer and gave no price: there is no price, and it is asked.
    figures, asked, _ = _read({"business_model": "We charge £35 a visit."}, [])
    assert figures["price"] is None and "could not read a figure" in asked["price"]


# --- what an independent review of the batch found (2026-12-10)
def test_a_goal_for_several_of_its_periods_is_a_year_of_that():
    from packs.market_research_next.analysis import revenue_plan as plan

    said = "£6,000 a quarter in sales"
    goal = {"kind": "goal_sales", "amount": 6000, "currency": "GBP", "period": "month", "said": said, "field": "success_target"}
    ctx = context([goal], said + ".")
    ctx["prep"]["venture"]["customer_inputs"]["intake"]["facts"] = {"success_target": said + "."}
    assert plan.goal_of(ctx)["yearly"] == 24000 and plan.money_target_of(ctx) == 24000
    shown = next(line for line in readback(founder_numbers(ctx)) if line["what"] == "Goal")
    assert "every 3 months" in shown["read"] and "£24,000 a year" in shown["read"]


def test_a_price_by_the_fortnight_keeps_its_fortnight_as_its_unit():
    # Only a cost of the month or a goal has a period that is always the calendar's.
    price = {"kind": "price", "amount": 60, "currency": "GBP", "per": "dog", "said": "£60 a fortnight per dog"}
    kept, _, _ = accepted([price], "£60 a fortnight per dog.")
    assert kept[0].every == 1


@pytest.mark.parametrize("words", ["£4 per quarter pound of sweets", "£20 per quarter hour", "every quarter-mile"])
def test_a_quarter_of_something_is_not_a_quarter_of_the_year(words):
    assert _spanned(words) is None


@pytest.mark.parametrize("text, named", [
    ("I teach 6 martial arts classes a day", False), ("3 montage edits a day", False), ("two martinis", False),
    ("geschlossen montags", True), ("Samstage und Sonntage", True),
])
def test_a_plural_day_is_a_days_name_with_a_plural_ending_and_no_other_word(text, named):
    assert day_names.named(text) is named


def test_a_capacity_for_all_of_several_is_shown_back_as_that():
    said = "Three boats. Each boat is out about 4 trips a week."
    items = [{"kind": "price", "amount": 30, "currency": "GBP", "per": "trip", "said": "£30 a trip", "field": "business_model"},
             {"kind": "count", "amount": 3, "of": "boat", "said": "Three boats"},
             {"kind": "capacity", "amount": 4, "of": "trip", "per": "boat", "period": "week",
              "said": "Each boat is out about 4 trips a week"}]
    numbers = founder_numbers(context(items, "£30 a trip. " + said))
    assert numbers.capacity("trip")["amount"] == 12 and numbers.capacity("trip")["yearly"] == 12 * 52
    shown = next(line for line in readback(numbers) if line["what"] == "Capacity")
    assert shown["read"].startswith("12 trips a week") and "3 boats at 4 each" in shown["read"]


def test_a_second_mistaken_record_of_a_price_already_read_asks_nothing():
    answers = {"business_model": "I charge £50 per session."}
    read = [{"kind": "price", "amount": 50, "currency": "GBP", "per": "session", "said": "£50 per session"},
            {"kind": "price", "amount": 99, "currency": "GBP", "per": "session", "said": "£50 per session"}]
    figures, asked, _ = _read(answers, read)
    assert figures["price"][0] == 50 and "price" not in asked


@pytest.mark.parametrize("text, code, plain_form", [
    ("I pay 500 on yearly insurance", "GBP", "I pay 500 on yearly insurance"),
    ("Cost 20 for the daily coffee", "GBP", "Cost 20 for the daily coffee"),
    ("Water around 30k monthly.", "NGN", "Water around 30000 a month."),
    ("Room 30c", "USD", "Room 30c"), ("2.9% + 30c", "USD", "2.9% + $0.30"),
    ("a fiver each", "GBP", "£5 each"), ("a fiver each", "AED", "a fiver each"),
])
def test_the_plain_form_leaves_what_is_not_a_rate_or_not_money(text, code, plain_form):
    assert plain.plain(text, code) == plain_form


def test_a_sign_filed_under_another_currency_is_left_as_the_founder_wrote_it():
    from packs.market_research_next import money

    assert money.before("C$") == "C$" and money.before("R") == money.before("ZAR") == "R"


# --- what a third unseen set showed (2026-12-10): twelve more businesses, after the fixes above
def test_a_cost_for_a_season_is_no_months_cost_and_is_asked():
    said = "Two pickers every season, £1,400 between them. The till is £6 a month."
    costs = [{"kind": "fixed_cost", "amount": 1400, "currency": "GBP", "said": "£1,400 between them"}, _cost(6, "£6 a month")]
    kept, _, refused = accepted(costs, said)
    assert [q.amount for q in kept] == [6]
    assert refused == ["fixed_cost for a season, which is no number of months: '£1,400 between them'"]
    _, asked, _ = _read({"fixed_costs": said}, costs)
    assert "£1,400 between them" in asked["fixed_costs"]
    # A cost by the month that happens to mention the season is a month's cost.
    kept, _, refused = accepted([_cost(300, "£300 a month in the season")], "Pitch fee is £300 a month in the season.")
    assert [q.amount for q in kept] == [300] and not refused


def test_a_number_beside_the_money_in_a_quote_is_not_the_money():
    said = "A 4 kW set for a small house is around Rs. 6.5 lac."
    quote = "4 kW set for a small house is around Rs. 6.5 lac"
    price = {"kind": "price", "currency": "PKR", "per": "set", "said": quote}
    kept, _, refused = accepted([{**price, "amount": 4}, {**price, "amount": 650000}], said)
    assert [q.amount for q in kept] == [650000]
    assert refused == [f"price 4 is not the amount of money in its quote: {quote!r}"]
    # Where the quote marks no amount as money, the reader's number stands as before.
    kept, _, refused = accepted([{"kind": "price", "amount": 35, "currency": "USD", "per": "cut", "said": "thirty-five a cut"}],
                                "It is thirty-five a cut.")
    assert [q.amount for q in kept] == [35] and not refused


def test_the_answer_to_how_much_can_be_served_stands_over_a_rate_from_another_answer():
    items = [{"kind": "price", "amount": 35, "currency": "USD", "per": "cut", "said": "$35 a cut", "field": "business_model"},
             {"kind": "capacity", "amount": 14, "of": "cut", "period": "day", "days_a_week": 5,
              "said": "14 cuts on a full day", "field": "service_capacity"},
             {"days_a_week": 5, "said": "Tuesday through Saturday", "field": "service_capacity"},
             {"kind": "capacity", "amount": 50, "of": "cut", "period": "week", "said": "about 50 cuts a week",
              "field": "customer_evidence"}]
    answers = {"business_model": "$35 a cut.", "service_capacity": "I can turn 14 cuts on a full day. Tuesday through Saturday.",
               "customer_evidence": "I do about 50 cuts a week myself."}
    ctx = {"prep": {"venture": {"customer_inputs": {"description": "A barber.", "intake": {"facts": answers, "quantities": items}}}}}
    numbers = founder_numbers(ctx)
    # The days were on a record of their own, with no kind: read for the answer, not refused.
    assert not numbers.refused
    assert numbers.capacity("cut")["yearly"] == 14 * 5 * 52


def test_a_price_summed_up_in_the_words_around_its_quote_is_the_price():
    said = "£7 a foot is how it is done here. Most are six footers, so think of it as £42 a tree."
    assert _prices(said, {"amount": 7, "per": "foot", "said": "£7 a foot"}, {"amount": 42, "per": "tree", "said": "£42 a tree"}) == 42


def test_a_refusal_of_other_words_than_the_price_read_is_still_asked():
    answers = {"business_model": "A small set is around £6,500, a large one is £15,000 to £16,000."}
    read = [{"kind": "price", "amount": 6500, "currency": "GBP", "per": "set", "said": "A small set is around £6,500"},
            {"kind": "price", "amount": 15000, "currency": "GBP", "per": "set", "said": "£15,000 to £16,000"}]
    _, asked, _ = _read(answers, read)
    assert "£15,000 to £16,000" in asked["price"]


def test_a_letter_sign_marks_money_only_as_the_business_own_currency():
    from packs.market_research_next.quantity import _money_in

    assert _money_in("around Rs. 6.5 lac", "PKR") == [650000] and _money_in("around Rs. 6.5 lac", "GBP") == []
    assert _money_in("Ksh 500 a tin", "KES") == [500] and _money_in("R480 a medical", "ZAR") == [480]


# --- the second review of the day (2026-12-10) attacked the rules above with phrases
def _kept(items, said):
    kept, _, refused = accepted(items, said)
    return [(q.amount, q.usual) for q in kept], refused


def _a_price(amount, said, per="cut"):
    return {"kind": "price", "amount": amount, "currency": "GBP", "per": per, "said": said}


def test_words_that_sum_up_mark_a_price_only_where_the_sum_is_in_the_answer():
    # "comes to" is said of any fee: with no sum behind it, it marks nothing.
    said = "A cut is £30, a colour £60. Delivery comes to £5."
    kept, _ = _kept([_a_price(30, "A cut is £30"), _a_price(60, "a colour £60", "colour"),
                     _a_price(5, "Delivery comes to £5", "delivery")], said)
    assert kept == [(30, False), (60, False), (5, False)]
    # The sum is another price of the answer times a number the answer says: 7 x 6.
    said = "£7 a foot is how it is done here. Most are six footers, so think of it as £42 a tree."
    kept, _ = _kept([_a_price(7, "£7 a foot", "foot"), _a_price(42, "£42 a tree", "tree")], said)
    assert kept == [(7, False), (42, True)]


def test_the_usual_price_is_the_one_its_own_words_call_usual():
    said = "A small cut is £30 and a large cut is £60 and the usual is £45 a cut."
    kept, _ = _kept([_a_price(30, "A small cut is £30"), _a_price(60, "a large cut is £60"),
                     _a_price(45, "the usual is £45 a cut")], said)
    assert kept == [(30, False), (60, False), (45, True)]


def test_a_number_said_as_a_rate_beside_a_marked_amount_is_still_money():
    quote = "35 per cut, kids 20 pounds"
    kept, refused = _kept([_a_price(35, quote), _a_price(20, quote)], "I charge 35 per cut, kids 20 pounds.")
    assert kept == [(35, False), (20, False)] and not refused
    quote = "Rent is 1200 a month, plus £50 insurance"
    kept, _, refused = accepted([_cost(1200, quote), _cost(50, quote)], quote + ".")
    assert [q.amount for q in kept] == [1200, 50] and not refused


def test_one_letter_is_a_sign_only_as_written_against_its_number():
    from packs.market_research_next.quantity import _money_in

    assert _money_in("room R 5 is 40", "ZAR") == [] and _money_in("Page P 5", "BWP") == []
    assert _money_in("R480 a medical", "ZAR") == [480] and _money_in("KSh 500 a tin", "KES") == [500]


def test_the_readers_count_of_days_is_not_taken_from_a_record_of_its_own():
    items = [{"kind": "capacity", "amount": 16, "of": "cut", "period": "day", "said": "16 cuts a day", "field": "service_capacity"},
             {"days_a_week": 3, "said": "3 days to clear", "field": "service_capacity"}]
    answers = {"service_capacity": "I can do 16 cuts a day. Deposits take 3 days to clear."}
    ctx = {"prep": {"venture": {"customer_inputs": {"description": "A barber.", "intake": {"facts": answers, "quantities": items}}}}}
    assert founder_numbers(ctx).capacity("cut")["days_a_week"] is None


def test_the_capacity_answer_stands_on_a_day_rate_with_no_days_and_its_days_are_asked():
    # Set C (2026-12-11): passed over, a figure from another answer stood in for the founder's
    # own capacity in silence. Since step 7 its days are asked on the review page instead.
    items = [{"kind": "capacity", "amount": 8, "of": "cut", "period": "day", "said": "About 8 a day", "field": "service_capacity"},
             {"kind": "capacity", "amount": 40, "of": "cut", "period": "week", "said": "40 cuts a week", "field": "customer_evidence"}]
    answers = {"service_capacity": "About 8 a day.", "customer_evidence": "I do 40 cuts a week, 3 days."}
    ctx = {"prep": {"venture": {"customer_inputs": {"description": "A barber.", "intake": {"facts": answers, "quantities": items}}}}}
    numbers = founder_numbers(ctx)
    assert numbers.capacity("cut")["said"] == "About 8 a day"
    assert _asked_of_days("About 8 a day.", [items[0]])


def test_per_cut_to_a_letter_is_a_period_and_not_pence():
    from packs.market_research_next import plain, said_amount

    assert plain.plain("I give the lad £10 p/w cash.", "GBP") == "I give the lad £10 a week cash."
    assert plain.plain("Lease € 389,- p/m.", "EUR") == "Lease €389,- a month."
    assert set(said_amount.numbers_in("£10 p/w")) == {10.0} and set(said_amount.numbers_in("50p a go")) == {0.5}


# --- step 7 (2026-12-10): which days a business opens is asked, never taken as every day
def _asked_of_days(capacity_answer, items):
    answers = {"business_model": "$35 a cut.", "service_capacity": capacity_answer}
    price = {"kind": "price", "amount": 35, "currency": "USD", "per": "cut", "said": "$35 a cut", "field": "business_model"}
    _, asked, _ = _read(answers, [price, *items])
    return asked.get("capacity", "")


def test_a_rate_by_the_day_with_no_days_said_is_asked():
    rate = {"kind": "capacity", "amount": 16, "of": "cut", "period": "day", "said": "16 cuts a day", "field": "service_capacity"}
    ask = _asked_of_days("I can do 16 cuts a day.", [rate])
    assert "every day of the year" in ask and "16 cuts a day" in ask and "We could not tell" in ask
    # Said with its days, or said to be every day, nothing is left to ask.
    # The days are the reader's count (days_a_week), checked against the words.
    assert not _asked_of_days("I can do 16 cuts a day, Tuesday to Saturday.", [{**rate, "days_a_week": 5}])
    assert not _asked_of_days("I can do 16 cuts a day, five days a week.", [{**rate, "days_a_week": 5}])
    assert not _asked_of_days("I can do 16 cuts a day and we are open every day.", [rate])
    # "All year round" says the weeks, not the days of the week: still asked.
    assert _asked_of_days("I can do 16 cuts a day, all year round.", [rate])
    assert _asked_of_days("I can do 16 cuts a day, all year round.", [{**rate, "days_a_week": 7}])
    assert _asked_of_days("I can do 16 cuts a day. Dye takes 7 days to set.", [rate])
    # "Daily" is the rate, and "every day" inside the rate's own words is the rate too.
    daily = {**rate, "said": "16 cuts"}
    assert _asked_of_days("My daily capacity is 16 cuts.", [daily])
    assert _asked_of_days("I do 16 cuts every day.", [{**rate, "said": "16 cuts every day"}])
    # A rate by the week or the month says its own days.
    week = {**rate, "amount": 80, "period": "week", "said": "80 cuts a week"}
    assert not _asked_of_days("I can do 80 cuts a week.", [week])


# --- the paid run of 2026-12-10: one place in the founder's words is one figure
def test_an_article_the_reader_cut_from_an_amount_is_put_back():
    said = "Maybe a buck fifty a head. I want to do a hundred and twenty thousand a year."
    read = [{"kind": "unit_cost", "amount": 1.5, "currency": "USD", "per": "head", "said": "buck fifty a head"},
            {"kind": "goal_sales", "amount": 120000, "currency": "USD", "period": "year",
             "said": "hundred and twenty thousand a year"}]
    kept, _, refused = accepted(read, said)
    assert [(q.amount, q.said) for q in kept] == [(1.5, "a buck fifty a head"),
                                                  (120000, "a hundred and twenty thousand a year")]
    assert not refused
    # Words that mean another amount without it are still refused: "fifty" is not 1.50.
    kept, _, refused = accepted([{"kind": "unit_cost", "amount": 1.5, "currency": "USD", "said": "fifty a head"}],
                                "It costs fifty a head.")
    assert not kept and refused


def test_one_cost_quoted_twice_is_counted_once():
    said = "Rent £2,100 a month. Electric about £260 a month."
    read = [_cost(2100, "£2,100 a month"), _cost(2100, "Rent £2,100 a month"), _cost(260, "Electric about £260 a month")]
    kept, _, refused = accepted(read, said)
    assert [(q.amount, q.said) for q in kept] == [(2100, "Rent £2,100 a month"), (260, "Electric about £260 a month")]
    assert not refused
    # Two costs of the same amount in two places are two costs.
    kept, _, _ = accepted([_cost(300, "Van £300 a month"), _cost(300, "storage £300 a month")],
                          "Van £300 a month, storage £300 a month.")
    assert [q.amount for q in kept] == [300, 300]


def test_two_prices_of_one_amount_in_one_quote_stay_two():
    quote = "$50 a session, $50 for kids"
    read = [{"kind": "price", "amount": 50, "currency": "USD", "per": "session", "said": quote},
            {"kind": "price", "amount": 50, "currency": "USD", "per": "kid", "said": quote}]
    kept, _, _ = accepted(read, quote + ".")
    assert sorted(q.per for q in kept) == ["kid", "session"]


def test_the_review_of_one_figure_per_place():
    # Two corrections typed on their own lines are two places, though they sit at the same
    # point of their own lines.
    said = {"fixed_costs": "Rent £800 a month. Fuel £700 a month.",
            "number_corrections": "Rent now £900 a month\nFuel now £900 a month"}
    read = [_cost(800, "Rent £800 a month", field="fixed_costs"), _cost(700, "Fuel £700 a month", field="fixed_costs"),
            _cost(900, "Rent now £900 a month", field="number_corrections"),
            _cost(900, "Fuel now £900 a month", field="number_corrections")]
    kept, _, _ = accepted(read, said)
    assert sorted(q.said for q in kept if q.amount == 900) == ["Fuel now £900 a month", "Rent now £900 a month"]
    # Two costs of one amount in one sentence: neither is merged into the other.
    kept, _, _ = accepted([_cost(500, "Rent £500"), _cost(500, "Rent £500, adverts £500 a month")],
                          "Rent £500, adverts £500 a month.")
    assert [q.amount for q in kept] == [500, 500]
    # Of two quotes of one figure, the one that holds no other amount is kept.
    kept, _, _ = accepted([_cost(260, "electric £260 a month, rent £2,100"), _cost(260, "electric £260 a month")],
                          "Electric £260 a month, rent £2,100.")
    assert [q.said for q in kept] == ["electric £260 a month"]


def test_a_reading_the_article_before_it_would_change_is_refused():
    kept, _, refused = accepted([{"kind": "unit_cost", "amount": 50, "currency": "USD", "said": "buck fifty a head"}],
                                "Maybe a buck fifty a head.")
    assert not kept and refused == ["unit_cost 50 is not what its words say with the \"a\" before them: 'buck fifty a head'"]
    # An article before an amount in digits changes nothing: "a 5 kW system" is still 5 kW.
    kept, _, _ = accepted([{"kind": "count", "amount": 5, "of": "kw", "said": "5 kW system"}], "It is a 5 kW system.")
    assert [q.amount for q in kept] == [5]


# --- step 8, part 1 (2026-12-10): no day is assumed, by the week or by the year
def test_weeks_alone_do_not_say_the_days():
    from packs.market_research_next.quantity import Quantity

    q = Quantity(kind="capacity", amount=6, of="repair", period="day", weeks_a_year=46, said="6 repairs a day")
    assert q.days_a_year() is None                     # was 7 x 46
    assert Quantity(kind="capacity", amount=6, of="repair", period="day", days_a_week=4, weeks_a_year=46,
                    said="x").days_a_year() == 4 * 46
    rate = {"kind": "capacity", "amount": 6, "of": "cut", "period": "day", "weeks_a_year": 46,
            "said": "6 cuts a day", "field": "service_capacity"}
    assert "every day of the year" in _asked_of_days("I can do 6 cuts a day, and I work 46 weeks a year.", [rate])


def test_the_founder_saying_every_day_is_seven_days():
    # The reader gives the weeks it was told; the days it leaves out are the founder's words.
    rate = {"kind": "capacity", "amount": 16, "of": "cut", "period": "day", "said": "16 cuts a day",
            "weeks_a_year": 50, "field": "service_capacity"}
    answers = {"service_capacity": "I can do 16 cuts a day and we are open every day, 50 weeks a year."}
    ctx = {"prep": {"venture": {"customer_inputs": {"description": "A barber.", "intake": {"facts": answers, "quantities": [rate]}}}}}
    cap = founder_numbers(ctx).capacity("cut")
    assert cap["days_a_week"] == 7 and cap["yearly"] == 16 * 7 * 50
    # Said as the rate itself, "every day" is the rate and not the days: asked.
    rate = {**rate, "said": "16 cuts every day"}
    answers = {"service_capacity": "I do 16 cuts every day."}
    ctx = {"prep": {"venture": {"customer_inputs": {"description": "A barber.", "intake": {"facts": answers, "quantities": [rate]}}}}}
    assert founder_numbers(ctx).capacity("cut")["days_a_week"] is None


def test_the_review_of_step_8_part_1():
    from packs.market_research_next.analysis import economics
    from packs.market_research_next.quantity import every_day_said

    # The weeks said and not the days: every day of those weeks, the most, and said so.
    rate = {"kind": "capacity", "amount": 6, "of": "repair", "period": "day", "weeks_a_year": 46,
            "said": "I can do 6 repairs a day, 46 weeks a year", "field": "service_capacity"}
    price = {"kind": "price", "amount": 60, "currency": "GBP", "per": "repair", "said": "£60 per repair", "field": "business_model"}
    answers = {"business_model": "Repairs at £60 per repair.", "service_capacity": "I can do 6 repairs a day, 46 weeks a year."}
    ctx = {"prep": {"venture": {"customer_inputs": {"description": "Repairs.", "intake": {"facts": answers, "quantities": [price, rate]}}}}}
    found = {f["key"]: f for f in economics.figures(ctx)["figures"]}
    assert found["capacity_year"]["value"] == 6 * 7 * 46 and "were not said" in found["capacity_year"]["formula"]
    assert "break_even_day" not in found
    # The same from the wording alone.
    ctx = {"prep": {"venture": {"customer_inputs": {"description": "Repairs.", "intake": {"facts": answers}}}}}
    found = {f["key"]: f for f in economics.figures(ctx)["figures"]}
    assert "break_even_day" not in found
    # Every day, said of opening or working, in a sentence that takes no day away.
    assert every_day_said("We are open every day.") and every_day_said("Open 7 days a week.") and every_day_said("open daily")
    for no in ("Open every day except Sunday.", "We are not open every day.", "I post on Instagram every day.",
               "Returns accepted within 365 days.", "I do 16 cuts every day.", "Open daily but closed Mondays."):
        assert not every_day_said(no), no


def test_a_price_whose_words_name_two_units_is_for_one_of_each():
    def per(said, reader_per, text):
        kept, _, _ = accepted([{"kind": "price", "amount": 35, "currency": "GBP", "per": reader_per, "said": said}], text)
        return [q.per for q in kept]

    assert per("£35 an hour per student", "hour", "£35 an hour per student.") == ["student-hour"]
    assert per("£35 a night per guest", "night", "£35 a night per guest.") == ["guest-night"]
    # A period of the calendar is the period, not a second unit.
    assert per("£35 per seat per month", "seat", "£35 per seat per month.") == ["seat"]
    assert per("£35 a subscriber per annum", "subscriber", "£35 a subscriber per annum.") == ["subscriber"]


# --- the line set re-read under the start-up instructions (2026-12-10)
def test_a_quotes_closing_stop_does_not_carry_the_next_sentence_into_it():
    text = "Truck R14,200 pm. Two sisters at R28k each pm. Booth calibration R9,600 once a year."
    read = [{"kind": "count", "amount": 2, "of": "sister", "said": "Two sisters at R28k each pm.", "field": "fixed_costs"},
            {"kind": "fixed_cost", "amount": 28000, "currency": "ZAR", "per": "sister", "period": "month",
             "said": "Two sisters at R28k each pm.", "field": "fixed_costs"}]
    kept, _, refused = accepted(read, {"fixed_costs": text})
    assert [(q.amount, q.times) for q in kept if q.kind == "fixed_cost"] == [(28000, 2.0)] and not refused


def test_pm_and_pa_after_money_are_a_month_and_a_year_and_after_a_time_the_afternoon():
    from packs.market_research_next import plain

    assert plain.periods("Two sisters at R28k each pm.") == "Two sisters at R28k each a month."
    assert plain.periods("Salary R100k pa") == "Salary R100k a year"
    assert plain.periods("Rent GBP 900 pm") == "Rent GBP 900 a month"
    for time in ("We close at 5 pm.", "doors at 7 pm sharp", "Open 9am to 5pm."):
        assert plain.periods(time) == time


def test_every_refusal_begins_with_the_kind_it_refused_so_it_is_asked():
    # A refusal that did not name its kind reached no question: wages of 56,000 a month left
    # the fixed costs in silence.
    kept, _, refused = accepted([_cost(400, "a one-off £400 fee")], "There is a one-off £400 fee.")
    assert not kept and refused[0].startswith("fixed_cost ")
    _, asked, _ = _read({"fixed_costs": "Rent £800 a month. There is a one-off £400 fee."},
                        [_cost(800, "Rent £800 a month"), _cost(400, "a one-off £400 fee")])
    assert "fixed_costs" in asked


def test_each_outside_the_figures_own_words_multiplies_nothing():
    # Read from the words leading into a figure, "each" made one cost the next one's (two
    # reviews, 2026-12-10). Where the reader quotes too little, the readers disagree and the
    # founder is asked: a needless question, not a wrong figure.
    said = "Four vans. In the season each van is out about 5 nights a week, 30 weeks a year."
    read = [{"kind": "count", "amount": 4, "of": "van", "said": "Four vans", "field": "service_capacity"},
            {"kind": "capacity", "amount": 5, "of": "night", "period": "week", "weeks_a_year": 30,
             "said": "5 nights a week", "field": "service_capacity"}]
    kept, _, _ = accepted(read, {"service_capacity": said})
    assert [q.times for q in kept if q.kind == "capacity"] == [1.0]
    said = "Two drivers on ₹15,000 a month each with fuel ₹8,000 a month."
    read = [{"kind": "count", "amount": 2, "of": "driver", "said": "Two drivers"},
            {"kind": "fixed_cost", "amount": 15000, "currency": "INR", "period": "month", "said": "Two drivers on ₹15,000 a month each"},
            {"kind": "fixed_cost", "amount": 8000, "currency": "INR", "period": "month", "said": "fuel ₹8,000 a month"}]
    kept, _, refused = accepted(read, said)
    # The fuel is not multiplied; the wages are either for each driver or asked, never wrong.
    costs = sorted((q.amount, q.times) for q in kept if q.kind == "fixed_cost")
    assert (8000, 1.0) in costs and (8000, 2.0) not in costs
    assert (15000, 2.0) in costs or any(r.startswith("fixed_cost given for each") for r in refused)
    # Quoted whole, a total stays a total: the "each" belongs to the number after it.
    read = [{"kind": "count", "amount": 4, "of": "van", "said": "4 vans", "field": "service_capacity"},
            {"kind": "capacity", "amount": 12, "of": "job", "period": "day",
             "said": "12 jobs a day across all of them with each van doing 4", "field": "service_capacity"}]
    # Code cannot tell that "each" from the one in "10 cuts a day each, the three of us": a
    # capacity is asked, never multiplied and never kept for one in silence (2026-12-11).
    kept, _, refused = accepted(read, {"service_capacity": "4 vans, 12 jobs a day across all of them with each van doing 4."})
    assert not [q for q in kept if q.kind == "capacity"] and refused[0].startswith("capacity given for each")


# --- the review of start-up costs (2026-12-10)
def test_each_after_the_figure_does_not_multiply_it():
    said = "3 vans, 12 jobs a day across all of them with each van doing 4."
    read = [{"kind": "count", "amount": 3, "of": "van", "said": "3 vans", "field": "service_capacity"},
            {"kind": "capacity", "amount": 12, "of": "job", "period": "day", "said": "12 jobs a day across all of them",
             "field": "service_capacity"}]
    kept, _, refused = accepted(read, {"service_capacity": said})
    # Never multiplied: the "each van" after the quote may be the 4's, so the founder is asked.
    assert not [q for q in kept if q.kind == "capacity"] and refused[0].startswith("capacity may be for each van")
    kept, _, refused = accepted([_cost(900, "Rent £900 a month")], "Rent £900 a month for the unit where I see each customer.")
    assert [q.amount for q in kept] == [900] and not refused


def test_a_cost_paid_once_is_never_a_monthly_cost_and_rent_beside_a_deposit_stays_rent():
    said = "To get going I need the pressure washer, £1,800 bought outright, and a £500 deposit on the van."
    kept, _, refused = accepted([_cost(1800, "the pressure washer, £1,800 bought outright"), _cost(500, "a £500 deposit on the van")], said)
    assert not kept and all(r.startswith("fixed_cost paid once") for r in refused)
    said = "Rent is £900, and the deposit is £1,800 up front."
    kept, _, refused = accepted([{"kind": "startup_cost", "amount": 900, "currency": "GBP", "said": "Rent is £900"}], said)
    assert not kept and refused[0].startswith("startup_cost not said to be paid once")


def test_none_is_only_an_answer_that_says_none_and_nothing_more():
    from packs.market_research_next.quantity import _NONE_SAID

    for yes in ("none", "None.", "nothing", "no costs", "no start-up costs", "zero", "0"):
        assert _NONE_SAID.match(yes), yes
    for no in ("no more than £5,000", "none yet but about £3k", "Nothing much, maybe £2k", "no idea yet",
               "zero apart from the £1,800 washer", "Nothing decided yet"):
        assert not _NONE_SAID.match(no), no


def test_a_refusal_that_holds_its_own_colon_keeps_its_quote():
    from packs.market_research_next.quantity_reader import _doubted

    got = _doubted(["goal_pay per groom, an amount for each sale and not a goal: 'I keep about £34 a groom'",
                    "fixed_cost could not be read (bad: value): 'Rent: £700'"])
    assert got["goal"][0] == "I keep about £34 a groom" and got["fixed_costs"][0] == "Rent: £700"


def test_pm_after_a_time_is_the_afternoon_whatever_comes_before_it():
    from packs.market_research_next import plain

    for time in ("Open 9 am – 5 pm", "Kids club 3:30 - 6 pm", "Doors open: 7 pm", "Classes Tue, Thu, 6 pm"):
        assert plain.periods(time) == time, time


def test_two_units_only_for_a_stretch_of_service_per_person():
    def per(said, reader_per):
        kept, _, _ = accepted([{"kind": "price", "amount": 2, "currency": "GBP", "per": reader_per, "said": said}], said + ".")
        return [q.per for q in kept]

    assert per("£2 per item per order", "item") == ["item"]
    assert per("£2 a ticket per adult", "ticket") == ["ticket"]
    assert per("£2 an hour per student", "hour") == ["student-hour"]



def test_the_second_review_of_start_up_costs():
    from packs.market_research_next import plain

    # A deposit cut from its amount by a colon, or named only in the reader's label, is not a month's cost.
    kept, _, refused = accepted([_cost(1800, "£1,800")], "Deposit: £1,800.")
    assert not kept and refused[0].startswith("fixed_cost paid once")
    kept, _, refused = accepted([_cost(1800, "£1,800", label="deposit")], "Van £1,800.")
    assert not kept and refused[0].startswith("fixed_cost paid once")
    # "Each time", "each one": no thing.
    kept, _, _ = accepted([{"kind": "price", "amount": 10, "currency": "GBP", "per": "class", "said": "£10 a class each time"}],
                          "It is £10 a class each time.")
    assert [q.per for q in kept] == ["class"]
    # Times, after any kind of word.
    for time in ("5.30 pm", "9-5 pm", "9am-5pm", "Last orders SUN 4 pm"):
        assert plain.periods(time) == time

def test_each_after_a_quote_naming_a_counted_thing_is_asked_never_multiplied():
    # Three reviews (2026-12-10 and 11): read from words outside the quote, "each" made rent a
    # cost for each of 30 clients; ignored, it left "2 techs at $62K/yr each" counted once.
    for text, recs in [
            ("2 techs at $62K/yr each. Office $1,850/mo.",
             [{"amount": 2, "field": "f", "kind": "count", "of": "tech", "said": "2 techs"},
              {"amount": 62000, "currency": "USD", "field": "f", "kind": "fixed_cost", "period": "year", "said": "$62K/yr"}]),
            ("Rent £1,200 a month and I see each client at home. I have 30 clients.",
             [{"amount": 30, "field": "f", "kind": "count", "of": "client", "said": "30 clients"},
              {"amount": 1200, "currency": "GBP", "field": "f", "kind": "fixed_cost", "period": "month", "said": "Rent £1,200 a month"}])]:
        kept, _, refused = accepted(recs, {"f": text})
        assert not [q for q in kept if q.kind == "fixed_cost"] and refused, text
    # With nothing counted, or another figure's words, the figure stands as said.
    for text, quote in [("We run 3 vans, lease 1,500 a month each, office 500 a month.", "500 a month"),
                        ("Rent £900 a month and each cleaner gets £12 an hour.", "Rent £900 a month")]:
        amount = 500 if quote.startswith("500") else 900
        recs = [{"amount": 3, "field": "f", "kind": "count", "of": "van", "said": "3 vans"},
                {"amount": amount, "currency": "GBP", "field": "f", "kind": "fixed_cost", "period": "month", "said": quote}]
        kept, _, _ = accepted(recs, {"f": text})
        assert [(q.amount, q.times) for q in kept if q.kind == "fixed_cost"] == [(amount, 1.0)], text


def test_a_corrected_daily_capacity_still_has_its_days_asked_and_never_borrows_another_answers():
    from packs.market_research_next import quantity_reader as qr

    items = [{"kind": "price", "amount": 35, "currency": "USD", "per": "cut", "said": "$35 a cut", "field": "business_model"},
             {"kind": "capacity", "amount": 8, "of": "cut", "period": "day", "said": "About 8 a day", "field": "service_capacity"},
             {"kind": "capacity", "amount": 6, "of": "cut", "period": "day", "days_a_week": 3,
              "said": "I do 6 a day, 3 days a week now", "field": "customer_evidence"},
             {"kind": "capacity", "amount": 10, "of": "cut", "period": "day", "said": "actually 10 a day",
              "field": "number_corrections"}]
    answers = {"business_model": "$35 a cut.", "service_capacity": "About 8 a day.",
               "customer_evidence": "I do 6 a day, 3 days a week now.", "number_corrections": "actually 10 a day"}
    ctx = {"prep": {"venture": {"customer_inputs": {"description": "A barber.", "intake": {"facts": answers, "quantities": items}}}}}
    numbers = founder_numbers(ctx)
    cap = numbers.capacity("cut")
    assert cap["amount"] == 10 and cap["days_a_week"] is None          # not the 3 days of what is done now
    asked = qr.questions(answers, "A barber.", numbers)
    assert [q for q in asked if q["key"] == "capacity" and q.get("days")]


# --- set D (2026-12-11): a rate by the day, its days, and a count times a rate
def test_day_names_say_which_days_a_capacity_runs_not_that_it_is_weekly():
    rate = {"kind": "capacity", "amount": 5, "of": "job", "period": "day", "days_a_week": 4,
            "said": "Thursday to Sunday, six till two. Five jobs a night tops"}
    kept, _, _ = accepted([rate], "Thursday to Sunday, six till two. Five jobs a night tops.")
    assert [(q.period, q.days_a_week) for q in kept] == [("day", 4)]


def test_a_single_day_still_makes_a_capacity_weekly():
    # A review (2026-12-11): with every day's name read as "which days", "3 weddings each
    # Friday" kept a reader's monthly period in silence. Only a range of days is days.
    rate = {"kind": "capacity", "amount": 3, "of": "wedding", "period": "month", "said": "3 weddings each Friday"}
    kept, _, _ = accepted([rate], "We do 3 weddings each Friday.")
    assert [q.period for q in kept] == ["week"]
