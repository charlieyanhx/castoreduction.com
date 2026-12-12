"""A frozen set of founder answers, scored by code: does the reading still give the figures?

The survey's reader is a model, and the code that accepts its reading and works the figures
out has many small rules. Either can change the figures a founder's own words give, and
nothing would say so: the suite's unit tests each hold one rule, and a model behind an
alias changes without a commit (gemini-alias-drift). So a set of founder answers is kept
with, for each, the figures a careful person reads from them by hand
(tests/treadle/quantities/answer_set.json), and this module scores a reading against them.

For every expected figure the verdict is one of, best first:

    right     the figure the run would use is the expected one
    asked     it is not, and the review page asks the founder about it
    missing   no figure is worked out and nothing is asked: lost, though not wrong
    wrong     another figure reaches the run with no question: the one that must not happen

Two readers are scored. The recorded one (readings.json, the reader's own answers kept as
they came) runs in the suite for nothing and catches a change in the code. The live one
(scripts/treadle_quantity_set.py --live) asks the reader again and catches a change in the
model or the prompt. Neither spends the report's credit: the reader is Gemini only.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable, Mapping

from . import quantity_reader
from .quantity import _key, correction_fields

FIGURES = ("price", "unit_cost", "fixed_costs", "capacity", "goal")
#: Best first. A verdict later in this list than its baseline is a regression.
VERDICTS = ("right", "asked", "missing", "wrong")
#: A figure is the expected one within this share (the founder's "about" is not exact, and
#: a share of the price worked out to a penny is not a different cost).
CLOSE = 0.02


def load(path: Path | str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _close(got: Any, want: float) -> bool:
    return isinstance(got, (int, float)) and not isinstance(got, bool) and abs(got - want) <= max(
        0.011, CLOSE * abs(want))


def _words(unit: str) -> set[str]:
    """A unit as the words in it: "guest night", "guest-night" and "night guest" are one."""
    return {_key(w) for w in re.findall(r"[a-z]+", str(unit).lower())}


def _same_money(printed: str, wanted: str) -> bool:
    """Whether a printed sign is the money the wanted one is: the same sign, or one that
    names a currency the wanted sign could be ("CA$" is one of the dollars "$" may be). The
    report prints a shared sign with its country by design (money.before); which dollar it
    is, is what the currency check is for."""
    from . import money

    if printed == wanted:
        return True
    could = money.could_be(printed.strip())
    return bool(could) and could <= money.could_be(wanted.strip())


def matches(figure: str, want: Any, got: Any) -> bool:
    """Whether the figure the run would use is the expected one."""
    if figure == "price":
        return (isinstance(got, tuple) and len(got) == 3 and _close(got[0], want["amount"])
                and _same_money(got[2], want["sign"]) and _words(got[1]) == _words(want["unit"]))
    if figure == "goal":
        if not isinstance(got, tuple) or len(got) != 2:
            return False
        if "count" in want:
            return got[1] == "customers" and _close(got[0], want["count"])
        return got[1] == want["basis"] and _close(got[0], want["yearly"])
    return _close(got, want)


def judged(figure: str, want: Any, got: Any, asked: bool) -> str:
    """The verdict on one figure. `want` None means no figure should be worked out."""
    if want is None:
        return "right" if got is None else "asked" if asked else "wrong"
    if matches(figure, want, got):
        return "right"
    return "asked" if asked else "missing" if got is None else "wrong"


def run(case: Mapping[str, Any], model: Callable[[str, str], dict | None]) -> list[dict]:
    """One case read and scored: the survey's own answers, then each step of what the
    founder typed on the review page. Each entry holds the reader's raw answer, the figures
    the run would use, what the review page asks, and the verdict on each expected figure."""
    answers, description = dict(case["answers"]), case["description"]
    corrections: list[str] = []
    answered: dict[str, str] = {}
    asked_first: list[str] | None = None
    out = []
    for step in [{"expected": case["expected"]}, *case.get("steps", [])]:
        corrections = corrections + list(step.get("corrections") or [])
        answered = {**answered, **(step.get("answered") or {})}
        raws: list[Any] = []

        def recording(system: str, user: str) -> dict | None:
            raws.append(model(system, user))
            return raws[-1]

        reading = quantity_reader.read(answers, description, corrections, model=recording, answered=answered)
        shown = quantity_reader.payload(answers, description, reading, corrections, asked_first, answered)
        # A question about a unit stands for the figures it covers.
        asked = [k for q in shown["questions"] for k in (q.get("covers") or [q["key"]])]
        if asked_first is None:
            asked_first = asked
        facts = {**answers, **correction_fields(corrections, answered)}
        figures = quantity_reader._figures(quantity_reader._context(facts, description, list(reading.quantities)))
        out.append({
            "raw": raws[0] if raws else None, "available": reading.available, "refused": list(reading.refused),
            "figures": {k: list(v) if isinstance(v, tuple) else v for k, v in figures.items()},
            "asked": asked,
            "verdicts": {k: judged(k, want, figures.get(k), k in asked) for k, want in step["expected"].items()}})
    return out


def context_of(case: Mapping[str, Any], raws: list[Any]) -> dict:
    """What the calculator is given for a case as the survey first read it, from the
    reader's kept answers: the context a diagnosis runs the figures in."""
    answers, description = dict(case["answers"]), case["description"]
    reading = quantity_reader.read(answers, description, [], model=Recorded(raws), answered={})
    return quantity_reader._context(answers, description, list(reading.quantities))


