"""The customers within a local venture's reach, counted in code over the same areas its
sellers are counted in.

Left to a planner, one cafe got its county in one run, a 1.5 km circle in the next and a
single census tract in the one after, so its market size moved with the planner's choice.
The areas are the ones the founder gave (service_area.areas): each way's own distance
round its own places, and a region's own bounds. The count of sellers is made over the
same list, and each figure here keeps the areas it covers so that the two can be told to
match before one is divided by the other (share.py).

Until 2026-12-09 this module drew circles of its own: one round the middle of every place
the business named, whatever the ways; 1.5 km or 3 km where no distance was given; and a
small circle round the middle of a region. A place with no distance now has no count, and
the survey asks how far (reach.unmeasured).

Households are counted over the areas themselves. Firms are published by district and
county, so they are counted in the districts the places are in, and the figure says so
(`over`): it is never divided among sellers counted in a circle.
"""
from __future__ import annotations

import os
from typing import Any

from treadle.execution_limits import charge_tool_call

from . import base, competitor_count, service_area, uk_area, us_business

CENSUS_URL, CENSUS_TITLE = ("https://data.census.gov/",
                            "US Census Bureau, American Community Survey")
BLS_URL, BLS_TITLE = ("https://www.bls.gov/cex/",
                      "US Bureau of Labor Statistics, Consumer Expenditure Survey")
TIGER_URL = ("https://tigerweb.geo.census.gov/arcgis/rest/services/"
             "TIGERweb/Tracts_Blocks/MapServer/0/query")
#: Outside calls one count may make once its places are on the map. A task may make
#: twenty (treadle/execution_limits.py), and the same task then researches the market: a
#: count that took ten calls once left the research too few, and the report stopped
#: (2026-11-23). In the United States the calls are one for each area's tracts, one for
#: each county they lie in and one for the spend; in England and Wales one for the
#: country, one for each page that lists an area's census areas and one for each batch
#: of them the census is asked about. A reach wider than that (about ten counties, or
#: some 2,800 census areas at the widest level) is not a local market, and is not counted.
CALL_BUDGET = 12
#: What a count was made over: the business's own areas, or the districts its places are in.
REACH, DISTRICTS = "reach", "districts"


def applies(context: dict) -> bool:
    """Whether there is an area to count people or firms in: the business has customers in
    a place or a region. Not whether its rivals are near: software sold to the firms of one
    city has people to count there and rivals anywhere (reach.py)."""
    from .. import reach

    return reach.of(context).has_place()


class _NoCount(Exception):
    """A count that could not be made whole, with the reason a reader is given."""


_WIDE = "the area is too wide to be counted as a local market"
_SILENT = "the census did not answer for all of it"
_BY_DISTRICT = "counts of businesses are published by district and county, not for a region"


def figures(context: dict, registry: Any = None, env=None, session=None) -> list[dict]:
    """The figures of `count`, for a caller with no use for its notes."""
    return count(context, registry, env, session)["figures"]


def count(context: dict, registry: Any = None, env=None, session=None) -> dict:
    """{"figures", "notes"}: households in the business's areas and their spend, or the
    firms of its districts, and sentences for the reader on what the count left out or
    why it was not made.

    No figure when the business has no area (no place, or a place with no distance), when
    the country has no area data (coverage.py says so in the report), and when any part of
    the count could not be made: a part counted as the whole would understate it in
    silence. A count not made said nothing until 2026-12-09, where the count of sellers
    said why."""
    from .. import coverage, reach

    record = reach.of(context)
    ways = record.places()
    if not ways or coverage.has_area_data(context) is False:
        return {"figures": [], "notes": []}
    on_map = service_area.located(record, ways, os.environ if env is None else env, session)
    spots = on_map["spots"]
    held = service_area.covered(ways, spots, on_map["boxes"], on_map["unlooked"])
    areas = held["areas"]
    if not areas:
        return {"figures": [], "notes": service_area.none_made_said(held, "customers nearby")}
    try:
        found = _counted(context, areas, spots, registry, session)
    except _NoCount as stop:
        return {"figures": [], "notes": [
            f"No count of customers {service_area.said(areas)} was made: {stop}."]}
    made = next((f for f in found if f.get("kind") == "customer_count"), None)
    return {"figures": found, "notes": service_area.left_out_said(
        held, f"the count of {made['unit']} {made['geography']}"
        if made and made.get("over") == REACH else "the count of business sites") if made else []}


