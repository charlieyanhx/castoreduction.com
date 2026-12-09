"""A count that was not made, or that left a place out, says so; and the survey keeps a
region's bounds, so that both counts are made over the same ones (2026-12-09).

Left open when customers and sellers were put on one list of areas: a name the map did not
find was dropped from a count without a sentence; a region's bounds were looked up by each
count for itself; and a count of customers that could not be made said nothing, where the
count of sellers said why. Every business here is made up.
"""
from __future__ import annotations

import json
from unittest.mock import patch

import intake
from packs.market_research_next import reach
from packs.market_research_next.analysis import competitor_count as cc, service_area, trade_area
from test_treadle_same_area import BOX, KEY, ROUND, SHOP, Census, EmptyMap, region, venture
from test_treadle_survey_reach import Model, _session

SHIRE = [52.3, -3.2, 53.0, -2.2]


def ways(*raw):
    return reach.accepted({"ways": [{"source": "ticked", **w} for w in raw]}).places()


# ------------------------------------------------- the survey keeps a region's bounds
def test_the_survey_keeps_a_regions_bounds_and_the_run_does_not_look_them_up_again():
    session = _session()
    intake.read_reach(session, model=Model())
    intake.set_reach(session, [{"moves": "business", "where": "region", "names": ["Shropshire"]}])
    intake.place_reach(session, find=lambda place, **kw: {"name": place, "lat": 52.65, "lng": -2.7, "box": tuple(SHIRE)})
    record = intake.intake_record(session)["reach"]
    assert record["spots"] == {"Shropshire": [52.65, -2.7]} and record["boxes"] == {"Shropshire": SHIRE}
    found = reach.accepted(record)
    assert found.boxes == {"Shropshire": tuple(SHIRE)} and found.as_dict()["boxes"] == {"Shropshire": SHIRE}

    class NoMap:
        def request(self, *a, **kw):
            raise AssertionError("the run asked the map for bounds the survey had kept")

    spots, boxes = service_area.on_the_map(found, found.places(), KEY, NoMap())
    assert boxes == {"Shropshire": tuple(SHIRE)}
    assert service_area.areas(found.places(), spots, boxes)[0]["box"] == tuple(SHIRE)


def test_bounds_that_are_not_a_rectangle_on_the_globe_are_not_kept():
    raw = {"ways": [{"moves": "business", "where": "region", "names": ["Shropshire"], "source": "ticked"}],
           "boxes": {"Shropshire": SHIRE, "Upside": [53.0, -3.2, 52.3, -2.2], "Short": [52.3, -3.2, 53.0],
                     "Words": ["a", "b", "c", "d"], "Off": [52.3, -3.2, 97.0, -2.2]}}
    assert reach.accepted(raw).boxes == {"Shropshire": tuple(SHIRE)}


def test_a_region_the_survey_found_without_bounds_is_still_asked_for_at_the_run(monkeypatch):
    asked = []
    monkeypatch.setattr(service_area, "find", lambda name, **kw: asked.append(name) or {
        "lat": 52.65, "lng": -2.7, "box": tuple(SHIRE)})
    found = reach.accepted({"ways": [{"moves": "business", "where": "region", "names": ["Shropshire"], "source": "ticked"}],
                            "country": "GB", "spots": {"Shropshire": [52.65, -2.7]}})
    assert service_area.on_the_map(found, found.places(), KEY)[1] == {"Shropshire": tuple(SHIRE)} and asked == ["Shropshire"]


