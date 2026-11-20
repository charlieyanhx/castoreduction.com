"""Yearly revenue from what the founder stated, worked out in code.

Left to the writer, one brief's first year was $12,000 in one run and $2.4B in the next,
and briefs with no target got volumes nobody stated. Year 1 is now the founder's target at
the founder's price. Later years climb to stated capacity, or follow a fixed multiple
labelled as an assumption. No target means no rows, and a target bigger than the customers
counted, or than stated capacity, is refused with the reason. None means the answers could
not be read and the writer's rows stand.

The price is what the founder charges, read from how they make money first: on Gate 2 the
unit-cost answer's "$6 per bay-hour" was taken for the price of a $45 hour. A count reached
"by month 12" is where year 1 ends, not what it averages.
"""
from __future__ import annotations

import re
from typing import Any

from . import base, sizing

NO_TARGET = ("No yearly revenue is shown because the founder stated no sales target to work "
             "it out from.")
_PERIODS = {"day": 365, "week": 52, "month": 12}
_SCALE = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6}
_NUMBER = r"(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|m|million)?\b"
_NOUN = r"[a-z]+(?:-[a-z]+)*"
_RATE = re.compile(rf"(?<![$£€\d,.]){_NUMBER}\s+({_NOUN})\s+(?:a|an|per|each)\s+(day|week|month)\b",
                   re.I)
_COUNT = re.compile(rf"(?<![$£€\d,.]){_NUMBER}\s+(?:(?:paying|active|new|regular|monthly)\s+)?([a-z]+)",
                    re.I)
_MONEY = re.compile(rf"[$£€]{_NUMBER}", re.I)
_SENTENCE = re.compile(r"(?<=[.!?;])\s+|,\s+(?=(?:he|she|they|and|but)\b)")
#: A figure someone else stated ("my old boss reckons the branch turns over £1.2m") is not
#: the founder's target: on 2026-11-18 it was read as one.
_SOMEONE_ELSE = re.compile(r"\b(?:he|she|they|his|her|their)\b|\breckons?\b|\baccording\s+to\b|"
                           r"\bmy\s+(?:old\s+|former\s+)?(?:boss|cousin|friend|brother|sister|dad|mum|"
                           r"mom|father|mother|uncle|aunt|neighbou?r|mate|colleague|manager)\b", re.I)
#: Money said by the week, day or month ("$8k a month") is a rate, not a year's revenue:
#: until 2026-11-18 it was read as the whole first-year target.
_MONEY_RATE = re.compile(r"\s*(?:a|an|per|each|/)\s*(?:day|week|month)\b", re.I)
_NOT_A_COUNT = frozenset({"a", "and", "at", "by", "days", "in", "month", "months", "of", "on", "or",
                          "percent", "per", "the", "to", "week", "weeks", "year", "years"})
_CHARGE = re.compile(rf"\bcharges?\s+(?:about\s+|around\s+)?([$£€])(\d+(?:\.\d+)?)\s+"
                     rf"(?:per|a|an|each)\s+({_NOUN})", re.I)
_ITEM_COSTS = re.compile(r"([$£€])(\d+(?:\.\d+)?)\s+([a-z]+)\s+costs?\b", re.I)
_PER_UNIT = re.compile(rf"([$£€])(\d+(?:\.\d+)?)\s+(?:per|a|an|each)\s+"
                       rf"(?!(?:day|week|month|year)\b)({_NOUN})", re.I)
#: Where a price is said, and how: the unit-cost answer gives prices only in these two forms,
#: because its "per item" amounts are what an item costs the founder.
_PRICE_SAID = (("business_model", (_CHARGE, _ITEM_COSTS, _PER_UNIT)),
               ("pricing", (_CHARGE, _ITEM_COSTS, _PER_UNIT)),
               ("unit_economics", (_CHARGE, _ITEM_COSTS)))
_TIER = re.compile(r"\b([A-Z][a-z]+)\s+([$£€])(\d+(?:\.\d+)?)\s+(?:a|per)\s+month\b")
_MIX = re.compile(r"(\d{1,3})\s?%\s+([A-Z][a-z]+)")
_BY_YEAR_END = re.compile(r"\bby (?:the )?(?:end of )?(?:month 12|month twelve|year[- ]end|"
                          r"(?:the )?end of (?:the )?(?:first )?year)\b", re.I)


def answer_to(context: dict, name: str) -> str:
    """What the founder said, never what a model inferred from it."""
    record = base.attribute(context, name)
    stated = record.get("value") if record.get("basis") == "customer_stated" else None
    return base.intake_facts(context).get(name) or (stated if isinstance(stated, str) else "")


