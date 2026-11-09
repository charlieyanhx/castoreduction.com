"""Yearly revenue from what the founder stated, worked out in code.

Left to the writer, one brief's first year was $12,000 in one run and $2.4B in the next,
and briefs with no target got volumes nobody stated. Year 1 is now the founder's target at
the founder's price. Later years climb to stated capacity, or follow a fixed multiple
labelled as an assumption. No target means no rows, and a target bigger than the customers
counted, or than stated capacity, is refused with the reason. None means the answers could
not be read and the writer's rows stand.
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
_RATE = re.compile(rf"(?<![$\d,.]){_NUMBER}\s+([a-z]+)\s+(?:a|an|per|each)\s+(day|week|month)\b",
                   re.I)
_COUNT = re.compile(rf"(?<![$\d,.]){_NUMBER}\s+(?:(?:paying|active|new|regular|monthly)\s+)?([a-z]+)",
                    re.I)
_MONEY = re.compile(rf"\${_NUMBER}", re.I)
_NOT_A_COUNT = frozenset({"a", "and", "at", "by", "days", "in", "month", "months", "of", "on", "or",
                          "percent", "per", "the", "to", "week", "weeks", "year", "years"})
_ITEM_PRICE = (re.compile(r"\$(\d+(?:\.\d+)?)\s+([a-z]+)\s+costs?\b", re.I),
               re.compile(r"\$(\d+(?:\.\d+)?)\s+(?:per|a|an|each)\s+(?!day|week|month|year)([a-z]+)",
                          re.I))


def _answer(context: dict, name: str) -> str:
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


def _rate(text: str) -> dict | None:
    match = _RATE.search(text)
    return match and {"amount": _amount(match), "noun": match.group(3).lower(),
                      "period": match.group(4).lower(),
                      "yearly": _amount(match) * _PERIODS[match.group(4).lower()]}


def _customers(text: str) -> dict | None:
    return next(({"amount": _amount(m), "noun": m.group(3).lower()} for m in _COUNT.finditer(text)
                 if m.group(3).lower() not in _NOT_A_COUNT), None)


def _item_price(context: dict) -> tuple[float, str] | None:
    for name in ("unit_economics", "business_model", "pricing"):
        for pattern in _ITEM_PRICE:
            match = pattern.search(_answer(context, name))
            if match:
                return float(match.group(1)), _singular(match.group(2))
    return None


def _market(context: dict) -> dict | None:
    """The largest count of customers in the founder's first market."""
    raw = ((base.upstream(context, "market_size") or {}).get("metrics") or {}).get("figures")
    figures = [read[0] for item in raw or [] if (read := sizing.read_figure(item))[0]]
    where = _answer(context, "geography") or None
    return max(sizing.customer_base(figures, None, where)[0], key=lambda f: f["value"], default=None)


def _row(year: int, units: float, unit: str, price: float, basis: str) -> dict[str, Any]:
    units = round(units)
    return {"year": str(year), "units": units, "unit": unit, "price": price,
            "revenue": round(units * price, 2), "basis": basis}


def _multiples(first: float, unit: str, price: float, basis: str, most: float | None) -> list[dict]:
    """Year 1, then a fixed assumption, never past the customers counted."""
    def later(year: int, times: str) -> dict:
        units, held = first * year, bool(most and first * year > most)
        return _row(year, most if held else units, unit, price,
                    f"Assumed for illustration: {times} year 1."
                    + (" Held at the customers counted." if held else ""))

    return [_row(1, first, unit, price, basis), later(2, "twice"), later(3, "three times")]


def _from_rate(goal: dict, context: dict, money: str) -> dict | None:
    """A target such as 200 drinks a day, climbing to stated capacity when there is one."""
    capacity = _rate(_answer(context, "service_capacity"))
    if capacity and _singular(capacity["noun"]) != _singular(goal["noun"]):
        capacity = None
    said = f"{goal['amount']:,.0f} {goal['noun']} a {goal['period']}"
    if capacity and goal["yearly"] > capacity["yearly"]:
        limit = f"{capacity['amount']:,.0f} {capacity['noun']} a {capacity['period']}"
        return {"years": [], "reason": f"The target of {said} is more than the stated capacity of "
                                       f"{limit}, so no revenue was worked out from it."}
    item = _item_price(context)
    if item is None:
        return None
    price, unit = item[0], _singular(goal["noun"])
    basis = (f"{said} for a full year at ${price:g}."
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
    annual = sizing.founder_price(context)[0]
    if annual is None:
        return None
    unit, per = _singular(goal["noun"]), sizing.priced_per(context)
    floor = f", at one {per} each, which is a floor" if per and per != unit else ""
    basis = f"{goal['amount']:,.0f} {goal['noun']} paying for all twelve months{floor}."
    return {"years": _multiples(goal["amount"], unit, annual, basis,
                                market["value"] if market else None), "reason": None}


def _from_money(target: float, context: dict, market: dict | None) -> dict | None:
    """A target such as $120,000, as the sales that reach it at the founder's price."""
    annual, item = sizing.founder_price(context)[0], _item_price(context)
    price, unit = (annual, "customer") if annual else item or (None, None)
    if price is None:
        return None
    basis = f"The founder's target of ${target:,.0f} at ${price:g} each."
    return {"years": _multiples(target / price, unit, price, basis,
                                market["value"] if market and annual else None), "reason": None}


def plan(context: dict) -> dict | None:
    """{"years", "reason"} from the founder's answers; None when they could not be read."""
    target = _answer(context, "success_target")
    if not target:
        return {"years": [], "reason": NO_TARGET}
    money = _MONEY.search(target)
    rate = _rate(target)
    if rate:
        return _from_rate(rate, context, f"${_amount(money):,.0f}" if money else "")
    market = _market(context)
    customers = _customers(target)
    if customers:
        return _from_customers(customers, context, market)
    return _from_money(_amount(money), context, market) if money else None
