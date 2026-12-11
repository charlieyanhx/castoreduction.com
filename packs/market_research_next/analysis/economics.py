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

import math
import re
from typing import Any

from . import base, founder_costs, lineage, revenue_plan, sizing

#: The cost of one sale, said with "cost": "each lesson costs us about $12".
_COSTS = re.compile(r"\bcosts?\b(?:\s+\w+){0,3}?\s+(?:about\s+|around\s+|roughly\s+)?([$£€])(\d[\d,]*(?:\.\d+)?)",
                    re.I)
_AMOUNT = re.compile(r"([$£€])(\d[\d,]*(?:\.\d+)?)")
_BARE_CHARGE = re.compile(r"\bcharges?\s+(?:about\s+|around\s+)?([$£€])(\d[\d,]*(?:\.\d+)?)", re.I)
_CHARGE_SENTENCE = re.compile(r"[^.]*\b(?:we\s+)?charges?\b[^.]*\.?", re.I)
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
#: A share someone takes of each sale, said without the word fee: "Square takes 3%" was left
#: out of the cost of one sale (2026-12-01).
_TAKES_SHARE = re.compile(r"\b(?:takes?|keeps?|charges?)\s+(?:about\s+|around\s+|roughly\s+)?"
                          r"(\d+(?:\.\d+)?)\s?%", re.I)
_AVERAGE_SENTENCE = re.compile(r"[^.]*\baverage\s+[a-z]+\s+(?:is|costs?|comes|works)\b[^.]*\.?", re.I)
#: The same price said without a verb, "Average job $85, parts $15": only the phrase goes,
#: since the rest of the sentence is the cost (read as $100 on 2026-11-30).
_AVERAGE_PHRASE = re.compile(r"\baverage\s+(?!about\b|around\b|roughly\b)[a-z]+\s*(?::|=|of|at)?\s*(?:about\s+|around\s+|roughly\s+)?"
                             r"[$£€]\d[\d,]*(?:\.\d+)?", re.I)
#: A second, monthly stream beside a per-use price: "membership $10 a month".
_MEMBERSHIP = re.compile(r"\b(?:membership|subscription)\b[^.$£€]{0,20}([$£€])(\d+(?:\.\d+)?)\s*"
                         r"(?:a|per|each)\s+month", re.I)
_DISCOUNT = re.compile(r"(\d+(?:\.\d+)?)\s?%\s*(?:off|discount)", re.I)
_MEMBERS = re.compile(r"(\d[\d,]*)\s+(?:active\s+|paying\s+)?(?:members|subscribers)\b", re.I)


def _number(text: str) -> float:
    return float(text.replace(",", ""))


def many(unit: str) -> str:
    """A unit in the plural as a reader would write it: "boxes", where "boxs" was printed."""
    return unit + ("es" if unit.endswith(("s", "x", "z", "ch", "sh")) else "s")


def _figure(key: str, label: str, value: float, unit: str, formula: str,
            basis: str = "calculated", *, uses: tuple[str, ...] = (), read: Any = None) -> dict[str, Any]:
    """One figure of the report. `uses` are the keys of the figures it was worked out from
    and `read` how the founder's words under it were read; both are noted for a diagnosis
    (lineage.py) and neither is part of the figure."""
    figure = {"key": key, "label": label, "value": round(value, 4), "unit": " ".join(unit.split()),
              "formula": formula, "basis": basis}
    lineage.made(figure, uses, read)
    return figure


#: The unit a cost is said per: "£9 a visit", "each visit costs £9".
_COST_UNIT = re.compile(r"(?:\b(?:per|a|an|each)\s+([a-z]+)\b)", re.I)


def _other_unit(text: str, unit: str | None, price_text: str, context: dict | None = None) -> bool:
    """The cost is said per something other than what the price is per: "£9 a visit"
    beside "£4 per plant" gave a margin of -£5 on 2026-11-18. A unit the price answer
    also names is the sale under another word ("Hire at £10 per item", "each hire")."""
    if not unit:
        return False
    said = {revenue_plan.singular(m.group(1).lower()) for m in _COST_UNIT.finditer(text)}
    priced = {revenue_plan.singular(w) for w in re.findall(r"[a-z]+", price_text.lower())}
    said -= {"month", "week", "day", "year", "time"} | priced
    if context is not None:
        said = {word for word in said if not revenue_plan.same_sale(context, word, unit)}
    return bool(said) and revenue_plan.singular(unit.lower()) not in said


def unit_cost(context: dict, unit: str | None = None, price: float | None = None) -> float | None:
    """What one sale costs the founder, from the unit-cost answer.

    Said with "cost" it is that amount; given as a list of parts it is their sum; the
    price ("we charge $45", "the average job comes out around $75") is never part of it,
    and a fee taken as a share of each sale ("card fees 2%") is that share of the price.
    None when the cost is said per a different unit from the price's.
    """
    from ..quantity import founder_numbers

    from ..quantity import not_known

    if not_known(context, "unit_cost"):
        return None
    numbers = founder_numbers(context)
    if numbers.of_kind("unit_cost") and numbers.price() is not None:
        typed = numbers.unit_cost()
        if typed is not None:
            own = numbers.own_unit_total()
            if own is not None and not _near(typed, own) and not numbers.corrected("unit_cost"):
                # The founder's own total settles it: "about $10 a candle all in" beside a
                # typed $15.10, which had added a marketplace's cut of trade sales read
                # from another answer. The reading that gives their total stands.
                said = _unit_cost_said(context, unit, price)
                if said is not None and _near(said, own):
                    return said
            lineage.read("unit_cost", typed, numbers.unit_costs())
            return typed
        if numbers.untied_cost():
            # Costs read per bundle and per customer beside a price per order cannot be
            # added, and the wording would take its first "costs about" amount for the whole
            # cost of a sale: the margin of a live report was four times the founder's own
            # (found 2026-12-06). The wording stands only where it reads the same
            # total as the typed costs added as they are ("$7 a dog" beside "$110 a groom":
            # one sale, named two ways). Otherwise no figure, and the review page asks.
            said, plain = _unit_cost_said(context, unit, price), numbers.plain_unit_cost()
            agree = said is not None and plain is not None and abs(said - plain) <= 0.005 * max(said, plain)
            return said if agree else None
    return _unit_cost_said(context, unit, price)


def _near(a: float, b: float) -> bool:
    return abs(a - b) <= 0.005 * max(abs(a), abs(b), 1e-9)


