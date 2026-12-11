"""What a share of the market would take, as arithmetic on what was counted and what the
founder said.

Until 2026-12-08 the report printed a "winnable" figure: 2%, 5% or 10% by a stage read from
the founder's words, divided by one plus a tenth of the rival count, held between 0.5% and
25%, of a "reachable" market set at 30% of the whole when no source gave a share. The
formula came with another tool's code; no study supports any of its numbers, and no
accepted percentage exists for either share. Of 23 stored reports, 17 had no market size
to apply it to, and five of the six winnable figures rested on the default 30%.

A share is not assumed here. The report says what was counted, and then works out, from
counted and founder-stated numbers only:

  customers for each seller   the customers within reach, over the sellers counted there
                              and this business
  an even split               one share among those sellers and this business: the share
                              model retail planners use (Huff 1963) when no seller is
                              preferred over another and distance is left out. A yardstick,
                              made only where the sellers were counted over an area. Rivals a
                              search happened to find are a list, not a count of the market,
                              and say nothing of how big each is: no split is made over them.
  what the goal takes         the founder's own goal as customers or sales a year, set
                              against the customers counted, the even split and the market
  capacity                    the most the founder says the business can serve
  the outside view            what one business in the trade takes in a year, where a
                              published source gives it

A catchment model tested on census households (docs/treadle/SPECTRUM_PLAN_2026-12-08.md)
moved the share by two points across the whole plausible range of its one assumption, and
by seven when four doubtful places were counted as rivals. So the split is kept even, and
who counts as a seller is settled by the map count and the graded rivals (rivals.py).

None of these is a forecast of sales, and the text says so.
"""
from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

from .. import money as currencies
from . import base

COUNTED, FOUND = "counted", "found"
#: A count said for a stretch of time ("visitors per market day") is a flow past the door, not
#: a stock of customers: a year of sales is not set against it.
_FLOW = re.compile(r"\bper\b|/|\beach\b|\ba\s+(?:day|week|month|year)\b", re.I)
#: How the founder's goal was stated: a count of customers, a rate of sales, sales in
#: money, or what the founder keeps.
GOAL_KINDS = ("count", "rate", "money", "pay")


# --------------------------------------------------------------------------- who shares it
def sellers(context: Mapping[str, Any]) -> dict | None:
    """The sellers the customers within reach could buy the same kind of thing from: the
    places the map counted in the trade within reach, and the direct and close rivals
    found that are not among them. None when neither a map count nor a list of rivals
    exists.

    A map count is a count of an area. Rivals found by a search are the ones found: there
    may be others, so a number that rests on them is "at least", and no share is divided
    over them (`even`)."""
    from . import rivals as rival_grades

    data = (base.upstream(context, "competitor_count") or {}).get("data") or {}
    mapped = data.get("count") if data.get("available") and isinstance(data.get("count"), int) \
        and not isinstance(data.get("count"), bool) and data["count"] >= 0 else None
    listed = ((base.upstream(context, "competitive_landscape") or {}).get("metrics") or {}).get(
        "competitors")
    graded = rival_grades.is_graded(context)
    kinds = False
    if graded:
        rivalry = [r for r in rival_grades.graded(context)
                   if r["label"] in (rival_grades.DIRECT, rival_grades.CLOSE)]
        # A kind of business ("the local shops") is not one seller: not counted, and the
        # count of those that are is then a floor.
        kinds = any(r.get("kind") for r in rivalry)
        rivalry = [r for r in rivalry if not r.get("kind")]
    else:
        # A list written before the grades: every entry was a rival to its writer.
        rivalry = [r for r in listed if isinstance(r, dict)] if isinstance(listed, list) else []
    if mapped is None:
        if not graded and not rivalry and not kinds:
            return None
        return {"count": len(rivalry), "on_map": None, "elsewhere": len(rivalry), "basis": FOUND,
                "at_least": True, "where": None}
    places, _ = rival_grades._on_the_map(context)
    on_map = [(name, place) for name, place in places if place.get("counted")]
    elsewhere = [r for r in rivalry
                 if not rival_grades._place(str(r.get("name") or ""), on_map).get("counted")] \
        if graded else []
    return {"count": mapped + len(elsewhere), "on_map": mapped, "elsewhere": len(elsewhere),
            "basis": COUNTED, "at_least": bool(data.get("count_is_floor")) or bool(elsewhere) or kinds,
            "where": data.get("where") if isinstance(data.get("where"), str) else None,
            # The areas the map was searched over, as the count kept them.
            "areas": data.get("areas") if isinstance(data.get("areas"), list) else None}


