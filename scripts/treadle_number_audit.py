"""Trace every number a report shows its reader to where it could have come from.

    .venv/bin/python scripts/treadle_number_audit.py --label works-control-2026-11-11 --case local_cafe

Each number in the text the reader sees is matched, within rounding, to one origin:

    founder   a number in the founder's own answers
    arith     the founder's number over another period (a month as a year, a day as a
              year) or the founder's own costs added up
    data      a number the report's code or tools produced (sizing, revenue rows, prices
              read from pages, place counts, census and spending figures)
    untraced  none of these: the writer's own, to be read by a person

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

_NUMBER = re.compile(
    r"(?P<cur>[$£€])?\s?(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s?"
    r"(?P<scale>trillion|billion|million|thousand|[TBMK](?![a-z]))?\s?(?P<pct>%|percent)?", re.I)
_SCALE = {"t": 1e12, "trillion": 1e12, "b": 1e9, "billion": 1e9, "m": 1e6, "million": 1e6,
          "k": 1e3, "thousand": 1e3}
_PERIODS = (12, 52, 365, 30, 7)
#: Numbers that name, count or date rather than measure: a year, "Year 2", "3 bays".
_YEAR = re.compile(r"^(?:19|20)\d\d$")
TOL = 0.012
SCALED_TOL = 0.03  # "$4.1K" stands for 4,142.
ORIGINS = ("founder", "arith", "data", "untraced")


def numbers(text: str) -> Iterator[tuple[float, str, bool]]:
    """(value, as written, has a unit) for each number in a piece of text."""
    for match in _NUMBER.finditer(text):
        raw = match.group("num")
        value = float(raw.replace(",", ""))
        scale = (match.group("scale") or "").lower()
        if scale:
            value *= _SCALE[scale]
        if match.group("pct"):
            value /= 100
        unit = bool(match.group("cur") or scale or match.group("pct"))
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


def origins(report: dict) -> dict[str, set[float]]:
    result = report["result"]
    facts = ((result.get("prep") or {}).get("venture") or {}).get("customer_inputs") or {}
    answers = ((facts.get("intake") or {}).get("facts") or {}) if isinstance(facts, dict) else {}
    founder = {v for text in answers.values() if isinstance(text, str)
               for v, _, _ in numbers(text)}
    arith = {a * k for a in founder for k in _PERIODS} | {a / k for a in founder for k in _PERIODS}
    from packs.market_research_next.analysis import founder_costs
    lines = [line["amount"] for line in founder_costs.fixed_lines({"prep": result.get("prep") or {}})]
    arith |= {sum(lines), sum(lines) * 12} if lines else set()
    data = {v for key, section in result.items() if key not in ("brief", "prep")
            and isinstance(section, dict) for part in ("metrics", "data") for v in leaves(section.get(part))
            if abs(v) > 12 or v != int(v)}
    return {"founder": founder, "arith": arith - founder, "data": data}


def _near(value: float, pool: list[float], tol: float) -> bool:
    """Whether a sorted pool holds a number within `tol` of value."""
    low, high = value / (1 + tol), value / (1 - tol) if tol < 1 else value * 2
    at = bisect.bisect_left(pool, min(low, high))
    return at < len(pool) and pool[at] <= max(low, high)


def trace(report: dict) -> list[dict]:
    pools = {name: sorted(pool) for name, pool in origins(report).items()}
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
                for value, written, unit in numbers(sentence):
                    if not unit and (_YEAR.match(written) or value <= 12 and value == int(value)):
                        continue  # a year, a list number or a small count
                    tol = SCALED_TOL if re.search(r"[TBMK]\b|illion|thousand", written, re.I) else TOL
                    origin = next((name for name in ORIGINS[:-1]
                                   if _near(value, pools[name], tol)), "untraced")
                    found.append({"section": key, "number": written, "value": value,
                                  "origin": origin, "sentence": sentence.strip()[:300]})
    return found


def calibrate(report: dict, marks: list[dict], seed: int = 1) -> dict[str, float]:
    """How often a wrong number of the same size would still trace, by origin."""
    import random

    rng = random.Random(seed)
    pools = {name: sorted(pool) for name, pool in origins(report).items()}
    fake = [m["value"] * rng.uniform(0.6, 1.6) for m in marks]
    return {name: sum(_near(v, pools[name], TOL) for v in fake) / max(len(fake), 1)
            for name in ORIGINS[:-1]}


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
