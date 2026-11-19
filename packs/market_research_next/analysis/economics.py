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
#: "£12 a client a month" is a running cost, not the cost of winning the client
#: (read as one on 2026-11-18).
_ACQUISITION = re.compile(r"([$£€])(\d[\d,]*(?:\.\d+)?)\s+(?:per|a|an|each|for\s+each)\s+(?:new\s+)?"
                          r"(?:paying\s+)?(?:subscriber|customer|user|client|signup|sign-up|member|buyer)s?"
                          r"\b(?!\s+(?:a|per|each|every)\s+(?:month|week|year|day)\b)",
                          re.I)
_ACQUISITION_NAMED = re.compile(r"\b(?:CAC|acquisition cost|cost to acquire)\b[^.$£€]{0,30}([$£€])"
                                r"(\d[\d,]*(?:\.\d+)?)", re.I)
#: A price given as an average: "the average session is about $30".
#: "comes out around £75" and "works out at £75" too (2026-11-19: a mobile service's price
#: went unread, so its break-even fell to the writer).
_AVERAGE = re.compile(r"\baverage\s+([a-z]+)\s+(?:is|costs?|comes\s+(?:out\s+)?(?:to|at)?|"
                      r"works\s+out\s+(?:to|at)?)\s*(?:about\s+|around\s+|roughly\s+)?"
                      r"([$£€])(\d[\d,]*(?:\.\d+)?)", re.I)
#: A fee taken as a share of each sale: "card fees 1.75%", "2% payment processing".
_FEE_SHARE = re.compile(r"(?:\b(?:card|payment|processing|platform|booking|transaction)\b[^.%\d]{0,20}"
                        r"(\d+(?:\.\d+)?)\s?%|(\d+(?:\.\d+)?)\s?%\s+(?:card|payment|processing|"
                        r"platform|booking|transaction)\b)", re.I)
_AVERAGE_SENTENCE = re.compile(r"[^.]*\baverage\s+[a-z]+\s+(?:is|costs?|comes|works)\b[^.]*\.?", re.I)
#: A second, monthly stream beside a per-use price: "membership $10 a month".
_MEMBERSHIP = re.compile(r"\b(?:membership|subscription)\b[^.$£€]{0,20}([$£€])(\d+(?:\.\d+)?)\s*"
                         r"(?:a|per|each)\s+month", re.I)
_DISCOUNT = re.compile(r"(\d+(?:\.\d+)?)\s?%\s*(?:off|discount)", re.I)
_MEMBERS = re.compile(r"(\d[\d,]*)\s+(?:active\s+|paying\s+)?(?:members|subscribers)\b", re.I)
#: Days in the month a daily break-even is stated against.
MONTH_DAYS = 30


def _number(text: str) -> float:
    return float(text.replace(",", ""))


def _figure(key: str, label: str, value: float, unit: str, formula: str,
            basis: str = "calculated") -> dict[str, Any]:
    return {"key": key, "label": label, "value": round(value, 4), "unit": unit,
            "formula": formula, "basis": basis}


#: The unit a cost is said per: "£9 a visit", "each visit costs £9".
_COST_UNIT = re.compile(r"(?:\b(?:per|a|an|each)\s+([a-z]+)\b)", re.I)


def _other_unit(text: str, unit: str | None, price_text: str) -> bool:
    """The cost is said per something other than what the price is per: "£9 a visit"
    beside "£4 per plant" gave a margin of -£5 on 2026-11-18. A unit the price answer
    also names is the sale under another word ("Hire at £10 per item", "each hire")."""
    if not unit:
        return False
    said = {revenue_plan.singular(m.group(1).lower()) for m in _COST_UNIT.finditer(text)}
    priced = {revenue_plan.singular(w) for w in re.findall(r"[a-z]+", price_text.lower())}
    said -= {"month", "week", "day", "year", "time"} | priced
    return bool(said) and revenue_plan.singular(unit.lower()) not in said


def unit_cost(context: dict, unit: str | None = None, price: float | None = None) -> float | None:
    """What one sale costs the founder, from the unit-cost answer.

    Said with "cost" it is that amount; given as a list of parts it is their sum; the
    price ("we charge $45", "the average job comes out around $75") is never part of it,
    and a fee taken as a share of each sale ("card fees 2%") is that share of the price.
    None when the cost is said per a different unit from the price's.
    """
    text = revenue_plan.answer_to(context, "unit_economics")
    if not text or _other_unit(text, unit, revenue_plan.answer_to(context, "business_model") or ""):
        return None
    said = _COSTS.search(text)
    if said:
        return _number(said.group(2))
    costs = _AVERAGE_SENTENCE.sub(" ", _CHARGE_SENTENCE.sub(" ", text))
    parts = [_number(m.group(2)) for m in _AMOUNT.finditer(costs)]
    if price:
        parts += [price * _number(m.group(1) or m.group(2)) / 100 for m in _FEE_SHARE.finditer(costs)]
    return sum(parts) if parts else None