def _counted_over_an_area(found: Mapping[str, Any] | None) -> bool:
    """Whether the sellers rest on a count of an area: the map counted at least one. A map
    that counted none, with two rivals found elsewhere, is a list of two found, whatever
    its basis says (found in review, 2026-12-10)."""
    return bool(found and found.get("count") and found.get("basis") == COUNTED
                and isinstance(found.get("on_map"), int) and found["on_map"] >= 1)


def even(found: Mapping[str, Any] | None) -> dict | None:
    """One share among the sellers and this business. None with no seller: one seller in a
    market is not a split, and a count of none is more likely a gap in the count.

    None too when the sellers were only found, not counted over an area: two rivals a search
    happened to find gave an online business "at most 1 in 3" of a whole country (paid test,
    2026-12-09). Which rivals a search finds says nothing of how many sell or how big each
    is, so the list is said as a list and nothing is divided by it."""
    if not _counted_over_an_area(found):
        return None
    one_in = found["count"] + 1
    return {"one_in": one_in, "share": 1 / one_in, "at_most": bool(found.get("at_least"))}


# --------------------------------------------------------------------------- the goal
def goal(context: Mapping[str, Any]) -> dict | None:
    """The founder's goal as a year at the goal: what is sold, in what unit, and at what
    price when one is stated. A goal for what the founder keeps is the sales that leave
    it, where the costs are stated (economics.sales_for_take_home)."""
    from . import economics, revenue_plan

    met = revenue_plan.goal_met(dict(context))
    if isinstance(met, dict) and (met.get("units") or met.get("revenue")):
        return _with_revenue(met)
    said = revenue_plan.goal_of(dict(context))
    if said and said.get("basis") == "take_home":
        needs = economics.sales_for_take_home(dict(context), said["yearly"])
        if needs and needs.get("units"):
            return _with_revenue({"kind": "pay", "said": said["said"], "units": needs["units"],
                                  "unit": revenue_plan.singular(str(needs["unit"])),
                                  "price": needs["price"], "a_year": True})
    return None


def _with_revenue(met: Mapping[str, Any]) -> dict:
    price, units = base.finite_number(met.get("price")), base.finite_number(met.get("units"))
    # Sales in money with no price to put against them are a goal with no count of sales.
    revenue = round(units * price, 2) if units and price else base.finite_number(met.get("revenue"))
    return {"kind": met.get("kind") if met.get("kind") in GOAL_KINDS else "rate",
            "said": str(met.get("said") or ""), "units": units,
            "unit": str(met.get("unit") or "sale"), "price": price,
            "a_year": bool(met.get("a_year")), "revenue": revenue}


#: Words for whoever buys, whatever was counted: a shop's customers are the households.
_BUYER = re.compile(r"client|customer|account|subscriber", re.I)
#: Words for one person, of whom a household or a firm holds several.
_PERSON = re.compile(r"patient|student|member|user|tenant|guest", re.I)


def _counts_customers(unit: str, counted_in: str) -> bool:
    """Whether a goal's unit counts the customers themselves ("clinics" against business
    sites, "customers" against households) and not what each buys. Patients against
    households do not: a household holds several, so one is not a share of the other."""
    from . import sizing

    if _BUYER.search(unit):
        return True
    family = sizing._family(unit) or ("people" if _PERSON.search(unit) else None)
    return bool(family) and family == sizing._family(counted_in)


def _capacity(context: Mapping[str, Any], unit: str | None) -> dict | None:
    """The most the founder says the business can serve, in the goal's unit or the
    price's: a rate over a year, or a stated limit on how many customers at once."""
    from ..quantity import founder_numbers
    from . import revenue_plan

    item = revenue_plan.item_price(dict(context))
    unit = unit or (item[1] if item else None)
    if not unit:
        return None
    rate = revenue_plan.stated_capacity(dict(context), unit)
    if rate and rate.get("yearly"):
        said = f"{rate['amount']:,.0f} {rate['noun']} a {rate['period']}"
        return {"said": said, "most": float(rate["yearly"]), "unit": unit, "a_year": True}
    limit = founder_numbers(context).ceiling()
    if limit is not None and limit.amount and revenue_plan.singular(str(limit.of or "")) == unit:
        return {"said": str(limit.said or ""), "most": float(limit.amount), "unit": unit,
                "a_year": False}
    return None


