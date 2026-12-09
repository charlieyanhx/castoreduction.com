#!/usr/bin/env python
"""Score the frozen sizing set (packs/market_research_next/size_set.py): the market-size
writer's figures on made-up businesses, and what the sizing code then says of them.

    .venv/bin/python scripts/treadle_size_set.py            the kept answers, as the suite does
    .venv/bin/python scripts/treadle_size_set.py --live     ask the writer again (Gemini, 8 calls)
    .venv/bin/python scripts/treadle_size_set.py --record   ask again and keep the answers and the baseline
    .venv/bin/python scripts/treadle_size_set.py --update   keep the baseline the kept answers now give
    .venv/bin/python scripts/treadle_size_set.py --case refill-shop --live

Exit 1 when a check is worse than its baseline, a figure is not the one its baseline
holds, or a variant kept by hand does not hold; exit 2 when the writer could not be
reached, and then nothing is kept. The writer is Gemini only: nothing here spends the
report's credit.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
HOME = ROOT / "tests" / "treadle" / "sizing"


def _kept(name: str) -> dict:
    return json.loads((HOME / name).read_text(encoding="utf-8")) if (HOME / name).exists() else {}


def _keep(name: str, doc: dict) -> None:
    (HOME / name).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def _nth(passes: object, n: int) -> object:
    return passes[n] if isinstance(passes, list) and n < len(passes) else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--live", action="store_true", help="ask the writer again instead of using the kept answers")
    parser.add_argument("--record", action="store_true", help="ask again and keep the answers and the baseline")
    parser.add_argument("--update", action="store_true",
                        help="rewrite the baseline from the kept answers (after a change to a figure that is meant)")
    parser.add_argument("--case", action="append", help="only this case (may be given more than once)")
    args = parser.parse_args()

    from packs.market_research_next import quantity_reader, size_set

    cases = size_set.load(HOME / "cases.json")["cases"]
    if args.case:
        cases = [c for c in cases if c["id"] in args.case]
    baseline = _kept("baseline.json")
    live = args.live or args.record
    if live:
        try:
            from dotenv import load_dotenv
            load_dotenv(ROOT / ".env")           # the writer's key, as the other Treadle scripts load it
        except ImportError:
            pass
        results = size_set.score(cases, lambda case, n: size_set.gemini)
        print(f"{sum(map(len, results.values()))} calls to {quantity_reader.GEMINI_MODEL}")
        if any(not p["available"] for passes in results.values() for p in passes):
            print("The writer could not be reached for every pass (no Gemini key, a throttle or an outage). "
                  "Nothing scored, nothing kept.")
            return 2
    else:
        answers = _kept("answers.json").get("answers") or {}
        results = size_set.score(cases, lambda case, n: size_set.Recorded([_nth(answers.get(case), n)]))
    print(size_set.printed(results))
    now = size_set.table(results)
    worse, moved = size_set.worse(now, baseline), size_set.moved(now, baseline)
    unheld = []
    if not live and not args.case:
        # Other answers a writer could give about the same pages, kept by hand.
        for item in size_set.variants(cases, size_set.load(HOME / "variants.json")["variants"]):
            print(f"variant {item['case']:<16} " + ("holds" if not item["unmet"] else "DOES NOT HOLD " + "; ".join(item["unmet"])))
            unheld += item["unmet"]
    for line in worse:
        print("WORSE  ", line)
    for line in moved:
        print("MOVED  ", line)
    for line in size_set.better(now, baseline):
        print("better ", line)
    if args.record:
        kept = _kept("answers.json")
        _keep("answers.json", {
            "writer": quantity_reader.GEMINI_MODEL,
            "note": "The market-size writer's answers as they came: for each case, one for each pass. An answer "
                    "kept as its figures alone (the first kept set, 2026-12-09) has no words of the writer's, so "
                    "the write-up check is not scored on it.",
            "answers": {**(kept.get("answers") or {}),
                        **{case: [p["raw"] for p in passes] for case, passes in results.items()}}})
        _keep("baseline.json", {**baseline, **now})
        print(f"kept the answers of {sum(map(len, results.values()))} passes and the baseline in {HOME}")
        return 0
    if args.update:
        _keep("baseline.json", {**baseline, **now})
        print(f"kept the baseline in {HOME}")
        return 0
    return 1 if worse or moved or unheld else 0


if __name__ == "__main__":
    raise SystemExit(main())