def _unit_cost_said(context: dict, unit: str | None, price: float | None) -> float | None:
    """The cost of one sale as the wording of the cost answer gives it."""
    text = in_money(revenue_plan.answer_to(context, "unit_economics") or "")
    if not text or _other_unit(text, unit, revenue_plan.answer_to(context, "business_model") or "",
                               context):
        return None
    said = _COSTS.search(text)
    if said:
        lineage.read("unit_cost", _number(said.group(2)), said, field="unit_economics")
        return _number(said.group(2))
    costs = _AVERAGE_PHRASE.sub(" ", _AVERAGE_SENTENCE.sub(" ", _CHARGE_SENTENCE.sub(" ", text)))
    # A price the founder states for what they sell is not a cost when the cost answer
    # says it again: "$14 retail, $8.50 wholesale. per jar: ..." made the cost of a jar
    # $25.97 and its margin negative (2026-12-01).
    # Only where the cost answer says it as a price ("retail", "wholesale", "sells at"): a
    # cost that happens to equal a price ("$5 for materials" beside a "$5 booking fee") is
    # still a cost, and dropping it left no cost at all (review, 2026-12-06).
    # The price itself is one of them wherever it was read: "£120 per walk is the price,
    # £40 is paid to the guide" is a cost of £40, not of £160.
    prices = {_number(m.group(2)) for k in ("business_model", "pricing")
              for m in _AMOUNT.finditer(revenue_plan.answer_to(context, k) or "")} | ({price} if price else set())
    found = [m for m in _AMOUNT.finditer(costs)
             if not (_number(m.group(2)) in prices and _PRICE_WORD.search(_clause_of(costs, m)))]
    parts = [_number(m.group(2)) for m in found]
    total = _own_total(costs, found)
    if total is not None:
        parts = [total]
    fees: list[re.Match] = []
    if price:
        # Each share of the sale once, however it is said: "card fees 3%", "Square takes 3%".
        fees = list(_FEE_SHARE.finditer(costs)) + list(_TAKES_SHARE.finditer(costs))
        shares = {m.start(1 if m.group(1) else 2): _number(m.group(1) or m.group(2))
                  for m in _FEE_SHARE.finditer(costs)}
        shares.update({m.start(1): _number(m.group(1)) for m in _TAKES_SHARE.finditer(costs)})
        parts += [price * share / 100 for share in shares.values()]
    if parts:
        lineage.read("unit_cost", sum(parts), found + fees, field="unit_economics",
                     note="the founder's own total of the amounts" if total is not None else
                     "the sum of each amount in the answer")
    return sum(parts) if parts else None


#: Words that make an amount in the cost answer a price said again.
_PRICE_WORD = re.compile(r"\b(?:retail|wholesale|trade|rrp|prices?|priced|sell(?:s|ing)?|sold|charg(?:e|es|ing))\b",
                         re.I)
_CLAUSE_END = re.compile(r"[;:!?\n]|[,.](?!\d)")


def _clause_of(text: str, match: re.Match) -> str:
    """The words an amount is said in, out to the nearest breaks on either side."""
    left = max((m.end() for m in _CLAUSE_END.finditer(text, 0, match.start())), default=0)
    right = _CLAUSE_END.search(text, match.end())
    return text[left:right.start() if right else len(text)]


#: A whole number of cents or pence, or a part of one ("3.5 cents"), not the tail of a
#: larger number and not a time: "3.5 cents" became "3.$0.05" and "9 p.m." became
#: "£0.09.m." (review, 2026-12-06).
_CENTS = re.compile(r"(?<![\d.$£€])(\d{1,2}(?:\.\d+)?)\s*(?:cents?\b|¢)", re.I)
_PENCE = re.compile(r"(?<![\d.$£€])(\d{1,2}(?:\.\d+)?)\s*(?:pence\b|p\b(?!\.m))", re.I)


def _hundredth(sign: str, said: str) -> str:
    value = float(said) / 100
    return sign + (f"{value:.2f}" if abs(round(value, 2) - value) < 1e-9 else f"{value:.4f}".rstrip("0"))


def in_money(text: str) -> str:
    """Cents and pence written as money: "bag and label 65 cents" is $0.65. Unread, a part
    of the cost of one sale went missing and the margin rose by it (2026-12-01)."""
    text = _CENTS.sub(lambda m: _hundredth("$", m.group(1)), text)
    return _PENCE.sub(lambda m: _hundredth("£", m.group(1)), text)


#: Words that mark an amount as the total of the others: "about $10 all in".
_ALL_IN = re.compile(r"\b(?:all[- ]in|in\s+total|total|altogether|overall|all\s+told)\b", re.I)


def _own_total(text: str, found: list[re.Match]) -> float | None:
    """An amount said as a total ("all in") that is the sum of the others: the parts' own
    total. Added in with them, "...box $1.00. About $10 a candle all in." read as $20
    (2026-11-20). The word matters: "ink $0.90, postage $3.00" after "paper $2.10" is
    three costs that happen to add up, not a total."""
    if len(found) < 3:
        return None
    amounts = [_number(m.group(2)) for m in found]
    for match, amount in zip(found, amounts):
        # The clause the amount sits in: from the comma or full stop before it to the next.
        start = max(text.rfind(",", 0, match.start()), text.rfind(". ", 0, match.start())) + 1
        ends = [i for i in (text.find(",", match.end()), text.find(". ", match.end())) if i >= 0]
        rest = sum(amounts) - amount
        if (_ALL_IN.search(text[start:min(ends, default=len(text))]) and rest
                and abs(amount - rest) <= 0.05 * amount):
            return amount
    return None


def _price(context: dict) -> tuple[float, str, str] | None:
    """The founder's price for one unit: per item, as a stated average, or per month for
    a subscription. An average is read before a monthly fee, so a membership beside a
    per-use price is not taken for the price (2026-11-17)."""
    from ..quantity import founder_numbers

    from ..quantity import not_known

    if not_known(context, "price"):
        return None
    numbers = founder_numbers(context)
    typed = numbers.price()
    if numbers.paid_by_commission():
        # A commission business: the typed price or none, never the words, which hold the
        # whole sale. A price the founder typed with no unit is a price per sale (a review).
        if typed is None:
            return None
        lineage.read("price", float(numbers.sale_amount(typed)), typed)
        return float(numbers.sale_amount(typed)), typed.per or "sale", typed.sign or "$"
    if typed is not None and typed.per:
        # Read once in the survey and checked against the founder's words (quantity.py). A
        # price billed by the week or the year is a month of it: every cost here is monthly.
        lineage.read("price", float(numbers.sale_amount(typed)), typed)
        return float(numbers.sale_amount(typed)), typed.per, typed.sign or "$"
    item = revenue_plan.item_price(context)
    if item:
        return item[0], item[1], item[2]
    texts = (revenue_plan.answer_to(context, "unit_economics") or "",
             revenue_plan.answer_to(context, "business_model") or "")
    average = next((m for text in texts if (m := _AVERAGE.search(text))), None)
    if average:
        lineage.read("price", _number(average.group(3)), average,
                     field="unit_economics" if average.string is texts[0] else "business_model")
        return _number(average.group(3)), average.group(1).lower(), average.group(2)
    annual, _, _ = sizing.founder_price(context, sizing.venture_currency(context))
    if annual:
        lineage.read("price", annual / 12, text="the yearly price above", note="a twelfth of it")
        return annual / 12, "month", founder_costs.symbol(*texts, context=context)
    said = _BARE_CHARGE.search(texts[0] or texts[1])
    if said:
        lineage.read("price", _number(said.group(2)), said,
                     field="unit_economics" if texts[0] else "business_model")
    return (_number(said.group(2)), "sale", said.group(1)) if said else None


