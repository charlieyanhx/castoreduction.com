"""Local competitor count from Google Places (method adapted from local-competitor-map, Apache-2.0).

One text search for "<category> in <location>" returns what a customer standing in that
place would find. Google's order is kept because it is the order a customer sees; closed
venues are dropped because they compete with nobody. The section applies only to a venture
that serves people in person somewhere; an online business has no local count.

Google's text search also returns neighbours of other trades: "specialty coffee shop in NW
23rd Avenue" brought back a dessert restaurant, bakeries and a chocolate shop (live,
2026-10-30), which every later section then repeated as "20 direct competitors". Only places
whose Google type shares a word with the category (or a listed alias: a cafe is a coffee
place) are counted; the rest are listed as other nearby places. When no type matches at
all, Google's matching stands and every place counts. A search returns 20 places a page;
pages are followed up to MAX_PAGES, and a search stopped with more to come is a floor.
"""
from __future__ import annotations

import math
import os
import re
from typing import Any

from . import base, service_area

KEY = "competitor_count"
LABEL = "Local competitor count"
URL = "https://places.googleapis.com/v1/places:searchText"
FIELD_MASK = ",".join(f"places.{name}" for name in (
    "id", "displayName", "formattedAddress", "rating", "userRatingCount", "priceLevel",
    "businessStatus", "primaryType", "websiteUri", "location")) + ",nextPageToken"
MAX_RESULTS = 20
MAX_PAGES = 3
#: Later pages drift across town; a competitor is within this distance of the search area's
#: centre (the median position of the first five places Google ranked), about a 20-minute
#: walk. A place Google gave no position stays in.
RADIUS_M = 1600
#: A service area the founder states replaces the default, within these bounds (metres).
STATED_RADIUS_BOUNDS = (800, 40_000)
#: At most this many rivals the founder named are looked up by name.
NAMED_LOOKUPS = 4
_NAME_SPLIT = re.compile(r",|;|/|\band\b|\bor\b|\n", re.I)
#: A Google type word that also names these category words. Types are snake_case words
#: (coffee_shop, hair_salon); a cafe is where coffee and tea are sold.
_TYPE_ALIASES = {"cafe": {"coffee", "espresso", "tea", "cafe", "cafes"},
                 "salon": {"hair", "nail", "beauty", "barber"},
                 "gym": {"fitness", "gym", "yoga", "pilates", "training"}}
#: Google type words too broad to name a trade: a bookshop typed "store" is no coffee shop.
_BROAD = frozenset({"store", "shop", "establishment", "point", "of", "interest"})
PRICE_LEVELS = {"PRICE_LEVEL_FREE": 0, "PRICE_LEVEL_INEXPENSIVE": 1, "PRICE_LEVEL_MODERATE": 2,
                "PRICE_LEVEL_EXPENSIVE": 3, "PRICE_LEVEL_VERY_EXPENSIVE": 4}
CATEGORY_WORDS = 6
LOCATION_CHARS = 80

# "Online shop" names a channel, not a counter, so shop and store prove nothing either way.
_ONLINE = re.compile(r"\b(online|remote(ly)?|virtual(ly)?|web(site)?|internet|digital|app|saas|"
                     r"software|download|ship(s|ped|ping)?|mail(ed)?)\b", re.I)
_IN_PERSON = re.compile(r"\b(in[- ]person|on[- ]?site|face[- ]to[- ]face|walk(ed|ing)?|visit(s|ed)?|"
                        r"mix(ed)?|hybrid|both|physical(ly)?|venue|door)\b", re.I)
# The product phrase stops where it starts describing place, audience or mechanism.
_CLAUSE_END = re.compile(r"\s(?:on|in|at|near|for|where|that|which|who|with|to|serving|"
                         r"offering|located|based|connecting|matching|linking|helping|"
                         r"letting|enabling|allowing|via|through|using|offered|delivered|"
                         r"sold)\s", re.I)