# ------------------------------------------------------------- what a count left out
def test_what_was_left_out_is_told_apart_not_found_no_distance_and_past_the_limit():
    spots = {f"Town {n}": (40.0 + n, -75.0) for n in range(1, 9)}
    many = ways(*({"moves": "customer", "where": "point", "names": [f"Town {n}"], "km": 2} for n in range(1, 9)),
                {"moves": "customer", "where": "point", "names": ["Nowhere Green"], "km": 2},
                {"moves": "business", "where": "point", "names": ["Marlow Cross"]})
    held = service_area.covered(many, {**spots, "Marlow Cross": (40.3, -75.2)})
    assert [a["names"] for a in held["areas"]] == [[f"Town {n}"] for n in range(1, 7)]
    assert held["unfound"] == ["Nowhere Green"] and held["beyond"] == ["Town 7", "Town 8"]
    assert held["unasked"] == ["Marlow Cross"]
    assert service_area.left_out_said(held, "this count") == [
        "Nowhere Green could not be placed on the map and is not in this count.",
        "The survey does not say how far customers are from Marlow Cross, so it is not in this count.",
        "This count covers 6 areas at most: Town 7 and Town 8 are not in it."]
    whole = service_area.covered(ways(SHOP), {"Halden": (40.0, -75.0)})
    assert service_area.left_out_said(whole, "this count") == []


def test_a_place_the_map_does_not_find_is_named_as_left_out_of_both_counts(monkeypatch):
    monkeypatch.setattr(service_area, "find", lambda name, **kw: None)
    business = venture({"moves": "business", "where": "point", "names": ["Halden", "Nowhere Green"], "km": 5},
                       spots={"Halden": [40.0, -75.0]})
    counted = trade_area.count(business, registry=Census(), env=KEY)
    homes = counted["figures"][0]
    assert homes["geography"] == "within 5 km of Halden"
    assert counted["notes"] == ["Nowhere Green could not be placed on the map and is not in the count of "
                                "households within 5 km of Halden."]
    section = cc.produce(business, session=EmptyMap(), env=KEY)
    assert section["data"]["left_out"] == ["Nowhere Green"]
    told = "Nowhere Green could not be placed on the map and is not in this count."
    assert told in section["narrative"] and told in section["uncertainties"]
    # Both left the same place out, so they still cover the same ground.
    assert service_area.same(homes["areas"], section["data"]["areas"])


def test_a_way_with_no_distance_beside_one_that_has_it_is_said_to_be_left_out():
    both = venture({k: v for k, v in SHOP.items() if k != "km"}, ROUND)
    counted = trade_area.count(both, registry=Census(), env=KEY)
    assert counted["figures"][0]["geography"] == "within 10 km of Marlow Cross"
    assert counted["notes"] == ["The survey does not say how far customers are from Halden, so it is not in the "
                                "count of households within 10 km of Marlow Cross."]
    section = cc.produce(both, session=EmptyMap(), env=KEY)
    assert section["data"]["left_out"] == ["Halden"]
    assert "how far customers are from Halden, so it is not in this count" in section["narrative"]


def test_a_count_that_covers_every_place_says_nothing_more():
    counted = trade_area.count(venture(SHOP, ROUND), registry=Census(), env=KEY)
    assert len(counted["figures"]) >= 1 and counted["notes"] == []
    section = cc.produce(venture(SHOP, ROUND), session=EmptyMap(), env=KEY)
    assert section["data"]["left_out"] == [] and "not in this count" not in section["narrative"]


# ------------------------------------------- a count of customers not made says why
def test_with_no_distance_the_count_of_customers_says_so_as_the_count_of_sellers_does():
    # A report started without the survey (a replay, a test rig) has no distance to use.
    unasked = venture({k: v for k, v in SHOP.items() if k != "km"})
    assert trade_area.count(unasked, registry=Census(), env=KEY) == {"figures": [], "notes": [
        "The survey does not say how far customers are from Halden, so no count of customers nearby was made."]}
    assert trade_area.figures(unasked, registry=Census(), env=KEY) == []


