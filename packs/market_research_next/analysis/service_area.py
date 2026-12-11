"""Where the customers of each way a business sells are, as areas on the map.

One function says it (`areas`), and both the count of customers (trade_area.py) and the
count of sellers (competitor_count.py) are made over what it returns. Until 2026-12-09
the count of customers drew circles of its own: one for all the ways together, round the
middle of every place named, and for a region a small circle round its middle while the
sellers were counted across the whole of it. Of 22 businesses with a place, the two counts
covered the same area for 12.

An area is what the founder said and nothing else. A distance goes round the middle of
the places it was given for, as far as they said. A region is as wide as the map says it
is. A place with no distance has no area: the survey asks how far (reach.unmeasured), and
the 1.5 km and 3 km circles that stood in for an answer nobody gave are gone.

Each named place is found with Google Places, and what the map offers is held to what is
known about the business (`find`).
"""
from __future__ import annotations

import math
import os
import re
from functools import lru_cache
from typing import Any, Callable

from . import base

URL = "https://places.googleapis.com/v1/places:searchText"
#: The most places looked up: each is one charged search.
MAX_PLACES = 6


def can_locate(env=None) -> bool:
    """Whether there is a map to ask: without its key nothing can be looked up."""
    env = os.environ if env is None else env
    return bool((env.get("GOOGLE_MAPS_API_KEY") or "").strip())


#: What the map is asked for about one place: where it is, what it is, and what it lies in.
FIND_MASK = ("places.location,places.formattedAddress,places.displayName,places.types,"
             "places.addressComponents,places.viewport")
#: Kinds the map gives to somewhere, as against a business that is somewhere.
_AREAS = frozenset({"locality", "sublocality", "neighborhood", "postal_town", "postal_code", "route",
                    "political", "colloquial_area", "administrative_area_level_1",
                    "administrative_area_level_2", "administrative_area_level_3", "country"})


def _area_words(text: str) -> tuple[str, ...]:
    return tuple(re.findall(r"[^\W_]+", text.casefold()))          # letters and digits of any script


@lru_cache(maxsize=None)
def _country_names(code: str) -> frozenset[str]:
    """The other ways a country is written, from the standard locale data and from no list
    kept here: its English name and the codes that stand for it ("UK", "GBR" and "826" for
    GB; "USA" for US). The map gives a country as "United Kingdom" and "GB" only, so
    "Shropshire, UK" and "Halden, Ohio, USA" were refused (2026-12-09)."""
    from babel import Locale
    from babel.core import get_global

    code = code.strip().upper()
    if len(code) != 2:
        return frozenset()
    from babel.languages import get_official_languages

    names = {alias for alias, means in get_global("territory_aliases").items() if list(means) == [code]}
    names.add(Locale("en").territories.get(code, ""))
    # And in the country's own languages: "Deutschland" was refused for Germany (line set,
    # 2026-12-09). Only this country's names: another country's is still refused.
    for language in get_official_languages(code, regional=True):
        try:
            names.add(Locale.parse(language).territories.get(code, ""))
        except Exception:                    # babel holds no data for some languages: skip them
            continue
    return frozenset(names - {""})


def _lies_in(within: str, parts: list) -> bool:
    """Whether the wider area a founder named is made of areas the map says the place is
    in. "Halden, Ohio" is two of them, and so is "Halden Ohio": the words are taken in
    order as whole names of those areas, long or short, with nothing left over. Part of a
    name is not the name. (A paid run, 2026-12-09: a street given with its town and state
    was compared whole with each single area, and refused.)"""
    said = _area_words(within)
    named = {_area_words(str(c.get(k) or "")) for c in parts for k in ("longText", "shortText")}
    named = (named | {_area_words(n) for c in parts if "country" in (c.get("types") or [])
                      for n in _country_names(str(c.get("shortText") or ""))}) - {()}
    reached = {0}
    for start in range(len(said)):
        if start in reached:
            reached.update(start + len(name) for name in named if said[start:start + len(name)] == name)
    return len(said) in reached