#: Where a sentence about the business stops describing who it serves.
_TAIL_END = re.compile(r"\s(?:featuring|including|offering|providing|plus)\s", re.I)
_LAST_PARTY = re.compile(r"\s(?:with|to)\s", re.I)
#: How founders open a geography answer: "Launching in", "Only", "Based in".
_PLACE_LEAD = re.compile(r"^(?:(?:launching|starting|based|operating|located|opening|serving|"
                         r"initially|only|just|primarily|mainly)\s+(?:(?:in|on|at|around)\s+)?)+",
                         re.I)
#: Google types that are places, never businesses that could compete.
_NOT_A_BUSINESS = frozenset({"park", "city_park", "national_park", "neighborhood", "locality",
                             "sublocality", "political", "route"})
_SENTENCE_END = re.compile(r"[.;:()]|\s-\s")
_ARTICLE = frozenset({"a", "an", "the", "our", "my"})
# How the venture is run, not what it is: dropped so the search names the business.
_QUALIFIERS = frozenset({"single-site", "multi-site", "in-person", "online", "online-only",
                         "mobile", "local", "small", "new", "independent", "provisional",
                         "subscription"})
# Container nouns that say nothing a map search can use on their own.
_GENERIC = frozenset({"app", "platform", "tool", "service", "marketplace", "website", "site",
                      "business", "company", "startup", "product", "solution", "software"})
#: Where "booking local dog walkers online for in-person walks" stops naming the trade.
_AFTER_THE_PARTY = re.compile(r"\s(?:for|in|at|online)\s", re.I)
#: "dog owners book local walkers": the trade is the owners' word plus what they book.
_OWNERS_BOOK = re.compile(r"^(\S+)\s+(?:owners|users|customers|people|parents|residents)\s+\S+\s+"
                          r"(.+)$", re.I)
_FILLER = frozenset({"a", "an", "the", "and", "or", "of", "to", "in", "on", "at", "local",
                     "nearby", "their", "own", "more", "be", "is", "are", "can", "get"})


# --------------------------------------------------------------------------- inputs
def _text(context: dict, name: str) -> str | None:
    """An attribute's text; a typed slot renders as its value."""
    value = base.attribute(context, name).get("value")
    if isinstance(value, dict):
        value = value.get("value")
    return value.strip() if isinstance(value, str) and value.strip() else None


def category_phrase(context: dict) -> str | None:
    """The venture's category as a short noun phrase, from the product attribute.

    Deterministic on purpose: take the first sentence, stop at the first word that begins
    a place, audience or mechanism ("on", "for", "where"), drop articles and delivery
    qualifiers ("single-site", "in-person") and keep the last six words, where an English
    noun phrase keeps its noun. "Single-site, in-person specialty coffee shop on NW 23rd
    Avenue" -> "specialty coffee shop". When only a container noun is left ("An app where
    dog owners book local dog walkers"), the last two content words of the clause that
    follows name the business instead: "dog walkers". No model is asked, so the same
    brief always searches the same words.
    """
    # What the business sells, as the survey's record has it, comes first: the rule below
    # cut "made to measure curtains online store" to "made" (2026-12-08).
    from .. import reach

    sells = reach.of(context).sells
    if sells:
        return sells
    product = _text(context, "product")
    if not product:
        return None
    sentence = _SENTENCE_END.split(product, maxsplit=1)[0].replace(",", " ").replace("/", " ")
    parts = _CLAUSE_END.split(f" {sentence} ", maxsplit=1)
    words = [w for w in parts[0].split()
             if w.lower() not in _ARTICLE and w.lower() not in _QUALIFIERS][-CATEGORY_WORDS:]
    if all(w.lower() in _GENERIC for w in words) and len(parts) > 1:
        tail = _LAST_PARTY.split(_TAIL_END.split(parts[1], maxsplit=1)[0])[-1].strip()
        tail = _AFTER_THE_PARTY.split(tail, maxsplit=1)[0]
        owners = _OWNERS_BOOK.match(tail)
        content = [w for w in (owners.group(2) if owners else tail).split()
                   if w.lower() not in _FILLER]
        if owners and owners.group(1).lower() not in (w.lower() for w in content):
            content.insert(0, owners.group(1))
        words = content[-2:] or words
    return " ".join(words).replace("-", " ") or None


