"""The fixed costs a founder stated, worked out in code, and where their numbers disagree.

The survey asks twice and the answers overlap: one cafe's monthly estimate held beans and
milk, already in its cost per drink, and its fixed costs held a lease the estimate left out.
Left to the writer, each run kept different lines and the break-even moved with them.
The costs are the typed reading of both answers, each line checked against the founder's
words and put in a month (quantity.FounderNumbers.fixed_cost_lines decides which lines
stand over a total). Nothing is read from the words a second time.
"""
from __future__ import annotations

import re
from typing import Any

from .. import money
from . import lineage

#: Costs that grow with each sale: in fixed_cost as well as the unit cost, they count twice.
#: Only general words: what a venture's own per-sale costs are is read from its unit-cost
#: answer, not from a list.
PER_UNIT_COST = re.compile(r"ingredient|\bcogs\b|cost of goods|materials?\b|inventory|packaging", re.I)
#: A stated total and its items further apart than this are two different numbers.
MISMATCH = 0.1


def fixed_lines(context: dict) -> list[dict[str, Any]]:
    """Each typed monthly fixed cost once, a month's amount whatever period it was said
    for; empty when none was typed or the founder does not know them yet."""
    from ..quantity import founder_numbers, not_known

    if not_known(context, "fixed_costs"):
        return []
    numbers = founder_numbers(context)
    typed, _ = numbers.fixed_costs()
    if lineage.active():
        for q, name in numbers.fixed_cost_lines():
            if q.amount is not None:
                lineage.read("fixed_costs", round(q.month(), 2), q, note=f"line \"{name}\"")
    return typed


def unknown_costs(context: dict) -> str | None:
    """Said when the founder's costs are not worked out yet, or None: no typed cost has an
    amount, and the founder named a cost without one or said they do not know.

    On 2026-11-18 "not sure yet, the truck payment is like $900" gave a break-even of 5
    jobs a month, as if that one payment were all the costs; the review page shows that
    one line back for the founder to confirm.
    """
    from ..quantity import ANSWER_PREFIX, founder_numbers, founder_words, not_known, says_not_known

    if not_known(context, "fixed_costs"):
        return ("The monthly costs are not worked out yet, so no break-even is given here: the founder "
                "was asked for the figure and said it is not known yet.")
    if fixed_lines(context):
        return None
    _, unpriced = founder_numbers(context).fixed_costs()
    words = founder_words(context)
    said = any(says_not_known(words.get(k)) for k in ("monthly_cost_estimate", "fixed_costs", ANSWER_PREFIX + "fixed_costs"))
    if not unpriced and not said:
        return None
    only = (" Named so far, with no amount: " + ", ".join(unpriced) + ".") if unpriced else ""
    return ("The monthly costs are not worked out yet, so no break-even is given here: covering "
            "one cost is not covering them all." + only)


def symbol(*texts: str, context: dict | None = None, default: str = "$") -> str:
    """The sign that goes before the business's amounts: its own currency's when the survey
    says which that is, else the first sign written in the texts, else `default`."""
    from ..quantity import currency_of_the_business

    own = currency_of_the_business(context) if context else None
    if own:
        return money.before(own)
    return next((money.before(m.group(1)) for t in texts if (m := money.amounts().search(t))), default)


