"""What is published about how many new businesses are still open after a year or more,
to show beside the forecast (2026-12-10; step 7 of the spectrum plan).

The forecast gives revenue for three years and so assumes the business is open in each.
Nothing here changes a figure of the forecast: no rate is multiplied into revenue, because
a rate for every new business in a country is not a rate for this one. What the reader is
given is the published record for the country, with its table and year, beside the rows it
bears on. Where nothing citable is held for the country, that is what is said
(coverage.py).

Every number shown is formatted from the tables below (`figures`): none is typed into a
sentence. Each was read from its source on 2026-12-10.

What the figures are not, and the sentences say so:

- The United States figure counts establishments, which are single places of business,
  in the private sector, of every trade and size. A firm with two shops is two of them,
  and a place that closes is not always a business that failed.
- The United Kingdom figure counts businesses registered for VAT or PAYE, so the smallest
  are not in it. Only the five-year rate was read: the bulletin does not state the rates
  for one to four years, which are in its workbook.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

__all__ = ["beside_forecast", "figures", "HELD", "SOURCES"]


@dataclass(frozen=True)
class Source:
    key: str
    name: str
    year: str
    url: str


SOURCES = {s.key: s for s in (
    Source("bls", "Bureau of Labor Statistics, Business Employment Dynamics, table 7: survival of private sector "
           "establishments by opening year", "2026", "https://www.bls.gov/bdm/us_age_naics_00_table7.txt"),
    Source("ons", "Office for National Statistics, Business demography, UK: 2025", "2026",
           "https://www.ons.gov.uk/businessindustryandtrade/business/activitysizeandlocation/bulletins/"
           "businessdemography/2025"),
)}

#: United States, private sector: of establishments opened in the year ended March of the
#: year given, the percent still open that many years later (table 7, total private,
#: "Survival Rates Since Birth"). The latest opening year with three years recorded.
US = {"opened": 2023, "after": {1: 78.2, 2: 65.8, 3: 57.8}}
#: United Kingdom: of businesses born in the year given, the percent still active that
#: many years later (the bulletin's main points).
UK = {"born": 2020, "after": {5: 37.6}}

#: Which source each table was read from, and the country it is for.
TABLES = {"bls": US, "ons": UK}
HELD = {"US": "the United States", "GB": "the United Kingdom"}
_YEARS = {1: "one year", 2: "two years", 3: "three years", 4: "four years", 5: "five years"}


def figures(*sources: str) -> set[float]:
    """Every number a sentence citing these sources may hold (all of them when none is named)."""
    def numbers(value: Any):
        if isinstance(value, dict):
            for k, v in value.items():
                yield from numbers(k)
                yield from numbers(v)
        elif isinstance(value, (tuple, list)):
            for v in value:
                yield from numbers(v)
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            yield float(value)
    return set(numbers([TABLES[key] for key in (sources or TABLES)]))


def _rates(after: dict[int, float]) -> str:
    said = [f"{rate:g}% after {_YEARS[years]}" for years, rate in sorted(after.items())]
    return said[0] if len(said) == 1 else ", ".join(said[:-1]) + " and " + said[-1]


def beside_forecast(country: str | None) -> dict | None:
    """The published record for a country, as one row to show with the forecast: what it
    counts, the rates, a sentence on what it is not, and its source. None where none is
    held, or the country is not on record."""
    if country == "US":
        source = SOURCES["bls"]
        return {"label": f"New business locations still open, {HELD['US']}",
                "value": _rates(US["after"]),
                "note": (f"Of private sector establishments opened in the year to March {US['opened']}, every trade "
                         "and size. An establishment is one place of business. The forecast assumes this business "
                         "is open in each year and is not reduced by these rates."),
                "source": {"key": source.key, "name": source.name, "year": source.year, "url": source.url}}
    if country == "GB":
        source = SOURCES["ons"]
        return {"label": f"New businesses still trading, {HELD['GB']}",
                "value": _rates(UK["after"]),
                "note": (f"Of businesses born in {UK['born']} and registered for VAT or PAYE, every trade. The bulletin "
                         "gives the rate at five years only. The forecast assumes this business is trading "
                         "in each year and is not reduced by this rate."),
                "source": {"key": source.key, "name": source.name, "year": source.year, "url": source.url}}
    return None
