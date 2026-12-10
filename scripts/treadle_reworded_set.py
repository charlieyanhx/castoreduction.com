#!/usr/bin/env python3
"""The same business said another way must give the same figures
(packs/market_research_next/reworded.py). Free and offline: no model is asked.

    .venv/bin/python scripts/treadle_reworded_set.py            every rewording of the line set's businesses
    .venv/bin/python scripts/treadle_reworded_set.py --update   keep the questions-only changes as the baseline

Exit 1 when a rewording changes a figure or leaves one with no question, or when one
changes which questions are asked in a way the baseline does not hold.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
HOME = ROOT / "tests" / "treadle" / "lines"


def main() -> int:
    from packs.market_research_next import line_set, reworded

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--update", action="store_true", help="rewrite the baseline of questions-only changes")
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    cases = line_set.load(HOME / "cases.json")["cases"]
    answers = line_set.load(HOME / "answers.json")["answers"]
    result = reworded.run(cases, answers)
    print(reworded.printed(result))
    serious = [h for h in result["holes"] if h["kind"] in reworded.SERIOUS]
    kept = json.loads((HOME / "reworded.json").read_text(encoding="utf-8")) if (HOME / "reworded.json").exists() else {}
    new = reworded.beyond(result, kept.get("questions") or {})
    for line in new:
        print("NEW    ", line)
    if args.update and not serious:
        doc = {"note": "Rewordings that change only which questions the review page asks. A rewording that "
                       "changes a figure, or leaves one with no question, is never kept here: it fails.",
               "made": result["made"], "questions": reworded.table(result)}
        (HOME / "reworded.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print("kept")
        return 0
    return 1 if serious or new else 0


if __name__ == "__main__":
    sys.exit(main())