def _near(context: dict) -> tuple:
    """The ways in the survey's record whose rivals have to be near, when it has a record."""
    from .. import reach

    return reach.of(context).near()


def location_phrase(context: dict) -> str | None:
    """Where the business's customers are, as a place to search round: from the survey's
    record when it has one. Without one, the first clause of the geography attribute, else
    of the survey's geography answer: that put "One shop in Stroud and one in Cirencester"
    into a map search (2026-12-08)."""
    from .. import reach

    found = reach.of(context)
    if found.known():
        return reach.place_text(found.near() or found.places())
    text = _text(context, "geography") or base.intake_facts(context).get("geography")
    if not text:
        return None
    # A planner's remark in brackets is not the place: "Clifton, Bristol (hotel pool venue;
    # the catchment area is not defined)" was cut at its semicolon and could not be
    # geocoded (2026-11-19).
    text = re.sub(r"\s*\([^)]*\)?", "", text.strip())
    first = re.split(r"[.;\n]", text, maxsplit=1)[0].strip(" ,")
    return _PLACE_LEAD.sub("", first)[:LOCATION_CHARS].strip() or None


def stated_radius_m(context: dict) -> int | None:
    """The service area the founder stated ("a 4-mile radius", "within 10 km"), in metres.

    The search counted rivals within 1.6 km whatever the venture covered: a van serving
    north Leeds within 4 miles was measured as a cafe (2026-11-20 beta review)."""
    said = _radius_said(context)
    if not said:
        return None
    low, high = STATED_RADIUS_BOUNDS
    return int(min(high, max(low, said[0])))


def _radius_said(context: dict) -> tuple[float, str] | None:
    """The stated distance in metres and its unit: the record's, when the survey has one."""
    from .. import reach

    found = reach.of(context)
    if found.known():
        far = reach.farthest(found.near() or found.places())
        return (far.km * 1000, far.unit) if far else None
    return service_area.radius_said(_geography(context))


def stated_unit(context: dict) -> str:
    """"mi" when the founder gave the service area in miles, else "km"."""
    said = _radius_said(context)
    return said[1] if said else "km"


def _geography(context: dict) -> str:
    """The founder's own area answer first, then the planner's reading of it."""
    return " ".join(filter(None, (base.intake_facts(context).get("geography"), _text(context, "geography"))))


def distance(km: float, unit: str = "km") -> str:
    """A distance in the founder's own unit: "15 miles" read back as "24.1 km" in a report
    for an Austin firm (2026-11-25)."""
    if unit == "mi":
        miles = round(km / 1.60934, 1)
        return f"{miles:g} mile{'' if miles == 1 else 's'}"
    return f"{round(km, 1):g} km"


def named_rivals(context: dict) -> list[str]:
    """The rivals the founder named, as names to look up; at most NAMED_LOOKUPS."""
    text = _text(context, "named_competitors") or base.intake_facts(context).get("named_competitors") or ""
    names = []
    for part in _NAME_SPLIT.split(str(text)):
        name = re.split(r"\s(?:two|three|a few|\d+)\s+(?:blocks?|minutes?|miles?)\b", part.strip(" .'\""), flags=re.I)[0].strip()
        if 2 <= len(name) <= 60 and name.casefold() not in {n.casefold() for n in names}:
            names.append(name)
    return names[:NAMED_LOOKUPS]


def businesses(places: list[dict], location: str) -> list[dict]:
    """Without parks and the like, or a result that is only the searched place's name."""
    area = location.casefold()
    return [p for p in places if p.get("category") not in _NOT_A_BUSINESS
            and p["name"].casefold() not in area]


