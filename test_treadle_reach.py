"""How a business reaches its customers, as one typed record
(packs/market_research_next/reach.py): each way it sells is a point on the same lines,
and every tool is chosen by where the customers are, never by a kind of business."""
from __future__ import annotations

import pytest

from packs.market_research_next import reach
from packs.market_research_next.reach import Reach, Way

C, B, G, I = "customer", "business", "goods", "information"


def way(moves, where, names=(), **more):
    return {"moves": moves, "where": where, "names": list(names), "source": "ticked", **more}


def record(*ways, **more):
    return {"ways": list(ways), **more}


#: Twenty-three made-up businesses across the lines: the first sixteen were written to
#: cover kinds of business, the last seven are the stretches of a line those missed. Each
#: is (its ways, the method and centre each way must be given).
BUSINESSES = {
    "shop": ([way(C, "point", ["Hebden Bridge"])], [("catchment", "business")]),
    "mobile repair": ([way(B, "point", ["Reading"], km=16)], [("catchment", "customers")]),
    "shop in two towns": ([way(C, "point", ["Stroud"]), way(C, "point", ["Cirencester"])],
                          [("catchment", "business")] * 2),
    "events trailer": ([way(B, "region", ["Devon", "Cornwall"], present="visitors")], [("regional", "customers")]),
    "online shop": ([way(G, "country", ["US"])], [("market", "customers")]),
    "software": ([way(I, "country", ["UK"], buyers="business")], [("market", None)]),
    "online course": ([way(I, "world")], [("market", None)]),
    "marketplace with pickup": ([way(I, "point", ["Sheffield"]), way(C, "point", ["Sheffield"])],
                                [("catchment", None), ("catchment", "business")]),
    "local delivery": ([way(G, "point", ["Bath"], km=13)], [("catchment", "customers")]),
    "sold through shops": ([way(G, "region", ["Wales"], buyers="business")], [("regional", "customers")]),
    "stall, post and wholesale": ([way(C, "point", ["Norwich market"]), way(G, "country", ["UK"]),
                                   way(G, "country", ["UK"], buyers="business")],
                                  [("catchment", "business"), ("market", "customers"), ("market", "customers")]),
    "remote with visits": ([way(I, "region", ["Scotland"], buyers="business"),
                            way(B, "region", ["Scotland"], buyers="business")],
                           [("regional", None), ("regional", "customers")]),
    "studio, kits later": ([way(C, "point", ["Margate"]), way(G, "country", ["UK"], when="planned")],
                           [("catchment", "business")]),
    "regional trade service": ([way(B, "region", ["Greater Manchester"], buyers="business")], [("regional", "customers")]),
    "online, names a chain": ([way(G, "country", ["UK"])], [("market", "customers")]),
    "retreat people travel to": ([way(C, "country", ["UK"], present="visitors")], [("market", "business")]),
    "consultant who flies": ([way(B, "world", buyers="business")], [("market", "customers")]),
    "digital, sold at a stall": ([way(C, "point", ["Camden market"], present="visitors")], [("catchment", "business")]),
    "station kiosk": ([way(C, "point", ["Leeds station"], present="visitors")], [("catchment", "business")]),
    "lockers in offices": ([way(C, "point", ["an office park in Bristol"], buyers="business")], [("catchment", "business")]),
    "seasonal beach hire": ([way(C, "point", ["Woolacombe beach"], present="visitors")], [("catchment", "business")]),
    "franchise territory": ([way(B, "region", ["three postcode districts"])], [("regional", "customers")]),
    "classes, booked online": ([way(C, "point", ["Chorlton"]), way(I, "point", ["Chorlton"])],
                               [("catchment", "business"), ("catchment", None)]),
}


@pytest.mark.parametrize("name", list(BUSINESSES))
def test_every_way_a_business_reaches_customers_is_given_a_method(name):
    ways, expected = BUSINESSES[name]
    found = reach.accepted(record(*ways))
    assert not found.refused
    assert [(r.method, r.centre) for r in found.routes()] == expected