def _amount(match: re.Match) -> float:
    return float(match.group(1).replace(",", "")) * _SCALE.get((match.group(2) or "").lower(), 1)


def _singular(noun: str) -> str:
    noun = noun.lower()
    if noun.endswith("ies"):
        return noun[:-3] + "y"
    return noun[:-1] if noun.endswith("s") and not noun.endswith("ss") else noun


def singular(noun: str) -> str:
    """A noun's singular, as this module reads units: "visits" is "visit"."""
    return _singular(noun)


def _rates(text: str) -> list[dict]:
    return [{"amount": _amount(m), "noun": m.group(3).lower(), "period": m.group(4).lower(),
             "yearly": _amount(m) * _PERIODS[m.group(4).lower()]} for m in _RATE.finditer(text)]


def _rate(text: str) -> dict | None:
    found = _rates(text)
    return found[0] if found else None


def _comparable(noun: str, unit: str) -> bool:
    """A bay-hour is an hour of capacity; a drink is a drink."""
    a, b = _singular(noun), _singular(unit)
    return a == b or a.endswith(f"-{b}") or b.endswith(f"-{a}")


#: A rate said as a hope for the first months, not a limit: "maybe 40 a week at first".
_STARTING = re.compile(r"\b(?:at first|initially|maybe|perhaps|expect(?:ed|s)?|hope|estimate)\b",
                       re.I)


#: What bounds a rate within its sentence: "5 a day, 5 days a week, 48 working weeks a year".
_DAYS_A_WEEK = re.compile(r"\b([1-7])\s+days?\s+(?:a|per|each)\s+week\b", re.I)
_WEEKS_A_YEAR = re.compile(r"\b([1-5]?\d)\s+(?:working\s+)?weeks?\s+(?:a|per|each)\s+year\b", re.I)
#: A rate stated for each of something the venture has several of: "Each van can do 5".
_EACH_RESOURCE = re.compile(r"\beach\s+([a-z]+)\s+(?:can|could|will|would|does|do)\b", re.I)
_HOW_MANY = {"two": 2, "both": 2, "three": 3, "four": 4, "five": 5, "six": 6}


def _bounded(rate: dict, sentence: str) -> dict:
    """A daily or weekly rate over the days and weeks the sentence says it runs, instead
    of every day of the year (2026-11-19: "5 jobs a day, 5 days a week, 48 weeks a year"
    was read as 5 x 365)."""
    days, weeks = _DAYS_A_WEEK.search(sentence), _WEEKS_A_YEAR.search(sentence)
    per_year = int(weeks.group(1)) if weeks else 52
    if rate["period"] == "day" and (days or weeks):
        worked = (int(days.group(1)) if days else 7) * per_year
        # The days worked a year, so a daily break-even is per working day (2026-11-20).
        return {**rate, "yearly": rate["amount"] * worked, "days_a_year": worked}
    elif rate["period"] == "week" and weeks:
        yearly = rate["amount"] * per_year
    else:
        return rate
    return {**rate, "yearly": yearly}


def _how_many(context: dict, resource: str) -> int | None:
    """How many of a resource the answers say there are: "two vans", "both vans", "3 chairs"."""
    said = " ".join(str(v) for v in base.intake_facts(context).values())
    noun = re.escape(_singular(resource.lower()))
    m = re.search(rf"\b(\d{{1,2}}|{'|'.join(_HOW_MANY)})\s+{noun}s?\b", said, re.I)
    if not m:
        return None
    word = m.group(1).lower()
    return _HOW_MANY.get(word) or int(word)


def _capacity_rates(context: dict, unit: str, *, starting: bool) -> list[dict]:
    """The capacity answer's rates in the unit sold, from its limits or its hedged
    starting estimates. A rate for each of several resources counts them all; when how
    many is not said, that rate is left out rather than read as the whole capacity."""
    sentences = re.split(r"(?<=[.!?])\s+", answer_to(context, "service_capacity") or "")
    found = []
    for sentence in sentences:
        if bool(_STARTING.search(sentence)) != starting:
            continue
        each = _EACH_RESOURCE.search(sentence)
        times = _how_many(context, each.group(1)) if each else 1
        if times is None:
            continue
        for rate in _rates(sentence):
            if _comparable(rate["noun"], unit):
                rate = _bounded(rate, sentence)
                found.append({**rate, "yearly": rate["yearly"] * times})
    return found


def stated_capacity(context: dict, unit: str) -> dict | None:
    """The most the founder says can be served, in the unit sold. The largest is used:
    "open 70 hours a week, so 210 bay-hours" means 210. A starting estimate ("maybe 40
    a week at first") is not a limit and is left out (2026-11-17)."""
    found = _capacity_rates(context, unit, starting=False)
    return max(found, key=lambda r: r["yearly"], default=None)


