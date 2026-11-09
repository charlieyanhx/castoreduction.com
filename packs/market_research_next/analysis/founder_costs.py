"""The fixed costs a founder stated, worked out in code.

The survey asks twice and the answers overlap: one cafe's monthly estimate held beans and
milk, already in its cost per drink, and its fixed costs held a lease the estimate left out.
Left to the writer, each run kept different lines and the break-even moved with them.
A total with no amounts behind it stands as one line, or adding up what happens to be
priced would leave out everything it covers.
"""
from __future__ import annotations

import re
from typing import Any

from . import base

#: Costs that grow with each sale: in fixed_cost as well as the unit cost, they count twice.
PER_UNIT_COST = re.compile(r"ingredient|\bbeans?\b|\bmilk\b|\bcogs\b|cost of goods|materials?\b|"
                           r"inventory|packaging", re.I)
_LINE = re.compile(r"([^,:;.$]*)\$\s?(\d[\d,]*(?:\.\d+)?)(k\b)?", re.I)
_LEAD = re.compile(r"^\s*(?:(?:a|per|each)\s+(?:month|year|week)\b\s*)?(?:and\s+)?", re.I)
_TRAIL = re.compile(r"(?:\s+(?:is|are|of|about|around|roughly|approximately|at|costs?))*\s*$", re.I)
_NOT_MONTHLY = re.compile(r"\s*(?:(?:a|per|each|/)\s*(?:year|yr|annum|week|day)\b|annually|yearly|"
                         r"weekly|daily|one[\s-]?(?:time|off)|once|up\s?front)", re.I)
_AMOUNT = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)(k\b)?", re.I)
_TOTAL = re.compile(r"^(?:total|overall|all in)\b", re.I)


def _value(match: re.Match, group: int = 1) -> float:
    amount = float(match.group(group).replace(",", ""))
    return amount * 1000 if match.group(group + 1) else amount


def _lines(text: str) -> list[dict[str, Any]]:
    found = []
    for match in _LINE.finditer(text):
        name = _TRAIL.sub("", _LEAD.sub("", match.group(1)))
        if name and not _TOTAL.match(name) and not _NOT_MONTHLY.match(text, match.end()):
            found.append({"name": name, "amount": _value(match, 2)})
    return found


def fixed_lines(context: dict) -> list[dict[str, Any]]:
    """Each stated monthly fixed cost once; empty when the founder gave no breakdown."""
    facts = base.intake_facts(context)
    total, _, covers = facts.get("monthly_cost_estimate", "").partition(":")
    estimate = _lines(covers)
    amount = _AMOUNT.search(total)
    if len(estimate) < 2:
        if not amount or not covers.strip():
            return []
        estimate = [{"name": covers.strip(" ."), "amount": _value(amount)}]
    # The two answers repeat each other; within one answer an equal amount is another cost.
    stated = {line["amount"] for line in estimate}
    lines = estimate + [line for line in _lines(facts.get("fixed_costs", ""))
                        if line["amount"] not in stated]
    in_unit_cost = "$" in facts.get("unit_economics", "")
    return [line for line in lines
            if not (in_unit_cost and PER_UNIT_COST.search(line["name"]))]