def test_the_method_follows_where_the_customers_are_and_nothing_else():
    # A place is a catchment whether customers walk in, the business drives out, a parcel is
    # delivered or it is ordered in an app; a country is a market whatever moves.
    for moves in reach.MOVES:
        assert reach.accepted(record(way(moves, "point", ["Bath"]))).routes()[0].method == "catchment"
        assert reach.accepted(record(way(moves, "region", ["Wales"]))).routes()[0].method == "regional"
        assert reach.accepted(record(way(moves, "country", ["UK"]))).routes()[0].method == "market"
        assert reach.accepted(record(way(moves, "world"))).routes()[0].method == "market"


def test_who_the_base_is_and_what_is_still_missing_is_said_on_the_route():
    retreat = reach.accepted(record(way(C, "country", ["UK"], present="visitors"))).routes()[0]
    assert retreat.base == "people present" and "travel limit" in " ".join(retreat.notes)
    firms = reach.accepted(record(way(B, "region", ["Greater Manchester"], buyers="business"))).routes()[0]
    assert firms.base == "firms"
    assert reach.accepted(record(way(C, "point", ["Hebden Bridge"]))).routes()[0].base == "households"


def test_a_way_planned_for_later_is_kept_and_not_sized():
    found = reach.accepted(record(way(C, "point", ["Margate"]), way(G, "country", ["UK"], when="planned")))
    assert len(found.ways) == 2 and len(found.routes()) == 1
    assert [w.when for w in found.planned()] == ["planned"]


def test_what_the_tools_ask_of_the_record():
    online = reach.accepted(record(way(G, "country", ["US"])))
    assert online.known() and not online.has_place() and online.channel() == "online"
    shop = reach.accepted(record(way(C, "point", ["Hebden Bridge"], km=12)))
    assert shop.has_place() and shop.channel() == "in_person"
    assert [(p.names, p.km) for p in shop.places()] == [(("Hebden Bridge",), 12.0)]
    mixed = reach.accepted(record(way(C, "point", ["Norwich market"]), way(G, "country", ["UK"])))
    assert mixed.has_place() and mixed.channel() == "both"
    # A way planned for later does not make the business online today.
    later = reach.accepted(record(way(C, "point", ["Margate"]), way(G, "country", ["UK"], when="planned")))
    assert later.channel() == "in_person"
    assert not Reach().known() and Reach().channel() is None and not Reach().has_place()


@pytest.mark.parametrize("bad,why", [
    (way("teleport", "point", ["Bath"]), "what moves"),
    (way(C, "galaxy", ["Bath"]), "where"),
    (way(C, "point", []), "names no place"),
    (way(C, "region", [" "]), "names no place"),
    (way(B, "point", ["Reading"], km=0), "how far"),
    (way(B, "point", ["Reading"], km=-3), "how far"),
    (way(C, "point", ["Bath"], when="someday"), "when"),
    (way(C, "point", ["Bath"], buyers="aliens"), "who buys"),
])
def test_a_way_that_cannot_be_used_is_refused_with_its_reason(bad, why):
    found = reach.accepted(record(bad))
    assert not found.ways and why in found.refused[0]


WORDS = {"delivery_mode": "Web only. We have no physical shop. Buyers are all over Canada.",
         "geography": "Posted to every province, nowhere abroad yet."}


def test_a_way_that_was_read_must_quote_the_founder_and_a_ticked_one_need_not():
    read = {"moves": G, "where": "country", "names": ["Canada"], "source": "read", "field": "delivery_mode",
            "said": "Buyers are all over Canada"}
    assert reach.accepted(record(read), WORDS).ways[0].said == "Buyers are all over Canada"
    invented = {**read, "said": "We send from a unit in Winnipeg"}
    found = reach.accepted(record(invented), WORDS)
    assert not found.ways and "quote not in the founder's answers" in found.refused[0]
    assert reach.accepted(record(way(G, "country", ["Canada"])), WORDS).ways         # ticked: no quote asked of it


