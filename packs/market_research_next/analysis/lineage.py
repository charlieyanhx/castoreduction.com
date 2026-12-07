"""Where a figure came from: the code that made it, the figures it was worked out from, and
the reading of the founder's words at the bottom of it.

A wrong break-even in a report used to be traced by hand: read the figure, guess which of
economics.py's fifty-five constructors made it, guess which of a dozen wording patterns
read the price under it. The calculator knows all three as it runs and kept none
(docs/treadle/RUN_RECORD_PLAN.md, step 2).

So the calculator notes them, and only when asked. Outside `tracing()` every call here
returns at once, and nothing is ever added to a figure itself: figures go to writers and to
the printed page, and the name of a pattern is not for either.

    with lineage.tracing() as trace:
        figures = economics.figures(context)["figures"]
    tree = trace.tree(figures)
"""
from __future__ import annotations

import contextlib
import os
import re
import sys
from contextvars import ContextVar
from typing import Any, Iterator

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
_TRACE: ContextVar["Trace | None"] = ContextVar("treadle_lineage", default=None)
_PACK = __name__.rsplit(".", 2)[0]


def _where(depth: int) -> dict[str, Any]:
    """The function `depth` calls above the caller of this one, as file and line."""
    frame = sys._getframe(depth + 1)                       # pylint: disable=protected-access
    path = frame.f_code.co_filename
    return {"function": frame.f_code.co_name, "line": frame.f_lineno, "module": frame.f_globals.get("__name__", ""),
            "file": os.path.relpath(path, _ROOT) if path.startswith(_ROOT) else path}


def pattern_name(pattern: re.Pattern, module: str = "") -> str:
    """The name a compiled pattern goes by in the pack: "economics._AVERAGE". Two modules
    that compile the same expression share one object, so the reader's own module is
    looked in first."""
    names = sorted((n for n in list(sys.modules) if n.startswith(_PACK)), key=lambda n: n != module)
    for name in names:
        for key, value in list(vars(sys.modules[name]).items()):
            if value is pattern:
                return f"{name.rsplit('.', 1)[-1]}.{key}"
    return "an unnamed pattern"


def _reading(source: Any, module: str) -> dict[str, Any] | None:
    """One reading of the founder's words: a match of a wording pattern, or a figure the
    survey's reader transcribed and quantity.py checked against the answer it quotes."""
    if source is None:
        return None
    if isinstance(source, re.Match):
        return {"how": "wording", "pattern": pattern_name(source.re, module), "text": source.group(0).strip()}
    if hasattr(source, "said") and hasattr(source, "kind"):
        return {"how": "typed", "kind": source.kind, "field": source.field, "text": source.said,
                "amount": source.amount, **({"period": source.period} if source.period else {}),
                **({"per": source.per} if source.per else {})}
    return None


class Trace:
    """What one run of the calculator noted."""

    def __init__(self) -> None:
        self.made: list[dict[str, Any]] = []
        self.readings: list[dict[str, Any]] = []

    def record_for(self, figure: dict) -> dict[str, Any] | None:
        return next((m for m in reversed(self.made) if m["figure"] is figure), None)

    def read_as(self, what: str) -> list[dict[str, Any]]:
        return [{k: v for k, v in r.items() if k != "what"} for r in self.readings if r["what"] == what]

    def tree(self, figures: list[dict]) -> list[dict[str, Any]]:
        """Each figure with the code that made it, the keys of the figures it used, and the
        readings under it. Only figures that reached `figures` are listed: one made and
        then replaced (a price per item, restated per client) is not in the report."""
        out = []
        for figure in figures:
            made = self.record_for(figure) or {}
            reads = [r for kind in made.get("read_as", ()) for r in self.read_as(kind)]
            out.append({**figure, "made_by": made.get("made_by"), "uses": list(made.get("uses", ())),
                        "read": reads + list(made.get("read", ()))})
        return out


@contextlib.contextmanager
def tracing() -> Iterator[Trace]:
    trace = Trace()
    token = _TRACE.set(trace)
    try:
        yield trace
    finally:
        _TRACE.reset(token)


def active() -> bool:
    return _TRACE.get() is not None


def made(figure: dict, uses: tuple = (), read: Any = None, *, helpers: tuple[str, ...] = ()) -> None:
    """Note a figure the caller's caller has just made. `read` names how the founder's
    words under it were read: the kind a reader notes them under ("price"), a match of a
    pattern, a typed figure, or several of these. `helpers` are functions that only shape
    the figure: the one that decided it is the first above them."""
    trace = _TRACE.get()
    if trace is None:
        return
    depth, by = 2, _where(2)
    while by["function"] in helpers:
        depth += 1
        by = _where(depth)
    sources = read if isinstance(read, (tuple, list)) else (read,)
    trace.made.append({"figure": figure, "made_by": {k: by[k] for k in ("function", "file", "line")},
                       "uses": tuple(uses), "read_as": tuple(s for s in sources if isinstance(s, str)),
                       "read": [r for s in sources if not isinstance(s, str)
                                and (r := _reading(s, by["module"]))]})


def read(what: str, value: Any, source: Any = None, *, field: str = "", pattern: re.Pattern | None = None,
         text: str = "", note: str = "", how: str = "code") -> None:
    """Note a reading of the founder's words, from the reader that made it: `what` it was
    read as, the value taken, and the pattern match or typed figure it was taken from.
    Several sources are the parts of one value: each is noted with how many there were."""
    trace = _TRACE.get()
    if trace is None:
        return
    by = _where(1)
    sources = source if isinstance(source, (tuple, list)) else (source,)
    found = [r for s in sources if (r := _reading(s, by["module"]))]
    if pattern is not None:
        found.append({"how": "wording", "pattern": pattern_name(pattern, by["module"]), "text": text})
    found = found or [{"how": how, "text": text}]
    for one in found:
        entry = {"what": what, "value": value, **one, **({"field": field} if field and "field" not in one else {}),
                 **({"note": note} if note else {}), **({"parts": len(found)} if len(found) > 1 else {}),
                 "read_by": {k: by[k] for k in ("function", "file", "line")}}
        if entry not in trace.readings:           # a reader is called many times in one run
            trace.readings.append(entry)
