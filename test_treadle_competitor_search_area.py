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
    assert cc.stated_radius_m(ctx("0.1 km")) == cc.STATED_RADIUS_BOUNDS[0]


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