# --------------------------------------------------------------------------- the block
def build(context: Mapping[str, Any], *, customers: Mapping[str, Any] | None = None,
          market: float | None = None, limit: Mapping[str, Any] | None = None,
          figures: Sequence[Mapping[str, Any]] = (), firms: bool = False,
          counted_market: bool = False, currency: str | None = None) -> dict:
    """Everything above for one run. `customers` is the count the sizing chose (value,
    unit, geography, citations, and for a count made in code what it was made `over` and
    the `areas` it covered), `market` the whole market when one was sized, `limit`
    what the customers spend on a wider category when it was not, and `firms` whether the
    business sells only to firms.

    A count of customers is the business's own market when code counted it over the
    business's own areas or the districts its places are in (trade_area.py), or when the
    business sells to a whole country or wider (reach.py) and the count is a published
    one. A published count for a country says nothing of what one shop's goal asks of its
    neighbourhood, so it is shown and not divided.

    Customers are divided among sellers only when both counts kept the same list of areas
    (service_area.same). Each used to draw its own: a region's customers were those of a
    small circle at its middle, and its sellers those of the whole of it.
    `counted_market` says the market was sized from that same count: only then is a share
    of the market a share of the same customers the sellers split."""
    from .. import reach
    from . import service_area, trade_area
    count = base.finite_number((customers or {}).get("value"))
    over = (customers or {}).get("over")
    over = over if over in (trade_area.REACH, trade_area.DISTRICTS) else None
    counted = {"value": count, "unit": str(customers.get("unit") or "customers"),
               "geography": str(customers.get("geography") or ""),
               "within_reach": over == trade_area.REACH, "over": over,
               "citations": list(customers.get("citations") or [])} if count else None
    found = sellers(context)
    split = even(found)
    # The two are set against each other only when they were counted for the same market:
    # the map counts sellers within reach, so the customers must be those within reach too.
    # A national count of customers over the four sellers on one high street is nothing.
    wide = any(route.method == "market" for route in reach.of(context).routes())
    fits = bool(counted) and (over is not None or wide)
    same_place = bool(counted and _counted_over_an_area(found) and counted["within_reach"]
                      and service_area.same(customers.get("areas"), found.get("areas")))
    # Only a count over the same area makes a market of the sellers: a list of rivals found is
    # set against nothing (`even`).
    same_market = same_place
    per_seller = count / (found["count"] + 1) if same_place else None
    stock = fits and not _FLOW.search(counted["unit"])
    if counted:
        counted["fits"] = fits

    def against(units: float | None, a_year: bool, revenue: float | None, unit: str) -> dict:
        """One quantity of sales or customers set against what was counted. Only a number
        of customers held at once is a share of them: "200 customers a day" is visits, the
        same people many times over, and is so many a year for each one counted."""
        is_customers = stock and bool(units) and not a_year \
            and _counts_customers(unit, counted["unit"])
        return {"of_customers": units / count if is_customers else None,
                "per_customer": units / count if stock and units and not is_customers else None,
                "of_market": revenue / market if revenue and market else None,
                "of_limit": revenue / limit["value"] if revenue and not market and limit
                and limit.get("value") else None}

    aim = goal(context)
    other = _other_currency(context, currency) if aim and aim["revenue"] else None
    if aim:
        # A goal in one currency is not a share of a market in another: $90,000 was called
        # "about 30%" of £300,000 (found 2026-12-09). Its count of sales still stands, and
        # its money is said as the founder said it and set against nothing.
        aim = {**aim, **against(aim["units"], aim["a_year"], None if other else aim["revenue"], aim["unit"]),
               **({"in": other} if other else {})}
        by_market = aim["of_customers"] is None and counted_market
        needed = aim["of_customers"] if aim["of_customers"] is not None else \
            aim["of_market"] if by_market else None
        ratio = needed / split["share"] if split and needed is not None and same_market else None
        # A split that is an upper limit shows only that a goal is above it: a goal below
        # the limit may still be above the split there really is.
        aim["against_even"] = None if ratio is not None and split["at_most"] and ratio < 1 else ratio
        aim["even_of"] = None if aim["against_even"] is None else "market" if by_market else "customers"
    cap = _capacity(context, aim["unit"] if aim and aim["units"] else None)
    if cap:
        # A goal and a capacity are set against each other only when both are a year's
        # sales or both a number held at once: 300 customers on the books are not 1.2
        # times an intake of 5 a week.
        alike = bool(aim and aim["units"] and aim["unit"] == cap["unit"]
                     and aim["a_year"] == cap["a_year"])
        price = aim["price"] if alike and not aim.get("in") else None
        revenue = round(cap["most"] * price, 2) if price and cap["a_year"] else None
        cap = {**cap, "revenue": revenue, **against(cap["most"], cap["a_year"], revenue, cap["unit"]),
               "goal_uses": aim["units"] / cap["most"] if alike and cap["most"] else None}
    return {"customers": counted, "sellers": found, "per_seller": per_seller, "even": split,
            "goal": aim, "capacity": cap, "outside": _outside(figures, aim, firms)}


