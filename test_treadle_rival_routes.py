"""Rivals are looked for where each way's customers are (spectrum plan, step 4).

Measured 2026-12-08 on 26 businesses. A map search was one sentence, "<trade> in <place>
and <place>", sent with no position: its centre was the middle of the first five places
the map happened to rank, 23 km from one business, and a region was cut to a 1.6 km circle
that threw away 27 of 31 places. Twelve businesses sold by a way where nobody travels, and
none of them got a search, a word to the researcher or a check: an online business whose
landscape listed only shops down the road went through in silence.

One rule: a rival of a way is a seller that way's customers could buy from instead. Where
somebody travels it is looked for on the map, in the area round the business's own places
and as far again beyond it. Where nobody travels it is looked for on the web, in the
business's country. And every way the business sells by is checked for a rival.
"""
from __future__ import annotations

import math

from packs.market_research_next import reach
from packs.market_research_next.analysis import channels, competitor_count as cc, service_area

KEY_ENV = {"GOOGLE_MAPS_API_KEY": "test-key"}
#: A made-up town, and how far a degree goes there.
TOWN = (53.0, -2.0)
KM_LAT = 1 / 111.195
KM_LNG = 1 / (111.195 * math.cos(math.radians(TOWN[0])))


def at(north_km: float, east_km: float = 0.0, origin=TOWN) -> tuple[float, float]:
    return (origin[0] + north_km * KM_LAT, origin[1] + east_km * KM_LNG)


def way(moves="customer", where="point", names=("Marlow Cross",), **more):
    return {"moves": moves, "where": where, "names": list(names), "source": "ticked", **more}


def ctx(*ways, sells="bicycle repair", spots=None, country="GB", named=""):
    record = {"ways": list(ways), "sells": sells, "country": country,
              **({"spots": {n: list(p) for n, p in spots.items()}} if spots else {})}
    attrs = {"named_competitors": {"value": named, "basis": "stated"}} if named else {}
    return {"prep": {"venture": {"attributes": attrs, "customer_inputs": {"intake": {"reach": record}}}}}


def shop(name, north_km, east_km=0.0, origin=TOWN, kind="bicycle_store", **more):
    lat, lng = at(north_km, east_km, origin)
    return {"id": name, "displayName": {"text": name}, "formattedAddress": f"{name} Street",
            "primaryType": kind, "location": {"latitude": lat, "longitude": lng}, **more}


class Resp:
    status_code = 200

    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


class Map:
    """A stand-in for the map. A search gives the places inside the rectangle it is held
    to, a page at a time; a lookup of a place gives where that place is."""

    def __init__(self, places=(), known=None, boxes=None, page=20):
        self.places, self.known, self.boxes, self.page = list(places), known or {}, boxes or {}, page
        self.searches, self.lookups, self.bodies = [], [], []

    def request(self, method, url, headers=None, params=None, json=None, timeout=None, **more):
        self.bodies.append(json)
        mask = headers["X-Goog-FieldMask"]
        if mask == service_area.FIND_MASK:
            self.lookups.append(json["textQuery"])
            name = json["textQuery"].split(",")[0]
            if name not in self.known:
                return Resp({"places": []})
            lat, lng = self.known[name]
            found = {"location": {"latitude": lat, "longitude": lng}, "types": ["locality"],
                     "displayName": {"text": name}, "formattedAddress": name}
            if name in self.boxes:
                s, w, n, e = self.boxes[name]
                found["viewport"] = {"low": {"latitude": s, "longitude": w},
                                     "high": {"latitude": n, "longitude": e}}
            return Resp({"places": [found]})
        self.searches.append(json)
        held = (json.get("locationRestriction") or {}).get("rectangle")
        inside = [p for p in self.places if not held or (
            held["low"]["latitude"] <= p["location"]["latitude"] <= held["high"]["latitude"]
            and held["low"]["longitude"] <= p["location"]["longitude"] <= held["high"]["longitude"])]
        if "locationRestriction" not in json:      # a rival looked up by its name
            inside = [p for p in self.places if json["textQuery"].lower() in p["displayName"]["text"].lower()]
        start = int(json.get("pageToken") or 0)
        rest = start + self.page < len(inside)
        return Resp({"places": inside[start:start + self.page],
                     **({"nextPageToken": str(start + self.page)} if rest else {})})


