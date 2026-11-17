"""A venture's standard economics, worked out in code from what the founder stated.

Before 2026-11-13 the writer did this arithmetic itself, so a margin, a break-even or a
lifetime value was whatever it wrote, and a number guard could not tell its arithmetic
from invention: with derived arithmetic allowed, 94% of random numbers passed. Here each
figure is computed once, by formula, and the writer quotes it.

Each figure is {key, label, value, unit, formula, basis}: basis "founder" when the founder
stated it, "calculated" when it follows from founder figures. A figure is left out when
its inputs were not stated; nothing is assumed.
"""
from __future__ import annotations

import re
from typing import Any

from . import base, founder_costs, revenue_plan, sizing

#: The cost of one sale, said with "cost": "each lesson costs us about $12".
_COSTS = re.compile(r"\bcosts?\b(?:\s+\w+){0,3}?\s+(?:about\s+|around\s+|roughly\s+)?([$£€])(\d[\d,]*(?:\.\d+)?)",
                    re.I)
_AMOUNT = re.compile(r"([$£€])(\d[\d,]*(?:\.\d+)?)")
_BARE_CHARGE = re.compile(r"\bcharges?\s+(?:about\s+|around\s+)?([$£€])(\d[\d,]*(?:\.\d+)?)", re.I)
_CHARGE_SENTENCE = re.compile(r"[^.]*\b(?:we\s+)?charges?\b[^.]*\.?", re.I)
_CHURN = re.compile(r"churn[^.%\d]{0,40}?(\d+(?:\.\d+)?)\s?%", re.I)
_ACQUISITION = re.compile(r"([$£€])(\d[\d,]*(?:\.\d+)?)\s+(?:per|a|an|each|for\s+each)\s+(?:new\s+)?"
                          r"(?:paying\s+)?(?:subscriber|customer|user|client|signup|sign-up|member|buyer)",
                          re.I)
_ACQUISITION_NAMED = re.compile(r"\b(?:CAC|acquisition cost|cost to acquire)\b[^.$£€]{0,30}([$£€])"
                                r"(\d[\d,]*(?:\.\d+)?)", re.I)
#: Days in the month a daily break-even is stated against.
MONTH_DAYS = 30


def _number(text: str) -> float:
    return float(text.replace(",", ""))


def _figure(key: str, label: str, value: float, unit: str, formula: str,
            basis: str = "calculated") -> dict[str, Any]:
    return {"key": key, "label": label, "value": round(value, 4), "unit": unit,
            "formula": formula, "basis": basis}


def unit_cost(context: dict) -> float | None:
    """What one sale costs the founder, from the unit-cost answer.

    Said with "cost" it is that amount; given as a list of parts it is their sum; the
    price ("we charge $45") is never part of it.
    """
    text = revenue_plan._answer(context, "unit_economics")
    if not text:
        return None
    said = _COSTS.search(text)
    if said:
        return _number(said.group(2))
    parts = [_number(m.group(2)) for m in _AMOUNT.finditer(_CHARGE_SENTENCE.sub(" ", text))]
    return sum(parts) if parts else None


def _price(context: dict) -> tuple[float, str, str] | None:
    """The founder's price for one unit: per item, or per month for a subscription."""
    item = revenue_plan._item_price(context)
    if item:
        return item[0], item[1], item[2]
    annual, _, _ = sizing.founder_price(context)
    if annual:
        return annual / 12, "month", "$"
    said = _BARE_CHARGE.search(revenue_plan._answer(context, "unit_economics")
                               or revenue_plan._answer(context, "business_model"))
    return (_number(said.group(2)), "sale", said.group(1)) if said else None


def _all_answers(context: dict) -> str:
    facts = base.intake_facts(context)
    return " ".join(str(v) for v in facts.values())


