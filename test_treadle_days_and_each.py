"""Four rules the line set found wanting on 2026-12-09, each from its cause:

- a range of quotes ("from about £400 for a porch to £7,000 for a barn") is a range, and
  neither end is a price for each sale;
- which days are worked, said in a language other than English, still lets the reader's
  count of them stand;
- a business open part of the year runs its daily capacity over the days it is open;
- a cost given for each of several ("two drivers at ₹15,000 a month each") is that cost
  for each of them.
"""
import pytest

from packs.market_research_next import day_names, said_amount
from packs.market_research_next.quantity import (FounderNumbers, Quantity, accepted, founder_numbers, readback)


def _one(item, said):
    kept, _, refused = accepted([item], said)
    return kept[0] if kept else refused[0]


def context(quantities, said):
    return {"prep": {"venture": {"customer_inputs": {"description": said,
                                                     "intake": {"facts": {}, "quantities": quantities}}}}}


# --- a range said as "from ... to ..." with what each end is for
@pytest.mark.parametrize("text, ends", [
    ("They run from about £400 for a porch to £7,000 for a barn.", (400, 7000)),
    ("From £90 for a small room to around £450 for a whole floor", (90, 450)),
    ("between £300 for a day and £2,000 for a week", (300, 2000)),
    ("anywhere from two hundred pounds for a touch-up to nine hundred for a respray", (200, 900)),
    ("from 40 a head to 65 a head", (40, 65)),
])
def test_a_range_with_words_between_its_ends_is_a_range(text, ends):
    assert [(a, b) for a, b, _, _ in said_amount.ranges(text)] == [ends]


@pytest.mark.parametrize("text", [
    "£400 for a porch. £7,000 for a barn.",                    # two prices, each said on its own
    "Porches are £400 and barns go to auction",                 # one amount
    "£30 a cut, and £12 for a beard trim",                      # a list, not a range
    "From March we charge £30 a cut to anyone who books",       # "from" a date, "to" a person
    "I moved from the market in 2019. A cut is £30, a shave £12 to finish",   # "from" in another sentence
    "from £400 for a porch; a barn is £7,000 to do",            # the ends are in different clauses
    "from £20 a head, kids go to £10",                          # a range runs from the lower to the higher
    "from £30 each to 10 or more, £25 each",
])
def test_two_amounts_that_are_not_the_ends_of_a_range(text):
    assert said_amount.ranges(text) == []


def test_neither_end_of_a_range_of_quotes_is_a_price():
    words = {"business_model": "Every job is priced on a visit. They run from about £400 for a porch to £7,000 for a barn.",
             "fixed_costs": "Unit rent £300 a month."}
    kept, _, refused = accepted([
        {"kind": "price", "amount": 400, "currency": "GBP", "per": "job", "said": "£400 for a porch"},
        {"kind": "price", "amount": 7000, "currency": "GBP", "per": "job", "said": "£7,000 for a barn"},
        {"kind": "fixed_cost", "amount": 300, "currency": "GBP", "period": "month", "label": "rent", "said": "Unit rent £300 a month"}],
        words)
    assert [q.kind for q in kept] == ["fixed_cost"]
    assert len(refused) == 2 and all("range" in r for r in refused)


# --- which days, in any language
@pytest.mark.parametrize("text", [
    "Abierto jueves a domingo", "Ouvert du mardi au samedi", "Geöffnet Dienstag bis Samstag",
    "Aperto da martedì a sabato", "Aberto de terça-feira a sábado", "Open Tuesday to Saturday",
    "营业时间为星期二至星期六", "火曜日から土曜日まで", "Otwarte od wtorku do soboty: wtorek, środa",
])
def test_a_day_of_the_week_is_heard_in_any_language(text):
    assert day_names.named(text)


@pytest.mark.parametrize("text", ["", "200 a day when the weather holds", "We bake every morning and sell out by noon",
                                  "sold 40 last month", "Abierto todo el año",
                                  # a name of two words is met as words, not inside others (review, 2026-12-09)
                                  "A ready lunch service for a study lunch club", "the dielectric shop"])
def test_words_that_name_no_day(text):
    assert not day_names.named(text)


def test_the_readers_count_of_days_stands_when_the_days_are_named_in_another_language():
    rate = {"kind": "capacity", "amount": 90, "of": "crepe", "period": "day", "days_a_week": 5, "said": "90 crepes a day"}
    assert _one(rate, "About 90 crepes a day. Ouvert du mardi au samedi.").days_a_week == 5
    assert _one(rate, "About 90 crepes a day. Abierto de martes a sábado.").yearly() == 90 * 5 * 52
    # Where the answer says nothing of days in any language, the reader's count is still dropped.
    assert _one(rate, "About 90 crepes a day when the weather holds.").days_a_week is None