def _counted(context: dict, areas: list[dict], spots: dict, registry: Any, session) -> list[dict]:
    if registry is None:
        from ..open_tools import research_tools
        registry = research_tools()

    def call(tool: str, **args: Any) -> dict:
        charge_tool_call()
        evidence = registry[tool].fn(**args)
        return evidence.payload if not evidence.error and isinstance(evidence.payload, dict) else {}

    lat, lng = areas[0]["lat"], areas[0]["lng"]
    uk = uk_area._in_uk_box(lat, lng) and uk_area.country(lat, lng) in uk_area.COVERED
    if _business_buyers(context):
        return _firms(context, areas, spots, uk)
    return _uk(context, areas) if uk else _us(context, areas, call, session)


def _founder_words(context: dict) -> str:
    """The founder's description and survey answers, never a planner's paraphrase: a
    staff range ("offices of 20 to 150 people") filters the count only when they said it."""
    inputs = ((context.get("prep") or {}).get("venture") or {}).get("customer_inputs") or {}
    return " ".join([str(inputs.get("description") or ""),
                     *base.intake_facts(context).values()])


def _business_buyers(context: dict) -> bool:
    """Whether the customers counted should be businesses: every way the business sells
    today is to firms, by the survey's record (reach.py)."""
    from .. import reach

    return reach.sells_to_firms(reach.of(context))


def _span_m(area: dict) -> float:
    """How far an area reaches from its middle, in metres: its distance, or half of a
    region's bounds from corner to corner."""
    if area.get("radius_m"):
        return area["radius_m"]
    south, west, north, east = area["box"]
    return service_area.km_between(south, west, north, east) * 500


def _homes(total: int, areas: list[dict], **source: Any) -> dict:
    where = service_area.said(areas)
    return {"name": f"Households {where}", "kind": "customer_count", "value": total,
            "unit": "households", "geography": where, "retrieved_at": None, "trade_area": True,
            "over": REACH, "areas": service_area.shown(areas), **source}