def stated_total(numbers) -> tuple[float, float, str] | None:
    """The founder's own total for a month of costs beside the items given with it: (their
    total, what the items add up to, the words of the total). Their total is the one amount
    of the answer that asks what a month costs in all, beside items of the other answer, or
    the latest amount their words say is a total, unused by the calculator, that the items of
    its own answer do not make up (a subtotal of its own answer agrees with itself, 2026-12-11).
    None where there is no such total, or no items."""
    from ..quantity import ANSWER_PREFIX, DAYS_PREFIX, _sums

    lines = [q for q, _ in numbers.fixed_cost_lines() if q.amount is not None]
    estimate = [q for q in numbers.of_kind("fixed_cost") if q.amount and q.field == "monthly_cost_estimate"]
    listed = [q for q in lines if q.field not in ("monthly_cost_estimate", "scalability")]
    if len(estimate) == 1 and listed:
        return round(estimate[0].month(), 2), round(sum(q.month() for q in listed), 2), estimate[0].said
    used = {id(q) for q in lines}
    # Never an answer about one line's days as a total: it is that line's ("…, so TOP 34,200
    # a year", a review, 2026-12-11).
    every = [q for q in numbers.of_kind("fixed_cost") if q.amount and q.field != "scalability"
             and not q.field.startswith(ANSWER_PREFIX + DAYS_PREFIX)]
    whole = [q for q in every if id(q) not in used and q.total
             and not _sums(q, [o for o in every if o.field == q.field])]
    if not whole or not lines:
        return None
    last = max(whole, key=lambda q: q.order)
    return round(last.month(), 2), round(sum(q.month() for q in lines), 2), last.said


def checks(context: dict) -> list[str]:
    """Where the founder's own numbers disagree, in words a reader can act on.

    Two kinds, both missed by the writer on Gate 2: a monthly total that is not what its
    items add up to, and a first-year revenue target below a year of fixed costs.
    """
    from ..quantity import founder_numbers, not_known

    numbers = founder_numbers(context)
    told = [unknown] if (unknown := unknown_costs(context)) else []
    if not_known(context, "startup_costs"):
        # Asked what is paid once before opening, the founder does not know yet: none is in
        # the figures, and the reader is told so (step 8, 2026-12-10).
        told.append("No costs paid once before opening are in these figures: the founder does not know them yet.")
    cur = symbol(context=context)
    both = None if not_known(context, "fixed_costs") or numbers.answered("fixed_cost") else stated_total(numbers)
    if both and abs(both[1] - both[0]) > MISMATCH * max(both[:2]):
        total, added, _ = both
        told.append(f"The monthly cost estimate of {cur}{total:,.0f} does not match the "
                    f"{cur}{added:,.0f} the listed costs add up to.")
    fixed = sum(line["amount"] for line in fixed_lines(context))
    _, unpriced = founder_numbers(context).fixed_costs()
    if unpriced:
        told.append("Not priced yet, so left out of the fixed costs and of break-even: "
                    + ", ".join(unpriced) + ".")
    from .revenue_plan import goal_of, money_target_of

    goal = goal_of(context)
    used = fixed_lines(context)
    price = numbers.price()
    tied = [r for r in numbers.ratios if price is not None and price.per and r.unit == price.per]
    if tied and numbers.churn() is not None:
        r = tied[0]
        told.append(f"No customer lifetime is worked out: the price is per {r.unit.replace('-', ' ')}, and "
                    f"{r.amount:g} of them make one {r.per.replace('-', ' ')}, so a lifetime per "
                    f"{r.unit.replace('-', ' ')} would not be one per customer.")
    if goal and goal["basis"] == "take_home" and any(line.get("own") for line in used):
        told.append(f"The fixed costs include the founder's own pay, and the founder's goal is {goal['said']}. "
                    "Whether that goal is on top of the pay is not said, so no sales are worked out for it.")
    if goal and goal["basis"] == "take_home":
        # Said as a fact, not an instruction: founder checks are printed for the reader, and
        # "never show it as revenue" reached two reports' pages (2026-12-02).
        told.append(f"The founder's goal of {goal['said']} is pay kept after every cost, not "
                    "sales, so it is not a revenue figure. The sales it needs are the fixed "
                    "costs plus that pay, divided by what is kept from one sale.")
    # Read as the economics read it: "£1.2m" is 1.2 million, not £1 (2026-11-18).
    target = money_target_of(context)
    sign = goal["sign"] if goal and goal.get("sign") else cur
    if fixed and target and target < 12 * fixed:
        told.append(f"The first-year revenue target of {sign}{target:,.0f} does "
                    f"not cover {sign}{12 * fixed:,.0f} of yearly fixed costs, before "
                    "the cost of each sale.")
    return told
