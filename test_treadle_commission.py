"""Step 8 part 5: a business paid a commission, and quoted work (2026-12-11).

A commission the founder earns is never a cost: with the usual value of one sale, code works
out the price as share x value and shows it back; with no value, or a price beside it that
may be the whole sale, the founder is asked. A commission the founder pays stays a cost.
Cases from a pre-review; every business here is made up."""
from __future__ import annotations

from packs.market_research_next import quantity_reader as qr
from packs.market_research_next.analysis import economics
from packs.market_research_next.quantity import ANSWER_PREFIX, founder_numbers, readback


def context(said, quantities, **facts):
    return {"prep": {"venture": {"customer_inputs": {"description": said, "intake": {
        "facts": facts, "quantities": quantities}}}}}


def figs(said, typed, **facts):
    return {f["key"]: f for f in economics.figures(context(said, typed, **facts))["figures"]}


C = {"kind": "commission", "share": 0.2, "per": "booking", "said": "I take 20% of each booking"}
SV = {"kind": "sale_value", "amount": 400, "currency": "GBP", "per": "booking", "said": "A typical booking is £400"}
RENT = {"kind": "fixed_cost", "amount": 600, "currency": "GBP", "period": "month", "said": "Office £600 a month"}
SAID = "I take 20% of each booking. A typical booking is £400. Office £600 a month."


def test_a_commission_earned_and_the_value_of_a_sale_give_the_price_and_no_cost():
    out = figs(SAID, [C, SV, RENT])
    assert out["price"]["value"] == 80                 # was £400 with a cost of £80
    assert "unit_cost" not in out                      # the 20% is what the founder keeps
    # With the cost of a sale stated, break-even follows as for any price.
    said = SAID + " Each booking costs me £20 in travel."
    uc = {"kind": "unit_cost", "amount": 20, "currency": "GBP", "per": "booking", "said": "Each booking costs me £20 in travel"}
    out = figs(said, [C, SV, RENT, uc])
    assert out["unit_margin"]["value"] == 60 and out["break_even_month"]["value"] == 10


def test_the_review_page_shows_the_commission_and_how_the_price_was_worked_out():
    lines = {l["what"]: l for l in readback(founder_numbers(context(SAID, [C, SV, RENT])))}
    assert lines["Your commission"]["read"].startswith("20% of each booking, what you keep")
    assert lines["Price, worked out"]["read"] == "£80 a booking: 20% of £400"


def test_a_commission_with_no_value_of_a_sale_is_asked_and_no_price_is_used():
    said = "Agent's fee of 15% of the act's fee."
    c = {"kind": "commission", "share": 0.15, "said": "Agent's fee of 15% of the act's fee"}
    numbers = founder_numbers(context(said, [c]))
    assert numbers.commission().share == 0.15 and numbers.price() is None
    asked = qr.questions({"business_model": said}, said, numbers)
    assert [q for q in asked if q["key"] == "price" and q.get("commission")]


def test_a_price_beside_a_commission_is_not_taken_as_what_the_founder_keeps():
    said = "I take 20% of each booking. Bookings are £400."
    p = {"kind": "price", "amount": 400, "currency": "GBP", "per": "booking", "said": "Bookings are £400"}
    numbers = founder_numbers(context(said, [C, p]))
    assert numbers.price() is None                      # the whole sale is not the founder's price


def test_the_founders_answer_when_asked_is_their_price():
    answer = {"kind": "price", "amount": 90, "currency": "GBP", "per": "gig", "said": "£90 a gig",
              "field": ANSWER_PREFIX + "price"}
    c = {"kind": "commission", "share": 0.15, "said": "Agent's fee of 15%"}
    said = "Agent's fee of 15%."
    numbers = founder_numbers(context(said, [c, answer], **{ANSWER_PREFIX + "price": "£90 a gig"}))
    assert numbers.price().amount == 90


def test_a_commission_paid_to_a_marketplace_stays_a_cost():
    said = "Candles £20 each. Wax £4 a candle. Etsy takes 15%."
    typed = [{"kind": "price", "amount": 20, "currency": "GBP", "per": "candle", "said": "Candles £20 each"},
             {"kind": "unit_cost", "amount": 4, "currency": "GBP", "per": "candle", "said": "Wax £4 a candle"},
             {"kind": "unit_cost", "share": 0.15, "said": "Etsy takes 15%"}]
    out = figs(said, typed)
    assert out["price"]["value"] == 20 and out["unit_margin"]["value"] == 13


def test_two_different_values_of_a_sale_are_no_one_value():
    said = "I take 20% of each booking. Small bookings £400, big ones £2,000."
    sv2 = {"kind": "sale_value", "amount": 2000, "currency": "GBP", "per": "booking", "said": "big ones £2,000"}
    numbers = founder_numbers(context(said, [C, {**SV, "said": "Small bookings £400"}, sv2]))
    assert numbers.price() is None


def test_no_price_in_any_answer_is_asked():
    said = "It depends on the job, I quote each one."
    numbers = founder_numbers(context(said, []))
    asked = qr.questions({"business_model": said}, said, numbers)
    assert [q for q in asked if q["key"] == "price"]


# --- the review of 2026-12-11
def test_no_calculator_takes_the_whole_sale_from_the_words_as_the_founders_price():
    from packs.market_research_next.analysis import revenue_plan, sizing

    said = "I take 20% of each booking. The average booking is £400."
    numbers_said = [C]                                     # no sale value read: asked
    ctx = context(said, numbers_said)
    assert economics.price(ctx) is None and revenue_plan.item_price(ctx) is None
    assert sizing.founder_price(ctx, "GBP")[0] is None


def test_a_clean_commission_is_not_asked_to_confirm_the_whole_sale():
    said = "I take 20% of each booking. The average booking is £400."
    sv = {**SV, "said": "The average booking is £400"}
    numbers = founder_numbers(context(said, [C, sv]))
    asked = qr.questions({"business_model": said}, said, numbers)
    assert not [q for q in asked if q["key"] == "price"]


def test_a_price_correction_beside_a_commission_is_the_price():
    corr = {"kind": "price", "amount": 90, "currency": "GBP", "per": "booking", "said": "Actually I make £90 a booking",
            "field": "number_corrections"}
    numbers = founder_numbers(context(SAID, [C, SV, RENT, corr], number_corrections="Actually I make £90 a booking"))
    assert numbers.price().amount == 90


def test_the_worked_out_price_is_labelled_as_worked_out():
    out = figs(SAID, [C, SV, RENT])
    assert out["price"]["basis"] == "calculated" and "commission" in out["price"]["formula"]


def test_a_commission_with_no_unit_on_either_record_is_per_sale():
    c = {"kind": "commission", "share": 0.2, "said": "I take 20% of each sale I broker"}
    sv = {"kind": "sale_value", "amount": 400, "currency": "GBP", "said": "The average sale is £400"}
    said = "I take 20% of each sale I broker. The average sale is £400."
    assert economics.price(context(said, [c, sv])) == (80.0, "sale", "£")


def test_a_price_typed_with_no_unit_beside_a_commission_is_per_sale_never_the_whole_sale():
    from packs.market_research_next.analysis import revenue_plan

    said = "I take 20% of each booking. Bookings are £400 per booking."
    corr = {"kind": "price", "amount": 90, "currency": "GBP", "said": "Actually I make £90", "field": "number_corrections"}
    ctx = context(said, [C, corr], number_corrections="Actually I make £90")
    assert economics.price(ctx) == (90.0, "sale", "£") and revenue_plan.item_price(ctx)[0] == 90
