#!/usr/bin/env python
"""Score the frozen rival sets (packs/market_research_next/rival_set.py): the landscape's
writer on made-up businesses, and the judge of map places on made-up places.

    .venv/bin/python scripts/treadle_rival_set.py            the kept answers, as the suite does
    .venv/bin/python scripts/treadle_rival_set.py --live     ask again (Gemini: 8 to 16 writer calls, 8 judge calls)
    .venv/bin/python scripts/treadle_rival_set.py --record   ask again and keep the answers and the baseline
    .venv/bin/python scripts/treadle_rival_set.py --update   keep the baseline the kept answers now give
    .venv/bin/python scripts/treadle_rival_set.py --part judge --record     only the judge of map places
    .venv/bin/python scripts/treadle_rival_set.py --case refill-shop --live

Exit 1 when a rival's label, the quotes found or a place's answer is worse than its
baseline, or a variant kept by hand does not hold; exit 2 when the model could not be
reached, and then nothing is kept. The model is Gemini only: nothing here spends the
report's credit.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
HOME = ROOT / "tests" / "treadle" / "rivals"
PARTS = ("writer", "judge")


def _kept(name: str) -> dict:
    return json.loads((HOME / name).read_text(encoding="utf-8")) if (HOME / name).exists() else {}


def _keep(name: str, doc: dict) -> None:
    (HOME / name).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def _nth(passes: object, n: int) -> object:
    return passes[n] if isinstance(passes, list) and n < len(passes) else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--live", action="store_true", help="ask the models again instead of using the kept answers")
    parser.add_argument("--record", action="store_true", help="ask again and keep the answers and the baseline")
    parser.add_argument("--update", action="store_true",
                        help="rewrite the baseline from the kept answers (after a change that made a result better)")
    parser.add_argument("--part", choices=PARTS, help="only the landscape's writer, or only the judge of map places")
    parser.add_argument("--case", action="append", help="only this case or trade (may be given more than once)")
    args = parser.parse_args()

    from packs.market_research_next import quantity_reader, rival_set

    parts = (args.part,) if args.part else PARTS
    cases = rival_set.load(HOME / "cases.json")["cases"] if "writer" in parts else []
    trades = rival_set.load(HOME / "places.json")["trades"] if "judge" in parts else []
    if args.case:
        cases = [c for c in cases if c["id"] in args.case]
        trades = [t for t in trades if t["id"] in args.case]
    baseline = _kept("baseline.json")
    held, held_places = baseline.get("rivals") or {}, baseline.get("places") or {}
    live = args.live or args.record
    if live:
        try:
            from dotenv import load_dotenv
            load_dotenv(ROOT / ".env")           # the model's key, as the other Treadle scripts load it
        except ImportError:
            pass
        results = rival_set.score(cases, lambda case, n: rival_set.gemini)
        places = rival_set.judged(trades, lambda trade, n: rival_set.gemini)
        asked = sum(p["calls"] for passes in [*results.values(), *places.values()] for p in passes)
        print(f"{asked} calls to {quantity_reader.GEMINI_MODEL}")
        if any(not p["available"] for passes in [*results.values(), *places.values()] for p in passes):
            print("The model could not be reached for every pass (no Gemini key, a throttle or an outage). "
                  "Nothing scored, nothing kept.")
            return 2
    else:
        answers = _kept("answers.json").get("answers") or {}
        judgements = _kept("judgements.json").get("answers") or {}
        results = rival_set.score(cases, lambda case, n: rival_set.Recorded(_nth(answers.get(case), n)))
        places = rival_set.judged(trades, lambda trade, n: rival_set.Recorded([_nth(judgements.get(trade), n)]))
    if cases:
        print(rival_set.printed(results))
    if trades:
        print(("\n" if cases else "") + rival_set.printed_places(trades, places))
    now, now_places = rival_set.table(results), rival_set.place_table(places)
    worse = rival_set.worse(now, held) + rival_set.places_worse(now_places, held_places)
    unheld = []
    if not live and not args.case and "writer" in parts:
        # Other answers a writer could give about the same pages, kept by hand.
        for item in rival_set.variants(cases, rival_set.load(HOME / "variants.json")["variants"]):
            print(f"variant {item['case']:<16} " + ("holds" if not item["unmet"] else "DOES NOT HOLD " + "; ".join(item["unmet"])))
            unheld += item["unmet"]
    for line in worse:
        print("WORSE  ", line)
    for line in rival_set.better(now, held) + rival_set.places_better(now_places, held_places):
        print("better ", line)
    merged = {"rivals": {**held, **now}, "places": {**held_places, **now_places}}
    if args.record:
        if cases:
            kept = _kept("answers.json")
            _keep("answers.json", {
                "writer": quantity_reader.GEMINI_MODEL,
                "note": "The landscape writer's answers as they came: for each case a list of passes, and for "
                        "each pass the first answer and, when it was asked once more, the second.",
                "answers": {**(kept.get("answers") or {}),
                            **{case: [p["raws"] for p in passes] for case, passes in results.items()}}})
        if trades:
            kept = _kept("judgements.json")
            _keep("judgements.json", {
                "judge": quantity_reader.GEMINI_MODEL,
                "note": "The judge's answers as they came: for each trade, one for each pass.",
                "answers": {**(kept.get("answers") or {}),
                            **{trade: [p["raw"] for p in passes] for trade, passes in places.items()}}})
        _keep("baseline.json", merged)
        print(f"kept the answers of {sum(map(len, results.values()))} writer passes and "
              f"{sum(map(len, places.values()))} judge passes, and the baseline, in {HOME}")
        return 0
    if args.update:
        _keep("baseline.json", merged)
        print(f"kept the baseline in {HOME}")
        return 0
    return 1 if worse or unheld else 0


if __name__ == "__main__":
    raise SystemExit(main())