def _delivery_mode(context: dict) -> str:
    return " ".join(filter(None, (base.intake_facts(context).get("delivery_mode"),
                                  _text(context, "delivery_mode"))))


def inapplicable(decided: dict) -> str | None:
    """A reason when a count of sellers nearby means nothing: nobody travels for the sale,
    or there is no place at all.

    From the survey's record when it has one (reach.py). The lists of words below decide
    only where there is none, a stored report or a brief given to a script: they read "no
    physical shop" and "we never visit customers" as in person, and gave an online business
    a map search (2026-12-08)."""
    from .. import reach

    found = reach.of(decided)
    if found.known():
        if found.near_rivals():
            return None
        return ("Nobody has to travel for this sale, so there is no count of sellers nearby: "
                "its rivals are looked for where they can be found, not on a map.")
    mode = _delivery_mode(decided)
    if mode and _ONLINE.search(mode) and not _IN_PERSON.search(mode):
        return "The venture is delivered online only, so there is no local competitor count."
    if not location_phrase(decided):
        return "The venture names no location, so there is no local area to count."
    return None


# --------------------------------------------------------------------------- parsing
def parse_places(payload: Any) -> tuple[list[dict], int]:
    """Open competitors in Google's order, ranked 1..n, and how many places Google returned."""
    if not isinstance(payload, dict):
        raise base.AnalysisError("Google Places returned an unexpected shape")
    places = payload.get("places") or []
    if not isinstance(places, list):
        raise base.AnalysisError("Google Places returned an unexpected shape")
    competitors = []
    for place in places:
        if not isinstance(place, dict) or place.get("businessStatus") == "CLOSED_PERMANENTLY":
            continue
        display = place.get("displayName")
        name = display.get("text") if isinstance(display, dict) else None
        if not isinstance(name, str) or not name.strip():
            continue
        reviews = base.finite_number(place.get("userRatingCount"))
        spot = place.get("location") if isinstance(place.get("location"), dict) else {}
        competitors.append({
            "rank": len(competitors) + 1, "name": name.strip(),
            "address": _str(place.get("formattedAddress")),
            "rating": base.finite_number(place.get("rating")),
            "reviews": int(reviews) if reviews is not None else None,
            "price_level": PRICE_LEVELS.get(place.get("priceLevel")),
            "status": _str(place.get("businessStatus")),
            "category": _str(place.get("primaryType")),
            "website": _str(place.get("websiteUri")),
            "lat": base.finite_number(spot.get("latitude")),
            "lng": base.finite_number(spot.get("longitude")),
        })
    return competitors, len(places)


