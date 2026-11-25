"""Map data captured during the run (site_map.py, print plan item 4a, 2026-11-23).

The printed report draws its map only from what the run kept, so printing stays offline and
the same every time. The capture must never fail a run and never reach a writer.
"""
from __future__ import annotations

from packs.market_research_next import site_map


class Resp:
    def __init__(self, payload, status=200):
        self.status_code, self.payload = status, payload

    def json(self):
        return self.payload


class Session:
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def request(self, method, url, headers=None, params=None, json=None, timeout=None, data=None, auth=None):
        self.calls.append({"url": url, "data": data})
        return self.responses.pop(0)


def context(*points, site=None):
    rivals = [{"name": f"R{i}", "lat": lat, "lng": lng} for i, (lat, lng) in enumerate(points)]
    return {"competitor_count": {"data": {"competitors": rivals, "site": site, "location": "Somewhere"}}}


OSM = {"elements": [
    {"type": "way", "tags": {"highway": "residential"}, "geometry": [{"lat": 45.1234567, "lon": -122.1}, {"lat": 45.124, "lon": -122.2}]},
    {"type": "way", "tags": {"natural": "water"}, "geometry": [{"lat": 45.1, "lon": -122.1}, {"lat": 45.2, "lon": -122.1},
                                                                {"lat": 45.1, "lon": -122.1}]},
    {"type": "relation", "tags": {"natural": "water"}, "members": [{"role": "outer", "geometry": [{"lat": 1, "lon": 2}, {"lat": 3, "lon": 4}]}]},
]}


def test_fewer_than_two_places_make_no_call():
    session = Session()
    out = site_map.produce(context((45.5, -122.7)), session=session)
    assert out["data"] == {"available": False, "reason": "fewer than two places to map"} and session.calls == []
    assert site_map.produce({}, session=session)["data"]["available"] is False


def test_the_kept_data_is_what_the_map_draws():
    session = Session(Resp(OSM))
    out = site_map.produce(context((45.50, -122.70), (45.51, -122.69)), session=session)
    site_map.validate(out)
    data = out["data"]
    assert data["available"] and data["attribution"].startswith("Map data © OpenStreetMap")
    assert [f["kind"] for f in data["features"]] == ["road_residential", "water", "water"]
    assert data["features"][0]["pts"][0] == [45.12346, -122.1]
    assert data["half_km"] == site_map.MIN_HALF_KM  # two close rivals: never tighter than the floor


def test_a_busy_server_is_retried_then_given_up_without_failing():
    waits = []
    session = Session(*[Resp({}, status=504)] * site_map.TRIES)
    out = site_map.produce(context((45.5, -122.7), (45.6, -122.6)), session=session, sleep=waits.append)
    assert out["data"]["available"] is False and "504" in out["data"]["reason"]
    assert len(session.calls) == site_map.TRIES and waits == [20, 40]
    site_map.validate(out)


def test_a_wide_area_leaves_small_streets_out():
    assert "residential" in site_map.query((0, 0, 1, 1), wide=False)
    assert "residential" not in site_map.query((0, 0, 1, 1), wide=True)


def test_the_site_counts_as_a_place_to_map():
    out = site_map.produce(context((45.5, -122.7), site={"lat": 45.52, "lng": -122.68}), session=Session(Resp(OSM)))
    assert out["data"]["available"] is True
