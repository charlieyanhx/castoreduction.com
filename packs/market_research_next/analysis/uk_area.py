"""Households and household spend around a venture in England or Wales, worked out in code.

The trade area read only US sources (Census ACS and BLS), so a refill shop on Cowbridge
Road East in Cardiff, priced in pounds, got "No market size is computed" (2026-11-19).
This is the same circle from the UK's own statistics: Census 2021 households in every
output area whose population-weighted centroid lies inside it, and what an average UK
household spends a year on the venture's category in ONS Family Spending.

Scotland (census 2022) and Northern Ireland (NISRA) are not in the England and Wales
Census 2021 tables on Nomis, so a venture there gets no area, as before.
"""
from __future__ import annotations

import csv
import io
import re
from typing import Any

from treadle.execution_limits import charge_tool_call

#: Reverse geocoding to the nearest postcode, which names its country. Free, no key.
POSTCODES_URL = "https://api.postcodes.io/postcodes"
#: ONS Geography's 2021 output-area population-weighted centroids (owner ONSGeography).
CENTROIDS_URL = ("https://services-eu1.arcgis.com/6BsumkdKnml1ntNV/arcgis/rest/services/"
                 "2021_{level}_Population_Weighted_Centroid/FeatureServer/0/query")
#: The Census areas a circle is counted in, by its radius. A service area counts in larger
#: areas: a 12 mile circle round three towns held 1,408 output areas, ten charged calls,
#: and with the section's own research it went past the 20 calls a section may make,
#: which stops the whole report (2026-11-23). The same circle is 269 lower layer areas
#: (LSOA, 183,719 households against 183,681) in two calls. Nomis's TS041 takes OA, LSOA
#: and MSOA codes alike.
LEVELS = ((1_500, "OA"), (25_000, "LSOA"), (10**9, "MSOA"))
#: Census 2021 TS041 "Number of households" on Nomis, dataset NM_2059_1. It takes ONS
#: output-area codes as they are (checked 2026-11-19: W00008871 -> 174 households).
NOMIS_URL = "https://www.nomisweb.co.uk/api/v01/dataset/NM_2059_1.data.csv"
CENSUS_URL, CENSUS_TITLE = ("https://www.nomisweb.co.uk/datasets/c2021ts041",
                            "Office for National Statistics, Census 2021, TS041 Number of "
                            "households (England and Wales)")
SPEND_URL = ("https://www.ons.gov.uk/peoplepopulationandcommunity/personalandhouseholdfinances/"
             "expenditure/datasets/familyspendingworkbook1detailedexpenditureandtrends")
SPEND_TITLE = ("Office for National Statistics, Family Spending in the UK, financial year "
               "ending 2025, Workbook 1 Table A1")
#: UK Business Counts, local units by industry and employment size band (NM_141_1): a
#: local unit is one site, such as an office. Checked 2026-11-20: Manchester E08000003,
#: all industries, 2026 -> 29,740 local units.
BUSINESS_URL = "https://www.nomisweb.co.uk/api/v01/dataset/NM_141_1.data.csv"
BUSINESS_SOURCE = ("https://www.nomisweb.co.uk/datasets/idbrlu",
                   "Office for National Statistics, UK Business Counts, local units by "
                   "employment size band (Inter-Departmental Business Register)")
#: The dataset's employment size bands: code -> (fewest, most) staff.
BANDS = {1: (0, 4), 2: (5, 9), 3: (10, 19), 4: (20, 49), 5: (50, 99), 6: (100, 249),
         7: (250, 499), 8: (500, 999), 9: (1000, 10**9)}
_STAFF = re.compile(r"\b(\d{1,4})\s*(?:to|-|–)\s*(\d{1,5})\s*(?:people|staff|employees|workers|"
                    r"desks|seats)\b", re.I)
CENSUS_YEAR, SPEND_YEAR = 2021, 2025
COVERED = frozenset({"England", "Wales"})
#: The layer's maxRecordCount (read 2026-11-19). A 1.5 km circle in Canton, Cardiff holds
#: 102 output areas; inner London can pass 1,000, so the circle is read page by page.
PAGE, MAX_PAGES = 1000, 5
#: Area codes per Nomis call: 400 nine-character codes keep the query near 4 KB.
BATCH = 400
#: Great Britain and Northern Ireland with a margin. postcodes.io decides; this only saves
#: a call for a place that is plainly elsewhere (lat_min, lat_max, lng_min, lng_max).
_UK_BOX = (49.8, 61.0, -8.7, 1.9)
_TIMEOUT_S = 20