def _str(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _stem(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def same_trade(category: str, places: list[dict]) -> tuple[list[dict], list[dict]]:
    """Split places into the category's trade and others by Google type; re-rank both.

    A type matches on its specific words only (chocolate_shop on "chocolate"), so a broad
    word like store or shop never decides a trade.
    """
    words = {_stem(w) for w in re.findall(r"[a-z]+", category.lower())}
    trade = {w for w in words if w not in _BROAD and w not in _GENERIC}

    def typed(place: dict) -> bool:
        parts = [p for p in (place.get("category") or "").lower().split("_") if p and p not in _BROAD]
        return any(_stem(p) in words or words & _TYPE_ALIASES.get(p, set()) for p in parts)

    def named(place: dict) -> bool:
        return bool({_stem(w) for w in re.findall(r"[a-z]+", str(place.get("name") or "").lower())}
                    & trade)

    if not any(typed(p) for p in places):
        # No type names the trade, so nothing can tell its businesses apart: keep them all.
        return ([{**p, "rank": n} for n, p in enumerate(places, start=1)], [])
    # Types decide; a business named for its trade is in it whatever broad type it was given,
    # and a rival the founder named is theirs to compare with whatever Google calls it.
    direct = [p for p in places if typed(p) or named(p) or p.get("named")]
    other = [p for p in places if not (typed(p) or named(p) or p.get("named"))]
    return ([{**p, "rank": n} for n, p in enumerate(direct, start=1)],
            [{**p, "rank": n} for n, p in enumerate(other, start=1)])


def _distance_m(a: dict, b: tuple[float, float]) -> float:
    lat1, lng1, lat2, lng2 = map(math.radians, (a["lat"], a["lng"], b[0], b[1]))
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2)
    return 2 * 6_371_000 * math.asin(math.sqrt(h))


def local(places: list[dict], radius_m: float = RADIUS_M) -> tuple[list[dict], int, tuple[float, float] | None]:
    """Places once each (pages overlap), within RADIUS_M of the search area's centre, and
    that centre: kept so a map can draw the radius where it was measured (2026-11-20: the
    saved runs could not rebuild it, rivals and other places being ranked apart)."""
    seen, unique = set(), []
    for p in places:
        key = (p["name"].lower(), (p.get("address") or "").lower())
        if key not in seen:
            seen.add(key)
            unique.append(p)
    placed = [p for p in unique[:5] if p.get("lat") is not None and p.get("lng") is not None]
    if not placed:
        return unique, 0, None
    centre = (base.median(p["lat"] for p in placed), base.median(p["lng"] for p in placed))
    near = [p for p in unique if p.get("lat") is None or p.get("lng") is None or p.get("named")
            or _distance_m(p, centre) <= radius_m]
    return near, len(unique) - len(near), centre


def summarize(competitors: list[dict]) -> dict:
    levels = [c["price_level"] for c in competitors if c["price_level"] is not None]
    return {"count": len(competitors),
            "median_rating": base.median(c["rating"] for c in competitors),
            "median_price_level": base.median(levels),
            "price_level_counts": {str(n): levels.count(n) for n in range(5)}}


# --------------------------------------------------------------------------- produce
def _unavailable(query: str | None, location: str | None, reason: str) -> dict:
    data = {"available": False, "query": query, "location": location, "competitors": [],
            "other_places": [], "count": None, "count_is_floor": False, "farther_away": 0,
            "median_rating": None, "median_price_level": None,
            "price_level_counts": {str(n): 0 for n in range(5)}}
    return base.envelope(LABEL, f"No local competitor count was made. {reason}",
                         data=data, uncertainties=[reason], status="partial")


def produce(context: dict, *, model=None, session=None, env=None, now=None) -> dict:
    """Search Places once. No key, no inputs, or a failed call is a partial section: the
    count is an optional enrichment, and failing it would send every section that reads
    it back through correction rounds for an outside fault they cannot repair."""
    env = os.environ if env is None else env
    category, location = category_phrase(context), location_phrase(context)
    query = f"{category} in {location}" if category and location else None
    if not query:
        missing = "category (product)" if not category else "location (geography)"
        return _unavailable(None, location, f"The venture's {missing} is not known.")
    key = (env.get("GOOGLE_MAPS_API_KEY") or "").strip()
    if not key:
        return _unavailable(query, location, "The Google Places key is not configured, "
                            "so no local search was made.")
    places, more, token = [], False, None
    try:
        for _ in range(MAX_PAGES):
            body = {"textQuery": query, "pageSize": MAX_RESULTS, "languageCode": "en"}
            if token:
                body["pageToken"] = token
            payload = base.http_json(
                "POST", URL, session=session,
                headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": FIELD_MASK,
                         "Content-Type": "application/json"}, json_body=body)
            found, _ = parse_places(payload)
            places.extend(found)
            token = payload.get("nextPageToken")
            more = isinstance(token, str) and bool(token)
            if not more:
                break
    except base.AnalysisError as exc:
        if not places:
            # The message names only the host and status, never the provider's body.
            return _unavailable(query, location, f"The Google Places search failed: {exc}.")
        more = True     # a later page failed: what was read is a floor
    looked_up = _named(places, named_rivals(context), location, key, session)
    radius = stated_radius_m(context) or RADIUS_M
    places, farther, centre = local(places + looked_up, radius)
    # A rival the founder named is looked up wherever it is, so one beyond the area is told
    # apart: counted "within 15 miles", a shop 23 miles off made the count wrong (2026-12-01).
    outside = [p for p in places if p.get("named") and centre and p.get("lat") is not None
               and p.get("lng") is not None and _distance_m(p, centre) > radius]
    places = [p for p in places if not any(p is o for o in outside)]
    competitors, other = same_trade(category, businesses(places, location))
    stats = summarize(competitors)
    data = {"available": True, "query": query, "location": location,
            "competitors": competitors, "other_places": other, "count_is_floor": more,
            "farther_away": farther, "radius_km": radius / 1000, "distance_unit": stated_unit(context),
            "radius_stated": radius != RADIUS_M,
            "named_found": [p["name"] for p in looked_up if not any(p is o for o in outside)],
            "named_outside": [{"name": p["name"], "km": round(_distance_m(p, centre) / 1000, 1)}
                              for p in outside], **stats,
            "centre": {"lat": round(centre[0], 6), "lng": round(centre[1], 6)} if centre else None,
            "site": site(location, key, session)}
    return base.envelope(LABEL, _narrative(data), data=data, status="completed",
                         findings=_findings(data), assumptions=_assumptions(),
                         uncertainties=_uncertainties(data),
                         metrics={"count": stats["count"], "count_is_floor": more,
                                  "median_rating": stats["median_rating"],
                                  "median_price_level": stats["median_price_level"]})