#: A goal in a currency that is not the market's and that its sign does not settle.
OTHER = "another currency"


def _currencies_differ(aim: Mapping[str, Any], currency: str) -> str:
    from .. import money

    stated = OTHER if aim["in"] == OTHER else money.named(aim["in"])
    return (f"The goal is stated in {stated} and the market's figures are in {money.named(currency)}, "
            "so the goal's money is not set against them.")


def _other_currency(context: Mapping[str, Any], currency: str | None) -> str | None:
    """The currency the founder's money goal is written in, when it is not the one the
    market's figures are in. A sign several currencies share ("$") is the market's when
    the market's currency is one of them."""
    from .. import money
    from ..quantity import founder_numbers
    from . import revenue_plan

    if not currency:
        return None
    typed = founder_numbers(dict(context)).goal()
    if typed is not None and money.code(typed.currency):
        return money.code(typed.currency) if money.code(typed.currency) != money.code(currency) else None
    # Read here and not through goal_of, which would enter the goal in the run's record twice.
    read = revenue_plan.read_target(revenue_plan.answer_to(dict(context), "success_target")) or {}
    sign = str((typed.sign if typed is not None else None) or read.get("sign") or "")
    could = money.could_be(sign)
    if not could or money.code(currency) in could:
        return None
    # A sign of several currencies, none of them the market's: which one is not guessed.
    return money.principal(sign) or OTHER


def _outside(figures: Sequence[Mapping[str, Any]], aim: Mapping[str, Any] | None,
             firms: bool = False) -> dict | None:
    """Published figures for the trade as a whole: what one business takes in a year, and
    how many businesses there are. The latest of each.

    Takings the writer filed as the trade's own are taken as that. Takings of one
    establishment left under another kind are the trade's only where the buyers are the
    public, who have no establishments; sold to firms, they may be a customer's."""
    def latest(chosen: list) -> dict | None:
        best = max(chosen, key=lambda f: f.get("year") or 0, default=None)
        return {**{k: best.get(k) for k in ("name", "unit", "geography", "year", "citation")},
                "value": best.get("yearly") or best.get("value")} if best else None

    takings = latest([f for f in figures if f.get("kind") == "seller_takings"
                      or (f.get("takings") and f.get("kind") == "other" and not firms)])
    count = latest([f for f in figures if f.get("kind") == "seller_count"])
    if not takings and not count:
        return None
    revenue = None if (aim or {}).get("in") else (aim or {}).get("revenue")
    return {"takings": takings, "sellers": count,
            "goal_against": revenue / takings["value"] if takings and revenue else None}


# --------------------------------------------------------------------------- what is said
def _money(value: float, currency: str) -> str:
    from . import sizing

    if abs(value) >= 1e6:
        return sizing.money(value, currency)
    return currencies.show(round(value), currencies.sign(currency) or "$")


def _part(value: float) -> str:
    """A share as a reader takes it in: whole percents from a tenth, one decimal below."""
    if value >= 0.0995:
        return f"{value:.0%}"
    return f"{value:.1%}" if value >= 0.001 else "less than 0.1%"


def _times(value: float) -> str:
    if value < 0.001:
        return "less than 0.1% of"
    if 0.995 <= value < 1.05:
        return "about the same as"
    return f"about {_part(value)} of" if value < 1 else f"about {value:.1f} times"