def test_a_place_not_on_the_map_a_reach_too_wide_and_a_census_with_no_answer_each_say_so(monkeypatch):
    monkeypatch.setattr(service_area, "find", lambda name, **kw: None)
    lost = trade_area.count(venture(SHOP, spots={}), registry=Census(), env=KEY)
    assert lost == {"figures": [], "notes": [
        "Halden could not be placed on the map, so no count of customers nearby was made."]}
    across = {"moves": "business", "where": "region", "names": ["Halden County"]}
    region(monkeypatch, [f"42{n:03d}000100" for n in range(1, trade_area.CALL_BUDGET)])
    wide = trade_area.count(venture(across, spots={}), registry=Census(), env=KEY)
    assert wide == {"figures": [], "notes": [
        "No count of customers across Halden County was made: the area is too wide to be counted as a local market."]}
    region(monkeypatch, None)
    silent = trade_area.count(venture(across, spots={}), registry=Census(), env=KEY)
    assert silent == {"figures": [], "notes": [
        "No count of customers across Halden County was made: the census did not answer for all of it."]}
    region(monkeypatch, ["42001000100"])
    firms = trade_area.count(venture({**across, "buyers": "business"}, spots={}), registry=Census(), env=KEY)
    assert firms == {"figures": [], "notes": [
        "No count of customers across Halden County was made: counts of businesses are published by district "
        "and county, not for a region."]}


def test_a_business_with_no_place_and_one_in_a_country_with_no_area_data_get_no_note():
    online = venture({"moves": "information", "where": "country", "names": ["United States"]}, spots={})
    assert trade_area.count(online, registry=Census(), env=KEY) == {"figures": [], "notes": []}
    abroad = venture(SHOP, country="DE")               # coverage.py says what is not held for the country
    assert trade_area.count(abroad, registry=Census(), env=KEY) == {"figures": [], "notes": []}


def test_no_note_addresses_the_reader_or_uses_a_dash():
    held = {"areas": [], "unlooked": ["F"], "unfound": ["A", "B"], "unasked": ["C", "D"], "beyond": ["E"]}
    for line in service_area.left_out_said(held, "the count of households within 5 km of A"):
        assert "—" not in line and " you" not in line.lower() and "_" not in line
    for line in service_area.none_made_said(held, "customers nearby"):
        assert "—" not in line and " you" not in line.lower() and "_" not in line
    assert service_area.left_out_said(held, "this count")[:3] == [
        "F could not be looked up on the map and is not in this count.",
        "A and B could not be placed on the map and are not in this count.",
        "The survey does not say how far customers are from C and D, so they are not in this count."]


# --------------------------------------------- the notes reach the market size section
def test_the_notes_are_shown_with_the_market_size_and_the_figures_still_reach_the_sizing():
    from packs.market_research_next.research import LocalResearchBackend
    from test_treadle_research_backend import context, observed_result, valid_section
    area = [{"name": "Households within 5 km of Halden", "kind": "customer_count", "value": 15062,
             "unit": "households", "trade_area": True, "over": "reach", "source_url": "https://data.census.gov/"}]
    note = "Nowhere Green could not be placed on the map and is not in the count of households within 5 km of Halden."
    calls = []

    def model(system, user, **kwargs):
        calls.append(json.loads(user))
        return {**valid_section(), "metrics": {"figures": []}}

    with patch("packs.market_research_next.research.run_agent", return_value=observed_result()):
        output = LocalResearchBackend(model, market_facts=lambda ctx: {"figures": area, "notes": [note]})(
            "market_size", context("market_size"))
    assert output["metrics"]["figures"] == area and note in output["uncertainties"]
    assert calls[0]["trade_area_figures"] == area
    # With no count at all the reason is still shown.
    why = "The survey does not say how far customers are from Halden, so no count of customers nearby was made."
    with patch("packs.market_research_next.research.run_agent", return_value=observed_result()):
        output = LocalResearchBackend(model, market_facts=lambda ctx: {"figures": [], "notes": [why]})(
            "market_size", context("market_size"))
    assert why in output["uncertainties"]


def test_the_engine_is_wired_to_the_count_that_gives_its_notes():
    import inspect
    import packs.market_research_next as pack
    assert "market_facts=trade_area.count" in inspect.getsource(pack)


# ------------------------------------------------- found by an independent review, 2026-12-09
class Asked:
    """Stands in for the map lookup and keeps how each place was asked for."""

    def __init__(self):
        self.calls = []

    def __call__(self, place, *, within=None, country=None, area=False):
        self.calls.append((place, country, area))
        return {"name": place, "lat": 52.65, "lng": -2.7, "box": tuple(SHIRE)}


