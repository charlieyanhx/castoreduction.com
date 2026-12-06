#!/usr/bin/env python
"""Score the frozen founder-answer set (packs/market_research_next/quantity_set.py).

    .venv/bin/python scripts/treadle_quantity_set.py            the kept readings, as the suite does
    .venv/bin/python scripts/treadle_quantity_set.py --live     ask the reader again (Gemini, about 22 calls)
    .venv/bin/python scripts/treadle_quantity_set.py --record   ask again and keep the answers and the baseline
    .venv/bin/python scripts/treadle_quantity_set.py --update   keep the baseline the kept readings now give
    .venv/bin/python scripts/treadle_quantity_set.py --case pie-stall --live

Exit 1 when a figure is worse than its baseline or reaches the run wrong and unasked; exit
2 when the reader could not be reached. The reader is Gemini only: nothing here spends the
report's credit.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
HOME = ROOT / "tests" / "treadle" / "quantities"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--live", action="store_true", help="ask the reader again instead of using the kept readings")
    parser.add_argument("--record", action="store_true", help="ask again and keep the answers and the baseline")
    parser.add_argument("--update", action="store_true",
                        help="rewrite the baseline from the kept readings (after a change that made a figure better)")
    parser.add_argument("--case", action="append", help="only this case (may be given more than once)")
    args = parser.parse_args()

    from packs.market_research_next import quantity_reader, quantity_set

    cases = quantity_set.load(HOME / "answer_set.json")["cases"]
    if args.case:
        cases = [c for c in cases if c["id"] in args.case]
    baseline = quantity_set.load(HOME / "baseline.json") if (HOME / "baseline.json").exists() else {}
    live = args.live or args.record
    if live:
        try:
            from dotenv import load_dotenv
            load_dotenv(ROOT / ".env")           # the reader's key, as the other Treadle scripts load it
        except ImportError:
            pass
        results = quantity_set.score(cases, lambda _: quantity_reader.gemini_model)
        if any(not step["available"] for steps in results.values() for step in steps):
            print("The reader could not be reached (no Gemini key, a throttle or an outage). Nothing scored.")
            return 2
    else:
        kept = quantity_set.load(HOME / "readings.json")["readings"]
        results = quantity_set.score(cases, lambda case: quantity_set.Recorded(kept.get(case, [])))
    print(quantity_set.printed(results))
    now = quantity_set.table(results)
    unheld = []
    if not live and not args.case:
        # Other readings of the same words, kept by hand: what a reader gave on another day.
        for item in quantity_set.variants(cases, quantity_set.load(HOME / "variants.json")["variants"]):
            print(f"variant {item['case']:<16} " + ("holds" if not item["unmet"] else "DOES NOT HOLD " + "; ".join(item["unmet"])))
            unheld += item["unmet"]
    for line in quantity_set.worse(now, baseline):
        print("WORSE  ", line)
    for line in quantity_set.better(now, baseline):
        print("better ", line)
    if args.record:
        readings = quantity_set.load(HOME / "readings.json") if (HOME / "readings.json").exists() else {"readings": {}}
        readings.update({"reader": quantity_reader.GEMINI_MODEL, "note": "The reader's answers as they came, one for each step of each case."})
        readings["readings"].update({case: [step["raw"] for step in steps] for case, steps in results.items()})
        (HOME / "readings.json").write_text(json.dumps(readings, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        (HOME / "baseline.json").write_text(json.dumps({**baseline, **now}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"kept {sum(len(s) for s in results.values())} readings and the baseline in {HOME}")
        return 1 if any(v == "wrong" for steps in now.values() for step in steps for v in step.values()) else 0
    if args.update:
        if any(v == "wrong" for steps in now.values() for step in steps for v in step.values()):
            print("not kept: a figure reaches the run wrong and unasked, which is never a baseline")
            return 1
        (HOME / "baseline.json").write_text(json.dumps({**baseline, **now}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"kept the baseline in {HOME}")
        return 0
    return 1 if quantity_set.worse(now, baseline) or unheld else 0


if __name__ == "__main__":
    raise SystemExit(main())