#: ONS Family Spending FYE 2025 (April 2024 to March 2025, published June 2026), Workbook 1
#: Table A1 "Detailed expenditure with full-method standard errors", UK, column "Average
#: weekly expenditure all households (£)". Keys are the table's own line numbers; labels
#: follow the table, in COICOP's wording where the table abbreviates. The survey is annual,
#: so the figures are a cited constant, read from workbook1detailedexpenditureandtrends.xlsx
#: (fye2025) on 2026-11-19.
LINES: dict[str, dict[str, Any]] = {
    "1": {"covers": "food and non-alcoholic beverages bought for the home", "weekly": 73.70},
    "2.1": {"covers": "alcoholic beverages bought for the home", "weekly": 9.00},
    "3": {"covers": "clothing and footwear", "weekly": 18.00},
    "3.1.11": {"covers": "dry cleaning, laundry and dyeing", "weekly": 0.20},
    "5.1": {"covers": "furniture and furnishings, carpets and other floor coverings",
            "weekly": 21.70},
    "5.5": {"covers": "tools and equipment for house and garden", "weekly": 2.80},
    "5.6.1": {"covers": "cleaning materials", "weekly": 3.00},
    "5.6.3": {"covers": "domestic services, carpet cleaning and hire or repair of furnishings",
              "weekly": 2.60},
    "6.1": {"covers": "medical products, appliances and equipment", "weekly": 5.60},
    "6.1.2": {"covers": "spectacles, lenses, accessories and repairs", "weekly": 2.30},
    "6.2.1": {"covers": "out-patient medical, optical, dental and auxiliary services",
              "weekly": 5.60},
    "7.2.3": {"covers": "vehicle repairs and servicing", "weekly": 9.60},
    "9.1": {"covers": "audio-visual, photographic and information processing equipment",
            "weekly": 3.90},
    "9.3.1": {"covers": "games, toys and hobbies", "weekly": 2.70},
    "9.3.4": {"covers": "horticultural goods and garden equipment", "weekly": 3.30},
    "9.3.5": {"covers": "pets and pet food", "weekly": 6.80},
    "9.3.5.3": {"covers": "veterinary and other services for pets", "weekly": 2.20},
    "9.4.1": {"covers": "sports admissions, subscriptions, leisure class fees and equipment hire",
              "weekly": 8.80},
    "9.4.2": {"covers": "cinema, theatre and museums", "weekly": 2.50},
    "9.5": {"covers": "newspapers, books and stationery", "weekly": 4.00},
    "10": {"covers": "education", "weekly": 8.70},
    "11.1": {"covers": "catering services: restaurants, cafés, takeaways and canteens",
             "weekly": 34.60},
    "11.1.2": {"covers": "alcoholic beverages bought away from home", "weekly": 6.70},
    "11.2": {"covers": "accommodation services", "weekly": 14.60},
    "12.1": {"covers": "personal care", "weekly": 13.20},
    "12.1.1": {"covers": "hairdressing and beauty treatment", "weekly": 4.40},
    "12.1.3": {"covers": "toiletries and soap", "weekly": 2.60},
    "12.2.1": {"covers": "jewellery, clocks and watches and other personal effects",
               "weekly": 2.20},
    "12.3": {"covers": "nurseries, crèches and child care", "weekly": 2.50},
}

