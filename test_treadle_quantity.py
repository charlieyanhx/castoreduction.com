"""The founder's numbers as typed quantities: refused unless they are the founder's own
words, converted only through ratios the founder stated."""
from __future__ import annotations

import pytest

from packs.market_research_next.quantity import (FounderNumbers, Quantity, Ratio, Units, accepted,
                                                 founder_numbers)

SAID = ("£45 a night per guest, that includes VAT. linen and breakfast maybe £6 a guest. "
        "rent £1,200 a month, insurance £540 a year, laundry £40 a week, council tax I don't know yet. "
        "8 rooms, 2 guests a room, open friday to sunday, so about 200 guest nights a month. "
        "want £6k a month coming in by summer")


def context(quantities, said=SAID):
    return {"prep": {"venture": {"customer_inputs": {"description": said,
                                                     "intake": {"facts": {}, "quantities": quantities}}}}}


PRICE = {"kind": "price", "amount": 45, "currency": "GBP", "per": "guest night", "vat": "included",
         "said": "£45 a night per guest"}


# --- acceptance: the founder's own words, and the number in them
def test_a_quantity_quoting_the_founder_with_its_number_in_the_quote_is_accepted():
    quantities, ratios, refused = accepted([PRICE], SAID)
    assert [q.amount for q in quantities] == [45] and not refused
    assert quantities[0].per == "guest-night"


def test_a_paraphrased_quote_or_a_computed_amount_is_refused():
    paraphrased = {**PRICE, "said": "£45 per guest per night"}
    computed = {**PRICE, "amount": 1350, "said": "£45 a night per guest"}
    quantities, _, refused = accepted([paraphrased, computed], SAID)
    assert quantities == [] and len(refused) == 2
    assert "not in the founder's answers" in refused[0] and "not in its quote" in refused[1]


def test_numbers_in_words_thousands_cents_and_percents_count_as_said():
    said = "five days a week. goal about £6k. label 45 cents a jar. the card reader takes 2.5%"
    q, _, refused = accepted([
        {"kind": "goal_sales", "amount": 6000, "currency": "GBP", "period": "month", "said": "goal about £6k"},
        {"kind": "unit_cost", "amount": 0.45, "currency": "USD", "per": "jar", "said": "label 45 cents"},
        {"kind": "unit_cost", "share": 0.025, "said": "the card reader takes 2.5%"},
        {"kind": "count", "amount": 5, "of": "day", "said": "five days a week"}], said)
    assert len(q) == 4 and not refused


def test_a_malformed_quantity_is_refused_with_the_reason_and_the_rest_stand():
    bad = {"kind": "price", "amount": 45, "said": "£45 a night per guest"}       # no currency
    q, _, refused = accepted([bad, PRICE], SAID)
    assert len(q) == 1 and "currency" in refused[0]


def test_unknown_kinds_periods_and_impossible_values_are_rejected_at_construction():
    with pytest.raises(ValueError):
        Quantity(kind="revenue", amount=1, currency="USD")
    with pytest.raises(ValueError):
        Quantity(kind="price", amount=1, currency="USD", period="fortnight")
    with pytest.raises(ValueError):
        Quantity(kind="capacity", amount=10, period="day")                       # counts nothing
    with pytest.raises(ValueError):
        Quantity(kind="unit_cost", share=3)


# --- units: through stated ratios only
def test_units_follow_a_chain_of_stated_ratios_and_never_guess():
    units = Units([Ratio(48, "jars", "batch"), Ratio(12, "jars", "case")])
    assert units.factor("batch", "jar") == 48
    assert units.factor("batch", "case") == 4                       # batch -> jar -> case
    assert units.convert(3, "batches", "jars") == 144
    assert units.factor("batch", "pallet") is None


def test_a_ratio_of_one_makes_two_words_the_same_sale():
    assert Units([Ratio(1, "house", "visit")]).factor("visit", "house") == 1


# --- periods: working days, not calendar days
def test_a_daily_rate_runs_over_the_days_worked():
    q = Quantity(kind="capacity", amount=16, of="guest night", period="day", days_a_week=3)
    assert q.yearly() == 16 * 3 * 52 and q.days_a_year() == 156
    assert Quantity(kind="capacity", amount=16, of="guest night", period="day").yearly() == 16 * 365


def test_fixed_costs_are_monthly_and_unknown_ones_are_named_not_priced():
    numbers = founder_numbers(context([
        {"kind": "fixed_cost", "amount": 1200, "currency": "GBP", "period": "month", "label": "rent", "said": "rent £1,200 a month"},
        {"kind": "fixed_cost", "amount": 540, "currency": "GBP", "period": "year", "label": "insurance", "said": "insurance £540 a year"},
        {"kind": "fixed_cost", "amount": 40, "currency": "GBP", "period": "week", "label": "laundry", "said": "laundry £40 a week"},
        {"kind": "fixed_cost", "label": "council tax", "said": "council tax I don't know yet"}]))
    lines, unknown = numbers.fixed_costs()
    assert [l["amount"] for l in lines] == [1200, 45, round(40 * 52 / 12, 2)]
    assert unknown == ["council tax"]


# --- the calculator's questions
def test_the_cost_of_one_sale_is_put_in_the_unit_the_price_is_for():
    numbers = founder_numbers(context([
        PRICE,
        {"kind": "unit_cost", "amount": 6, "currency": "GBP", "per": "guest", "said": "linen and breakfast maybe £6 a guest"},
        {"ratio": True, "amount": 1, "unit": "guest", "per": "guest night", "said": "£45 a night per guest"}]))
    assert numbers.unit_cost() == 6


def test_a_cost_in_a_unit_no_ratio_connects_gives_no_cost_rather_than_a_guess():
    numbers = founder_numbers(context([
        PRICE, {"kind": "unit_cost", "amount": 6, "currency": "GBP", "per": "guest", "said": "linen and breakfast maybe £6 a guest"}]))
    assert numbers.unit_cost() is None


def test_capacity_in_another_unit_is_converted_through_the_founders_ratio():
    said = "one batch is 48 jars. i can do 3 batches a week"
    numbers = founder_numbers(context([
        {"kind": "capacity", "amount": 3, "of": "batch", "period": "week", "said": "i can do 3 batches a week"},
        {"ratio": True, "amount": 48, "unit": "jar", "per": "batch", "said": "one batch is 48 jars"}], said))
    cap = numbers.capacity("jar")
    assert cap["yearly"] == 3 * 52 * 48 and cap["noun"] == "jar"
    assert numbers.capacity("crate") is None


def test_a_record_with_no_quantities_reads_as_empty_so_the_calculator_falls_back():
    assert not founder_numbers(context([]))
    assert not founder_numbers({})
    assert isinstance(founder_numbers({}), FounderNumbers)


def test_a_quantity_survives_the_round_trip_through_the_survey_record():
    q = Quantity(kind="goal_pay", amount=4000, currency="USD", period="month", said="take home $4,000 a month")
    assert Quantity.from_dict(q.as_dict()) == q
    r = Ratio(5, "seat", "clinic", said="5 seats a clinic")
    assert Ratio.from_dict(r.as_dict()) == r


def test_units_are_one_singular_spelling_however_they_are_written():
    from packs.market_research_next.quantity import _unit
    assert [_unit(w) for w in ("Batches", "boxes", "glasses", "parties", "Dog days", "seats", "bus", "class")] == [
        "batch", "box", "glass", "party", "dog-day", "seat", "bus", "class"]