def price(context: dict) -> tuple[float, str, str] | None:
    """The founder's price for one unit, its unit and currency sign; None when unstated."""
    return _price(context)


def _all_answers(context: dict) -> str:
    facts = base.intake_facts(context)
    return " ".join(str(v) for v in facts.values())


def _basics(context: dict):
    """Price, the unit-cost rows, margin per unit, the fixed-cost lines and their monthly
    total: the inputs every figure here, and every goal, is worked out from."""
    priced = _price(context)
    unit_rows, margin = _unit(context, priced)
    client = _per_client(context, priced) if margin is None else None
    if client:
        priced, unit_rows, margin = client["priced"], client["rows"], client["margin"]
    lines = founder_costs.fixed_lines(context)
    fixed = sum(line["amount"] for line in lines) if lines else None
    return priced, unit_rows, margin, lines, fixed, client


def sales_for_take_home(context: dict, yearly: float) -> dict | None:
    """The sales a year that leave the founder `yearly` to keep after the fixed costs and
    the cost of each sale; None when price, margin or fixed costs are not all stated."""
    priced, _, margin, _, fixed, _ = _basics(context)
    if not (priced and margin and margin > 0 and fixed):
        return None
    return {"units": (yearly + fixed * 12) / margin, "unit": priced[1], "price": priced[0],
            "sign": priced[2], "margin": margin, "fixed": fixed}


def _owner_pay(lines: list[dict], margin: float | None, fixed: float | None, cur: str,
               context: dict) -> list[dict[str, Any]]:
    """The founder's own pay and break-even without and with it (step 8). The pay is the
    lines agreed to be the founder's own, else a goal of pay kept; never a published wage.
    Break-even a month keeps its own key and value."""
    from .revenue_plan import goal_of

    if lines and not any(line.get("typed") for line in lines):
        return []         # the older reader's lines carry no mark: nothing is split
    own = sum(line["amount"] for line in lines if line.get("own"))
    goal = goal_of(context)
    from_goal = not own and goal and goal["basis"] == "take_home"
    pay = own if own else (goal["yearly"] / 12 if from_goal else None)
    if pay is None or not (margin and margin > 0 and fixed is not None):
        return []
    without = fixed - own
    out = [_figure("owner_pay_month", "The founder's own pay a month", pay, f"{cur} per month",
                   "stated, a line of the fixed costs" if own else f"stated as pay to keep, {goal['said']}",
                   "founder", read="fixed_costs" if own else "goal")]
    out.append(_figure("break_even_month_without_owner_pay", "Break-even a month without the founder's pay",
                       math.ceil(without / margin - 1e-9) if without > 0 else 0, "sales",
                       "(monthly fixed costs - the founder's pay) / margin on one sale, rounded up",
                       uses=("fixed_costs_month", "owner_pay_month", "unit_margin")))
    out.append(_figure("break_even_month_with_owner_pay", "Break-even a month with the founder's pay",
                       math.ceil((without + pay) / margin - 1e-9), "sales",
                       "(monthly fixed costs without the founder's pay + that pay) / margin on one sale, rounded up",
                       uses=("fixed_costs_month", "owner_pay_month", "unit_margin")))
    return out


def figures(context: dict) -> dict[str, Any]:
    """The venture's standard figures, each with its formula; empty when nothing is
    stated to compute from."""
    priced, unit_rows, margin, lines, fixed, client = _basics(context)
    cur = priced[2] if priced else founder_costs.symbol(
        *(str(v) for v in base.intake_facts(context).values()), context=context)
    # Whole sales: the one that covers the costs is the next whole one. Stored as 62.09,
    # writers rounded it to 62 and 63 in one report (2026-12-01; 139 and 140 on 11-25).
    break_even = math.ceil(fixed / margin - 1e-9) if fixed and margin and margin > 0 else None
    capacity = revenue_plan.stated_capacity(context, priced[1]) if priced else None
    unpaid = "" if _pays_founder(context, lines) else UNPAID
    seat = bool(client) or (bool(priced) and _per_seat_month(context, priced))
    vat_rows = _after_vat(context, priced, margin, fixed, unpaid)
    out = (unit_rows + _fixed(fixed, cur, unpaid, len(lines))
           + _break_even(break_even, priced, (capacity or {}).get("days_a_year"), seat, unpaid)
           + _capacity_rows(capacity, priced, break_even) + _starting(context, priced, break_even)
           + _channels(context, priced, margin, fixed, unpaid)
           + _planned_hire(context, priced, margin, fixed, cur)
           + vat_rows
           + _target(context, priced, capacity, fixed, cur, margin, unpaid)
           + _owner_pay(lines, margin, fixed, cur, context)
           + _startup(context, margin, cur)
           + _lifetime(context, priced, margin, cur)
           + _membership(context, priced, margin, fixed, cur))
    return {"figures": out}


def explain(context: dict) -> list[dict[str, Any]]:
    """The same figures, each with the code that made it, the keys of the figures it was
    worked out from, and how the founder's words under it were read (lineage.py). For a
    diagnosis only: a report is never written from this."""
    with lineage.tracing() as trace:
        return trace.tree(figures(context)["figures"])


def explained(context: dict, key: str | None = None) -> str:
    """`explain` as text, a figure above what it was made from, down to the founder's
    words; one figure's tree when `key` is given."""
    rows = {row["key"]: row for row in explain(context)}

    def reading(read: dict, by: dict) -> str:
        at = read.get("read_by") or by
        how = (f"pattern {read['pattern']}" if read["how"] == "wording" else
               f"the typed {read.get('kind') or 'figure'}" if read["how"] == "typed" else "code")
        amount = f" as {read['amount']:g}" if isinstance(read.get("amount"), (int, float)) else ""
        said = f"\"{read['text']}\"" + (f" in {read['field']}" if read.get("field") else "")
        gives = f"{read['value']:g}" if isinstance(read.get("value"), (int, float)) else ""
        gives = (f"; one of {read['parts']} making {gives}" if read.get("parts") else f"; gives {gives}") if gives else ""
        return (f"read {said}{amount}, by {how}{gives}" + (f"; {read['note']}" if read.get("note") else "")
                + f"  ({at.get('function')} {at.get('file')}:{at.get('line')})")

    def lines(name: str, depth: int, nested: bool) -> list[str]:
        row, pad = rows.get(name), "    " * depth
        if row is None:
            return [f"{pad}{name}: not made in this run"]
        by = row["made_by"] or {}
        out = [f"{pad}{name} = {row['value']:g} {row['unit']}    [{row['formula']}]",
               f"{pad}  made by {by.get('function')}  {by.get('file')}:{by.get('line')}"]
        out += [f"{pad}  {reading(read, by)}" for read in row["read"]]
        if row["uses"] and not nested:
            out.append(f"{pad}  from " + ", ".join(row["uses"]))
        for used in row["uses"] if nested else ():
            out += lines(used, depth + 1, nested)       # `uses` names earlier figures: no cycle
        return out

    return "\n".join(line for name in ([key] if key else list(rows)) for line in lines(name, 0, bool(key)))


