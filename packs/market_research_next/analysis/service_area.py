"""The area a venture serves when the founder names several places or a radius.

The trade area was one 1.5 km circle around one geocoded point. A founder who serves
"Mesa and Chandler, east valley Phoenix" or "North Leeds: Chapel Allerton, Headingley,
Roundhay, Horsforth. About a 4 mile radius" got no point at all (the census geocoder
matched neither phrase, and "North Leeds" alone matched a town in Wisconsin), so the
report had no customer count and no market size (2026-11-20, three of six reports).

Each named place is found with Google Places, which read every one of those names
correctly, and places far from the rest are dropped. A stated radius is drawn around the
middle of the named places; without one, each place gets its own circle of
SERVICE_RADIUS_M and the counts are joined without counting an area twice.
"""
from __future__ import annotations

import math
import os
import re
from statistics import median
from typing import Any

from . import base

URL = "https://places.googleapis.com/v1/places:searchText"
FIELD_MASK = "places.location,places.formattedAddress"
#: A van or a visiting service reaches a few kilometres around each place it names.
SERVICE_RADIUS_M = 3000
#: A place this far from the middle of the others is a geocoding mistake, not the area.
MAX_SPREAD_KM = 60
#: The most places looked up: each is one charged search.
MAX_PLACES = 6
_MILE_M = 1609.344
_UNIT = r"(miles?|mi\b|km\b|kilomet(?:re|er)s?)"
#: A radius the founder states as the area served: "a 4 mile radius", "within 5 km", "up to
#: 10 miles", "keep it to about 15 miles", "15 miles from my house". How far a customer
#: travels ("drive about 2 miles") is not one. The last two forms were missed until
#: 2026-12-01, so a report sized its market on 3 km circles while its rivals were counted
#: over the founder's 15 miles.
_RADIUS = re.compile(
    rf"(\d+(?:\.\d+)?)\s*-?\s*{_UNIT}\s*radius|"
    rf"radius of\s*(?:about\s*|around\s*)?(\d+(?:\.\d+)?)\s*{_UNIT}|"
    rf"\b(?:within|up to|cover(?:s|ing)?)\s*(?:about\s*|around\s*|roughly\s*)?"
    rf"(\d+(?:\.\d+)?)\s*{_UNIT}|"
    rf"\b(?:keep|kept|keeping|stay|staying|stick|limit)\w*\s+(?:it\s+|myself\s+|things\s+)?"
    rf"(?:to|within|under)\s*(?:about\s*|around\s*|roughly\s*)?(\d+(?:\.\d+)?)\s*{_UNIT}|"
    rf"(\d+(?:\.\d+)?)\s*-?\s*{_UNIT}\s+(?:from|of|around)\s+(?:my|our|the|home|base|here|where)\b",
    re.I)
#: Words that make an item the region the places sit in, not a place itself.
_REGION = re.compile(r"\b(?:valley|region|county|greater|metro|area|suburbs?|"
                     r"(?:north|south|east|west)(?:ern)?)\b", re.I)
_JOINED = re.compile(r"\s(?:and|&)\s", re.I)
#: An item that is part of an address, not a place of its own.
_ADDRESS_PART = re.compile(
    r"\d|\b(?i:street|st|road|rd|avenue|ave|lane|ln|boulevard|blvd|drive|way|square|"
    r"usa|us|united states|uk|united kingdom|england|wales|scotland|"
    r"alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|"
    r"georgia|hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|maryland|"
    r"massachusetts|michigan|minnesota|mississippi|missouri|montana|nebraska|nevada|"
    r"new hampshire|new jersey|new mexico|new york|north carolina|north dakota|ohio|"
    r"oklahoma|oregon|pennsylvania|rhode island|south carolina|south dakota|tennessee|"
    r"texas|utah|vermont|virginia|washington|west virginia|wisconsin|wyoming)\b|\b[A-Z]{2}\b")
_ITEMS = re.compile(r"\s*(?:,|;|/|\band\b|&)\s*", re.I)


def radius_said(text: str | None) -> tuple[float, str] | None:
    """The radius the founder states as the area served, in metres, and "mi" or "km" as
    they said it; None when none is stated. Every section reads the area this one way."""
    match = _RADIUS.search(text or "")
    if not match:
        return None
    groups = [g for g in match.groups() if g]
    number, unit = float(groups[0]), groups[1].lower()
    miles = unit.startswith("mi")
    return number * (_MILE_M if miles else 1000), "mi" if miles else "km"


