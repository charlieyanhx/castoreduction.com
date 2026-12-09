"""The rival count keeps where it was made, and the business's own place when the founder
names one (print plan item 4, 2026-11-23).

On 2026-11-20 the beta maps could not draw the 1.6 km ring: the centre was never kept. From
then it was kept, but it was the middle of the first five places the map ranked, and the
pin was a second lookup of the whole place phrase. Since 2026-12-08 the count is made round
the place the survey found, so the ring and the pin are both that place, and a business
with several areas keeps each of them.
"""
from __future__ import annotations

from packs.market_research_next.analysis import competitor_count as cc

AT = {"Kingsmead": [51.5, -0.5], "Oldbridge": [51.9, -0.5]}


class Resp:
    status_code = 200

    def json(self):
        return {"places": [{"displayName": {"text": "A rival"}, "primaryType": "bakery",
                            "location": {"latitude": 51.501, "longitude": -0.5}}]}


class Session:
    def __init__(self):
        self.calls = []

    def request(self, method, url, headers=None, params=None, json=None, timeout=None, data=None, auth=None):
        self.calls.append(json)
        return Resp()


def data(*ways):
    context = {"prep": {"venture": {"attributes": {}, "customer_inputs": {"intake": {"reach": {
        "ways": [{"source": "ticked", "where": "point", **w} for w in ways],
        "sells": "bakery", "country": "GB", "spots": AT}}}}}}
    found = cc.produce(context, session=Session(), env={"GOOGLE_MAPS_API_KEY": "k"})["data"]
    cc.validate_data(found)
    return found


def test_one_named_place_is_the_site_and_the_centre_of_the_count():
    found = data({"moves": "customer", "names": ["Kingsmead"], "km": 3})
    assert found["site"] == {"lat": 51.5, "lng": -0.5, "formatted": "Kingsmead"}
    assert found["centre"] == {"lat": 51.5, "lng": -0.5} and found["radius_km"] == 3


def test_several_areas_get_no_single_site_and_each_is_kept():
    found = data({"moves": "customer", "names": ["Kingsmead"], "km": 3},
                 {"moves": "customer", "names": ["Oldbridge"], "km": 3})
    assert found["site"] is None and found["centre"] is None
    assert [a["names"] for a in found["areas"]] == [["Kingsmead"], ["Oldbridge"]]


def test_one_distance_round_two_places_is_centred_between_them():
    found = data({"moves": "business", "names": ["Kingsmead", "Oldbridge"], "km": 30})
    assert found["site"] is None and found["centre"] == {"lat": 51.7, "lng": -0.5}


def test_the_printed_map_draws_every_area():
    from packs.market_research_next.print.adapter import _Build

    found = data({"moves": "customer", "names": ["Kingsmead"], "km": 3},
                 {"moves": "customer", "names": ["Oldbridge"], "km": 3})
    build = _Build.__new__(_Build)
    build.result = {"competitor_count": {"data": found},
                    "site_map": {"data": {"available": True, "features": [{"x": 1}]}}}
    assert [r["radius_km"] for r in build._map()["rings"]] == [3.0, 3.0]
