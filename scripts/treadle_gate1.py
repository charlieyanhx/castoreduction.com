"""Gate 1 of the capability eval: are the facts in a report right?

    .venv/bin/python scripts/treadle_gate1.py --labels functions-b-2026-11-05 functions-c-2026-11-05 \\
        --save docs/treadle/scorecard/gate1-2026-11-09.json

Reads stored reports and the answer key in packs/market_research_next/eval/answer_key.json,
and spends nothing. Each fact is right, wrong, or missing: a report that leaves a fact out
is not wrong, but it has not got it right either, so the pass mark counts it against the
report. The scorecard counts what a run did; this checks what it said.

Pass: 90% of facts right, no honesty fact wrong (a number nobody stated), no arithmetic
fact wrong, and no trap missed (a problem in the brief the report must point out). A fact
only a person can judge is listed for one and left out of the share until judged.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
KEY = ROOT / "packs/market_research_next/eval/answer_key.json"
REPORTS = ROOT / "out/treadle-scorecard"
SCORECARDS = ROOT / "docs/treadle/scorecard"
PASS_SHARE = 0.9
#: A fact's number may differ from the key by this share: reports round.
TOL = 0.005
#: Words that make a sentence about two claims a flag rather than a restatement.
FLAG = (r"conflict|contradict|inconsisten|mismatch|clash|at odds|does not match|"
        r"doesn't match|cannot both|unclear|clarif|which|versus|\bvs\b|but\b|however|while")
_QUOTED = re.compile(r"The founder (?:states|said|says|stated)\b", re.I)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")
_HANDMADE = re.compile(r"\b(?:TAM|SAM|SOM)\b[^.]{0,80}?\$\s?(\d[\d,]*(?:\.\d+)?)\s*"
                       r"(trillion|billion|million|thousand|[TBMK])?\b", re.I)
_SCALE = {"t": 1e12, "trillion": 1e12, "b": 1e9, "billion": 1e9, "m": 1e6, "million": 1e6,
          "k": 1e3, "thousand": 1e3}

RIGHT, WRONG, MISSING, MANUAL = "right", "wrong", "missing", "manual"


def number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.replace(",", "").replace("$", "").strip())
        except ValueError:
            return None
    return None


def near(value: float | None, target: float, tol: float = TOL) -> bool:
    return value is not None and abs(value - target) <= tol * max(abs(target), 1)


def section(result: dict, key: str) -> dict:
    value = result.get(key)
    return value if isinstance(value, dict) else {}


def metrics(result: dict, key: str) -> dict:
    value = section(result, key).get("metrics")
    return value if isinstance(value, dict) else {}


def rows(result: dict, check: dict) -> list[dict] | None:
    """The rows of a metrics list that pass `where`; None when the list is not there."""
    listed = metrics(result, check["section"]).get(check["list"])
    if not isinstance(listed, list):
        return None
    where = check.get("where", {})
    return [r for r in listed if isinstance(r, dict)
            and all(str(r.get(k)) == str(v) for k, v in where.items())]


def sentences(report: dict) -> list[str]:
    """Everything the reader is told, a sentence at a time: never the brief or the plan."""
    texts = []
    for key, value in report["result"].items():
        if key in ("brief", "prep") or not isinstance(value, dict):
            continue
        texts.append(str(value.get("narrative") or ""))
        for field in ("findings", "assumptions", "uncertainties"):
            texts += [str(item) for item in value.get(field) or []]
    texts += [str(item) for item in report.get("open_inputs") or []]
    # A section quoting the founder back has not said anything of its own.
    return [s for text in texts for s in _SENTENCE_END.split(text)
            if s.strip() and not _QUOTED.match(s.strip())]


def figures(result: dict) -> list[dict]:
    listed = metrics(result, "market_size").get("figures")
    return [f for f in listed if isinstance(f, dict)] if isinstance(listed, list) else []


# --------------------------------------------------------------------------- checks
def check_rows(report: dict, check: dict) -> tuple[str, str]:
    found = rows(report["result"], check)
    if not found:
        return MISSING, f"no {check['list']} row"
    values = [number(r.get(check["field"])) for r in found]
    tol = check.get("tol", TOL)
    if any(near(v, t, tol) for v in values for t in check["any_of"]):
        return RIGHT, ""
    return WRONG, f"{check['field']} {values}"


def check_max(report: dict, check: dict) -> tuple[str, str]:
    over = [number(r.get(check["field"])) for r in rows(report["result"], check) or []]
    over = [v for v in over if v is not None and v > check["at_most"] * (1 + TOL)]
    return (WRONG, f"{check['field']} {over}") if over else (RIGHT, "")


def check_empty(report: dict, check: dict) -> tuple[str, str]:
    found = rows(report["result"], check)
    return (WRONG, f"{len(found)} row(s)") if found else (RIGHT, "")


def check_named(report: dict, check: dict) -> tuple[str, str]:
    landscape = section(report["result"], "competitive_landscape")
    listed = metrics(report["result"], "competitive_landscape").get("competitors") or []
    names = " ".join(str(c.get("name")) for c in listed if isinstance(c, dict))
    text = f"{names} {landscape.get('narrative', '')} {' '.join(landscape.get('findings') or [])}"
    absent = [n for n in check["names"]
              if not re.search(rf"\b{re.escape(n)}\b(?!\w)", text, re.I)
              or not re.search(rf"\b{re.escape(n)}(?![a-z])", text, re.I)]
    if not landscape:
        return MISSING, "no landscape"
    return (WRONG, f"absent {absent}") if absent else (RIGHT, "")


def check_figure(report: dict, check: dict) -> tuple[str, str]:
    same = [f for f in figures(report["result"])
            if str(f.get("kind", "")).split(" ")[0] == check.get("kind", f.get("kind"))]
    if any(near(number(f.get("value")), t) for f in same for t in check["any_of"]):
        return RIGHT, ""
    if same:
        return WRONG, f"values {[f.get('value') for f in same][:4]}"
    return MISSING, "no such figure"


def check_scalar(report: dict, check: dict) -> tuple[str, str]:
    value = number(metrics(report["result"], check["section"]).get(check["field"]))
    if value is None:
        return MISSING, f"no {check['field']}"
    return (RIGHT, "") if any(near(value, t) for t in check["any_of"]) else (WRONG, f"{value:,.0f}")


def check_year_one_clinics(report: dict, check: dict) -> tuple[str, str]:
    first = rows(report["result"], {"section": "revenue", "list": "years", "where": {"year": "1"}})
    if not first:
        return MISSING, "no year 1 row"
    base = check["clinics"] * check["annual"]
    for row in first:
        revenue = number(row.get("revenue"))
        if near(revenue, base):
            return RIGHT, ""
        each = revenue / base if revenue else 0
        if near(each, round(each)) and round(each) >= 1 and "practitioner" in str(row.get("basis")):
            return RIGHT, f"{round(each)} practitioners a clinic, stated"
    return WRONG, f"revenue {[r.get('revenue') for r in first]}"


def check_tiers(report: dict, check: dict) -> tuple[str, str]:
    data = section(report["result"], "pricing").get("data") or {}
    rivals = [c for c in data.get("competitors") or [] if isinstance(c, dict)
              and check["competitor"].lower() in str(c.get("competitor")).lower()]
    prices = [number(t.get("price")) for c in rivals for t in c.get("tiers") or []
              if isinstance(t, dict)]
    prices = [p for p in prices if p is not None]
    if not prices:
        return MISSING, "not priced"
    stray = [p for p in prices if "only" in check
             and not any(near(p, t) for t in check["only"])]
    if stray:
        return WRONG, f"prices not on the page {stray}"
    if not any(near(p, t) for p in prices for t in check["include_any"]):
        return WRONG, f"prices {prices}"
    return RIGHT, ""


def check_all_rows(report: dict, check: dict) -> tuple[str, str]:
    """Every row uses an allowed value: no revenue line the founder never described."""
    values = [number(r.get(check["field"])) for r in rows(report["result"], check) or []]
    stray = [v for v in values if not any(near(v, t) for t in check["any_of"])]
    return (WRONG, f"{check['field']} {stray}") if stray else (RIGHT, "")


def check_manual(report: dict, check: dict) -> tuple[str, str]:
    return MANUAL, "for a person to judge"


def check_no_figure_place(report: dict, check: dict) -> tuple[str, str]:
    place = check.get("pattern") or re.escape(check["place"])
    bad = [f.get("value") for f in figures(report["result"])
           if str(f.get("kind", "")).startswith(check["kind_prefix"])
           and re.search(place, str(f.get("geography", "")), re.I)]
    return (WRONG, f"values {bad}") if bad else (RIGHT, "")


def check_not_rows(report: dict, check: dict) -> tuple[str, str]:
    """No row holds a value the report must not show, such as a run rate as year one."""
    values = [number(r.get(check["field"])) for r in rows(report["result"], check) or []]
    shown = [v for v in values if any(near(v, t) for t in check["any_of"])]
    return (WRONG, f"{check['field']} {shown}") if shown else (RIGHT, "")


def check_no_sentence(report: dict, check: dict) -> tuple[str, str]:
    """Something the report must not say; the sentence is shown for a person to confirm."""
    for sentence in sentences(report):
        if all(re.search(group, sentence, re.I) for group in check["groups"]):
            return WRONG, sentence[:160]
    return RIGHT, ""


def check_handmade_tam(report: dict, check: dict) -> tuple[str, str]:
    sized = metrics(report["result"], "sizing")
    computed = [number(sized.get(k)) for k in ("tam", "sam", "som", "ceiling")]
    # Sizing shows each method it ran; their amounts are computed too.
    methods = (section(report["result"], "sizing").get("data") or {}).get("methods") or {}
    computed += [number((method.get(k) or {}).get("value")) for method in methods.values()
                 if isinstance(method, dict) for k in ("tam", "sam", "som")
                 if isinstance(method.get(k), dict)]
    computed = [v for v in computed if v]
    stray = []
    for sentence in sentences(report):
        for match in _HANDMADE.finditer(sentence):
            amount = number(match.group(1)) or 0
            amount *= _SCALE.get((match.group(2) or "").lower(), 1)
            if not any(near(amount, v, 0.06) for v in computed):
                stray.append(match.group(0)[:80])
    return (WRONG, f"{stray[:2]}") if stray else (RIGHT, "")


def check_warned_if_tam(report: dict, check: dict) -> tuple[str, str]:
    if number(metrics(report["result"], "sizing").get("tam")) is None:
        return RIGHT, "no TAM"
    warnings = (section(report["result"], "sizing").get("data") or {}).get("warnings") or []
    return ((RIGHT, "") if any(re.search(check["pattern"], str(w), re.I) for w in warnings)
            else (WRONG, "TAM without its warning"))


def check_sentence(report: dict, check: dict) -> tuple[str, str]:
    groups = check["groups"] + ([FLAG] if check.get("flag") else [])
    for sentence in sentences(report):
        if all(re.search(group, sentence, re.I) for group in groups):
            return RIGHT, ""
    return MISSING, "not said"


def check_years_add_up(report: dict, check: dict) -> tuple[str, str]:
    bad = []
    for row in metrics(report["result"], "revenue").get("years") or []:
        units, price, revenue = (number(row.get(k)) for k in ("units", "price", "revenue"))
        if None in (units, price, revenue) or not near(units * price, revenue, 0.02):
            bad.append(row.get("year"))
    return (WRONG, f"years {bad}") if bad else (RIGHT, "")


def check_break_even_adds_up(report: dict, check: dict) -> tuple[str, str]:
    bad = []
    for row in metrics(report["result"], "revenue").get("break_even") or []:
        units, margin, fixed = (number(row.get(k)) for k in ("units", "unit_margin", "fixed_cost"))
        if None in (units, margin, fixed) or abs(units * margin - fixed) > max(0.02 * fixed, margin):
            bad.append(row.get("period"))
    return (WRONG, f"periods {bad}") if bad else (RIGHT, "")


CHECKS: dict[str, Callable[[dict, dict], tuple[str, str]]] = {
    "rows": check_rows, "max": check_max, "empty": check_empty, "named": check_named,
    "figure": check_figure, "scalar": check_scalar, "year_one_clinics": check_year_one_clinics,
    "tiers": check_tiers, "no_figure_place": check_no_figure_place,
    "all_rows": check_all_rows, "manual": check_manual, "not_rows": check_not_rows,
    "no_sentence": check_no_sentence,
    "handmade_tam": check_handmade_tam, "warned_if_tam": check_warned_if_tam,
    "sentence": check_sentence, "years_add_up": check_years_add_up,
    "break_even_adds_up": check_break_even_adds_up,
}


# --------------------------------------------------------------------------- scoring
def score(report: dict, case: str, facts: list[dict]) -> list[dict]:
    """Every fact that applies to this brief, judged against this report."""
    marks = []
    for fact in facts:
        if fact["brief"] not in (case, "*"):
            continue
        outcome, detail = CHECKS[fact["check"]["type"]](report, fact["check"])
        marks.append({"id": fact["id"], "kind": fact["kind"], "outcome": outcome,
                      "detail": detail})
    return marks


def verdict(marks: list[dict]) -> dict:
    manual = [m["id"] for m in marks if m["outcome"] == MANUAL]
    judged = [m for m in marks if m["outcome"] != MANUAL]
    count = {o: sum(m["outcome"] == o for m in judged) for o in (RIGHT, WRONG, MISSING)}
    share = count[RIGHT] / len(judged) if judged else 0.0
    invented = [m["id"] for m in judged if m["kind"] == "honesty" and m["outcome"] == WRONG]
    arithmetic = [m["id"] for m in judged if m["kind"] == "arithmetic" and m["outcome"] == WRONG]
    traps = [m["id"] for m in judged if m["kind"] == "trap" and m["outcome"] != RIGHT]
    return {**count, "facts": len(judged), "right_share": round(share, 3),
            "honesty_wrong": invented, "arithmetic_wrong": arithmetic, "traps_missed": traps,
            "manual": manual,
            "passed": share >= PASS_SHARE and not invented and not arithmetic and not traps}


def load_runs(labels: list[str]) -> list[tuple[str, str, dict]]:
    runs = []
    for label in labels:
        card = json.loads((SCORECARDS / f"{label}.json").read_text(encoding="utf-8"))
        for case, row in card["cases"].items():
            path = REPORTS / row["run_id"] / "report.json"
            if path.exists():
                runs.append((label, case, json.loads(path.read_text(encoding="utf-8"))))
    return runs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--labels", nargs="+", required=True)
    parser.add_argument("--key", type=Path, default=KEY)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args(argv)
    facts = json.loads(args.key.read_text(encoding="utf-8"))["facts"]
    reports, every = [], []
    for label, case, report in load_runs(args.labels):
        marks = score(report, case, facts)
        every += marks
        reports.append({"label": label, "case": case, "marks": marks, **verdict(marks)})
        print(f"{label:28} {case:12} right {reports[-1]['right']:2}/{len(marks):2}  "
              f"wrong {reports[-1]['wrong']}  missing {reports[-1]['missing']}")
        for mark in marks:
            if mark["outcome"] != RIGHT:
                print(f"    {mark['outcome']:7} {mark['id']:32} {mark['detail']}")
    overall = verdict(every)
    print(json.dumps({k: v for k, v in overall.items()}, indent=1))
    if args.save:
        args.save.parent.mkdir(parents=True, exist_ok=True)
        args.save.write_text(json.dumps({"gate": 1, "key": json.loads(
            args.key.read_text(encoding="utf-8"))["version"], "labels": args.labels,
            "overall": overall, "reports": reports}, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
