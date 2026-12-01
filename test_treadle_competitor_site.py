"""The rival search keeps the centre its radius was measured from, and the founder's site
when the brief names one place (print plan item 4, 2026-11-23).

On 2026-11-20 the beta maps could not draw the 1.6 km ring: the centre was never kept. And
Google matched a street inside a list of areas ("Roundhay Pl" for "North Leeds: Chapel
Allerton, Headingley, Roundhay, Horsforth"), which would have pinned a guess as the site.
"""
from __future__ import annotations

from packs.market_research_next.analysis import competitor_count as cc


class Resp:
    def __init__(self, payload, status=200):
        self.status_code, self.payload = status, payload

    def json(self):
        return self.payload


class Session:
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def request(self, method, url, headers=None, params=None, json=None, timeout=None, data=None, auth=None):
        self.calls.append({"json": json, "headers": headers})
        return self.responses.pop(0)


def match(address, lat=45.53, lng=-122.70):
    return Resp({"places": [{"location": {"latitude": lat, "longitude": lng}, "formattedAddress": address}]})


def test_one_named_place_that_google_matches_is_the_site():
    found = cc.site("NW 23rd Avenue, Portland, Oregon", "k", Session(match("NW 23rd Ave, Portland, OR 97210, USA")))
    assert found == {"lat": 45.53, "lng": -122.7, "formatted": "NW 23rd Ave, Portland, OR 97210, USA"}


def test_several_areas_get_no_site_and_no_call():
    session = Session()
    assert cc.site("Mesa and Chandler, east valley Phoenix", "k", session) is None
    assert cc.site("North Leeds: Chapel Allerton, Headingley", "k", session) is None
    assert session.calls == []


def test_a_match_that_is_not_the_named_place_is_not_the_site():
    found = cc.site("Manchester city centre, Spinningfields, Salford Quays", "k",
                    Session(match("Salford, Manchester M50 3UB, UK")))
    assert found is None


def test_a_failed_lookup_leaves_no_site():
    assert cc.site("Kingston, NY", "k", Session(Resp({}, status=500))) is None


def test_the_search_keeps_the_centre_its_radius_was_measured_from():
    places = [{"name": f"P{i}", "address": f"{i} St", "lat": 45.5 + i * 0.001, "lng": -122.7} for i in range(6)]
    near, farther, centre = cc.local(places)
    assert centre == (45.502, -122.7) and len(near) == 6 and farther == 0