# --- the survey's side: the schema and the read-back
def test_the_readback_says_each_number_as_the_calculator_will_use_it():
    from packs.market_research_next.quantity import readback
    numbers = founder_numbers(context([
        PRICE,
        {"kind": "unit_cost", "share": 0.03, "said": "£45 a night per guest"},
        {"kind": "fixed_cost", "amount": 1200, "currency": "GBP", "period": "month", "label": "rent", "said": "rent £1,200 a month"},
        {"kind": "fixed_cost", "amount": 540, "currency": "GBP", "period": "year", "label": "insurance", "said": "insurance £540 a year"},
        {"kind": "fixed_cost", "label": "council tax", "said": "council tax I don't know yet"},
        {"kind": "capacity", "amount": 200, "of": "guest night", "period": "month", "said": "so about 200 guest nights a month"},
        {"kind": "goal_sales", "amount": 6000, "currency": "GBP", "period": "month", "said": "want £6k a month coming in"}]))
    read = {r["what"]: r["read"] for r in readback(numbers)}
    assert read["Price"] == "£45 per guest night, VAT included"
    assert read["Fixed costs"] == "£1,245 a month across 2 items"
    assert read["Not priced yet"].startswith("council tax")
    assert read["Capacity"] == "200 guest nights a month, so 2,400 a year"
    assert read["Goal"] == "£6,000 a month in sales (£72,000 a year)"


def test_every_field_of_a_quantity_and_a_ratio_is_in_the_schema():
    import dataclasses
    from packs.market_research_next.quantity import CODE_OWNED, SCHEMA
    allowed = set(SCHEMA["properties"]["quantities"]["items"]["properties"])
    # What code sets from the founder's words is not the reader's to give.
    assert {f.name for f in dataclasses.fields(Quantity)} - set(CODE_OWNED) <= allowed
    assert not set(CODE_OWNED) & allowed
    assert {f.name for f in dataclasses.fields(Ratio)} <= allowed


# --- shapes a live reading produced (2026-12-05)
def test_the_founders_overall_cost_estimate_is_not_added_to_their_itemised_costs():
    numbers = founder_numbers(context([
        {"kind": "fixed_cost", "amount": 1300, "currency": "GBP", "period": "month", "label": "all costs",
         "field": "monthly_cost_estimate", "said": "about £1,300 a month all told"},
        {"kind": "fixed_cost", "amount": 1200, "currency": "GBP", "period": "month", "label": "rent",
         "field": "fixed_costs", "said": "rent £1,200 a month"},
        {"kind": "fixed_cost", "amount": 600, "currency": "GBP", "period": "year", "label": "insurance",
         "field": "fixed_costs", "said": "insurance £600 a year"}],
        said="about £1,300 a month all told. rent £1,200 a month, insurance £600 a year"))
    lines, _ = numbers.fixed_costs()
    assert round(sum(l["amount"] for l in lines), 2) == 1250
    alone = founder_numbers(context([
        {"kind": "fixed_cost", "amount": 1300, "currency": "GBP", "period": "month", "label": "all costs",
         "field": "monthly_cost_estimate", "said": "about £1,300 a month all told"}],
        said="about £1,300 a month all told"))
    assert alone.fixed_costs()[0][0]["amount"] == 1300


def test_the_capacity_line_in_the_unit_sold_is_used_over_a_count_read_as_capacity():
    said = "8 beds, open friday to sunday, so about 400 guest nights a month max"
    numbers = founder_numbers(context([
        {"kind": "capacity", "amount": 8, "of": "bed", "period": "day", "days_a_week": 3, "said": "8 beds, open friday to sunday"},
        {"kind": "capacity", "amount": 400, "of": "guest night", "period": "month", "said": "about 400 guest nights a month"}],
        said=said))
    cap = numbers.capacity("guest night")
    assert cap["yearly"] == 4800 and cap["noun"] == "guest-night"
    assert numbers.capacity("room") is None


# --- review 2026-12-06: the words decide every label the reader gives
def words(**answers):
    return {"prep": {"venture": {"customer_inputs": {"description": "", "intake": {
        "facts": answers, "quantities": answers.pop("quantities")}}}}}


def test_a_quote_that_cuts_a_number_or_runs_across_two_answers_is_refused():
    cut = {"kind": "price", "amount": 12, "currency": "GBP", "per": "visit", "said": "£12"}
    assert accepted([cut], "£125 a visit")[0] == []
    assert accepted([{**cut, "said": "5 days", "kind": "count", "of": "day", "amount": 5}], "open 15 days a month")[0] == []
    across = {"kind": "price", "amount": 40, "currency": "GBP", "per": "visit", "said": "£40 a visit rent"}
    assert accepted([across], {"business_model": "£40 a visit", "fixed_costs": "rent £900"})[0] == []
    assert len(accepted([{**cut, "amount": 125, "said": "£125 a visit"}], "£125 a visit, more at weekends")[0]) == 1


def test_a_scaled_figure_is_accepted_only_as_the_amount_it_means():
    said = "label 65 cents. goal £6k a month. in five years, £1.2m. card fee 3%"
    cost = {"kind": "unit_cost", "currency": "USD", "said": "label 65 cents"}
    goal = {"kind": "goal_sales", "currency": "GBP", "period": "month", "said": "goal £6k a month"}
    big = {"kind": "goal_sales", "currency": "GBP", "said": "£1.2m"}
    kept, _, refused = accepted([{**cost, "amount": 65}, {**goal, "amount": 6}, {**big, "amount": 1.2},
                                 {**cost, "amount": 0.65}, {**goal, "amount": 6000}, {**big, "amount": 1_200_000}], said)
    assert [q.amount for q in kept] == [0.65, 6000, 1_200_000] and len(refused) == 3


def test_a_share_belongs_to_a_cost_of_one_sale_and_never_rides_with_an_amount():
    smuggled = {"kind": "price", "amount": 9999, "currency": "GBP", "per": "visit", "share": 0.03, "said": "3% fee"}
    kept, _, refused = accepted([smuggled, {"kind": "unit_cost", "share": 0.03, "said": "3% fee"}], "the card reader takes a 3% fee")
    assert [q.kind for q in kept] == ["unit_cost"] and "share" in refused[0]


def test_a_figure_with_no_amount_is_refused_unless_it_is_a_cost_not_priced_yet():
    from packs.market_research_next.quantity import readback
    said = "we can do loads of visits a week. rates I don't know yet"
    kept, _, refused = accepted([{"kind": "capacity", "of": "visit", "period": "week", "said": "loads of visits a week"},
                                 {"kind": "fixed_cost", "label": "rates", "said": "rates I don't know yet"}], said)
    assert [q.kind for q in kept] == ["fixed_cost"] and "needs its amount" in refused[0]
    assert readback(FounderNumbers(tuple(kept)))                      # and the read-back stands


def test_the_period_is_what_the_founders_words_say_not_what_the_reader_tagged():
    said = "rent £1,200 a month, insurance £600 a year, software £39, cleaner £60 a week"
    tagged = lambda label, amount, period, quote: {  # noqa: E731
        "kind": "fixed_cost", "amount": amount, "currency": "GBP", "label": label, "said": quote,
        **({"period": period} if period else {})}
    kept, _, _ = accepted([tagged("rent", 1200, "month", "rent £1,200 a month"),
                           tagged("insurance", 600, "month", "insurance £600 a year"),   # tagged wrongly
                           tagged("software", 39, None, "software £39"),                 # nothing says, none given
                           tagged("cleaner", 60, None, "cleaner £60 a week")], said)     # left out
    assert [q.period for q in kept] == ["month", "year", None, "week"]
    lines, _ = FounderNumbers(tuple(kept)).fixed_costs()
    assert [l["amount"] for l in lines] == [1200, 50, 39, 260]


def test_a_day_that_is_the_thing_bought_is_not_a_billing_period():
    price = {"kind": "price", "amount": 45, "currency": "GBP", "per": "child day", "period": "month",
             "said": "£45 a day per child"}
    kept, _, _ = accepted([price], "£45 a day per child, snacks included")
    assert kept[0].period is None
    goal = {"kind": "goal_sales", "amount": 6000, "currency": "GBP", "said": "want £6k a month coming in"}
    assert accepted([goal], "want £6k a month coming in by next summer")[0][0].period == "month"