#: Said on a figure that leaves the founder's own pay out, so no reader takes it for a
#: living: 4 of the 6 beta reports' break-evens did, silently (2026-11-20).
UNPAID = ", before any pay for the founder"
_FOUNDER_PAY = re.compile(r"\b(?:my|our|owner'?s?|founders?'?s?)\s+(?:own\s+)?(?:wages?|salary|"
                          r"salaries|pay|drawings?)\b|\bpay(?:ing)?\s+(?:myself|ourselves)\b|"
                          r"\bdrawings?\b", re.I)
#: A price per person per month: "$39 per practitioner per month" is a seat, not a sale.
_SEAT_MONTH = re.compile(r"(?:per|a|an|each)\s+[a-z]+(?:[\s-](?!(?:per|a)\b)[a-z]+){0,2}\s+(?:per|a)\s+month\b",
                         re.I)


#: How many of the priced item one customer has: "A typical restaurant has about 20 tanks".
_TYPICAL = re.compile(r"\b(?:typical|average)\s+([a-z]+)\s+(?:has|have|holds?|needs?|takes?|keeps?)\s+"
                      r"(?:about\s+|around\s+|roughly\s+|some\s+)?(\d[\d,]*)\s+([a-z]+)", re.I)
_VISITS = re.compile(r"\b(\d+)\s+visits?\s+(?:a|per|each)\s+month\b", re.I)
_PER_VISIT = re.compile(r"\b(?:each|a|per|every)\s+visit\s+costs?\s+(?:us\s+)?(?:maybe\s+|about\s+|around\s+|"
                        r"roughly\s+)?([$£€])(\d[\d,]*(?:\.\d+)?)|([$£€])(\d[\d,]*(?:\.\d+)?)\s+(?:a|per)\s+visit\b",
                        re.I)
_PER_CLIENT_MONTH = re.compile(r"([$£€])(\d[\d,]*(?:\.\d+)?)\s+(?:a|per|each)\s+(client|customer|account|site)"
                               r"\s+(?:a|per)\s+month\b", re.I)
_UPFRONT = re.compile(r"([$£€])(\d[\d,]*(?:\.\d+)?)[^.]{0,60}?\bup[- ]?front\b", re.I)


def _per_client(context: dict, priced) -> dict | None:
    """Price and cost on one footing, a customer a month, when the founder priced per item
    ("£4 per plant per month") but costed per visit and per customer ("£9 a visit",
    "£12 a client a month"). The two never met, so the beta report had no margin and no
    break-even of its own (2026-11-20). The price is the item price times the typical
    count the founder gave, so it stays before VAT as quoted; costs are a visit times the
    visits a month, plus the monthly cost per customer."""
    if not priced or not _per_seat_month(context, priced):
        return None
    answers = _all_answers(context)
    typical = next((m for m in _TYPICAL.finditer(answers)
                    if revenue_plan.singular(m.group(3).lower()) == revenue_plan.singular(priced[1])), None)
    costs = revenue_plan.answer_to(context, "unit_economics") or ""
    visit, visits = _PER_VISIT.search(costs), _VISITS.search(answers)
    monthly = _PER_CLIENT_MONTH.search(costs)
    if not typical or not (monthly or (visit and visits)):
        return None
    item_price, item, cur = priced
    count = _number(typical.group(2))
    noun = monthly.group(3).lower() if monthly else "client"
    per_visit = _number(visit.group(2) or visit.group(4)) if visit and visits else 0.0
    many = int(visits.group(1)) if visit and visits else 0
    cost = per_visit * many + (_number(monthly.group(2)) if monthly else 0.0)
    price = item_price * count
    margin = price - cost
    parts = [f"{cur}{per_visit:g} a visit x {many} visits a month"] if many else []
    parts += [f"{cur}{_number(monthly.group(2)):g} a {noun} a month"] if monthly else []
    unit = f"{cur} per {noun} per month"
    rows = [_figure("price", f"Price a {noun}", price, unit,
                    f"{cur}{item_price:g} per {item} x {count:g} {item}s a typical "
                    f"{typical.group(1).lower()}", "calculated", read=("price", typical)),
            _figure("unit_cost", f"Cost of serving a {noun}", cost, unit, " + ".join(parts),
                    "calculated", read=(visit, visits, monthly)),
            _figure("unit_margin", f"Margin a {noun}", margin, unit, f"price a {noun} - cost of serving one",
                    uses=("price", "unit_cost"))]
    if price:
        rows.append(_figure("unit_margin_share", "Margin as a share of price", margin / price, "fraction",
                            "margin / price", uses=("unit_margin", "price")))
    upfront = _UPFRONT.search(costs)
    if upfront:
        cost_once = _number(upfront.group(2))
        rows.append(_figure("upfront_cost_per_client", f"Up-front cost of a new {noun}", cost_once,
                            f"{cur} per {noun}", "stated", "founder", read=upfront))
        if margin > 0:
            rows.append(_figure("upfront_payback_months", f"Months a new {noun} takes to repay it",
                                cost_once / margin, "months", f"up-front cost / margin a {noun}",
                                uses=("upfront_cost_per_client", "unit_margin")))
    return {"priced": (price, noun, cur), "rows": rows, "margin": margin}


def _pays_founder(context: dict, lines: list[dict]) -> bool:
    """Whether the fixed costs hold the founder's own pay. Read lines carry it, agreed by the
    reader and the founder's words (quantity.py); the wording below is the older reader's,
    for answers no reader could read (it took "wages for two baristas" as the founder's)."""
    if any(line.get("typed") for line in lines):
        return any(line.get("own") for line in lines)
    facts = base.intake_facts(context)
    said = " ".join([str(facts.get("fixed_costs") or ""), str(facts.get("monthly_cost_estimate") or ""),
                     *(str(line.get("name") or "") for line in lines)])
    return bool(_FOUNDER_PAY.search(said))


def _per_seat_month(context: dict, priced) -> bool:
    if priced[1] in ("month", "sale"):
        return False
    from ..quantity import founder_numbers

    typed = founder_numbers(context).price()
    if typed is not None and typed.per:
        return typed.period is not None      # billed by the calendar: one customer, each month
    said = " ".join(str(revenue_plan.answer_to(context, k) or "") for k in ("business_model", "pricing"))
    return bool(_SEAT_MONTH.search(said))


