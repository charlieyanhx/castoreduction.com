"""Every distance a reader or a writer is shown is in the founder's own unit.

In a paid test on 2026-12-10 the founder gave the reach in miles. The writer was handed each
rival's distance as `"km": 3.7` beside `"distance_unit": "mi"`, wrote "3.7 miles", and the
audit struck five sentences. Code works in kilometres; a distance leaves code only as words
in one unit (`reach.far`, `reach.for_writer`).

Every business, place and figure here is made up.
"""
from __future__ import annotations

import json
import re

import pytest

from packs.market_research_next import author, reach, research
from packs.market_research_next.analysis import competitor_count, rivals, service_area

MILE = 1.609344


@pytest.mark.parametrize("km,unit,measured,said", [
    (15 * MILE, "mi", False, "15 miles"),
    (MILE, "mi", False, "1 mile"),
    (12.5 * MILE, "mi", False, "12.5 miles"),
    (12.5 * MILE, "mi", True, "12 miles"),
    (1.1, "mi", True, "0.7 miles"),
    (37, "mi", True, "23 miles"),
    (3.24, "km", False, "3.2 km"),
    (14.3, "km", True, "14 km"),
    (0, "mi", False, "0 miles"),
    (0.03, "mi", True, "under 0.1 miles"),
])
def test_a_distance_is_said_in_the_founders_unit(km, unit, measured, said):
    assert reach.far(km, unit, measured=measured) == said


@pytest.mark.parametrize("value", [None, "3", True, float("nan"), float("inf"), -1])
def test_what_is_not_a_distance_is_said_as_nothing(value):
    assert reach.far(value, "mi") == ""


def test_with_no_unit_stated_it_is_kilometres_and_says_so():
    assert reach.far(3.24) == "3.2 km"


def test_one_rule_for_the_survey_the_count_and_the_rivals():
    assert service_area.distance(8.05, "mi") == reach.far(8.05, "mi") == "5 miles"
    assert competitor_count.distance(24.14, "mi") == "15 miles"
    assert rivals._far(3.7, "mi") == "2.3 miles"
    way = reach.Way(moves="customer", where="point", names=("Marlow Cross",), within=None,
                    km=12.5 * MILE, minutes=None, unit="mi")
    assert reach._far(way) == "12.5 miles"


# --------------------------------------------------------------------------- the writer
COUNT = {"data": {
    "available": True, "distance_unit": "mi", "radius_km": 8.05, "where": "within 5 miles of Marlow Cross",
    "competitors": [{"name": "Halden Refills", "km": 3.7, "lat": 51.5, "lng": -0.7}],
    "beyond": [{"name": "Eastshire Refill Co", "km": 9.9}],
    "named_outside": [{"name": "Far Refills", "km": 40.2}],
    "areas": [{"names": ["Marlow Cross"], "lat": 51.5, "lng": -0.7, "radius_km": 8.05,
               "stated": True, "region": False, "km2": 203.6, "unit": "mi"}],
    "centre": {"lat": 51.5, "lng": -0.7}}}


def _no_km(value) -> None:
    text = json.dumps(value)
    assert not re.search(r'"(km|radius_km|km2|radius_m|lat|lng)"\s*:', text), text


def test_the_writer_is_handed_distances_in_words_and_no_kilometres():
    shown = reach.for_writer(COUNT, "km")
    _no_km(shown)
    data = shown["data"]
    assert data["competitors"][0]["distance"] == "2.3 miles"
    assert data["beyond"][0]["distance"] == "6.2 miles"
    # Measured distances are rounded as the report's own sentences round them.
    assert data["named_outside"][0]["distance"] == "25 miles" == \
        reach.far(40.2, "mi", measured=True)
    assert "centre" not in data          # nothing but a point: nothing for a writer
    assert data["radius"] == "5 miles" and data["areas"][0]["radius"] == "5 miles"
    assert data["where"] == "within 5 miles of Marlow Cross"


def test_what_is_stored_keeps_its_kilometres():
    before = json.dumps(COUNT, sort_keys=True)
    reach.for_writer(COUNT, "mi")
    assert json.dumps(COUNT, sort_keys=True) == before


def test_each_area_and_each_way_is_said_in_its_own_unit():
    mixed = {"areas": [{"names": ["Halden"], "radius_km": 2.0, "unit": "km"},
                       {"names": ["Marlow Cross"], "radius_km": 8.05, "unit": "mi"}],
             "ways": [{"moves": "customer", "km": 20.1168, "unit": "mi"}, {"moves": "business", "km": 3.0}]}
    shown = reach.for_writer(mixed, "mi")
    assert [a["radius"] for a in shown["areas"]] == ["2 km", "5 miles"]
    # A stated distance comes back as given, not rounded as a measured one is, and a way
    # given in kilometres stays in kilometres when another is in miles.
    assert shown["ways"][0]["distance"] == "12.5 miles"
    assert shown["ways"][1]["distance"] == "3 km"