def test_a_cost_paid_once_is_not_a_monthly_cost_and_another_currency_is_not_the_founders():
    said = "fit-out £5,000 one-off, rent £900 a month. a rival charges $40 a visit"
    kept, _, refused = accepted([
        {"kind": "fixed_cost", "amount": 5000, "currency": "GBP", "label": "fit-out", "said": "fit-out £5,000 one-off"},
        {"kind": "fixed_cost", "amount": 900, "currency": "GBP", "period": "month", "label": "rent", "said": "rent £900 a month"},
        {"kind": "price", "amount": 40, "currency": "GBP", "per": "visit", "said": "$40"}], said)
    assert [q.label for q in kept] == ["rent"] and len(refused) == 2
    assert "paid once" in refused[0] and "its quote is in $" in refused[1]


def test_working_days_and_the_vat_basis_come_from_the_answer_not_the_tag():
    answers = {"service_capacity": "8 houses a day, 5 days a week, 48 weeks a year", "business_model": "£50 a house"}
    rate = {"kind": "capacity", "amount": 8, "of": "house", "period": "day", "said": "8 houses a day"}
    kept, _, _ = accepted([
        {**rate, "days_a_week": 5, "weeks_a_year": 48},
        {"kind": "price", "amount": 50, "currency": "GBP", "per": "house", "vat": "included", "said": "£50 a house"}],
        answers)
    assert (kept[0].days_a_week, kept[0].weeks_a_year, kept[0].yearly()) == (5, 48, 8 * 5 * 48)
    assert kept[1].vat is None and kept[1].field == "business_model"
    # The reader's days and weeks stand only where the answer agrees; code never fills them
    # in (one reader per figure). A wrong tag with the weeks left out is refused, and asked.
    kept, _, refused = accepted([{**rate, "days_a_week": 7}], answers)
    assert kept == [] and "48 weeks" in refused[0]


def test_a_ratio_of_one_needs_both_its_units_in_the_quote():
    said = "£30 a night per guest. we charge on arrival. each room sleeps two"
    kept = accepted([{"ratio": True, "amount": 1, "unit": "guest", "per": "guest night", "said": "£30 a night per guest"},
                     {"ratio": True, "amount": 1, "unit": "guest", "per": "room", "said": "we charge on arrival"}], said)
    assert len(kept[1]) == 1 and "ratio of one" in kept[2][0]


def test_the_founders_own_total_is_not_added_to_the_parts_it_sums():
    cost = lambda amount, quote: {"kind": "unit_cost", "amount": amount, "currency": "GBP", "said": quote}  # noqa: E731
    numbers = founder_numbers(words(
        business_model="£4 a cup", unit_economics="beans £1, milk £0.50, cup £0.50, so about £2 all in",
        fixed_costs="rent £800, insurance £300, so £1,100 all told",
        quantities=[{"kind": "price", "amount": 4, "currency": "GBP", "per": "cup", "said": "£4 a cup"},
                    cost(1, "beans £1"), cost(0.5, "milk £0.50"), cost(0.5, "cup £0.50"), cost(2, "so about £2 all in"),
                    {"kind": "fixed_cost", "amount": 800, "currency": "GBP", "label": "rent", "said": "rent £800"},
                    {"kind": "fixed_cost", "amount": 300, "currency": "GBP", "label": "insurance", "said": "insurance £300"},
                    {"kind": "fixed_cost", "amount": 1100, "currency": "GBP", "label": "all", "said": "so £1,100 all told"}]))
    assert numbers.unit_cost() == 2
    assert sum(l["amount"] for l in numbers.fixed_costs()[0]) == 1100


def test_capacity_is_the_founders_own_total_whichever_line_the_reader_listed_first():
    answer = "6 dogs a day, 5 days a week. so like 120 dogs a month"
    rate = {"kind": "capacity", "amount": 6, "of": "dog", "period": "day", "days_a_week": 5, "said": "6 dogs a day"}
    total = {"kind": "capacity", "amount": 120, "of": "dog", "period": "month", "said": "so like 120 dogs a month"}
    for order in ([rate, total], [total, rate]):
        assert founder_numbers(words(service_capacity=answer, quantities=order)).capacity("dog")["yearly"] == 1440
    # With no total of their own, the largest line, as the words are read.
    assert founder_numbers(words(service_capacity=answer, quantities=[rate])).capacity("dog")["yearly"] == 6 * 5 * 52


def test_a_correction_outranks_the_earlier_figure_whichever_is_listed_first():
    old = {"kind": "price", "amount": 30, "currency": "GBP", "per": "night", "said": "£30 a night"}
    new = {"kind": "price", "amount": 45, "currency": "GBP", "per": "night", "said": "£45 a night"}
    for order in ([old, new], [new, old]):
        numbers = founder_numbers(words(business_model="£30 a night", number_corrections="actually £45 a night",
                                        quantities=order))
        assert numbers.price().amount == 45 and [q.amount for q in numbers.corrected("price")] == [45]


def test_a_corrected_cost_replaces_the_one_of_its_name_and_a_corrected_total_stands_alone():
    rent = {"kind": "fixed_cost", "amount": 1200, "currency": "GBP", "period": "month", "label": "rent", "said": "rent £1,200 a month"}
    van = {"kind": "fixed_cost", "amount": 300, "currency": "GBP", "period": "month", "label": "van", "said": "van £300 a month"}
    dearer = {**rent, "amount": 1300, "label": "Rent", "said": "rent is £1,300 a month"}
    one = founder_numbers(words(fixed_costs="rent £1,200 a month, van £300 a month",
                                number_corrections="rent is £1,300 a month", quantities=[rent, van, dearer]))
    assert sorted(l["amount"] for l in one.fixed_costs()[0]) == [300, 1300]
    total = {"kind": "fixed_cost", "amount": 1740, "currency": "GBP", "period": "month", "label": "all costs",
             "said": "fixed costs are £1,740 a month in total"}
    whole = founder_numbers(words(fixed_costs="rent £1,200 a month, van £300 a month",
                                  number_corrections="fixed costs are £1,740 a month in total",
                                  quantities=[rent, van, total]))
    assert [l["amount"] for l in whole.fixed_costs()[0]] == [1740]


def test_a_noun_in_ie_and_its_plural_are_one_unit():
    from packs.market_research_next.quantity import _unit
    assert [_unit(w) for w in ("cookies", "cookie", "brownies", "bakeries")] == ["cookie", "cookie", "brownie", "bakery"]
    assert Units([Ratio(12, "cookies", "box")]).factor("box", "cookie") == 12
    assert Units([Ratio(6, "selfies", "pack")]).factor("pack", "selfie") == 6      # not in any list


def test_a_unit_or_a_name_the_founder_never_used_is_the_readers_and_is_not_kept():
    said = {"business_model": "£50 a house, more for big ones", "fixed_costs": "two helpers £1,800 a month",
            "service_capacity": "we look after about 30 children a day"}
    kept, _, refused = accepted([
        {"kind": "price", "amount": 50, "currency": "GBP", "per": "visit", "said": "£50 a house"},
        {"kind": "price", "amount": 50, "currency": "GBP", "per": "house", "said": "£50 a house"},
        {"kind": "fixed_cost", "amount": 1800, "currency": "GBP", "period": "month", "label": "staff wages",
         "said": "two helpers £1,800 a month"},
        {"kind": "capacity", "amount": 30, "of": "child", "period": "day", "said": "about 30 children a day"}], said)
    assert "never used (visit)" in refused[0]
    assert [(q.kind, q.per or q.of) for q in kept] == [("price", "house"), ("fixed_cost", None), ("capacity", "child")]
    assert kept[1].label is None                       # shown by the founder's own words instead
    lines, _ = FounderNumbers(tuple(kept)).fixed_costs()
    assert lines[0]["name"] == "two helpers £1,800 a month"


