"""What is published about how many new businesses are still open after a year or more,
to show beside the forecast (2026-12-10; step 7 of the spectrum plan).

The forecast gives revenue for three years and so assumes the business is open in each.
Nothing here changes a figure of the forecast: no rate is multiplied into revenue, because
a rate for every new business in a country is not a rate for this one. What the reader is
given is the published record for the country, with its table and year, beside the rows it
bears on. Where nothing citable is held for the country, that is what is said
(coverage.py).

Every number shown is formatted from the tables below (`figures`): none is typed into a
sentence. The United States figures were read from their source on 2026-12-10, the United
Kingdom's on 2026-12-11.

What the figures are not, and the sentences say so:

- The United States figure counts establishments, which are single places of business,
  in the private sector, of every trade and size. A firm with two shops is two of them,
  and a place that closes is not always a business that failed.
- The United Kingdom figures count businesses registered for VAT or PAYE, so the smallest
  are not in it. The bulletin states the five-year rate only; the rates for one to four
  years are in its workbook (table 4.1, the UK total row). No birth year has all five yet:
  one to four years are for businesses born in 2021, the latest year with four recorded,
  and five years for those born in 2020, the bulletin's figure. ONS rounds the counts to
  the nearest 5 and works the percent out from the rounded counts; the counts are kept
  below (`UK_COUNTS`) so each rate can be worked again.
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
    Source("ons", "Office for National Statistics, Business demography, UK: 2025, reference tables, table 4.1: "
           "survival of newly born enterprises, UK total", "2026",
           "https://www.ons.gov.uk/businessindustryandtrade/business/activitysizeandlocation/datasets/"
           "businessdemographyreferencetable"),
)}

#: United States, private sector: of establishments opened in the year ended March of the
#: year given, the percent still open that many years later (table 7, total private,
#: "Survival Rates Since Birth"). The latest opening year with three years recorded.
US = {"opened": 2023, "after": {1: 78.2, 2: 65.8, 3: 57.8}}
#: United Kingdom: of businesses born in the year given, the percent still active that
#: many years later (workbook table 4.1, row "Total" under each birth year, "per cent"
#: columns, to one decimal). Born 2021 is the latest year with four years recorded; born
#: 2020 is the only year with five, and is the bulletin's headline rate.
UK = ({"born": 2021, "after": {1: 93.4, 2: 70.4, 3: 53.5, 4: 44.6}},
      {"born": 2020, "after": {5: 37.6}})
#: The same rows' counts (rounded by ONS to the nearest 5): births, then the businesses
#: still active after one to five years. Not shown; kept so each rate above can be checked.
UK_COUNTS = {2021: (363995, 339920, 256265, 194685, 162350),
             2020: (333015, 309470, 237400, 176410, 146415, 125340)}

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
        early, five = UK
        return {"label": f"New businesses still trading, {HELD['GB']}",
                # Two birth years in one row, so each is named in the value itself: every line
                # that prints the row (the numbers table, the structure summary) carries it.
                "value": (f"{_rates(early['after'])} for those born in {early['born']}; "
                          f"{_rates(five['after'])} for those born in {five['born']}"),
                "note": (f"Of businesses registered for VAT or PAYE, every trade. No year's businesses have all "
                         f"five years recorded yet: {early['born']} is the latest birth year with four, and "
                         f"{five['born']} the only one with five. The forecast assumes this business is trading in "
                         "each year and is not reduced by these rates."),
                "source": {"key": source.key, "name": source.name, "year": source.year, "url": source.url}}
    return None