def stated_radius_m(text: str | None) -> int | None:
    """A radius the founder states, in metres: "About a 4 mile radius" -> 6437."""
    said = radius_said(text)
    return int(said[0]) if said and 500 <= said[0] <= 50_000 else None


def named_places(location: str) -> tuple[list[str], str | None]:
    """The places a location names and the region they sit in, if it names one.

    "North Leeds: Chapel Allerton, Headingley" -> (["Chapel Allerton", "Headingley"],
    "North Leeds"); "Mesa and Chandler, east valley Phoenix" -> (["Mesa", "Chandler"],
    "east valley Phoenix"); "Manchester city centre, Spinningfields" -> both, no region.
    """
    head, colon, rest = location.partition(":")
    if not colon and not _JOINED.search(location) and not _comma_list(location):
        return [location.strip()], None
    items = [i.strip(" .") for i in _ITEMS.split(rest if colon else location) if i.strip(" .")]
    region = head.strip() if colon else None
    if not colon and len(items) > 1:
        regions = [i for i in items if _REGION.search(i)]
        if regions and len(regions) < len(items):
            region = regions[-1]
            items = [i for i in items if i not in regions]
    return items[:MAX_PLACES], region


def _comma_list(location: str) -> bool:
    """Commas alone list places only with three or more items, none a street, a state or a
    country: "NW 23rd Avenue, Portland, Oregon" and "Canton, Cardiff" are one place each."""
    items = [i.strip(" .") for i in location.split(",") if i.strip(" .")]
    return len(items) >= 3 and not any(_ADDRESS_PART.search(i) for i in items)


def locate(places: list[str], region: str | None, *, env=None, session=None) -> list[dict]:
    """Each place's point, found with Google Places in the region named (or beside the
    first place); places far from the others are dropped. Empty without a key."""
    env = os.environ if env is None else env
    key = (env.get("GOOGLE_MAPS_API_KEY") or "").strip()
    if not key or not places:
        return []
    found = []
    for at, place in enumerate(places):
        beside = region or (places[0] if at else None)
        query = f"{place}, {beside}" if beside else place
        try:
            payload = base.http_json(
                "POST", URL, session=session, json_body={"textQuery": query, "pageSize": 1},
                headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": FIELD_MASK,
                         "Content-Type": "application/json"})
        except base.AnalysisError:
            continue
        top = ((payload or {}).get("places") or [{}])[0] if isinstance(payload, dict) else {}
        spot = top.get("location") if isinstance(top, dict) else None
        if isinstance(spot, dict) and isinstance(spot.get("latitude"), (int, float)):
            found.append({"name": place, "lat": spot["latitude"], "lng": spot["longitude"]})
    return _together(found)


def _together(spots: list[dict]) -> list[dict]:
    if len(spots) < 2:
        return spots
    lat, lng = median(s["lat"] for s in spots), median(s["lng"] for s in spots)
    return [s for s in spots if km_between(s["lat"], s["lng"], lat, lng) <= MAX_SPREAD_KM]


def km_between(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    rise = math.radians(lat2 - lat1)
    run = math.radians(lng2 - lng1) * math.cos(math.radians((lat1 + lat2) / 2))
    return 6371 * math.hypot(rise, run)


def circles(spots: list[dict], radius_m: int | None) -> list[dict]:
    """The circles to count: one stated radius around the middle of the places, or a
    service circle around each place."""
    if radius_m:
        return [{"lat": sum(s["lat"] for s in spots) / len(spots),
                 "lng": sum(s["lng"] for s in spots) / len(spots), "radius_m": radius_m}]
    return [{"lat": s["lat"], "lng": s["lng"], "radius_m": SERVICE_RADIUS_M} for s in spots]


def describe(spots: list[dict], radius_m: int | None) -> str:
    """The area in the reader's words, for the count's geography."""
    names = [s["name"] for s in spots]
    listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    if radius_m:
        miles = radius_m / _MILE_M
        return f"{radius_m / 1000:.1f} km ({miles:.0f} miles) around {listed}"
    return f"{SERVICE_RADIUS_M / 1000:g} km around each of {listed}"


def applies(location: str, geography_text: str | None) -> bool:
    """Whether the founder names several places or a radius: one place keeps the shop's
    1.5 km circle."""
    return len(named_places(location)[0]) > 1 or stated_radius_m(geography_text) is not None


def union(lists: Any) -> list[str]:
    return sorted({code for codes in lists for code in codes or []})