def find(place: str, beside: str | None = None, *, within: str | None = None,
         country: str | None = None, area: bool = False, env=None, session=None) -> dict | None:
    """One place's point, found with Google Places, beside the area named when one is.
    None when the map has no such place, or offers one that cannot be it. Raises
    base.AnalysisError when the map could not be asked, which is not the same answer.

    The map answers anything with its best guess, near whoever asked: for a business in
    England, "the old town" came back as a music hall in California, and a string of
    nonsense as a restaurant in Los Angeles (2026-12-08). So what it offers is held to what
    is known. It must be in `country` (a two-letter code, which the search is also sent).
    It must lie in `within`, the wider area the founder named: one or several of the areas
    the map says the place is in, each by its long or short name (`_lies_in`). And with `area`, where a business
    travels to its customers, it must be somewhere and not a business that is somewhere.
    A venue (a market, a pool, a station) counts only inside a wider area: it is the map's
    guess at a name, where a town or a street is what it is.
    Whether the name itself is the one asked for is not decided here, it is reported:
    `named` is False when what the map offers does not carry the words asked for (a
    made-up name given with a real county is matched to something there), and `others`
    lists the other places of that name the map offered that pass the same checks (a town
    name shared by several towns of one country). The founder is asked about both on the
    review page (intake.py); the first answer is still the one returned."""
    env = os.environ if env is None else env
    key = (env.get("GOOGLE_MAPS_API_KEY") or "").strip()
    if not key:
        raise base.AnalysisError("no map key is configured")
    near = beside or within
    query = f"{place}, {near}" if near else place
    boxed = _area_lookup(key, session)
    payload = base.http_json(
        "POST", URL, session=session,
        json_body={"textQuery": query, "pageSize": _OFFERED, **({"regionCode": country} if country else {})},
        headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": FIND_MASK,
                 "Content-Type": "application/json"})
    offered = [p for p in ((payload or {}).get("places") or [] if isinstance(payload, dict) else [])
               if isinstance(p, dict)]
    held = [_held(o, place, country, within, area, boxed) for o in offered]
    # The first answer decides whether there is a place at all. When it passed only by a
    # rectangle, an answer the map lists under the area written comes first: a same-named
    # town over the county line can pass a rectangle.
    if not held or held[0] is None:
        return None
    ranked = [h for h in held if h and "filed" not in h] + [h for h in held if h and "filed" in h]
    first = ranked[0]
    others = []
    for other in ranked[1:]:
        if (other.get("named", True) and other.get("found")
                and other["found"] != first.get("found") and not _inside(other, first.get("box"))
                and other["found"] not in others):
            others.append(other["found"])
    return {**first, **({"others": others} if others and first.get("named", True) else {})}


#: How many answers the map is asked for: the first is the place, the rest show whether the
#: name is one several places carry. One request costs the same for one answer or three.
_OFFERED = 3


def _inside(spot: dict, box: Any) -> bool:
    """Whether a point lies in a rectangle: the map lists a town and its own centre apart."""
    if not box:
        return False
    south, west, north, east = box
    return south <= spot["lat"] <= north and west <= spot["lng"] <= east


def _carries(place: str, top: dict, parts: list) -> bool:
    """Whether what the map offers has the words asked for in it, in its own name or in
    the names of the areas it lies in."""
    shown = top.get("displayName") if isinstance(top.get("displayName"), dict) else {}
    said = set(_area_words(" ".join(
        [str(shown.get("text") or ""), str(top.get("formattedAddress") or "")]
        + [str(c.get(k) or "") for c in parts for k in ("longText", "shortText")])))
    return set(_area_words(place)) <= said


#: The areas a place lies in that tell one town from another of its name, widest last.
_LIES_IN = ("administrative_area_level_2", "administrative_area_level_1", "country")


def _called(top: dict, parts: list, somewhere: bool) -> str:
    """What the map calls its answer, for the founder to check. A business or a venue has
    an address that places it. A town does not: the map calls the Newport in Wales
    "Newport" and nothing more (asked 2026-12-09), which tells a founder in another
    Newport nothing. So a town is given with the county, the nation and the country the
    map puts it in."""
    shown = top.get("displayName") if isinstance(top.get("displayName"), dict) else {}
    name = str(shown.get("text") or "").strip()
    address = str(top.get("formattedAddress") or "").strip()
    if not somewhere or not parts:
        return address or name
    lies = [str(c.get("longText") or "").strip() for kind in _LIES_IN for c in parts
            if kind in (c.get("types") or [])]
    return ", ".join(dict.fromkeys(t for t in [name or address, *lies] if t))


