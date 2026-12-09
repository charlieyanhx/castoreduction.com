"""A UK venture's trade area from Census 2021 and ONS Family Spending, all HTTP mocked.

A refill shop on Cowbridge Road East in Cardiff, priced in pounds, got "No market size is
computed" because the trade area read only US sources (2026-11-19).
"""
from __future__ import annotations

import csv
import io
from types import SimpleNamespace

import pytest

from packs.market_research_next.analysis import trade_area, uk_area
from test_treadle_no_eval_leak import EVAL_WORDS
from treadle.core import Evidence

CANTON = {"lat": 51.4825593, "lng": -3.210932, "state_fips": None, "county_fips": None,
          "matched_address": "Cowbridge Road East, Canton, Cardiff, Wales, CF5 1NH, United Kingdom"}


def venture(product, place="Cowbridge Road East, Canton, Cardiff", at=None):
    at = at or CANTON
    return {"prep": {"venture": {"attributes": {
        "product": {"value": product, "basis": "customer_stated"},
        "geography": {"value": place, "basis": "customer_stated"},
        "delivery_mode": {"value": "In person.", "basis": "customer_stated"}},
        # How it reaches customers is the survey's typed record (reach.py): the place, how
        # far its customers come from, and where the survey found the place on the map.
        "customer_inputs": {"description": product, "intake": {"facts": {}, "reach": {"ways": [
            {"moves": "customer", "where": "point", "names": [place], "km": 1.5, "source": "ticked"}],
            "country": "GB", "spots": {place: [at["lat"], at["lng"]]}}}}}}}


REFILL = venture("A refill grocer on Cowbridge Road East")


class Registry(dict):
    """The host tools: none is asked on the UK path."""

    def __init__(self, spot=CANTON):
        super().__init__()
        self.asked = []
        for name in ("geocode_address", "tracts_in_catchment", "acs_income_distribution",
                     "bls_cex_spend"):
            self[name] = SimpleNamespace(fn=self._tool(name, spot if name == "geocode_address"
                                                       else {}))

    def _tool(self, name, payload):
        def run(**args):
            self.asked.append(name)
            return Evidence(source=name, category="geo", count=1, payload=payload)
        return run


class Resp:
    def __init__(self, payload=None, text="", status=200):
        self.status_code, self._payload, self.text = status, payload, text

    def json(self):
        if self._payload is None:
            raise ValueError("not json")
        return self._payload


def nomis_csv(values):
    out = io.StringIO()
    writer = csv.writer(out, quoting=csv.QUOTE_NONNUMERIC)
    writer.writerow(["GEOGRAPHY_CODE", "OBS_VALUE"])
    for code, value in values.items():
        writer.writerow([code, value])
    return out.getvalue()


