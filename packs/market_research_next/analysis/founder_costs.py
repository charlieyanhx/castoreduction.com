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

from .. import money
from . import base, lineage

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
_TRAIL = re.compile(r"(?:\s+(?:is|are|was|were|of|about|around|roughly|approximately|at|like|costs?))*\s*$",
                    re.I)
#: A cost paid once is not a monthly cost at all.
_ONE_OFF = re.compile(r"\s*(?:one[\s-]?(?:time|off)|once|up\s?front)", re.I)
#: A cost said for another period is a month's share of it: "insurance $1,200 a year" is
#: $100, "$60 a Saturday" is a weekly $60. Until 2026-12-01 such lines were dropped, and
#: "for the year" was not seen at all, so a $500 yearly licence was counted every month.
_PERIOD = re.compile(r"\s*(?:(?:a|an|per|each|every|/|for\s+(?:the|a|each))\s*(year|yr|annum|week|day|"
                     r"monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b|"
                     r"(annually|yearly|weekly|daily))", re.I)
_MONTH_SHARE = {"year": 1 / 12, "yr": 1 / 12, "annum": 1 / 12, "annually": 1 / 12, "yearly": 1 / 12,
                "day": 365 / 12, "daily": 365 / 12}
#: Words that restate the amount before them in the founder's own monthly terms:
#: "$60 a Saturday so $240" is one cost of $240, not two.
_RESTATED = re.compile(r"^(?:so|which\s+is|that'?s|making|or|i\.?e\.?)$", re.I)
#: The name of a cost said after its amount: "$150 set aside for van maintenance".
_NAME_AFTER = re.compile(r"\s*(?:(?:a|per|each)\s+month\b\s*)?([^,;.$£€()]+)")
_AMOUNT = re.compile(r"([$£€])\s?(\d[\d,]*(?:\.\d+)?)(k\b)?", re.I)
_TOTAL = re.compile(r"^(?:total|overall|all in)\b", re.I)
_BRACKETS = re.compile(r"\([^)]*\)")
_COUNT_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                "nine": 9, "ten": 10}
_COUNT = re.compile(r"^(\d{1,2}|" + "|".join(_COUNT_WORDS) + r")\s+\w", re.I)
_EACH = re.compile(r"\s*(?:each|apiece|a\s+piece)\b", re.I)
#: A stated total and its items further apart than this are two different numbers.
MISMATCH = 0.1
#: An unnamed amount within this of the lines beside it is their total (quantity._sums).
SAME_SUM = 0.05
#: A target that is a rate ("200 drinks a day") is not a yearly revenue figure.
_RATE_TARGET = re.compile(r"\d\s+[a-z-]+\s+(?:a|an|per|each)\s+(?:day|week|month)\b", re.I)
#: A cost line's name that names something, not "around" or "not sure, roughly".
_NAMED = re.compile(r"\b(?!(?:around|about|roughly|maybe|probably|like|not|sure|yet|idea|know|"
                    r"exactly|unsure|the|and|but|all|just|guess|think)\b)[a-z]{3,}\b", re.I)
_ALL_IN = re.compile(r"\ball[\s-]in\b|\bin\s+total\b|\btotal\b", re.I)
#: A cost answer that says the costs are not worked out yet.
_HEDGE = re.compile(r"\b(?:not\s+sure|unsure|no\s+idea|don'?t\s+know|not\s+(?:yet\s+)?(?:known|"
                    r"worked\s+out|figured\s+out)|haven'?t\s+(?:worked|figured)|tbd|to\s+be\s+"
                    r"(?:confirmed|decided))\b", re.I)


def _value(match: re.Match, group: int = 2) -> float:
    amount = float(match.group(group).replace(",", ""))
    return amount * 1000 if match.group(group + 1) else amount


def _month_share(text: str, end: int) -> float | None:
    """How much of the amount ending at `end` falls in a month: 1 when said monthly or with
    no period, a twelfth when yearly, 52/12 when weekly; None when it is paid once."""
    if _ONE_OFF.match(text, end):
        return None
    period = _PERIOD.match(text, end)
    if not period:
        return 1.0
    word = (period.group(1) or period.group(2)).lower()
    return _MONTH_SHARE.get(word, 52 / 12)