def test_the_record_rides_with_the_survey_and_is_empty_when_there_is_none():
    context = {"prep": {"venture": {"customer_inputs": {"intake": {"facts": WORDS, "reach": record(
        way(G, "country", ["Canada"]), sells="hand-dyed yarn", currency="CAD", country="CA")}}}}}
    found = reach.of(context)
    assert found.channel() == "online" and found.sells == "hand-dyed yarn"
    assert (found.currency, found.country) == ("CAD", "CA")
    assert not reach.of({"prep": {"venture": {"customer_inputs": {"intake": {"facts": WORDS}}}}}).known()
    assert reach.accepted(found.as_dict()).as_dict() == found.as_dict()             # it survives being stored


def test_two_answers_that_say_different_things_are_asked_about_not_averaged():
    # "Online." and "Classes in the park in Chorlton on Sunday mornings."
    words = {"delivery_mode": "Online.", "geography": "Classes in the park in Chorlton on Sunday mornings."}
    found = reach.accepted(record(
        {"moves": I, "where": "world", "names": [], "source": "read", "field": "delivery_mode", "said": "Online"},
        {"moves": C, "where": "point", "names": ["Chorlton"], "source": "read", "field": "geography",
         "said": "Classes in the park in Chorlton"}), words)
    asked = reach.questions(found, words)
    assert [q["key"] for q in asked] == ["reach"]
    assert "Online" in asked[0]["ask"] and "Classes in the park in Chorlton" in asked[0]["ask"]
    # Said in one answer, or ticked, nothing is asked.
    assert not reach.questions(reach.accepted(record(way(C, "point", ["Chorlton"]), way(I, "point", ["Chorlton"]))), words)
    # And a record with nothing usable in it is asked about too.
    assert [q["key"] for q in reach.questions(Reach(), words)] == ["reach"]


# --- found by the reader's first run on the free model, 2026-12-08
SEVERAL = {"delivery_mode": "A stall, by post, and to the trade.",
           "geography": "The stall is at Ludlow market. Posted orders go anywhere in the country."}


def _read(moves, where, names, said, answer, **more):
    return {"moves": moves, "where": where, "names": names, "source": "read", "said": said, "field": answer, **more}


def test_a_way_the_founder_named_without_saying_where_is_kept_and_asked_about():
    # "to the trade" was dropped in silence because no answer says where those customers are.
    found = reach.accepted(record(
        _read(C, "point", ["Ludlow market"], "A stall", "delivery_mode"),
        _read(G, "country", ["the country"], "Posted orders go anywhere in the country", "geography"),
        _read(G, None, [], "to the trade", "delivery_mode", buyers="business")), SEVERAL)
    assert not found.refused and len(found.ways) == 2
    assert [(w.moves, w.buyers, w.said) for w in found.unplaced] == [("goods", "business", "to the trade")]
    assert len(found.routes()) == 2                      # nothing is researched for a way with no place
    assert found.channel() == "both"
    asked = reach.questions(found, SEVERAL)
    assert [q["key"] for q in asked] == ["reach"] and "to the trade" in asked[0]["ask"] and "where" in asked[0]["ask"]
    assert reach.accepted(found.as_dict(), SEVERAL).as_dict() == found.as_dict()
    # Ticked, a way always has its place: one without is refused, not parked.
    assert "where" in reach.accepted(record(way(G, None, []))).refused[0]


def test_one_answer_that_gives_several_ways_is_not_at_odds_with_another_that_places_one():
    # The stall was quoted from one answer and the post from the other; the first answer
    # names both, so nothing disagrees.
    found = reach.accepted(record(
        _read(C, "point", ["Ludlow market"], "A stall", "delivery_mode"),
        _read(G, None, [], "by post", "delivery_mode"),
        _read(G, "country", ["the country"], "Posted orders go anywhere in the country", "geography")), SEVERAL)
    assert not found.unplaced                            # "by post" is the way the other answer places
    assert not reach.questions(found, SEVERAL)


def test_the_same_way_said_twice_is_one_way():
    said = {"delivery_mode": "Customers are across the country.", "geography": "We send to every county."}
    found = reach.accepted(record(
        _read(G, "country", ["the country"], "Customers are across the country", "delivery_mode"),
        _read(G, "country", ["every county"], "We send to every county", "geography")), said)
    assert len(found.ways) == 1 and found.ways[0].names == ("the country", "every county")
    # Two sites are two ways: each has a catchment of its own.
    assert len(reach.accepted(record(way(C, "point", ["Stroud"]), way(C, "point", ["Cirencester"]))).ways) == 2


