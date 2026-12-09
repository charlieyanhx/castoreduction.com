"""The customers and spend of a local venture's trade area, worked out in code.

Left to a planner, one cafe got its county in one run, a 1.5 km circle in the next and a
single census tract in the one after, so its market size moved with the planner's choice.
The area is a fixed circle around the venture, and the census counts every tract it
touches, because a single tract swings with how the address happens to be written.
"""
from __future__ import annotations

import re
from typing import Any

from treadle.execution_limits import charge_tool_call

from . import base, competitor_count, service_area, uk_area, us_business

#: About a 20-minute walk, the distance competitor_count already uses for local rivals.
RADIUS_M = 1500
_POSSESSIVE = re.compile(r"^([A-Z][\w .-]*?)'s\s+(.+)$")
_WITHIN = re.compile(r"^(?:the\s+)?(.+?)\s+(?:neighbou?rhoods?|district|area)\s+(?:of|in)\s+(.+)$", re.I)
_AREA_WORD = re.compile(r"\s+(?:neighbou?rhoods?|district|area)\b", re.I)
_ARTICLE = re.compile(r"^the\s+", re.I)
CENSUS_URL, CENSUS_TITLE = ("https://data.census.gov/",
                            "US Census Bureau, American Community Survey")
BLS_URL, BLS_TITLE = ("https://www.bls.gov/cex/",
                      "US Bureau of Labor Statistics, Consumer Expenditure Survey")


def address(location: str) -> str:
    """A founder's way of naming a place, as the geocoder needs it: "Lincoln Park, Chicago"."""
    place = location.strip()
    possessive = _POSSESSIVE.match(place)
    if possessive:
        return _plain_place(f"{possessive.group(2)}, {possessive.group(1)}")
    within = _WITHIN.match(place)
    return _plain_place(f"{within.group(1)}, {within.group(2)}") if within else place


def _plain_place(text: str) -> str:
    return _AREA_WORD.sub("", _ARTICLE.sub("", text)).strip()


def applies(context: dict) -> bool:
    """Whether there is an area to count people or firms in: the business has customers in
    a place or a region. Not whether its rivals are near: software sold to the firms of one
    city has people to count there and rivals anywhere (reach.py)."""
    from .. import reach

    found = reach.of(context)
    return found.has_place() if found.known() else not competitor_count.inapplicable(context)


def figures(context: dict, registry: Any = None) -> list[dict]:
    """Households in the area and their spend; empty when the venture is neither in the
    US nor in England or Wales."""
    if not applies(context):
        return []
    if registry is None:
        from ..open_tools import research_tools
        registry = research_tools()

    def call(tool: str, **args: Any) -> dict:
        charge_tool_call()
        evidence = registry[tool].fn(**args)
        return evidence.payload if not evidence.error and isinstance(evidence.payload, dict) else {}

    from .. import reach

    found = reach.of(context)
    if found.known():
        # The places and the distance of the record, said as the area tools read them.
        location, geography = reach.place_text(found.places()), reach.area_text(found.places())
    else:
        location = competitor_count.location_phrase(context)
        # The founder's own words decide a radius, never a planner's paraphrase of them.
        geography = (base.intake_facts(context).get("geography")
                     or competitor_count._text(context, "geography"))
    if service_area.applies(location, geography) or _business_buyers(context):
        served = _served(context, location, geography, call)
        if served is not None:
            return served
    spot = call("geocode_address", address=address(location))
    place = f"{RADIUS_M / 1000:g} km around {location}"
    if not spot.get("state_fips") or not spot.get("county_fips"):
        # No US county: the UK's own census and spending survey, else the planner looks
        # elsewhere (2026-11-19, a refill shop in Cardiff priced in pounds).
        return uk_area.figures(spot, place, competitor_count.category_phrase(context), RADIUS_M)
    tracts = call("tracts_in_catchment", lat=spot["lat"], lng=spot["lng"], radius_m=RADIUS_M)
    geoids = sorted(tracts.get("geoids") or [])
    if not geoids:
        return []
    area = call("acs_income_distribution", state_fips=spot["state_fips"],
                county_fips=spot["county_fips"], geoids=geoids)
    if not area.get("households"):
        return []
    found = [{"name": f"Households within {RADIUS_M / 1000:g} km", "kind": "customer_count",
              "value": area["households"], "unit": "households", "geography": place,
              "year": None, "source_url": CENSUS_URL, "source_tool": "acs_income_distribution",
              "source_title": CENSUS_TITLE, "retrieved_at": None, "trade_area": True}]
    return found + _us_spend(context, call)


