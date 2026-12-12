"""Yearly revenue from what the founder stated, worked out in code.

Left to the writer, one brief's first year was $12,000 in one run and $2.4B in the next,
and briefs with no target got volumes nobody stated. Year 1 is now the founder's target at
the founder's price. Later years hold where year 1 leaves them, with the most the business
could do beside them where the founder gave a capacity or a limit (`_held`). No target means no rows, and a target bigger than the customers
counted, or than stated capacity, is refused with the reason. None means the answers could
not be read and the writer's rows stand.

The price, the capacity and the goal are the founder's typed figures (quantity.py), each
checked against their words; nothing is read from the words a second time. A count
reached "by month 12" is where year 1 ends, not what it averages.
"""
from __future__ import annotations

import math
import re
from typing import Any

from . import base, lineage, sizing

NO_TARGET = ("No yearly revenue is shown because the founder stated no sales target to work "
             "it out from.")
_PER_YEAR = {"day": 365, "week": 52, "month": 12, "year": 1}
#: A goal for the end of the second year, not the first.
_BY_YEAR_TWO = re.compile(r"\b(?:year\s+(?:two|2)|(?:the\s+)?second\s+year|two\s+years|2\s+years|24\s+months|month\s+24)\b",
                          re.I)
def answer_to(context: dict, name: str) -> str:
    """What the founder said, never what a model inferred from it."""
    record = base.attribute(context, name)
    stated = record.get("value") if record.get("basis") == "customer_stated" else None
    return base.intake_facts(context).get(name) or (stated if isinstance(stated, str) else "")


def _singular(noun: str) -> str:
    noun = noun.lower()
    if noun.endswith("ies"):
        return noun[:-3] + "y"
    return noun[:-1] if noun.endswith("s") and not noun.endswith("ss") else noun


def singular(noun: str) -> str:
    """A noun's singular, as this module reads units: "visits" is "visit"."""
    return _singular(noun)


#: Units of measure: a cost per ton or per hour is never the sale under another word.
_MEASURE = frozenset({"ton", "tonne", "kg", "kilo", "lb", "pound", "ounce", "oz", "gram", "litre",
                      "liter", "gallon", "mile", "km", "hour", "minute", "foot", "metre", "meter",
                      "yard", "acre"})
_COST_PER = re.compile(r"[$£€]\s?\d[\d,.]*\s+(?:per|a|an|each)\s+([a-z]+)", re.I)
#: Who buys, as against what is sold: a cost per client is not a cost per sale.
_BUYER = re.compile(r"^(?:client|customer|account|member|subscriber|household|famil|person|"
                    r"people|business|compan|office|site|user)", re.I)


def same_sale(context: dict, word: str, unit: str) -> bool:
    """Whether a noun is the sale under another word: "$7 a dog" and "6 dogs a day" beside
    "$110 a groom". It is when the founder counts their capacity in it, or prices a cost by
    it and never says how many of it a sale or a customer has. A stated count ("about 35
    plants", "2 visits a month"), a buyer ("per client") or a unit of measure is a different
    unit. Until 2026-12-01 any other word was, so the margin on a job priced one way and
    costed another fell to the writer."""
    word, unit = _singular(word), _singular(unit or "")
    if not unit or word == unit or word in _MEASURE or word in _PER_YEAR or _BUYER.match(word):
        return False
    facts = base.intake_facts(context)
    elsewhere = " ".join(str(v) for k, v in facts.items() if k != "service_capacity")
    # "35 plants", "2 monthly visits": a count. "$6 a house" is a price by it, not a count.
    if re.search(rf"\b\d[\d,]*\s+(?:(?!(?:a|an|per|each)\b)[a-z]+\s+)?{re.escape(word)}s?\b",
                 elsewhere, re.I):
        return False
    costed = {_singular(m.group(1).lower()) for m in _COST_PER.finditer(str(facts.get("unit_economics") or ""))}
    return word in costed


def stated_capacity(context: dict, unit: str) -> dict | None:
    """The most the founder says can be served a year, in the unit sold: the typed capacity,
    put in that unit through the founder's own ratios (quantity.FounderNumbers.capacity).
    None when none was typed or it cannot be put in that unit: the review page asks."""
    from ..quantity import founder_numbers, not_known

    if not_known(context, "capacity"):
        return None
    typed = founder_numbers(context).capacity(unit)
    if typed:
        lineage.read("capacity", typed["yearly"], text=typed["said"], field="service_capacity", how="typed",
                     note="put in the unit sold and over a year by quantity.FounderNumbers.capacity")
    return typed or None


