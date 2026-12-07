#!/usr/bin/env python
"""Where a report's figures came from: the code that made each, the figures it was worked
out from, and how the founder's words under it were read (analysis/lineage.py).

    .venv/bin/python scripts/treadle_figures.py 1a2b3c4d                   every figure of a stored report
    .venv/bin/python scripts/treadle_figures.py 1a2b3c4d break_even_month  one figure, down to the words
    .venv/bin/python scripts/treadle_figures.py --case pie-stall           a case of the frozen answer set
    .venv/bin/python scripts/treadle_figures.py 1a2b3c4d --json

A stored report is worked out again from its own record, with the code as it is now. A run
made since 2026-12-06 also kept the figures it was written from in its own folder
(treadle/run_files.py): where today's code gives another value, that is said first, and it
is the first thing to look at. An older report kept only its prose. Nothing is asked of a
model and nothing is spent.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
SET = ROOT / "tests" / "treadle" / "quantities"


def _stored(prefix: str) -> tuple[str, dict]:
    import jobs

    conn = sqlite3.connect(jobs._db_path())
    found = [row[0] for row in conn.execute("SELECT id FROM jobs WHERE id LIKE ? ORDER BY created_at DESC",
                                            (prefix + "%",))]
    conn.close()
    if len(found) != 1:
        raise SystemExit(f"{len(found)} stored reports start with {prefix!r}" + (": " + ", ".join(found[:5]) if found else ""))
    stored = (jobs.get(found[0]) or {}).get("result")
    # The sections as the run left them, which is what the calculator was given.
    result = ((stored or {}).get("_treadle") or {}).get("result") if isinstance(stored, dict) else None
    if not isinstance(result, dict):
        raise SystemExit(f"{found[0]} has no stored Treadle report")
    return found[0], result


def _case(name: str) -> dict:
    from packs.market_research_next import quantity_set

    cases = {c["id"]: c for c in quantity_set.load(SET / "answer_set.json")["cases"]}
    if name not in cases:
        raise SystemExit(f"no case {name!r}; the set has: " + ", ".join(cases))
    return quantity_set.context_of(cases[name], quantity_set.load(SET / "readings.json")["readings"][name])


#: The answers the calculator's readers look in.
READ_FROM = ("business_model", "pricing", "unit_economics", "fixed_costs", "monthly_cost_estimate",
             "service_capacity", "success_target")


def _written_from(job_id: str) -> dict[str, float] | None:
    """The figures the run was written from, by key, when its folder kept them."""
    from treadle.persistence import transcript

    kept = transcript.transcript_dir() / job_id / "figures.jsonl"
    if not kept.is_file():
        return None
    last = json.loads(kept.read_text(encoding="utf-8").splitlines()[-1])
    return {row["key"]: row["value"] for row in last.get("figures") or []}


def _plan(context: dict) -> str:
    """The yearly revenue rows, each with the function that decided it and what it read."""
    from packs.market_research_next.analysis import revenue_plan

    planned = revenue_plan.explain(context)
    out = ["Revenue plan" + ("" if planned["years"] else f": no rows. {planned['reason'] or ''}")]
    for row in planned["years"]:
        by = row["made_by"] or {}
        out.append(f"  year {row['year']}: {row['units']:,} {row['unit']}s x {row['price']:g} = {row['revenue']:,.0f}"
                   f"    [{row['basis']}]\n    made by {by.get('function')}  {by.get('file')}:{by.get('line')}")
    for read in (planned["years"][0]["read"] if planned["years"] else planned["read"]):
        at = read.get("read_by") or {}
        how = f"pattern {read['pattern']}" if read["how"] == "wording" else f"the typed {read.get('kind') or 'figure'}"
        out.append(f"    read \"{read['text']}\"" + (f" in {read['field']}" if read.get("field") else "")
                   + f", by {how}" + (f"; {read['note']}" if read.get("note") else "")
                   + f"  ({at.get('function')} {at.get('file')}:{at.get('line')})")
    return "\n".join(out)


def _answers(context: dict) -> str:
    from packs.market_research_next.analysis import base

    facts = base.intake_facts(context)
    return "\n".join(f"  {name}: {str(facts[name])[:300]}" for name in READ_FROM if facts.get(name))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("job", nargs="?", help="a stored report's id, or the start of it")
    parser.add_argument("figure", nargs="?", help="one figure's key: its tree down to the founder's words")
    parser.add_argument("--case", help="a case of the frozen answer set instead of a stored report")
    parser.add_argument("--json", action="store_true", help="the tree as data")
    args = parser.parse_args()
    if bool(args.job) == bool(args.case):
        parser.error("give a stored report's id or --case, one of the two")

    from packs.market_research_next.analysis import economics

    if args.case:
        context, was = _case(args.case), None
    else:
        job_id, context = _stored(args.job)
        was = _written_from(job_id)
        print(f"{job_id}" + ("" if was is not None else "  (the run kept no figures: worked out with today's code)")
              + "\n")
    tree = economics.explain(context)
    if not tree:
        print("The calculator made no figure from this report's answers. What it was given to read:\n"
              + _answers(context))
        return 0
    if not args.figure and not args.json:
        print(_plan(context) + "\n")
    if args.figure and args.figure not in {row["key"] for row in tree}:
        raise SystemExit(f"no figure {args.figure!r}; this run made: " + ", ".join(row["key"] for row in tree))
    if args.json:
        print(json.dumps([row for row in tree if not args.figure or row["key"] == args.figure],
                         indent=2, ensure_ascii=False, default=str))
    else:
        print(economics.explained(context, args.figure))
    now = {row["key"]: row["value"] for row in tree}
    was = was or {}
    moved = [f"  {key}: the report was written from {was[key]:g}, the code now gives "
             + (f"{now[key]:g}" if key in now else "no such figure")
             for key in was if key not in now or abs(now[key] - was[key]) > 1e-6]
    moved += [f"  {key}: not in the report, the code now gives {now[key]:g}" for key in now if was and key not in was]
    if moved:
        print("\nDiffers from what the report was written from:\n" + "\n".join(moved))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