# --- open part of the year
def test_a_daily_rate_runs_over_the_days_of_the_year_the_business_is_open():
    q = Quantity(kind="capacity", amount=60, of="ride", period="day", days_open_a_year=120)
    assert q.yearly() == 60 * 120 and q.days_a_year() == 120
    with pytest.raises(ValueError):
        Quantity(kind="capacity", amount=60, of="ride", period="day", days_open_a_year=400)
    with pytest.raises(ValueError):
        Quantity(kind="capacity", amount=60, of="ride", period="day", days_open_a_year=0)


def test_days_open_a_year_stand_only_when_the_answer_says_that_number():
    rate = {"kind": "capacity", "amount": 60, "of": "ride", "period": "day", "days_open_a_year": 120, "said": "60 rides a day"}
    said = "About 60 rides a day. We open from Easter to the end of October, 120 days in all."
    kept = _one(rate, said)
    assert kept.days_open_a_year == 120 and kept.yearly() == 60 * 120
    # In words too: the same recogniser that checks every other amount.
    assert _one(rate, "About 60 rides a day, open a hundred and twenty days a year.").days_open_a_year == 120
    # The number said of something else is not days open, and neither is one the weeks worked rule out.
    assert _one(rate, "About 60 rides a day, 120 seats on the big wheel.").days_open_a_year is None
    # 120 days cannot be in 10 weeks, and no reading placed the weeks: asked.
    assert isinstance(_one(rate, "About 60 rides a day, 10 weeks a year, 120 days in all."), str)
    assert _one({**rate, "days_open_a_year": 60}, "About 60 rides a day, 10 weeks a year, 60 days in all.").yearly() == 3600
    # In the founder's language: the word for days is the published one for every language.
    assert _one(rate, "About 60 rides a day. Abierto 120 días al año.").days_open_a_year == 120
    assert _one(rate, "About 60 rides a day. Ouvert 120 jours par an.").days_open_a_year == 120
    # A number of days the answer never says is the reader's own sum: dropped, as days a week are.
    assert _one(rate, "About 60 rides a day. We open from Easter to the end of October.").days_open_a_year is None
    assert _one({**rate, "days_open_a_year": 200}, said).days_open_a_year is None
    # Not on a rate by the week or the month, whose period is already the founder's count.
    weekly = {**rate, "period": "week", "said": "60 rides a week"}
    assert _one(weekly, "60 rides a week, 120 days in all").days_open_a_year is None


def test_the_capacity_used_and_its_read_back_show_the_days_open():
    said = "£8 a ride. About 60 rides a day. We open from Easter to the end of October, 120 days in all."
    numbers = founder_numbers(context([
        {"kind": "price", "amount": 8, "currency": "GBP", "per": "ride", "said": "£8 a ride"},
        {"kind": "capacity", "amount": 60, "of": "ride", "period": "day", "days_open_a_year": 120, "said": "60 rides a day"}], said))
    cap = numbers.capacity("ride")
    assert cap["yearly"] == 7200 and cap["days_a_year"] == 120
    line = next(l for l in readback(numbers) if l["what"] == "Capacity")
    assert line["read"] == "60 rides a day, 120 days a year, so 7,200 a year"


# --- a cost for each of several
EACH = "Depot rent ₹30,000 a month, two drivers ₹15,000 a month each."


def test_a_cost_for_each_of_several_is_that_cost_for_each_of_them():
    numbers = founder_numbers(context([
        {"kind": "fixed_cost", "amount": 30000, "currency": "INR", "period": "month", "label": "Depot rent", "said": "Depot rent ₹30,000 a month"},
        {"kind": "count", "amount": 2, "of": "driver", "said": "two drivers"},
        {"kind": "fixed_cost", "amount": 15000, "currency": "INR", "period": "month", "per": "driver", "label": "drivers",
         "said": "two drivers ₹15,000 a month each"}], EACH))
    lines, unknown = numbers.fixed_costs()
    assert not unknown and sorted(l["amount"] for l in lines) == [30000, 30000]
    shown = next(l for l in readback(numbers) if l["what"] == "Fixed costs")
    assert shown["read"] == "₹60,000 a month across 2 items"
    assert "2 at ₹15,000" in shown["said"]


