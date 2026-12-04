"""The rival search covers the area the founder serves and includes the rivals they named
(print plan item 10, 2026-11-23). In the beta every search counted rivals within 1.6 km,
even for a van serving a 4-mile radius, and rivals the founder named were never looked up.
"""
from __future__ import annotations

from packs.market_research_next.analysis import competitor_count as cc


def ctx(geography="", named=""):
    attrs = {"geography": {"value": geography, "basis": "stated"}}
    if named:
        attrs["named_competitors"] = {"value": named, "basis": "stated"}
    return {"prep": {"venture": {"attributes": attrs, "customer_inputs": {}}}}


def test_a_stated_radius_replaces_the_default():
    assert cc.stated_radius_m(ctx("North Leeds, roughly a 4-mile radius")) == 6437
    assert cc.stated_radius_m(ctx("within 10 km of the studio")) == 10000
    assert cc.stated_radius_m(ctx("NW 23rd Avenue, Portland")) is None


def test_a_stated_radius_stays_within_bounds():
    assert cc.stated_radius_m(ctx("a 200 mile radius")) == cc.STATED_RADIUS_BOUNDS[1]
    assert cc.stated_radius_m(ctx("within 0.1 km")) == cc.STATED_RADIUS_BOUNDS[0]


def test_the_rival_count_and_the_market_size_read_the_same_radius():
    # 2026-12-01: rivals were counted over the founder's 15 miles while the market was
    # sized on 3 km circles, because the two sections read the area two ways.
    from packs.market_research_next.analysis import service_area
    for said in ("Two towns. I'd keep it to about 12 miles from my house so I'm not driving all day",
                 "Within 8 km of the depot", "Ridgeway and Marsh, a 6 mile radius"):
        assert cc.stated_radius_m(ctx(said)) == service_area.stated_radius_m(said)
    assert cc.stated_radius_m(ctx("People will drive about 2 miles to us")) is None


def test_named_rivals_are_split_into_names():
    assert cc.named_rivals(ctx(named="Barista and Coava Coffee; Starbucks two blocks away")) == [
        "Barista", "Coava Coffee", "Starbucks"]
    assert len(cc.named_rivals(ctx(named="A1, B2, C3, D4, E5, F6"))) == cc.NAMED_LOOKUPS


def test_a_named_rival_is_kept_whatever_its_distance():
    near = [{"name": f"P{i}", "address": "", "lat": 45.5, "lng": -122.7} for i in range(5)]
    far = {"name": "Halfords", "address": "", "lat": 46.5, "lng": -122.7, "named": True}
    kept, farther, _ = cc.local(near + [far])
    assert any(p["name"] == "Halfords" for p in kept) and farther == 0


def test_a_distance_is_told_in_the_founders_own_unit():
    # 2026-11-25: "within about 15 miles of downtown Austin" was read back as "24.1 km"
    assert cc.stated_unit(ctx("within about 15 miles of downtown Austin")) == "mi"
    assert cc.stated_unit(ctx("within 10 km of the studio")) == "km"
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