def starting_volume(context: dict, unit: str) -> dict | None:
    """What the founder expects to sell at first, when the capacity answer hedges a rate
    as a starting estimate."""
    return next(iter(_capacity_rates(context, unit, starting=True)), None)


def _customers(text: str) -> dict | None:
    return next(({"amount": _amount(m), "noun": m.group(3).lower()} for m in _COUNT.finditer(text)
                 if m.group(3).lower() not in _NOT_A_COUNT), None)


def item_price(context: dict) -> tuple[float, str, str] | None:
    """The founder's price for one item, its unit and currency: what they charge."""
    for name, patterns in _PRICE_SAID:
        text = answer_to(context, name)
        for pattern in patterns:
            for match in pattern.finditer(text):
                # Only "£4 a dog" can be a cost: "charges £45 per groom" and "a £14 basket
                # costs" say a price in their own words.
                if pattern is not _PER_UNIT or not _in_a_cost(text, match.start()):
                    return float(match.group(2)), _singular(match.group(3)), match.group(1)
    return None


#: What the founder spends, said in the clause before an amount: "products cost about £4".
_COST_WORDS = re.compile(r"\b(?:costs?|spend|spends|spent|expenses?|supplies|stock)\b", re.I)


def _in_a_cost(text: str, at: int) -> bool:
    """An amount in a sentence about what the founder spends is not their price
    (2026-11-20, live: "Shampoo and products cost about £4 a dog" was read as the price)."""
    start = max(text.rfind(c, 0, at) for c in ".;!?,\n") + 1
    return bool(_COST_WORDS.search(text[start:at]))


def monthly_tiers(context: dict) -> list[tuple[str, float, str]]:
    """The founder's monthly plans as (name, price, currency sign): "Starter $39 a month"."""
    text = answer_to(context, "business_model") or answer_to(context, "pricing") or ""
    return [(m.group(1), float(m.group(3)), m.group(2)) for m in _TIER.finditer(text)]


def _tier_price(context: dict) -> tuple[float, str] | None:
    """A yearly price weighted by the tier mix the founder expects; None without a full mix."""
    text = answer_to(context, "business_model") or answer_to(context, "pricing")
    found = list(_TIER.finditer(text))
    tiers = {m.group(1): float(m.group(3)) for m in found}
    mix = {m.group(2): float(m.group(1)) for m in _MIX.finditer(text)}
    if len(tiers) < 2 or not mix or not set(mix) <= set(tiers) or abs(sum(mix.values()) - 100) > 1:
        return None
    monthly = sum(tiers[name] * share / 100 for name, share in mix.items())
    said = ", ".join(f"{share:g}% {name}" for name, share in mix.items())
    cur = found[0].group(2) if found else "$"
    return monthly * 12, f"at the expected mix of {said}, {cur}{monthly:g} a month on average"


def _market(context: dict) -> dict | None:
    """The largest count of customers in the founder's first market."""
    raw = ((base.upstream(context, "market_size") or {}).get("metrics") or {}).get("figures")
    figures = [read[0] for item in raw or [] if (read := sizing.read_figure(item))[0]]
    where = answer_to(context, "geography") or None
    return max(sizing.customer_base(figures, None, where)[0], key=lambda f: f["value"], default=None)


def _row(year: int, units: float, unit: str, price: float, basis: str) -> dict[str, Any]:
    units = round(units)
    return {"year": str(year), "units": units, "unit": unit, "price": price,
            "revenue": round(units * price, 2), "basis": basis}


def _multiples(first: float, unit: str, price: float, basis: str, most: float | None,
               limit: str = "the customers counted") -> list[dict]:
    """Year 1, then a fixed assumption, never past the customers counted or capacity."""
    def later(year: int, times: str) -> dict:
        units, held = first * year, bool(most and first * year > most)
        return _row(year, most if held else units, unit, price,
                    f"Assumed for illustration: {times} year 1."
                    + (f" Held at {limit}." if held else ""))

    return [_row(1, first, unit, price, basis), later(2, "twice"), later(3, "three times")]