def test_a_price_from_an_answer_about_rivals_is_theirs_not_the_founders():
    said = {"named_competitors": "the shop on Bridge Street charges £4 a litre, there are two of them",
            "business_model": "£3.20 a litre"}
    kept, _, refused = accepted([
        {"kind": "price", "amount": 4, "currency": "GBP", "per": "litre", "said": "£4 a litre"},
        {"kind": "count", "amount": 2, "of": "shop", "said": "two of them"},
        {"kind": "price", "amount": 3.2, "currency": "GBP", "per": "litre", "said": "£3.20 a litre"}], said)
    assert [(q.kind, q.amount) for q in kept] == [("count", 2), ("price", 3.2)]
    assert "about someone else" in refused[0]


# --- a live reading, 2026-12-06: a correction names the line it puts right in its own words
STALL = {"fixed_costs": "pitch fees £220 a month, van insurance £480 a year, storage unit £90 a month",
         "unit_economics": "the liquid costs me £1.10 a litre, labels 5p, card fees 1.75%",
         "business_model": "£3.20 a litre"}
STALL_READ = [
    {"kind": "price", "amount": 3.2, "currency": "GBP", "per": "litre", "said": "£3.20 a litre"},
    {"kind": "unit_cost", "amount": 1.1, "currency": "GBP", "per": "litre", "said": "liquid costs me £1.10 a litre"},
    {"kind": "unit_cost", "amount": 0.05, "currency": "GBP", "per": "litre", "said": "labels 5p"},
    {"kind": "unit_cost", "share": 0.0175, "said": "card fees 1.75%"},
    {"kind": "fixed_cost", "amount": 220, "currency": "GBP", "period": "month", "label": "pitch fees", "said": "pitch fees £220 a month"},
    {"kind": "fixed_cost", "amount": 480, "currency": "GBP", "period": "year", "label": "van insurance", "said": "van insurance £480 a year"},
    {"kind": "fixed_cost", "amount": 90, "currency": "GBP", "period": "month", "label": "storage unit", "said": "storage unit £90 a month"}]


def _stall(extra, **later):
    return founder_numbers(words(**STALL, **later, quantities=STALL_READ + extra))


def test_an_unasked_correction_takes_the_place_and_the_name_of_the_line_it_is_about():
    dearer = {"kind": "fixed_cost", "amount": 110, "currency": "GBP", "period": "month", "label": "unit",
              "said": "the unit is £110 a month now"}
    lines, _ = _stall([dearer], number_corrections="storage has gone up, the unit is £110 a month now").fixed_costs()
    assert {l["name"]: l["amount"] for l in lines} == {"pitch fees": 220, "van insurance": 40, "storage unit": 110}
    # One that names no earlier line is a cost they had left out.
    forgot = {"kind": "fixed_cost", "amount": 30, "currency": "GBP", "period": "month", "said": "the card machine is £30 a month"}
    lines, _ = _stall([forgot], number_corrections="forgot, the card machine is £30 a month").fixed_costs()
    assert sum(l["amount"] for l in lines) == 220 + 40 + 90 + 30
    # And one line of the cost of a sale put right leaves the others standing.
    label = {"kind": "unit_cost", "amount": 0.08, "currency": "GBP", "per": "litre", "said": "labels are 8p"}
    assert _stall([label], number_corrections="labels are 8p each now").unit_cost() == round(1.1 + 0.08 + 0.0175 * 3.2, 4)


def test_an_answer_to_being_asked_for_a_figure_is_that_figure_whole():
    whole = {"kind": "unit_cost", "amount": 1.2, "currency": "GBP", "per": "litre", "said": "£1.20 a litre"}
    assert _stall([whole], number_answer_unit_cost="it is about £1.20 a litre").unit_cost() == 1.2
    costs = {"kind": "fixed_cost", "amount": 400, "currency": "GBP", "period": "month", "said": "£400 a month"}
    lines, _ = _stall([costs], number_answer_fixed_costs="call it £400 a month").fixed_costs()
    assert [l["amount"] for l in lines] == [400]
    price = {"kind": "price", "amount": 3.5, "currency": "GBP", "per": "litre", "said": "£3.50 a litre"}
    numbers = _stall([price], number_answer_price="£3.50 a litre from the spring")
    assert numbers.price().amount == 3.5 and [q.amount for q in numbers.answered("price")] == [3.5]


def test_several_corrections_are_each_their_own_words():
    from packs.market_research_next.quantity import correction_fields
    fields = correction_fields(["rent is £900 a month", "the van is £300 a month"], {"price": "£50 a visit", "nothing": "x"})
    assert fields == {"number_corrections": "rent is £900 a month\nthe van is £300 a month",
                      "number_answer_price": "£50 a visit"}
    # A quote cannot run from the end of one correction into the start of the next.
    across = {"kind": "fixed_cost", "amount": 900, "currency": "GBP", "said": "£900 a month the van"}
    assert accepted([across], fields)[0] == []


# --- second review, 2026-12-06
def _one(item, said):
    kept, _, refused = accepted([item], said)
    return kept[0] if kept else refused[0]


def test_words_typed_later_stand_over_the_same_words_typed_before():
    # Asked "which is right?", a founder retypes the figure in the words they first used.
    read = [{"kind": "price", "amount": 32, "currency": "GBP", "per": "visit", "said": "£32 for kids"},
            {"kind": "price", "amount": 40, "currency": "GBP", "per": "visit", "said": "£40 a visit"},
            {"kind": "price", "amount": 40, "currency": "GBP", "per": "visit", "said": "£40 a visit", "field": "number_corrections"}]
    numbers = founder_numbers(words(business_model="£40 a visit, £32 for kids", number_answer_price="£40 a visit",
                                    quantities=read))
    assert numbers.price().amount == 40 and [q.field for q in numbers.answered("price")] == ["number_answer_price"]
    assert len(numbers.of_kind("price")) == 2                       # the same figure listed twice is one


def test_corrections_are_taken_in_the_order_typed_and_a_later_one_replaces_an_earlier():
    rent = {"kind": "fixed_cost", "amount": 1200, "currency": "GBP", "period": "month", "label": "rent", "said": "rent £1,200 a month"}
    van = {"kind": "fixed_cost", "amount": 300, "currency": "GBP", "period": "month", "label": "van", "said": "van £300 a month"}
    first = {**rent, "amount": 900, "said": "rent is £900 a month"}
    second = {**rent, "amount": 1000, "said": "rent is £1,000 a month"}
    for order in ([rent, van, first, second], [second, first, van, rent]):
        numbers = founder_numbers(words(fixed_costs="rent £1,200 a month, van £300 a month",
                                        number_corrections="rent is £900 a month\nrent is £1,000 a month", quantities=order))
        assert {l["name"]: l["amount"] for l in numbers.fixed_costs()[0]} == {"rent": 1000, "van": 300}
    old, new = ({"kind": "price", "amount": a, "currency": "GBP", "per": "visit", "said": f"£{a} a visit"} for a in (45, 50))
    for order in ([old, new], [new, old]):
        assert founder_numbers(words(business_model="£40 a visit", number_corrections="£45 a visit\nno, £50 a visit",
                                     quantities=order)).price().amount == 50