def _uk(context: dict, areas: list[dict]) -> list[dict]:
    # One level for every area, the coarsest any of them needs, so no area is counted
    # once as an output area and again inside a larger one.
    level = max((uk_area.level_for(_span_m(a)) for a in areas),
                key=[lvl for _, lvl in uk_area.LEVELS].index)
    found, calls = [], 1                          # the call that said which country this is
    for area in areas:
        if calls + 2 > CALL_BUDGET:               # a page for this area and a batch to read it
            raise _NoCount(_WIDE)
        codes = uk_area.areas_in_box(area["box"], level) if area.get("box") \
            else uk_area.output_areas(area["lat"], area["lng"], area["radius_m"], level)
        if not codes:
            raise _NoCount(_SILENT)
        found.append(codes)
        calls += len(codes) // uk_area.PAGE + 1
    codes = service_area.union(found)
    if calls + -(-len(codes) // uk_area.BATCH) > CALL_BUDGET:
        raise _NoCount(_WIDE)
    total = uk_area.households(codes)
    if not total:
        raise _NoCount(_SILENT)
    out = [_homes(total, areas, year=uk_area.CENSUS_YEAR, source_url=uk_area.CENSUS_URL,
                  source_tool="nomis_census_2021_ts041", source_title=uk_area.CENSUS_TITLE)]
    line = uk_area.spend_line(competitor_count.category_phrase(context))
    if line:
        out.append({"name": f"Household spend on {line['covers']}", "kind": "broader_spend",
                    "value": line["annual"], "unit": "GBP per household per year",
                    "geography": "United Kingdom", "year": uk_area.SPEND_YEAR,
                    "source_url": uk_area.SPEND_URL, "source_tool": "ons_family_spending",
                    "source_title": f"{uk_area.SPEND_TITLE}, line {line['code']}",
                    "retrieved_at": None, "trade_area": True})
    return out


def tracts_in_box(box: tuple, session=None) -> list[str] | None:
    """The census tracts a rectangle (south, west, north, east) touches: how a region is
    counted, over the same bounds its sellers are counted in. None when the census could
    not be asked or gave only part of its answer."""
    south, west, north, east = box
    try:                                          # http_json charges the call to the task
        data = base.http_json("GET", TIGER_URL, session=session, timeout=25, params={
            "geometry": f"{west},{south},{east},{north}", "geometryType": "esriGeometryEnvelope",
            "inSR": "4326", "spatialRel": "esriSpatialRelIntersects", "outFields": "GEOID,AREALAND",
            "returnGeometry": "false", "f": "json", "where": "1=1"})
    except base.AnalysisError:
        return None
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit") \
            or not isinstance(data.get("features"), list):
        return None
    geoids = []
    for feature in data["features"]:
        held = (feature.get("attributes") or {}) if isinstance(feature, dict) else {}
        geoid = str(held.get("GEOID") or "").strip()
        if len(geoid) == 11 and (base.finite_number(_number(held.get("AREALAND"))) or 0) > 0:
            geoids.append(geoid)                  # a tract with no land holds no household
    return sorted(set(geoids))


def _number(value: Any) -> float | None:
    try:
        return float(value)                       # the census gives a land area as text or a number
    except (TypeError, ValueError):
        return None


def _us(context: dict, areas: list[dict], call, session=None) -> list[dict]:
    """Households over the census tracts every area touches, one call for each county. A
    circle's tracts come whole or not at all: the census gives up to 100,000 rows to one
    question, more than the tracts there are."""
    found = [tracts_in_box(a["box"], session) if a.get("box")
             else call("tracts_in_catchment", lat=a["lat"], lng=a["lng"],
                       radius_m=a["radius_m"]).get("geoids") for a in areas]
    if not all(found):
        raise _NoCount(_SILENT)
    counties: dict[str, list[str]] = {}
    for geoid in service_area.union(found):
        counties.setdefault(geoid[:5], []).append(geoid)
    if len(areas) + len(counties) + 1 > CALL_BUDGET:
        raise _NoCount(_WIDE)
    total = 0
    for county, tracts in counties.items():
        area = call("acs_income_distribution", state_fips=county[:2], county_fips=county[2:],
                    geoids=tracts)
        if not area.get("households"):
            raise _NoCount(_SILENT)
        total += area["households"]
    return [_homes(total, areas, year=None, source_url=CENSUS_URL,
                   source_tool="acs_income_distribution", source_title=CENSUS_TITLE)] \
        + _us_spend(context, call)


def _firms(context: dict, areas: list[dict], spots: dict, uk: bool) -> list[dict]:
    """Business sites in the districts or counties the places are in, which is how they are
    published. A region's firms are not those of the one district at its middle, so a
    business that sells across a region gets no count here: the research looks for a
    published one."""
    if any(a.get("box") for a in areas):
        raise _NoCount(_BY_DISTRICT)
    points = [spots[n] for a in areas for n in a["names"] if n in spots]
    words = _founder_words(context)
    if uk:
        districts = {d for lat, lng in points if (d := uk_area.district(lat, lng))}
        bands, staff = uk_area.staff_bands(words)
        total = uk_area.business_sites(sorted(code for _, code in districts), bands) \
            if districts else None
        return [_business_count(total, sorted(name for name, _ in districts), staff,
                                "Business sites (local units)", uk_area.BUSINESS_SOURCE,
                                "nomis_uk_business_counts")] if total else []
    counties = {c for lat, lng in points if (c := us_business.county(lat, lng))}
    bands, staff = uk_area.bands_for(uk_area.staff_range(words), us_business.BANDS,
                                     every=us_business.ALL_SIZES)
    total = us_business.establishments(sorted((st, co) for st, co, _ in counties), bands) \
        if counties else None
    return [_business_count(total, sorted(name for _, _, name in counties), staff,
                            "Business sites (establishments)", us_business.SOURCE,
                            "census_county_business_patterns")] if total else []


def _business_count(total: int, names: list[str], staff: str | None, label: str,
                    source: tuple[str, str], tool: str) -> dict:
    where = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    return {"name": label + (f" with {staff}" if staff else "") + f" in {where}",
            "kind": "customer_count", "value": total, "unit": "businesses", "geography": where,
            "year": None, "source_url": source[0], "source_tool": tool,
            "source_title": source[1], "retrieved_at": None, "trade_area": True,
            "over": DISTRICTS}


def _us_spend(context: dict, call) -> list[dict]:
    """What an average US household spends a year on the venture's wider category."""
    spend = call("bls_cex_spend", category=competitor_count.category_phrase(context))
    if not (spend.get("annual_usd") and spend.get("covers")):
        return []
    return [{"name": f"Household spend on {spend['covers']}", "kind": "broader_spend",
             "value": spend["annual_usd"], "unit": "USD per household per year",
             "geography": "United States", "year": None, "source_url": BLS_URL,
             "source_tool": "bls_cex_spend", "source_title": BLS_TITLE,
             "retrieved_at": None, "trade_area": True}]
