"""The strategy sections as they were stored before step 9, checked and shown as they were.

Step 9 (docs/treadle/STEP9_DESIGN_2026-12-11.md) replaced the model's ratings and picks with
measured drivers, and new data says so with "version": 2. A report stored before it still
reaches this code: every render shows its stored data (render.py), and a section re-run
checks the stored sections it rests on (contracts.validate_section_input). Data without the
version comes here, so a delivered report reads as it did when it was delivered, and is
never shown a measured driver it was not made with. Nothing new is written in these shapes.
"""
from __future__ import annotations

from typing import Any

from . import base
from .structure import FORCE_LABELS, SUBFACTORS

RATINGS = ("High", "Medium", "Low")

#: Said under the old tables: Porter gives no High, Medium or Low scale, and each force's
#: overall rating was the writer's separate call (audit, 2026-12-08).
FORCES_JUDGEMENT_NOTE = (
    "These ratings are this report's judgement from the research above, not measured "
    "values. Each force's overall rating is a separate judgement and is not worked "
    "out from the rows under it.")


def is_current(data: Any) -> bool:
    """Whether stored data is in the shape step 9 writes."""
    return isinstance(data, dict) and data.get("version") == 2


# --------------------------------------------------------------------------- five forces
def validate_forces(data: dict) -> None:
    if not isinstance(data, dict) or not isinstance(data.get("forces"), dict):
        raise ValueError("data needs a forces object")
    forces = data["forces"]
    if set(forces) != set(SUBFACTORS):
        raise ValueError("forces must be exactly " + ", ".join(SUBFACTORS))
    for name, expected in SUBFACTORS.items():
        block = forces[name]
        if not isinstance(block, dict) or block.get("rating") not in RATINGS:
            raise ValueError(f"{name} needs a High, Medium or Low rating")
        rows = block.get("subfactors")
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ValueError(f"{name} needs a list of sub-factors")
        names = [r.get("factor") for r in rows]
        missing = [f for f in expected if f not in names]
        extra = len([n for n in names if n not in expected]) + len(names) - len(set(names))
        if missing or extra:
            raise ValueError(f"{name} sub-factors do not match the {len(expected)} named "
                             f"factors (missing: {'; '.join(missing) or 'none'}; "
                             f"{extra} extra or repeated)")
        for row in rows:
            if row.get("rating") not in RATINGS:
                raise ValueError(f"{name}: {row['factor']} needs a High, Medium or Low rating")
            _text(row.get("justification"), f"{name}: {row['factor']} justification")
    governing = data.get("governing_forces")
    if (not isinstance(governing, list) or not 1 <= len(governing) <= 2
            or len(set(governing)) != len(governing)
            or any(g not in SUBFACTORS for g in governing)):
        raise ValueError("governing_forces must name one or two distinct forces")
    if data.get("profit_potential") not in RATINGS:
        raise ValueError("profit_potential must be High, Medium or Low")
    implications = data.get("implications")
    if not isinstance(implications, list) or not 2 <= len(implications) <= 3:
        raise ValueError("implications must hold two or three items")
    for item in implications:
        _text(item, "implication")


def render_forces(data: dict) -> str:
    parts = []
    for name, label in FORCE_LABELS.items():
        block = data["forces"][name]
        parts.append(f"<h4>{base.esc(label)}: {base.esc(block['rating'])}</h4>")
        parts.append(base.render_table(
            ("Sub-factor", "Pressure on profits", "Why"),
            ((r["factor"], r["rating"], r["justification"]) for r in block["subfactors"])))
    governing = ", ".join(FORCE_LABELS[g] for g in data["governing_forces"])
    parts.append(f"<p>Governing forces: {base.esc(governing)}. "
                 f"Profit potential: {base.esc(data['profit_potential'])}.</p>")
    parts.append(f"<p>{base.esc(FORCES_JUDGEMENT_NOTE)}</p>")
    parts.append("<h4>Implications</h4>" + base.render_list(data["implications"]))
    return "".join(parts)


def _text(value: Any, what: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{what} requires nonempty text")