def count(context, the_map):
    section = cc.produce(context, session=the_map, env=KEY_ENV)
    cc.validate_data(section["data"])
    return section["data"]


SPOT = {"Marlow Cross": TOWN}


# --------------------------------------------------------------------------- the map search
def test_the_search_is_held_to_the_area_round_the_businesss_own_place():
    # Nothing was sent but a sentence, and the centre was wherever the first five results
    # lay. The trade is searched, inside a rectangle round the place the founder named.
    the_map = Map([shop("Near", 1), shop("Far", 30)])
    data = count(ctx(way(km=5), spots=SPOT), the_map)
    body = the_map.searches[0]
    assert body["textQuery"] == "bicycle repair"
    box = body["locationRestriction"]["rectangle"]
    assert box["low"]["latitude"] < TOWN[0] < box["high"]["latitude"]
    assert box["low"]["longitude"] < TOWN[1] < box["high"]["longitude"]
    assert body["regionCode"] == "GB"
    assert [c["name"] for c in data["competitors"]] == ["Near"]
    assert data["centre"] == {"lat": TOWN[0], "lng": TOWN[1]}
    assert the_map.lookups == []                    # the survey found the place: not asked again


def test_several_places_are_never_put_into_one_sentence():
    # The map's own advice: the names of several places in one query are not understood.
    spots = {"Marlow Cross": TOWN, "Easton": at(40)}
    the_map = Map([shop("By Marlow", 1), shop("By Easton", 41)])
    data = count(ctx(way(names=("Marlow Cross",), km=3), way(names=("Easton",), km=3), spots=spots), the_map)
    assert all(b["textQuery"] == "bicycle repair" for b in the_map.searches)
    assert {c["name"] for c in data["competitors"]} == {"By Marlow", "By Easton"}
    assert len(data["areas"]) == 2 and data["centre"] is None


def test_each_way_is_searched_over_its_own_places_and_its_own_distance():
    # One circle of the longest distance was drawn round the middle of every place named:
    # for a site in one town and rounds from another it covered neither.
    spots = {"Marlow Cross": TOWN, "Easton": at(40)}
    context = ctx(way(names=("Marlow Cross",), km=2), way("business", names=("Easton",), km=8), spots=spots)
    areas = {tuple(a["names"]): a for a in count(context, Map([shop("X", 1)]))["areas"]}
    assert areas[("Easton",)]["radius_km"] == 8 and areas[("Marlow Cross",)]["radius_km"] == 2
    # A way with no distance has no area: the other way is counted, and no circle is
    # supplied for the one the founder gave no distance for.
    context = ctx(way(names=("Marlow Cross",)), way("business", names=("Easton",), km=8), spots=spots)
    assert [a["names"] for a in count(context, Map([shop("X", 41)]))["areas"]] == [["Easton"]]


def test_a_rival_just_beyond_the_reach_is_kept_and_told_apart():
    # A seller a little outside the circle draws on the same customers. The search goes as
    # far again as the business reaches: two equal reaches overlap up to there.
    the_map = Map([shop("Inside", 3), shop("Overlapping", 8), shop("Too far", 12)])
    data = count(ctx(way(km=5), spots=SPOT), the_map)
    assert [c["name"] for c in data["competitors"]] == ["Inside"] and data["count"] == 1
    assert [c["name"] for c in data["beyond"]] == ["Overlapping"]
    assert round(data["beyond"][0]["km"]) == 8 and round(data["competitors"][0]["km"]) == 3
    assert "Too far" not in str(data)


def test_a_full_wider_search_does_not_hide_the_rivals_inside():
    # The map gives sixty places at most. Where the wider area holds more, the business's
    # own area is searched by itself, so the count inside is not crowded out.
    crowd = [shop(f"Out {i}", 8, i * 0.05) for i in range(70)]
    the_map = Map(crowd + [shop(f"In {i}", 2, i * 0.05) for i in range(3)])
    data = count(ctx(way(km=5), spots=SPOT), the_map)
    assert {c["name"] for c in data["competitors"]} == {"In 0", "In 1", "In 2"}
    assert data["count_is_floor"] is False and data["beyond_is_floor"] is True