def _from_rate(goal: dict, context: dict, money: str) -> dict | None:
    """A target such as 200 drinks a day, climbing to stated capacity when there is one."""
    capacity = stated_capacity(context, goal["noun"])
    said = f"{goal['amount']:,.0f} {goal['noun']} a {goal['period']}"
    if capacity and goal["yearly"] > capacity["yearly"]:
        limit = f"{capacity['amount']:,.0f} {capacity['noun']} a {capacity['period']}"
        return {"years": [], "reason": f"The target of {said} is more than the stated capacity of "
                                       f"{limit}, so no revenue was worked out from it."}
    item = item_price(context)
    if item is None:
        return None
    price, unit, cur = item[0], _singular(goal["noun"]), item[2]
    basis = (f"{said} for a full year at {cur}{price:g}."
             + (f" The founder's own target is {money}." if money else ""))
    first = goal["yearly"]
    if capacity is None:
        return {"years": _multiples(first, unit, price, basis, None), "reason": None}
    top = capacity["yearly"]
    climb = (f"Assumed: a steady climb to the stated capacity of {capacity['amount']:,.0f} "
             f"{capacity['noun']} a {capacity['period']} by year 3.")
    return {"years": [_row(1, first, unit, price, basis),
                      _row(2, (first + top) / 2, unit, price, climb),
                      _row(3, top, unit, price, climb)], "reason": None}


def _from_customers(goal: dict, context: dict, market: dict | None) -> dict | None:
    """A target such as 100 paying clinics, at the founder's yearly price."""
    if market and goal["amount"] > market["value"]:
        return {"years": [], "reason": (
            f"The target of {goal['amount']:,.0f} {goal['noun']} is more than the "
            f"{market['value']:,.0f} {market['unit']} counted ({market['geography']}), so no "
            "revenue was worked out from it.")}
    annual, mix = sizing.founder_price(context)[0], ""
    if annual is None and (tiered := _tier_price(context)):
        annual, mix = tiered[0], f", {tiered[1]}"
    if annual is None:
        return None
    unit, per = _singular(goal["noun"]), sizing.priced_per(context)
    floor = f", at one {per} each, which is a floor" if per and per != unit and not mix else ""
    basis = f"{goal['amount']:,.0f} {goal['noun']} paying for all twelve months{floor}{mix}."
    years = _multiples(goal["amount"], unit, annual, basis, market["value"] if market else None)
    if goal.get("by_year_end"):
        # The count is where year 1 ends, so a year at that count is a run rate, not year 1.
        average = goal["amount"] / 2
        years[0] = _row(1, average, unit, annual, (
            f"A straight ramp from none to {goal['amount']:,.0f} {goal['noun']} by month 12, so "
            f"about {average:,.0f} pay on average through year 1{mix}. Assumed: no ramp was given."))
    return {"years": years, "reason": None}


def _from_money(target: float, cur: str, context: dict, market: dict | None) -> dict | None:
    """A target such as $120,000, as the sales that reach it at the founder's price."""
    annual, item = sizing.founder_price(context)[0], item_price(context)
    if annual:
        price, unit = annual, "customer"
    elif item:
        price, unit, cur = item
    else:
        return None
    units = target / price
    capacity = None if annual else stated_capacity(context, unit)
    if capacity and units > capacity["yearly"]:
        top = capacity["yearly"]
        return {"years": [], "reason": (
            f"The target of {cur}{target:,.0f} needs {units:,.0f} {unit}s a year at "
            f"{cur}{price:g}, more than the {top:,.0f} the stated capacity allows "
            f"({cur}{top * price:,.0f} a year at most), so no revenue was worked out from it.")}
    basis = f"The founder's target of {cur}{target:,.0f} at {cur}{price:g} each."
    most = capacity["yearly"] if capacity else market["value"] if market and annual else None
    limit = "stated capacity" if capacity else "the customers counted"
    return {"years": _multiples(units, unit, price, basis, most, limit), "reason": None}


def plan(context: dict) -> dict | None:
    """{"years", "reason"} from the founder's answers; None when they could not be read."""
    target = answer_to(context, "success_target")
    if not target:
        return {"years": [], "reason": NO_TARGET}
    money = _MONEY.search(target)
    said = f"{money.group(0)[0]}{_amount(money):,.0f}" if money else ""
    rate = _rate(target)
    if rate:
        return _from_rate(rate, context, said)
    market = _market(context)
    customers = _customers(target)
    if customers:
        customers["by_year_end"] = bool(_BY_YEAR_END.search(target))
        return _from_customers(customers, context, market)
    return _from_money(_amount(money), money.group(0)[0], context, market) if money else None


def money_target(text: str) -> float | None:
    """A revenue target given as money ("$150,000 in year one"); None when the target
    is a rate of sales or names no amount."""
    text = " ".join(part for part in _SENTENCE.split(text or "") if not _SOMEONE_ELSE.search(part))
    money = _MONEY.search(text)
    if not money or _rate(text) or _MONEY_RATE.match(text, money.end()):
        return None
    return _amount(money)