def _named(places: list[dict], names: list[str], location: str, key: str, session=None) -> list[dict]:
    """Each rival the founder named that the search did not find, looked up by name near the
    venture's location (one call each; a failed call skips that name)."""
    have = [p["name"].casefold() for p in places]
    found = []
    for name in names:
        want = name.casefold()
        if any(want in h or h in want for h in have):
            continue
        try:
            payload = base.http_json(
                "POST", URL, session=session,
                headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": FIELD_MASK,
                         "Content-Type": "application/json"},
                json_body={"textQuery": f"{name} {location}", "pageSize": 3, "languageCode": "en"})
            hits, _ = parse_places(payload)
        except base.AnalysisError:
            continue
        hit = next((h for h in hits if is_named(name, h["name"]) and _a_business(h)), None)
        if hit:
            found.append({**hit, "named": True})
            have.append(hit["name"].casefold())
    return found


#: Google's types for a place that is somewhere, not someone: a founder who says "the
#: barbers on Bondgate" has named a street, and the street was counted as a rival (2026-12-01).
_SOMEWHERE = frozenset({"route", "street_address", "sublocality", "postal_code", "political",
                        "intersection", "premise", "plus_code", "geocode", "town_square",
                        "administrative_area_level_1", "administrative_area_level_2",
                        "administrative_area_level_3", "country"})


def _a_business(place: dict) -> bool:
    return bool(place.get("category")) and place["category"] not in _NOT_A_BUSINESS | _SOMEWHERE


_NAME_FILLER = frozenset({"the", "and", "of", "ltd", "llc", "inc", "co", "company", "limited"})


def _name_words(name: str) -> set[str]:
    return {_stem(w) for w in re.findall(r"[a-z0-9]+", name.casefold().replace("'s", ""))
            if len(w) > 1 and w not in _NAME_FILLER}


def is_named(said: str, listed: str) -> bool:
    """Whether a listing is the business the founder named: it carries every word of the
    name they gave. Google answers a name search with its nearest guess, so the first hit
    was taken for the rival; a gift shop was counted for a named dog business (2026-12-01)."""
    words = _name_words(said)
    return bool(words) and words <= _name_words(listed)


#: A location that names several areas: no single point stands for the site.
_SEVERAL = re.compile(r"\band\b|[:;&/]", re.I)
SITE_MASK = "places.location,places.formattedAddress,places.types"


