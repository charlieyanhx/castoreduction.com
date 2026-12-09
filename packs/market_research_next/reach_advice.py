"""What is published about how far customers come from, to show beside the survey's
question of how far (2026-12-09).

The founder gives the distance. Nothing here supplies one: the circles this pack once drew
for a founder who gave none were deleted as arbitrary. What an unsure founder is given is

- the accepted method for drawing the area a business serves, which every source read
  takes from the business's own customers: the area that holds about 80% of them; and
- the published figures for how far people travel, for the two countries this pack has
  them for, each with its table and year.

Keyed on what the survey already holds: the country, and what moves (the customer, the
business, or the goods). It is shown under the distance field of each way round a place. Which trip a business is the end of (shopping, a service, a
night out) and whether it is in a town or the country is the founder's to read off, so no
model labels the business. Where nothing citable is published, that is what is said.

Every number in a sentence is formatted from the tables below (`figures`): none is typed
into a sentence. Each was read from its source on 2026-12-09.

What the figures are not, and the sentences say so: a trip length is an average of the
distance travelled on single trips, pulled up by long ones, not the radius of a catchment;
and the report measures in a straight line.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

__all__ = ["advice", "by_move", "figures", "SOURCES"]


@dataclass(frozen=True)
class Source:
    key: str
    name: str
    year: str
    url: str


SOURCES = {s.key: s for s in (
    Source("cma", "Competition and Markets Authority, Retail mergers commentary (CMA62), paragraph 2.20",
           "2017", "https://assets.publishing.service.gov.uk/media/5a81e8e840f0b62302699d23/retail-mergers-commentary.pdf"),
    Source("nts_purpose", "Department for Transport, National Travel Survey, table NTS0414c: average trip length "
           "by purpose and rural-urban classification of residence, England",
           "2025", "https://assets.publishing.service.gov.uk/media/6a9ecd5ff36e1f225ecb7e8f/nts0414.ods"),
    Source("nts_length", "Department for Transport, National Travel Survey, table NTS0308b: trips by length, England",
           "2025", "https://assets.publishing.service.gov.uk/media/6a9eca621713677e47cb7e7e/nts0308.ods"),
    Source("nhts", "Federal Highway Administration, Summary of Travel Trends: 2022 National Household Travel "
           "Survey, table 3-3: average person trip length by trip purpose",
           "2022", "https://rosap.ntl.bts.gov/view/dot/73764/dot_73764_DS1.pdf"),
    Source("vans", "Department for Transport, Final Van Statistics April 2019 to March 2020, Great Britain",
           "2019 to 2020", "https://assets.publishing.service.gov.uk/media/62455bc3e90e075f1088f630/van-statistics-2019-to-2020.pdf"),
)}

#: The share of a store's customers its catchment is usually drawn to hold (CMA62, 2.20).
CATCHMENT = (8, 10)
#: England, 2025: average trip length in miles by purpose, for people living in urban and
#: in rural areas (NTS0414c, rows "All urban areas" and "All rural areas"; columns
#: "Shopping", "Personal business" and "Sport or entertainment").
ENGLAND = {"town": {"shopping": 3.4, "personal": 4.8, "sport": 6.4},
           "country": {"shopping": 6.3, "personal": 7.0, "sport": 9.0}}
#: England, 2025: the share of all trips under so many miles (NTS0308b, all modes).
ENGLAND_SHORT = {"percent": 70, "miles": 5}
#: United States: average person trip length in miles by purpose (NHTS 2022, table 3-3).
#: Social and recreational moved from 10.4 (2017) to 17.1 (2022, margin 2.7): both are given.
US = {"shopping": 5.8, "errands": 8.6, "social": {2022: 17.1, 2017: 10.4}}
#: Great Britain, 2019 to 2020: the share of vans that stayed within so many miles of base
#: on a typical day (Final Van Statistics).
GB_VANS = {"percent": 51, "miles": 15}


#: Which source each table was read from.
TABLES = {"cma": CATCHMENT, "nts_purpose": ENGLAND, "nts_length": ENGLAND_SHORT, "nhts": US, "vans": GB_VANS}
#: The countries figures are held for, as the sentences name them.
HELD = {"GB": "the United Kingdom", "US": "the United States"}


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


def _line(text: str, *sources: str) -> dict:
    return {"text": text, "sources": list(sources)}


def _method() -> dict:
    part, whole = CATCHMENT
    return _line(f"A good guide is the distance that takes in about {part} in {whole} of your customers, leaving "
                 "out the few who are further away. The UK competition authority usually draws the area a shop "
                 "serves that way, from the shop's own customers.", "cma")


#: A trip length is the distance travelled, by every means of travel; the report measures
#: a straight line, which is shorter.
_STRAIGHT = " The report measures in a straight line, which is shorter, so if in doubt choose the lower figure."


def _visited(country: str | None) -> list[dict]:
    """For a business its customers travel to: how far people travel, by what for."""
    if country == "GB":
        town, far = ENGLAND["town"], ENGLAND["country"]
        return [_line(f"If you have no customers yet: people in England who live in towns and cities travel "
                      f"{town['shopping']:.1f} miles on average to shop, {town['personal']:.1f} miles to a service "
                      "(a hairdresser, the bank, a medical appointment, somewhere to eat) and "
                      f"{town['sport']:.1f} miles for sport or entertainment. In the countryside it is "
                      f"{far['shopping']:.1f}, {far['personal']:.1f} and {far['sport']:.1f} miles.", "nts_purpose"),
                _line("These are averages of the distance travelled, and most trips are shorter: "
                      f"{ENGLAND_SHORT['percent']}% of all trips in England are under {ENGLAND_SHORT['miles']} "
                      "miles." + _STRAIGHT, "nts_length")]
    if country == "US":
        new, old = sorted(US["social"], reverse=True)
        return [_line(f"If you have no customers yet: in the United States the average trip is {US['shopping']:.1f} "
                      f"miles to shop and {US['errands']:.1f} miles for personal errands such as the post office "
                      f"or the dry cleaner. For social and recreational trips it was {US['social'][new]:.1f} miles "
                      f"in {new} and {US['social'][old]:.1f} in {old}.", "nhts"),
                _line("These are averages of the distance travelled, long trips included." + _STRAIGHT, "nhts")]
    return []


def _travelled(country: str | None) -> list[dict]:
    """For a business that goes to its customers."""
    if country == "GB":
        return [_line(f"For a business that travels: {GB_VANS['percent']}% of the vans in Great Britain stay "
                      f"within {GB_VANS['miles']} miles of their base on a typical day. That is the distance "
                      "from the base." + _STRAIGHT.replace(", which is shorter,", ""), "vans")]
    return []


_NONE = {"business": "how far a business like this travels to its customers",
         "goods": "how far a business like this delivers"}
_PUBLISHED = {"customer": _visited, "business": _travelled, "goods": lambda country: []}


def advice(move: str, country: str | None) -> dict | None:
    """{"lines": [{"text", "sources"}], "sources": [{"key", "name", "year", "url"}]} for a
    way of reaching customers round a place, which is where a distance is asked; None for
    one where nothing travels. Written to the founder, as the survey is."""
    if move not in _PUBLISHED:
        return None
    country = (country or "").strip().upper() or None
    lines = [_method()] + _PUBLISHED[move](country)
    if len(lines) == 1:
        # Nothing was looked for outside the two countries; inside them nothing was found.
        lines.append(_line(f"No published figure was found for {_NONE[move]}: the guide above is the one to use."
                           if country in HELD and move in _NONE else
                           f"Published travel figures are held here for {' and '.join(HELD.values())} only: "
                           "the guide above is the one to use.", "cma"))
    used = list(dict.fromkeys(key for line in lines for key in line["sources"]))
    return {"lines": lines,
            "sources": [{"key": s.key, "name": s.name, "year": s.year, "url": s.url}
                        for s in (SOURCES[key] for key in used)]}


def by_move(country: str | None) -> dict[str, dict]:
    """The advice for each way of reaching customers that has any, for the survey page to
    show under whichever distance the founder is giving."""
    return {move: advice(move, country) for move in _PUBLISHED}