def figures(context: dict) -> dict[str, Any]:
    """The venture's standard figures, each with its formula; empty when nothing is
    stated to compute from."""
    out: list[dict[str, Any]] = []
    priced = _price(context)
    cost = unit_cost(context)
    margin = None
    if priced:
        price, unit, cur = priced
        out.append(_figure("price", "Price", price, f"{cur} per {unit}", "stated", "founder"))
        if cost is not None:
            margin = price - cost
            out += [_figure("unit_cost", "Cost of one sale", cost, f"{cur} per {unit}",
                            "stated", "founder"),
                    _figure("unit_margin", "Margin on one sale", margin, f"{cur} per {unit}",
                            "price - cost of one sale")]
            if price:
                out.append(_figure("unit_margin_share", "Margin as a share of price",
                                   margin / price, "fraction", "margin / price"))
    lines = founder_costs.fixed_lines(context)
    fixed = sum(line["amount"] for line in lines) if lines else None
    cur = priced[2] if priced else founder_costs._symbol(
        *(str(v) for v in base.intake_facts(context).values()))
    if fixed:
        out += [_figure("fixed_costs_month", "Fixed costs a month", fixed, f"{cur} per month",
                        "sum of the stated fixed costs", "founder"),
                _figure("fixed_costs_year", "Fixed costs a year", fixed * 12, f"{cur} per year",
                        "monthly fixed costs x 12")]
    break_even = fixed / margin if fixed and margin and margin > 0 else None
    if break_even and priced[1] == "month":
        # A subscription is paid monthly: break-even is customers paying each month.
        out.append(_figure("break_even_month", "Paying customers needed to break even",
                           break_even, "paying customers",
                           "monthly fixed costs / monthly margin per customer"))
    elif break_even:
        unit = priced[1]
        out += [_figure("break_even_month", "Break-even a month", break_even, f"{unit}s",
                        "monthly fixed costs / margin on one sale"),
                _figure("break_even_day", "Break-even a day", break_even / MONTH_DAYS, f"{unit}s",
                        f"monthly break-even / {MONTH_DAYS}"),
                _figure("break_even_year", "Break-even a year", break_even * 12, f"{unit}s",
                        "monthly break-even x 12")]
    capacity = revenue_plan._capacity(context, priced[1]) if priced else None
    if capacity:
        top = capacity["yearly"]
        out += [_figure("capacity_year", "Most that can be sold a year", top, f"{priced[1]}s",
                        "stated capacity over a year"),
                _figure("revenue_at_capacity_year", "Revenue at full capacity a year",
                        top * priced[0], f"{priced[2]} per year", "yearly capacity x price")]
        if break_even:
            out.append(_figure("break_even_share_of_capacity", "Share of capacity break-even needs",
                               break_even / (top / 12), "fraction",
                               "monthly break-even / monthly capacity"))
    out += _target(context, priced, capacity, fixed, cur)
    out += _lifetime(context, priced, margin, cur)
    return {"figures": out}


def _target(context: dict, priced, capacity, fixed, cur: str) -> list[dict[str, Any]]:
    """A first-year revenue target, set against capacity and a year of fixed costs."""
    text = revenue_plan._answer(context, "success_target")
    money = revenue_plan._MONEY.search(text or "")
    if not money or revenue_plan._rate(text):
        return []
    target = revenue_plan._amount(money)
    out = [_figure("target_revenue", "First-year revenue target", target, f"{cur} per year",
                   "stated", "founder")]
    if priced and capacity and target > capacity["yearly"] * priced[0]:
        out.append(_figure("target_over_capacity", "Target above revenue at full capacity",
                           target - capacity["yearly"] * priced[0], f"{cur} per year",
                           "target - revenue at full capacity"))
    if fixed and target < fixed * 12:
        out.append(_figure("target_below_fixed_costs", "Target short of a year of fixed costs",
                           fixed * 12 - target, f"{cur} per year", "yearly fixed costs - target"))
    return out


def _lifetime(context: dict, priced, margin, cur: str) -> list[dict[str, Any]]:
    """A subscriber's lifetime and its margin, set against what winning one costs."""
    answers = _all_answers(context)
    churn = _CHURN.search(answers)
    acquired = _ACQUISITION.search(answers) or _ACQUISITION_NAMED.search(answers)
    out = []
    lifetime_margin = None
    if churn and _number(churn.group(1)) > 0 and priced and priced[1] == "month" and margin:
        months = 100 / _number(churn.group(1))
        lifetime_margin = margin * months
        out += [_figure("monthly_churn", "Monthly churn", _number(churn.group(1)) / 100, "fraction",
                        "stated", "founder"),
                _figure("lifetime_months", "Average customer lifetime", months, "months",
                        "1 / monthly churn"),
                _figure("lifetime_margin", "Margin over a customer's lifetime", lifetime_margin,
                        f"{cur} per customer", "monthly margin x lifetime")]
    if acquired:
        cost = _number(acquired.group(2))
        out.append(_figure("acquisition_cost", "Cost to win a customer", cost,
                           f"{acquired.group(1)} per customer", "stated", "founder"))
        if lifetime_margin is not None:
            out.append(_figure("lifetime_margin_less_acquisition",
                               "Lifetime margin less the cost to win the customer",
                               lifetime_margin - cost, f"{cur} per customer",
                               "lifetime margin - cost to win a customer"))
    return out
