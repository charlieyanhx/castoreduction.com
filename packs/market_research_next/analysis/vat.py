"""Whether the founder's prices carry VAT, and what that does to their takings.

Found 2026-11-18 on briefs the system had not seen: a price quoted "plus VAT" was counted
with the VAT in it, so the margin and break-even were overstated; and a business pricing
all in, with a target above the registration threshold, was never told that a sixth of
its takings would be VAT. Each finding goes to the revenue writer as a founder check.

VAT is the UK's: the registration rule applies only to a business in the UK (`applies`).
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
#: A price said to be what the customer hands over: "that's what the customer pays".
_PAID = re.compile(r"\bwhat\s+(?:the\s+|a\s+|my\s+|our\s+)?(?:customers?|clients?|people|they)\s+pays?\b",
                   re.I)
_NOT_REGISTERED = re.compile(r"(?:\bnot|n't|\bnever)\s+(?:\w+\s+){0,2}?(?:VAT[\s-]registered|"
                             r"registered\s+for\s+VAT)", re.I)
_REGISTERED = re.compile(r"\bVAT[\s-]registered\b|\bregistered\s+for\s+VAT\b", re.I)


def applies(context: dict) -> bool:
    """Whether the UK's rules are this business's: it is in the UK, by the survey's record.
    With no country on record, its currency is the pound sterling; with neither, the
    founder writes a pound sign, which was the only test until 2026-12-08 and gave the UK
    threshold to a business pricing in another country's pounds."""
    from .. import coverage
    from ..quantity import currency_of_the_business

    where = coverage.country(context)
    if where is not None:
        return where in coverage.TAX
    own = currency_of_the_business(context)
    return own == "GBP" if own else "£" in _said(context)


def _said(context: dict) -> str:
    """Everything the founder typed: the survey answers and their own description."""
    facts = base.intake_facts(context)
    inputs = ((context.get("prep") or {}).get("venture") or {}).get("customer_inputs") or {}
    return " ".join([str(inputs.get("description") or "") if isinstance(inputs, dict) else "",
                     *(str(v) for v in facts.values())])


def basis(context: dict) -> str | None:
    """"excluded" when prices are quoted before VAT, "included" when they include it or are
    said to be all in; None when the answers do not say. A typed price's own VAT basis
    is used first."""
    from ..quantity import founder_numbers

    typed = founder_numbers(context).price()
    if typed is not None and typed.vat:
        return typed.vat
    prices = " ".join(revenue_plan.answer_to(context, k) or ""
                      for k in ("business_model", "unit_economics"))
    if _EXCLUDED.search(prices):
        return "excluded"
    if _INCLUDED.search(prices) or _ALL_IN.search(prices) or _PAID.search(prices):
        return "included"
    return None


def registered(context: dict) -> bool | None:
    said = _said(context)
    if _NOT_REGISTERED.search(said):
        return False
    return True if _REGISTERED.search(said) else None


#: A registration threshold the founder states: a pound amount in a sentence about VAT
#: registration, such as "the VAT limit is £85k".
_THRESHOLD_SAID = re.compile(r"[^.!?;]*\bVAT\b[^.!?;]*", re.I)
_THRESHOLD_WORDS = re.compile(r"\b(?:threshold|limit|register\w*|registration)\b", re.I)
_POUNDS = re.compile(r"£\s?(\d[\d,]*(?:\.\d+)?)\s?(k\b)?", re.I)


def stale_threshold(context: dict) -> list[str]:
    """A registration threshold the founder gives that is not the current one: a report
    repeated an old £85,000 as the rule (2026-12-01)."""
    said = []
    for sentence in _THRESHOLD_SAID.findall(_said(context)):
        if not _THRESHOLD_WORDS.search(sentence):
            continue
        for m in _POUNDS.finditer(sentence):
            amount = float(m.group(1).replace(",", "")) * (1000 if m.group(2) else 1)
            if 50_000 <= amount <= 150_000 and amount != THRESHOLD_GBP:
                said.append(amount)
    return [f"The founder gives the VAT registration threshold as £{amount:,.0f}; it is "
            f"£{THRESHOLD_GBP:,} of taxable turnover a year (from 1 April 2024), and that is the "
            "figure to use." for amount in dict.fromkeys(said)]


def checks(context: dict) -> list[str]:
    """What the reader is told about VAT; empty when the answers raise nothing."""
    return stale_threshold(context) + _basis_checks(context)


