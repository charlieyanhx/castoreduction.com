"""The rival search covers the area the founder serves and includes the rivals they named
(print plan item 10, 2026-11-23). In the beta every search counted rivals within 1.6 km,
even for a van serving a 4-mile radius, and rivals the founder named were never looked up.
"""
from __future__ import annotations

from packs.market_research_next.analysis import competitor_count as cc


def ctx(geography="", named="", km=None, unit="km"):
    """A venture customers come to. The place and the distance are the survey's typed
    record (reach.py): a distance was read out of the area answer by a pattern until
    2026-12-08, and the answer is kept here only to show it is no longer what is read."""
    attrs = {"geography": {"value": geography, "basis": "stated"}}
    if named:
        attrs["named_competitors"] = {"value": named, "basis": "stated"}
    way = {"moves": "customer", "where": "point", "names": ["the studio"], "source": "ticked",
           **({"km": km, "unit": unit} if km else {})}
    return {"prep": {"venture": {"attributes": attrs, "customer_inputs": {"intake": {"reach": {"ways": [way]}}}}}}


def test_a_stated_distance_replaces_the_default():
    assert cc.stated_radius_m(ctx("North Leeds, roughly a 4-mile radius", km=6.437376, unit="mi")) == 6437
    assert cc.stated_radius_m(ctx("within 10 km of the studio", km=10)) == 10000
    assert cc.stated_radius_m(ctx("NW 23rd Avenue, Portland")) is None
    # A distance only the sentence gives is not read out of it.
    assert cc.stated_radius_m(ctx("within 10 km of the studio")) is None


def test_a_stated_distance_is_the_founders_and_is_not_pulled_inside_bounds():
    # It was held between 800 m and 40 km, bounds nobody had a reason for (2026-12-08).
    assert cc.stated_radius_m(ctx(km=321.8)) == 321800
    assert cc.stated_radius_m(ctx(km=0.1)) == 100


def test_the_rival_count_and_the_market_size_read_the_same_distance():
    # 2026-12-01: rivals were counted over the founder's 15 miles while the market was
    # sized on 3 km circles, because the two sections read the area two ways. Both now
    # count over the one list of areas (service_area.areas), made from the survey's record.
    from packs.market_research_next import reach
    from packs.market_research_next.analysis import service_area
    for km in (19.312128, 8.0, 9.656064):
        context = ctx(km=km)
        areas = service_area.areas(reach.of(context).places(), {"the studio": (53.8, -1.5)})
        assert [a["radius_m"] for a in areas] == [cc.stated_radius_m(context)]
    # With no distance there is no area for either count, and no circle is supplied.
    assert service_area.areas(reach.of(ctx()).places(), {"the studio": (53.8, -1.5)}) == []


def test_named_rivals_are_split_into_names():
    assert cc.named_rivals(ctx(named="Barista and Coava Coffee; Starbucks two blocks away")) == [
        "Barista", "Coava Coffee", "Starbucks"]
    assert len(cc.named_rivals(ctx(named="A1, B2, C3, D4, E5, F6"))) == cc.NAMED_LOOKUPS


def test_a_place_is_within_the_area_beyond_it_or_neither():
    area = [{"names": ["the studio"], "lat": 45.5, "lng": -122.7, "radius_m": 5000, "stated": True}]
    rows = [{"name": "In", "address": "", "lat": 45.51, "lng": -122.7},
            {"name": "Near", "address": "", "lat": 45.57, "lng": -122.7},
            {"name": "Away", "address": "", "lat": 46.5, "lng": -122.7},
            {"name": "Unplaced", "address": "", "lat": None, "lng": None},
            {"name": "In", "address": "", "lat": 45.51, "lng": -122.7}]
    within, beyond, neither = cc.placed(rows, area)
    assert [p["name"] for p in within] == ["In", "Unplaced"] and within[0]["km"] == 1.1
    assert [(p["name"], p["km"]) for p in beyond] == [("Near", 7.8)] and neither == 1


def test_a_distance_is_told_in_the_founders_own_unit():
    # 2026-11-25: "within about 15 miles of downtown Austin" was read back as "24.1 km"
    assert cc.stated_unit(ctx("within about 15 miles of downtown Austin", km=24.14, unit="mi")) == "mi"
    assert cc.stated_unit(ctx("within 10 km of the studio", km=10)) == "km"
    assert cc.stated_unit(ctx("NW 23rd Avenue, Portland")) == "km"
    assert cc.distance(24.14, "mi") == "15 miles"
    assert cc.distance(1.6093, "mi") == "1 mile"
    assert cc.distance(24.14) == "24.1 km"


def test_a_name_lookup_keeps_only_the_business_the_founder_named():
    # 2026-12-01: the first hit for a named rival was taken whatever it was called.
    assert cc.is_named("Ridge Runners", "Ridge Runners Ltd")
    assert cc.is_named("Bean & Bramble", "The Bean and Bramble Cafe")
    assert not cc.is_named("Tails Club", "Kate's Tails Walking")
    assert not cc.is_named("Tails Club", "The Red Box Gifts")


def test_a_street_or_a_town_found_by_name_is_not_a_rival():
    assert cc._a_business({"name": "Mill Lane Barbers", "category": "barber_shop"})
    assert not cc._a_business({"name": "Mill Lane", "category": "route"})
    assert not cc._a_business({"name": "Mill Lane", "category": None})