def _placed(ways_ticked, finder, country=None):
    session = _session()
    intake.read_reach(session, model=Model())
    intake.set_reach(session, ways_ticked)
    if country:
        intake.set_reach_money(session, country=country)
    intake.place_reach(session, find=finder)
    return session


def test_a_region_is_asked_for_as_an_area_whoever_travels_as_a_run_asks_for_it():
    # Customers who come from across a region: the survey asked for the name as it would a
    # venue, and its small rectangle would have been kept as the region's bounds.
    finder = Asked()
    session = _placed([{"moves": "customer", "where": "region", "names": ["Shropshire"]}], finder)
    assert finder.calls == [("Shropshire", "GB", True)]
    assert intake.intake_record(session)["reach"]["boxes"] == {"Shropshire": SHIRE}


def test_bounds_are_kept_only_from_a_regions_own_lookup():
    finder = Asked()
    shop = {"moves": "customer", "where": "point", "names": ["Shropshire"], "km": 5}
    session = _placed([shop], finder)
    assert finder.calls == [("Shropshire", "GB", False)]                 # a place, which may be a venue
    assert "boxes" not in intake.intake_record(session)["reach"]         # its rectangle is not a region's
    # Ticked again as a region: a different question, asked afresh, and its answer is what is kept.
    intake.set_reach(session, [{**shop, "where": "region", "km": None}])
    intake.place_reach(session, find=finder)
    assert finder.calls[-1] == ("Shropshire", "GB", True) and len(finder.calls) == 2
    assert intake.intake_record(session)["reach"]["boxes"] == {"Shropshire": SHIRE}


def test_a_changed_country_asks_for_every_place_again_and_nothing_found_for_the_old_one_is_used():
    finder = Asked()
    session = _placed([{"moves": "business", "where": "region", "names": ["Shropshire"]}], finder)
    assert finder.calls == [("Shropshire", "GB", True)]
    intake.set_reach_money(session, country="IE")
    # Before the map is asked again, what was found for the other country is not the record's.
    record = intake.intake_record(session)["reach"]
    assert "spots" not in record and "boxes" not in record
    assert not intake.reach_payload(session)["places"]
    intake.place_reach(session, find=finder)
    assert finder.calls[-1] == ("Shropshire", "IE", True)
    assert intake.intake_record(session)["reach"]["boxes"] == {"Shropshire": SHIRE}
    intake.place_reach(session, find=finder)
    assert len(finder.calls) == 2                                        # and once only


def test_places_kept_before_the_country_was_noted_are_still_used():
    finder = Asked()
    session = _placed([{"moves": "customer", "where": "point", "names": ["Ludlow"], "km": 5}], finder)
    del session["reach_places_country"]                                  # as a survey in progress has it
    assert intake.intake_record(session)["reach"]["spots"] == {"Ludlow": [52.65, -2.7]}
    intake.place_reach(session, find=finder)
    assert len(finder.calls) == 1


def test_a_box_that_is_not_four_numbers_is_not_kept_and_stops_nothing():
    session = _placed([{"moves": "business", "where": "region", "names": ["Shropshire"]}],
                      lambda place, **kw: {"name": place, "lat": 52.65, "lng": -2.7, "box": ("a", None, 3, 4)})
    record = intake.intake_record(session)["reach"]
    assert record["spots"] == {"Shropshire": [52.65, -2.7]} and "boxes" not in record


def test_a_name_is_said_once_by_its_first_reason():
    spots = {f"Town {n}": (40.0 + n, -75.0) for n in range(1, 8)}
    many = ways(*({"moves": "customer", "where": "point", "names": [f"Town {n}"], "km": 2} for n in range(1, 8)),
                {"moves": "customer", "where": "point", "names": ["Nowhere Green"], "km": 2},
                {"moves": "business", "where": "point", "names": ["Nowhere Green", "Town 7", "Town 1"]})
    held = service_area.covered(many, spots)
    assert held["unfound"] == ["Nowhere Green"] and held["beyond"] == ["Town 7"] and held["unasked"] == []
    assert service_area.left_out(held) == ["Nowhere Green", "Town 7"]
    assert len(service_area.left_out_said(held, "this count")) == 2


