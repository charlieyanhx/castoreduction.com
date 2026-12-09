"""Every tool that needs to know where the customers are reads the reach record
(packs/market_research_next/reach.py), and no longer the founder's sentences."""
from __future__ import annotations

from packs.market_research_next.analysis import channels, competitor_count as cc, pricing, trade_area

C, B, G, I = "customer", "business", "goods", "information"
#: Words that the old lists read wrongly, each beside the record that says what is so.
NO_SHOP = {"delivery_mode": "Web only. We have no physical shop. Buyers are all over Canada.",
           "geography": "The business is web only, with no physical shop. Posted to every province."}
NEVER_VISIT = {"delivery_mode": "It's a web app. We never visit customers.",
               "geography": "We are based in Leeds but customers can be any school in the country."}
LATER = {"delivery_mode": "At the workshop for now. Perhaps kits by post next year.", "geography": "Workshop in Ludlow."}
STALL = {"delivery_mode": "A stall, by post, and to the trade.",
         "geography": "The stall is at Ludlow market. Posted orders go anywhere in the country."}


def way(moves, where, names=(), **more):
    return {"moves": moves, "where": where, "names": list(names), "source": "ticked", **more}


def context(facts, *ways, product="hand-dyed yarn shop", **more):
    intake = {"facts": {"description": product, **facts}}
    if ways:
        intake["reach"] = {"ways": list(ways), **more}
    return {"prep": {"venture": {"attributes": {"product": {"value": product}},
                                 "customer_inputs": {"description": product, "intake": intake}}}}


def test_a_business_nobody_travels_for_gets_no_count_of_sellers_nearby_whatever_its_words():
    # "physical" and "visit" were on the list of in-person words: both businesses were given
    # a map search round a sentence.
    posted = context(NO_SHOP, way(G, "country", ["Canada"]))
    assert "no count of sellers nearby" in cc.inapplicable(posted)
    assert channels.venture_channel(posted) == "online"
    software = context(NEVER_VISIT, way(I, "country", ["UK"], buyers="business"))
    assert cc.inapplicable(software) and channels.venture_channel(software) == "online"
    assert trade_area.figures(posted, registry={}) == []


def test_customers_in_a_place_with_rivals_anywhere_gets_the_people_counted_and_no_map_of_sellers():
    software = context(NEVER_VISIT, way(I, "point", ["Leeds"], km=20, buyers="business"))
    assert cc.inapplicable(software)                    # no seller has to be near
    assert trade_area.applies(software)                 # and the firms round Leeds can be counted


def test_the_place_and_the_distance_come_from_the_record_and_not_from_a_sentence():
    # The first clause of the answer was the place: "... in One shop in Stroud and one in
    # Cirencester" went into a map search.
    two = context({"delivery_mode": "in person", "geography": "One shop in Stroud and one in Cirencester."},
                  way(C, "point", ["Stroud"]), way(C, "point", ["Cirencester"]), product="zero waste refill shop")
    assert cc.inapplicable(two) is None and cc.location_phrase(two) == "Stroud and Cirencester"
    van = context({"delivery_mode": "I go to them.", "geography": "Reading and about 10 miles around it."},
                  way(B, "point", ["Reading"], km=16.09344, unit="mi"), product="mobile bicycle repair")
    assert cc.location_phrase(van) == "Reading"
    assert cc.stated_radius_m(van) == 16093 and cc.stated_unit(van) == "mi"
    # A way put off for later does not make the business sell that way today.
    later = context(LATER, way(C, "point", ["Ludlow"]), way(G, "country", ["UK"], when="planned"))
    assert channels.venture_channel(later) == "in_person" and cc.location_phrase(later) == "Ludlow"


def test_a_business_that_sells_three_ways_is_counted_where_it_has_a_place():
    # Read as online only, its stall's rivals were never looked for.
    mixed = context(STALL, way(C, "point", ["Ludlow market"]), way(G, "country", ["UK"]),
                    way(G, "country", ["UK"], buyers="business"))
    assert cc.inapplicable(mixed) is None and cc.location_phrase(mixed) == "Ludlow market"
    assert channels.venture_channel(mixed) == "both"


