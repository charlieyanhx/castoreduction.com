"""An answer to being asked for one figure gives that figure and nothing else (a paid author
report, 2026-12-12): asked what a commission business keeps from one sale, "I keep about 13
shekel from one bottle, 12% of about 110" was read as a cost of each sale of 13, and the
report set it against a price of 13.20. Made-up business and figures."""
from __future__ import annotations

from packs.market_research_next import quantity_reader as qr
from packs.market_research_next.quantity import ANSWER_PREFIX, FounderNumbers, accepted, readback

ANSWERS = {
    "business_model": "The winery pays me 12% of what the restaurant pays for each bottle.",
    "unit_economics": "Nothing per bottle. Samples the wineries give me free.",
    "fixed_costs": "Car leasing 2,350 shekel a month.",
}
ASK = ANSWER_PREFIX + "price"
TYPED = "I keep about 13 shekel from one bottle, 12% of about 110 shekel."
BASE = [
    dict(kind="commission", share=0.12, per="bottle", said="12% of what the restaurant pays for each bottle",
         field="business_model"),
    dict(kind="fixed_cost", amount=2350, currency="ILS", period="month", label="car leasing",
         said="Car leasing 2,350 shekel a month", field="fixed_costs"),
]
FROM_ANSWER = [
    dict(kind="unit_cost", amount=13, currency="ILS", per="bottle", said="about 13 shekel from one bottle", field=ASK),
    dict(kind="sale_value", amount=110, currency="ILS", per="bottle", said="12% of about 110 shekel", field=ASK),
]


def _numbers(answers, items):
    kept, ratios, refused = accepted(items, {"description": "", **answers})
    return FounderNumbers(tuple(kept), tuple(ratios), tuple(refused)), refused


def test_the_price_answer_gives_no_cost_of_a_sale():
    numbers, refused = _numbers({**ANSWERS, ASK: TYPED}, BASE + FROM_ANSWER)
    assert not numbers.of_kind("unit_cost")
    assert any(r.startswith("unit_cost") and "answer" in r for r in refused)
    # The sale value it does give is the commission's: 12% of 110.
    assert round(numbers.price().amount, 2) == 13.2


def test_a_figure_of_another_kind_in_an_answer_keeps_that_question_open_and_asks_no_other():
    answers = {**ANSWERS, ASK: TYPED}
    numbers, refused = _numbers(answers, BASE + FROM_ANSWER[:1])          # no sale value read
    asked = {q["key"] for q in qr.questions(answers, "", numbers, None, refused)}
    assert "price" in asked and "unit_cost" not in asked


def test_every_cost_of_a_sale_in_use_is_shown_back():
    answers = {**ANSWERS, "unit_economics": "Corkscrews and leaflets about 2 shekel a bottle."}
    items = BASE + [dict(kind="unit_cost", amount=2, currency="ILS", per="bottle",
                         said="about 2 shekel a bottle", field="unit_economics"),
                    dict(kind="sale_value", amount=110, currency="ILS", per="bottle", said="about 110 shekel a bottle",
                         field="unit_economics")]
    answers["unit_economics"] += " A bottle sells for about 110 shekel a bottle."
    numbers, _ = _numbers(answers, items)
    used = numbers.unit_costs()
    shown = [l for l in readback(numbers) if l["what"] == "Cost of each sale"]
    assert len(shown) == len(used) >= 1


def test_supporting_counts_and_conversions_are_still_read_from_an_answer():
    ask = ANSWER_PREFIX + "capacity"
    text = "8 places a day, Sunday to Thursday, so 5 days a week, about 48 weeks a year."
    items = [dict(kind="capacity", amount=8, of="place", period="day", days_a_week=5, said="8 places a day", field=ask),
             dict(kind="count", amount=48, of="week", said="48 weeks a year", field=ask)]
    numbers, refused = _numbers({ask: text}, items)
    assert not refused and numbers.of_kind("count")


def test_the_question_asked_again_says_what_the_words_were_read_as():
    answers = {**ANSWERS, ASK: TYPED}
    numbers, refused = _numbers(answers, BASE + FROM_ANSWER[:1])
    price = next(q for q in qr.questions(answers, "", numbers, None, refused) if q["key"] == "price")
    assert "as a cost of each sale" in price["ask"] and "about 13 shekel from one bottle" in price["ask"]
    assert "your what" not in price["ask"] and price["ask"].count("Type") == 1
