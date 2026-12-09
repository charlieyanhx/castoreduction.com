"""The fallback ladder's middle rungs (2026-11-20): an area of several places or a stated
radius, business sites for a venture that sells to businesses, and a stated price range.

Three of six reports had no customer count: the founder named several places ("A and B,
east valley C"; "North X: P, Q, R. About a 4 mile radius") that no geocoder matched, or
sold to offices, which a household count does not measure. All HTTP is mocked here.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from packs.market_research_next import compose
from packs.market_research_next.analysis import (service_area, sizing, trade_area, uk_area,
                                                 us_business)
from treadle.core import Evidence


def venture(place, *, description="A mobile repair van", target=None, model=None, buyers="public"):
    """A venture that goes to its customers in the places named. How it reaches them is
    the survey's typed record (reach.py), which is what the area tools read: the places,
    the area they sit in and the distance are set out here from the place given, and who
    buys is said outright, where a list of words once read it from the description."""
    attrs = {"product": {"value": description, "basis": "customer_stated"},
             "geography": {"value": place, "basis": "customer_stated"},
             "delivery_mode": {"value": "In person.", "basis": "customer_stated"}}
    if target:
        attrs["target_customer"] = {"value": target, "basis": "inferred"}
    facts = {"geography": place, **({"business_model": model} if model else {})}
    names, region = service_area.named_places(place.split(". ")[0])
    said = service_area.radius_said(place)
    way = {"moves": "business", "where": "point", "names": names, "buyers": buyers, "source": "ticked",
           **({"within": region} if region else {}),
           **({"km": said[0] / 1000, "unit": said[1]} if said else {})}
    return {"prep": {"venture": {"attributes": attrs, "customer_inputs": {
        "description": description, "intake": {"facts": facts, "reach": {"ways": [way]}}}}}}


# --------------------------------------------------------------------------- parsing
@pytest.mark.parametrize("text, metres", [
    ("About a 4 mile radius.", 6437), ("a 3-mile radius", 4828), ("within 5 km of town", 5000),
    ("radius of about 10 miles", 16093), ("up to 8 miles", 12874),
    # How far a customer travels is not the area served.
    ("People will walk 10 minutes or drive about 2 miles.", None), ("no radius", None),
    ("I'd keep it to about 12 miles from my house", 19312), ("8 km from our depot", 8000)])
def test_a_radius_counts_only_when_stated_as_the_area_served(text, metres):
    assert service_area.stated_radius_m(text) == metres


@pytest.mark.parametrize("location, places, region", [
    ("North Side: Elm Park, Oakfield, Rosebank", ["Elm Park", "Oakfield", "Rosebank"],
     "North Side"),
    ("Ashby and Brook, east valley Carlton", ["Ashby", "Brook"], "east valley Carlton"),
    ("Riverside, Old Town, the Docks", ["Riverside", "Old Town", "the Docks"], None),
    # An address is one place, however many commas it has.
    ("NW 9th Avenue, Salem, Oregon", ["NW 9th Avenue, Salem, Oregon"], None),
    ("Canton, Cardiff", ["Canton, Cardiff"], None),
    ("Shoreditch, London, UK", ["Shoreditch, London, UK"], None)])
def test_named_places_tell_a_list_from_an_address(location, places, region):
    assert service_area.named_places(location) == (places, region)


def test_a_place_far_from_the_others_is_a_geocoding_mistake():
    spots = [{"name": "A", "lat": 53.83, "lng": -1.54}, {"name": "B", "lat": 53.82, "lng": -1.58},
             {"name": "C", "lat": 43.33, "lng": -89.33}]
    assert [s["name"] for s in service_area._together(spots)] == ["A", "B"]


def test_a_stated_radius_is_one_circle_around_the_middle():
    spots = [{"name": "A", "lat": 10.0, "lng": 20.0}, {"name": "B", "lat": 12.0, "lng": 22.0}]
    assert service_area.circles(spots, 6437) == [{"lat": 11.0, "lng": 21.0, "radius_m": 6437}]
    assert [c["radius_m"] for c in service_area.circles(spots, None)] == [3000, 3000]
    assert service_area.describe(spots, 6437) == "6.4 km (4 miles) around A and B"
    assert service_area.describe(spots, None) == "3 km around each of A and B"


def test_places_are_found_beside_the_region_named(monkeypatch):
    asked = []

    def fake(method, url, *, json_body, **_):
        asked.append(json_body["textQuery"])
        return {"places": [{"location": {"latitude": 33.4, "longitude": -111.8}}]}

    monkeypatch.setattr(service_area.base, "http_json", fake)
    spots = service_area.locate(["Ashby", "Brook"], "east valley Carlton",
                                env={"GOOGLE_MAPS_API_KEY": "k"})
    assert asked == ["Ashby, east valley Carlton", "Brook, east valley Carlton"]
    assert len(spots) == 2
    assert service_area.locate(["Ashby"], None, env={}) == []


# --------------------------------------------------------------------------- counts
SPOTS = [{"name": "Elm Park", "lat": 53.83, "lng": -1.54},
         {"name": "Oakfield", "lat": 53.82, "lng": -1.58}]


@pytest.fixture
def uk(monkeypatch):
    seen = {}
    monkeypatch.setattr(service_area, "locate", lambda names, region: SPOTS[:len(names)])
    monkeypatch.setattr(uk_area, "country", lambda lat, lng: "England")
    monkeypatch.setattr(uk_area, "output_areas",
                        lambda lat, lng, r, level="OA": seen.setdefault("levels", []).append(level)
                        or seen.setdefault("circles", []).append(r)
                        or (["E1", "E2"] if lng < -1.55 else ["E2", "E3"]))
    monkeypatch.setattr(uk_area, "households",
                        lambda codes: seen.update(codes=codes) or 300 * len(codes))
    monkeypatch.setattr(uk_area, "district", lambda lat, lng: ("Northtown", "E08000099"))
    monkeypatch.setattr(uk_area, "business_sites",
                        lambda codes, bands: seen.update(sites=(codes, bands)) or 3940)
    return seen


def test_households_over_every_circle_count_each_area_once(uk):
    found = trade_area.figures(venture("North Side: Elm Park, Oakfield. About a 4 mile radius."),
                               registry={})
    assert uk["circles"] == [6437]       # one stated circle around the middle
    found = trade_area.figures(venture("Elm Park and Oakfield, east valley Northtown"),
                               registry={})
    assert uk["circles"] == [6437, 3000, 3000]
    assert uk["codes"] == ["E1", "E2", "E3"]   # E2 lies in both circles, counted once
    count = found[0]
    assert count["name"] == "Households within 3 km around each of Elm Park and Oakfield"
    assert count["value"] == 900 and count["trade_area"] and count["unit"] == "households"


def test_a_venture_selling_to_offices_counts_business_sites_of_the_size_said(uk):
    context = venture("Riverside, Old Town, the Docks",
                      description="Plants for offices of 20 to 150 people in the centre",
                      target="Offices of 20 to 150 people in the centre", buyers="business")
    found = trade_area.figures(context, registry={})
    assert uk["sites"] == (["E08000099"], (4, 5, 6))
    assert found == [{
        "name": ("Business sites (local units) with 20 to 249 staff (the nearest size classes "
                 "to 20 to 150) in Northtown"),
        "kind": "customer_count", "value": 3940, "unit": "businesses", "geography": "Northtown",
        "year": None, "source_url": uk_area.BUSINESS_SOURCE[0],
        "source_tool": "nomis_uk_business_counts", "source_title": uk_area.BUSINESS_SOURCE[1],
        "retrieved_at": None, "trade_area": True}]


def test_a_staff_range_only_the_planner_wrote_does_not_filter_the_count(uk):
    context = venture("Riverside, Old Town, the Docks", description="Office greenery service",
                      target="Offices of 20 to 150 people", buyers="business")
    trade_area.figures(context, registry={})
    assert uk["sites"][1] == (0,)


def test_who_buys_is_what_the_survey_recorded_and_no_word_in_a_description_changes_it():
    # A list of words read the customer description: "whether employers ever pay" had to be
    # excepted so that a hedge did not make a bike service a business seller (2026-11-20).
    people = venture("Elm Park", target="Commuters and families who need the van, while a "
                     "shop has their bike")
    people["prep"]["venture"]["attributes"]["buyer"] = {
        "value": "Owners themselves. Whether employers ever pay is not known.", "basis": "inferred"}
    assert trade_area._business_buyers(people) is False
    assert trade_area._business_buyers(venture("Elm Park", target="Law firms and agencies")) is False
    assert trade_area._business_buyers(venture("Elm Park", target="Families", buyers="business"))


def test_us_households_sum_every_county_the_circles_touch(monkeypatch):
    monkeypatch.setattr(service_area, "locate", lambda names, region: [
        {"name": "Ashby", "lat": 33.4, "lng": -111.8}, {"name": "Brook", "lat": 33.3, "lng": -111.8}])
    asked = []

    def tool(name, payload_for):
        def run(**args):
            asked.append((name, args))
            return Evidence(source=name, category="geo", count=1, payload=payload_for(args))
        return SimpleNamespace(fn=run)

    registry = {
        "tracts_in_catchment": tool("tracts_in_catchment", lambda a: {"geoids": (
            ["04013000100", "04013000200"] if a["lat"] > 33.35 else ["04013000200", "04021000300"])}),
        "acs_income_distribution": tool("acs_income_distribution",
                                        lambda a: {"households": 1000 * len(a["geoids"])}),
        "bls_cex_spend": tool("bls_cex_spend", lambda a: {})}
    found = trade_area.figures(venture("Ashby and Brook, east valley Carlton"), registry=registry)
    acs = [a for n, a in asked if n == "acs_income_distribution"]
    assert [(a["state_fips"], a["county_fips"], a["geoids"]) for a in acs] == [
        ("04", "013", ["04013000100", "04013000200"]), ("04", "021", ["04021000300"])]
    assert found[0]["value"] == 3000
    assert found[0]["geography"] == "3 km around each of Ashby and Brook"


# --------------------------------------------------------------------------- price range
@pytest.mark.parametrize("model, expected", [
    ("Priced by how much of the van it fills. Maybe $150 for a small load, full van "
     "probably $600ish", (150.0, 600.0, "job", "$")),
    # A cost and a rate are not prices.
    ("Jobs from £40 to £90. Fuel costs about £15 a day", (40.0, 90.0, "job", "£")),
    ("Membership £30 a month or £5 a visit", None),
    ("About $200 a job", None),
    ("$100 here, £80 there", None)])
def test_a_stated_price_range_is_read_from_the_founders_words(model, expected):
    assert sizing.stated_price_range(venture("Elm Park", model=model)) == expected


def test_a_stated_price_range_is_used_at_its_middle_and_says_so():
    found = compose.estimate(
        {"customers": 1000.0, "unit": "households", "geography": "", "citations": [],
         "price": 375.0, "price_range": [150.0, 600.0], "per": "job", "currency": "USD"},
        {"low": 0.1, "high": 0.2, "reason": "r."}, {"low": 1, "high": 2, "reason": "r."}, "USD")
    assert (found["low"], found["high"]) == (37500.0, 150000.0)
    assert ("The founder's price: $150 to $600 per job. We used the middle, $375, because the mix of "
            "cheaper and dearer jobs is not known.") in found["text"]
    assert "each buys 1 to 2 jobs a year" in found["text"]


@pytest.mark.parametrize("per, item", [("plant", True), ("job", True), ("candle", True),
                                       ("client", False), ("practitioner", False),
                                       ("household", False), (None, False)])
def test_a_price_per_item_is_not_a_yearly_spend_per_customer(per, item):
    assert sizing.per_item(per) is item


def test_business_sites_times_a_price_per_item_is_not_a_market_size():
    # 2026-11-20: 3,940 offices x "£4 per plant per month" (£48 a year) was a £189K TAM.
    context = venture("Riverside, Old Town, the Docks",
                      model="£4 per plant per month, minimum 15 plants.")
    context["market_size"] = {"metrics": {"figures": [{
        "name": "Business sites (local units) in Northtown", "kind": "customer_count",
        "value": 3940, "unit": "businesses", "geography": "Northtown", "year": None,
        "source_url": uk_area.BUSINESS_SOURCE[0], "source_tool": "nomis_uk_business_counts",
        "source_title": uk_area.BUSINESS_SOURCE[1], "retrieved_at": None, "trade_area": True}]}}
    data = sizing.produce(context)["data"]
    assert data["anchor_method"] is None
    assert data["base"]["customers"] == 3940 and data["base"]["per"] == "plant"
    assert data["base"]["price"] == 4.0 and data["base"]["currency"] == "GBP"
    assert data["base"]["period"] == "month"


# --------------------------------------------------------------------------- US businesses
def test_a_us_venture_selling_to_businesses_counts_establishments_by_size(monkeypatch):
    monkeypatch.setattr(service_area, "locate", lambda names, region: [
        {"name": "Ashby", "lat": 33.4, "lng": -111.8}, {"name": "Brook", "lat": 33.3, "lng": -111.8}])
    monkeypatch.setattr(us_business, "county",
                        lambda lat, lng: ("04", "013", "Carlton County, Arizona"))
    seen = {}
    monkeypatch.setattr(us_business, "establishments",
                        lambda counties, bands: seen.update(args=(counties, bands)) or 16617)
    context = venture("Ashby and Brook, east valley Carlton",
                      description="Bookkeeping for clinics of 20 to 150 staff",
                      target="Clinics of 20 to 150 staff", buyers="business")
    found = trade_area.figures(context, registry={})
    assert seen["args"] == ([("04", "013")], ("241", "242", "251"))
    assert found[0]["name"] == ("Business sites (establishments) with 20 to 249 staff (the "
                                "nearest size classes to 20 to 150) in Carlton County, Arizona")
    assert found[0]["unit"] == "businesses" and found[0]["value"] == 16617
    assert found[0]["source_title"] == us_business.SOURCE[1]


def test_a_count_says_the_staff_sizes_it_holds_not_only_the_ones_asked_for():
    # Clearline IT (2026-11-23): "offices of 5 to 25 staff" counted the 5 to 49 classes and
    # the report called 21,318 sites "5 to 25 staff".
    assert uk_area.bands_for((5, 25), us_business.BANDS, "001") == (
        ("220", "230", "241"), "5 to 49 staff (the nearest size classes to 5 to 25)")
    assert uk_area.bands_for((10, 19), us_business.BANDS, "001") == (("230",), "10 to 19 staff")
    assert uk_area.bands_for((500, 5000), us_business.BANDS, "001")[1] == (
        "500 or more staff (the nearest size classes to 500 to 5000)")
    assert uk_area.bands_for((1, 3), uk_area.BANDS, 0)[1] == (
        "up to 4 staff (the nearest size classes to 1 to 3)")


def test_census_rows_sum_the_size_classes_asked_for(monkeypatch):
    rows = [["ESTAB", "EMPSZES", "state", "county"], ["109863", "001", "04", "013"],
            ["10633", "241", "04", "013"], ["3807", "242", "04", "013"]]
    asked = []

    def fake(method, url, *, params, **_):
        asked.append(params)
        return rows

    monkeypatch.setattr(us_business.base, "http_json", fake)
    env = {"CENSUS_API_KEY": "k"}
    assert us_business.establishments([("04", "013")], ("241", "242"), env=env) == 14440
    assert us_business.establishments([("04", "013")], env=env) == 109863
    assert asked[0]["for"] == "county:013" and asked[0]["in"] == "state:04"
    # A size class the reply lacks, or no key, is no count rather than a part of one.
    assert us_business.establishments([("04", "013")], ("251",), env=env) is None
    assert us_business.establishments([("04", "013")], env={}) is None


def test_a_service_area_is_counted_in_larger_census_areas(uk):
    # 2026-11-23: a 12 mile circle in output areas took ten calls and, with the section's
    # own research, went past its 20 and stopped the report. Larger areas take two.
    assert uk_area.level_for(1_500) == "OA"
    assert uk_area.level_for(3_000) == "LSOA" and uk_area.level_for(19_312) == "LSOA"
    assert uk_area.level_for(40_000) == "MSOA"
    trade_area.figures(venture("North Side: Elm Park, Oakfield. About a 4 mile radius."),
                       registry={})
    assert uk["levels"] == ["LSOA"]


# --- found by asking the map for made-up names, 2026-12-08: it answers anything with its
# best guess, near whoever asked. "the old town", for a business in England, came back as a
# music hall in California, and a string of nonsense as a restaurant in Los Angeles.
KEY = {"GOOGLE_MAPS_API_KEY": "k"}


def _place(name, address, lat, lng, country, types, *parts):
    components = [{"longText": long, "shortText": short, "types": kinds} for long, short, kinds in parts]
    components.append({"longText": country, "shortText": country, "types": ["country", "political"]})
    return {"places": [{"displayName": {"text": name}, "formattedAddress": address, "types": types,
                        "location": {"latitude": lat, "longitude": lng}, "addressComponents": components}]}


HALL = _place("Old Town Music Hall", "140 Richmond St, El Segundo, CA 90245, USA", 33.92, -118.41, "US",
              ["movie_theater", "establishment"], ("California", "CA", ["administrative_area_level_1"]))
LUDLOW = _place("Ludlow", "Ludlow, UK", 52.37, -2.72, "GB", ["locality", "political"],
                ("Shropshire", "Shropshire", ["administrative_area_level_2"]),
                ("England", "England", ["administrative_area_level_1"]))
MARKET = _place("Ludlow Market", "Castle Sq, Ludlow SY8 1AX, UK", 52.37, -2.72, "GB", ["market", "establishment"],
                ("Shropshire", "Shropshire", ["administrative_area_level_2"]))


@pytest.fixture
def find(monkeypatch):
    sent = []

    def ask(answer, place, **kwargs):
        monkeypatch.setattr(service_area.base, "http_json",
                            lambda method, url, *, json_body, **_: sent.append(json_body) or answer)
        return service_area.find(place, env=KEY, **kwargs)

    ask.sent = sent
    return ask


def test_a_place_the_map_offers_counts_only_when_it_is_in_the_country_the_business_is_in(find):
    assert find(HALL, "the old town", country="GB") is None
    assert find.sent[0]["regionCode"] == "GB"                      # asked for near the business, and still checked
    found = find(LUDLOW, "Ludlow", country="GB")
    assert (found["lat"], found["lng"], found["country"]) == (52.37, -2.72, "GB")
    assert find({"places": [{"location": {"latitude": 1.0, "longitude": 2.0}}]}, "Ashby") is not None   # nothing known of it: the caller's to ask


def test_it_must_lie_in_the_wider_area_the_founder_named(find):
    assert find(LUDLOW, "Ludlow", within="Shropshire") is not None
    assert find(LUDLOW, "Ludlow", within="Massachusetts") is None
    assert find(HALL, "Old Town", within="CA") is not None         # an area's short name is the area


def test_where_the_business_travels_to_its_customers_the_place_is_an_area_and_not_a_business(find):
    # A van's "towns" are towns. A venue the customers come to may be a market or a pool.
    assert find(MARKET, "Ludlow market", country="GB", within="Shropshire", area=True) is None
    assert find(MARKET, "Ludlow market", country="GB", within="Shropshire") is not None
    assert find(LUDLOW, "Ludlow", country="GB", area=True) is not None


def test_no_map_is_not_the_same_answer_as_no_such_place(find):
    with pytest.raises(service_area.base.AnalysisError):
        service_area.find("Ludlow", env={})
    assert find({"places": []}, "Nowhere") is None


def test_a_venue_counts_only_inside_a_wider_area_the_founder_named(find):
    # In the right country, a string of nonsense still came back as a restaurant near the
    # server. A town or a street is what it is; a venue is the map's guess at a name, and is
    # trusted only when it also lies in the county, state or town the founder gave.
    assert find(MARKET, "Ludlow market", country="GB") is None
    assert find(MARKET, "Ludlow market", country="GB", within="Shropshire") is not None
    assert find(LUDLOW, "Ludlow", country="GB") is not None        # an area needs only its country