def test_what_the_business_sells_is_searched_for_as_the_record_says_it():
    # "made to measure curtains online store" was cut to "made" by a rule about word order.
    shop = context(NO_SHOP, way(C, "point", ["Bath"]), product="made to measure curtains online store",
                   sells="made to measure curtains")
    assert cc.category_phrase(shop) == "made to measure curtains"
    assert cc.category_phrase(context(NO_SHOP, way(C, "point", ["Bath"]), product="specialty coffee shop")) == "specialty coffee shop"


def test_who_buys_is_the_record_and_not_a_list_of_words():
    # A word list over the description decided households or firms.
    firms = context({"delivery_mode": "On site."}, way(B, "region", ["Greater Manchester"], buyers="business"),
                    product="deep cleaning for the kitchens of schools")
    homes = context({"delivery_mode": "On site."}, way(B, "point", ["Leeds"]), product="tutoring for children at schools near offices")
    assert pricing._sells_to_businesses(firms) and trade_area._business_buyers(firms)
    assert not pricing._sells_to_businesses(homes) and not trade_area._business_buyers(homes)


def test_with_no_record_nothing_is_guessed_from_the_founders_sentences():
    # The lists of words that read "no physical shop" and "we never visit customers" as in
    # person are gone, and nothing reads a sentence in their place: with no record a tool
    # says the survey does not say, and does nothing local.
    for words in ({"delivery_mode": "In person.", "geography": "Leeds"}, {"delivery_mode": "Online.", "geography": "Leeds"},
                  NO_SHOP, NEVER_VISIT):
        bare = context(words)
        assert "does not say how customers get this" in cc.inapplicable(bare)
        assert channels.venture_channel(bare) is None and cc.location_phrase(bare) is None
        assert not trade_area.applies(bare) and not pricing._sells_to_businesses(bare)
        assert cc.stated_radius_m(bare) is None
    for module, names in ((cc, ("_ONLINE", "_IN_PERSON", "_delivery_mode", "_PLACE_LEAD", "_geography")),
                          (channels, ("_ONLINE", "_IN_PERSON", "_BOTH", "_SOFTWARE", "_what_it_is")),
                          (pricing, ("_BUSINESS_BUYERS",))):
        for name in names:
            assert not hasattr(module, name), f"{module.__name__}.{name} is still there"


def test_the_places_reach_the_area_tools_as_names_and_are_not_split_out_of_a_phrase_again(monkeypatch):
    seen = []
    monkeypatch.setattr(trade_area.service_area, "find",
                        lambda name, within=None, **kwargs: seen.append((name, within)))
    towns = context({"delivery_mode": "I go to them."}, way(B, "point", ["Tavistock", "Okehampton"], within="Devon", km=24),
                    product="mobile bicycle repair")
    assert trade_area.figures(towns, registry={}) == []
    assert seen == [("Tavistock", "Devon"), ("Okehampton", "Devon")]
    assert cc.location_phrase(towns) == "Tavistock and Okehampton, Devon"


def test_where_the_survey_found_a_place_is_what_the_run_uses_and_the_map_is_not_asked_twice(monkeypatch):
    def never(name, **kwargs):
        raise AssertionError("the run looked the places up again")

    monkeypatch.setattr(trade_area.service_area, "find", never)
    seen = {}
    monkeypatch.setattr(trade_area, "_uk", lambda context, areas: seen.update(areas=areas) or [])
    monkeypatch.setattr(trade_area.uk_area, "country", lambda lat, lng: "England")
    towns = context({"delivery_mode": "I go to them."}, way(B, "point", ["Tavistock", "Okehampton"], within="Devon", km=24),
                    product="mobile bicycle repair", spots={"Tavistock": [50.55, -4.14], "Okehampton": [50.74, -4.0]})
    trade_area.figures(towns, registry={})
    # One distance round the middle of the places it was given for.
    assert [(a["names"], round(a["lat"], 3), a["radius_m"]) for a in seen["areas"]] == [
        (["Tavistock", "Okehampton"], 50.645, 24000)]