def item_price(context: dict) -> tuple[float, str, str] | None:
    """The founder's typed price for one item, its unit and currency sign: a price per use,
    not one billed by the calendar. None when there is none; nothing is read from the words."""
    from ..quantity import founder_numbers, not_known

    if not_known(context, "price"):
        return None
    numbers = founder_numbers(context)
    typed = numbers.price()
    if numbers.paid_by_commission():
        # A commission business: the typed price or none, never the words (a review).
        if typed is None:
            return None
        lineage.read("price", float(typed.amount), typed)
        return float(typed.amount), typed.per or "sale", typed.sign or "$"
    if typed is not None and typed.per and not typed.period:
        lineage.read("price", float(typed.amount), typed)
        return float(typed.amount), typed.per, typed.sign or "$"
    return None


def monthly_prices(context: dict) -> list[tuple[str, float, str]]:
    """The founder's typed prices billed by the month, as (name, amount, sign): the name is
    the reader's label for a plan where it gave one, else "price". Empty for a business paid
    a commission, or when the founder does not know the price yet."""
    from ..quantity import founder_numbers, not_known

    numbers = founder_numbers(context)
    if not_known(context, "price") or numbers.paid_by_commission():
        return []
    return [(q.label or "price", float(q.amount), q.sign or "$") for q in numbers.prices()
            if q.period == "month" and q.amount]


def _market(context: dict) -> dict | None:
    """The largest count of customers in the founder's first market."""
    raw = ((base.upstream(context, "market_size") or {}).get("metrics") or {}).get("figures")
    figures = [read[0] for item in raw or [] if (read := sizing.read_figure(item))[0]]
    where = answer_to(context, "geography") or None
    return max(sizing.customer_base(figures, None, where)[0], key=lambda f: f["value"], default=None)


def _row(year: int, units: float, unit: str, price: float, basis: str, up_to: dict | None = None) -> dict[str, Any]:
    units = round(units)
    row = {"year": str(year), "units": units, "unit": unit, "price": price,
           "revenue": round(units * price, 2), "basis": basis, **({"up_to": up_to} if up_to else {})}
    lineage.made(row, read=("goal", "capacity", "price"), helpers=("_row", "_held", "later"))
    return row


def _held(first: float, unit: str, price: float, basis: str, most: float | None,
          limit: str = "the customers counted", of: str = "year 1", *, own: bool = False,
          a_year: bool = True) -> list[dict]:
    """Year 1, then years 2 and 3 as two things that are known: sales held where year 1
    leaves them, and the most the business itself could do, where the founder gave one
    (the stated capacity, or their own limit).

    Until 2026-12-10 year 2 was "twice year 1" and year 3 "three times", or a climb to
    capacity "by year 3": numbers nobody gave and nothing supports (step 7 of the spectrum
    plan). Nothing the founder said or the research found says how sales change after the
    first year, so no point between the two is picked. The row's own figure is the lower
    one; the upper is kept beside it as `up_to`, and only when it is the business's `own`
    limit: every customer counted in the market is a cap on the rows and no forecast of
    them (a review, 2026-12-10: "at most" 50,883 clinics). `a_year` is whether the units
    are sold in a year or are a count of customers held."""
    from ..quantity import _plural

    first = round(first)
    cap = math.floor(most) if most else None
    level = min(first, cap) if cap else first
    top = cap if own and cap and cap > level else None
    if cap and first > cap:
        # Year 1 is above the limit, so the later years are the limit and not year 1.
        held = f"Assumed: sales hold at {limit}, which {of} is above, since nothing says how they change after that."
    else:
        held = f"Assumed: sales hold at {of}, since nothing says how they change after the first year."
    if top:
        held += f" The most they could be is {top:,} {_plural(unit, top)}{' a year' if a_year else ''}: {limit}."

    def later(year: int) -> dict:
        return _row(year, level, unit, price, held,
                    {"units": top, "unit": unit, "revenue": round(top * price, 2), "limit": limit} if top else None)

    return [_row(1, first, unit, price, basis), later(2), later(3)]


