"""A place is found under the wider area the founder wrote, even where the map lists it under
another, and a country is known by its names in its own languages.

The map files a town under its council area, not the county people write, so a town given
with its county was refused; a venue within "a town, a county" lists the town alone; and a
country written in its own language ("Deutschland") was refused (docs/treadle/
SPECTRUM_PLAN_2026-12-08.md, open rows of 2026-12-09). A wider area the map does not list for
a place is now asked of the map on its own, and the place must lie inside the map's
rectangle of it; the founder is then asked to confirm, since a rectangle is wider than the
area.

Every place, area and point here is made up.
"""
from __future__ import annotations

import pytest

import intake
from packs.market_research_next.analysis import base, service_area

KEY = {"GOOGLE_MAPS_API_KEY": "k"}


def _answer(name, lat, lng, country, types, *parts, viewport=None):
    components = [{"longText": long, "shortText": short, "types": kinds} for long, short, kinds in parts]
    components.append({"longText": country, "shortText": country, "types": ["country", "political"]})
    place = {"displayName": {"text": name}, "formattedAddress": f"{name}, {country}", "types": types,
             "location": {"latitude": lat, "longitude": lng}, "addressComponents": components}
    if viewport:
        (s, w), (n, e) = viewport
        place["viewport"] = {"low": {"latitude": s, "longitude": w}, "high": {"latitude": n, "longitude": e}}
    return {"places": [place]}


# A town the map files under its council area, "Marlow and Wrekin", not the county written.
HALDEN = _answer("Halden", 52.70, -2.40, "GB", ["locality", "political"],
                 ("Marlow and Wrekin", "Marlow and Wrekin", ["administrative_area_level_2"]),
                 ("England", "England", ["administrative_area_level_1"]))
EASTSHIRE = _answer("Eastshire", 52.6, -2.6, "GB", ["administrative_area_level_2", "political"],
                    viewport=((52.3, -3.1), (53.0, -2.2)))


@pytest.fixture(autouse=True)
def fresh_areas():
    service_area._AREAS_ASKED.clear()
    yield
    service_area._AREAS_ASKED.clear()


@pytest.fixture
def maps(monkeypatch):
    sent: list[dict] = []
    answers: dict[str, dict] = {}

    def http_json(method, url, *, json_body, **_):
        sent.append(json_body)
        return answers.get(json_body["textQuery"], {"places": []})

    monkeypatch.setattr(service_area.base, "http_json", http_json)
    return sent, answers


def test_a_town_filed_under_its_council_area_is_found_under_its_county(maps):
    sent, answers = maps
    answers.update({"Halden, Eastshire, England": HALDEN, "Eastshire": EASTSHIRE})
    found = service_area.find("Halden", within="Eastshire, England", country="GB", env=KEY)
    assert found is not None and found["filed"] == "Eastshire"
    assert [b["textQuery"] for b in sent] == ["Halden, Eastshire, England", "Eastshire"]
    assert sent[1]["regionCode"] == "GB"


def test_the_place_must_lie_inside_the_areas_rectangle(maps):
    _, answers = maps
    far = _answer("Eastshire", 50.0, 0.0, "GB", ["administrative_area_level_2", "political"],
                  viewport=((49.8, -0.2), (50.2, 0.2)))
    answers.update({"Halden, Eastshire": HALDEN, "Eastshire": far})
    assert service_area.find("Halden", within="Eastshire", country="GB", env=KEY) is None


@pytest.mark.parametrize("area", [
    _answer("Eastshire Farm Shop", 52.6, -2.6, "GB", ["store", "establishment"], viewport=((52.3, -3.1), (53.0, -2.2))),
    _answer("Eastshire", 52.6, -2.6, "IE", ["administrative_area_level_2"], viewport=((52.3, -3.1), (53.0, -2.2))),
    _answer("Eastshire", 52.6, -2.6, "GB", ["store", "establishment"], viewport=((52.3, -3.1), (53.0, -2.2))),
    _answer("Eastshire", 52.6, -2.6, "GB", ["administrative_area_level_2"]),
    _answer("Eastshire Hills", 52.6, -2.6, "GB", ["natural_feature", "political"], viewport=((52.3, -3.1), (53.0, -2.2))),
])
def test_an_area_answer_that_cannot_be_the_area_named_holds_nothing(maps, area):
    _, answers = maps
    answers.update({"Halden, Eastshire": HALDEN, "Eastshire": area})
    assert service_area.find("Halden", within="Eastshire", country="GB", env=KEY) is None


def test_a_venue_within_a_town_and_a_county_is_found(maps):
    _, answers = maps
    venue = _answer("Halden Market", 52.70, -2.40, "GB", ["market", "establishment"],
                    ("Halden", "Halden", ["postal_town"]),
                    ("Marlow and Wrekin", "Marlow and Wrekin", ["administrative_area_level_2"]))
    answers.update({"Halden market, Halden, Eastshire": venue, "Eastshire": EASTSHIRE})
    found = service_area.find("Halden market", within="Halden, Eastshire", country="GB", env=KEY)
    assert found is not None and found["filed"] == "Eastshire"
    assert service_area.find("Halden market", within="Halden, Eastshire", country="GB",
                             area=True, env=KEY) is None


def test_a_place_the_map_lists_under_the_area_written_costs_one_search(maps):
    sent, answers = maps
    listed = _answer("Halden", 52.70, -2.40, "GB", ["locality", "political"],
                     ("Eastshire", "Eastshire", ["administrative_area_level_2"]))
    answers["Halden, Eastshire"] = listed
    found = service_area.find("Halden", within="Eastshire", country="GB", env=KEY)
    assert found is not None and "filed" not in found and len(sent) == 1


