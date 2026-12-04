"""What moves break-even: the founder's break-even worked out again with the price, the
cost of one sale or the fixed costs changed, from figures code already owns.

The old report had a sensitivity analysis; Treadle had dropped it (2026-11-20). Nothing
new is researched or assumed beyond the change named on each row: every row is the same
formula as the break-even in the report's numbers (fixed costs a month / margin on one
sale), on economics.figures' own values.
"""
from __future__ import annotations

import math

from typing import Any

#: The changes shown, as (what changes, by how much, the reader's words).
SCENARIOS = (
    ("price", -0.20, "Price 20% lower"),
    ("price", -0.10, "Price 10% lower"),
    ("price", 0.10, "Price 10% higher"),
    ("unit_cost", 0.20, "Cost of one sale 20% higher"),
    ("fixed", 0.20, "Fixed costs 20% higher"),
)


def _value(figures: list[dict], key: str) -> float | None:
    found = next((f.get("value") for f in figures if f.get("key") == key), None)
    return float(found) if isinstance(found, (int, float)) and not isinstance(found, bool) else None


def _whole(sales: float) -> int:
    return math.ceil(sales - 1e-9)


def rows(figures: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Break-even as stated and under each change; empty without a price, a cost of one
    sale, fixed costs and a positive margin to start from."""
    price, cost = _value(figures, "price"), _value(figures, "unit_cost")
    fixed = _value(figures, "fixed_costs_month")
    if not price or cost is None or not fixed or price <= cost:
        return []
    # Whole sales, as the report's break-even is: unrounded, the table said 62 beside a
    # headline 63 and rounded each row its own way (2026-12-01).
    base = _whole(fixed / (price - cost))
    out = [{"label": "As stated", "break_even": base, "change": None}]
    for what, by, label in SCENARIOS:
        p = price * (1 + by) if what == "price" else price
        c = cost * (1 + by) if what == "unit_cost" else cost
        f = fixed * (1 + by) if what == "fixed" else fixed
        even = _whole(f / (p - c)) if p > c else None
        out.append({"label": label, "break_even": even,
                    "change": None if even is None else even / base - 1})
    return out


def unit_of(figures: list[dict[str, Any]]) -> str:
    """What break-even counts: sales of the priced unit, or paying customers."""
    found = next((f for f in figures if f.get("key") == "break_even_month"), None)
    return str((found or {}).get("unit") or "sales")