def test_a_region_is_searched_across_the_maps_own_bounds_of_it():
    # "Devon and Cornwall" was searched, then cut to 1.6 km round wherever the first five
    # results were. A region has no distance: it is as wide as the map says it is.
    s, w = at(-60, -60)
    n, e = at(60, 60)
    the_map = Map([shop("North end", 50), shop("South end", -50), shop("Elsewhere", 90)],
                  known={"Westshire": TOWN}, boxes={"Westshire": (s, w, n, e)})
    data = count(ctx(way("business", "region", ("Westshire",))), the_map)
    assert {c["name"] for c in data["competitors"]} == {"North end", "South end"}
    assert data["areas"][0]["region"] is True and data["areas"][0]["radius_km"] is None
    assert data["beyond"] == [] and "across Westshire" in data["where"]


def test_two_regions_are_said_as_one_phrase_and_one_rival_is_a_business():
    one = Map([shop("Only", 5)], known={"Westshire": TOWN, "Eastshire": at(0, 300)},
              boxes={"Westshire": (*at(-60, -60), *at(60, 60)), "Eastshire": (*at(-60, 240), *at(60, 360))})
    section = cc.produce(ctx(way("business", "region", ("Westshire", "Eastshire"))), session=one, env=KEY_ENV)
    assert section["data"]["where"] == "across Westshire and Eastshire"
    assert "lists 1 open business of this kind across" in section["narrative"]
    assert any("rectangle the map draws" in a for a in section["assumptions"])


def test_a_place_the_survey_did_not_find_is_looked_up_by_itself():
    the_map = Map([shop("Near", 1)], known={"Marlow Cross": TOWN})
    data = count(ctx(way(km=5, within="Westshire")), the_map)
    assert the_map.lookups == ["Marlow Cross, Westshire"]
    assert data["available"] and data["count"] == 1


def test_a_place_the_map_does_not_know_gets_no_count_and_says_so():
    # The sentence was searched whatever it said, and something always came back.
    the_map = Map([shop("Near", 1)])
    section = cc.produce(ctx(way(km=5)), session=the_map, env=KEY_ENV)
    assert section["data"]["available"] is False and the_map.searches == []
    assert "could not be found on the map" in section["uncertainties"][0]


def test_a_named_rival_is_looked_up_by_its_name_alone_near_the_business():
    far = shop("Halden Cycles", 9, kind="bicycle_store")
    the_map = Map([shop("Near", 1), far])
    data = count(ctx(way(km=3), spots=SPOT, named="Halden Cycles"), the_map)
    lookup = next(b for b in the_map.searches if "locationRestriction" not in b)
    assert lookup["textQuery"] == "Halden Cycles"
    assert lookup["locationBias"]["circle"]["center"] == {"latitude": TOWN[0], "longitude": TOWN[1]}
    assert data["named_outside"] == [{"name": "Halden Cycles", "km": 9.0}]


def test_the_count_says_where_it_was_made_and_what_was_assumed():
    the_map = Map([shop("Inside", 3), shop("Overlapping", 8)])
    section = cc.produce(ctx(way(km=8.04672, unit="mi"), spots=SPOT), session=the_map, env=KEY_ENV)
    assert "within 5 miles of Marlow Cross" in section["narrative"]
    assert any("straight line" in a for a in section["assumptions"])
    # No distance, no count: the report says what was not said, and draws no circle.
    section = cc.produce(ctx(way(), spots=SPOT), session=the_map, env=KEY_ENV)
    assert section["data"]["available"] is False and section["data"]["areas"] == []
    assert "how far customers are from Marlow Cross" in section["narrative"]


def test_the_search_stays_inside_what_one_task_may_ask():
    # A task may make twenty outside calls. Six places not yet found, six areas and four
    # named rivals must still fit.
    names = tuple(f"Town {i}" for i in range(6))
    known = {n: at(i * 60) for i, n in enumerate(names)}
    crowd = [shop(f"S{i}-{j}", i * 60 + 1, j * 0.01) for i in range(6) for j in range(70)]
    the_map = Map(crowd, known=known)
    context = ctx(*(way(names=(n,), within="Westshire", km=3) for n in names), named="A1, B2, C3, D4")
    data = count(context, the_map)
    assert len(the_map.bodies) <= 18 and data["count_is_floor"] is True


