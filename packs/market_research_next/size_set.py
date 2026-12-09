"""A frozen set for the size of the market: do the writer's figures still give the same
sizing, and are the trade's own takings still told from a customer's?

The market-size writer is a model: it files each figure it read under a kind. The sizing
code then reads the figures, counts the customers, divides them among the sellers on the
map and sets the founder's goal against all of it. A change in either moves a figure in
the report and nothing would say so. So a set of made-up businesses is kept
(tests/treadle/sizing/cases.json), each with pages that hold a known figure for what one
seller in the trade takes in a year and for how many sellers there are, and this module
scores what the writer files and what the sizing then says.

Two things are held for each pass of each case. The checks, each one of, best first:

    right     the expected figure is there
    missing   no figure is
    wrong     another figure is in its place: a customer's takings for the trade's

    takings filed, sellers filed    what the writer filed under the trade's own kinds
    takings shown, sellers shown    what the sizing shows as the published view of the trade
    write-up                        the writer's own words state no share to win and no
                                    TAM, SAM or SOM (scored only where the words were kept)

And the figures the sizing works out (FIGURES): the market or the upper limit, the
customers, the sellers, the customers for each seller, the even share, and the founder's
goal and capacity set against them. A figure is not better or worse than its baseline: it
is the same or it has moved, and a move is either a fault or a change to keep
(scripts/treadle_size_set.py --update).

Two writers are scored. The kept answers (answers.json, the writer's figures as they came)
run in the suite for nothing and catch a change in the code. The live ones
(scripts/treadle_size_set.py --live) ask the writer again and catch a change in the model
or the prompt. Neither spends the report's credit: the writer is Gemini only.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Callable, Mapping

from . import research
from .analysis import share, sizing
from .rival_set import PASSES, Model, Recorded, context, gemini, load, material, request

__all__ = ["PASSES", "Recorded", "gemini", "load", "run", "score", "variants", "table", "worse",
           "better", "moved", "totals", "printed"]

#: Best first. A check later in this list than its baseline is a regression.
VERDICTS = ("right", "missing", "wrong")
CHECKS = ("takings filed", "sellers filed", "takings shown", "sellers shown", "write-up")
FIGURES = ("anchor", "market", "upper_limit", "customers", "sellers", "customers_per_seller",
           "even_share", "goal_units", "goal_revenue", "goal_of_customers", "goal_per_customer",
           "goal_of_market", "goal_of_limit", "goal_against_even", "capacity", "capacity_revenue",
           "goal_uses_of_capacity", "trade_takings", "trade_sellers", "goal_against_takings")
#: The sizing judges nothing by the day it runs; a fixed day keeps it so for the set.
AS_OF = datetime(2026, 12, 9, tzinfo=timezone.utc)
#: Two numbers are one figure within this share: a sum of floats is not a move.
CLOSE = 1e-6

_SPEC = {
    "scope": "How large the market is for what the venture sells, where it sells it.",
    "questions": ["How many customers of the kind the venture sells to are there where it sells?",
                  "What does one of them spend a year on this?",
                  "What does one business in this trade take in a year, and how many are there?"],
    "assumptions_to_test": [],
}
_SHARE = re.compile(r"\b(?:captur|win|winn|obtain|achiev)\w*[^.]{0,40}\d+(?:\.\d+)?\s?%"
                    r"|\d+(?:\.\d+)?\s?%[^.]{0,30}\b(?:market share|share of the market|penetration)", re.I)


def _is(value: Any, want: float) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value - want) < 1


def _filed(figures: list[dict], kind: str, want: float) -> str:
    """What the writer filed under one of the trade's own kinds."""
    values = [f.get("value") for f in figures if str(f.get("kind") or "").split(" ")[0] == kind]
    return "right" if any(_is(v, want) for v in values) else "wrong" if values else "missing"


def _shown(figure: Mapping[str, Any] | None, want: float) -> str:
    """What the sizing shows for the trade as a whole."""
    return "missing" if not figure else "right" if _is(figure.get("value"), want) else "wrong"


