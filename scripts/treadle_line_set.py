#!/usr/bin/env python
"""Score the line set (packs/market_research_next/line_set.py): made-up businesses placed
along the lines every business sits on, and what the survey's readers and the code make of
each. The result is given line by line, and each failure with its layer.

    .venv/bin/python scripts/treadle_line_set.py            the kept answers, as the suite does
    .venv/bin/python scripts/treadle_line_set.py --live     ask the two readers again (Gemini, two calls a business)
    .venv/bin/python scripts/treadle_line_set.py --record   ask again and keep the answers and the baseline
    .venv/bin/python scripts/treadle_line_set.py --record --case heel-bar   ask about one again, keep it with the rest
    .venv/bin/python scripts/treadle_line_set.py --update   keep the baseline the kept answers now give
    .venv/bin/python scripts/treadle_line_set.py --tools    also ask the map for each named place, and make
                                                            each count of people or firms nearby (not kept)
    .venv/bin/python scripts/treadle_line_set.py --case beach-kayaks --json

Exit 1 when a check is worse than its baseline; exit 2 when a reader could not be reached,
and then nothing is kept; exit 2 also for options that do not go together. The readers
are Gemini only: nothing here spends the report's credit. What the map answers is printed
and never kept in a tracked file; with --tools the calls are entered in a run folder (the
transcript folder, which git ignores), and its tally by tool is printed (run_faults).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
HOME = ROOT / "tests" / "treadle" / "lines"
#: Seconds between two calls to the free model: its limit is by the minute.
PAUSE = 1.0


def _kept(name: str) -> dict:
    return json.loads((HOME / name).read_text(encoding="utf-8")) if (HOME / name).exists() else {}


def _keep(name: str, doc: dict) -> None:
    (HOME / name).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def _env() -> None:
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")           # the readers' key and the map's, as the other Treadle scripts load them
    except ImportError:
        pass


def _asked(cases: list[dict]) -> dict[str, dict]:
    from packs.market_research_next import line_set, quantity_reader, reach_reader

    def slowly(model):
        def ask(system: str, user: str):
            time.sleep(PAUSE)
            return model(system, user)
        return ask

    out = {}
    for case in cases:
        out[case["id"]] = line_set.read(case, slowly(reach_reader.gemini_model), slowly(quantity_reader.gemini_model))
        print(f"  read {case['id']}", flush=True, file=sys.stderr)
    return out


def _on_the_map(cases: list[dict], answers: dict[str, dict]) -> dict[str, dict]:
    """Each named place of each case, asked of the map as the survey asks it: the name the
    record holds, in the country and the wider area the record holds."""
    from packs.market_research_next import line_set
    from packs.market_research_next.analysis import service_area

    out: dict[str, dict] = {}
    for case in cases:
        wanted = next((e["want"] for e in case["expect"] if e["check"] == "place"), None)
        if wanted is None:
            continue
        found = line_set.seen(case, answers.get(case["id"]) or {})["reach"]
        # The town may be the name itself ("Ludlow") or what the name is in ("the indoor
        # market", in Stroud): either way the map is asked for what the record holds.
        town = wanted["name"].split()[0].lower()
        way, name = next(((w, n) for w in found.places() for n in w.names
                          if town in n.lower() or town in (w.within or "").lower()), (None, None))
        if way is None:
            out[case["id"]] = {"place": None, "unnamed": True, "said": {"place": "the record names no such place"}}
            print(f"  map {case['id']}: the record names no such place", flush=True, file=sys.stderr)
            continue
        asked = f"asked for {name!r}" + (f" within {way.within!r}" if way.within else "") + f" in {found.country or 'no country'}"
        try:
            spot = service_area.find(name, within=way.within or None, country=found.country,
                                     area=way.moves != "customer" or way.where == "region")
        except Exception as exc:              # the map not answering is a result, not the end of the set
            out[case["id"]] = {"place": None, "said": {"place": f"the map could not be asked: {type(exc).__name__}: {exc}"}}
            continue
        out[case["id"]] = {"place": [round(spot["lat"], 2), round(spot["lng"], 2)] if spot else None,
                           "said": {"place": asked + ("" if spot else ", and the map's answer was refused or empty")}}
        print(f"  map {case['id']}: {asked} -> {out[case['id']]['place']}", flush=True, file=sys.stderr)
    return out


def _counted(cases: list[dict], answers: dict[str, dict], lives: dict[str, dict]) -> None:
    """The count of people or firms in each business's reach, made as a run makes it (the
    map, then the census of its country), for the cases that expect one."""
    from packs.market_research_next import line_set, reach
    from packs.market_research_next.analysis import trade_area

    for case in cases:
        if not any(e["check"] == "area" for e in case["expect"]):
            continue
        state = line_set.seen(case, answers.get(case["id"]) or {})
        live = lives.setdefault(case["id"], {})
        said = live.setdefault("said", {})
        if reach.unmeasured(state["reach"]):
            live["area"], said["area"] = "asked", "the survey asks how far before a report starts"
        else:
            try:
                made = trade_area.count(state["context"])
            except Exception as exc:
                made = {"figures": [], "notes": []}
                said["area"] = f"the count raised {type(exc).__name__}: {str(exc)[:160]}"
            first = next((f for f in made["figures"] if f.get("kind") == "customer_count"), None)
            if first:
                live["area"] = "counted"
                said["area"] = f"{first.get('value'):,.0f} {first.get('unit')} {first.get('geography') or ''}".strip()
            elif made["notes"]:
                live["area"], said["area"] = "said", str(made["notes"][0])[:240]
            else:
                live["area"] = None
                said.setdefault("area", "no count was made and nothing says why")
        print(f"  area {case['id']}: {live['area']} ({said.get('area')})", flush=True, file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--live", action="store_true", help="ask the readers again instead of using the kept answers")
    parser.add_argument("--record", action="store_true", help="ask again and keep the answers and the baseline")
    parser.add_argument("--update", action="store_true",
                        help="rewrite the baseline from the kept answers (after a change that is meant)")
    parser.add_argument("--tools", action="store_true", help="also ask the map for each named place")
    parser.add_argument("--case", action="append", help="only this case (may be given more than once)")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    args = parser.parse_args()

    from packs.market_research_next import line_set
    from treadle import run_faults, run_files

    cases = line_set.load(HOME / "cases.json")["cases"]
    unsound = line_set.problems(cases)
    if unsound:
        print("The set is not whole:\n  " + "\n  ".join(unsound))
        return 1
    live = args.live or args.record
    if args.update and (live or args.case):
        parser.error("--update keeps the baseline of the kept answers, whole: not with --live, --record or --case")
    if args.case:
        unknown = sorted(set(args.case) - {c["id"] for c in cases})
        if unknown:
            parser.error("no such case: " + ", ".join(unknown))
        cases = [c for c in cases if c["id"] in args.case]
    baseline = _kept("baseline.json")
    told = sys.stderr if args.json else sys.stdout      # with --json, stdout is the document alone
    if live or args.tools:
        _env()
    answers = _kept("answers.json").get("answers") or {}
    if live:
        asked = _asked(cases)
        if any(a.get("reach") is None or a.get("quantity") is None for a in asked.values()):
            print("A reader could not be reached for every business (no Gemini key, a throttle or an outage). "
                  "Nothing scored, nothing kept.")
            return 2
        # With --case, only those businesses are asked again; the rest keep their answers,
        # and the whole set is scored.
        answers = {**answers, **asked} if args.case else asked
        if args.case and args.record:
            cases = line_set.load(HOME / "cases.json")["cases"]
    lives, folder = None, None
    if args.tools:
        run = time.strftime("line-set-%Y%m%d-%H%M%S")
        run_files.begin(run)
        try:
            lives = _on_the_map(cases, answers)
            _counted(cases, answers, lives)
            folder = run_files.current()
        finally:
            run_files.end()
    results = line_set.score(cases, answers, lives)
    if args.json:
        print(json.dumps({"totals": line_set.totals(results), "by_layer": line_set.by_layer(results),
                          "by_line": line_set.by_line(cases, results), "results": results},
                         indent=1, ensure_ascii=False, default=str))
    else:
        print(line_set.printed(cases, results))
        if folder is not None:
            print("\nTHE MAP'S CALLS\n" + "\n".join(run_faults.said(run_faults.summary(folder))))
    now = line_set.table(results)
    worse = line_set.worse(now, baseline.get("verdicts") or {}) if baseline else []
    for line in worse:
        print("WORSE  ", line, file=told)
    for line in (line_set.better(now, baseline.get("verdicts") or {}) if baseline else []):
        print("better ", line, file=told)
    if args.record or args.update:
        if args.record:
            _keep("answers.json", {"note": "The two survey readers' raw answers on the made-up businesses of cases.json, "
                                           "kept so the suite scores them offline.", "answers": answers})
        # The baseline is of the readings alone: what the map answered is not kept, so it
        # is not part of what the suite holds the set to.
        offline = line_set.score(cases, answers)
        _keep("baseline.json", {"totals": line_set.totals(offline), "by_layer": line_set.by_layer(offline),
                                "verdicts": line_set.table(offline)})
        print("kept", file=told)
        return 0
    return 1 if worse else 0


if __name__ == "__main__":
    raise SystemExit(main())