class Recorded:
    """The reader's kept answers for one case, given back one step at a time."""

    def __init__(self, raws: list[Any]) -> None:
        self._raws = list(raws)

    def __call__(self, system: str, user: str) -> dict | None:
        return self._raws.pop(0) if self._raws else None


def score(cases: list[Mapping[str, Any]], models: Callable[[str], Callable]) -> dict[str, list[dict]]:
    """Every case run; `models(case_id)` gives the reader for that case."""
    return {case["id"]: run(case, models(case["id"])) for case in cases}


def variants(cases: list[Mapping[str, Any]], items: list[Mapping[str, Any]]) -> list[dict]:
    """Other readings of the same founder words (variants.json), each scored on the survey's
    own answers. A reader does not give the same reading twice: one day it lists the
    founder's all-in total, another it does not. Each variant names the figure it is there
    to hold and the verdict that figure must get; no figure may be wrong or missing.
    Returns, for each, its verdicts and what it failed to hold."""
    by_id = {case["id"]: case for case in cases}
    out = []
    for item in items:
        step = run({**by_id[item["case"]], "steps": []}, Recorded([item["reading"]]))[0]
        unmet = [f"{figure}: {step['verdicts'].get(figure)} (should be {want})"
                 for figure, want in item["expect"].items() if step["verdicts"].get(figure) != want]
        unmet += [f"{figure}: {verdict}" for figure, verdict in step["verdicts"].items()
                  if verdict in ("wrong", "missing") and figure not in item["expect"]]
        out.append({"case": item["case"], "why": item["why"], "verdicts": step["verdicts"], "unmet": unmet})
    return out


def table(results: Mapping[str, list[dict]]) -> dict[str, list[dict[str, str]]]:
    """The verdicts alone, by case and step: what is kept as the baseline."""
    return {case: [dict(step["verdicts"]) for step in steps] for case, steps in results.items()}


def totals(verdicts: Mapping[str, list[dict[str, str]]]) -> dict[str, int]:
    count = dict.fromkeys(VERDICTS, 0)
    for steps in verdicts.values():
        for step in steps:
            for verdict in step.values():
                count[verdict] += 1
    return count


def worse(now: Mapping[str, list[dict[str, str]]], baseline: Mapping[str, list[dict[str, str]]]) -> list[str]:
    """Every figure whose verdict is worse than its baseline, or is "wrong" at all: a
    figure that reaches the run wrong and unasked is never an accepted state."""
    out = []
    for case, steps in now.items():
        for i, step in enumerate(steps):
            before = (baseline.get(case) or [])[i] if i < len(baseline.get(case) or []) else {}
            for figure, verdict in step.items():
                was = before.get(figure)
                if verdict == "wrong" or (was in VERDICTS and VERDICTS.index(verdict) > VERDICTS.index(was)):
                    out.append(f"{case} step {i} {figure}: {verdict}" + (f" (was {was})" if was else ""))
    return out


def better(now: Mapping[str, list[dict[str, str]]], baseline: Mapping[str, list[dict[str, str]]]) -> list[str]:
    """Every figure whose verdict is better than its baseline: the baseline is then out of date."""
    out = []
    for case, steps in now.items():
        for i, step in enumerate(steps):
            before = (baseline.get(case) or [])[i] if i < len(baseline.get(case) or []) else {}
            out += [f"{case} step {i} {figure}: {verdict} (was {before[figure]})" for figure, verdict in step.items()
                    if before.get(figure) in VERDICTS and VERDICTS.index(verdict) < VERDICTS.index(before[figure])]
    return out


def printed(results: Mapping[str, list[dict]]) -> str:
    """The scorecard as text: one line a step, each figure with its verdict and value."""
    lines = []
    for case, steps in results.items():
        for i, step in enumerate(steps):
            cells = []
            for figure, verdict in step["verdicts"].items():
                value = step["figures"].get(figure)
                shown = "-" if value is None else (f"{value[0]:g} {value[1]}" if isinstance(value, list) else f"{value:g}")
                cells.append(f"{figure} {verdict.upper() if verdict != 'right' else verdict} ({shown})")
            asked = f"   asks: {', '.join(step['asked'])}" if step["asked"] else ""
            lines.append(f"{case if i == 0 else '  + step ' + str(i):<18} " + " | ".join(cells) + asked)
    count = totals(table(results))
    lines.append("")
    lines.append("  ".join(f"{k} {v}" for k, v in count.items()))
    return "\n".join(lines)