def test_a_key_already_there_is_not_overwritten():
    assert reach.for_writer({"radius": 2000, "radius_km": 3}, "km") == {"radius": 2000}


def test_a_founder_in_kilometres_gets_kilometres():
    shown = reach.for_writer({"competitor_count": {"data": {**COUNT["data"], "distance_unit": "km"}}}, "km")
    assert shown["competitor_count"]["data"]["competitors"][0]["distance"] == "3.7 km"


MILES_REACH = {"ways": [{"moves": "customer", "where": "point", "names": ["Marlow Cross"],
                         "within": "5 miles", "km": 8.04672, "unit": "mi", "source": "ticked"}]}


def _context():
    intake = {"facts": {}, "reach": MILES_REACH}
    return {"prep": {"venture": {"customer_inputs": {"intake": intake}}},
            "competitor_count": COUNT,
            "competitive_landscape": {"metrics": {"competitors": []}}}


def test_the_research_request_a_model_sees_has_no_kilometres():
    ctx = _context()
    assert competitor_count.stated_unit(ctx) == "mi"
    shown = research._as_shown({"section_key": "competitive_landscape", "context": ctx})
    _no_km(shown)
    assert shown["context"]["competitor_count"]["data"]["competitors"][0]["distance"] == "2.3 miles"
    # The request kept for the checks after the write-up is not changed.
    assert ctx["competitor_count"]["data"]["competitors"][0]["km"] == 3.7


def test_a_writer_may_use_the_distance_it_was_shown_and_not_the_kilometres():
    allowed = research._number_check(research._as_shown({"context": _context()}))
    section = {"narrative": "Halden Refills is 2.3 miles away.", "findings": [], "metrics": {}}
    from packs.market_research_next.analysis import number_guard

    assert number_guard.section_untraced(section, allowed) == []
    wrong = {"narrative": "Halden Refills is 3.7 miles away.", "findings": [], "metrics": {}}
    assert "3.7" in " ".join(number_guard.section_untraced(wrong, allowed))


def test_the_authors_notes_and_founder_answers_have_no_kilometres():
    ask = author.payload(_context())
    _no_km(ask["notes"])
    _no_km(ask["founder_answers"])
    assert ask["notes"]["competitor_count"]["data"]["competitors"][0]["distance"] == "2.3 miles"
    assert ask["founder_answers"]["intake"]["reach"]["ways"][0]["distance"] == "5 miles"


def test_the_audit_reads_the_text_against_distances_in_the_founders_unit():
    from packs.market_research_next import audit

    ctx = _context()
    data = ctx["competitor_count"]["data"]
    ctx["competitor_count"] = {"data": {**data, "competitors": [
        {**data["competitors"][0], "url": "https://haldenrefills.example"}]}}
    given = audit._given(ctx)
    _no_km(given["founder_answers"])
    joined = " ".join(given["evidence"])
    assert "distance=2.3 miles" in joined and "km=" not in joined


def test_the_rival_grid_says_how_far_in_miles():
    ctx = _context()
    entry = {"name": "Halden Refills", "url": "https://haldenrefills.example", "channel": "in_person",
             "need": "same", "offer": "same", "buyers": "same", "why": "It sells refills.",
             "quote": "sells refills by weight", "quote_url": "https://haldenrefills.example/a"}
    kept = rivals.grounded(entry, pages={"https://haldenrefills.example/a": "Halden sells refills by weight."},
                           words={}, other=())
    ctx["competitive_landscape"] = {"metrics": {"competitors": [kept]}}
    (row,) = rivals.grid(ctx)
    assert "2.3 miles away" in row["access"]


def test_a_named_rival_outside_the_area_is_said_in_miles():
    said = competitor_count._outside_text(COUNT["data"])
    assert "Far Refills, which the founder named, is 25 miles from" in said


@pytest.mark.parametrize("unit,said", [("mi", "0.5 miles"), ("km", "1 km"), (None, "1 km")])
def test_the_maps_scale_bar_is_in_the_founders_unit(unit, said):
    from packs.market_research_next.print import charts

    geo = {"centre": {"lat": 51.5, "lng": -0.7}, "half_km": 2.0, "features": [],
           **({"unit": unit} if unit else {})}
    svg = charts.rival_map([{"lat": 51.5, "lng": -0.7, "reviews": 3}], geo)
    assert re.findall(r">([0-9.]+ (?:km|miles?))<", svg) == [said]


def test_the_composing_pass_is_given_distances_in_the_founders_unit():
    # 1d's follow-up: the composing pass saw bare kilometres for a founder who works in miles.
    from packs.market_research_next import compose

    ctx = {"prep": {"venture": {"customer_inputs": {"intake": {"reach": {"ways": [
               {"moves": "customer", "where": "point", "km": 4.828032, "unit": "mi", "said": "3 miles around"}]}}}}},
           "competitive_landscape": {"data": {"competitors": [{"name": "A Barber", "distance_km": 2.7}]}}}
    out = compose.payload(ctx)
    text = repr(out["founder_answers"])
    assert "4.828032" not in text and "mile" in text
