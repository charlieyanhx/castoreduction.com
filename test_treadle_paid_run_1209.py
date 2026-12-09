"""What two paid test reports showed on 2026-12-09, each kept as a test.

1. A street given with its town and state ("on Mill Street in Halden, Ohio") was refused by
   the map lookup: the wider area was compared whole with each single area the map lists
   for a place, and "Halden, Ohio" is two of them.
2. A section's answer ran out of room and was cut off. It was asked again the same way,
   three times, and cut off three times; the section failed and the report was partial.

Every business and place here is made up.
"""
from __future__ import annotations

import pytest

from packs.market_research_next.analysis import base, service_area
from test_treadle_service_area import KEY, LUDLOW, _place
from treadle import llm

STREET = _place("Mill Street", "Mill St, Halden, OH 43000, USA", 40.0, -83.0, "US", ["route"],
                ("Halden", "Halden", ["locality", "political"]),
                ("Marlow County", "Marlow County", ["administrative_area_level_2"]),
                ("Ohio", "OH", ["administrative_area_level_1"]))


@pytest.fixture
def find(monkeypatch):
    def ask(answer, place, **kwargs):
        monkeypatch.setattr(service_area.base, "http_json", lambda method, url, **_: answer)
        return service_area.find(place, env=KEY, **kwargs)
    return ask


def test_a_wider_area_of_two_parts_is_each_of_them(find):
    assert find(STREET, "Mill Street", within="Halden, Ohio", country="US") is not None
    assert find(STREET, "Mill Street", within="Halden, OH", country="US") is not None
    assert find(STREET, "Mill Street", within="Halden Ohio", country="US") is not None       # no comma typed
    assert find(STREET, "Mill Street", within="Ohio, Halden", country="US") is not None      # either way round
    assert find(STREET, "Mill Street", within="Halden, Marlow County, Ohio", country="US") is not None


def test_every_part_of_the_wider_area_must_be_one_the_place_lies_in(find):
    assert find(STREET, "Mill Street", within="Halden, Texas", country="US") is None
    assert find(STREET, "Mill Street", within="Springfield, Ohio", country="US") is None
    assert find(STREET, "Mill Street", within="Marlow", country="US") is None                # part of a name is not the name
    assert find(STREET, "Mill Street", within="County Ohio", country="US") is None
    # And one part is as it was.
    assert find(LUDLOW, "Ludlow", within="Shropshire") is not None
    assert find(LUDLOW, "Ludlow", within="Massachusetts") is None
    assert find(LUDLOW, "Ludlow", within=", ") is not None                                  # nothing said is nothing to hold it to
    # A name in another script is still a name: it is compared, not dropped.
    assert find(LUDLOW, "Ludlow", within="Шропшир") is None
    assert find(LUDLOW, "Ludlow", within="Shropshire, 東京") is None
    assert service_area._lies_in("Ohio Ohio", [{"longText": "Ohio"}]) is True                # said twice is still only Ohio
    assert service_area._lies_in("New York", [{"longText": "New"}, {"longText": "York Hill"}]) is False
    assert service_area._lies_in("New York, New York", [{"longText": "New York", "shortText": "NY"}]) is True


# --------------------------------------------------------------- an answer that ran out of room
def _cut(room_needed):
    calls = []

    def model(system, user, *, max_tokens, tier):
        calls.append(max_tokens)
        if max_tokens < room_needed:
            return {"_parse_error": f"invalid after 1 attempt(s): {llm.TRUNCATED}: ends in an unterminated string"}
        return {"ok": True}

    model.calls = calls
    return model


def test_an_answer_cut_off_for_room_is_asked_again_with_twice_the_room():
    model = _cut(room_needed=6000)
    assert base.call_model("Write it.", {"a": 1}, model=model, max_tokens=4000) == {"ok": True}
    assert model.calls == [4000, 8000]


def test_it_is_asked_again_once_and_then_the_section_fails_as_before():
    model = _cut(room_needed=50_000)
    with pytest.raises(base.AnalysisError, match="no usable JSON"):
        base.call_model("Write it.", {"a": 1}, model=model, max_tokens=4000)
    assert model.calls == [4000, 8000]


def test_an_answer_that_is_wrong_another_way_is_not_asked_again_here():
    calls = []

    def model(system, user, *, max_tokens, tier):
        calls.append(max_tokens)
        return {"_parse_error": "invalid after 1 attempt(s): not an object"}

    with pytest.raises(base.AnalysisError):
        base.call_model("Write it.", {"a": 1}, model=model)
    assert calls == [4000]


def test_the_word_for_cut_off_is_the_one_the_reader_of_answers_uses():
    answer, problem, _ = llm._parse_payload_ex('{"plans": [{"name": "Full gro')
    assert answer is None and problem.startswith(llm.TRUNCATED)