def _count(number: float, unit: str) -> str:
    """A number of things as it is read: "1 customer", "1.3 jobs", "3,400 repairs". The
    noun follows the number shown, not the one behind it."""
    whole = number >= 10 or abs(number - round(number)) < 0.05
    shown = f"{number:,.0f}" if whole else f"{number:,.1f}"
    return f"{shown} {_some(unit, 1 if shown == '1' else 2)}"


def _one(unit: str) -> str:
    from . import revenue_plan, sizing

    return sizing._FAMILY_NOUN.get(sizing._family(unit) or "", "") or revenue_plan.singular(unit)


def _some(unit: str, number: float) -> str:
    """The unit for a number of them: "1 repair", "300 customers"."""
    from ..quantity import _plural

    return _plural(unit, number)


def _each(units: float, counted_in: str, a_year: bool = True) -> str:
    """So many (a year) for each customer counted, or one for every so many."""
    a = " a year" if a_year else ""
    if round(1 / units) < 2:
        return f"about {units:.1f}{a} for each {_one(counted_in)} counted"
    return f"about one{a} for every {1 / units:,.0f} {counted_in} counted"


def _one_in(part: float, counted_in: str) -> str:
    if part > 1:
        return f"more than all the {counted_in} counted ({part:.1f} times as many)"
    if part > 0.2:
        return f"{_part(part)} of the {counted_in} counted"
    return f"1 in every {1 / part:,.0f} {counted_in} counted ({_part(part)})"


def _sellers_said(found: Mapping[str, Any], there: bool = True) -> str:
    def were(n: int) -> str:
        return "was" if n == 1 else "were"

    def some(n: int, what: str) -> str:
        return f"{n} {what}" + ("" if n == 1 else "s")

    if found["basis"] == FOUND:
        return f"{some(found['count'], 'direct or close rival')} {were(found['count'])} found"
    on_map, more = found["on_map"], found["elsewhere"]
    floor = "at least " if found["at_least"] and not more else ""
    place = "there" if there else found.get("where") or "within reach of the business"
    said = (f"{floor}{some(on_map, 'other seller')} of the same kind of thing {were(on_map)} "
            f"counted on the map {place}")
    return said + (f", and {more} more {were(more)} found that reach the same buyers another way"
                   if more else "")


def _only_found(found: Mapping[str, Any]) -> str:
    """For rivals a search found, the map having counted none: why no split is made."""
    if _counted_over_an_area(found):
        return ""
    return (" A search finds some rivals, not every seller in the market, so no split among "
            "sellers is shown.")


