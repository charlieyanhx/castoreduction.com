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
    said = "five days a week. goal about £6k. label 45 cents. the card reader takes 2.5%"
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
    assert read["Capacity"] == "200 guest nights a month"
    assert read["Goal"] == "£6,000 a month in sales (£72,000 a year)"


def test_every_field_of_a_quantity_and_a_ratio_is_in_the_schema():
    import dataclasses
    from packs.market_research_next.quantity import SCHEMA
    allowed = set(SCHEMA["properties"]["quantities"]["items"]["properties"])
    assert {f.name for f in dataclasses.fields(Quantity)} <= allowed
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