#: What a venture is, by the meaning of its words, to the line its customers' spend is in.
#: Whole words only, the longest naming wins: "wine bar" is alcohol away from home,
#: "barber" is hairdressing, and "pet" never matches "competitive". "Refill" or "zero
#: waste" alone names no line: such a shop may sell groceries or cleaning products, and on
#: 2026-11-19 one selling cleaning products and soap was sized as the household food shop.
WORDS: dict[str, str] = {
    "grocer": "1", "grocery": "1", "greengrocer": "1", "supermarket": "1",
    "convenience store": "1", "bulk food": "1",
    "butcher": "1", "fishmonger": "1", "farm shop": "1", "delicatessen": "1", "deli": "1",
    "bakery": "1", "baker": "1", "health food": "1", "food shop": "1",
    "off licence": "2.1", "bottle shop": "2.1", "wine shop": "2.1", "wine merchant": "2.1",
    "clothing": "3", "clothes": "3", "fashion": "3", "boutique": "3", "apparel": "3",
    "shoe": "3", "footwear": "3",
    "laundry": "3.1.11", "launderette": "3.1.11", "laundrette": "3.1.11",
    "dry cleaner": "3.1.11", "dry cleaning": "3.1.11",
    "furniture": "5.1", "upholstery": "5.1", "carpet": "5.1", "flooring": "5.1",
    "hardware": "5.5", "diy": "5.5", "tool hire": "5.5", "tool rental": "5.5",
    "equipment hire": "5.5", "equipment rental": "5.5",
    "cleaning service": "5.6.3", "cleaner": "5.6.3", "domestic cleaning": "5.6.3",
    "window cleaning": "5.6.3", "gardening service": "5.6.3",
    "pharmacy": "6.1", "chemist": "6.1",
    "optician": "6.1.2", "eyewear": "6.1.2",
    "clinic": "6.2.1", "dentist": "6.2.1", "dental": "6.2.1", "podiatry": "6.2.1",
    "chiropody": "6.2.1", "osteopath": "6.2.1", "chiropractor": "6.2.1",
    "mechanic": "7.2.3", "car repair": "7.2.3", "vehicle repair": "7.2.3",
    "car servicing": "7.2.3",
    "electronics": "9.1", "computer shop": "9.1",
    "toy": "9.3.1", "toy shop": "9.3.1", "hobby": "9.3.1", "board game": "9.3.1",
    "garden centre": "9.3.4", "florist": "9.3.4", "flower shop": "9.3.4",
    "pet": "9.3.5", "pet shop": "9.3.5", "pet supplies": "9.3.5", "pet grooming": "9.3.5",
    "vet": "9.3.5.3", "veterinary": "9.3.5.3", "vet clinic": "9.3.5.3", "pet clinic": "9.3.5.3",
    "dog grooming": "9.3.5.3", "dog groomer": "9.3.5.3", "cat grooming": "9.3.5.3",
    "dog grooming salon": "9.3.5.3", "pet sitting": "9.3.5.3", "dog daycare": "9.3.5.3",
    "gym": "9.4.1", "fitness": "9.4.1", "yoga": "9.4.1", "pilates": "9.4.1",
    "climbing wall": "9.4.1", "martial arts": "9.4.1", "dance class": "9.4.1",
    "leisure centre": "9.4.1", "sports club": "9.4.1", "swimming": "9.4.1",
    "cinema": "9.4.2", "theatre": "9.4.2", "museum": "9.4.2",
    "bookshop": "9.5", "bookstore": "9.5", "stationer": "9.5", "newsagent": "9.5",
    "tutor": "10", "tutoring": "10", "tuition": "10", "language school": "10",
    "cafe": "11.1", "café": "11.1", "restaurant": "11.1", "bistro": "11.1",
    "brasserie": "11.1", "takeaway": "11.1", "take away": "11.1", "pizzeria": "11.1",
    "sandwich": "11.1", "tea room": "11.1", "tearoom": "11.1", "diner": "11.1",
    "canteen": "11.1", "catering": "11.1", "street food": "11.1", "food truck": "11.1",
    "food van": "11.1", "ice cream": "11.1", "dessert": "11.1", "brunch": "11.1",
    "juice bar": "11.1", "smoothie": "11.1", "chip shop": "11.1",
    "pub": "11.1.2", "bar": "11.1.2", "wine bar": "11.1.2", "cocktail": "11.1.2",
    "taproom": "11.1.2",
    "hotel": "11.2", "guest house": "11.2", "bed and breakfast": "11.2", "hostel": "11.2",
    "holiday let": "11.2",
    "cleaning products": "5.6.1", "cleaning supplies": "5.6.1",
    "cosmetics": "12.1", "skincare": "12.1", "toiletries": "12.1.3", "soap": "12.1.3",
    "salon": "12.1.1", "hairdresser": "12.1.1", "barber": "12.1.1", "beauty": "12.1.1",
    "nail": "12.1.1", "spa": "12.1.1", "beautician": "12.1.1", "hair": "12.1.1",
    "jeweller": "12.2.1", "jewellery": "12.2.1", "watch repair": "12.2.1",
    "childcare": "12.3", "child care": "12.3", "creche": "12.3", "crèche": "12.3",
    "childminder": "12.3", "day nursery": "12.3",
}
_SEPARATORS = re.compile(r"[_\-/&]+")


