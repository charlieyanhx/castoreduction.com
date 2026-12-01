"""Business sites in the US counties a venture serves, for a venture that sells to
businesses: US Census County Business Patterns, establishments by employment size.

A household count does not measure offices or clinics, so a US venture selling to
businesses had no customer count and no market estimate; the UK side reads UK Business
Counts (uk_area.business_sites). Added 2026-11-20. An establishment is one site, as a UK
local unit is. The county is the finest geography the size bands are published for.
"""
from __future__ import annotations

import os

from . import base

#: The county of a point, from the FCC's Census block lookup. Free, no key.
FCC_URL = "https://geo.fcc.gov/api/census/block/find"
#: County Business Patterns 2023, the latest vintage (checked 2026-11-20: Maricopa County,
#: AZ, all industries -> 109,863 establishments). NAICS2017 is its industry variable.
YEAR = 2023
CBP_URL = f"https://api.census.gov/data/{YEAR}/cbp"
SOURCE = ("https://www.census.gov/programs-surveys/cbp.html",
          f"US Census Bureau, County Business Patterns {YEAR}, establishments by "
          "employment size")
ALL_SIZES = "001"
#: The size classes that partition all establishments: code -> (fewest, most) employees.
#: The finer classes above 1,000 (262 and on) overlap 260 and are left out.
BANDS = {"210": (0, 4), "220": (5, 9), "230": (10, 19), "241": (20, 49), "242": (50, 99),
         "251": (100, 249), "252": (250, 499), "254": (500, 999), "260": (1000, 10**9)}


def county(lat: float, lng: float, *, session=None) -> tuple[str, str, str] | None:
    """(state FIPS, county FIPS, county name) for a point, or None."""
    try:
        data = base.http_json("GET", FCC_URL, session=session,
                              params={"latitude": lat, "longitude": lng, "format": "json"})
    except base.AnalysisError:
        return None
    full = str(((data or {}).get("County") or {}).get("FIPS") or "")
    name = ((data or {}).get("County") or {}).get("name")
    return (full[:2], full[2:5], name) if len(full) == 5 and name else None


def establishments(counties: list[tuple[str, str]], bands: tuple[str, ...] = (ALL_SIZES,),
                   *, env=None, session=None) -> int | None:
    """Establishments over the counties and size classes, all industries; None when any
    county is unanswered or no Census key is configured."""
    env = os.environ if env is None else env
    key = (env.get("CENSUS_API_KEY") or "").strip()
    if not key or not counties:
        return None
    total = 0
    for state, code in counties:
        try:
            rows = base.http_json("GET", CBP_URL, session=session, params={
                "get": "ESTAB,EMPSZES", "for": f"county:{code}", "in": f"state:{state}",
                "NAICS2017": "00", "key": key})
        except base.AnalysisError:
            return None
        if not isinstance(rows, list) or len(rows) < 2:
            return None
        found = {row[1]: row[0] for row in rows[1:] if isinstance(row, list) and len(row) > 1}
        try:
            total += sum(int(found[b]) for b in bands)
        except (KeyError, TypeError, ValueError):
            return None
    return total