def test_the_founders_own_total_of_costs_for_each_is_still_their_total():
    # The items stand and the total of them is not added again (review, 2026-12-09: ₹120,000).
    said = "Depot rent ₹30,000 a month, two drivers ₹15,000 a month each, so ₹60,000 in all."
    numbers = founder_numbers(context([
        {"kind": "fixed_cost", "amount": 30000, "currency": "INR", "period": "month", "label": "Depot rent", "said": "Depot rent ₹30,000 a month"},
        {"kind": "count", "amount": 2, "of": "driver", "said": "two drivers"},
        {"kind": "fixed_cost", "amount": 15000, "currency": "INR", "period": "month", "per": "driver", "label": "drivers",
         "said": "two drivers ₹15,000 a month each"},
        {"kind": "fixed_cost", "amount": 60000, "currency": "INR", "period": "month", "label": "all costs", "said": "so ₹60,000 in all"}], said))
    assert sum(l["amount"] for l in numbers.fixed_costs()[0]) == 60000


def test_a_cost_is_for_each_only_when_the_founders_words_say_so():
    # The reader names a thing the cost is "per"; the founder says it is for both.
    said = "Depot rent ₹30,000 a month, two drivers, ₹30,000 a month for both."
    numbers = founder_numbers(context([
        {"kind": "count", "amount": 2, "of": "driver", "said": "two drivers"},
        {"kind": "fixed_cost", "amount": 30000, "currency": "INR", "period": "month", "per": "driver", "label": "drivers",
         "said": "₹30,000 a month for both"}], said))
    assert [l["amount"] for l in numbers.fixed_costs()[0]] == [30000]


def test_a_cost_for_each_sale_is_not_multiplied_by_a_count_of_sales():
    said = "£4 an order. Rent £900 a month. The courier is £2 per order, about 300 orders."
    numbers = founder_numbers(context([
        {"kind": "price", "amount": 4, "currency": "GBP", "per": "order", "said": "£4 an order"},
        {"kind": "fixed_cost", "amount": 900, "currency": "GBP", "period": "month", "label": "rent", "said": "Rent £900 a month"},
        {"kind": "count", "amount": 300, "of": "order", "said": "about 300 orders"},
        {"kind": "fixed_cost", "amount": 2, "currency": "GBP", "per": "order", "label": "courier", "said": "The courier is £2 per order"}], said))
    assert sorted(l["amount"] for l in numbers.fixed_costs()[0]) == [2, 900]


def test_two_different_counts_of_the_thing_settle_nothing_and_the_cost_is_asked():
    said = "Three chairs now, six chairs by summer. The chair licence is £20 a month each."
    numbers = founder_numbers(context([
        {"kind": "count", "amount": 3, "of": "chair", "said": "Three chairs"},
        {"kind": "count", "amount": 6, "of": "chair", "said": "six chairs"},
        {"kind": "fixed_cost", "amount": 20, "currency": "GBP", "period": "month", "per": "chair", "label": "chair licence",
         "said": "The chair licence is £20 a month each"}], said))
    # Sixty, a hundred and twenty or twenty: the founder's to say, not one of them in silence.
    assert numbers.fixed_costs()[0] == []


def test_a_cost_for_each_with_no_count_of_them_is_not_a_figure_and_a_count_of_something_else_changes_nothing():
    cost = {"kind": "fixed_cost", "amount": 15000, "currency": "INR", "period": "month", "per": "driver", "label": "drivers",
            "said": "drivers ₹15,000 a month each"}
    said = "Depot rent ₹30,000 a month, drivers ₹15,000 a month each. Three vans."
    numbers = founder_numbers(context([cost, {"kind": "count", "amount": 3, "of": "van", "said": "Three vans"}], said))
    assert numbers.fixed_costs()[0] == []
    # A cost with no "each" is the founder's whole figure, whatever is counted beside it.
    whole = {"kind": "fixed_cost", "amount": 30000, "currency": "INR", "period": "month", "label": "two drivers",
             "said": "two drivers ₹30,000 a month"}
    numbers = founder_numbers(context([whole, {"kind": "count", "amount": 2, "of": "driver", "said": "two drivers"}],
                                      "two drivers ₹30,000 a month"))
    assert [l["amount"] for l in numbers.fixed_costs()[0]] == [30000]


def test_a_yearly_cost_for_each_is_a_month_of_all_of_them():
    said = "Three chairs, and the chair licence is £240 a year each."
    numbers = founder_numbers(context([
        {"kind": "count", "amount": 3, "of": "chair", "said": "Three chairs"},
        {"kind": "fixed_cost", "amount": 240, "currency": "GBP", "period": "year", "per": "chair", "label": "chair licence",
         "said": "the chair licence is £240 a year each"}], said))
    assert [l["amount"] for l in numbers.fixed_costs()[0]] == [60]
    assert isinstance(FounderNumbers(), FounderNumbers)
