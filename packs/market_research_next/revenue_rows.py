"""The revenue section's rows: checked by arithmetic, and code's figures put in place.

A writer's yearly revenue and break-even rows are kept only when they multiply out;
code's own figures (the founder's revenue plan, the economics break-even) replace the
writer's where code has them; and where the founder's numbers disagree the reader is told.
Moved out of research.py on 2026-11-17, unchanged, so that module keeps to one section pass.
"""
from __future__ import annotations

import math
from typing import Any

#: Revenue rows may differ from units x price by this share: writers round.
_TOLERANCE = 0.02
NO_YEARLY_REVENUE = "No yearly revenue figures could be worked out from what is known so far."


def money(value: Any) -> float | None:
    """A figure the writer gave, as a number: "1,000" and "$39" are numbers here."""
    if isinstance(value, str):
        value = value.strip().lstrip("$").replace(",", "")
        try:
            value = float(value)
        except ValueError:
            return None
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) \
        and math.isfinite(value) else None


def _year_problem(row: Any) -> str | None:
    row = row if isinstance(row, dict) else {}
    units, price, revenue = (money(row.get(k)) for k in ("units", "price", "revenue"))
    if units is None or price is None or revenue is None:
        return f"year {row.get('year')}: units, price and revenue must all be numbers"
    if abs(units * price - revenue) > _TOLERANCE * max(abs(revenue), 1):
        return f"year {row.get('year')}: {units:g} x {price:g} is not {revenue:g}"
    return None


def _break_even_problem(row: Any) -> str | None:
    row = row if isinstance(row, dict) else {}
    units, margin, fixed = (money(row.get(k)) for k in ("units", "unit_margin", "fixed_cost"))
    if units is None or margin is None or fixed is None:
        return "break-even: units, unit_margin and fixed_cost must all be numbers"
    # A break-even rounds up to a whole unit, so one unit's margin of slack is honest.
    if abs(units * margin - fixed) > max(_TOLERANCE * abs(fixed), abs(margin)):
        return f"break-even: {units:g} x {margin:g} does not cover {fixed:g}"
    return None


def _fixed_items_problem(row: Any, price: float | None) -> str | None:
    from .analysis.founder_costs import PER_UNIT_COST

    row = row if isinstance(row, dict) else {}
    listed = row.get("fixed_items") if isinstance(row.get("fixed_items"), list) else []
    items = [item for item in listed if isinstance(item, dict)]
    fixed, margin = money(row.get("fixed_cost")), money(row.get("unit_margin"))
    if not items or fixed is None:
        return None
    total = sum(money(item.get("amount")) or 0 for item in items)
    if abs(total - fixed) > _TOLERANCE * max(abs(fixed), 1):
        return f"break-even: fixed_items add up to {total:g}, not the fixed_cost of {fixed:g}"
    if price is None or margin is None or margin >= price:
        return None  # No unit cost was taken off, so nothing is counted twice.
    twice = [str(item.get("name")) for item in items if PER_UNIT_COST.search(str(item.get("name")))]
    return (f"break-even: {', '.join(twice)} already sits in the unit cost, so take it out of "
            "fixed_cost and work the break-even again" if twice else None)


def _top_price(years: list) -> float | None:
    prices = [money(row.get("price")) for row in years if isinstance(row, dict)]
    return max((p for p in prices if p is not None), default=None)


def arithmetic_problem(metrics: Any) -> str | None:
    """The first revenue row that does not hold up; None when they all do."""
    metrics = metrics if isinstance(metrics, dict) else {}
    years, breaks = metrics.get("years") or [], metrics.get("break_even") or []
    checks = [(_year_problem, years), (_break_even_problem, breaks)]
    found = next((problem for check, rows in checks for row in rows if (problem := check(row))), None)
    price = _top_price(years)
    return found or next((problem for row in breaks
                          if (problem := _fixed_items_problem(row, price))), None)


def _one_row_a_year(rows: list[dict]) -> list[dict]:
    """The first row for each year; a writer's other scenarios are not more years."""
    return list({str(row.get("year")): row for row in reversed(rows)}.values())[::-1]


