"""Whether the founder's prices carry VAT, and what that does to their takings.

Found 2026-11-18 on briefs the system had not seen: a price quoted "plus VAT" was counted
with the VAT in it, so the margin and break-even were overstated; and a business pricing
all in, with a target above the registration threshold, was never told that a sixth of
its takings would be VAT. Each finding goes to the revenue writer as a founder check.

VAT is the UK's: the registration rule applies only to a venture pricing in pounds.
"""
from __future__ import annotations

import re

from . import base, economics, revenue_plan

#: UK VAT registration threshold on taxable turnover, from 1 April 2024.
THRESHOLD_GBP = 90_000
#: At the 20% standard rate, VAT is a sixth of a price that includes it.
VAT_SHARE_OF_GROSS = 1 / 6
VAT_RATE = 0.2
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_MONEY = re.compile(r"£\s?(\d[\d,]*(?:\.\d+)?)")
#: Within this share, a figure is the one it is compared with.
_SAME = 0.005

_EXCLUDED = re.compile(r"(?:\bplus|\+|\bex\.?|\bexcl\.?|\bexcluding|\bexclude[sd]?|\bbefore|"
                       r"\bnet\s+of|\bexclusive\s+of|\bnot\s+inc(?:luding|l\.?|\.)?)\s*VAT\b|"
                       r"\bVAT[\s-]*exclusive\b", re.I)
_INCLUDED = re.compile(r"\b(?:inc\.?|incl\.?|including|inclusive\s+of)\s*VAT\b|"
                       r"\bVAT[\s-]*(?:inclusive|included)\b", re.I)
#: "All in" said of a price ("the prices customers pay, all in"), not the idiom.
_ALL_IN = re.compile(r"(?:\b(?:prices?|pay|paid|costs?|charges?)\b|£\d)[^.]{0,40}?\ball[\s-]in\b"
                     r"(?![\s-]one)(?!\s+on\b)", re.I)
_NOT_REGISTERED = re.compile(r"(?:\bnot|n't|\bnever)\s+(?:\w+\s+){0,2}?(?:VAT[\s-]registered|"
                             r"registered\s+for\s+VAT)", re.I)
_REGISTERED = re.compile(r"\bVAT[\s-]registered\b|\bregistered\s+for\s+VAT\b", re.I)


def _said(context: dict) -> str:
    facts = base.intake_facts(context)
    return " ".join(str(v) for v in facts.values())


def basis(context: dict) -> str | None:
    """"excluded" when prices are quoted before VAT, "included" when they include it or are
    said to be all in; None when the answers do not say."""
    prices = " ".join(revenue_plan.answer_to(context, k) or ""
                      for k in ("business_model", "unit_economics"))
    if _EXCLUDED.search(prices):
        return "excluded"
    if _INCLUDED.search(prices) or _ALL_IN.search(prices):
        return "included"
    return None


def registered(context: dict) -> bool | None:
    said = _said(context)
    if _NOT_REGISTERED.search(said):
        return False
    return True if _REGISTERED.search(said) else None


def checks(context: dict) -> list[str]:
    """What the reader is told about VAT; empty when the answers raise nothing."""
    kind = basis(context)
    if kind == "excluded":
        return ["Your prices are quoted before VAT, so the VAT added to each bill is collected "
                "for the tax authority and is not income: revenue, margins and break-even here "
                "use the price before VAT."]
    said = _said(context)
    if kind != "included" or "£" not in said:
        return []
    priced = economics.price(context)
    each = (f" A £{priced[0]:,.2f} {priced[1]} leaves £{priced[0] * (1 - VAT_SHARE_OF_GROSS):,.2f}."
            if priced and priced[2] == "£" else "")
    if registered(context):
        return ["Your prices include VAT, so a sixth of each is VAT and not income." + each]
    target = revenue_plan.money_target(revenue_plan.answer_to(context, "success_target"))
    if not target or target < THRESHOLD_GBP:
        return []
    vat = target * VAT_SHARE_OF_GROSS
    return [f"Your target of £{target:,.0f} a year is above the £{THRESHOLD_GBP:,} VAT "
            "registration threshold, so the business would have to register. With prices "
            f"quoted all in, a sixth of each is then VAT: £{target:,.0f} of takings leaves "
            f"£{target - vat:,.0f} after £{vat:,.0f} of VAT." + each]


def _before_vat_amounts(context: dict) -> set[float]:
    """Amounts before VAT the founder's answers give: each money amount, and each times
    one of their counts ("£4 a plant" and "35 plants" give £140, a client a month)."""
    said = _said(context)
    money = {float(m.group(1).replace(",", "")) for m in _MONEY.finditer(said)}
    counts = {float(m.group(0).replace(",", "")) for m in _NUMBER.finditer(_MONEY.sub(" ", said))}
    money = {n for n in money if n > 0}
    return money | {a * b for a in money for b in counts if b > 0}


def inflated(value: float, context: dict) -> bool:
    """A figure that is the founder's amounts with VAT added, when their prices are
    quoted before VAT: on 2026-11-18 a writer kept £168 (£4 x 35 plus VAT) as the price
    in every yearly row after being told VAT is not income."""
    if not value or basis(context) != "excluded":
        return False
    net = value / (1 + VAT_RATE)
    return any(abs(net - n) <= _SAME * n for n in _before_vat_amounts(context))