def test_a_way_for_later_that_has_no_place_yet_is_listed_and_not_asked_about():
    words = {"delivery_mode": "At the workshop for now. Perhaps kits by post next year."}
    found = reach.accepted(record(
        _read(C, "point", ["Ludlow"], "At the workshop for now", "delivery_mode"),
        _read(G, None, [], "Perhaps kits by post next year", "delivery_mode", when="planned")), words)
    assert not reach.questions(found, words) and found.channel() == "in_person"
    assert [(w.moves, w.when) for w in found.planned()] == [("goods", "planned")]
    assert reach.accepted(found.as_dict(), words).as_dict() == found.as_dict()


def test_a_business_that_has_not_opened_is_researched_as_it_plans_to_open():
    # "Starting in Sheffield, one postcode at a time": the reader marked the only way as
    # planned, twice running, and the record then said nothing about how the business sells.
    # Later is later than the other ways: with none of them for now, the plan is the business.
    words = {"geography": "Starting in Sheffield, one postcode at a time."}
    found = reach.accepted(record(_read(C, "point", ["Sheffield"], "Starting in Sheffield", "geography", when="planned")), words)
    assert found.known() and [r.method for r in found.routes()] == ["catchment"] and not found.planned()
    assert not reach.questions(found, words)


# --- found on the answers behind the stored reports, 2026-12-08
def test_where_rivals_are_looked_for_follows_what_moves_not_where_the_customers_are():
    # Software sold first to firms round one city has its customers in a place and its
    # rivals anywhere: counting the sellers on that city's map would be the old mistake the
    # other way round. A seller has to be near only when somebody has to travel.
    find = lambda *w: [r.rivals for r in reach.accepted(record(*w)).routes()]      # noqa: E731
    assert find(way(C, "point", ["Bath"])) == ["map"] and find(way(B, "region", ["Devon"])) == ["map"]
    assert find(way(G, "point", ["Bath"], km=13)) == ["map and web"]        # the local round and the national box
    assert find(way(I, "region", ["Columbus"], buyers="business")) == ["web"]
    assert find(way(G, "country", ["US"])) == ["web"] and find(way(C, "country", ["UK"])) == ["web"]
    software = reach.accepted(record(way(I, "region", ["Columbus"], buyers="business")))
    assert software.has_place() and not software.near_rivals()
    assert reach.accepted(record(way(C, "point", ["Bath"]))).near_rivals()
    assert not reach.accepted(record(way(G, "country", ["US"]))).near_rivals()


HOW = {"description": "Remote support for small offices.",
       "delivery_mode": "A mix: remote first, visits to the office when needed.", "geography": "Offices in and around Leeds."}


def test_only_the_answer_about_how_it_is_sold_can_be_at_odds_with_the_others():
    # Any two answers were compared at first: a description and a place that each gave one
    # way were "at odds", and the founder was asked which was true. The reader is told to
    # quote the how-answer for every way it states, so that answer is the one to hold to.
    found = reach.accepted(record(
        _read(I, "point", ["Leeds"], "remote first", "delivery_mode", buyers="business"),
        _read(B, "point", ["Leeds"], "visits to the office when needed", "delivery_mode", buyers="business"),
        _read(I, "point", ["Leeds"], "Remote support", "description", buyers="business")), HOW)
    assert not reach.questions(found, HOW)
    # Asked only where another answer gives a kind of sale the how-answer does not.
    odd = {"delivery_mode": "Online.", "geography": "Classes in the park in Chorlton on Sunday mornings."}
    two = reach.accepted(record(_read(I, "world", [], "Online", "delivery_mode"),
                                _read(C, "point", ["Chorlton"], "Classes in the park in Chorlton", "geography")), odd)
    assert [q["key"] for q in reach.questions(two, odd)] == ["reach"]
    # With no answer about how it is sold, the others are all there is, and they are not at odds.
    none = {"description": "Remote support.", "geography": "Visits to offices around Leeds."}
    alone = reach.accepted(record(_read(I, "point", ["Leeds"], "Remote support", "description"),
                                  _read(B, "point", ["Leeds"], "Visits to offices around Leeds", "geography")), none)
    assert not reach.questions(alone, none)