def test_a_correction_replaces_only_a_line_it_names_whole():
    insurance = {"kind": "fixed_cost", "amount": 480, "currency": "GBP", "period": "year", "label": "van insurance",
                 "said": "van insurance £480 a year"}
    rent = {"kind": "fixed_cost", "amount": 1200, "currency": "GBP", "period": "month", "label": "rent", "said": "rent £1,200 a month"}
    fuel = {"kind": "fixed_cost", "amount": 150, "currency": "GBP", "period": "month", "label": "van fuel", "said": "van fuel £150 a month"}
    answer = "rent £1,200 a month, van insurance £480 a year"
    forgot = founder_numbers(words(fixed_costs=answer, number_corrections="I forgot the van fuel £150 a month",
                                   quantities=[rent, insurance, fuel]))
    assert {l["name"]: l["amount"] for l in forgot.fixed_costs()[0]} == {"rent": 1200, "van insurance": 40, "van fuel": 150}
    # One sentence, two figures: each goes to the line its own words name, in either order.
    dearer = {**rent, "amount": 1300, "said": "rent is now £1,300 a month"}
    both = "rent is now £1,300 a month, and I forgot the van fuel £150 a month"
    for order in ([rent, insurance, dearer, fuel], [rent, insurance, fuel, dearer]):
        lines = founder_numbers(words(fixed_costs=answer, number_corrections=both, quantities=order)).fixed_costs()[0]
        assert {l["name"]: l["amount"] for l in lines} == {"rent": 1300, "van insurance": 40, "van fuel": 150}


def test_a_period_said_just_after_the_figure_or_in_shorthand_is_its_period():
    cost = lambda quote, **more: {"kind": "fixed_cost", "amount": 600, "currency": "GBP", "said": quote, **more}  # noqa: E731
    assert _one(cost("Insurance is £600", period="year"), "Insurance is £600, billed annually. Rent later").period == "year"
    assert _one(cost("insurance £600 pa"), "insurance £600 pa and a phone").period == "year"
    assert _one(cost("rent £600 pm", period="month"), "rent £600 pm, plus rates").period == "month"
    # Words in another clause are not this figure's: left out by the reader, they stay out,
    # and "we open daily" never makes the insurance a daily cost.
    assert _one(cost("insurance £600"), "insurance £600, we open daily").period is None
    assert _one(cost("rent £600", period="month"), "rent £600, the lease is for a year").period == "month"
    rate = {"kind": "capacity", "amount": 6, "of": "dog", "period": "day", "said": "6 dogs"}
    assert _one(rate, "6 dogs, per day").period == "day"
    # A cost paid once stays out whatever the next clause says.
    assert "paid once" in _one(cost("website setup £600 one-off"), "website setup £600 one-off, nothing monthly")


def test_so_and_total_make_a_total_only_beside_the_amount():
    cost = lambda amount, quote: {"kind": "unit_cost", "amount": amount, "currency": "GBP", "said": quote}  # noqa: E731
    numbers = founder_numbers(words(business_model="£5 a box", unit_economics="flour £1 so far, sugar £0.50, box £0.50",
                                    fixed_costs="rent £800 so far, insurance £300 a month, a total beginner at this",
                                    quantities=[{"kind": "price", "amount": 5, "currency": "GBP", "per": "box", "said": "£5 a box"},
                                                cost(1, "flour £1"), cost(0.5, "sugar £0.50"), cost(0.5, "box £0.50"),
                                                {"kind": "fixed_cost", "amount": 800, "currency": "GBP", "label": "rent", "said": "rent £800"},
                                                {"kind": "fixed_cost", "amount": 300, "currency": "GBP", "period": "month",
                                                 "label": "insurance", "said": "insurance £300 a month"}]))
    assert numbers.unit_cost() == 2 and sum(l["amount"] for l in numbers.fixed_costs()[0]) == 1100
    assert _one(cost(2, "so about £2"), "beans £1, milk £1, so about £2 all in").total is True
    assert _one(cost(1250, "£1,250 a month"), "it comes to £1,250 a month").total is True


def test_capacity_is_the_line_for_the_longest_period_whichever_way_round_it_was_said():
    month = {"kind": "capacity", "amount": 120, "of": "dog", "period": "month", "said": "about 120 dogs a month"}
    day = {"kind": "capacity", "amount": 6, "of": "dog", "period": "day", "said": "6 dogs a day"}
    for order in ([month, day], [day, month]):
        numbers = founder_numbers(words(service_capacity="about 120 dogs a month, so that's 6 dogs a day", quantities=order))
        assert numbers.capacity("dog")["yearly"] == 1440


def test_a_recurring_cost_said_with_once_or_upfront_is_still_recurring():
    weekly = {"kind": "fixed_cost", "amount": 60, "currency": "GBP", "label": "cleaner", "said": "cleaner £60 once a week"}
    assert _one(weekly, "cleaner £60 once a week").period == "week"
    premium = {"kind": "fixed_cost", "amount": 600, "currency": "GBP", "period": "year", "said": "£600 a year paid upfront"}
    assert _one(premium, "insurance is £600 a year paid upfront").period == "year"
    assert "paid once" in _one({**weekly, "amount": 400, "label": "sign", "said": "sign £400 one-off"}, "sign £400 one-off")


def test_the_days_worked_are_checked_however_they_are_said():
    # One reader: the reader's count of the days stands where the words agree with it, and a
    # count they do not say is dropped. Code never fills the days in from the words.
    rate = {"kind": "capacity", "amount": 6, "of": "dog", "period": "day", "said": "6 dogs a day"}
    for answer, days in (("6 dogs a day, weekdays only", 5), ("6 dogs a day on Mon, Wed and Fri", 3),
                         ("6 dogs a day, weekends", 2), ("6 dogs a day, a 5-day week", 5)):
        assert _one({**rate, "days_a_week": days}, answer).days_a_week == days, answer
        assert _one({**rate, "days_a_week": 7}, answer).days_a_week is None, answer
        assert _one(rate, answer).days_a_week is None, answer
    assert _one({**rate, "days_a_week": 7}, "6 dogs a day").days_a_week is None
    # Where the answer speaks of days and code cannot count them, the reader's count stands.
    assert _one({**rate, "days_a_week": 2}, "6 dogs a day, alternate Saturdays and bank holidays").days_a_week == 2


def test_irregular_plurals_and_an_unnamed_unit_are_the_founders_words():
    loaves = {"kind": "capacity", "amount": 200, "of": "loaf", "period": "week", "said": "200 loaves a week"}
    assert _one(loaves, "I bake 200 loaves a week").of == "loaf"
    each = {"kind": "price", "amount": 30, "currency": "GBP", "per": "sale", "said": "£30 each"}
    assert _one(each, "they are £30 each").per == "sale"
    twenty = {"kind": "count", "amount": 20, "of": "table", "said": "twenty tables"}
    assert _one(twenty, "we have twenty tables").amount == 20


def test_a_vat_basis_needs_more_than_the_word_pay():
    price = {"kind": "price", "amount": 50, "currency": "GBP", "per": "visit", "vat": "included", "said": "£50 a visit"}
    assert _one(price, "£50 a visit, customers pay by card").vat is None
    assert _one(price, "£50 a visit, that's what customers pay").vat == "included"
    assert _one(price, "£50 a visit including VAT").vat == "included"


def test_a_price_is_billed_by_the_calendar_only_when_its_own_words_say_so():
    seat = {"kind": "price", "amount": 39, "currency": "USD", "per": "seat", "period": "month", "said": "$39 per seat"}
    assert _one(seat, "$39 per seat, more for teams").period is None
    assert _one({**seat, "said": "$39 per seat per month"}, "$39 per seat per month").period == "month"