def figures(spot: dict, place: str, category: str | None, radius_m: int) -> list[dict]:
    """Households in the circle and their spend; empty outside England and Wales or when
    any call fails, which is what a non-US venture got before."""
    lat, lng = spot.get("lat"), spot.get("lng")
    if not _in_uk_box(lat, lng) or country(lat, lng) not in COVERED:
        return []
    codes = output_areas(lat, lng, radius_m)
    total = households(codes) if codes else None
    if not total:
        return []
    found = [{"name": f"Households within {radius_m / 1000:g} km", "kind": "customer_count",
              "value": total, "unit": "households", "geography": place, "year": CENSUS_YEAR,
              "source_url": CENSUS_URL, "source_tool": "nomis_census_2021_ts041",
              "source_title": CENSUS_TITLE, "retrieved_at": None, "trade_area": True}]
    line = spend_line(category)
    if line:
        found.append({"name": f"Household spend on {line['covers']}", "kind": "broader_spend",
                      "value": line["annual"], "unit": "GBP per household per year",
                      "geography": "United Kingdom", "year": SPEND_YEAR,
                      "source_url": SPEND_URL, "source_tool": "ons_family_spending",
                      "source_title": f"{SPEND_TITLE}, line {line['code']}",
                      "retrieved_at": None, "trade_area": True})
    return found


def spend_line(category: str | None) -> dict | None:
    """The Family Spending line for a category, a year of it, or None when no line means it.

    The longest whole-word naming wins, as bls_cex_spend's curated map does, so the same
    category always reads the same line. No model is asked.
    """
    text = _SEPARATORS.sub(" ", (category or "").lower())
    named = [word for word in WORDS if re.search(rf"\b{_pattern(word)}(?:s|es)?\b", text)]
    if not named:
        return None
    code = WORDS[max(named, key=len)]
    weekly = LINES[code]["weekly"]
    return {"code": code, "covers": LINES[code]["covers"], "weekly": weekly,
            "annual": round(weekly * 52, 2)}


def _pattern(word: str) -> str:
    return r"\s+".join(re.escape(part) for part in word.split())


def _in_uk_box(lat: Any, lng: Any) -> bool:
    if not isinstance(lat, (int, float)) or not isinstance(lng, (int, float)):
        return False
    lat_min, lat_max, lng_min, lng_max = _UK_BOX
    return lat_min <= lat <= lat_max and lng_min <= lng <= lng_max


# --------------------------------------------------------------------------- calls
def _nearest(lat: float, lng: float) -> dict:
    data = _json(POSTCODES_URL, {"lon": lng, "lat": lat, "radius": 2000, "limit": 1})
    result = (data or {}).get("result") if isinstance(data, dict) else None
    first = result[0] if isinstance(result, list) and result else {}
    return first if isinstance(first, dict) else {}


def country(lat: float, lng: float) -> str | None:
    """The UK country of the nearest postcode within 2 km, or None when there is none."""
    return _nearest(lat, lng).get("country")


def district(lat: float, lng: float) -> tuple[str, str] | None:
    """The local authority of the nearest postcode, as (name, ONS code), or None."""
    nearest = _nearest(lat, lng)
    code = (nearest.get("codes") or {}).get("admin_district")
    return (nearest["admin_district"], code) if nearest.get("admin_district") and code else None


def business_sites(codes: list[str], bands: tuple[int, ...] = (0,)) -> int | None:
    """UK Business Counts local units over the local authorities and staff-size bands
    (BANDS), latest year, or None when any authority is unanswered."""
    text = _text(BUSINESS_URL, {"geography": ",".join(codes), "industry": "37748736",
                                "employment_sizeband": ",".join(str(b) for b in bands),
                                "legal_status": "0", "measures": "20100", "time": "latest",
                                "select": "geography_code,employment_sizeband,obs_value"})
    if text is None:
        return None
    counts: dict[str, int] = {}
    for row in csv.DictReader(io.StringIO(text)):
        try:
            counts[row["GEOGRAPHY_CODE"]] = (counts.get(row["GEOGRAPHY_CODE"], 0)
                                             + int(float(row["OBS_VALUE"])))
        except (KeyError, TypeError, ValueError):
            continue
    return sum(counts.values()) if set(codes) <= set(counts) else None


def staff_bands(text: str | None) -> tuple[tuple[int, ...], str | None]:
    """The size bands a stated staff range overlaps ("offices of 20 to 150 people"), and
    the range in words; all sizes (band 0) when none is stated."""
    return bands_for(staff_range(text), BANDS, every=0)