class Web:
    """postcodes.io, the ONS centroid layer and Nomis, answered from memory."""

    def __init__(self, country="Wales", areas=None, households=None, down=(), pages=None):
        self.country, self.down, self.calls = country, set(down), []
        self.areas = areas if areas is not None else ["W00008871", "W00009201", "W00008889"]
        self.households = households if households is not None else {
            "W00008871": 174, "W00009201": 119, "W00008889": 125}
        self.pages = pages

    def __call__(self, method, url, **kwargs):
        params = kwargs.get("params") or {}
        self.calls.append((url, params))
        for host in self.down:
            if host in url:
                return None
        if url.startswith(uk_area.POSTCODES_URL):
            result = [{"country": self.country}] if self.country else None
            return Resp({"status": 200, "result": result})
        if url.startswith(uk_area.CENTROIDS_URL.format(level="OA")):
            if self.pages is not None:
                page = self.pages[int(params.get("resultOffset", 0)) // uk_area.PAGE]
                return Resp({"features": [{"attributes": {"CODE": c}} for c in page],
                             "exceededTransferLimit": page is not self.pages[-1]})
            return Resp({"features": [{"attributes": {"CODE": c}} for c in self.areas]})
        if url.startswith(uk_area.NOMIS_URL):
            asked = params["geography"].split(",")
            return Resp(text=nomis_csv({c: self.households[c] for c in asked
                                        if c in self.households}))
        raise AssertionError(f"unexpected call to {url}")


@pytest.fixture
def web(monkeypatch):
    def install(**kwargs):
        fake = Web(**kwargs)
        monkeypatch.setattr("scrape.http.request", fake)
        return fake
    return install


@pytest.fixture
def charged(monkeypatch):
    count = {"n": 0}

    def charge():
        count["n"] += 1
    monkeypatch.setattr(uk_area, "charge_tool_call", charge)
    monkeypatch.setattr(trade_area, "charge_tool_call", charge)
    return count


def test_a_welsh_venture_gets_census_households_and_ons_spend_in_pounds(web, charged):
    fake = web()
    homes, spend = trade_area.figures(REFILL, registry=Registry())
    assert homes["kind"] == "customer_count" and homes["value"] == 174 + 119 + 125
    assert homes["unit"] == "households" and homes["trade_area"] is True
    assert homes["geography"] == "within 1.5 km of Cowbridge Road East, Canton, Cardiff"
    assert homes["over"] == "reach" and homes["areas"][0]["radius_km"] == 1.5
    assert "Census 2021" in homes["source_title"] and homes["source_url"].startswith("https://")
    assert spend["kind"] == "broader_spend" and spend["trade_area"] is True
    assert spend["unit"] == "GBP per household per year"
    assert spend["geography"] == "United Kingdom"
    assert "Family Spending" in spend["source_title"] and "ons.gov.uk" in spend["source_url"]
    line = uk_area.spend_line("refill grocer")
    assert spend["value"] == pytest.approx(line["weekly"] * 52)
    assert line["covers"] in spend["name"]
    # Each HTTP call is a tool call: postcode, centroids, Nomis. The place was found on
    # the map when the founder reviewed their answers, and is not looked up again.
    assert charged["n"] == len(fake.calls) == 3


def test_the_circle_is_the_distance_the_founder_gave_round_where_the_map_found_the_place(web):
    fake = web()
    trade_area.figures(REFILL, registry=Registry())
    centroids = next(p for u, p in fake.calls
                     if u.startswith(uk_area.CENTROIDS_URL.format(level="OA")))
    assert float(centroids["distance"]) == 1500
    assert centroids["units"] == "esriSRUnit_Meter"
    assert centroids["geometry"] == f"{CANTON['lng']},{CANTON['lat']}"


def test_the_us_census_tools_are_not_asked_for_a_uk_place(web):
    web()
    registry = Registry()
    trade_area.figures(REFILL, registry=registry)
    assert registry.asked == []


def test_the_same_brief_always_asks_the_same_questions(web):
    first = web()
    trade_area.figures(REFILL, registry=Registry())
    second = web()
    trade_area.figures(REFILL, registry=Registry())
    assert first.calls == second.calls


@pytest.mark.parametrize("country", ["Scotland", "Northern Ireland"])
def test_scotland_and_northern_ireland_are_outside_the_census_used(web, country):
    fake = web(country=country)
    assert trade_area.figures(REFILL, registry=Registry()) == []
    assert not any(u.startswith(uk_area.NOMIS_URL) for u, _ in fake.calls)


def test_a_place_with_no_uk_postcode_nearby_has_no_area(web):
    web(country=None)
    assert trade_area.figures(REFILL, registry=Registry()) == []


def test_a_place_far_outside_the_uk_makes_no_uk_call(web):
    fake = web()
    toronto = {"lat": 43.6, "lng": -79.4}
    assert trade_area.figures(venture("A refill grocer", at=toronto), registry=Registry()) == []
    assert fake.calls == []


@pytest.mark.parametrize("host", ["postcodes.io", "arcgis.com", "nomisweb.co.uk"])
def test_any_failed_call_gives_no_area_and_no_error(web, host):
    web(down=[host])
    assert trade_area.figures(REFILL, registry=Registry()) == []


def test_a_household_count_missing_an_area_is_not_given_as_the_whole(web):
    web(households={"W00008871": 174, "W00009201": 119})
    assert trade_area.figures(REFILL, registry=Registry()) == []


def test_a_circle_with_no_output_area_gives_no_area(web):
    web(areas=[])
    assert trade_area.figures(REFILL, registry=Registry()) == []


def test_a_dense_city_circle_is_read_page_by_page(web):
    first = [f"E0{n:07d}" for n in range(uk_area.PAGE)]
    pages = [first, ["E09999999"]]
    fake = web(pages=pages, households={c: 100 for c in first + pages[1]})
    homes, _ = trade_area.figures(REFILL, registry=Registry())
    assert homes["value"] == 100 * (uk_area.PAGE + 1)
    nomis = [p for u, p in fake.calls if u.startswith(uk_area.NOMIS_URL)]
    assert all(len(p["geography"].split(",")) <= uk_area.BATCH for p in nomis)


def test_households_stand_when_the_category_has_no_spend_line(web):
    web()
    figures = trade_area.figures(venture("Bespoke software consultancy"), registry=Registry())
    assert [f["kind"] for f in figures] == ["customer_count"]


@pytest.mark.parametrize("category,code", [
    ("refill grocer", "1"), ("zero waste grocer", "1"), ("neighbourhood restaurant", "11.1"),
    ("cleaning products shop", "5.6.1"), ("soap and toiletries shop", "12.1.3"),
    ("independent cafe", "11.1"), ("hair salon", "12.1.1"), ("barber", "12.1.1"),
    ("wine bar", "11.1.2"), ("bar", "11.1.2"), ("pet shop", "9.3.5"),
    ("veterinary practice", "9.3.5.3"), ("yoga studio", "9.4.1"), ("bookshop", "9.5"),
    ("launderette", "3.1.11"), ("hotel", "11.2"), ("childcare nursery", "12.3")])
def test_a_category_maps_to_the_family_spending_line_that_means_it(category, code):
    assert uk_area.spend_line(category)["code"] == code


# "refill shop" alone could be groceries or cleaning products: no line is better than the
# wrong one (2026-11-19, a shop selling cleaning products and soap was sized as food).
@pytest.mark.parametrize("category", ["software consultancy", "carpentry", "competitive analysis",
                                      "refill shop", "zero waste shop", "", None])
def test_a_category_with_no_line_gets_none(category):
    assert uk_area.spend_line(category) is None


def test_every_line_is_a_real_weekly_figure_with_its_yearly_value():
    for code, line in uk_area.LINES.items():
        assert line["weekly"] > 0 and line["covers"], code
    assert uk_area.spend_line("refill grocer")["annual"] == pytest.approx(
        uk_area.LINES["1"]["weekly"] * 52)
    for word, code in uk_area.WORDS.items():
        assert code in uk_area.LINES, word


def test_the_word_list_names_no_eval_venture():
    text = " ".join(list(uk_area.WORDS) + [line["covers"] for line in uk_area.LINES.values()])
    assert [w for w in EVAL_WORDS if w in text.lower()] == []


@pytest.mark.parametrize("category", ["tool and equipment rental shop", "tool hire", "equipment hire"])
def test_tool_and_equipment_hire_is_the_tools_line(category):
    assert uk_area.spend_line(category)["code"] == "5.5"


@pytest.mark.parametrize("category", ["dog grooming salon", "dog groomer", "cat grooming"])
def test_pet_grooming_is_pet_services_not_hairdressing(category):
    """2026-11-20, live: a dog grooming salon was sized on human hairdressing spend."""
    assert uk_area.spend_line(category)["code"] == "9.3.5.3"
