"""A kind of business named as a rival is not one business.

"The chain places", "every electrician" and "supermarket own brands" have no one place on
the map, no one price and are not one seller in a split. Until 2026-12-10 each part of the
founder's answer was looked up as a business, and pricing spent three of its five places on
kinds with no website (docs/treadle/SPECTRUM_PLAN_2026-12-08.md, step 5 and paid-run rows).

Every business and place here is made up.
"""
from __future__ import annotations

import re

import pytest

from packs.market_research_next import research
from packs.market_research_next.analysis import competitor_count, rival_names, rivals, share

PAGE = "https://haldenrefills.example/about"
PAGES = {PAGE: "Halden Refills sells washing-up liquid and laundry liquid by weight to households."}
SHOP = [{"moves": "customer", "where": "point", "names": ["Marlow Cross"], "source": "ticked"}]


@pytest.mark.parametrize("name,typed,shape", [
    ("the chain places", True, "kind"), ("every electrician", False, "kind"),
    ("Supermarket own brands", True, "kind"), ("local cafes", False, "kind"),
    ("the Eastgate Road shops", True, "kind"), ("the barbers on Bondgate", True, "kind"),
    ("Marketplace sellers", True, "kind"), ("A few one-man bands", True, "kind"),
    ("a lot of small makers online", True, "kind"),
    ("The Cake Shop", True, "firm"), ("Two Brothers Plumbing", True, "firm"),
    ("Smiths Plumbers", True, "firm"), ("the Cotswold Kitchens", True, "firm"),
    ("Bread on Bond", True, "firm"), ("Pie in the Sky", True, "firm"), ("Lush", True, "firm"),
    ("All Seasons Roofing", True, "firm"), ("Halden Refills", True, "firm"), ("Tyred.io", True, "firm"),
    ("two brothers plumbing", False, "firm"),
    ("mobile mechanics", False, "unsure"), ("two brothers", False, "unsure"),
    # A capital that may only open a sentence, one capitalised plural, a lowercase plural
    # among names in capitals, and "the" or "my" before a lowercase thing: asked, not decided.
    ("Supermarket own brands", False, "unsure"), ("Smiths", True, "unsure"),
    ("Supermarkets", False, "unsure"), ("fresh greens", True, "unsure"),
    ("the supermarket", True, "unsure"), ("my neighbour", False, "unsure"),
    ("any plumber", False, "kind"), ("a handyman", False, "kind"),
    ("None that I know of", True, "none"), ("not sure", False, "none"),
])
def test_the_shape_of_the_words_tells_a_business_from_a_kind(name, typed, shape):
    assert rival_names.shape(name, typed) == shape


def test_capitals_past_the_first_letter_say_the_founder_writes_names_in_capitals():
    assert rival_names.capitals("Halden Refills and the local shops")
    assert not rival_names.capitals("halden refills and the local shops")
    assert not rival_names.capitals("Mobile mechanics")


def _ctx(named: str, listed=(), places=None) -> dict:
    intake = {"facts": {"named_competitors": named}, "reach": {"ways": SHOP}}
    ctx = {"prep": {"venture": {"customer_inputs": {"intake": intake}}},
           "competitive_landscape": {"metrics": {"competitors": list(listed)}}}
    if places is not None:
        ctx["competitor_count"] = {"data": {"available": True, **places}}
    return ctx


def test_only_what_may_be_one_business_is_looked_up_on_the_map():
    ctx = _ctx("Halden Refills and the local shops. None other.")
    assert competitor_count.named_rivals(ctx) == ["Halden Refills"]
    assert competitor_count.named_kinds(ctx) == ["the local shops"]


def test_two_sentences_are_two_names():
    ctx = _ctx("Halden Refills. The independent shops on Eastgate Road.")
    assert competitor_count.named_rivals(ctx) == ["Halden Refills"]
    assert competitor_count.named_kinds(ctx) == ["The independent shops on Eastgate Road"]


def test_an_answer_that_names_no_rival_looks_nothing_up():
    assert competitor_count.named_rivals(_ctx("None that I know of")) == []


def _judged(name, url="https://haldenrefills.example", quote="sells washing-up liquid and laundry liquid by weight"):
    entry = {"name": name, "url": url, "channel": "in_person", "need": "same", "offer": "same",
             "buyers": "same", "why": "It sells refills.", "quote": quote, "quote_url": PAGE}
    return rivals.grounded(entry, pages=PAGES, words={}, other=())