# --------------------------------------------------------------------------- served area
#: Where a customer description's head noun phrase ends: "Offices of 20 to 150 people in
#: central Manchester" -> "Offices of 20 to 150 people".
_HEAD_END = re.compile(r",|\.|;|\b(?:who|that|which|in|while|at|near|across)\b", re.I)


def _founder_words(context: dict) -> str:
    """The founder's description and survey answers, never a planner's paraphrase: a
    staff range ("offices of 20 to 150 people") filters the count only when they said it."""
    inputs = ((context.get("prep") or {}).get("venture") or {}).get("customer_inputs") or {}
    return " ".join([str(inputs.get("description") or ""),
                     *base.intake_facts(context).values()])


def _business_buyers(context: dict) -> bool:
    """Whether the customers counted should be businesses: the head of the customer
    description names organisations ("Offices of 20 to 150 people"). Its hedges do not
    count: "whether employers ever pay" is not who buys (2026-11-20, a bike service)."""
    from .. import reach
    from .pricing import _BUSINESS_BUYERS, _sells_to_businesses

    found = reach.of(context)
    if found.known():
        return reach.sells_to_firms(found)
    target = base.stated(context, "target_customer")
    if not target:
        return _sells_to_businesses(context)
    return bool(_BUSINESS_BUYERS.search(_HEAD_END.split(str(target), maxsplit=1)[0]))


def _served(context: dict, location: str, geography: str | None, call) -> list[dict] | None:
    """The count for an area of several places or a stated radius, and for a venture that
    sells to businesses: households in every circle, or business sites in the council
    areas the places are in. None when the places cannot be found, so the single circle
    is tried as before (2026-11-20)."""
    from .. import reach

    found = reach.of(context)
    if found.known() and found.places():
        # The record's own names and the area they sit in: not a phrase split out again,
        # which read "two towns, and their state" as three places (2026-12-08).
        names = list(dict.fromkeys(n for w in found.places() for n in w.names))[:service_area.MAX_PLACES]
        region = reach.wider(found.places())
    else:
        names, region = service_area.named_places(location)
    spots = service_area.locate(names, region)
    if not spots:
        return None
    if service_area.applies(location, geography):
        radius = service_area.stated_radius_m(geography)
        circles, place = service_area.circles(spots, radius), service_area.describe(spots, radius)
    else:  # one place, reached for a business buyer: the shop's circle
        circles = [{"lat": spots[0]["lat"], "lng": spots[0]["lng"], "radius_m": RADIUS_M}]
        place = f"{RADIUS_M / 1000:g} km around {location}"
    first = spots[0]
    if uk_area._in_uk_box(first["lat"], first["lng"]) and \
            uk_area.country(first["lat"], first["lng"]) in uk_area.COVERED:
        return _uk(context, spots, circles, place)
    return _us(context, spots, circles, place, call)