def _unit(context: dict, priced) -> tuple[list[dict[str, Any]], float | None]:
    """The price, the cost of one sale and the margin between them."""
    if not priced:
        return [], None
    price, unit, cur = priced
    from ..quantity import founder_numbers

    typed = founder_numbers(context).price()
    # A price billed by the year is shown as the month of it the costs are set against,
    # and says so: "32.5, stated" beside "$390 a year" read as another price.
    from ..quantity import WORKED_OUT

    stated = (f"stated as {cur}{typed.amount:,.0f} a year, shown as a month of it"
              if typed is not None and typed.per and typed.period == "year" else "stated")
    made = typed is not None and typed.label == WORKED_OUT
    out = [_figure("price", "Price", price, f"{cur} per {unit}",
                   "the founder's commission x what one sale usually comes to" if made else stated,
                   "calculated" if made else "founder", read="price")]
    cost = unit_cost(context, unit if unit not in ("month", "sale") else None, price)
    if cost is None or cost >= price:
        # A sale that costs what it sells for, or more, is a misreading far more often than
        # a business: no margin is worked out from it, and no break-even.
        return out, None
    margin = price - cost
    out += [_figure("unit_cost", "Cost of one sale", cost, f"{cur} per {unit}", "stated",
                    "founder", read="unit_cost"),
            _figure("unit_margin", "Margin on one sale", margin, f"{cur} per {unit}",
                    "price - cost of one sale", uses=("price", "unit_cost"))]
    if price:
        out.append(_figure("unit_margin_share", "Margin as a share of price", margin / price,
                           "fraction", "margin / price", uses=("unit_margin", "price")))
    return out, margin


def _fixed(fixed: float | None, cur: str, unpaid: str = "", items: int = 1) -> list[dict[str, Any]]:
    if not fixed:
        return []
    # One stated total is the founder's figure; a sum of their items is worked out from them
    # (labelled the founder's, it sat beside a different total they had stated, 2026-12-01).
    return [_figure("fixed_costs_month", "Fixed costs a month" + unpaid, fixed, f"{cur} per month",
                    "sum of the stated fixed costs", "founder" if items <= 1 else "calculated",
                    read="fixed_costs"),
            _figure("fixed_costs_year", "Fixed costs a year" + unpaid, fixed * 12, f"{cur} per year",
                    "monthly fixed costs x 12", uses=("fixed_costs_month",))]


def _break_even(break_even: float | None, priced, days_a_year: int | None = None,
                seat: bool = False, unpaid: str = "") -> list[dict[str, Any]]:
    if not break_even:
        return []
    unit = priced[1]
    if unit == "month" or seat:
        # A subscription is paid monthly: break-even is customers paying each month, and
        # "8.7 practitioners a day" means nothing (clinic beta report, 2026-11-20).
        noun = "paying customers" if unit == "month" else f"paying {many(unit)}"
        return [_figure("break_even_month", f"{noun.capitalize()} needed to break even{unpaid}",
                        break_even, noun, "monthly fixed costs / monthly margin per customer, rounded up",
                        uses=("fixed_costs_month", "unit_margin"))]
    # Per day worked, and only where the founder said which days. Divided by the 365 days of
    # the calendar it was a figure for a business open every day, which nobody said (step 8,
    # 2026-12-10); capacity counted working days while break-even divided by 30 (2026-11-20).
    month = _figure("break_even_month", "Break-even a month" + unpaid, break_even, many(unit),
                    "monthly fixed costs / margin on one sale, rounded up to a whole sale",
                    uses=("fixed_costs_month", "unit_margin"))
    year = _figure("break_even_year", "Break-even a year" + unpaid, break_even * 12, many(unit),
                   "monthly break-even x 12", uses=("break_even_month",))
    if not days_a_year:
        return [month, year]
    return [month,
            _figure("break_even_day", "Break-even a working day" + unpaid, break_even * 12 / days_a_year, many(unit),
                    f"monthly break-even x 12 / {days_a_year} working days",
                    uses=("break_even_month",), read="capacity"),
            year]


#: A second channel's price beside the retail one: "Wholesale $17", "trade price £9".
_CHANNEL = re.compile(r"\b(wholesale|trade)\b[^.$£€\d]{0,20}([$£€])(\d[\d,]*(?:\.\d+)?)", re.I)
#: The same with the price first: "$8.50 a bag wholesale" (unread until 2026-12-01).
_CHANNEL_AFTER = re.compile(r"([$£€])(\d[\d,]*(?:\.\d+)?)\s+(?:(?:a|an|per|each)\s+[a-z]+\s+)?(wholesale|trade)\b",
                            re.I)
#: What a marketplace keeps of the channel's price: "they take 15%", "a 10% commission".
_TAKES = re.compile(r"\b(?:takes?|keeps?|commission(?:\s+of)?)\s+(?:about\s+|around\s+)?(\d+(?:\.\d+)?)\s?%"
                    r"|(\d+(?:\.\d+)?)\s?%\s+commission", re.I)
_SHARES = {"half": 0.5, "a half": 0.5, "a third": 1 / 3, "a quarter": 0.25, "two thirds": 2 / 3,
           "three quarters": 0.75, "most": None}
#: An even split between the two channels: "about half and half", "50/50".
_EVEN_SPLIT = re.compile(r"\bhalf\s+and\s+half\b|\b50\s?[/:-]\s?50\b", re.I)
_CHANNEL_SHARE = re.compile(r"\b(\d+(?:\.\d+)?\s?%|half|a third|a quarter|two thirds|three quarters)"
                            r"\s+(?:of\s+(?:it|them|sales)\s+)?(?:\w+\s+){0,1}?(wholesale|trade)\b", re.I)