def _price(context: dict) -> tuple[float, str, str] | None:
    """The founder's price for one unit: per item, as a stated average, or per month for
    a subscription. An average is read before a monthly fee, so a membership beside a
    per-use price is not taken for the price (2026-11-17)."""
    item = revenue_plan.item_price(context)
    if item:
        return item[0], item[1], item[2]
    texts = (revenue_plan.answer_to(context, "unit_economics") or "",
             revenue_plan.answer_to(context, "business_model") or "")
    average = next((m for text in texts if (m := _AVERAGE.search(text))), None)
    if average:
        return _number(average.group(3)), average.group(1).lower(), average.group(2)
    annual, _, _ = sizing.founder_price(context)
    if annual:
        return annual / 12, "month", founder_costs.symbol(*texts)
    said = _BARE_CHARGE.search(texts[0] or texts[1])
    return (_number(said.group(2)), "sale", said.group(1)) if said else None


def price(context: dict) -> tuple[float, str, str] | None:
    """The founder's price for one unit, its unit and currency sign; None when unstated."""
    return _price(context)


def _all_answers(context: dict) -> str:
    facts = base.intake_facts(context)
    return " ".join(str(v) for v in facts.values())


def figures(context: dict) -> dict[str, Any]:
    """The venture's standard figures, each with its formula; empty when nothing is
    stated to compute from."""
    priced = _price(context)
    unit_rows, margin = _unit(context, priced)
    lines = founder_costs.fixed_lines(context)
    fixed = sum(line["amount"] for line in lines) if lines else None
    cur = priced[2] if priced else founder_costs.symbol(
        *(str(v) for v in base.intake_facts(context).values()))
    break_even = fixed / margin if fixed and margin and margin > 0 else None
    capacity = revenue_plan.stated_capacity(context, priced[1]) if priced else None
    out = (unit_rows + _fixed(fixed, cur) + _break_even(break_even, priced)
           + _capacity_rows(capacity, priced, break_even) + _starting(context, priced, break_even)
           + _target(context, priced, capacity, fixed, cur)
           + _lifetime(context, priced, margin, cur)
           + _membership(context, priced, margin, fixed, cur))
    return {"figures": out}


def _unit(context: dict, priced) -> tuple[list[dict[str, Any]], float | None]:
    """The price, the cost of one sale and the margin between them."""
    if not priced:
        return [], None
    price, unit, cur = priced
    out = [_figure("price", "Price", price, f"{cur} per {unit}", "stated", "founder")]
    cost = unit_cost(context, unit if unit not in ("month", "sale") else None, price)
    if cost is None:
        return out, None
    margin = price - cost
    out += [_figure("unit_cost", "Cost of one sale", cost, f"{cur} per {unit}", "stated",
                    "founder"),
            _figure("unit_margin", "Margin on one sale", margin, f"{cur} per {unit}",
                    "price - cost of one sale")]
    if price:
        out.append(_figure("unit_margin_share", "Margin as a share of price", margin / price,
                           "fraction", "margin / price"))
    return out, margin


def _fixed(fixed: float | None, cur: str) -> list[dict[str, Any]]:
    if not fixed:
        return []
    return [_figure("fixed_costs_month", "Fixed costs a month", fixed, f"{cur} per month",
                    "sum of the stated fixed costs", "founder"),
            _figure("fixed_costs_year", "Fixed costs a year", fixed * 12, f"{cur} per year",
                    "monthly fixed costs x 12")]


def _break_even(break_even: float | None, priced) -> list[dict[str, Any]]:
    if not break_even:
        return []
    unit = priced[1]
    if unit == "month":
        # A subscription is paid monthly: break-even is customers paying each month.
        return [_figure("break_even_month", "Paying customers needed to break even",
                        break_even, "paying customers",
                        "monthly fixed costs / monthly margin per customer")]
    return [_figure("break_even_month", "Break-even a month", break_even, f"{unit}s",
                    "monthly fixed costs / margin on one sale"),
            _figure("break_even_day", "Break-even a day", break_even / MONTH_DAYS, f"{unit}s",
                    f"monthly break-even / {MONTH_DAYS}"),
            _figure("break_even_year", "Break-even a year", break_even * 12, f"{unit}s",
                    "monthly break-even x 12")]