def test_a_distance_round_a_named_place_is_a_catchment_whatever_it_was_called():
    # "Reading and about 10 miles around it" was read as a point in one run and a region in
    # the next. Where a place ends and a region begins is a matter of degree; a stated
    # distance settles it.
    called_region = reach.accepted(record(way(B, "region", ["Reading"], km=16)))
    assert [(w.where, r.method) for w, r in zip(called_region.ways, called_region.routes())] == [("point", "catchment")]
    assert reach.accepted(record(way(B, "region", ["Devon", "Cornwall"]))).routes()[0].method == "regional"


# --- found by comparing the tools on stored answers, with and without the record, 2026-12-08
def test_the_wider_area_places_sit_in_is_not_another_place():
    # "Two towns, and their state" was read as three places: the state's own centre would
    # have been searched round as if it were a third town.
    found = reach.accepted(record(way(B, "point", ["Tavistock", "Okehampton"], within="Devon", km=24)))
    assert found.ways[0].names == ("Tavistock", "Okehampton") and found.ways[0].within == "Devon"
    assert reach.place_text(found.ways) == "Tavistock and Okehampton, Devon"
    assert reach.area_text(found.ways) == "Tavistock and Okehampton, Devon within 24 km"
    assert reach.accepted(found.as_dict()).as_dict() == found.as_dict()
    assert reach.place_text(reach.accepted(record(way(C, "point", ["Ludlow"]))).ways) == "Ludlow"


def test_the_towns_a_business_travels_to_are_one_way_and_two_shops_are_two():
    # A groomer who drives to four towns was read as four ways, each to be researched alone.
    # Where the business or its goods go to the customer, the places are one area served.
    said = {"geography": "Tavistock, Okehampton and Lydford, about 15 miles."}
    rounds = reach.accepted(record(
        _read(B, "point", ["Tavistock"], "Tavistock", "geography", km=24),
        _read(B, "point", ["Okehampton"], "Okehampton", "geography", km=24),
        _read(B, "point", ["Lydford"], "Lydford", "geography", km=24)), said)
    assert len(rounds.ways) == 1 and rounds.ways[0].names == ("Tavistock", "Okehampton", "Lydford")
    shops = reach.accepted(record(way(C, "point", ["Stroud"]), way(C, "point", ["Cirencester"])))
    assert len(shops.ways) == 2


def test_goods_sent_across_a_region_have_their_rivals_on_the_web_not_on_a_map():
    # "Mainland delivery" was read as a region in three runs running, and a region had a map
    # search: an online shop again counted on a map. Where a region ends and a country
    # begins is a matter of degree; whoever posts there competes, and they are not on a map.
    find = lambda *w: [r.rivals for r in reach.accepted(record(*w)).routes()]      # noqa: E731
    assert find(way(G, "region", ["the mainland"])) == ["web"]
    assert find(way(G, "point", ["Bath"], km=13)) == ["map and web"]         # a local round still has local rivals
    assert find(way(B, "region", ["Devon"])) == ["map"] and find(way(C, "region", ["Devon"])) == ["map"]
    assert not reach.accepted(record(way(G, "region", ["the mainland"]))).near_rivals()


# --- said back to the founder on the review page
def test_each_way_is_said_back_in_plain_words():
    found = reach.accepted(record(
        way(C, "point", ["Ludlow"], km=12.87, unit="mi"),
        way(B, "point", ["Tavistock", "Okehampton"], within="Devon", km=24, buyers="business"),
        way(G, "country", ["UK"], buyers="both"), way(I, "world"),
        way(G, "region", ["the west coast"], when="planned")))
    lines = [(line["what"], line["read"]) for line in reach.said_back(found)]
    assert lines == [
        ("Customers come to you", "at Ludlow, from about 8 miles around"),
        ("You go to the customer", "around Tavistock and Okehampton, Devon, within about 24 km. Sold to businesses"),
        ("It is sent or delivered", "anywhere in UK. Sold to the public and to businesses"),
        ("It is delivered online", "to customers anywhere"),
        ("Later, not yet: it is sent or delivered", "across the west coast")]