def _channels(context: dict, priced, margin: float | None, fixed: float | None,
              unpaid: str = "") -> list[dict[str, Any]]:
    """A second, lower channel price (wholesale, trade) beside the retail one: its margin,
    break-even if every sale went that way, and at the founder's stated mix.

    The candle beta report priced every sale at $34 retail while half the plan sold at
    $17 wholesale less a marketplace's cut, and said so only in prose (2026-11-20)."""
    if not priced or margin is None or priced[1] in ("month", "sale"):
        return []
    model = revenue_plan.answer_to(context, "business_model") or ""
    from ..quantity import founder_numbers

    second = next((q for q in founder_numbers(context).prices()
                   if q.channel and q.amount is not None and q.amount < priced[0]), None)
    if second is not None:
        model = f"{second.sign}{second.amount:g} {second.channel}. " + model
    found = _CHANNEL.search(model)
    after = None if found else _CHANNEL_AFTER.search(model)
    found = found or after
    said_price = _number(found.group(2 if after else 3)) if found else None
    if not found or said_price >= priced[0]:
        return []
    channel, price, unit, cur = found.group(3 if after else 1).lower(), said_price, priced[1], priced[2]
    sentence = model[found.start():].split(".")[0] + "." + "".join(model[found.end():].split(".")[1:2])
    take = _TAKES.search(sentence)
    kept = 1 - _number(take.group(1) or take.group(2)) / 100 if take else 1.0
    cost = priced[0] - margin
    channel_margin = price * kept - cost
    out = [_figure(f"{channel}_price", f"{channel.capitalize()} price", price, f"{cur} per {unit}",
                   "stated", "founder", read=(second, found)),
           _figure(f"{channel}_margin", f"Margin on one {channel} sale", channel_margin,
                   f"{cur} per {unit}", f"{channel} price" + (" less the marketplace's cut" if take
                                                               else "") + " - cost of one sale",
                   uses=(f"{channel}_price", "unit_cost"), read=take)]
    if fixed and channel_margin > 0:
        out.append(_figure(f"break_even_month_all_{channel}",
                           f"Break-even a month if every sale is {channel}{unpaid}",
                           math.ceil(fixed / channel_margin - 1e-9), many(unit),
                           f"monthly fixed costs / margin on one {channel} sale, rounded up",
                           uses=("fixed_costs_month", f"{channel}_margin")))
    mix = " ".join(str(revenue_plan.answer_to(context, k) or "")
                   for k in ("success_target", "business_model"))
    said = _CHANNEL_SHARE.search(mix)
    even = None if said else _EVEN_SPLIT.search(mix)
    if said or even:
        word = said.group(1).lower() if said else "half"
        share = _number(word.rstrip("% ")) / 100 if word[0].isdigit() else _SHARES.get(word)
        if share and 0 < share < 1:
            blended = (1 - share) * margin + share * channel_margin
            out += [_figure(f"{channel}_share", f"Share of sales {channel}", share, "fraction",
                            "stated", "founder", read=said or even),
                    _figure("blended_margin", "Margin on one sale at the stated mix", blended,
                            f"{cur} per {unit}", f"retail margin x retail share + {channel} margin "
                            f"x {channel} share", uses=("unit_margin", f"{channel}_margin", f"{channel}_share"))]
            if fixed and blended > 0:
                out.append(_figure("break_even_month_blended",
                                   f"Break-even a month at the stated mix{unpaid}",
                                   fixed / blended, many(unit),
                                   "monthly fixed costs / margin at the stated mix",
                                   uses=("fixed_costs_month", "blended_margin")))
    return out


#: A hire the founder plans: "Hire a technician at about 50 clients, roughly £2,200 a month".
_HIRE = re.compile(r"\b(?:hire|take\s+on|bring\s+on|add)\b[^.]*?([$£€])(\d[\d,]*(?:\.\d+)?)\s*"
                   r"(?:a|per)\s+month\b", re.I)
_HIRE_AT = re.compile(r"\bat\s+(?:about\s+|around\s+|roughly\s+)?(\d[\d,]*)\s+([a-z]+)", re.I)


def _planned_hire(context: dict, priced, margin: float | None, fixed: float | None,
                  cur: str) -> list[dict[str, Any]]:
    """A hire the founder plans, added to fixed costs: what break-even becomes after it.

    The office-care beta report called its year-two target "attainable" though the
    founder's own planned technician moved break-even from 35 clients to 55 (2026-11-20)."""
    said = revenue_plan.answer_to(context, "scalability") or ""
    hire = _HIRE.search(said)
    if not hire or not fixed:
        return []
    wage = _number(hire.group(2))
    sentence = said[max(said.rfind(".", 0, hire.start()) + 1, 0):hire.end()]
    when = _HIRE_AT.search(sentence)
    out = [_figure("planned_hire_cost", "Planned hire a month", wage, f"{cur} per month",
                   "stated", "founder", read=hire),
           _figure("fixed_costs_month_after_hire", "Fixed costs a month after the planned hire",
                   fixed + wage, f"{cur} per month", "monthly fixed costs + planned hire",
                   uses=("fixed_costs_month", "planned_hire_cost"))]
    if when:
        out.append(_figure("planned_hire_at", "Planned hire when sales reach",
                           _number(when.group(1)), when.group(2).lower(), "stated", "founder", read=when))
    if margin and margin > 0 and priced:
        unit = priced[1]
        out.append(_figure("break_even_month_after_hire", "Break-even a month after the planned hire",
                           (fixed + wage) / margin,
                           "paying customers" if unit == "month" else many(unit),
                           "(monthly fixed costs + planned hire) / margin on one sale",
                           uses=("fixed_costs_month_after_hire", "unit_margin")))
    return out


def _capacity_rows(capacity: dict | None, priced, break_even: float | None) -> list[dict[str, Any]]:
    if not capacity:
        return []
    top = capacity["yearly"]
    # A rate by the day with no days said is counted as every day it could be: the most, and
    # said so (step 8, 2026-12-10).
    unsaid = capacity.get("period") == "day" and not capacity.get("days_a_year")
    out = [_figure("capacity_year", "Most that can be sold a year", top, many(priced[1]),
                   "stated capacity over a year" + (", counted as every day of the year or of the weeks "
                                                    "given, since the days worked were not said" if unsaid else ""),
                   read="capacity"),
           _figure("revenue_at_capacity_year", "Revenue at full capacity a year",
                   top * priced[0], f"{priced[2]} per year", "yearly capacity x price",
                   uses=("capacity_year", "price"))]
    if break_even:
        out.append(_figure("break_even_share_of_capacity", "Share of capacity break-even needs",
                           break_even / (top / 12), "fraction",
                           "monthly break-even / monthly capacity", uses=("break_even_month", "capacity_year")))
    return out


def _starting(context: dict, priced, break_even: float | None) -> list[dict[str, Any]]:
    """The founder's own starting estimate, a month at a time, against break-even."""
    start = revenue_plan.starting_volume(context, priced[1]) if priced else None
    if not start:
        return []
    month = start["yearly"] / 12
    out = [_figure("starting_volume_month", "Expected sales a month at first", month,
                   many(priced[1]), f"stated {start['amount']:g} a {start['period']}, over a month",
                   read="starting")]
    if break_even:
        out.append(_figure("break_even_covered_at_start", "Share of break-even the starting "
                           "estimate covers", month / break_even, "fraction",
                           "expected sales a month at first / monthly break-even",
                           uses=("starting_volume_month", "break_even_month")))
    return out