def _uk(context: dict, spots: list[dict], circles: list[dict], place: str) -> list[dict]:
    if _business_buyers(context):
        districts = {d for s in spots if (d := uk_area.district(s["lat"], s["lng"]))}
        bands, staff = uk_area.staff_bands(_founder_words(context))
        total = uk_area.business_sites(sorted(code for _, code in districts), bands) \
            if districts else None
        if not total:
            return []
        return [_business_count(total, sorted(name for name, _ in districts), staff,
                                "Business sites (local units)", uk_area.BUSINESS_SOURCE,
                                "nomis_uk_business_counts")]
    # One level for every circle, the coarsest any of them needs, so no area is counted
    # once as an output area and again inside a larger one.
    level = max((uk_area.level_for(c["radius_m"]) for c in circles),
                key=[lvl for _, lvl in uk_area.LEVELS].index)
    codes = service_area.union(uk_area.output_areas(c["lat"], c["lng"], c["radius_m"], level)
                               for c in circles)
    total = uk_area.households(codes) if codes else None
    if not total:
        return []
    found = [{"name": f"Households within {place}", "kind": "customer_count",
              "value": total, "unit": "households", "geography": place,
              "year": uk_area.CENSUS_YEAR, "source_url": uk_area.CENSUS_URL,
              "source_tool": "nomis_census_2021_ts041", "source_title": uk_area.CENSUS_TITLE,
              "retrieved_at": None, "trade_area": True}]
    line = uk_area.spend_line(competitor_count.category_phrase(context))
    if line:
        found.append({"name": f"Household spend on {line['covers']}", "kind": "broader_spend",
                      "value": line["annual"], "unit": "GBP per household per year",
                      "geography": "United Kingdom", "year": uk_area.SPEND_YEAR,
                      "source_url": uk_area.SPEND_URL, "source_tool": "ons_family_spending",
                      "source_title": f"{uk_area.SPEND_TITLE}, line {line['code']}",
                      "retrieved_at": None, "trade_area": True})
    return found


def _us(context: dict, spots: list[dict], circles: list[dict], place: str,
        call) -> list[dict] | None:
    """Households over every circle's census tracts, one ACS call per county; for a
    business buyer, establishments in the counties the places are in."""
    if _business_buyers(context):
        return _us_businesses(context, spots)
    geoids = service_area.union(call("tracts_in_catchment", lat=c["lat"], lng=c["lng"],
                                     radius_m=c["radius_m"]).get("geoids") for c in circles)
    if not geoids:
        return None
    counties: dict[str, list[str]] = {}
    for geoid in geoids:
        counties.setdefault(geoid[:5], []).append(geoid)
    total = 0
    for county, tracts in counties.items():
        area = call("acs_income_distribution", state_fips=county[:2], county_fips=county[2:],
                    geoids=tracts)
        if not area.get("households"):
            return None
        total += area["households"]
    found = [{"name": f"Households within {place}", "kind": "customer_count", "value": total,
              "unit": "households", "geography": place, "year": None, "source_url": CENSUS_URL,
              "source_tool": "acs_income_distribution", "source_title": CENSUS_TITLE,
              "retrieved_at": None, "trade_area": True}]
    return found + _us_spend(context, call)


def _us_businesses(context: dict, spots: list[dict]) -> list[dict]:
    counties = {c for s in spots if (c := us_business.county(s["lat"], s["lng"]))}
    bands, staff = uk_area.bands_for(uk_area.staff_range(_founder_words(context)),
                                     us_business.BANDS, every=us_business.ALL_SIZES)
    total = us_business.establishments(sorted((st, co) for st, co, _ in counties), bands) \
        if counties else None
    if not total:
        return []
    return [_business_count(total, sorted(name for _, _, name in counties), staff,
                            "Business sites (establishments)", us_business.SOURCE,
                            "census_county_business_patterns")]


def _business_count(total: int, names: list[str], staff: str | None, label: str,
                    source: tuple[str, str], tool: str) -> dict:
    where = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    return {"name": label + (f" with {staff}" if staff else "") + f" in {where}",
            "kind": "customer_count", "value": total, "unit": "businesses", "geography": where,
            "year": None, "source_url": source[0], "source_tool": tool,
            "source_title": source[1], "retrieved_at": None, "trade_area": True}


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