def _lines(text: str) -> list[dict[str, Any]]:
    """Each named cost as a month's amount; an amount in brackets details its line and is
    skipped. "Two vehicle leases at £300 each" is £600 (2026-11-19: it was read as £300).
    A cost named after its amount ("$150 set aside for maintenance") is a line too: it was
    dropped, and the report showed two fixed-cost totals (2026-12-01)."""
    text = _BRACKETS.sub(" ", text)
    found: list[dict[str, Any]] = []
    last_name = None
    for match in _LINE.finditer(text):
        name = _TRAIL.sub("", _LEAD.sub("", match.group(1)))
        # What follows the period of the amount before: "a Saturday so" leaves "so".
        joined = _PERIOD.match(" " + name)
        joiner = name[joined.end() - 1:].strip() if joined else name
        if _RESTATED.match(joiner) and last_name:
            # The founder's own month of the cost before: it replaces that line.
            found = [line for line in found if line["name"] != last_name]
            found.append({"name": last_name, "amount": _value(match, 3)})
            continue
        if not name:
            after = _NAME_AFTER.match(text, match.end())
            name = _TRAIL.sub("", after.group(1).strip()) if after else ""
            name = "" if _PERIOD.fullmatch(" " + name) else name
        share = _month_share(text, match.end())
        if name and not _TOTAL.match(name) and share is not None:
            count = _COUNT.match(name) if _EACH.match(text, match.end()) else None
            times = _COUNT_WORDS.get(count.group(1).lower(), None) or int(count.group(1)) if count else 1
            found.append({"name": name, "amount": round(_value(match, 3) * times * share, 2)})
        last_name = name or None
    return found


def _estimate(facts: dict) -> tuple[float | None, list[dict[str, Any]], str]:
    """The stated monthly total, the lines behind it, and the words it covers."""
    total, _, covers = facts.get("monthly_cost_estimate", "").partition(":")
    amount = _AMOUNT.search(total)
    return (_value(amount) if amount else None), _lines(covers), covers.strip(" .")