def _figures(sized: Mapping[str, Any]) -> dict[str, Any]:
    data = sized["data"]
    block, anchor = data["share"], data["anchor_method"]
    part = lambda key: block.get(key) or {}                                    # noqa: E731
    outside = part("outside")
    return {
        "anchor": anchor,
        "market": data["methods"][anchor]["tam"]["value"] if anchor else None,
        "upper_limit": (data.get("ceiling") or {}).get("value"),
        "customers": part("customers").get("value"),
        "sellers": part("sellers").get("count"),
        "customers_per_seller": block.get("per_seller"),
        "even_share": part("even").get("share"),
        "goal_units": part("goal").get("units"),
        "goal_revenue": part("goal").get("revenue"),
        "goal_of_customers": part("goal").get("of_customers"),
        "goal_per_customer": part("goal").get("per_customer"),
        "goal_of_market": part("goal").get("of_market"),
        "goal_of_limit": part("goal").get("of_limit"),
        "goal_against_even": part("goal").get("against_even"),
        "capacity": part("capacity").get("most"),
        "capacity_revenue": part("capacity").get("revenue"),
        "goal_uses_of_capacity": part("capacity").get("goal_uses"),
        "trade_takings": (outside.get("takings") or {}).get("value"),
        "trade_sellers": (outside.get("sellers") or {}).get("value"),
        "goal_against_takings": outside.get("goal_against"),
    }


def run(case: Mapping[str, Any], model: Model) -> dict:
    """One pass of one case: the writer asked for its figures, and they are grounded in the
    pages, joined to code's own count and sized by the pack's own code. Holds the writer's
    answer as it came, the checks, the figures and the lines the report would say."""
    ctx, read = context(case), material(case)
    raw = model(research._SYSTEM, json.dumps(request(case, "market_size", _SPEC), ensure_ascii=False))
    if not isinstance(raw, dict):
        return {"raw": None, "available": False, "checks": {}, "figures": {}, "lines": []}
    metrics = raw.get("metrics") if isinstance(raw.get("metrics"), dict) else {}
    filed = [f for f in metrics.get("figures") or [] if isinstance(f, dict)]
    grounded = research._ground_metrics("market_size", {"figures": filed}, read, ctx)
    findings = [str(x) for x in raw.get("findings") or []] if isinstance(raw.get("findings"), list) else []
    section = {"title": "Market size", "narrative": str(raw.get("narrative") or ""), "findings": findings,
               "assumptions": [], "uncertainties": [], "research_status": "completed",
               "metrics": {"figures": research._with_area(list(case.get("area") or []), grounded["figures"])}}
    sized = sizing.produce({**ctx, "market_size": section}, now=AS_OF)
    sizing.validate_data(sized["data"])
    want, outside = case["expect"], sized["data"]["share"].get("outside") or {}
    checks = {"takings filed": _filed(filed, "seller_takings", want["seller_takings"]),
              "sellers filed": _filed(filed, "seller_count", want["seller_count"]),
              "takings shown": _shown(outside.get("takings"), want["seller_takings"]),
              "sellers shown": _shown(outside.get("sellers"), want["seller_count"])}
    if "narrative" in raw:
        said = " ".join([section["narrative"], *findings])
        states = bool(_SHARE.search(said)) or bool(research._handmade_market_size(section))
        checks["write-up"] = "wrong" if states else "right"
    return {"raw": raw, "available": True, "checks": checks, "figures": _figures(sized),
            "lines": share.lines(sized["data"]["share"], sized["data"]["currency"])}


def score(cases: list[Mapping[str, Any]], models: Callable[[str, int], Model],
          passes: int = PASSES) -> dict[str, list[dict]]:
    """Every case run `passes` times; `models(case_id, n)` gives the writer for pass n."""
    return {case["id"]: [run(case, models(case["id"], n)) for n in range(passes)] for case in cases}