# --------------------------------------------------------------------------- found in review
class Failing(Map):
    """A map that cannot be asked about the area round one point."""

    def __init__(self, *args, broken=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.broken = broken

    def request(self, method, url, headers=None, params=None, json=None, timeout=None, **more):
        held = (json.get("locationRestriction") or {}).get("rectangle")
        if held and held["low"]["latitude"] < self.broken[0] < held["high"]["latitude"]:
            class Down:
                status_code = 503
            return Down()
        return super().request(method, url, headers=headers, params=params, json=json, timeout=timeout)


def test_an_area_that_could_not_be_read_does_not_make_an_empty_one_a_failure():
    spots = {"Marlow Cross": TOWN, "Easton": at(40)}
    context = ctx(way(names=("Marlow Cross",), km=3), way(names=("Easton",), km=3), spots=spots)
    data = count(context, Failing([], broken=TOWN))
    assert data["available"] is True and data["count"] == 0 and data["count_is_floor"] is True
    # With nothing read anywhere there is no count to give.
    section = cc.produce(ctx(way(km=5), spots=SPOT), session=Failing([], broken=TOWN), env=KEY_ENV)
    assert section["data"]["available"] is False and "503" in section["uncertainties"][0]


def test_a_named_rival_far_away_is_told_once():
    the_map = Map([shop("Near", 1), shop("Halden Cycles", 100)])
    data = count(ctx(way(km=3), spots=SPOT, named="Halden Cycles"), the_map)
    assert data["named_outside"] == [{"name": "Halden Cycles", "km": 100.0}] and data["farther_away"] == 0


def test_a_count_stored_before_the_areas_were_kept_can_still_be_told():
    old = {"available": True, "query": "bakery in Marlow Cross", "count": 2, "count_is_floor": False,
           "radius_km": 1.6, "competitors": [{"name": "A", "reviews": 3, "rating": 4.0},
                                             {"name": "B", "reviews": 9, "rating": 4.5}]}
    assert cc._findings(old)[0] == "2 businesses of this kind within 1.6 km of the search area."


def test_a_region_the_map_gives_no_bounds_for_is_not_called_unfound():
    the_map = Map([shop("X", 1)], known={"Westshire": TOWN})
    section = cc.produce(ctx(way("business", "region", ("Westshire",))), session=the_map, env=KEY_ENV)
    assert section["data"]["available"] is False and "gives no bounds" in section["uncertainties"][0]


def test_one_circle_beside_a_region_is_still_drawn():
    from packs.market_research_next.print.adapter import _Build

    the_map = Map([shop("X", 1)], known={"Westshire": at(200)},
                  boxes={"Westshire": (*at(150, -50), *at(250, 50))})
    data = count(ctx(way(km=5), way("business", "region", ("Westshire",)), spots=SPOT), the_map)
    build = _Build.__new__(_Build)
    build.result = {"competitor_count": {"data": data},
                    "site_map": {"data": {"available": True, "features": [{"x": 1}]}}}
    assert [r["radius_km"] for r in build._map()["rings"]] == [5.0]


def test_a_channel_that_is_not_a_word_is_not_a_channel():
    odd = [{"channel": ["online"]}, {"channel": {"a": 1}}, {"channel": None}, "not a row"]
    assert "online" in channels.missing(ctx(ONLINE), odd)
    assert channels.missing(ctx(ONLINE), "not a list") is not None


# --------------------------------------------------------------------------- areas
def test_one_distance_goes_round_the_middle_of_the_places_it_was_given_for():
    spots = {"A": at(0), "B": at(10)}
    found = reach.accepted({"ways": [way("business", names=("A", "B"), km=12)]}, {})
    area, = service_area.areas(found.near(), spots)
    assert round(area["lat"], 4) == round(at(5)[0], 4) and area["radius_m"] == 12000
    assert area["names"] == ["A", "B"] and area["stated"] is True


def test_the_same_area_given_by_two_ways_is_searched_once():
    found = reach.accepted({"ways": [way(km=5), way("business", km=5)]}, {})
    assert len(service_area.areas(found.near(), SPOT)) == 1


def test_a_stated_distance_is_used_as_the_founder_said_it():
    # It was pulled inside 800 m and 40 km, bounds nobody had a reason for.
    for km in (0.1, 8.0, 321.8):
        found = reach.accepted({"ways": [way(km=km)]}, {})
        area, = service_area.areas(found.near(), SPOT)
        assert area["radius_m"] == round(km * 1000)


# --------------------------------------------------------------------------- the web search
class Web:
    def __init__(self, results=()):
        self.results, self.asked = list(results), []

    def __getitem__(self, name):
        assert name == "web_search"
        outer = self

        class Tool:
            @staticmethod
            def fn(query, **more):
                outer.asked.append(query)

                class Found:
                    error = None
                    payload = {"results": outer.results}
                return Found
        return Tool


ONLINE = way("goods", "country", ("GB",))
REMOTE = way("information", "world", ())
SHOP = way(km=5)
ROUND = way("goods", "point", km=5)


def test_every_business_gets_a_web_search_and_it_names_the_country():
    # Only a business that met its customers in person got one, and "UK" was added when a
    # pound sign appeared in the answers.
    for context, wanted in ((ctx(ONLINE), "bicycle repair online United Kingdom"),
                            (ctx(SHOP, spots=SPOT), "bicycle repair online United Kingdom"),
                            (ctx(ONLINE, country="DE"), "bicycle repair online Germany"),
                            (ctx(REMOTE), "bicycle repair online"),
                            (ctx(REMOTE, sells="online drawing course"), "online drawing course")):
        web = Web([{"title": "A seller", "url": "https://seller.example"}])
        assert channels.leads(context, web) == [{"title": "A seller", "url": "https://seller.example"}]
        assert web.asked == [wanted]


def test_a_business_nobody_travels_for_must_meet_a_rival_that_sells_the_same_way():
    # The failure a partner found: an online business compared only with shops.
    local_only = [{"name": "Shop down the road", "channel": "in_person"}]
    problem = channels.missing(ctx(ONLINE), local_only)
    assert problem and "no rival listed" in problem and "online" in problem
    assert channels.missing(ctx(ONLINE), local_only + [{"name": "Posts it", "channel": "online"}]) is None
    assert channels.missing(ctx(ONLINE), [{"name": "Does both", "channel": "both"}]) is None


def test_every_way_the_business_sells_by_needs_a_rival():
    both = ctx(SHOP, ONLINE, spots=SPOT)
    assert "in person" in channels.missing(both, [{"channel": "online"}])
    assert "online" in channels.missing(both, [{"channel": "in_person"}])
    assert channels.missing(both, [{"channel": "online"}, {"channel": "in_person"}]) is None
    assert channels.missing(both, [{"channel": "both"}]) is None
    assert "in person" in channels.missing(both, []) and "online" in channels.missing(both, [])


def test_a_business_met_in_person_still_meets_those_who_sell_the_same_thing_online():
    # Kept from 2026-11-19: a shop was compared only with the shops on its street.
    context = ctx(SHOP, spots=SPOT)
    assert "online" in channels.missing(context, [{"channel": "in_person"}])
    assert channels.missing(context, [{"channel": "in_person"}, {"channel": "online"}]) is None


def test_an_online_business_is_not_made_to_list_shops():
    assert channels.missing(ctx(ONLINE), [{"channel": "online"}]) is None


def test_what_was_not_found_is_said_for_each_way():
    both = ctx(SHOP, ONLINE, spots=SPOT)
    assert len(channels.none_found(both, [])) == 2
    said, = channels.none_found(both, [{"channel": "online"}])
    assert "in person" in said
    assert channels.none_found(both, [{"channel": "both"}]) == []
    assert channels.none_found(ctx(), []) == []        # no record: nothing is known to be missing


def test_the_researcher_is_told_where_each_ways_rivals_are():
    from packs.market_research_next import research

    def hint(context):
        return research._route_hint("competitive_landscape", context, registry=Web())

    online = hint(ctx(ONLINE))
    assert "whole country (United Kingdom)" in online and "channel online" in online
    assert "not a rival on this route" in online
    shop_hint = hint(ctx(SHOP, spots=SPOT))
    assert "in person" in shop_hint and "Marlow Cross" in shop_hint and "channel online" in shop_hint
    round_hint = hint(ctx(ROUND, spots=SPOT))
    assert "Marlow Cross" in round_hint and "channel online" in round_hint
    assert "anywhere" in hint(ctx(REMOTE))
    assert research._route_hint("pricing", ctx(ONLINE), registry=Web()) == ""
    assert hint(ctx()) == ""
