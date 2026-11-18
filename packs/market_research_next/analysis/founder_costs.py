"""The fixed costs a founder stated, worked out in code, and where their numbers disagree.

The survey asks twice and the answers overlap: one cafe's monthly estimate held beans and
milk, already in its cost per drink, and its fixed costs held a lease the estimate left out.
Left to the writer, each run kept different lines and the break-even moved with them.
A total with no amounts behind it stands as one line, or adding up what happens to be
priced would leave out everything it covers. A total given with no breakdown at all gives
way to the fixed costs the founder listed: on Gate 2 the writer guessed instead, and called
a monthly developer a one-time cost.
"""
from __future__ import annotations

import re
from typing import Any

from . import base

#: Costs that grow with each sale: in fixed_cost as well as the unit cost, they count twice.
#: Only general words: what a venture's own per-sale costs are is read from its unit-cost
#: answer, not from a list.
PER_UNIT_COST = re.compile(r"ingredient|\bcogs\b|cost of goods|materials?\b|inventory|packaging", re.I)
#: Words too common to show that a cost line is one the unit-cost answer names.
_COMMON = frozenset({"about", "around", "approximately", "cost", "costs", "each", "month",
                     "monthly", "other", "rest", "that", "this", "with", "from", "per"})
_WORD = re.compile(r"[a-z]+")
_CURRENCY = re.compile(r"[$£€]")
_LINE = re.compile(r"([^,:;.$£€]*)([$£€])\s?(\d[\d,]*(?:\.\d+)?)(k\b)?", re.I)
_LEAD = re.compile(r"^\s*(?:(?:a|per|each)\s+(?:month|year|week)\b\s*)?(?:and\s+)?", re.I)
_TRAIL = re.compile(r"(?:\s+(?:is|are|of|about|around|roughly|approximately|at|costs?))*\s*$", re.I)
_NOT_MONTHLY = re.compile(r"\s*(?:(?:a|per|each|/)\s*(?:year|yr|annum|week|day)\b|annually|yearly|"
                         r"weekly|daily|one[\s-]?(?:time|off)|once|up\s?front)", re.I)
_AMOUNT = re.compile(r"([$£€])\s?(\d[\d,]*(?:\.\d+)?)(k\b)?", re.I)
_TOTAL = re.compile(r"^(?:total|overall|all in)\b", re.I)
_BRACKETS = re.compile(r"\([^)]*\)")
#: A stated total and its items further apart than this are two different numbers.
MISMATCH = 0.1
#: A target that is a rate ("200 drinks a day") is not a yearly revenue figure.
_RATE_TARGET = re.compile(r"\d\s+[a-z-]+\s+(?:a|an|per|each)\s+(?:day|week|month)\b", re.I)


def _value(match: re.Match, group: int = 2) -> float:
    amount = float(match.group(group).replace(",", ""))
    return amount * 1000 if match.group(group + 1) else amount


def _lines(text: str) -> list[dict[str, Any]]:
    """Each named monthly amount; an amount in brackets details its line and is skipped."""
    text = _BRACKETS.sub(" ", text)
    found = []
    for match in _LINE.finditer(text):
        name = _TRAIL.sub("", _LEAD.sub("", match.group(1)))
        if name and not _TOTAL.match(name) and not _NOT_MONTHLY.match(text, match.end()):
            found.append({"name": name, "amount": _value(match, 3)})
    return found


def _estimate(facts: dict) -> tuple[float | None, list[dict[str, Any]], str]:
    """The stated monthly total, the lines behind it, and the words it covers."""
    total, _, covers = facts.get("monthly_cost_estimate", "").partition(":")
    amount = _AMOUNT.search(total)
    return (_value(amount) if amount else None), _lines(covers), covers.strip(" .")


def fixed_lines(context: dict) -> list[dict[str, Any]]:
    """Each stated monthly fixed cost once; empty when the founder gave no breakdown."""
    facts = base.intake_facts(context)
    total, estimate, covers = _estimate(facts)
    listed = _lines(facts.get("fixed_costs", ""))
    all_in = estimate if len(estimate) >= 2 else []
    if not all_in:
        if total is not None and covers:
            estimate = [{"name": covers, "amount": total}]
        elif len(listed) >= 2:
            estimate, listed = listed, []
        else:
            return []
    # The two answers repeat each other; within one answer an equal amount is another cost.
    stated = {line["amount"] for line in estimate}
    lines = estimate + [line for line in listed if line["amount"] not in stated]
    # Only the all-in estimate can hold per-sale costs; the fixed-cost answer is the
    # founder's own word that a cost is fixed.
    unit_cost = facts.get("unit_economics", "")
    unit_words = set(_WORD.findall(unit_cost.lower())) if _CURRENCY.search(unit_cost) else set()
    return [line for line in lines
            if not (unit_words and line in all_in and _per_sale(line["name"], unit_words))]


def _per_sale(name: str, unit_words: set[str]) -> bool:
    """A cost line the founder also described as part of the cost of one sale."""
    words = {w for w in _WORD.findall(name.lower()) if len(w) >= 4 and w not in _COMMON}
    return bool(PER_UNIT_COST.search(name) or words & unit_words)


def symbol(*texts: str) -> str:
    """The first currency sign in the texts; "$" when none is written."""
    return next((m.group(0) for t in texts if (m := _CURRENCY.search(t))), "$")


def checks(context: dict) -> list[str]:
    """Where the founder's own numbers disagree, in words a reader can act on.

    Two kinds, both missed by the writer on Gate 2: a monthly total that is not what its
    items add up to, and a first-year revenue target below a year of fixed costs.
    """
    facts = base.intake_facts(context)
    total, estimate, _ = _estimate(facts)
    listed = _lines(facts.get("fixed_costs", ""))
    items = estimate if len(estimate) >= 2 else listed if len(listed) >= 2 else []
    cur = symbol(facts.get("monthly_cost_estimate", ""), facts.get("fixed_costs", ""))
    told = []
    added = sum(line["amount"] for line in items)
    if total and items and abs(added - total) > MISMATCH * max(total, added):
        told.append(f"The monthly cost estimate of {cur}{total:,.0f} does not match the "
                    f"{cur}{added:,.0f} the listed costs add up to, so the listed costs are used.")
    fixed = sum(line["amount"] for line in fixed_lines(context))
    target_text = facts.get("success_target", "")
    target = _AMOUNT.search(target_text)
    if fixed and target and not _RATE_TARGET.search(target_text) and _value(target) < 12 * fixed:
        told.append(f"The first-year revenue target of {target.group(1)}{_value(target):,.0f} does "
                    f"not cover {target.group(1)}{12 * fixed:,.0f} of yearly fixed costs, before "
                    "the cost of each sale.")
    return told