# --- third review, 2026-12-06
def test_a_total_is_the_sum_of_the_lines_beside_it_and_words_alone_do_not_make_one():
    cost = lambda label, amount, quote, **more: {"kind": "fixed_cost", "amount": amount, "currency": "GBP",  # noqa: E731
                                                 "label": label, "said": quote, **more}
    single = founder_numbers(words(fixed_costs="rent £800, phone £30, insurance £600 a year in total",
                                   quantities=[cost("rent", 800, "rent £800"), cost("phone", 30, "phone £30"),
                                               cost("insurance", 600, "insurance £600 a year in total")]))
    assert sum(l["amount"] for l in single.fixed_costs()[0]) == 880          # the insurance is a cost, not their sum
    for total in ("total: £1,100 a month", "= £1,100", "all up about £1,100", "in total it's about £1,100"):
        numbers = founder_numbers(words(fixed_costs=f"rent £800, insurance £300, {total}",
                                        quantities=[cost("rent", 800, "rent £800"), cost("insurance", 300, "insurance £300"),
                                                    cost(None, 1100, "£1,100")]))
        assert sum(l["amount"] for l in numbers.fixed_costs()[0]) == 1100, total
    # A correction that names the whole figure is the whole figure, with or without "total".
    whole = founder_numbers(words(fixed_costs="rent £800, insurance £300",
                                  number_corrections="actually my fixed costs are £1,740 a month",
                                  quantities=[cost("rent", 800, "rent £800"), cost("insurance", 300, "insurance £300"),
                                              cost(None, 1740, "£1,740 a month")]))
    assert [l["amount"] for l in whole.fixed_costs()[0]] == [1740]


def test_a_correction_finds_its_line_by_part_of_its_name_or_by_being_the_only_one():
    van = {"kind": "fixed_cost", "amount": 40, "currency": "GBP", "period": "month", "said": "van insurance £40 a month"}
    rent = {"kind": "fixed_cost", "amount": 800, "currency": "GBP", "period": "month", "label": "rent", "said": "rent £800 a month"}
    phone = {"kind": "fixed_cost", "amount": 30, "currency": "GBP", "period": "month", "label": "phone", "said": "phone £30 a month"}
    answer = "van insurance £40 a month, rent £800 a month, phone £30 a month"
    dearer = {"kind": "fixed_cost", "amount": 50, "currency": "GBP", "period": "month", "said": "insurance is £50 a month"}
    lines = founder_numbers(words(fixed_costs=answer, number_corrections="insurance is £50 a month now",
                                  quantities=[van, rent, phone, dearer])).fixed_costs()[0]
    assert sorted(l["amount"] for l in lines) == [30, 50, 800]
    # Two figures in one sentence, each quoted bare: the reader's name for each says which.
    both = [{**rent, "amount": 1300, "said": "£1,300", "field": "number_corrections"},
            {**phone, "amount": 40, "said": "£40 a month", "field": "number_corrections"}]   # as the reader marks them
    lines = founder_numbers(words(fixed_costs=answer, number_corrections="rent and phone are now £1,300 and £40 a month",
                                  quantities=[van, rent, phone, *both])).fixed_costs()[0]
    assert {l["name"]: l["amount"] for l in lines} == {"van insurance £40 a month": 40, "rent": 1300, "phone": 40}
    # The only cost of a sale, unnamed, corrected by one that names it; and one that adds.
    snack = {"kind": "unit_cost", "amount": 3, "currency": "GBP", "per": "child", "said": "about £3 a child a day"}
    price = {"kind": "price", "amount": 45, "currency": "GBP", "per": "child", "said": "£45 a child"}
    four = {"kind": "unit_cost", "amount": 4, "currency": "GBP", "per": "child", "said": "£4 a child a day"}
    base = dict(business_model="£45 a child", unit_economics="about £3 a child a day")
    assert founder_numbers(words(**base, number_corrections="the snacks are now £4 a child a day",
                                 quantities=[price, snack, four])).unit_cost() == 4
    extra = {"kind": "unit_cost", "amount": 0.5, "currency": "GBP", "per": "child", "said": "50p a child"}
    assert founder_numbers(words(**base, number_corrections="I forgot the wipes, 50p a child",
                                 quantities=[price, snack, extra])).unit_cost() == 3.5


def test_a_capacity_said_by_the_day_meets_a_price_for_a_day_of_the_thing():
    ctx_quantities = [{"kind": "price", "amount": 32, "currency": "GBP", "per": "dog", "period": "day", "said": "£32 a day per dog"},
                      {"kind": "capacity", "amount": 6, "of": "dog", "period": "day", "days_a_week": 5,
                       "said": "6 dogs a day"}]
    numbers = founder_numbers(words(business_model="£32 a day per dog", service_capacity="6 dogs a day, weekdays only",
                                    quantities=ctx_quantities))
    assert numbers.price().per == "dog-day" and numbers.capacity("dog-day")["yearly"] == 6 * 5 * 52


def test_days_that_are_named_but_not_as_the_days_worked_are_left_to_the_reader():
    from packs.market_research_next.day_names import days_a_week_said
    for answer in ("6 dogs a day, but no weekends", "closed Sundays and Mondays", "open every day. Busiest on Saturdays and Sundays",
                   "I open on Monday 3rd and the pilot ends Friday", "weekdays plus Saturday"):
        assert days_a_week_said(answer) is None, answer
    assert days_a_week_said("weekdays and weekends") == 7
    assert days_a_week_said("5 days a week, closed Sundays") == 5
    rate = {"kind": "capacity", "amount": 6, "of": "dog", "period": "day", "days_a_week": 5, "said": "6 dogs a day"}
    assert _one(rate, "6 dogs a day, but no weekends").days_a_week == 5         # the reader's count stands


def test_a_phrase_repeated_in_a_correction_about_something_else_stays_where_it_was():
    read = [{"kind": "price", "amount": 55, "currency": "GBP", "per": "visit", "said": "£55 a visit"},
            {"kind": "price", "amount": 40, "currency": "GBP", "per": "visit", "channel": "kids", "said": "£40"}]
    numbers = founder_numbers(words(business_model="£55 a visit, £40 for kids",
                                    number_corrections="I forgot the van, it is £40 a week", quantities=read))
    assert numbers.price().amount == 55 and not numbers.corrected("price")


# --- fourth review, 2026-12-06: corrections
FOUR = "rent £800 a month, van £300 a month, phone £30 a month, software £70 a month"
FOUR_READ = [{"kind": "fixed_cost", "amount": a, "currency": "GBP", "period": "month", "label": n, "said": f"{n} £{a} a month"}
             for n, a in (("rent", 800), ("van", 300), ("phone", 30), ("software", 70))]


def _fixed(corrections, extra, **more):
    numbers = founder_numbers(words(fixed_costs=FOUR, number_corrections="\n".join(corrections), **more,
                                    quantities=FOUR_READ + [{"field": "number_corrections", **q} for q in extra]))
    return round(sum(l["amount"] for l in numbers.fixed_costs()[0]), 2)


def _cost(amount, quote, **more):
    return {"kind": "fixed_cost", "amount": amount, "currency": "GBP", "period": "month", "said": quote, **more}


def test_a_forgotten_cost_is_one_more_line_whatever_small_words_it_is_typed_with():
    for text in ("I forgot insurance, so add £60 a month", "oh and the insurance is £60 a month overall",
                 "also insurance £60 a month, I left that out"):
        assert _fixed([text], [_cost(60, "£60 a month")]) == 1260, text


def test_a_line_added_after_the_whole_figure_was_given_adds_to_it():
    assert _fixed(["actually my fixed costs are £1,740 a month"], [_cost(1740, "£1,740 a month")]) == 1740
    assert _fixed(["actually my fixed costs are £1,740 a month", "I also forgot insurance £60 a month"],
                  [_cost(1740, "£1,740 a month"), _cost(60, "insurance £60 a month")]) == 1800


def test_an_answer_that_lists_its_items_and_their_total_is_not_summed_with_itself():
    typed = "rent £800, insurance £300, software £70, so £1,170 in all"
    items = [{"kind": "fixed_cost", "amount": a, "currency": "GBP", "said": q}
             for a, q in ((800, "rent £800"), (300, "insurance £300"), (70, "software £70"), (1170, "so £1,170 in all"))]
    numbers = founder_numbers(words(fixed_costs=FOUR, number_answer_fixed_costs=typed, quantities=FOUR_READ + items))
    assert sum(l["amount"] for l in numbers.fixed_costs()[0]) == 1170