def _target(context: dict, priced, capacity, fixed, cur: str, margin: float | None = None,
            unpaid: str = "") -> list[dict[str, Any]]:
    """The founder's money goal, set against capacity and a year of fixed costs: a sales
    target as it stands, a goal for pay as the sales that leave it."""
    goal = revenue_plan.goal_of(context)
    if goal and goal["basis"] == "take_home":
        if any(line.get("own") for line in founder_costs.fixed_lines(context)):
            # The fixed costs already hold the founder's pay: the goal of pay is not added on
            # top of it in silence (it counted the pay twice, 2026-12-10). The report says so.
            return []
        return _take_home(context, goal, priced, capacity)
    target = revenue_plan.money_target_of(context)
    if target is None:
        return []
    # "Revenue target", not "First-year": founders give targets for year two as well.
    stated = "stated" if not goal or goal["period"] == "year" else f"stated, {goal['said']}, for a year"
    out = [_figure("target_revenue", "Revenue target", target, f"{cur} per year", stated, "founder",
                   read="goal")]
    if priced and capacity and priced[0] and capacity["yearly"]:
        out.append(_figure("target_share_of_capacity", "Share of capacity the target needs",
                           target / priced[0] / capacity["yearly"], "fraction",
                           "target / price / yearly capacity",
                           uses=("target_revenue", "price", "capacity_year")))
    if priced and capacity and target > capacity["yearly"] * priced[0]:
        out.append(_figure("target_over_capacity", "Target above revenue at full capacity",
                           target - capacity["yearly"] * priced[0], f"{cur} per year",
                           "target - revenue at full capacity",
                           uses=("target_revenue", "revenue_at_capacity_year")))
    if fixed and target < fixed * 12:
        out.append(_figure("target_below_fixed_costs", "Target short of a year of fixed costs",
                           fixed * 12 - target, f"{cur} per year", "yearly fixed costs - target",
                           uses=("fixed_costs_year", "target_revenue")))
    over = bool(priced and capacity and target > capacity["yearly"] * priced[0])
    model = revenue_plan.answer_to(context, "business_model") or ""
    other = _CHANNEL.search(model) or _CHANNEL_AFTER.search(model)
    if other and priced and capacity and capacity["yearly"]:
        # "Mostly wholesale" at the retail price understated what the goal takes: the share
        # of capacity is given at the second price too (2026-12-01).
        after = other.re is _CHANNEL_AFTER
        channel, second = other.group(3 if after else 1).lower(), _number(other.group(2 if after else 3))
        if 0 < second < priced[0]:
            out.append(_figure(f"target_share_of_capacity_all_{channel}",
                               f"Share of capacity the target needs if every sale is {channel}",
                               target / second / capacity["yearly"], "fraction",
                               f"target / {channel} price / yearly capacity",
                               uses=("target_revenue", "capacity_year"), read=other))
    if not over and not (_CHANNEL.search(model) or _CHANNEL_AFTER.search(model)):
        # A target past capacity cannot be met, and one sold at two prices is not all sold
        # at the first: neither has one answer for what it leaves (2026-12-01).
        out += _kept_at_target(context, target, priced, margin, fixed, cur, unpaid)
    return out


def _after_vat(context: dict, priced, margin, fixed, unpaid: str) -> list[dict[str, Any]]:
    """Margin and break-even once VAT is charged, for prices that include it: a sixth of
    each sale is then VAT. A report gave only the figures before registration for a
    business whose own goal would require it (2026-12-01)."""
    from . import vat

    if not (priced and priced[2] == "£" and margin and vat.basis(context) == "included"):
        return []
    each = margin - priced[0] * vat.VAT_SHARE_OF_GROSS
    out = [_figure("margin_after_vat", "Margin on one sale once VAT is charged", each,
                   f"£ per {priced[1]}", "margin - a sixth of the price", uses=("unit_margin", "price"))]
    if fixed and each > 0:
        out.append(_figure("break_even_month_after_vat", "Break-even a month once VAT is charged" + unpaid,
                           math.ceil(fixed / each - 1e-9), many(priced[1]),
                           "monthly fixed costs / margin once VAT is charged, rounded up",
                           uses=("fixed_costs_month", "margin_after_vat")))
    return out


def _kept_at_target(context: dict, target: float, priced, margin, fixed, cur: str,
                    unpaid: str) -> list[dict[str, Any]]:
    """What the founder keeps a month at a sales target: a sales goal is not income, and
    no report said what £10k a month coming in would leave (2026-12-01). Prices that
    include VAT lose a sixth of each sale to it once the business must register."""
    if not (priced and priced[0] and margin and fixed):
        return []
    from . import vat

    each, after = margin, ""
    if vat.basis(context) == "included" and priced[2] == "£" and (
            vat.registered(context) or target >= vat.THRESHOLD_GBP):
        each, after = margin - priced[0] * vat.VAT_SHARE_OF_GROSS, ", after VAT"
    kept = target / priced[0] * each / 12 - fixed
    return [_figure("kept_at_target", "What the founder keeps a month at the target", kept,
                    f"{cur} per month", f"target / price x margin per {priced[1]}{after}, a month, "
                    "- monthly fixed costs" + unpaid,
                    uses=("target_revenue", "price", "unit_margin", "fixed_costs_month"))]


def _take_home(context: dict, goal: dict, priced, capacity) -> list[dict[str, Any]]:
    """What the founder wants to keep, and the sales a month that leave it."""
    unit = priced[1] if priced else "sale"
    out = [_figure("target_take_home", "What the founder wants to keep", goal["yearly"] / 12,
                   f"{goal['sign']} per month", f"stated, {goal['said']}", "founder", read="goal")]
    needed = sales_for_take_home(context, goal["yearly"])
    if needed is None:
        return out
    # Whole sales, as break-even is, and what follows worked out from the whole number.
    # Stored as 195.5955, four sections and the author each wrote "195.5955 lessons a
    # month", and the revenue beside it ran to four decimal places (real run, 2026-12-08).
    monthly = math.ceil(needed["units"] / 12 - 1e-9)
    out.append(_figure("sales_for_take_home", "Sales a month that leave it", monthly,
                       f"{many(unit)} per month", f"(monthly fixed costs + amount kept a month) / margin per {unit}, "
                       "rounded up to a whole sale",
                       uses=("fixed_costs_month", "target_take_home", "unit_margin")))
    out.append(_figure("revenue_for_take_home", "Revenue a year those sales bring",
                       monthly * 12 * needed["price"], f"{needed['sign']} per year",
                       f"sales a month x 12 x price per {unit}", uses=("sales_for_take_home", "price")))
    if capacity and capacity["yearly"]:
        out.append(_figure("take_home_share_of_capacity", "Share of capacity the goal needs",
                           monthly * 12 / capacity["yearly"], "fraction",
                           "sales a year needed / yearly capacity",
                           uses=("sales_for_take_home", "capacity_year")))
    return out


def _startup(context: dict, margin: float | None, cur: str) -> list[dict[str, Any]]:
    """What the founder pays once before opening, and the sales whose margin repays it.
    Never spread over months and never added to the fixed costs: no period was said for it
    (step 8, 2026-12-10). Nothing said, nothing shown."""
    from ..quantity import founder_numbers, founder_words

    start = founder_numbers(context).startup_costs(founder_words(context))
    if start is None:
        return []
    total = start["total"]
    items = len(start["lines"])
    out = [_figure("startup_costs", "Costs paid once before opening", total, f"{cur} once",
                   "stated: none" if start["none"] else "stated" if items == 1 else "sum of the stated costs paid once",
                   "founder" if items <= 1 else "calculated", read=start["read"])]
    if total > 0 and margin and margin > 0:
        out.append(_figure("sales_to_repay_startup", "Sales whose margin repays them", math.ceil(total / margin - 1e-9),
                           "sales", "costs paid once / margin on one sale, rounded up to a whole sale",
                           uses=("startup_costs", "unit_margin")))
    return out