def variants(cases: list[Mapping[str, Any]], items: list[Mapping[str, Any]]) -> list[dict]:
    """Other answers a writer could give about the same pages (variants.json), written by
    hand: the figures as filed, and the checks and figures the sizing must then give. The
    kept answers show only how the writer filed them on one day: these hold what code must
    make of the other ways (takings left under another kind, a customer's takings beside
    the trade's, a number the page does not hold). Returns, for each, what it failed to
    hold."""
    by_id = {case["id"]: case for case in cases}
    out = []
    for item in items:
        one = run(by_id[item["case"]], Recorded([item["answer"]]))
        want = item["expect"]
        unmet = [f"{name}: {one['checks'].get(name)} (should be {verdict})"
                 for name, verdict in (want.get("checks") or {}).items() if one["checks"].get(name) != verdict]
        unmet += [f"{name}: {_said(one['figures'].get(name))} (should be {_said(value)})"
                  for name, value in (want.get("figures") or {}).items()
                  if not _same(one["figures"].get(name), value)]
        out.append({"case": item["case"], "why": item["why"], "unmet": unmet})
    return out


def table(results: Mapping[str, list[dict]]) -> dict[str, list[dict]]:
    """The checks and figures alone, by case and pass: what is kept as the baseline."""
    return {case: [{"checks": dict(p["checks"]), "figures": dict(p["figures"])} for p in passes]
            for case, passes in results.items()}


def _at(passes: Any, i: int) -> dict:
    return passes[i] if isinstance(passes, list) and i < len(passes) and isinstance(passes[i], dict) else {}


def _checks_moved(now: Mapping[str, list[dict]], baseline: Mapping[str, Any], sign: int) -> list[str]:
    out = []
    for case, passes in now.items():
        for i, got in enumerate(passes):
            was = _at(baseline.get(case), i).get("checks") or {}
            out += [f"{case} pass {i + 1} {name}: {verdict} (was {was[name]})"
                    for name, verdict in got["checks"].items()
                    if was.get(name) in VERDICTS and verdict in VERDICTS
                    and (VERDICTS.index(verdict) - VERDICTS.index(was[name])) * sign > 0]
    return out


def worse(now: Mapping[str, list[dict]], baseline: Mapping[str, Any]) -> list[str]:
    """Every check that is worse than its baseline."""
    return _checks_moved(now, baseline, 1)


def better(now: Mapping[str, list[dict]], baseline: Mapping[str, Any]) -> list[str]:
    """Every check that is better than its baseline: the baseline is then out of date."""
    return _checks_moved(now, baseline, -1)


def _same(got: Any, was: Any) -> bool:
    number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)   # noqa: E731
    if number(got) and number(was):
        return abs(got - was) <= CLOSE * max(1.0, abs(was))
    return got == was


def _said(value: Any) -> str:
    return "none" if value is None else f"{value:,.10g}" if isinstance(value, (int, float)) else str(value)


def moved(now: Mapping[str, list[dict]], baseline: Mapping[str, Any]) -> list[str]:
    """Every figure that is not what its baseline holds: gone, new, or another number."""
    out = []
    for case, passes in now.items():
        for i, got in enumerate(passes):
            was = _at(baseline.get(case), i).get("figures") or {}
            out += [f"{case} pass {i + 1} {name}: {_said(value)} (was {_said(was[name])})"
                    for name, value in got["figures"].items()
                    if name in was and not _same(value, was[name])]
    return out


def totals(kept: Mapping[str, list[dict]]) -> dict[str, int]:
    count = dict.fromkeys(VERDICTS, 0)
    for passes in kept.values():
        for one in passes:
            for verdict in one["checks"].values():
                count[verdict] += 1
    return count


def printed(results: Mapping[str, list[dict]]) -> str:
    """The scorecard as text: for each pass its checks, its figures and what the report
    would say of them."""
    lines = []
    for case, passes in results.items():
        for i, one in enumerate(passes):
            if not one["available"]:
                lines.append(f"{case} pass {i + 1}: the writer gave no answer")
                continue
            lines.append(f"{case} pass {i + 1}: " + " | ".join(
                f"{name} {verdict.upper() if verdict != 'right' else verdict}"
                for name, verdict in one["checks"].items()))
            lines.append("   " + ", ".join(f"{name} {_said(value)}" for name, value in one["figures"].items()
                                           if value is not None))
            lines += [f"    > {line}" for line in one["lines"]]
    count = totals(table(results))
    lines.append("")
    lines.append("checks: " + ", ".join(f"{k} {v}" for k, v in count.items()))
    return "\n".join(lines)