def test_one_more_cost_of_a_sale_typed_with_so_is_added_not_made_the_whole_cost():
    read = [{"kind": "price", "amount": 49, "currency": "GBP", "per": "job", "said": "£49 a job"},
            {"kind": "unit_cost", "amount": 10, "currency": "GBP", "per": "job", "said": "materials £10 a job"},
            {"kind": "unit_cost", "amount": 1, "currency": "GBP", "per": "job", "said": "£1 a job", "field": "number_corrections"}]
    numbers = founder_numbers(words(business_model="£49 a job", unit_economics="materials £10 a job",
                                    number_corrections="forgot packaging, so £1 a job more", quantities=read))
    assert numbers.unit_cost() == 11


def test_a_corrected_rate_keeps_the_days_of_the_line_it_corrects():
    read = [{"kind": "capacity", "amount": 6, "of": "visit", "period": "day", "days_a_week": 5, "said": "6 visits a day"},
            {"kind": "capacity", "amount": 8, "of": "visit", "period": "day", "said": "8 visits a day", "field": "number_corrections"}]
    numbers = founder_numbers(words(service_capacity="6 visits a day, 5 days a week",
                                    number_corrections="actually I can do 8 visits a day", quantities=read))
    cap = numbers.capacity("visit")
    assert cap["yearly"] == 8 * 5 * 52 and cap["days_a_week"] == 5


def test_a_period_belongs_to_the_figure_it_follows_and_a_billing_clause_to_the_one_before():
    rent = _cost(800, "rent £800", label="rent")
    assert _one(rent, "rent £800 and insurance £60 a year").period == "month"          # the reader's, kept
    assert _one({**_cost(60, "insurance £60"), "period": None}, "rent £800 and insurance £60 a year").period == "year"
    seat = {"kind": "price", "amount": 390, "currency": "USD", "per": "seat", "period": "year", "said": "$390 per seat"}
    assert _one(seat, "$390 per seat, billed annually").period == "year"
    assert _one(seat, "$390 per seat, we open daily").period is None
    weekly = {"kind": "price", "amount": 15, "currency": "GBP", "per": "member week", "said": "£15 weekly per member"}
    assert _one(weekly, "£15 weekly per member").per == "member-week"


# --- fifth review, 2026-12-06
def test_a_correction_that_names_a_line_is_never_the_whole_figure():
    for text, quote, total in (("the insurance costs are now £70 a month", "£70 a month", 1270),
                               ("my fixed costs are missing insurance, £60 a month", "£60 a month", 1260),
                               ("rent costs are now £900 a month", "£900 a month", 1300)):
        assert _fixed([text], [_cost(int(quote[1:].split()[0]), quote)]) == total, text


def test_asked_for_the_figure_a_total_typed_with_its_items_is_the_answer():
    typed = "rent £800, insurance £300, software £70, so about £1,500 all in"
    items = [{"kind": "fixed_cost", "amount": a, "currency": "GBP", "said": q}
             for a, q in ((800, "rent £800"), (300, "insurance £300"), (70, "software £70"), (1500, "so about £1,500 all in"))]
    numbers = founder_numbers(words(fixed_costs=FOUR, number_answer_fixed_costs=typed, quantities=FOUR_READ + items))
    assert [l["amount"] for l in numbers.fixed_costs()[0]] == [1500]


# --- the frozen answer set's first run, 2026-12-06
def test_what_a_price_is_per_is_said_where_the_price_is_said():
    said = {"business_model": "£35 an hour per student", "service_capacity": "5 lessons a day"}
    wrong = {"kind": "price", "amount": 35, "currency": "GBP", "per": "lesson", "said": "£35 an hour per student"}
    assert "its own answer does not say" in _one(wrong, said)
    assert _one({**wrong, "per": "student hour"}, said).per == "student-hour"
    # A correction leans on the answer it corrects and need not name the unit again.
    kept, _, _ = accepted([{**wrong, "per": "student hour", "amount": 40, "said": "£40", "field": "number_corrections"}],
                          {**said, "number_corrections": "make it £40"})
    assert kept and kept[0].per == "student-hour"


def test_a_share_said_inside_the_all_in_total_is_not_added_to_it():
    answer = "the liquid costs me £1.10 a litre, labels 5p, card fees 1.75%, so about £1.20 all in"
    read = [{"kind": "price", "amount": 3.2, "currency": "GBP", "per": "litre", "said": "£3.20 a litre"},
            {"kind": "unit_cost", "amount": 1.1, "currency": "GBP", "per": "litre", "said": "£1.10 a litre"},
            {"kind": "unit_cost", "amount": 0.05, "currency": "GBP", "said": "labels 5p"},
            {"kind": "unit_cost", "share": 0.0175, "said": "card fees 1.75%"},
            {"kind": "unit_cost", "amount": 1.2, "currency": "GBP", "said": "so about £1.20 all in"}]
    numbers = founder_numbers(words(business_model="£3.20 a litre", unit_economics=answer, quantities=read))
    assert numbers.unit_cost() == 1.2
    # Without the total, the parts and the fee are what there is.
    assert founder_numbers(words(business_model="£3.20 a litre", unit_economics=answer,
                                 quantities=read[:-1])).unit_cost() == round(1.15 + 0.0175 * 3.2, 4)


# --- found by scripts/treadle_figures.py on two stored reports, 2026-12-06
STALL_COSTS = "About £90 a month: roughly £55 for the till system and about £30 for the card reader. Add the phone at about £5 a month."


def _line(amount, quote, label=None):
    return {"kind": "fixed_cost", "amount": amount, "currency": "GBP", "period": "month", "said": quote,
            **({"label": label} if label else {})}


STALL_LINES = [_line(55, "roughly £55 for the till system", "till system"),
               _line(30, "about £30 for the card reader", "card reader"), _line(5, "phone at about £5 a month", "phone")]


def test_an_amount_with_no_name_that_is_the_sum_of_the_named_lines_beside_it_is_their_total():
    # No "total" and no "so": the amount comes first and names nothing, and the lines after
    # it add up to it. Counted beside them, a live report had fixed costs of twice the
    # founder's own figure.
    numbers = founder_numbers(words(fixed_costs=STALL_COSTS, quantities=[_line(90, "About £90 a month")] + STALL_LINES))
    lines, _ = numbers.fixed_costs()
    assert sum(l["amount"] for l in lines) == 90
    assert [l["name"] for l in lines] == ["till system", "card reader", "phone"]


def test_a_named_cost_that_happens_to_equal_the_others_is_still_a_cost():
    # Arithmetic alone does not make a total: the rent is a cost whatever the rest add up to.
    said = "rent £90 a month, roughly £55 for the till system, about £30 for the card reader, phone at about £5 a month"
    numbers = founder_numbers(words(fixed_costs=said, quantities=[_line(90, "rent £90 a month", "rent")] + STALL_LINES))
    assert sum(l["amount"] for l in numbers.fixed_costs()[0]) == 180


def test_an_unnamed_amount_the_lines_do_not_add_up_to_is_a_cost_of_its_own():
    numbers = founder_numbers(words(fixed_costs=STALL_COSTS.replace("£90", "£400"),
                                    quantities=[_line(400, "About £400 a month")] + STALL_LINES))
    assert sum(l["amount"] for l in numbers.fixed_costs()[0]) == 490


WALKS = dict(business_model="Pay per walk",
             unit_economics="£120 per walk is the price, £40 is paid to the guide.",
             fixed_costs="Guide pay (£40/walk)")
WALKS_SAID = "The guides would make £40 a walk, and walkers would be charged £120 a walk."
WALK_PRICE = {"kind": "price", "amount": 120, "currency": "GBP", "per": "walk", "said": "£120 per walk is the price"}


def _walks(*costs):
    return founder_numbers({"prep": {"venture": {"customer_inputs": {"description": WALKS_SAID, "intake": {
        "facts": dict(WALKS), "quantities": [WALK_PRICE, *costs]}}}}})