#: The most parts of a wider area looked up on their own, each one more charged search.
_MOST_UNLISTED = 2


#: Wider areas already asked of the map, by their words, the country and roughly where:
#: an area is the same area for every place in it, so one survey or run asks once.
_AREAS_ASKED: dict[tuple[tuple[str, ...], str, float, float], dict | None] = {}
_AREAS_KEPT = 512


def _area_lookup(key: str, session: Any) -> Callable[[str, str, dict], dict | None]:
    """A lookup of a wider area by its own name, at most `_MOST_UNLISTED` new searches for
    one `find`, whatever its three answers need."""
    left = [_MOST_UNLISTED]

    def boxed(part: str, country: str, spot: dict) -> dict | None:
        held = (_area_words(part), country.upper(), round(spot["lat"]), round(spot["lng"]))
        if held in _AREAS_ASKED:
            return _AREAS_ASKED[held]
        if left[0] <= 0:
            return None
        left[0] -= 1
        found = _area(part, country, spot, key, session)
        if len(_AREAS_ASKED) >= _AREAS_KEPT:
            _AREAS_ASKED.clear()
        _AREAS_ASKED[held] = found
        return found
    return boxed


def _area(part: str, country: str, spot: dict, key: str, session: Any) -> dict | None:
    """A wider area the founder named, as the map draws it: its name and its rectangle. Held
    to what is known: it is somewhere and not a business, in the country, and its own name
    is the words the founder wrote, whole. The search leans towards the place, since a name
    several areas carry is answered with the map's one guess. None when the map has no
    such area."""
    payload = base.http_json(
        "POST", URL, session=session,
        json_body={"textQuery": part, "pageSize": _OFFERED, "regionCode": country,
                   "locationBias": {"circle": {"center": {"latitude": spot["lat"], "longitude": spot["lng"]},
                                               "radius": 50000.0}}},
        headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": FIND_MASK, "Content-Type": "application/json"})
    offered = [p for p in ((payload or {}).get("places") or [] if isinstance(payload, dict) else [])
               if isinstance(p, dict)]
    for top in offered:
        parts = [c for c in top.get("addressComponents") or [] if isinstance(c, dict)]
        lies_in = next((str(c.get("shortText") or "").upper() for c in parts
                        if "country" in (c.get("types") or [])), None)
        shown = top.get("displayName") if isinstance(top.get("displayName"), dict) else {}
        name = str(shown.get("text") or "").strip()
        box = _bounds(top.get("viewport"))
        if (_AREAS & set(top.get("types") or []) and lies_in == country.upper() and box
                and _area_words(name) == _area_words(part) and _inside(spot, box)):
            return {"name": name, "box": box}
    return None


def _filed_in(within: str, parts: list, spot: dict, country: str | None, boxed) -> str | None:
    """The wider area the founder named, where the map does not list it for the place: the
    map files a town under its council area ("Telford and Wrekin"), not the county people
    write ("Shropshire"), and a venue within "a town, a county" lists the town alone. Each
    part of the area the map does not list is looked up on its own, and the place must lie
    inside the map's rectangle of it. The names of the areas it was held to, or None.

    A rectangle is wider than the area, so a place just over its edge passes: the founder is
    asked about every place held this way (intake.py, `filed`)."""
    said = [p.strip() for p in within.split(",") if p.strip()]
    missing = [_unlisted(p, parts) for p in said if not _lies_in(p, parts)]
    if not missing or len(missing) > _MOST_UNLISTED or boxed is None or not country:
        return None
    held = []
    for part in missing:
        found = boxed(part, country, spot)
        if not found or not _inside(spot, found["box"]):
            return None
        held.append(found["name"])
    return ", ".join(dict.fromkeys(held))


def _unlisted(part: str, parts: list) -> str:
    """The words of one part the map does not list, the areas it does list taken off the
    end: "Eastshire England" is "Eastshire" when the map lists England."""
    words = part.split()
    for i in range(1, len(words)):
        if _lies_in(" ".join(words[i:]), parts):
            return " ".join(words[:i])
    return part


def _held(top: dict, place: str, country: str | None, within: str | None, area: bool,
          boxed=None) -> dict | None:
    """One of the map's answers, held to what is known; None when it cannot be the place."""
    spot = top.get("location")
    if not (isinstance(spot, dict) and isinstance(spot.get("latitude"), (int, float))):
        return None
    parts = [c for c in top.get("addressComponents") or [] if isinstance(c, dict)]
    lies_in = next((str(c.get("shortText") or "").upper() for c in parts
                    if "country" in (c.get("types") or [])), None)
    if country and lies_in and lies_in != country.upper():
        return None
    somewhere = not top.get("types") or bool(_AREAS & set(top["types"]))
    if area and not somewhere:
        return None
    filed = None
    if within and parts and not _lies_in(within, parts):
        if not isinstance(spot.get("longitude"), (int, float)):
            return None
        point = {"lat": spot["latitude"], "lng": spot["longitude"]}
        filed = _filed_in(within, parts, point, country or lies_in, boxed)
        if filed is None:
            return None
    if not somewhere and not within and (country or parts):
        # A venue with no wider area behind it: in the right country, a string of nonsense
        # still came back as a restaurant near the server.
        return None
    called = _called(top, parts, somewhere)
    return {"name": place, "lat": spot["latitude"], "lng": spot["longitude"],
            # What the map calls it, for the founder to check: nothing here can tell whether
            # it is the place they meant.
            **({"found": called} if called else {}),
            **({} if _carries(place, top, parts) else {"named": False}),
            **({"country": lies_in} if lies_in else {}),
            # The wider area was held by the map's rectangle of it, not by the map's list.
            **({"filed": filed} if filed else {}),
            **({"box": bounds} if (bounds := _bounds(top.get("viewport"))) else {})}


def _bounds(viewport: Any) -> tuple[float, float, float, float] | None:
    """The rectangle the map draws round a place, as (south, west, north, east)."""
    try:
        low, high = viewport["low"], viewport["high"]
        box = (float(low["latitude"]), float(low["longitude"]),
               float(high["latitude"]), float(high["longitude"]))
    except (KeyError, TypeError, ValueError):
        return None
    return box if box[0] < box[2] and all(math.isfinite(v) for v in box) else None


def on_the_map(record: Any, ways: tuple, env=None, session=None) -> tuple[dict, dict]:
    """The points and the bounds of `located`, for a caller with no use for the names
    the map was not asked about."""
    found = located(record, ways, env, session)
    return found["spots"], found["boxes"]


def located(record: Any, ways: tuple, env=None, session=None) -> dict:
    """{"spots", "boxes", "unlooked"}. Where the places of some ways are: a point for each name, and for a region the map's
    own bounds of it. A place the survey already found (the record's spots, and its boxes
    for a region) is not asked for again: each count asked for a region's bounds itself
    until 2026-12-09, twice a run, and one answer failing left the two counts apart. A name with neither a wider area nor a country to hold the map's answer to
    is not looked up, as in the survey: the map offers its best guess for anything.

    `unlooked` names the places the map was never asked about or could not be: nothing to
    hold its answer to, no more lookups left to this count, no key, or a call that failed.
    That is not the answer "there is no such place", and a reader is not told it is."""
    spots, boxes, asked = dict(record.spots), dict(getattr(record, "boxes", None) or {}), 0
    unlooked: list[str] = []
    for way in ways:
        for name in way.names:
            region = way.where == "region"
            if (name in spots and not region) or name in boxes:
                continue
            if asked >= MAX_PLACES or not (way.within or record.country):
                unlooked.append(name)
                continue
            asked += 1
            try:
                found = find(name, within=way.within or None, country=record.country,
                             area=region or way.moves != "customer", env=env, session=session)
            except base.AnalysisError:
                unlooked.append(name)
                continue
            if found:
                spots.setdefault(name, (found["lat"], found["lng"]))
                if region and found.get("box"):
                    boxes[name] = found["box"]
    return {"spots": spots, "boxes": boxes, "unlooked": list(dict.fromkeys(unlooked))}


def areas(ways: Any, spots: Any, boxes: Any = None) -> list[dict]:
    """Where the customers of some ways are, as areas on the map: {"names", "lat", "lng",
    "radius_m", "stated", "unit"}, and "box" for a region.

    Each way has its own. A distance the founder gave goes round the middle of the places
    it was given for, and is used as they said it. Where that circle would not hold the
    places themselves (two towns an hour apart, "within 5 miles"; or one name the map put
    somewhere else), the distance is round each place: a circle over the empty ground
    between them is nobody's area. A region is as wide as the map says it
    is (`boxes`, by name) and has no distance. A place with no distance, a place with no
    point and a region with no bounds are left out: nothing is counted round a name, or
    within a distance nobody gave. The same area given by two ways is one area."""
    ways = [w for w in ways if w.where in ("point", "region")]
    out, seen = [], set()

    def add(area: dict) -> None:
        key = (round(area["lat"], 4), round(area["lng"], 4), area["radius_m"], area.get("box"))
        if key not in seen:
            seen.add(key)
            out.append(area)

    for way in ways:
        found = [(n, spots[n]) for n in way.names if n in (spots or {})]
        if way.where == "region":
            for name in way.names:
                box = (boxes or {}).get(name)
                if box:
                    add({"names": [name], "lat": (box[0] + box[2]) / 2, "lng": (box[1] + box[3]) / 2,
                         "radius_m": None, "stated": True, "unit": way.unit, "box": tuple(box)})
        elif found and way.km:
            lat = sum(p[0] for _, p in found) / len(found)
            lng = sum(p[1] for _, p in found) / len(found)
            held = all(km_between(lat, lng, p[0], p[1]) <= way.km for _, p in found)
            for group in ([found] if held else [[one] for one in found]):
                add({"names": [n for n, _ in group],
                     "lat": sum(p[0] for _, p in group) / len(group),
                     "lng": sum(p[1] for _, p in group) / len(group),
                     "radius_m": round(way.km * 1000), "stated": True, "unit": way.unit})
    return out


def covered(ways: Any, spots: Any, boxes: Any = None, unlooked: Any = ()) -> dict:
    """The areas one count is made over, and the places it leaves out, by why: `unlooked`
    could not be asked of the map (`located`); `unfound` has a distance or is a region and
    is not on the map; `beyond` is past the MAX_PLACES areas one count may search;
    `unasked` is on the survey with no distance. A count names the places it covered, and
    a place dropped without a word read as if it were counted.

    A name is in one list only, the first of those that holds it, and never in any when
    an area of the count covers it by another way."""
    ways = [w for w in ways if w.where in ("point", "region")]
    every = areas(ways, spots, boxes)
    kept = every[:MAX_PLACES]
    said = {n for a in kept for n in a["names"]}
    counted = {n for a in every for n in a["names"]}
    measured = [n for w in ways if w.where == "region" or w.km for n in w.names if n not in counted]

    def names(of) -> list[str]:
        new = list(dict.fromkeys(n for n in of if n not in said))
        said.update(new)
        return new

    out = {"areas": kept}
    out["unlooked"] = names(n for n in measured if n in set(unlooked))
    out["unfound"] = names(measured)
    out["beyond"] = names(n for a in every[MAX_PLACES:] for n in a["names"])
    out["unasked"] = names(n for w in ways if w.where == "point" and not w.km for n in w.names)
    return out


_LEFT_OUT = ("unlooked", "unfound", "unasked", "beyond")


def left_out(held: dict) -> list[str]:
    return [n for key in _LEFT_OUT for n in held.get(key) or []]


def none_made_said(held: dict, what: str) -> list[str]:
    """Sentences for the reader on why no count of `what` ("customers nearby") was made
    at all: every reason, each with the places it is the reason for."""
    out = []
    if held.get("unasked"):
        out.append(f"The survey does not say how far customers are from {_listed(held['unasked'])}, so "
                   f"no count of {what} was made.")
    if held.get("unfound"):
        out.append(f"{_listed(held['unfound'])} could not be placed on the map, so no count of {what} "
                   "was made.")
    if held.get("unlooked"):
        out.append(f"{_listed(held['unlooked'])} could not be looked up on the map, so no count of "
                   f"{what} was made.")
    return out


def left_out_said(held: dict, count: str) -> list[str]:
    """Sentences for the reader on the places a count left out; `count` names the count
    ("this count", "the count of households within 5 km of Stroud")."""
    def are(names: list[str]) -> str:
        return "is" if len(names) == 1 else "are"

    out = []
    if held.get("unlooked"):
        out.append(f"{_listed(held['unlooked'])} could not be looked up on the map and "
                   f"{are(held['unlooked'])} not in {count}.")
    if held.get("unfound"):
        out.append(f"{_listed(held['unfound'])} could not be placed on the map and "
                   f"{are(held['unfound'])} not in {count}.")
    if held.get("unasked"):
        out.append(f"The survey does not say how far customers are from {_listed(held['unasked'])}, so "
                   f"{'it is' if len(held['unasked']) == 1 else 'they are'} not in {count}.")
    if held.get("beyond"):
        # The limit is on areas: one distance round towns far apart is an area for each.
        out.append(f"{count[:1].upper()}{count[1:]} covers {MAX_PLACES} areas at most: "
                   f"{_listed(held['beyond'])} {are(held['beyond'])} not in it.")
    return out


def distance(km: float, unit: str = "km", *, measured: bool = False) -> str:
    """A distance in the founder's own unit: "15 miles" read back as "24.1 km" in a report
    for an Austin firm (2026-11-25). One rule for every distance (`reach.far`)."""
    from .. import reach

    return reach.far(km, unit, measured=measured)


def _listed(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def said(areas: list[dict]) -> str:
    """Where a count was made, to finish "businesses of this kind ..." or "households
    ...": "within 5 miles of Stroud", "across Devon". Each distance in the unit its way
    was given in."""
    circles = [f"within {distance(a['radius_m'] / 1000, a.get('unit') or 'km')} of {_listed(a['names'])}"
               for a in areas if a.get("radius_m")]
    regions = [n for a in areas if not a.get("radius_m") for n in a["names"]]
    parts = circles + ([f"across {_listed(regions)}"] if regions else [])
    return _listed(parts) if parts else ""


def shown(areas: list[dict]) -> list[dict]:
    """The areas as a count keeps them with its result, so that two counts can be told to
    cover the same ground (`same`)."""
    return [{"names": list(a["names"]), "lat": round(a["lat"], 6), "lng": round(a["lng"], 6),
             "radius_km": a["radius_m"] / 1000 if a.get("radius_m") else None,
             "stated": bool(a["stated"]), "region": bool(a.get("box")),
             # The unit the founder gave this area's distance in, so it is said back in it.
             "unit": a.get("unit") if a.get("unit") in ("km", "mi") else "km",
             "km2": round(ground_km2(a), 2)} for a in areas]


def ground_km2(area: dict) -> float:
    """The ground an area covers: a circle's, or a region's rectangle."""
    if area.get("radius_m"):
        return math.pi * (area["radius_m"] / 1000) ** 2
    south, west, north, east = area["box"]
    return km_between(south, west, north, west) * km_between((south + north) / 2, west,
                                                             (south + north) / 2, east)


def same(one: Any, other: Any) -> bool:
    """Whether two counts were made over the same areas, by what each kept (`shown`). A
    count that kept none covered nobody knows what, and is the same as nothing."""
    def keys(listed: Any) -> set | None:
        try:
            return {(round(float(a["lat"]), 4), round(float(a["lng"]), 4),
                     round(float(a["radius_km"]), 3) if a.get("radius_km") else None,
                     tuple(a["names"]) if a.get("region") else None) for a in listed}
        except (KeyError, TypeError, ValueError):
            return None

    first, second = keys(one) if one else None, keys(other) if other else None
    return bool(first) and first == second


def km_between(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    rise = math.radians(lat2 - lat1)
    run = math.radians(lng2 - lng1) * math.cos(math.radians((lat1 + lat2) / 2))
    return 6371 * math.hypot(rise, run)


def rectangle(lat: float, lng: float, radius_m: float) -> tuple[float, float, float, float]:
    """The rectangle that just holds a circle, as (south, west, north, east): the shape the
    map can be held to."""
    rise = math.degrees(radius_m / 6_371_000)
    run = rise / max(0.01, math.cos(math.radians(lat)))
    return (max(-90.0, lat - rise), max(-180.0, lng - run), min(90.0, lat + rise), min(180.0, lng + run))


def union(lists: Any) -> list[str]:
    return sorted({code for codes in lists for code in codes or []})
