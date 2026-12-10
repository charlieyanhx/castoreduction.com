"""What the engine holds for the country a business is in, and what it says when it holds
nothing.

Three things are held for some countries and not for others: counts of households and
firms by small area, what a household spends a year by category, and the rules for tax on
sales. Until 2026-12-08 nothing knew which country a business was in. Any place outside
the UK was looked up in the United States census, the research was offered United States
tables whatever the business, and the UK's VAT rules applied to anyone who wrote a pound
sign. A business elsewhere got nothing from any of them and was never told.

The country is said once, in the survey's record of how the business reaches its customers
(reach.py). What is held is listed here, by country, in one place: adding a country's data
is adding it to these tables and writing its lookup. Where nothing is held the report says
so and gives no figure in its place.
"""
from __future__ import annotations

from babel import Locale

from . import money, reach

#: Households and firms by small area, and household spending by category: where they are
#: held, and what the report calls that coverage. The United States from the Census Bureau
#: and the Bureau of Labor Statistics (analysis/trade_area.py, us_business.py); England and
#: Wales from the 2021 census and the ONS (analysis/uk_area.py).
AREA = {"US": "the United States", "GB": "England and Wales"}
#: The rules for tax on sales: the United Kingdom's VAT (analysis/vat.py).
TAX = {"GB": "the United Kingdom"}
TITLE = "What is not held for this country"


def country(context) -> str | None:
    """The two-letter code of the country the business is in, by the survey's record; None
    when the record does not say, or names nothing that is a country."""
    said = reach.of(context).country if isinstance(context, dict) else None
    code = said.strip().upper() if isinstance(said, str) else ""
    # A country is a territory with a currency of its own today: "ZZ" and "EU" are neither.
    return code if len(code) == 2 and money.of_country(code) else None


def name(code: str) -> str:
    return Locale("en").territories.get(code, code)


def has_area_data(context) -> bool | None:
    """Whether counts by area are held where the business is. None when the country is not
    on record, and the place itself decides as it did before."""
    where = country(context)
    return None if where is None else where in AREA


def limits(context) -> list[str]:
    """What the report cannot give this business because of where it is, as sentences for
    the reader. Empty when everything is held, or the country is not on record."""
    where = country(context)
    if where is None:
        return []
    told = []
    if where not in AREA and reach.of(context).has_place():
        held = " and for ".join(AREA.values())
        told.append(f"No count of households or businesses by area is held for {name(where)}: these are held "
                    f"for {held} only. The number of people or firms near this business is not given "
                    "here, and the market size rests on the other sources named.")
    if where not in TAX:
        held = " and ".join(TAX.values())
        told.append(f"Tax on sales (VAT, GST or sales tax) is not worked out for {name(where)}: the rules held "
                    f"are those of {held}. Prices, revenue and margins are as the founder gave them, and whether "
                    "they include tax is not checked.")
    from . import survival

    if where not in survival.HELD:
        held = " and ".join(survival.HELD.values())
        told.append(f"No published rate of how many new businesses are still trading after a year or more is "
                    f"held for {name(where)}: these are held for {held} only.")
    return told
