"""Trace every number a report shows its reader to where it could have come from.

    .venv/bin/python scripts/treadle_number_audit.py --label works-control-2026-11-11 --case local_cafe

Each number in the text the reader sees is matched, within rounding, to one origin:

    founder   a number in the founder's own answers
    arith     the founder's number over another period (a month as a year, a day as a
              year) or the founder's own costs added up
    data      a number the report's code or tools produced (sizing, revenue rows, prices
              read from pages, place counts, census and spending figures)
    read      a number on a page the research read, as the section recorded it
              (number_sources: the page each number was read from)
    label     part of a name in code's data, not a figure: "47" in "47 East Street",
              "39" in an age band "25-39"
    untraced  none of these: the writer's own, to be read by a person

An HTTP status a code-written line reports ("page answered 403") is not a figure and is
not counted.

Pools stay small on purpose: with sums, products and ratios of every pair allowed, random
numbers of the same size matched 65 to 99% of the time and the trace meant nothing. Run
--calibrate to see how often a wrong number would pass.

Spends nothing. A match says where a number could have come from, not that it is right;
untraced says only that nothing in the report explains it.
"""
from __future__ import annotations

import argparse
import bisect

import json
import re
import sys
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import treadle_gate1 as gate  # noqa: E402
from packs.market_research_next.analysis import number_guard  # noqa: E402

#: The guard's own reading of a number, so the audit and the guard cannot drift apart.
TOL = number_guard.TOLERANCE
SCALED_TOL = number_guard.ROUNDED_TOLERANCE  # "$4.1K" stands for 4,142.
_PERIODS = (12, 52, 365, 30, 7)
ORIGINS = ("founder", "arith", "data", "read", "label", "untraced")
#: Text fields in code's data that name things rather than measure them.
_LABEL_FIELDS = frozenset({"name", "address", "title", "source_title", "geography", "location"})
#: A number and its neighbours as a label writes them: "47 East", "25-39 age".
_IN_LABEL = re.compile(r"\S*\d\S*(?:\s+\S+)?")
_STATUS = re.compile(r"\b(?:answered|HTTP|status)\s+(\d{3})\b", re.I)


def numbers(text: str) -> Iterator[tuple[float, str, bool]]:
    """(value, as written, has a unit) for each number in a piece of text."""
    for match in number_guard.NUMBER.finditer(text):
        before = text[:match.start() + len(match.group(0)) - len(match.group(0).lstrip())]
        if re.search(r"[A-Za-z]$|\b(?:NAICS|SIC|series)\s*$", before):
            continue  # part of a code or a name: "B2B", "CXU...0101M", "NAICS 512240"
        value, _, unit = number_guard.parse(match)
        yield value, match.group(0).strip(), unit


def leaves(value: Any) -> Iterator[float]:
    """Every number inside a section's data or metrics."""
    if isinstance(value, bool):
        return
    if isinstance(value, (int, float)):
        yield float(value)
    elif isinstance(value, dict):
        for item in value.values():
            yield from leaves(item)
    elif isinstance(value, list):
        for item in value:
            yield from leaves(item)
    elif isinstance(value, str) and re.fullmatch(r"\s*[$£€]?\d[\d,]*(?:\.\d+)?\s*", value):
        yield float(re.sub(r"[^\d.]", "", value))


def _strings(value: Any) -> Iterator[str]:
    """Every string inside the brief, however it is nested."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def origins(report: dict) -> dict[str, set[float]]:
    result = report["result"]
    facts = ((result.get("prep") or {}).get("venture") or {}).get("customer_inputs") or {}
    answers = ((facts.get("intake") or {}).get("facts") or {}) if isinstance(facts, dict) else {}
    # The founder's own words, raw from the brief as well as the extracted intake, and a
    # percent also as its whole number: "70% Starter and 30% Pro" is written "a 70/30 mix".
    said = [text for text in answers.values() if isinstance(text, str)] + list(_strings(result.get("brief")))
    founder = {n for text in said for v, written, _ in numbers(text)
               for n in ((v, v * 100) if written.endswith("%") else (v,))}
    arith = {a * k for a in founder for k in _PERIODS} | {a / k for a in founder for k in _PERIODS}
    from packs.market_research_next.analysis import founder_costs
    lines = [line["amount"] for line in founder_costs.fixed_lines({"prep": result.get("prep") or {}})]
    arith |= {sum(lines), sum(lines) * 12} if lines else set()
    data = {v for key, section in result.items() if key not in ("brief", "prep")
            and isinstance(section, dict) for part in ("metrics", "data") for v in leaves(section.get(part))
            if abs(v) > 12 or v != int(v)}
    read = {v for section in result.values() if isinstance(section, dict)
            for source in section.get("number_sources") or []
            for v, _, _ in numbers(str(source.get("number")))}
    return {"founder": founder, "arith": arith - founder, "data": data, "read": read}


def labels(value: Any, field: str = "") -> Iterator[str]:
    """Each number in a naming field of code's data, with its neighbours: "47 East"."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield from labels(item, str(key))
    elif isinstance(value, list):
        for item in value:
            yield from labels(item, field)
    elif isinstance(value, str) and field in _LABEL_FIELDS:
        yield from (m.group(0) for m in _IN_LABEL.finditer(value) if re.search(r"\d", m.group(0)))