def _basis_checks(context: dict) -> list[str]:
    kind = basis(context)
    if kind == "excluded":
        told = ["The prices are quoted before VAT, so the VAT added to each bill is collected "
                "for the tax authority and is not income: revenue, margins and break-even here "
                "use the price before VAT."]
        told += [f"£{gross:,.0f} includes VAT: before VAT it is £{gross / (1 + VAT_RATE):,.0f}, "
                 "and that is the figure revenue, margin and break-even use." for gross in _gross_said(context)]
        return told
    if not applies(context):
        return []
    if kind is None:
        return _unsaid_basis(context)
    if kind != "included":
        return []
    priced = economics.price(context)
    each = (f" A £{priced[0]:,.2f} {priced[1]} leaves £{priced[0] * (1 - VAT_SHARE_OF_GROSS):,.2f}."
            if priced and priced[2] == "£" else "")
    if registered(context):
        return ["The prices include VAT, so a sixth of each is VAT and not income." + each]
    target = revenue_plan.money_target_of(context)
    if not target or target < THRESHOLD_GBP:
        return []
    vat = target * VAT_SHARE_OF_GROSS
    return [f"The founder's target of £{target:,.0f} a year is above the £{THRESHOLD_GBP:,} VAT "
            "registration threshold, so the business would have to register. With prices "
            f"quoted all in, a sixth of each is then VAT: £{target:,.0f} of takings leaves "
            f"£{target - vat:,.0f} after £{vat:,.0f} of VAT." + each]


def _before_vat_amounts(context: dict) -> set[float]:
    """Amounts before VAT: each price the founder quotes before VAT ("£4 per plant plus
    VAT"), and each times one of their counts ("about 35 plants" gives £140 a client).
    Only those prices: any amount times any count matched too much (£650 of rent passed
    as £9 x 60 plus VAT)."""
    prices = " ".join(revenue_plan.answer_to(context, k) or ""
                      for k in ("business_model", "unit_economics"))
    net = {float(m.group(1).replace(",", ""))
           for sentence in re.split(r"(?<=[.!?;])\s+", prices) if _EXCLUDED.search(sentence)
           for m in _MONEY.finditer(sentence)}
    said = _MONEY.sub(" ", _said(context))
    counts = {float(m.group(0).replace(",", "")) for m in _NUMBER.finditer(said)}
    net = {n for n in net if n > 0}
    return net | {a * b for a in net for b in counts if b > 0}


#: A month's amount over another period: a writer turned £168 a month into £2,016 a year.
_PERIODS = (1, 12, 52, 1 / 12)


def inflated(value: float, context: dict) -> bool:
    """A figure that is the founder's amounts with VAT added, when their prices are
    quoted before VAT: on 2026-11-18 a writer kept £168 (£4 x 35 plus VAT) as the price
    in every yearly row after being told VAT is not income, and on the next run used
    £2,016, the same a year."""
    if not value or basis(context) != "excluded":
        return False
    net = value / (1 + VAT_RATE)
    return any(abs(net - n * k) <= _SAME * n * k
               for n in _before_vat_amounts(context) for k in _PERIODS)


def _gross_said(context: dict) -> list[float]:
    """Amounts the founder gave with VAT already in them: "Average client pays £168"
    beside "£4 per plant plus VAT" and "about 35 plants"."""
    said = _said(context)
    stated = {float(m.group(1).replace(",", "")) for m in _MONEY.finditer(said)}
    others = _before_vat_amounts(context)
    return sorted(m for m in stated
                  if any(abs(m / (1 + VAT_RATE) - n) <= _SAME * n for n in others if n != m))


def _yearly(context: dict) -> float | None:
    """The year's revenue to set against the threshold: the founder's money target, else
    code's first-year revenue (a target given as "35 sales a day" is not money)."""
    target = revenue_plan.money_target_of(context)
    planned = revenue_plan.plan(context) or {}
    first = next((row.get("revenue") for row in planned.get("years") or []), None)
    return max((v for v in (target, first) if v), default=None)


def _unsaid_basis(context: dict) -> list[str]:
    """A UK venture over the threshold that never said whether its prices include VAT:
    on 2026-11-19 a shop's £178,850 a year said nothing of it. Shop prices to the public
    include VAT, so the reader is told what that would take, as a condition."""
    if registered(context):
        return []
    yearly = _yearly(context)
    if not yearly or yearly < THRESHOLD_GBP:
        return []
    vat = yearly * VAT_SHARE_OF_GROSS
    return [f"At £{yearly:,.0f} a year the business is above the £{THRESHOLD_GBP:,} VAT "
            "registration threshold and would have to register. If the prices are what "
            "customers pay (prices to the public include VAT), a sixth of takings is then VAT: "
            f"£{yearly:,.0f} leaves £{yearly - vat:,.0f} after £{vat:,.0f}, and margins shrink "
            "to match."]