def lines(block: Mapping[str, Any] | None, currency: str = "USD") -> list[str]:
    """The block as sentences, in the order a reader needs them. Empty when nothing was
    counted and no goal could be read."""
    if not block:
        return []
    out: list[str] = []
    counted, found = block.get("customers"), block.get("sellers")
    # A block stored before 2026-12-10 may hold a split over rivals only found: not shown.
    split = block.get("even") if _counted_over_an_area(found) else None
    aim, cap, outside = block.get("goal"), block.get("capacity"), block.get("outside")
    unit = counted["unit"] if counted else "customers"
    if counted:
        near = counted["within_reach"]
        place = counted["geography"]
        # A count made over the business's own areas says where in its own words ("within
        # 3 km of the shop"); any other place is given in brackets.
        where = (f" {place}" if near and place.startswith(("within ", "across "))
                 else f"{' within reach' if near else ''}{f' ({place})' if place else ''}")
        one = round(counted["value"]) == 1
        first = (f"{counted['value']:,.0f} {_one(unit) if one else unit} {'was' if one else 'were'} "
                 f"counted{where}")
        if found is None:
            out.append(f"{first}. No count of the sellers they could buy from was available, "
                       "so no split among sellers is shown.")
        elif not found["count"]:
            out.append(f"{first}. No other seller of the same kind of thing was "
                       f"{'counted on the map there' if found['basis'] == COUNTED else 'found'}, so "
                       "there is no split to show. That none was found does not show there is none.")
        elif block.get("per_seller"):
            most, each = "at most " if found["at_least"] else "about ", round(block["per_seller"])
            share = f"fewer than one {_one(unit)}" if each < 1 else \
                f"{most}{each:,} {_one(unit) if each == 1 else unit}"
            out.append(f"{first}, and {_sellers_said(found)}. That is {share} for each seller, "
                       "this business included.")
        else:
            # Counted for different markets, or the sellers are only those found: both are
            # said, and neither is divided by the other.
            said = _sellers_said(found, there=False)
            out.append(f"{first}. {said[0].upper()}{said[1:]}.{_only_found(found)}")
    elif found and found["count"]:
        said = _sellers_said(found)
        out.append(f"{said[0].upper()}{said[1:]}.{_only_found(found)} No count of the customers "
                   "within reach was available to set them against.")
    if split:
        most = "at most " if split["at_most"] else ""
        out.append(f"An even split among them would give each seller {most}1 in {split['one_in']} "
                   f"(about {_part(split['share'])})"
                   + ("; any seller beyond those would make it less" if split["at_most"] else "")
                   + ". An even split is a yardstick, not a forecast: it supposes that no seller "
                     "is preferred over another.")
    if aim and not aim["units"]:
        out.append(_money_goal_said(aim, counted))
        out += [_currencies_differ(aim, currency)] if aim.get("in") else []
    elif aim:
        out.append(_goal_said(aim, counted, split, currency))
        out += [_currencies_differ(aim, currency)] if aim.get("in") else []
        money = _goal_money(aim, counted, currency)
        if money and aim.get("even_of") == "market" and split:
            money = f"{money[:-1]}, {_against_even(aim, split)} an even split of it."
        if money:
            out.append(money)
    if cap:
        out.append(_capacity_said(cap, counted, currency))
    if outside and outside.get("takings"):
        took = outside["takings"]
        text = ("For comparison, a published figure for what one business in this trade takes in "
                f"a year is {_money(took['value'], currency)} ({_sourced(took)}).")
        if outside.get("goal_against"):
            text += f" The goal is {_times(outside['goal_against'])} that."
        out.append(text)
    if outside and outside.get("sellers"):
        many = outside["sellers"]
        out.append(f"A published count of businesses in the trade: {many['value']:,.0f} "
                   f"({_sourced(many)}).")
    return out


def _sourced(figure: Mapping[str, Any]) -> str:
    """A published figure's own name, place, source and year, so the reader can see what
    it measures."""
    cite = figure.get("citation") or {}
    year = figure.get("year")
    parts = [str(figure.get("name") or ""), str(figure.get("geography") or ""),
             str(cite.get("title") or ""),
             f"figure for {year:g}" if isinstance(year, (int, float)) and year else ""]
    return "; ".join(dict.fromkeys(p for p in parts if p))


def _goal_said(aim: Mapping[str, Any], counted: Mapping[str, Any] | None,
               split: Mapping[str, Any] | None, currency: str) -> str:
    units, unit = aim["units"], aim["unit"]
    lead = f"The founder's goal of {aim['said']}"
    many = _count(units, unit)
    if aim["kind"] == "money":
        lead += f" takes {many}" + (" a year" if aim["a_year"] else "") + " at the founder's price"
    elif aim["kind"] == "pay":
        lead = (f"The founder's goal of keeping {aim['said']} takes {many} a year once the stated "
                "costs are paid")
    elif aim["kind"] == "rate" and "year" not in aim["said"]:
        lead += f" is {many} a year"
    if aim["kind"] == "count":
        lead = f"The founder's goal is {aim['said']}"
    if not counted:
        return lead + ". No count of the customers within reach was available to set it against."
    if aim["kind"] == "count" and aim.get("of_customers") is not None:
        lead = f"The founder's goal of {aim['said']}"
    if aim.get("of_customers") is not None:
        text = f"{lead}{', which' if aim['kind'] != 'count' else ''} is " \
               f"{_one_in(aim['of_customers'], counted['unit'])}"
    elif aim.get("per_customer") is not None:
        text = f"{lead}: {_each(aim['per_customer'], counted['unit'], aim['a_year'])}"
    else:
        return lead + "."
    if aim.get("even_of") == "customers" and split:
        text += f", {_against_even(aim, split)} an even split"
    return text + "."


def _against_even(aim: Mapping[str, Any], split: Mapping[str, Any]) -> str:
    times = _times(aim["against_even"])
    if split["at_most"] and aim["against_even"] >= 1:
        times = "at least " + times.removeprefix("about ")
    return times