# ------------------------------------------- the survey of the second report, the same day
def test_a_total_quoted_with_its_parts_is_still_the_total_and_is_not_added_to_them():
    # Asked which of two readings was right, the founder typed the total and what makes it
    # up. The reader quoted the whole sentence for the total, the parts were seen as its
    # name, and the three were added: £1,400 where £700 was said.
    from packs.market_research_next.quantity import correction_fields, founder_numbers
    from test_treadle_quantity import words

    first = "Hosting about £200 a month, adverts £500 a month. No premises or staff."
    said = "£700 a month: £200 hosting and £500 adverts."
    fields = correction_fields([], {"fixed_costs": said})
    field = next(iter(fields))
    cost = lambda amount, label, quote, **more: {"kind": "fixed_cost", "amount": amount, "currency": "GBP",  # noqa: E731
                                                 "period": "month", "label": label, "said": quote, **more}
    old = [cost(200, "hosting", "Hosting about £200 a month"), cost(500, "adverts", "adverts £500 a month")]
    for quote in (said, "£700 a month"):
        new = [cost(700, None, quote, field=field), cost(200, "hosting", "£200 hosting", field=field),
               cost(500, "adverts", "£500 adverts", field=field)]
        lines = founder_numbers(words(fixed_costs=first, **fields, quantities=old + new)).fixed_costs()[0]
        assert sum(line["amount"] for line in lines) == 700, quote
    # A cost with a name of its own in its own clause is a cost, whatever the others add up to.
    named = "Rent £700 a month: then £200 hosting and £500 adverts."
    fields = correction_fields([], {"fixed_costs": named})
    new = [cost(700, None, named, field=field), cost(200, "hosting", "£200 hosting", field=field),
           cost(500, "adverts", "£500 adverts", field=field)]
    lines = founder_numbers(words(fixed_costs=first, **fields, quantities=old + new)).fixed_costs()[0]
    assert sum(line["amount"] for line in lines) == 1400


def test_a_price_that_includes_something_else_does_not_say_it_includes_vat():
    from test_treadle_quantity import _one

    price = {"kind": "price", "amount": 18, "currency": "GBP", "per": "box", "vat": "included", "said": "£18 a box"}
    for said in ("£18 a box including postage", "£18 a box, postage included", "£18 a box and that includes delivery",
                 "£18 a box inclusive of packing"):
        assert _one(price, said).vat is None, said
    for said in ("£18 a box including VAT", "£18 a box inclusive", "£18 a box, all inclusive",
                 "£18 a box, tax included", "£18 a box all in"):
        assert _one(price, said).vat == "included", said


def test_a_goal_counted_in_customers_is_said_in_the_plural():
    from packs.market_research_next.analysis import revenue_plan

    SMALL = {"value": 0, "unit": "households", "geography": "nearby"}      # so that it stops at the goal
    for noun, said in (("subscriber", "600 subscribers"), ("subscribers", "600 subscribers"),
                       ("paying clinics", "600 paying clinics"), ("box", "600 boxes")):
        met = revenue_plan._from_customers({"amount": 600, "noun": noun, "yearly": 600}, {}, SMALL)["goal"]
        assert met["said"] == said and met["unit"] == revenue_plan.singular(noun)
    one = revenue_plan._from_customers({"amount": 1, "noun": "subscriber", "yearly": 1}, {}, SMALL)["goal"]
    assert one["said"] == "1 subscriber"


def test_the_second_asking_never_wants_more_room_than_a_backend_gives():
    # Twice 12,000 is more than one backend takes in a single call: it refused the call
    # outright, so the second asking failed where it was meant to help (review, 2026-12-09).
    calls = []

    def model(system, user, *, max_tokens, tier):
        calls.append(max_tokens)
        return {"_parse_error": f"invalid after 1 attempt(s): {llm.TRUNCATED}: ends in an unterminated string"}

    with pytest.raises(base.AnalysisError):
        base.call_model("s", {}, model=model, max_tokens=12000)
    assert calls == [12000, llm.MOST_ROOM] and llm.MOST_ROOM == 20000
    calls.clear()
    with pytest.raises(base.AnalysisError):
        base.call_model("s", {}, model=model, max_tokens=llm.MOST_ROOM)
    assert calls == [llm.MOST_ROOM]                                    # no more room to give: not asked again


def test_an_amounts_own_words_are_its_clause_and_a_label_straight_before_it():
    from packs.market_research_next.quantity import Quantity, _own_clause, _unnamed_total

    def cost(amount, said):
        return Quantity(kind="fixed_cost", amount=amount, currency="GBP", period="month", said=said)

    parts = [cost(200, "£200 hosting"), cost(500, "£500 adverts")]
    for said, total in (("£700 a month: £200 hosting and £500 adverts", True),
                        ("Rent: £700 a month, hosting £200 and adverts £500", False),      # a label before a colon
                        ("Rent £700 a month, hosting £200 and adverts £500", False),
                        ("Hosting £200, adverts £500: £700 a month", True),                # the parts first
                        ("£700 a month", True)):
        whole = cost(700, said)
        assert _unnamed_total(whole, [whole] + parts) is total, said
    # An amount said with a suffix or in words is found too.
    big = [cost(500, "£500 hosting"), cost(1000, "£1k adverts")]
    said = "£1.5k a month: £500 hosting and £1k adverts"
    assert _own_clause(cost(1500, said)).strip() == "£1.5k a month:"
    whole = cost(1500, said)
    assert _unnamed_total(whole, [whole] + big) is True
    assert _own_clause(cost(900, "no such amount here")) == "no such amount here"


def test_what_still_says_a_price_is_the_whole_of_what_is_paid():
    from test_treadle_quantity import _one

    price = {"kind": "price", "amount": 18, "currency": "GBP", "per": "box", "vat": "included", "said": "£18 a box"}
    for said in ("£18 a box inclusive of all taxes", "£18 a box, everything is included",
                 "£18 a box and that includes everything", "£18 a box fully inclusive"):
        assert _one(price, said).vat == "included", said
    before = {**price, "vat": "excluded"}
    for said in ("£18 a box excluding VAT", "£18 a box plus tax", "£18 a box, no VAT"):
        assert _one(before, said).vat == "excluded", said                  # the tax is named: the reader's mark stands