def test_a_place_the_map_was_never_asked_about_is_not_said_to_be_missing_from_it(monkeypatch):
    def down(name, **kw):
        raise service_area.base.AnalysisError("no map key is configured")

    monkeypatch.setattr(service_area, "find", down)
    business = venture(SHOP, {"moves": "business", "where": "point", "names": ["Marlow Cross"], "km": 10},
                       spots={"Halden": [40.0, -75.0]})
    counted = trade_area.count(business, registry=Census(), env=KEY)
    assert counted["notes"] == ["Marlow Cross could not be looked up on the map and is not in the count of "
                                "households within 2 km of Halden."]
    # With nothing to hold the map's answer to, the name is not asked for either.
    nowhere = reach.accepted({"ways": [{"moves": "customer", "where": "point", "names": ["the old town"], "km": 2,
                                        "source": "ticked"}]})
    found = service_area.located(nowhere, nowhere.places(), KEY)
    assert found == {"spots": {}, "boxes": {}, "unlooked": ["the old town"]}
    assert service_area.on_the_map(nowhere, nowhere.places(), KEY) == ({}, {})
    alone = trade_area.count(venture(SHOP, spots={}), registry=Census(), env=KEY)
    assert alone == {"figures": [], "notes": [
        "Halden could not be looked up on the map, so no count of customers nearby was made."]}


def test_with_no_count_at_all_every_reason_is_named(monkeypatch):
    monkeypatch.setattr(service_area, "find", lambda name, **kw: None)
    business = venture({k: v for k, v in SHOP.items() if k != "km"},
                       {"moves": "business", "where": "point", "names": ["Nowhere Green"], "km": 10},
                       spots={"Halden": [40.0, -75.0]})
    assert trade_area.count(business, registry=Census(), env=KEY) == {"figures": [], "notes": [
        "The survey does not say how far customers are from Halden, so no count of customers nearby was made.",
        "Nowhere Green could not be placed on the map, so no count of customers nearby was made."]}


def test_a_region_too_wide_in_england_says_so_and_figures_is_the_same_list(monkeypatch):
    from packs.market_research_next.analysis import uk_area
    monkeypatch.setattr(service_area, "find", lambda name, **kw: {"lat": 52.65, "lng": -2.7, "box": tuple(SHIRE)})
    monkeypatch.setattr(uk_area, "country", lambda lat, lng: "England")
    monkeypatch.setattr(uk_area, "households", lambda codes: 250 * len(codes))
    across = venture({"moves": "business", "where": "region", "names": ["Shropshire"]}, spots={}, country="GB")
    monkeypatch.setattr(uk_area, "areas_in_box", lambda box, level="MSOA": [f"E{i:08d}" for i in range(3201)])
    assert trade_area.count(across, registry={}, env=KEY) == {"figures": [], "notes": [
        "No count of customers across Shropshire was made: the area is too wide to be counted as a local market."]}
    assert trade_area.figures(across, registry={}, env=KEY) == []
    monkeypatch.setattr(uk_area, "areas_in_box", lambda box, level="MSOA": None)
    assert trade_area.count(across, registry={}, env=KEY)["notes"] == [
        "No count of customers across Shropshire was made: the census did not answer for all of it."]
    monkeypatch.setattr(uk_area, "areas_in_box", lambda box, level="MSOA": ["E02000001", "E02000002"])
    whole = trade_area.count(across, registry={}, env=KEY)
    assert whole["notes"] == [] and whole["figures"] == trade_area.figures(across, registry={}, env=KEY)


def test_a_count_of_sellers_stored_before_this_has_no_such_keys_and_reads_as_it_did():
    stored = cc.produce(venture(SHOP, ROUND), session=EmptyMap(), env=KEY)["data"]
    old = {k: v for k, v in stored.items() if k not in ("left_out", "left_out_said")}
    cc.validate_data(old)
    assert cc._narrative(old) == cc._narrative(stored) and cc._uncertainties(old) == cc._uncertainties(stored)
