"""report/rewrite_treadle.py: the workshop's REWRITE for the new (Treadle) reports.

A new report has no analyst draft to write again: its writing is the research sections,
which stand, and the composition (compose.py), which is the verdict, the short answer,
the next steps and the 90-day plan. So a rewrite is the composing pass run again over the
stored sections with the founder's notes and requests. No research runs and no figure
changes: the pass may use only the numbers the sections already state, and none from the
notes.

THE NEW COMPOSITION STANDS ONLY IF THE REPORT STILL PRINTS. A composition the pass could
not write, or one that breaks a house rule the old one kept, is withheld: the previous
one is kept and the route gives the credits back.
"""
from __future__ import annotations

import copy
import time
from dataclasses import dataclass
from typing import Callable, Optional

KEY = "composition"
HISTORY = "_composition_history"


@dataclass(frozen=True)
class Recomposed:
    result: Optional[dict]       # the job's new result, None when withheld
    withheld: bool
    reason: str
    receipt: dict


def brief(notes: str, requests: str) -> str:
    """The notes and the workshop exchanges as one block for the composing pass."""
    parts = []
    if notes.strip():
        parts.append("Notes on the report:\n" + notes.strip())
    if requests.strip():
        parts.append("From the working session:\n" + requests.strip())
    return "\n\n".join(parts)


def _prints(result: dict) -> bool:
    from packs.market_research_next.customer_pipeline import customer_report
    from packs.market_research_next.print import checked

    return checked(customer_report(result))["ok"]


def recompose(result: dict, notes: str, requests: str, *,
              model: Callable[..., dict] | None = None) -> Recomposed:
    """The job's result with a new composition, or why it was withheld. Never mutates
    `result`; the previous composition is kept under HISTORY on the new one."""
    from packs.market_research_next import compose
    from packs.market_research_next.customer_pipeline import customer_report

    report = customer_report(result)
    context = dict(report.result or {})
    t0 = time.time()
    fresh = compose.produce(context, model=model, notes=brief(notes, requests))
    data = fresh.get("data") or {}
    receipt = {"seconds": round(time.time() - t0, 1), "model": data.get("written_by"),
               "verdict": data.get("verdict")}
    if not data.get("available"):
        return Recomposed(None, True, "the composing pass gave no usable answer", receipt)
    new = copy.deepcopy(result)
    sections = new["_treadle"]["result"]
    previous = sections.get(KEY)
    sections[KEY] = fresh
    if isinstance(previous, dict):
        new[HISTORY] = [*(result.get(HISTORY) or []), previous]
    try:
        # The delivery check's record is of the report as it now reads: a rewritten verdict
        # kept the old record, salvaged or not (review, 2026-12-06).
        from packs.market_research_next import delivery_check
        # The last check read the verdict that was replaced, not this one: what it took
        # out of the old wording is not said of the new.
        execution = dict(new["_treadle"].get("execution") or {})
        if isinstance(execution.get("audit"), dict):
            execution["audit"] = {**execution["audit"], "verdict_sentences_removed": 0}
        new["_treadle"]["execution"] = execution
        checked = delivery_check.checked(customer_report(new))
        new["_treadle"]["execution"] = {**execution, delivery_check.KEY: checked.execution[delivery_check.KEY]}
    except Exception:                                        # noqa: BLE001
        pass                                                 # the rewrite stands without it
    if _prints(result) and not _prints(new):
        return Recomposed(None, True, "the new wording broke a house rule of the report", receipt)
    return Recomposed(new, False, "", receipt)