def _capacity_rows(capacity: dict | None, priced, break_even: float | None) -> list[dict[str, Any]]:
    if not capacity:
        return []
    top = capacity["yearly"]
    out = [_figure("capacity_year", "Most that can be sold a year", top, f"{priced[1]}s",
                   "stated capacity over a year"),
           _figure("revenue_at_capacity_year", "Revenue at full capacity a year",
                   top * priced[0], f"{priced[2]} per year", "yearly capacity x price")]
    if break_even:
        out.append(_figure("break_even_share_of_capacity", "Share of capacity break-even needs",
                           break_even / (top / 12), "fraction",
                           "monthly break-even / monthly capacity"))
    return out


def _starting(context: dict, priced, break_even: float | None) -> list[dict[str, Any]]:
    """The founder's own starting estimate, a month at a time, against break-even."""
    start = revenue_plan.starting_volume(context, priced[1]) if priced else None
    if not start:
        return []
    month = start["yearly"] / 12
    out = [_figure("starting_volume_month", "Expected sales a month at first", month,
                   f"{priced[1]}s", f"stated {start['amount']:g} a {start['period']}, over a month")]
    if break_even:
        out.append(_figure("break_even_covered_at_start", "Share of break-even the starting "
                           "estimate covers", month / break_even, "fraction",
                           "expected sales a month at first / monthly break-even"))
    return out


def _target(context: dict, priced, capacity, fixed, cur: str) -> list[dict[str, Any]]:
    """A first-year revenue target, set against capacity and a year of fixed costs."""
    target = revenue_plan.money_target(revenue_plan.answer_to(context, "success_target"))
    if target is None:
        return []
    # "Revenue target", not "First-year": founders give targets for year two as well.
    out = [_figure("target_revenue", "Revenue target", target, f"{cur} per year",
                   "stated", "founder")]
    if priced and capacity and priced[0] and capacity["yearly"]:
        out.append(_figure("target_share_of_capacity", "Share of capacity the target needs",
                           target / priced[0] / capacity["yearly"], "fraction",
                           "target / price / yearly capacity"))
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


def _membership(context: dict, priced, margin: float | None, fixed: float | None,
                cur: str) -> list[dict[str, Any]]:
    """A monthly membership beside a per-use price, at the founder's member target.

    Break-even with members is a range when membership buys a discount: members' own
    sales earn less, and how many sales are members' is not known. The low end assumes
    members buy nothing; the high end that every sale is a member's, at the discount.
    """
    model = revenue_plan.answer_to(context, "business_model") or ""
    fee = _MEMBERSHIP.search(model)
    members = _MEMBERS.search(revenue_plan.answer_to(context, "success_target") or "")
    if not fee or not members or not priced or priced[1] == "month":
        return []
    fee_value, count = _number(fee.group(2)), _number(members.group(1))
    revenue = fee_value * count
    out = [_figure("membership_fee", "Membership fee", fee_value, f"{cur} per member per month",
                   "stated", "founder"),
           _figure("members_target", "Member target", count, "members", "stated", "founder"),
           _figure("membership_revenue_month", "Membership revenue a month at the target",
                   revenue, f"{cur} per month", "member target x monthly fee")]
    if not fixed or not margin or margin <= 0 or fixed <= revenue:
        return out
    unit = priced[1]
    out.append(_figure("break_even_month_with_members", "Break-even a month with the member target",
                       (fixed - revenue) / margin, f"{unit}s",
                       "(monthly fixed costs - membership revenue) / margin on one sale, "
                       "if members buy nothing at a discount"))
    sentence = next((part for part in model.split(".") if fee.group(0) in part), model)
    discount = _DISCOUNT.search(sentence)
    member_margin = (priced[0] * (1 - _number(discount.group(1)) / 100) - (priced[0] - margin)
                     if discount else None)
    if member_margin is not None:
        out.append(_figure("member_discount", "Member discount", _number(discount.group(1)) / 100,
                           "fraction", "stated", "founder"))
        if member_margin > 0:
            out.append(_figure("break_even_month_all_members",
                               "Break-even a month with the member target, if every sale is a "
                               "member's", (fixed - revenue) / member_margin, f"{unit}s",
                               "(monthly fixed costs - membership revenue) / margin on a "
                               "member's sale after the discount"))
    return out