def _many(goal: dict) -> str:
    """What a goal counts, in the plural its amount takes: a typed unit is kept singular
    ("250 team" was printed, 2026-12-11)."""
    from ..quantity import _plural

    return _plural(_singular(goal["noun"]), goal["amount"]).replace("-", " ")


def _rate_met(goal: dict, price: float | None) -> dict:
    """A rate of sales as a year at that rate (the share figures read it, share.py)."""
    return {"kind": "rate", "said": f"{goal['amount']:,.0f} {_many(goal)} a {goal['period']}",
            "units": goal["yearly"], "unit": _singular(goal["noun"]), "price": price, "a_year": True}


def _from_rate(goal: dict, context: dict, money: str) -> dict | None:
    """A target such as 200 drinks a day, climbing to stated capacity when there is one."""
    capacity = stated_capacity(context, goal["noun"])
    said = f"{goal['amount']:,.0f} {_many(goal)} a {goal['period']}"
    item = item_price(context)
    met = _rate_met(goal, item[0] if item else None)
    if capacity and goal["yearly"] > capacity["yearly"]:
        limit = f"{capacity['amount']:,.0f} {capacity['noun']} a {capacity['period']}"
        return {"years": [], "goal": met,
                "reason": f"The target of {said} is more than the stated capacity of "
                          f"{limit}, so no revenue was worked out from it."}
    if item is None:
        return None
    price, unit, cur = item[0], _singular(goal["noun"]), item[2]
    basis = (f"{said} for a full year at {cur}{price:g}."
             + (f" The founder's own target is {money}." if money else ""))
    first = goal["yearly"]
    if capacity is None:
        return {"years": _held(first, unit, price, basis, None), "reason": None, "goal": met}
    limit = (f"the stated capacity of {capacity['amount']:,.0f} {capacity['noun']} a {capacity['period']}")
    return {"years": _held(first, unit, price, basis, capacity["yearly"], limit, own=True), "reason": None, "goal": met}


def _from_customers(goal: dict, context: dict, market: dict | None) -> dict | None:
    """A target such as 100 paying clinics, at the founder's yearly price."""
    from ..quantity import _plural

    # The typed unit is kept in the singular: "600 subscriber" (a paid run, 2026-12-09).
    met = {"kind": "count", "said": f"{goal['amount']:,.0f} {_plural(_singular(goal['noun']), goal['amount'])}",
           "units": goal["amount"],
           "unit": _singular(goal["noun"]), "price": None, "a_year": False}
    if market and goal["amount"] > market["value"]:
        return {"years": [], "goal": met, "reason": (
            f"The target of {goal['amount']:,.0f} {_many(goal)} is more than the "
            f"{market['value']:,.0f} {market['unit']} counted ({market['geography']}), so no "
            "revenue was worked out from it.")}
    # In the founder's own currency: asked in dollars, a price in pounds billed by the
    # month had no year, and a UK subscription got no rows at all (found 2026-12-07).
    currency = sizing.venture_currency(context)
    # The founder's price as typed. A mix of tiers ("Starter $39, Pro $99, about 70%
    # Starter") is not read: no typed figure holds the mix, so the price the reader gave
    # stands and is shown back for the founder to confirm.
    annual, mix = sizing.founder_price(context, currency)[0], ""
    if annual is None:
        return None
    unit, per = _singular(goal["noun"]), sizing.priced_per(context, currency)
    from ..quantity import founder_numbers

    # "5 seats a clinic": a goal in clinics is priced at five seats each, not one (a review
    # of eight reports found one clinic priced as one seat, 2026-12-02).
    each = founder_numbers(context).units.factor(unit, per) if per and per != unit else None
    if each and each != 1:
        annual, mix = annual * each, f", at {each:g} {per}s a {unit}"
    floor = (f", at one {per} each, which is a floor" if per and per != unit and not mix and not each
             else "")
    basis = f"{goal['amount']:,.0f} {_many(goal)} paying for all twelve months{floor}{mix}."
    # A count reached by year end is where later years hold, not year 1's ramped average.
    of = (f"the {goal['amount']:,.0f} {_many(goal)} reached by the end of year 1"
          if goal.get("by_year_end") else "year 1")
    most, limit, own = (market["value"] if market else None), "the customers counted", False
    ceiling = founder_numbers(context).ceiling()
    if ceiling is not None and ceiling.amount and ceiling.of == unit and (most is None or ceiling.amount < most):
        # "maybe 200 inspectors before we need to hire": later years stop at the founder's
        # own limit instead of passing it unremarked (2026-12-02).
        most, limit, own = ceiling.amount, f"the founder's stated limit of {ceiling.amount:,.0f} {unit}s", True
    years = _held(goal["amount"], unit, annual, basis, most, limit, of=of, own=own, a_year=False)
    if goal.get("by_year_two"):
        # Reached at the end of year two: read as month 12, year one was twice what the
        # founder's own goal gives (found 2026-12-07).
        reached = f"{goal['amount']:,.0f} {_many(goal)}"
        ramp = f"A straight ramp from none to {reached} by the end of year 2{floor}{mix}. Assumed: no ramp was given."

        def year(number: int, units: float, said: str) -> dict:
            held = bool(most and units > most)
            return _row(number, most if held else units, unit, annual, said + (f" Held at {limit}." if held else ""))

        years = [year(1, goal["amount"] / 4, f"{ramp} About {goal['amount'] / 4:,.0f} pay on average through year 1."),
                 year(2, goal["amount"] * 3 / 4, f"{ramp} About {goal['amount'] * 3 / 4:,.0f} pay on average through year 2."),
                 year(3, goal["amount"], f"Assumed: sales hold at the {reached} reached by the end of year 2, all year.")]
    elif goal.get("by_year_end"):
        # The count is where year 1 ends, so a year at that count is a run rate, not year 1.
        average = goal["amount"] / 2
        years[0] = _row(1, average, unit, annual, (
            f"A straight ramp from none to {goal['amount']:,.0f} {_many(goal)} by month 12, so "
            f"about {average:,.0f} pay on average through year 1{floor}{mix}. Assumed: no ramp was given."))
    return {"years": years, "reason": None, "goal": {**met, "price": annual}}


