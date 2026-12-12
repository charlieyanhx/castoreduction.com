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
from typing import Any

from . import base, founder_costs, lineage, revenue_plan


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


def unit_cost(context: dict, unit: str | None = None, price: float | None = None) -> float | None:
    """What one sale costs the founder, from the typed costs put in the unit the price is
    per (quantity.FounderNumbers.unit_cost): each amount once, each share taken of the
    price. None with no typed price or cost, or when a cost cannot be put in the unit sold:
    the review page asks. `unit` and `price` are kept for callers that pass them."""
    from ..quantity import founder_numbers, not_known

    if not_known(context, "unit_cost"):
        return None
    numbers = founder_numbers(context)
    if not numbers.of_kind("unit_cost") or numbers.price() is None:
        return None
    typed = numbers.unit_cost()
    if typed is not None:
        lineage.read("unit_cost", typed, numbers.unit_costs())
    return typed


def _price(context: dict) -> tuple[float, str, str] | None:
    """The founder's price for one unit, as typed and checked against their words
    (quantity.py): the amount a customer pays in the calculator's month, what it is per,
    and its sign. A price billed by the week or the year is a month of it, since every
    cost here is monthly; one billed by the calendar with nothing named is per month; one
    with neither is per sale. A business paid a commission has the share it keeps, or none.
    None when no price was typed: nothing is read from the words in its place."""
    from ..quantity import founder_numbers, not_known

    if not_known(context, "price"):
        return None
    numbers = founder_numbers(context)
    typed = numbers.price()
    if typed is None or typed.amount is None:
        return None
    amount = float(numbers.sale_amount(typed))
    lineage.read("price", amount, typed)
    return amount, typed.per or ("month" if typed.period else "sale"), typed.sign or "$"


def price(context: dict) -> tuple[float, str, str] | None:
    """The founder's price for one unit, its unit and currency sign; None when unstated."""
    return _price(context)


def _basics(context: dict):
    """Price, the unit-cost rows, margin per unit, the fixed-cost lines and their monthly
    total: the inputs every figure here, and every goal, is worked out from."""
    priced = _price(context)
    unit_rows, margin = _unit(context, priced)
    lines = founder_costs.fixed_lines(context)
    fixed = sum(line["amount"] for line in lines) if lines else None
    return priced, unit_rows, margin, lines, fixed


def sales_for_take_home(context: dict, yearly: float) -> dict | None:
    """The sales a year that leave the founder `yearly` to keep after the fixed costs and
    the cost of each sale; None when price, margin or fixed costs are not all stated."""
    priced, _, margin, _, fixed = _basics(context)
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
    priced, unit_rows, margin, lines, fixed = _basics(context)
    cur = priced[2] if priced else founder_costs.symbol(
        *(str(v) for v in base.intake_facts(context).values()), context=context)
    # Whole sales: the one that covers the costs is the next whole one. Stored as 62.09,
    # writers rounded it to 62 and 63 in one report (2026-12-01; 139 and 140 on 11-25).
    break_even = math.ceil(fixed / margin - 1e-9) if fixed and margin and margin > 0 else None
    capacity = revenue_plan.stated_capacity(context, priced[1]) if priced else None
    unpaid = "" if _pays_founder(context, lines) else UNPAID
    seat = bool(priced) and _per_seat_month(context, priced)
    vat_rows = _after_vat(context, priced, margin, fixed, unpaid)
    out = (unit_rows + _fixed(fixed, cur, unpaid, len(lines))
           + _break_even(break_even, priced, (capacity or {}).get("days_a_year"), seat, unpaid)
           + _capacity_rows(capacity, priced, break_even)
           + _channels(context, priced, margin, fixed, unpaid)
           + _planned_hire(context, priced, margin, fixed, cur)
           + vat_rows
           + _target(context, priced, capacity, fixed, cur, margin, unpaid)
           + _owner_pay(lines, margin, fixed, cur, context)
           + _startup(context, margin, cur)
           + _lifetime(context, priced, margin, cur))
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
def _pays_founder(context: dict, lines: list[dict]) -> bool:
    """Whether the fixed costs hold the founder's own pay: a line the reader marked as theirs
    and the founder's words agreed to (quantity.py)."""
    return any(line.get("own") for line in lines)