def _labelled(written: str, sentence: str, names: list[str]) -> bool:
    """Whether the number is part of a name the sentence repeats from code's data."""
    return any(written in name and name in sentence for name in names)


def _near(value: float, pool: list[float], tol: float) -> bool:
    """Whether a sorted pool holds a number within `tol` of value."""
    low, high = value / (1 + tol), value / (1 - tol) if tol < 1 else value * 2
    at = bisect.bisect_left(pool, min(low, high))
    return at < len(pool) and pool[at] <= max(low, high)


def _one_step(values: list[float]) -> list[float]:
    """One step on two numbers of the same sentence, the step the number guard allows:
    "5 of 40 cats (12.5%)", "a 20% cut of $25 ($5)", "$45 split four ways ($11.25)"."""
    return sorted({abs(n) for a in values for b in values if a != b and b
                   for n in (a * b, a / b, a - b, a + b, 100 * a / b)})


def _pools(report: dict) -> dict[str, list[float]]:
    """Each origin's numbers, sorted, by size alone: a shortfall of $2.25 is written "-$2.25"."""
    return {name: sorted({abs(v) for v in pool}) for name, pool in origins(report).items()}


def trace(report: dict) -> list[dict]:
    pools = _pools(report)
    names = sorted({name for section in report["result"].values() if isinstance(section, dict)
                    for part in ("metrics", "data") for name in labels(section.get(part))})
    found = []
    for key, section in report["result"].items():
        if key in ("brief", "prep") or not isinstance(section, dict):
            continue
        texts = [str(section.get("narrative") or "")]
        for field in ("findings", "assumptions", "uncertainties"):
            texts += [str(item) for item in section.get(field) or []]
        for text in texts:
            for sentence in gate._SENTENCE_END.split(text):
                if gate._QUOTED.match(sentence.strip()):
                    continue
                here = [v for v, _, _ in numbers(sentence)]
                for value, written, unit in numbers(sentence):
                    if not unit and (number_guard.YEAR.match(written) or value <= 12 and value == int(value)):
                        continue  # a year, a list number or a small count
                    if any(m.group(1) == written for m in _STATUS.finditer(sentence)):
                        continue  # an HTTP status a code-written line reports
                    tol = SCALED_TOL if re.search(r"[TBMK]\b|illion|thousand", written, re.I) else TOL
                    others = [v for v in here if v != value]
                    origin = next((name for name in pools if _near(abs(value), pools[name], tol)),
                                  "arith" if _near(abs(value), _one_step(others), tol)
                                  else "label" if _labelled(written, sentence, names) else "untraced")
                    found.append({"section": key, "number": written, "value": value, "others": others,
                                  "origin": origin, "sentence": sentence.strip()[:300]})
    return found


def calibrate(report: dict, marks: list[dict], seed: int = 1) -> dict[str, float]:
    """How often a wrong number of the same size would still trace, by origin."""
    import random

    rng = random.Random(seed)
    pools = _pools(report)
    fake = [(abs(m["value"]) * rng.uniform(0.6, 1.6), m["others"]) for m in marks]
    share = {name: sum(_near(v, pools[name], TOL) for v, _ in fake) / max(len(fake), 1)
             for name in pools}
    share["same sentence"] = sum(_near(v, _one_step(o), TOL) for v, o in fake) / max(len(fake), 1)
    return share


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--label", required=True)
    parser.add_argument("--case", required=True)
    parser.add_argument("--save", type=Path)
    parser.add_argument("--calibrate", action="store_true")
    args = parser.parse_args(argv)
    report = next(r for _, c, r in gate.load_runs([args.label]) if c == args.case)
    marks = trace(report)
    if args.calibrate:
        print("wrong numbers that would still trace:",
              {k: f"{v:.0%}" for k, v in calibrate(report, marks).items()})
    counts = {o: sum(m["origin"] == o for m in marks) for o in ORIGINS}
    print(f"{args.case}: {len(marks)} numbers  " + "  ".join(f"{o} {n}" for o, n in counts.items()))
    for mark in marks:
        if mark["origin"] == "untraced":
            print(f"  [{mark['section']}] {mark['number']}  |  {mark['sentence'][:200]}")
    if args.save:
        args.save.write_text(json.dumps({"counts": counts, "marks": marks}, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