def single_place(location: str, formatted: str) -> bool:
    """The brief names one place and Google's match is it. "Mesa and Chandler" or "North Leeds:
    Chapel Allerton, Headingley" name several areas, and on 2026-11-20 Google matched a street
    inside such lists ("Roundhay Pl"), so the match must contain the first named part."""
    if _SEVERAL.search(location):
        return False
    head = [w for w in re.split(r"\W+", location.split(",")[0].lower()) if w][:2]
    return bool(head) and all(w[:3] in formatted.lower() for w in head)


def site(location: str, key: str, session=None) -> dict | None:
    """The founder's stated location as Google Places locates it, when it is one place; one
    call, and None when it names several areas or the call fails (the map then has no pin)."""
    if not location or _SEVERAL.search(location):
        return None
    try:
        payload = base.http_json("POST", URL, session=session,
                                 headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": SITE_MASK,
                                          "Content-Type": "application/json"},
                                 json_body={"textQuery": location, "pageSize": 1, "languageCode": "en"})
    except base.AnalysisError:
        return None
    found = (payload.get("places") or [None])[0] if isinstance(payload, dict) else None
    loc = (found or {}).get("location") or {}
    formatted = str((found or {}).get("formattedAddress") or "")
    if not isinstance(loc.get("latitude"), (int, float)) or not single_place(location, formatted):
        return None
    return {"lat": round(loc["latitude"], 6), "lng": round(loc["longitude"], 6), "formatted": formatted}


def _kinds(places: list[dict]) -> str:
    kinds = sorted({(p.get("category") or "unlabelled place").replace("_", " ")
                    for p in places})
    return ", ".join(kinds[:-1]) + (" and " if len(kinds) > 1 else "") + kinds[-1]


def _narrative(data: dict) -> str:
    count = f'at least {data["count"]}' if data["count_is_floor"] else str(data["count"])
    unit = data.get("distance_unit", "km")
    text = f'Google Places lists {count} open businesses of this kind for "{data["query"]}".'
    if data.get("farther_away"):
        text += (f' {data["farther_away"]} more place{"s" if data["farther_away"] > 1 else ""} '
                 f"farther than {distance(data.get('radius_km', RADIUS_M / 1000), unit)} from the search "
                 "area were left out.")
    if data.get("radius_stated"):
        text += (f" The search covers {distance(data['radius_km'], unit)} around it, the service area the "
                 "founder stated.")
    if data.get("named_found"):
        names = data["named_found"]
        text += (" Looked up by name because the founder named "
                 + ("it" if len(names) == 1 else "them") + ": " + ", ".join(names) + ".")
    if data.get("named_outside"):
        text += " " + _outside_text(data)
    if data["other_places"]:
        n = len(data["other_places"])
        text += (f" The search also returned {n} other place{'s' if n > 1 else ''} "
                 f"({_kinds(data['other_places'])}), which are not counted as competitors.")
    if data["median_rating"] is not None:
        text += f' Their median rating is {data["median_rating"]:.1f}.'
    if data["median_price_level"] is not None:
        text += f' The median price level is {data["median_price_level"]:g} on Google\'s 0 to 4 scale.'
    return text


def _outside_text(data: dict) -> str:
    unit = data.get("distance_unit", "km")
    return " ".join(f"{p['name']}, which the founder named, is {distance(p['km'], unit)} from the "
                    "search area's centre, outside it, and is not counted."
                    for p in data.get("named_outside") or [])


def _findings(data: dict) -> list[str]:
    """What the list shows, said once: how many, the most established, how ratings spread.
    The rows themselves are in the table; three of them restated as findings said nothing
    more (2026-11-23 review of the saved runs)."""
    rivals = data["competitors"]
    if not rivals:
        return []
    radius = distance(data.get("radius_km", RADIUS_M / 1000), data.get("distance_unit", "km"))
    count = f'at least {data["count"]}' if data["count_is_floor"] else str(data["count"])
    told = [f"{count} businesses of this kind within {radius} of the search area."]
    reviewed = [c for c in rivals if c.get("reviews")]
    if reviewed:
        top = max(reviewed, key=lambda c: c["reviews"])
        told.append(f'The most reviewed is {top["name"]}, with {top["reviews"]:,} reviews.')
    ratings = [c["rating"] for c in rivals if c.get("rating") is not None]
    if len(ratings) >= 2:
        told.append(f"Ratings run from {min(ratings):.1f} to {max(ratings):.1f}.")
    return told


