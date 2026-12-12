"""Customers and sellers are counted over the same areas, and a distance is asked for, never
supplied (the two things step 4 left for step 6, docs/treadle/SPECTRUM_PLAN_2026-12-08.md).

Until 2026-12-09 the count of customers drew its own circles: one for all the ways a
business sells together, round the middle of every place it named, while the sellers were
counted in each way's own area. A region was counted as a small circle round its middle
while its sellers were counted across the whole of it. A place with no stated distance got
a circle of 1.5 km, or 3 km each for several, that nobody had stated. Of 26 businesses'
records, 22 had a place: the two counts covered the same area for 12 of them, and 10 had a
place with no distance.

Every business, place and figure here is made up.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

import intake
from packs.market_research_next import reach
from packs.market_research_next.analysis import (competitor_count as cc, service_area, share,
                                                 sizing, trade_area, us_business)
from test_treadle_analysis_market import NOW, REACH_AREA, checked, context, fig, market, places
from treadle.core import Evidence

SHOP = {"moves": "customer", "where": "point", "names": ["Halden"], "km": 2}
ROUND = {"moves": "business", "where": "point", "names": ["Marlow Cross"], "km": 10}
SPOTS = {"Halden": [40.0, -75.0], "Marlow Cross": [40.3, -75.2]}
KEY = {"GOOGLE_MAPS_API_KEY": "k"}
BOX = (39.8, -75.6, 40.4, -74.9)


def venture(*ways, spots=SPOTS, country="US", facts=None):
    record = {"ways": [{"source": "ticked", **w} for w in ways], "country": country,
              "sells": "bike repairs", "spots": spots or {}}
    return {"prep": {"venture": {
        "attributes": {"product": {"value": "Bike repairs", "basis": "customer_stated"}},
        "customer_inputs": {"description": "Bike repairs.",
                            "intake": {"facts": facts or {}, "reach": record}}}}}


class Census(dict):
    """The census tools: a thousand households in each tract, two tracts round any point."""
    def __init__(self):
        super().__init__()
        self.circles, self.counties = [], []
        self["tracts_in_catchment"] = SimpleNamespace(fn=self._tracts)
        self["acs_income_distribution"] = SimpleNamespace(fn=self._homes)
        self["bls_cex_spend"] = SimpleNamespace(fn=lambda **a: Evidence(
            source="bls_cex_spend", category="geo", count=1, payload={}))

    def _tracts(self, **args):
        self.circles.append(args)
        at = f"{abs(round(args['lat'] * 10)):03d}"
        return Evidence(source="tracts", category="geo", count=1,
                        payload={"geoids": [f"42001{at}100", f"42001{at}200"]})

    def _homes(self, **args):
        self.counties.append((args["state_fips"], args["county_fips"]))
        return Evidence(source="acs", category="geo", count=1,
                        payload={"households": 1000 * len(args["geoids"])})


class EmptyMap:
    """A map that lists no business for any search."""
    def request(self, method, url, **kw):
        return SimpleNamespace(status_code=200, json=lambda: {"places": []})


# ----------------------------------------------------------------- no circle nobody stated
def test_a_place_with_no_distance_has_no_area():
    ways = reach.accepted({"ways": [{"moves": "customer", "where": "point", "names": ["Halden"],
                                     "source": "ticked"}]}).ways
    assert service_area.areas(ways, {"Halden": (40.0, -75.0)}) == []


@pytest.mark.parametrize("module, name", [(service_area, "PLACE_RADIUS_M"), (service_area, "SERVICE_RADIUS_M"),
                                          (trade_area, "RADIUS_M"), (trade_area, "_stated_radius_m")])
def test_the_circles_nobody_stated_and_the_limits_on_a_stated_one_are_gone(module, name):
    assert not hasattr(module, name)


def test_with_no_distance_nothing_is_counted_and_the_report_says_why():
    ctx = venture({"moves": "customer", "where": "point", "names": ["Halden"]})
    tools = Census()
    assert trade_area.figures(ctx, registry=tools) == [] and tools.circles == []
    section = cc.produce(ctx, session=EmptyMap(), env=KEY)
    assert section["data"]["available"] is False
    assert "how far" in section["narrative"] and "Halden" in section["narrative"]


@pytest.mark.parametrize("km", [0.3, 60])
def test_a_stated_distance_is_used_as_it_was_said_by_both_counts(km):
    # The count of customers dropped any distance under 500 m or over 50 km and drew its
    # own circle; the count of sellers used it as said.
    ctx = venture({**SHOP, "km": km})
    tools = Census()
    homes = trade_area.figures(ctx, registry=tools)[0]
    assert [c["radius_m"] for c in tools.circles] == [round(km * 1000)]
    sellers = cc.produce(ctx, session=EmptyMap(), env=KEY)["data"]
    assert service_area.same(homes["areas"], sellers["areas"])


# ----------------------------------------------------------------- one area for both counts
def test_customers_are_counted_in_each_ways_own_area():
    tools = Census()
    homes = trade_area.figures(venture(SHOP, ROUND), registry=tools)[0]
    # One 10 km circle round the middle of both places was drawn before.
    assert sorted((c["lat"], c["lng"], c["radius_m"]) for c in tools.circles) == [
        (40.0, -75.0, 2000), (40.3, -75.2, 10000)]
    assert homes["kind"] == "customer_count" and homes["value"] == 4000
    assert homes["trade_area"] is True and homes["over"] == "reach"
    assert homes["geography"] == "within 2 km of Halden and within 10 km of Marlow Cross"


def test_the_sellers_are_counted_over_the_same_areas():
    ctx = venture(SHOP, ROUND)
    homes = trade_area.figures(ctx, registry=Census())[0]
    sellers = cc.produce(ctx, session=EmptyMap(), env=KEY)["data"]
    assert sellers["available"] and len(sellers["areas"]) == 2
    assert service_area.same(homes["areas"], sellers["areas"])
    assert sellers["where"] == homes["geography"]


def test_a_distance_is_said_in_the_unit_the_founder_gave_it_in():
    ways = reach.accepted({"ways": [{**ROUND, "km": 8.04672, "unit": "mi", "source": "ticked"}]}).ways
    areas = service_area.areas(ways, {"Marlow Cross": (40.3, -75.2)})
    assert service_area.said(areas) == "within 5 miles of Marlow Cross"


def test_two_lists_of_areas_are_the_same_only_when_every_area_is():
    one = [{"names": ["Halden"], "lat": 40.0, "lng": -75.0, "radius_km": 2.0, "stated": True, "region": False}]
    assert service_area.same(one, [dict(one[0])])
    assert not service_area.same(one, [{**one[0], "radius_km": 3.0}])
    assert not service_area.same(one, one + [{**one[0], "lat": 40.3}])
    assert not service_area.same(one, []) and not service_area.same(None, one) and not service_area.same([], [])


# ----------------------------------------------------------------- a region is its own bounds
def region(monkeypatch, tracts):
    monkeypatch.setattr(service_area, "find", lambda name, **kw: {
        "name": name, "lat": 40.1, "lng": -75.25, "box": BOX, "country": "US"})
    asked = []
    monkeypatch.setattr(trade_area, "tracts_in_box",
                        lambda box, session=None: asked.append(tuple(box)) or tracts)
    return asked


ACROSS = {"moves": "business", "where": "region", "names": ["Halden County"]}


def test_a_region_is_counted_over_its_own_bounds_and_never_a_circle_round_its_middle(monkeypatch):
    asked = region(monkeypatch, ["42001000100", "42003000200"])
    tools = Census()
    homes = trade_area.figures(venture(ACROSS, spots={}), registry=tools, env=KEY)[0]
    assert asked == [BOX] and tools.circles == []
    assert sorted(tools.counties) == [("42", "001"), ("42", "003")] and homes["value"] == 2000
    assert homes["geography"] == "across Halden County" and homes["areas"][0]["region"] is True
    sellers = cc.produce(venture(ACROSS, spots={}), session=EmptyMap(), env=KEY)["data"]
    assert service_area.same(homes["areas"], sellers["areas"])


def test_a_region_that_cannot_be_counted_whole_is_not_counted(monkeypatch):
    # No answer for the bounds, and more counties than one count may ask about: a part
    # counted as the whole would understate the region without saying so.
    region(monkeypatch, None)
    assert trade_area.figures(venture(ACROSS, spots={}), registry=Census(), env=KEY) == []
    # One call for the region's tracts, one for each county, one for the spend.
    most = trade_area.CALL_BUDGET - 2
    region(monkeypatch, [f"42{n:03d}000100" for n in range(1, most + 2)])
    tools = Census()
    assert trade_area.figures(venture(ACROSS, spots={}), registry=tools, env=KEY) == []
    assert tools.counties == []
    region(monkeypatch, [f"42{n:03d}000100" for n in range(1, most + 1)])
    tools = Census()
    assert trade_area.figures(venture(ACROSS, spots={}), registry=tools, env=KEY)[0]["value"] == 1000 * most
    assert len(tools.counties) == most


# ----------------------------------------------------------------- firms are by district
def test_firms_are_counted_by_district_and_the_figure_says_so(monkeypatch):
    monkeypatch.setattr(us_business, "county", lambda lat, lng, **kw: ("42", "001", "Halden County"))
    monkeypatch.setattr(us_business, "establishments", lambda counties, bands=(), **kw: 5200)
    sites = trade_area.figures(venture({**ROUND, "buyers": "business"}), registry=Census())[0]
    assert sites["value"] == 5200 and sites["over"] == "districts" and "areas" not in sites
    assert sites["geography"] == "Halden County"


def test_the_firms_of_a_region_are_not_those_of_the_district_at_its_middle(monkeypatch):
    region(monkeypatch, ["42001000100"])
    monkeypatch.setattr(us_business, "county", lambda lat, lng, **kw: ("42", "001", "Halden County"))
    monkeypatch.setattr(us_business, "establishments", lambda counties, bands=(), **kw: 5200)
    assert trade_area.figures(venture({**ACROSS, "buyers": "business"}, spots={}),
                              registry=Census(), env=KEY) == []


# ----------------------------------------------------------------- what the share does with it
GOAL = {"business_model": "Subscription: $20 per month.",
        "success_target": "300 paying customers in the first year"}


#: What the survey's reader types for GOAL, quoting the founder's words verbatim: the goal
#: and the price are read only from these records (one reader per figure, 2026-12-11).
GOAL_READ = [{"kind": "price", "amount": 20, "currency": "USD", "period": "month", "said": "$20 per month",
              "field": "business_model"},
             {"kind": "goal_count", "amount": 300, "of": "customer", "said": "300 paying customers",
              "field": "success_target"}]


def size(*figures, **upstream):
    ctx = context({}, GOAL, place="Marlow Cross", market_size=market(*figures), quantities=GOAL_READ, **upstream)
    return checked(sizing, sizing.produce(ctx, now=NOW))


def said(section):
    return " ".join(share.lines(section["data"]["share"], section["data"]["currency"]))


def homes(**more):
    return fig("customer_count", 9_400, "https://census.example/h", unit="households",
               name="Households within 3 km of Marlow Cross", geography="within 3 km of Marlow Cross",
               trade_area=True, **more)


def test_the_two_counts_are_divided_only_when_they_cover_the_same_areas():
    same = size(homes(), competitor_count=places(4))
    assert same["data"]["share"]["per_seller"] == 1_880
    assert "counted on the map there" in said(same)
    wider = [{**REACH_AREA[0], "radius_km": 8.0}]
    apart = size(homes(), competitor_count=places(4, areas=wider, where="within 8 km of Marlow Cross"))
    block = apart["data"]["share"]
    assert block["per_seller"] is None and block["goal"]["against_even"] is None
    text = said(apart)
    assert "for each seller" not in text
    assert "4 other sellers of the same kind of thing were counted on the map within 8 km of Marlow Cross" in text


def test_a_count_that_does_not_say_what_it_covers_is_not_divided():
    # A figure stored before the areas were kept with it, or a count that lost them.
    bare = homes(over=None, areas=None)
    assert size(bare, competitor_count=places(4))["data"]["share"]["per_seller"] is None
    assert size(homes(), competitor_count={"data": {"available": True, "count": 4}})["data"]["share"][
        "per_seller"] is None


def test_a_count_by_district_is_set_against_the_goal_and_never_divided_among_sellers():
    sites = fig("customer_count", 5_200, "https://census.example/b", unit="businesses",
                name="Business sites in Halden County", geography="Halden County",
                trade_area=True, over="districts", areas=None)
    section = size(sites, competitor_count=places(4))
    block = section["data"]["share"]
    assert block["per_seller"] is None and block["customers"]["fits"] is True
    assert block["goal"]["of_customers"] == pytest.approx(300 / 5_200)
    text = said(section)
    assert "5,200 businesses were counted (Halden County)." in text and "within reach (" not in text


# ----------------------------------------------------------------- the distance is asked for
def test_the_record_says_which_places_have_no_distance():
    found = reach.accepted({"ways": [
        {"moves": "customer", "where": "point", "names": ["Halden"], "source": "ticked"},
        {**ROUND, "source": "ticked"},
        {"moves": "goods", "where": "region", "names": ["Halden County"], "source": "ticked"},
        {"moves": "information", "where": "country", "names": ["the whole country"], "source": "ticked"},
        {"moves": "goods", "where": "point", "names": ["Ashby"], "when": "planned", "source": "ticked"}]})
    assert [w.names for w in reach.unmeasured(found)] == [("Halden",)]


@pytest.fixture
def survey(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBS_DB_PATH", str(tmp_path / "survey.sqlite"))
    session = {"survey_version": intake.SURVEY_VERSION, "extracted": {},
               "original_description": "Bike repairs at a small workshop."}
    intake.apply_form_answers(session, {"business_model": "$40 a repair.", "delivery_mode": "At the workshop.",
                                        "geography": "Workshop in Halden."})
    return session


def asked_how_far(session):
    return [q for q in (intake.reach_payload(session) or {}).get("questions") or []
            if q["key"] == reach.ASKED]


def test_a_place_with_no_distance_is_asked_about_before_a_report_starts(survey):
    intake.set_reach(survey, [{"moves": "customer", "where": "point", "names": ["Halden"], "within": "Kent"}])
    question = asked_how_far(survey)
    assert len(question) == 1 and "how far" in question[0]["ask"].lower() and "Halden" in question[0]["ask"]
    intake.set_reach(survey, [{"moves": "customer", "where": "point", "names": ["Halden"], "within": "Kent",
                               "km": 3.2, "unit": "mi"}])
    assert asked_how_far(survey) == []


def test_the_question_is_put_in_the_words_of_what_moves(survey):
    intake.set_reach(survey, [{"moves": "business", "where": "point", "names": ["Halden"], "within": "Kent"}])
    assert "do you travel" in asked_how_far(survey)[0]["ask"]
    intake.set_reach(survey, [{"moves": "goods", "where": "point", "names": ["Halden"], "within": "Kent"}])
    assert "do you deliver" in asked_how_far(survey)[0]["ask"]


def test_a_region_a_country_and_a_way_for_later_are_not_asked_how_far(survey):
    intake.set_reach(survey, [
        {"moves": "goods", "where": "region", "names": ["Kent"]},
        {"moves": "information", "where": "country", "names": ["the whole country"]},
        {"moves": "customer", "where": "point", "names": ["Halden"], "within": "Kent", "km": 3},
        {"moves": "goods", "where": "point", "names": ["Ashby"], "within": "Kent", "when": "planned"}])
    assert asked_how_far(survey) == []


def test_only_code_says_a_count_is_its_own_or_what_it_covers():
    from packs.market_research_next import research
    code = [fig("customer_count", 9_400, "https://census.example/h", unit="households", trade_area=True)]
    copied = {"kind": "customer_count", "value": 1_800_000, "unit": "households", "name": "Households in the country",
              "trade_area": True, "over": "reach", "areas": REACH_AREA}
    kept = research._with_area(code, [copied])
    assert kept[0]["over"] == "reach" and kept[0]["areas"] == REACH_AREA
    assert not {"trade_area", "over", "areas"} & set(kept[1]) and kept[1]["value"] == 1_800_000


def test_a_region_too_wide_for_the_calls_one_count_may_make_is_not_counted_in_england_either(monkeypatch):
    from packs.market_research_next.analysis import uk_area
    asked = []
    wide = (52.1, -2.6, 52.9, -1.2)
    monkeypatch.setattr(service_area, "find", lambda name, **kw: {"lat": 52.5, "lng": -1.9, "box": wide})
    monkeypatch.setattr(uk_area, "country", lambda lat, lng: "England")
    monkeypatch.setattr(uk_area, "households", lambda codes: asked.append(len(codes)) or 250 * len(codes))
    region = venture({"moves": "business", "where": "region", "names": ["Halden County"]}, country="GB")
    # One call for the country, one for each page of a thousand areas, one for each batch
    # of four hundred: 2,800 areas take eleven calls and 3,201 fourteen.
    assert (uk_area.PAGE, uk_area.BATCH, trade_area.CALL_BUDGET) == (1000, 400, 12)
    for held, counted in ((2800, True), (3201, False)):
        monkeypatch.setattr(uk_area, "areas_in_box", lambda box, level="MSOA", n=held: [f"E{i:08d}" for i in range(n)])
        found = trade_area.figures(region, registry={}, env=KEY, session=EmptyMap())
        assert bool(found) is counted
    assert asked == [2800]                                            # the wider one was never asked for


def test_asking_the_census_for_a_regions_tracts_is_charged_to_the_task_once(monkeypatch):
    # It was charged twice, once here and once by the call itself, so a business with
    # five regions went past what one task may ask and its report stopped (review, 2026-12-09).
    import treadle.execution_limits as limits
    charged = []
    monkeypatch.setattr(limits, "charge_tool_call", lambda: charged.append(1))

    class Tiger:
        def __init__(self, payload):
            self.payload = payload

        def request(self, method, url, **kw):
            return SimpleNamespace(status_code=200, json=lambda: self.payload, text="")

    whole = Tiger({"features": [
        {"attributes": {"GEOID": "16001000100", "AREALAND": "5200000"}},
        {"attributes": {"GEOID": "16001000200", "AREALAND": 0}},              # water: no household
        {"attributes": {"GEOID": "16001000100", "AREALAND": 5200000}}]})
    assert trade_area.tracts_in_box(BOX, session=whole) == ["16001000100"] and charged == [1]
    part = Tiger({"features": [], "exceededTransferLimit": True})
    assert trade_area.tracts_in_box(BOX, session=part) is None                # part of an answer is no answer


def test_a_circle_that_would_not_hold_its_own_places_is_drawn_round_each_of_them():
    # One distance for two towns an hour apart was a circle over the ground between them,
    # holding neither: customers and sellers were both counted there (review, 2026-12-09).
    near = {"Halden": (40.0, -75.0), "Marlow Cross": (40.02, -75.01)}
    far = {"Halden": (40.0, -75.0), "Marlow Cross": (40.7, -75.0)}             # about 78 km apart
    both = reach.accepted({"ways": [{"moves": "business", "where": "point", "names": ["Halden", "Marlow Cross"],
                                     "km": 8, "source": "ticked"}]}).places()
    one = service_area.areas(both, near)
    assert [a["names"] for a in one] == [["Halden", "Marlow Cross"]] and one[0]["radius_m"] == 8000
    each = service_area.areas(both, far)
    assert [(a["names"], a["lat"], a["radius_m"]) for a in each] == [(["Halden"], 40.0, 8000), (["Marlow Cross"], 40.7, 8000)]
    assert service_area.said(each) == "within 8 km of Halden and within 8 km of Marlow Cross"
    assert service_area.said([]) == ""


def test_an_area_keeps_the_ground_it_covers_and_two_counts_still_match_by_where_they_are():
    circle = service_area.shown([{"names": ["Halden"], "lat": 40.0, "lng": -75.0, "radius_m": 2000, "stated": True}])[0]
    assert circle["km2"] == pytest.approx(12.57, abs=0.01)
    across = service_area.shown([{"names": ["Halden County"], "lat": 40.1, "lng": -75.25, "radius_m": None,
                                  "stated": True, "box": BOX}])[0]
    assert 3500 < across["km2"] < 4500                                        # 0.6 by 0.7 of a degree at 40 north
    assert service_area.same([circle], [{k: v for k, v in circle.items() if k != "km2"}])


def test_the_cover_reads_a_place_by_how_thickly_it_is_settled_whatever_distance_was_counted():
    # City, town or rural was read off the count as if it were always within 1.5 km: a
    # round of 24 km was always a city, and a region never matched at all (review, 2026-12-09).
    from packs.market_research_next.print.adapter import _place

    def result(homes, km=None, name=None):
        areas = service_area.shown([{"names": ["Halden"], "lat": 40.0, "lng": -75.0, "radius_m": km * 1000,
                                     "stated": True}]) if km else None
        figure = {"name": name or f"Households within {km} km of Halden", "value": homes,
                  **({"over": "reach", "areas": areas} if km else {})}
        return {"competitor_count": {"data": {"available": True, "location": "Halden"}},
                "market_size": {"metrics": {"figures": [figure]}}}

    assert _place(result(27_995, km=1.5))["kind"] == "city"
    assert _place(result(27_995, km=24))["kind"] == "rural"                   # 15 households to the square km
    assert _place(result(400_000, km=8))["kind"] == "town"                    # the same ground as 14,000 within 1.5 km
    assert _place(result(900, km=0.4))["kind"] == "town"                      # few, and close together
    # A count stored before the change has no areas and is read as it was.
    assert _place(result(10_548, name="Households within 1.5 km"))["kind"] == "town"
    across = result(90_000, name="Households across Halden County")
    across["market_size"]["metrics"]["figures"][0].update(over="reach", areas=service_area.shown(
        [{"names": ["Halden County"], "lat": 40.1, "lng": -75.25, "radius_m": None, "stated": True, "box": BOX}]))
    assert _place(across)["kind"] == "rural"


def test_a_writers_figure_never_keeps_codes_marks_even_when_code_counted_nothing():
    from packs.market_research_next import research
    copied = {"kind": "customer_count", "value": 1_800_000, "unit": "households", "trade_area": True,
              "over": "reach", "areas": REACH_AREA}
    assert not {"trade_area", "over", "areas"} & set(research._with_area([], [copied])[0])