def test_three_areas_the_map_does_not_list_are_not_looked_up(maps):
    sent, answers = maps
    answers["Halden, Aa, Bb, Cc"] = HALDEN
    assert service_area.find("Halden", within="Aa, Bb, Cc", country="GB", env=KEY) is None
    assert len(sent) == 1


def test_the_area_is_asked_for_once_for_the_three_answers_of_a_search(maps):
    sent, answers = maps
    three = {"places": HALDEN["places"] * 3}
    answers.update({"Halden, Eastshire": three, "Eastshire": EASTSHIRE})
    service_area.find("Halden", within="Eastshire", country="GB", env=KEY)
    assert [b["textQuery"] for b in sent].count("Eastshire") == 1


def test_a_map_that_could_not_be_asked_about_the_area_is_not_a_refusal(maps, monkeypatch):
    def http_json(method, url, *, json_body, **_):
        if json_body["textQuery"] == "Eastshire":
            raise base.AnalysisError("the map could not be reached")
        return HALDEN
    monkeypatch.setattr(service_area.base, "http_json", http_json)
    with pytest.raises(base.AnalysisError):
        service_area.find("Halden", within="Eastshire", country="GB", env=KEY)


def _parts(country):
    return [{"longText": "Halden", "shortText": "Halden", "types": ["locality"]},
            {"longText": country, "shortText": country, "types": ["country"]}]


@pytest.mark.parametrize("within,country,lies", [
    ("Halden, Deutschland", "DE", True), ("Halden, Schweiz", "CH", True),
    ("Halden, Suisse", "CH", True), ("Halden, Germany", "DE", True),
    ("Halden, Deutschland", "AT", False), ("Halden, Schweiz", "DE", False),
])
def test_a_country_is_known_by_its_names_in_its_own_languages(within, country, lies):
    assert service_area._lies_in(within, _parts(country)) is lies


def test_the_founder_is_asked_about_a_place_held_by_a_rectangle(monkeypatch):
    way = {"moves": "customer", "where": "point", "names": ["Halden"], "within": "Eastshire",
           "km": 3.0, "source": "ticked"}
    key = intake._place_key("Halden", way)
    session = {"reach_places": {key: True}, "reach_places_found": {key: "Halden, Marlow and Wrekin, England"},
               "reach_places_doubts": {key: {"filed": "Eastshire"}}}
    monkeypatch.setattr(intake, "_reach_as_said", lambda s: {"ways": [way]})
    monkeypatch.setattr(intake, "_places_kept", lambda s, name: s.get(name) or {})
    (asked,) = intake._place_doubts(session)
    assert 'does not list it under "Eastshire"' in asked["ask"]
    assert 'rectangle the map draws round "Eastshire"' in asked["ask"]
    assert "you" not in asked["ask"].lower().split() and "—" not in asked["ask"]


# --------------------------------------------------------------------------- found in review
def test_every_country_gives_its_names_without_raising():
    from babel import Locale

    for code in Locale("en").territories:
        if len(code) == 2 and code.isalpha():
            assert isinstance(service_area._country_names(code), frozenset)


def test_an_answer_listed_under_the_area_beats_one_held_by_a_rectangle(maps):
    _, answers = maps
    over_the_line = HALDEN["places"][0]
    listed = _answer("Halden", 52.71, -2.41, "GB", ["locality", "political"],
                     ("Eastshire", "Eastshire", ["administrative_area_level_2"]))["places"][0]
    answers.update({"Halden, Eastshire": {"places": [over_the_line, listed]}, "Eastshire": EASTSHIRE})
    found = service_area.find("Halden", within="Eastshire", country="GB", env=KEY)
    assert "filed" not in found and found["lat"] == 52.71


def test_an_area_is_asked_of_the_map_once_for_several_places(maps):
    sent, answers = maps
    answers.update({"Halden, Eastshire": HALDEN, "Halden market, Eastshire": HALDEN, "Eastshire": EASTSHIRE})
    service_area.find("Halden", within="Eastshire", country="GB", env=KEY)
    service_area.find("Halden market", within="Eastshire", country="GB", env=KEY)
    assert [b["textQuery"] for b in sent].count("Eastshire") == 1


def test_a_venue_asked_for_as_an_area_costs_no_area_search(maps):
    sent, answers = maps
    venue = _answer("Halden Market", 52.70, -2.40, "GB", ["market", "establishment"],
                    ("Marlow and Wrekin", "Marlow and Wrekin", ["administrative_area_level_2"]))
    answers.update({"Halden market, Eastshire": venue, "Eastshire": EASTSHIRE})
    assert service_area.find("Halden market", within="Eastshire", country="GB", area=True, env=KEY) is None
    assert len(sent) == 1


def test_an_area_written_with_its_country_and_no_comma_looks_up_the_area_alone(maps):
    sent, answers = maps
    answers.update({"Halden, Eastshire England": HALDEN, "Eastshire": EASTSHIRE})
    found = service_area.find("Halden", within="Eastshire England", country="GB", env=KEY)
    assert found["filed"] == "Eastshire" and [b["textQuery"] for b in sent][1] == "Eastshire"


def test_with_no_country_chosen_the_place_is_held_to_its_own_country(maps):
    _, answers = maps
    answers.update({"Halden, Eastshire": HALDEN, "Eastshire": EASTSHIRE})
    found = service_area.find("Halden", within="Eastshire", env=KEY)
    assert found["filed"] == "Eastshire" and found["country"] == "GB"