def _assumptions() -> list[str]:
    return ["Google's text search decides which places match the category; its order is kept.",
            "A place counts when its Google type matches the category; other trades the "
            "search returned are listed apart.",
            "Permanently closed places are left out of the count."]


def _uncertainties(data: dict) -> list[str]:
    notes = []
    if data["count_is_floor"]:
        notes.append(f"Google had more results than the {MAX_PAGES * MAX_RESULTS} places read, "
                     "so the real number of competitors is higher.")
    if not data["competitors"]:
        notes.append("No open place matched; the category wording may not match how Google "
                     "labels these businesses.")
    return notes


# --------------------------------------------------------------------------- data
def validate_data(data: dict) -> None:
    if not isinstance(data, dict) or not isinstance(data.get("available"), bool):
        raise ValueError("competitor_count data needs an available flag")
    if not isinstance(data.get("competitors"), list):
        raise ValueError("competitor_count data needs a competitors list")
    counts = data.get("price_level_counts")
    if not isinstance(counts, dict) or set(counts) != {str(n) for n in range(5)}:
        raise ValueError("price_level_counts must count levels 0 to 4")
    for rank, item in enumerate(data["competitors"], start=1):
        if not isinstance(item, dict) or item.get("rank") != rank:
            raise ValueError("competitors must be ranked 1..n in order")
        if not isinstance(item.get("name"), str) or not item["name"].strip():
            raise ValueError("every competitor needs a name")
        if item.get("price_level") not in (None, 0, 1, 2, 3, 4):
            raise ValueError("price_level must be 0 to 4 or null")
    if not isinstance(data.get("other_places", []), list):
        raise ValueError("other_places must be a list")
    if not isinstance(data.get("count_is_floor", False), bool):
        raise ValueError("count_is_floor must be true or false")
    for name in ("centre", "site"):
        point = data.get(name)
        if point is not None and not (isinstance(point, dict) and isinstance(point.get("lat"), (int, float))
                                      and isinstance(point.get("lng"), (int, float))):
            raise ValueError(f"{name} must be a point with lat and lng, or null")
    if data["available"]:
        if not isinstance(data.get("query"), str) or data.get("count") != len(data["competitors"]):
            raise ValueError("an available count needs its query and a matching count")
    elif data["competitors"] or data.get("count") is not None:
        raise ValueError("an unavailable count cannot list competitors")


def render_data(data: dict) -> str:
    if not data.get("available"):
        return "<p>No local search was made.</p>"
    level = {None: "", 0: "Free", 1: "$", 2: "$$", 3: "$$$", 4: "$$$$"}

    def rows(places):
        return [(c["rank"], c["name"], c["address"] or "",
                 c["rating"] if c["rating"] is not None else "",
                 c["reviews"] if c["reviews"] is not None else "",
                 level.get(c["price_level"], ""), (c.get("category") or "").replace("_", " "))
                for c in places]

    columns = ("Rank", "Name", "Address", "Rating", "Reviews", "Price", "Google type")
    count = f'at least {data["count"]}' if data.get("count_is_floor") else data["count"]
    html_out = (f'<p>Search: {base.esc(data["query"])}. Competitors of this kind: '
                f'{base.esc(count)}.</p>' + base.render_table(columns, rows(data["competitors"])))
    if data.get("other_places"):
        html_out += ("<p>Other places the search returned, not counted:</p>"
                     + base.render_table(columns, rows(data["other_places"])))
    return html_out