def test_a_kind_is_kept_in_the_grid_but_not_priced_counted_or_placed():
    listed = [_judged("Halden Refills"), _judged("the local shops", url=None)]
    places = {"count": 2, "competitors": [{"name": "Local Shops Ltd", "km": 0.4}],
              "beyond": [], "distance_unit": "km"}
    ctx = _ctx("Halden Refills and the local shops", listed, places)
    by_name = {r["name"]: r for r in rivals.graded(ctx)}
    kind = by_name["the local shops"]
    assert kind["kind"] is True and kind["km"] is None and kind["reach"] is None
    assert kind["reason"] == rivals.KIND_REASON
    assert [r["name"] for r in rivals.priceable(ctx)] == ["Halden Refills"]
    row = next(r for r in rivals.grid(ctx) if r["name"] == "the local shops")
    assert row["kind"] is True and "Not one seller" in row["access"]


def test_a_kind_is_not_one_seller_and_makes_the_count_a_floor():
    listed = [_judged("Halden Refills"), _judged("the local shops", url=None)]
    found = share.sellers(_ctx("Halden Refills and the local shops", listed))
    assert (found["count"], found["basis"], found["at_least"]) == (1, "found", True)
    counted = share.sellers(_ctx("Halden Refills and the local shops", listed,
                                 {"count": 3, "competitors": [{"name": "Halden Refills", "km": 1.0}],
                                  "beyond": []}))
    assert counted["count"] == 3 and counted["at_least"] is True


def test_the_founder_is_asked_which_businesses_are_meant():
    asked = research._kinds_named(_ctx("the local shops and mobile mechanics"))
    assert len(asked) == 2
    assert asked[0].startswith('The founder named "the local shops" as a rival')
    assert asked[1].startswith('It is not clear whether "mobile mechanics"')
    for said in asked:
        assert not re.search(r"\byou(r|rs)?\b", said, re.I) and "—" not in said
        assert not re.search(r"\b[a-z]+_[a-z_]+\b", said)


def test_a_writer_listing_a_kind_in_lowercase_plural_is_caught_without_the_founder():
    listed = [_judged("Halden Refills"), _judged("supermarket own brands", url=None)]
    ctx = _ctx("Halden Refills", listed)
    assert [r["name"] for r in rivals.priceable(ctx)] == ["Halden Refills"]


@pytest.mark.parametrize("answer,looked", [
    ("St. Albans Bakery and Dr. Pet", ["St. Albans Bakery", "Dr. Pet"]),
    ("Halden Co. Ltd. and Marlow Bros. Plumbing", ["Halden Co. Ltd", "Marlow Bros. Plumbing"]),
])
def test_a_shortened_word_is_not_the_end_of_a_sentence(answer, looked):
    assert competitor_count.named_rivals(_ctx(answer)) == looked


def test_a_founder_who_types_in_lowercase_keeps_their_businesses_looked_up_and_priced():
    listed = [_judged("halden refills"), _judged("mobile mechanics", url=None)]
    ctx = _ctx("halden refills, mobile mechanics", listed)
    assert competitor_count.named_rivals(ctx) == ["halden refills", "mobile mechanics"]
    assert not any(r.get("kind") for r in rivals.graded(ctx))
    assert [r["name"] for r in rivals.priceable(ctx)] == ["halden refills", "mobile mechanics"]


def test_a_habit_or_a_substitute_is_not_relabelled_a_kind_of_seller():
    habit = rivals.grounded({"name": "buying single-use bottles at the supermarket", "url": None,
                             "channel": "in_person", "need": "same", "offer": "none", "buyers": "same",
                             "why": "What customers do now.", "quote": "sells washing-up liquid",
                             "quote_url": PAGE}, pages=PAGES, words={}, other=())
    (row,) = [r for r in rivals.graded(_ctx("Halden Refills", [habit]))]
    assert not row.get("kind") and row["reason"] != rivals.KIND_REASON


def test_a_name_past_the_lookups_is_not_said_to_have_been_looked_up():
    answer = "aa shop, bb shop, cc shop, dd shop, mobile mechanics"
    (said,) = research._kinds_named(_ctx(answer))
    assert "not looked up" in said and "looked up as one business" not in said


# --------------------------------------------------------------------------- second review
def _entry(name, url=None, **answers):
    entry = {"name": name, "url": url, "channel": "in_person", "need": "same", "offer": "same",
             "buyers": "same", "why": "It sells refills.", "quote": "sells washing-up liquid",
             "quote_url": PAGE, **answers}
    return rivals.grounded(entry, pages=PAGES, words={}, other=())