def _from_money(target: float, cur: str, context: dict, market: dict | None,
                goal: dict | None = None) -> dict | None:
    """A target such as $120,000, or £10k a month, as the sales that reach it at the
    founder's price."""
    annual, item = sizing.founder_price(context, sizing.venture_currency(context))[0], item_price(context)
    if annual:
        price, unit = annual, "customer"
    elif item:
        price, unit, cur = item
    else:
        return None
    units = target / price
    capacity = None if annual else stated_capacity(context, unit)
    met = {"kind": "money", "units": units, "unit": unit, "price": price, "a_year": not annual,
           "said": (f"{goal['said']}, {cur}{target:,.0f} a year" if goal and goal["period"] != "year"
                    else f"{cur}{target:,.0f}")}
    if capacity and units > capacity["yearly"]:
        top = capacity["yearly"]
        return {"years": [], "goal": met, "reason": (
            f"The target of {cur}{target:,.0f} needs {units:,.0f} {unit}s a year at "
            f"{cur}{price:g}, more than the {top:,.0f} the stated capacity allows "
            f"({cur}{top * price:,.0f} a year at most), so no revenue was worked out from it.")}
    said = (f"{goal['said']}, {cur}{target:,.0f} a year" if goal and goal["period"] != "year"
            else f"{cur}{target:,.0f}")
    basis = f"The founder's target of {said} at {cur}{price:g} each."
    most = capacity["yearly"] if capacity else market["value"] if market and annual else None
    limit = "the stated capacity" if capacity else "the customers counted"
    return {"years": _held(units, unit, price, basis, most, limit, own=bool(capacity), a_year=not annual),
            "reason": None, "goal": met}


def _from_take_home(goal: dict, context: dict) -> dict:
    """A goal for what the founder keeps gives no yearly rows: the sales it needs are not
    a forecast, and shown as "Year 1" they read as one (2026-12-01). The figures carry what
    the goal takes (economics.sales_for_take_home)."""
    return {"years": [], "reason": (
        f"The founder's goal is to keep {goal['said']}, which is pay and not sales, so it "
        "is not shown as a year of revenue.")}