def _money_goal_said(aim: Mapping[str, Any], counted: Mapping[str, Any] | None) -> str:
    """A goal in money with no price to turn it into customers or sales."""
    lead = f"The founder's goal of {aim['said']}" + ("" if "year" in aim["said"] else " a year")
    none = " No price was stated to put it in customers or sales."
    if aim.get("of_market") is not None:
        return f"{lead} is {_part(aim['of_market'])} of the whole market sized above.{none}"
    if aim.get("of_limit") is not None:
        whose = f"these {counted['unit']}" if counted else "these customers"
        return (f"{lead} is {_part(aim['of_limit'])} of what {whose} spend on the wider category "
                f"shown as the upper limit.{none}")
    return f"{lead} could not be set against a market size or a count of customers.{none}"


def _goal_money(aim: Mapping[str, Any], counted: Mapping[str, Any] | None, currency: str) -> str | None:
    if not aim.get("revenue") or aim.get("in"):
        return None
    lead = (f"That is {_money(aim['revenue'], currency)} a year at the founder's price"
            if aim["kind"] != "money" else "That is")
    if aim.get("of_market") is not None:
        return f"{lead}{',' if aim['kind'] != 'money' else ''} {_part(aim['of_market'])} of the whole market sized above."
    if aim.get("of_limit") is not None:
        whose = f"these {counted['unit']}" if counted else "these customers"
        return (f"{lead}{',' if aim['kind'] != 'money' else ''} {_part(aim['of_limit'])} of what {whose} spend on the wider category "
                "shown as the upper limit.")
    return f"{lead}." if aim["kind"] != "money" else None


def _capacity_said(cap: Mapping[str, Any], counted: Mapping[str, Any] | None, currency: str) -> str:
    many = _count(cap["most"], cap["unit"])
    if cap["a_year"]:
        text = f"Stated capacity is {many} a year"
        if cap.get("revenue"):
            text += f", {_money(cap['revenue'], currency)} at the founder's price"
    else:
        text = f"The founder's stated limit is {many}"
    if counted and cap.get("of_customers") is not None:
        text += f": {_one_in(cap['of_customers'], counted['unit'])}"
    elif counted and cap.get("per_customer") is not None:
        text += f": {_each(cap['per_customer'], counted['unit'], cap['a_year'])}"
    text += ". The business cannot serve more than that, whatever the demand."
    uses = cap.get("goal_uses")
    if uses is not None:
        text += (f" The goal uses {_part(uses)} of it." if uses <= 1 else
                 f" The goal is {uses:.1f} times it.")
    return text


# --------------------------------------------------------------------------- checks
def validate(block: Any) -> None:
    if not isinstance(block, dict):
        raise ValueError("the share figures must be a record")
    if block.get("per_seller") is not None and not (block.get("customers") or {}).get("within_reach"):
        raise ValueError("customers for each seller needs customers counted within reach")
    for name in ("customers", "sellers", "even", "goal", "capacity", "outside"):
        if block.get(name) is not None and not isinstance(block[name], dict):
            raise ValueError(f"share {name} must be a record or null")
    for name, fields in (("customers", ("unit", "geography")), ("goal", ("said", "unit", "kind")),
                         ("capacity", ("said", "unit")), ("sellers", ("basis",))):
        part = block.get(name)
        if part is not None and not all(isinstance(part.get(f), str) for f in fields):
            raise ValueError(f"share {name} needs its {' and '.join(fields)} in words")
    for name, field in (("customers", "value"), ("sellers", "count"), ("even", "share"),
                        ("capacity", "most")):
        part = block.get(name)
        if part is not None and (base.finite_number(part.get(field)) is None or part[field] < 0):
            raise ValueError(f"share {name} needs a number")
    aim = block.get("goal")
    if aim is not None and not (base.finite_number(aim.get("units")) or base.finite_number(aim.get("revenue"))):
        raise ValueError("share goal needs a count of sales or a sum of money")
    split = block.get("even")
    if split is not None and not 0 < split["share"] <= 0.5:
        raise ValueError("an even split is at most a half")
    # A split over rivals only found is not refused here: validate also runs on the stored
    # sections a rewrite reads, and an older report would then fail to be rewritten. `even`
    # never makes one now and `lines` never shows one.
    if block.get("per_seller") is not None and base.finite_number(block["per_seller"]) is None:
        raise ValueError("customers for each seller must be a number or null")