def _per_seat_month(context: dict, priced) -> bool:
    if priced[1] in ("month", "sale"):
        return False
    from ..quantity import founder_numbers

    typed = founder_numbers(context).price()
    # Billed by the calendar: one customer, each month.
    return typed is not None and bool(typed.per) and typed.period is not None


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


def _second_price(context: dict, priced):
    """The founder's second, lower price for the same thing through another channel
    (wholesale, trade), as typed: a price with a channel, per the unit sold, below the main
    one. None where there is none."""
    from ..quantity import _key, founder_numbers

    if not priced:
        return None
    return next((q for q in founder_numbers(context).prices()
                 if q.channel and q.amount is not None and 0 < q.amount < priced[0]
                 and _key(q.per or priced[1]) == _key(priced[1])), None)


def _channels(context: dict, priced, margin: float | None, fixed: float | None,
              unpaid: str = "") -> list[dict[str, Any]]:
    """A second, lower channel price (wholesale, trade) beside the retail one: its margin, and
    break-even if every sale went that way. Both from the typed figures: the second price
    the founder gave, and the cost of one sale at it (each share taken of that price).

    The candle beta report priced every sale at $34 retail while half the plan sold at
    $17 wholesale less a marketplace's cut, and said so only in prose (2026-11-20). The mix
    of sales between the two is not read: no typed figure holds it."""
    from ..quantity import founder_numbers

    second = _second_price(context, priced)
    if second is None or margin is None or priced[1] in ("month", "sale"):
        return []
    cost = founder_numbers(context).unit_cost(second)
    if cost is None:
        return []
    channel, unit, cur = str(second.channel).lower(), priced[1], priced[2]
    channel_margin = float(second.amount) - cost
    out = [_figure(f"{channel}_price", f"{channel.capitalize()} price", float(second.amount), f"{cur} per {unit}",
                   "stated", "founder", read=second),
           _figure(f"{channel}_margin", f"Margin on one {channel} sale", channel_margin,
                   f"{cur} per {unit}", f"{channel} price - cost of one sale at it",
                   uses=(f"{channel}_price", "unit_cost"))]
    if fixed and channel_margin > 0:
        out.append(_figure(f"break_even_month_all_{channel}",
                           f"Break-even a month if every sale is {channel}{unpaid}",
                           math.ceil(fixed / channel_margin - 1e-9), many(unit),
                           f"monthly fixed costs / margin on one {channel} sale, rounded up",
                           uses=("fixed_costs_month", f"{channel}_margin")))
    return out


def _planned_hire(context: dict, priced, margin: float | None, fixed: float | None,
                  cur: str) -> list[dict[str, Any]]:
    """A hire the founder plans, added to fixed costs: what break-even becomes after it. The
    typed cost the founder said they would take on by growing (read from the answer about
    growing, and kept out of today's fixed costs, quantity.FounderNumbers.fixed_cost_lines).

    The office-care beta report called its year-two target "attainable" though the
    founder's own planned technician moved break-even from 35 clients to 55 (2026-11-20)."""
    from ..quantity import founder_numbers

    hire = next((q for q in founder_numbers(context).of_kind("fixed_cost")
                 if q.field == "scalability" and q.amount), None)
    if hire is None or not fixed:
        return []
    wage = round(hire.month(), 2)
    out = [_figure("planned_hire_cost", "Planned hire a month", wage, f"{cur} per month",
                   "stated", "founder", read=hire),
           _figure("fixed_costs_month_after_hire", "Fixed costs a month after the planned hire",
                   fixed + wage, f"{cur} per month", "monthly fixed costs + planned hire",
                   uses=("fixed_costs_month", "planned_hire_cost"))]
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
    other = _second_price(context, priced)
    if other is not None and capacity and capacity["yearly"]:
        # "Mostly wholesale" at the retail price understated what the goal takes: the share
        # of capacity is given at the second price too (2026-12-01).
        channel, second = str(other.channel).lower(), float(other.amount)
        out.append(_figure(f"target_share_of_capacity_all_{channel}",
                           f"Share of capacity the target needs if every sale is {channel}",
                           target / second / capacity["yearly"], "fraction",
                           f"target / {channel} price / yearly capacity",
                           uses=("target_revenue", "capacity_year"), read=other))
    if not over and other is None:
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
    if seats:
        # One customer is several of what the price is per ("6 practitioners a clinic"): a
        # lifetime per seat is not one per customer (a review, 2026-12-11).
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