def goal_of(context: dict) -> dict | None:
    """The founder's money goal as read_target gives it: from a typed goal when the survey
    record has one, else read from the words."""
    from ..quantity import founder_numbers

    from ..quantity import not_known

    if not_known(context, "goal"):
        return None
    q = founder_numbers(context).goal()
    if q is not None and q.kind in ("goal_sales", "goal_pay") and q.amount is not None:
        period = q.period or "year"
        # "£6,000 a quarter" is 6,000 for every three months: the goal's own count of its periods.
        yearly = q.amount * _PER_YEAR[period] / q.every
        said = f"{q.sign}{q.amount:,.0f}" + (
            f" every {q.every:g} {period}s" if q.every != 1 else f" a {period}" if q.period else "")
        lineage.read("goal", yearly, q)
        return {"amount": q.amount, "sign": q.sign or "$", "period": period,
                "currency": q.currency, "yearly": yearly,
                "basis": "take_home" if q.kind == "goal_pay" else "revenue", "said": said}
    return None


def money_target_of(context: dict) -> float | None:
    """A year of the founder's sales goal in money, typed first; None otherwise."""
    from ..quantity import founder_numbers

    from ..quantity import not_known

    if not_known(context, "goal"):
        return None
    q = founder_numbers(context).goal()
    if q is not None:
        return q.amount * _PER_YEAR[q.period or "year"] / q.every if q.kind == "goal_sales" and q.amount else None
    return None


def _typed_customers(context: dict) -> dict | None:
    """A goal stated as a count of customers, typed: "60 paying clinics by the end of 2027"."""
    from ..quantity import founder_numbers

    from ..quantity import not_known

    q = None if not_known(context, "goal") else founder_numbers(context).goal()
    if q is None or q.kind != "goal_count" or q.amount is None:
        return None
    lineage.read("goal", q.amount, q)
    if q.period:
        # A goal said as so many a day, week or month is a rate of sales, not a count of
        # customers: "20 jobs a week" is 1,040 jobs a year.
        return {"amount": q.amount, "noun": q.of or "sale", "period": q.period,
                "yearly": q.amount * _PER_YEAR[q.period] / q.every, "rate": True}
    later = bool(q.by and _BY_YEAR_TWO.search(q.by))
    return {"amount": q.amount, "noun": q.of, "by_year_end": bool(q.by) and not later, "by_year_two": later}


def plan(context: dict) -> dict | None:
    """{"years", "reason"} from the founder's answers, and "goal" (what is sold in a year at
    the goal) where a goal was read; None when they could not be read."""
    from ..quantity import not_known

    if not_known(context, "goal"):
        return {"years": [], "reason": NO_TARGET}
    typed = _typed_customers(context)
    goal = goal_of(context)
    if typed is None and goal is None:
        return {"years": [], "reason": NO_TARGET}
    if typed is not None and typed.get("rate"):
        return _from_rate(typed, context, "")
    if typed is not None:
        return _from_customers(typed, context, _market(context))
    if goal["basis"] == "take_home":
        return _from_take_home(goal, context)
    return _from_money(goal["yearly"], goal["sign"], context, _market(context), goal)


def goal_met(context: dict) -> dict | None:
    """The founder's goal as a year at the goal: {"kind", "said", "units", "unit", "price",
    "a_year"}. The same reading as `plan`, which carries it; a rate of sales with no price
    to put against it gives no plan and is still a goal. None when no goal could be read,
    or when the goal is what the founder keeps (economics works out the sales for that)."""
    planned = plan(context)
    if planned and planned.get("goal"):
        return planned["goal"]
    from ..quantity import not_known

    if planned is None and not not_known(context, "goal"):
        typed = _typed_customers(context)
        if typed is not None and typed.get("rate"):
            return _rate_met(typed, None)
        goal = goal_of(context) if typed is None else None
        if goal and goal["basis"] == "revenue":
            said = goal["said"] if goal["period"] == "year" else f"{goal['said']}, {goal['sign']}{goal['yearly']:,.0f} a year"
            return {"kind": "money", "said": said, "units": None, "unit": None, "price": None,
                    "a_year": True, "revenue": goal["yearly"]}
    return None


def explain(context: dict) -> dict[str, Any]:
    """The yearly rows of `plan`, each with the function that decided it and how the
    founder's goal, capacity and price under it were read (lineage.py); the reason when
    there are no rows. For a diagnosis only."""
    with lineage.tracing() as trace:
        planned = plan(context)
        years = [{k: v for k, v in row.items() if k != "uses"} for row in trace.tree((planned or {}).get("years") or [])]
        return {"years": years, "reason": (planned or {}).get("reason") if planned else
                "no yearly rows: the goal, or a price to put against it, could not be read",
                "read": [] if years else trace.readings}