def _without_their_total(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The lines without the founder's own total of them. "About £90 a month: roughly £55
    for the till, about £30 for the card reader, the phone at about £5" is £90, and a live
    report doubled such a total (found 2026-12-06). A total is a line that names nothing and that the other
    lines add up to; a named cost that happens to equal the rest is still a cost."""
    for line in lines:
        rest = [other for other in lines if other is not line]
        if (len(rest) >= 2 and not _NAMED.search(line["name"])
                and abs(sum(other["amount"] for other in rest) - line["amount"]) <= SAME_SUM * line["amount"]):
            return rest
    return lines


def fixed_lines(context: dict) -> list[dict[str, Any]]:
    """Each stated monthly fixed cost once; empty when the founder gave no breakdown. Typed
    costs are used first, each a month's amount whatever period it was said for."""
    from ..quantity import founder_numbers

    from ..quantity import not_known

    if not_known(context, "fixed_costs"):
        return []
    numbers = founder_numbers(context)
    typed, _ = numbers.fixed_costs()
    if typed:
        own = stated_total(context)
        if own and not numbers.corrected("fixed_cost"):
            # Two readings that disagree, and the founder's own figure for a month of
            # costs: the reading that agrees with them stands. "Two van leases at £420
            # each" is £420 to one reader and £840 to the other, and "about £3,200 a month"
            # says which. One rule, whatever made a reader go wrong (2026-12-08).
            said = _said_lines(context)
            ours, theirs = sum(line["amount"] for line in typed), sum(line["amount"] for line in said)
            if said and fits(theirs, own) and (not fits(ours, own) or nearer(theirs, ours, own)):
                return said
        if lineage.active():
            for q, name in numbers.fixed_cost_lines():
                if q.amount is not None:
                    lineage.read("fixed_costs", round(q.month(), 2), q, note=f"line \"{name}\"")
        return typed
    return _said_lines(context)


#: Words before an amount that make it the most the costs come to: "under £50".
_CEILING = re.compile(r"\b(?:under|below|less\s+than|up\s+to|at\s+most|no\s+more\s+than|max(?:imum)?(?:\s+of)?)\s*$", re.I)


def stated_total(context: dict) -> tuple[float, bool] | None:
    """The founder's own figure for a month of costs, and whether it is a ceiling ("under
    £50"): from the answer that asks what a month costs, when it gives exactly one amount
    before any breakdown. None when it gives none, several, or a cost paid once."""
    head = str(base.intake_facts(context).get("monthly_cost_estimate") or "").partition(":")[0]
    found = list(_AMOUNT.finditer(head))
    if len(found) != 1:
        return None
    share = _month_share(head, found[0].end())
    if share is None:
        return None
    return round(_value(found[0]) * share, 2), bool(_CEILING.search(head[:found[0].start()]))


def fits(amount: float, own: tuple[float, bool]) -> bool:
    """Whether a reading of the costs agrees with the founder's own figure for them."""
    total, ceiling = own
    return 0 < amount <= total if ceiling else abs(amount - total) <= SAME_SUM * total


def nearer(a: float, b: float, own: tuple[float, bool]) -> bool:
    """Whether `a` is nearer than `b` to the founder's own figure. Under a ceiling neither
    is: both are allowed by it, and it says nothing more."""
    return not own[1] and abs(a - own[0]) < abs(b - own[0])


def _said_lines(context: dict) -> list[dict[str, Any]]:
    """The fixed costs as the wording of the two cost answers gives them."""
    facts = base.intake_facts(context)
    total, estimate, covers = _estimate(facts)
    listed = _without_their_total(_lines(facts.get("fixed_costs", "")))
    said_as_fixed = list(listed)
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
    kept = [line for line in lines
            if not (unit_words and line in all_in and _per_sale(line["name"], unit_words))]
    for line in kept:
        lineage.read("fixed_costs", line["amount"], pattern=_LINE, text=line["name"],
                     field="fixed_costs" if any(line is one for one in said_as_fixed) else "monthly_cost_estimate")
    return kept


def _per_sale(name: str, unit_words: set[str]) -> bool:
    """A cost line the founder also described as part of the cost of one sale."""
    words = {w for w in _WORD.findall(name.lower()) if len(w) >= 4 and w not in _COMMON}
    return bool(PER_UNIT_COST.search(name) or words & unit_words)


def unknown_costs(context: dict) -> str | None:
    """Said when the founder's costs are not worked out yet, or None.

    On 2026-11-18 "not sure yet, the truck payment is like $900" gave a break-even of 5
    jobs a month, as if that one payment were all the costs. A hedged answer with no
    breakdown gives no break-even; an estimate ("about $4,000 a month") is not hedged.
    """
    from ..quantity import not_known

    if not_known(context, "fixed_costs"):
        # Asked which of two readings of their costs was right, the founder said they do
        # not know yet: neither reading is used.
        return ("The monthly costs are not worked out yet, so no break-even is given here: the founder "
                "was asked for the figure and said it is not known yet.")
    facts = base.intake_facts(context)
    said = " ".join(str(facts.get(k, "")) for k in ("monthly_cost_estimate", "fixed_costs"))
    if not _HEDGE.search(said) or fixed_lines(context):
        return None
    named = _lines(said)
    # A hedged total ("not sure, around $4,000 a month") is still an estimate, and a
    # hedged list of costs is still a list: only one named cost, or none, is unknown.
    if len(named) > 1 or (named and not _NAMED.search(named[0]["name"])) or _ALL_IN.search(said):
        return None
    cur = symbol(said, context=context)
    only = (" Only " + " and ".join(f"{line['name']} ({cur}{line['amount']:,.0f} a month)"
                                    for line in named) + " is named so far."
            if named else "")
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


def checks(context: dict) -> list[str]:
    """Where the founder's own numbers disagree, in words a reader can act on.

    Two kinds, both missed by the writer on Gate 2: a monthly total that is not what its
    items add up to, and a first-year revenue target below a year of fixed costs.
    """
    facts = base.intake_facts(context)
    total, estimate, _ = _estimate(facts)
    listed = _lines(facts.get("fixed_costs", ""))
    items = estimate if len(estimate) >= 2 else listed if len(listed) >= 2 else []
    cur = symbol(facts.get("monthly_cost_estimate", ""), facts.get("fixed_costs", ""), context=context)
    told = [unknown] if (unknown := unknown_costs(context)) else []
    from ..quantity import not_known

    if not_known(context, "startup_costs"):
        # Asked what is paid once before opening, the founder does not know yet: none is in
        # the figures, and the reader is told so (step 8, 2026-12-10).
        told.append("No costs paid once before opening are in these figures: the founder does not know them yet.")
    added = sum(line["amount"] for line in items)
    if total and items and abs(added - total) > MISMATCH * max(total, added):
        told.append(f"The monthly cost estimate of {cur}{total:,.0f} does not match the "
                    f"{cur}{added:,.0f} the listed costs add up to, so the listed costs are used.")
    fixed = sum(line["amount"] for line in fixed_lines(context))
    from .revenue_plan import money_target, read_target

    target_text = facts.get("success_target", "")
    from ..quantity import founder_numbers

    _, unpriced = founder_numbers(context).fixed_costs()
    if unpriced:
        told.append("Not priced yet, so left out of the fixed costs and of break-even: "
                    + ", ".join(unpriced) + ".")
    from .revenue_plan import goal_of, money_target_of

    goal = goal_of(context)
    used = fixed_lines(context)
    numbers = founder_numbers(context)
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
    sign = symbol(target_text, context=context, default=cur)
    if fixed and target and not _RATE_TARGET.search(target_text) and target < 12 * fixed:
        told.append(f"The first-year revenue target of {sign}{target:,.0f} does "
                    f"not cover {sign}{12 * fixed:,.0f} of yearly fixed costs, before "
                    "the cost of each sale.")
    return told