def _unit_key(word: str | None) -> str:
    from ..quantity import _unit
    return _unit(word) or ""


def _margin_for(margin: float | None, billed: str | None, period: str | None) -> float | None:
    """The margin on one sale restated for a period of the calendar. The calculator states a
    price billed by the month or the year as a month's (`_price`), so a yearly plan's margin is
    twelve of them; a weekly or daily one is a price per use. Only a restatement of the same
    money; None where the price is not billed by the month or the year."""
    from ..quantity import PER_YEAR

    if margin is None or billed not in ("month", "year") or period not in ("month", "year"):
        return None
    return margin * PER_YEAR["month"] / PER_YEAR[period]


#: The form a customer's lifetime margin is worked out by, and where it is from.
LIFETIME = {"form": "margin a period / share of customers lost a period",
            "source": "Gupta and Lehmann (2003), Customers as assets, Journal of Interactive Marketing 17(1): "
                      "lifetime value with the margin at the start of each period and no discount rate"}


def _lifetime(context: dict, priced, margin, cur: str) -> list[dict[str, Any]]:
    """A subscriber's lifetime and its margin, set against what winning one costs (step 8).

    From the founder's typed figures only: the share of customers lost each period (said, or
    worked out from the share said to stay) and the cost to win one. A customer pays at the
    start of each period and leaves with the share lost, so the margin over a lifetime is
    the margin of a period over that share, undiscounted (`LIFETIME`). Shown only where the
    share is for the period the price is billed by: "20% a year" beside "£20 a month" would
    need a rate the founder did not give, and per-use sales have no period at all."""
    from ..quantity import founder_numbers

    from ..quantity import not_known

    numbers = founder_numbers(context)
    churn = None if not_known(context, "churn") else numbers.churn()
    won = None if not_known(context, "acquisition_cost") else numbers.acquisition_cost()
    price = numbers.price()
    seats = price is not None and price.per and any(
        _unit_key(r.unit) == _unit_key(price.per) for r in numbers.ratios)
    if seats or _per_client(context, priced):
        # One customer is several of what the price is per ("6 practitioners a clinic"), or a
        # client's bill: a lifetime per seat is not one per customer (a review, 2026-12-11).
        # Each figure is still shown as said.
        price = None
    from . import vat as vat_rules

    if (priced and margin is not None and vat_rules.basis(context) == "included" and priced[2] == "£"
            and vat_rules.registered(context)):
        # The margin kept once VAT is charged, only where the business charges it (a review,
        # 2026-12-11: "all in, not VAT registered" lost a sixth of its margin).
        margin = margin - priced[0] * vat_rules.VAT_SHARE_OF_GROSS
    billed = price.period if price is not None else None
    out: list[dict[str, Any]] = []
    lifetime_margin = None
    if churn is not None:
        out.append(_figure("churn", f"Customers lost each {churn.period}", churn.share, "fraction",
                           "stated" if numbers.said_churn() else "1 - the share said to stay",
                           "founder", read=churn))
        a_period = _margin_for(margin, billed, churn.period)
        if billed and churn.period == billed and a_period and a_period > 0 and churn.share > 0:
            periods = 1 / churn.share
            lifetime_margin = a_period * periods
            out += [_figure("lifetime_periods", f"Average customer lifetime, in {billed}s", periods, f"{billed}s",
                            "1 / share of customers lost each " + billed, uses=("churn",)),
                    _figure("lifetime_margin", "Margin over a customer's lifetime, undiscounted", lifetime_margin,
                            f"{cur} per customer", LIFETIME["form"] + "; " + LIFETIME["source"],
                            uses=("unit_margin", "churn"))]
    if won is not None:
        out.append(_figure("acquisition_cost", "Cost to win a customer", won.amount, f"{won.sign} per customer",
                           "stated", "founder", read=won))
        same = price is not None and won.currency == price.currency
        a_period = _margin_for(margin, billed, billed)
        if same and a_period and a_period > 0:
            out.append(_figure("acquisition_payback", f"{billed.capitalize()}s of margin that repay it",
                               math.ceil(won.amount / a_period - 1e-9), f"{billed}s",
                               f"cost to win a customer / margin a {billed}, rounded up",
                               uses=("acquisition_cost", "unit_margin")))
        if same and lifetime_margin is not None:
            out.append(_figure("lifetime_margin_less_acquisition",
                               "Lifetime margin less the cost to win the customer",
                               lifetime_margin - won.amount, f"{cur} per customer",
                               "lifetime margin - cost to win a customer",
                               uses=("lifetime_margin", "acquisition_cost")))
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
    if abs(fee_value - priced[0]) < 1e-9:
        # The price itself, read per box where the founder said "subscription, $26 a
        # month": one stream, shown as a membership beside itself (found 2026-12-07).
        return []
    revenue = fee_value * count
    out = [_figure("membership_fee", "Membership fee", fee_value, f"{cur} per member per month",
                   "stated", "founder", read=fee),
           _figure("members_target", "Member target", count, "members", "stated", "founder", read=members),
           _figure("membership_revenue_month", "Membership revenue a month at the target",
                   revenue, f"{cur} per month", "member target x monthly fee",
                   uses=("members_target", "membership_fee"))]
    if not fixed or not margin or margin <= 0 or fixed <= revenue:
        return out
    unit = priced[1]
    out.append(_figure("break_even_month_with_members", "Break-even a month with the member target",
                       (fixed - revenue) / margin, many(unit),
                       "(monthly fixed costs - membership revenue) / margin on one sale, "
                       "if members buy nothing at a discount",
                       uses=("fixed_costs_month", "membership_revenue_month", "unit_margin")))
    sentence = next((part for part in model.split(".") if fee.group(0) in part), model)
    discount = _DISCOUNT.search(sentence)
    member_margin = (priced[0] * (1 - _number(discount.group(1)) / 100) - (priced[0] - margin)
                     if discount else None)
    if member_margin is not None:
        out.append(_figure("member_discount", "Member discount", _number(discount.group(1)) / 100,
                           "fraction", "stated", "founder", read=discount))
        if member_margin > 0:
            out.append(_figure("break_even_month_all_members",
                               "Break-even a month with the member target, if every sale is a "
                               "member's", (fixed - revenue) / member_margin, many(unit),
                               "(monthly fixed costs - membership revenue) / margin on a "
                               "member's sale after the discount",
                               uses=("fixed_costs_month", "membership_revenue_month", "price",
                                     "unit_cost", "member_discount")))
    return out