def code_break_even(section: dict, figures: list[dict]) -> dict:
    """Break-even rows from code's economics in place of the writer's, when code has them."""
    by_key = {f["key"]: f for f in figures}
    needed = ("fixed_costs_month", "unit_margin", "break_even_month")
    if not all(key in by_key for key in needed):
        return section
    fixed, margin = by_key["fixed_costs_month"]["value"], by_key["unit_margin"]["value"]
    unit = by_key["break_even_month"]["unit"]
    rows = [{"units": by_key["break_even_month"]["value"], "unit": unit, "period": "month",
             "fixed_cost": fixed, "unit_margin": margin}]
    if "break_even_year" in by_key:
        rows.append({"units": by_key["break_even_year"]["value"], "unit": unit, "period": "year",
                     "fixed_cost": fixed * 12, "unit_margin": margin})
    metrics = section.get("metrics") if isinstance(section.get("metrics"), dict) else {}
    return {**section, "metrics": {**metrics, "break_even": rows}}


def told(section: dict, told: list[str]) -> dict:
    """Where the founder's numbers disagree, told to the reader whatever the writer wrote."""
    added = [t for t in told if t not in section["uncertainties"]]
    return {**section, "uncertainties": [*section["uncertainties"], *added]}


def planned_revenue(section: dict, planned: dict) -> dict:
    """Code's rows in place of the writer's, and the reason when there are none."""
    metrics = section.get("metrics") if isinstance(section.get("metrics"), dict) else {}
    told = [planned["reason"]] if not planned["years"] else []
    return {**section, "metrics": {**metrics, "years": planned["years"]},
            "uncertainties": [*section["uncertainties"], *told]}


def sound_revenue(metrics: Any) -> dict:
    """Only the revenue rows that multiply out: code checks these, the model does not."""
    metrics = metrics if isinstance(metrics, dict) else {}
    years, breaks = metrics.get("years"), metrics.get("break_even")
    price = _top_price(years if isinstance(years, list) else [])
    return {**metrics,
            "years": _one_row_a_year([r for r in years or [] if not _year_problem(r)])
            if isinstance(years, list) else [],
            "break_even": [r for r in breaks or []
                           if not _break_even_problem(r) and not _fixed_items_problem(r, price)]
            if isinstance(breaks, list) else []}


def vat_problem(metrics: Any, context: dict) -> str | None:
    """A yearly price with VAT added when the founder's prices are before VAT."""
    from .analysis import vat

    years = (metrics or {}).get("years") if isinstance(metrics, dict) else None
    for row in years or []:
        price = money(row.get("price")) if isinstance(row, dict) else None
        if price and vat.inflated(price, context):
            return (f"revenue: the founder's prices are before VAT, so use the price before VAT "
                    f"({price / (1 + vat.VAT_RATE):,.2f}, not {price:,.2f}) in metrics.years and "
                    "the narrative")
    return None


def _before_vat(years: list, context: dict | None) -> list:
    """Yearly rows with VAT taken back out of a price that has it added; the writer was
    asked once already."""
    from .analysis import vat

    if not context:
        return years
    out = []
    for row in years:
        price = money(row.get("price"))
        if price and vat.inflated(price, context):
            scale = 1 / (1 + vat.VAT_RATE)
            row = {**row, "price": round(price * scale, 2),
                   "revenue": round((money(row.get("revenue")) or 0) * scale, 2),
                   "basis": f"{row.get('basis') or ''} (price before VAT)".strip()}
        out.append(row)
    return out


def _with_survival(section: dict, context: dict | None) -> dict:
    """The published record of how many new businesses stay open, kept with a forecast: the
    rows assume the business is open in each year (survival.py). Recorded on the run, so
    a report shows what was held when it was made."""
    from . import coverage, survival

    held = survival.beside_forecast(coverage.country(context)) if context and section["metrics"].get("years") else None
    return {**section, "metrics": {**section["metrics"], "survival": held}} if held else section


def finish(section: dict, *, founder_checks: list[str], economics: list[dict],
           planned: dict | None, costs_unknown: bool = False,
           context: dict | None = None) -> tuple[dict, bool]:
    """The revenue section with only sound rows, the founder's disagreements told, and
    code's break-even and plan in place; and whether it is left with no yearly revenue.

    With the founder's costs not worked out, no break-even stands: the writer's would rest
    on whichever cost happened to be named (2026-11-18)."""
    metrics = sound_revenue(section.get("metrics"))
    metrics = {**metrics, "years": _before_vat(metrics["years"], context)}
    section = {**section, "metrics": {**metrics, "break_even": []} if costs_unknown else metrics}
    section = code_break_even(told(section, founder_checks), economics)
    if economics:  # kept for the report's Key figures, once each
        section = {**section, "metrics": {**section["metrics"], "economics": economics}}
    if planned:
        return _with_survival(planned_revenue(section, planned), context), False
    if section["metrics"]["years"]:
        return _with_survival(section, context), False
    return {**section, "uncertainties": [*section["uncertainties"], NO_YEARLY_REVENUE]}, True