def staff_range(text: str | None) -> tuple[int, int] | None:
    """A staff range the text states: "offices of 20 to 150 people" -> (20, 150)."""
    match = _STAFF.search(text or "")
    return (int(match.group(1)), int(match.group(2))) if match else None


def bands_for(span: tuple[int, int] | None, bands: dict, every) -> tuple[tuple, str | None]:
    """A dataset's size bands that overlap the range, and the sizes they hold in words; the
    dataset's all-sizes code when no range is stated.

    The words name what was counted, not what was asked for: "offices of 5 to 25 staff"
    counts the 5 to 49 classes, and a label of "5 to 25" put 21,318 sites under the
    founder's range (2026-11-23)."""
    if not span:
        return (every,), None
    low, high = span
    codes = tuple(code for code, (lo, hi) in bands.items() if lo <= high and hi >= low)
    if not codes:
        return (every,), None
    lo, hi = min(bands[c][0] for c in codes), max(bands[c][1] for c in codes)
    held = (f"up to {hi}" if lo == 0 else f"{lo} or more" if hi >= 10**9
            else f"{lo} to {hi}") + " staff"
    if (lo, hi) == (low, high):
        return codes, held
    return codes, f"{held} (the nearest size classes to {low} to {high})"


def level_for(radius_m: int) -> str:
    """The Census area a circle of this radius is counted in (LEVELS)."""
    return next(level for most, level in LEVELS if radius_m <= most)


def output_areas(lat: float, lng: float, radius_m: int,
                 level: str = "OA") -> list[str] | None:
    """Census 2021 areas (output areas by default) whose population-weighted centroid is
    in the circle.

    A centroid, not any overlap: an output area holds about 130 households, so the circle's
    edge moves the count by a few areas, where the US tracts it touches can add thousands.
    None when a page fails or the circle is larger than MAX_PAGES pages.
    """
    codes: list[str] = []
    for page in range(MAX_PAGES):
        data = _json(CENTROIDS_URL.format(level=level), {
            "where": "1=1", "geometry": f"{lng},{lat}", "geometryType": "esriGeometryPoint",
            "inSR": "4326", "spatialRel": "esriSpatialRelIntersects", "distance": radius_m,
            "units": "esriSRUnit_Meter", "outFields": "CODE", "returnGeometry": "false",
            "orderByFields": "OBJECTID", "resultOffset": page * PAGE,
            "resultRecordCount": PAGE, "f": "json"})
        if not isinstance(data, dict) or "error" in data or not isinstance(
                data.get("features"), list):
            return None
        codes += [str(f["attributes"]["CODE"]) for f in data["features"]
                  if isinstance(f, dict) and (f.get("attributes") or {}).get("CODE")]
        if not data.get("exceededTransferLimit"):
            return sorted(set(codes))
    return None


def households(codes: list[str]) -> int | None:
    """Census 2021 households over the output areas, or None when any area is unanswered:
    a part counted as the whole would understate the area without saying so."""
    counts: dict[str, int] = {}
    for start in range(0, len(codes), BATCH):
        batch = codes[start:start + BATCH]
        text = _text(NOMIS_URL, {"geography": ",".join(batch), "measures": "20100",
                                 "select": "geography_code,obs_value"})
        if text is None:
            return None
        counts.update(_nomis_rows(text))
    if set(codes) - set(counts):
        return None
    return sum(counts[code] for code in codes)


def _nomis_rows(text: str) -> dict[str, int]:
    rows = {}
    for row in csv.DictReader(io.StringIO(text)):
        try:
            rows[row["GEOGRAPHY_CODE"]] = int(float(row["OBS_VALUE"]))
        except (KeyError, TypeError, ValueError):
            continue
    return rows


def _get(url: str, params: dict) -> Any:
    """One charged GET through the pack's guarded HTTP client; None on any failure."""
    charge_tool_call()
    from scrape.http import request

    try:
        response = request("GET", url, params=params, timeout=_TIMEOUT_S)
    except Exception:
        return None
    return response if response is not None and getattr(response, "status_code", 0) == 200 \
        else None


def _json(url: str, params: dict) -> Any:
    response = _get(url, params)
    try:
        return response.json() if response is not None else None
    except ValueError:
        return None


def _text(url: str, params: dict) -> str | None:
    response = _get(url, params)
    text = getattr(response, "text", None)
    return text if isinstance(text, str) and text.strip() else None