def test_a_kind_judged_a_substitute_has_no_one_price():
    ctx = _ctx("Halden Refills", [_judged("Halden Refills"), _entry("supermarket own brands", offer="different")])
    assert [r["name"] for r in rivals.priceable(ctx)] == ["Halden Refills"]
    row = next(r for r in rivals.graded(ctx) if r["name"] == "supermarket own brands")
    assert row["label"] == "substitute" and row["kind"] is True
    assert row["reason"] != rivals.KIND_REASON


def test_a_kind_the_founder_named_keeps_the_founders_floor():
    ctx = _ctx("Halden Refills and the local shops", [_entry("the local shops", need="different")])
    (row,) = rivals.graded(ctx)
    assert row["kind"] is True and row["label"] == "close" and row.get("floor") == "named"
    assert rivals.priceable(ctx) == []


def test_a_founders_name_past_the_lookup_cap_keeps_its_shape_and_its_price():
    answer = "aa shop, bb shop, cc shop, dd shop, fresh greens"
    ctx = _ctx(answer, [_judged("fresh greens")])
    assert "fresh greens" not in competitor_count.named_rivals(ctx)
    (row,) = rivals.graded(ctx)
    assert not row.get("kind") and row["named"] is True
    assert [r["name"] for r in rivals.priceable(ctx)] == ["fresh greens"]


@pytest.mark.parametrize("answer,looked,kinds", [
    ("Acme Inc. The local shops", ["Acme Inc"], ["The local shops"]),
    ("Halden Ltd. The barbers on Bondgate", ["Halden Ltd"], ["The barbers on Bondgate"]),
    ("Co-op. The local shops", ["Co-op"], ["The local shops"]),
    ("halden refills. the local shops", ["halden refills"], ["the local shops"]),
    ("Marlow Dept. Store", ["Marlow Dept. Store"], []),
])
def test_a_full_stop_ends_a_sentence_unless_it_shortens_a_word(answer, looked, kinds):
    ctx = _ctx(answer)
    assert competitor_count.named_rivals(ctx) == looked
    assert competitor_count.named_kinds(ctx) == kinds


def test_a_writers_kind_sharing_one_word_with_a_founders_business_is_not_that_business():
    ctx = _ctx("Bakers Dozen", [_judged("Bakers Dozen"), _entry("the bakers")])
    by_name = {r["name"]: r for r in rivals.graded(ctx)}
    assert by_name["the bakers"]["kind"] is True and not by_name["Bakers Dozen"].get("kind")
    assert [r["name"] for r in rivals.priceable(ctx)] == ["Bakers Dozen"]


def test_one_lowercase_plural_word_from_a_writer_is_a_kind():
    assert rival_names.is_kind("supermarkets") and not rival_names.is_kind("Fresh Greens Ltd")


# --------------------------------------------------------------------------- the line set
@pytest.mark.parametrize("name,shape", [
    ("Geek Squad for the really small jobs", "firm"), ("Veolia do bins but they chase big sites", "firm"),
    ("Hago do not want small offices", "firm"), ("Big producers from up north who sell cheaper", "kind"),
    ("The boarding kennels out on the bypass", "kind"), ("Two other sweeps", "kind"),
    ("mostly", "unsure"), ("to be honest", "unsure"), ("Haven't really looked yet", "unsure"),
])
def test_a_name_and_what_the_founder_says_of_it_is_still_a_name(name, shape):
    assert rival_names.shape(name, True) == shape


def _line_cases():
    import json
    from pathlib import Path

    data = json.loads((Path(__file__).parent / "tests/treadle/lines/cases.json").read_text(encoding="utf-8"))
    return data["cases"] if isinstance(data, dict) else data


def _context_of(case):
    return {"prep": {"venture": {"customer_inputs": {"intake": {"facts": dict(case["answers"])}}}}}


def test_on_the_line_set_a_business_that_names_a_rival_still_has_one_looked_up():
    lost = [c["id"] for c in _line_cases() if c["at"]["rivals named"] == "by name"
            and not competitor_count.named_rivals(_context_of(c))]
    # "every sitter on Rover": the rival is the sitters, a kind; the name is where they are.
    assert lost == ["dog-sleepover"]


def test_on_the_line_set_the_reading_of_named_rivals_mostly_meets_each_businesss_point():
    # Measured 2026-12-10: 40 of 52 meet the point, 4 are asked, and 8 are answers that
    # name a business and a kind together, which one point on the line cannot say.
    right = 0
    for case in _line_cases():
        named = competitor_count.named(_context_of(case))
        shapes = [n["shape"] for n in named]
        got = ("none" if not named else "by name" if "firm" in shapes
               else "as a kind" if "kind" in shapes else "asked")
        right += got == case["at"]["rivals named"]
    assert right >= 40