def test_a_cost_of_a_sale_said_again_in_another_answer_is_one_cost():
    # The same £40 in the description, in the cost answer and in the fixed-cost answer was
    # added three times: the cost of a sale came to the price, and the report had no margin.
    cost = lambda quote: {"kind": "unit_cost", "amount": 40, "currency": "GBP", "per": "walk", "said": quote}  # noqa: E731
    numbers = _walks(cost("The guides would make £40 a walk"), cost("£40 is paid to the guide"), cost("Guide pay (£40/walk)"))
    assert numbers.unit_cost() == 40
    assert [q.field for q in numbers.unit_costs()] == ["unit_economics"]          # the answer that asks for it


def test_two_costs_of_the_same_amount_in_one_answer_are_two_costs():
    numbers = founder_numbers(words(business_model="£12 a box", unit_economics="bread £2 a box and fruit £2 a box", quantities=[
        {"kind": "price", "amount": 12, "currency": "GBP", "per": "box", "said": "£12 a box"},
        {"kind": "unit_cost", "amount": 2, "currency": "GBP", "per": "box", "said": "bread £2 a box"},
        {"kind": "unit_cost", "amount": 2, "currency": "GBP", "per": "box", "said": "fruit £2 a box"}]))
    assert numbers.unit_cost() == 4


def test_a_cost_said_only_outside_the_cost_answer_is_still_counted():
    numbers = founder_numbers(words(business_model="£12 a box, and the courier is £3 a box", unit_economics="bread £2 a box",
                                    quantities=[
        {"kind": "price", "amount": 12, "currency": "GBP", "per": "box", "said": "£12 a box"},
        {"kind": "unit_cost", "amount": 3, "currency": "GBP", "per": "box", "said": "the courier is £3 a box"},
        {"kind": "unit_cost", "amount": 2, "currency": "GBP", "per": "box", "said": "bread £2 a box"}]))
    assert numbers.unit_cost() == 5


def test_an_amount_for_each_sale_is_not_a_goal():
    # "I keep about £6 a sale" is a margin. Read as the goal, it stood as £6 a year.
    said = dict(business_model="After everything I keep about £6 a sale.",
                success_target="roughly £90,000 in sales over the year")
    quantities, _, refused = accepted([
        {"kind": "goal_pay", "amount": 6, "currency": "GBP", "per": "sale", "said": "about £6 a sale"},
        {"kind": "goal_sales", "amount": 90000, "currency": "GBP", "period": "year", "said": "roughly £90,000 in sales"}], said)
    assert [(q.kind, q.amount) for q in quantities] == [("goal_sales", 90000)]
    assert any("goal" in why and "per sale" in why for why in refused)


# --- a second pass over every answer set on the machine, 2026-12-07
def test_a_cost_of_a_sale_that_names_nothing_and_is_the_sum_of_its_parts_is_their_total():
    said = "Each hire costs us about £2.30: cleaning and a safety check £1.20, wear £1.00, card fee £0.10."
    cost = lambda amount, quote: {"kind": "unit_cost", "amount": amount, "currency": "GBP", "per": "hire", "said": quote}  # noqa: E731
    numbers = founder_numbers(words(business_model="£8 a hire", unit_economics=said, quantities=[
        {"kind": "price", "amount": 8, "currency": "GBP", "per": "hire", "said": "£8 a hire"},
        cost(2.3, "Each hire costs us about £2.30"), cost(1.2, "cleaning and a safety check £1.20"),
        cost(1.0, "wear £1.00"), cost(0.1, "card fee £0.10")]))
    assert numbers.unit_cost() == 2.3 and numbers.own_unit_total() == 2.3


def test_a_range_is_not_two_figures_to_add():
    # A range was read as two monthly costs and summed.
    said = dict(monthly_cost_estimate="£800-£1,000", unit_economics="£10 to £20 to buy, sells for £50-100")
    quantities, _, refused = accepted([
        {"kind": "fixed_cost", "amount": 800, "currency": "GBP", "period": "month", "said": "£800"},
        {"kind": "fixed_cost", "amount": 1000, "currency": "GBP", "period": "month", "said": "£1,000"},
        {"kind": "unit_cost", "amount": 10, "currency": "GBP", "said": "£10"},
        {"kind": "unit_cost", "amount": 20, "currency": "GBP", "said": "£20"}], said)
    assert quantities == [] and all("range" in why for why in refused) and len(refused) == 4
    # A dash that is not between two amounts is not a range.
    kept, _, _ = accepted([{"kind": "fixed_cost", "amount": 800, "currency": "GBP", "period": "month",
                            "said": "rent £800"}], dict(fixed_costs="rent £800 - that is the lot, 5-6 days a week"))
    assert [q.amount for q in kept] == [800]


def test_a_cost_the_founder_would_take_on_by_growing_is_not_a_cost_they_have():
    # "Hire a technician at about 50 clients, roughly £2,200 a month" was added to today's
    # fixed costs, and then added again as the planned hire.
    numbers = founder_numbers(words(fixed_costs="van £380 a month, phone £25 a month",
                                    scalability="hire a technician at about 50 clients, roughly £2,200 a month",
                                    quantities=[_line(380, "van £380 a month", "van"), _line(25, "phone £25 a month", "phone"),
                                                _line(2200, "roughly £2,200 a month", "technician")]))
    assert sum(l["amount"] for l in numbers.fixed_costs()[0]) == 405


def test_a_cost_of_nothing_is_not_a_line():
    numbers = founder_numbers(words(fixed_costs="rent £0 a month for now", monthly_cost_estimate="about £90 a month",
                                    quantities=[_line(0, "rent £0 a month", "rent"), _line(90, "about £90 a month")]))
    assert sum(l["amount"] for l in numbers.fixed_costs()[0]) == 90


def test_what_a_founder_expects_to_sell_at_first_is_not_the_most_they_can_serve():
    # "Maybe 40 hires a week at first" was read as the capacity: 2,080 a year, and every
    # share of capacity after it. The words of the figure's own clause say what it is.
    said = dict(service_capacity="120 items to start. Maybe 40 hires a week at first.")
    kept, _, refused = accepted([{"kind": "capacity", "amount": 40, "of": "hire", "period": "week",
                                  "said": "40 hires a week"}], said)
    assert kept == [] and "at first" in refused[0]
    # A limit said plainly is a limit.
    kept, _, _ = accepted([{"kind": "capacity", "amount": 40, "of": "hire", "period": "week", "said": "40 hires a week"}],
                          dict(service_capacity="We can do 40 hires a week at most."))
    assert [q.amount for q in kept] == [40]


# --- found by the first real run with one author, 2026-12-08: the author wrote that the
# card fee was missing from the cost of a sale, and it was.
def test_a_fee_said_after_the_total_is_added_to_it_and_one_said_before_is_inside_it():
    price = {"kind": "price", "amount": 18, "currency": "GBP", "per": "lesson", "said": "£18 a lesson"}

    def cost_of(answer, *items):
        numbers = founder_numbers(words(business_model="£18 a lesson", unit_economics="lane hire and fees",
                                        number_answer_unit_cost=answer, quantities=[price, *items]))
        return numbers.unit_cost()

    total = {"kind": "unit_cost", "amount": 4.7, "currency": "GBP", "per": "lesson", "said": "comes to about £4.70 a lesson"}
    fee = {"kind": "unit_cost", "share": 0.02, "said": "card fees of 2%"}
    # "comes to £4.70, plus card fees of 2%": the fee is on top of the figure before it.
    assert cost_of("lane hire comes to about £4.70 a lesson, plus card fees of 2%", total, fee) == 5.06
    # "card fees of 2% and the lane, so it comes to about £4.70 a lesson": the fee is inside the total.
    assert cost_of("card fees of 2% and the lane, so it comes to about £4.70 a lesson", fee, total) == 4.7
