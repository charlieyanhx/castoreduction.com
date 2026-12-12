"""Two frozen sets for the rivals: is each still graded as it should be, and is a place the
map returned still judged in or out of the trade?

The landscape's writer is a model, and so is the judge of the map's places. The code that
finds a rival's quote in what was read, works the label out and reads the judge's answer
has many small rules. Any of them can change what a report says of a rival and nothing
would say so: a unit test holds one rule, and a model behind an alias changes without a
commit. So two sets of made-up businesses are kept with the right answers, read by hand,
and this module scores what the writer and the judge say against them.

The writer's set (tests/treadle/rivals/cases.json). Each case is a made-up business, the
pages and search results its research read, the map count, and the label each rival
should get. The writer answers need, offer and buyers for each rival with the words it
answered from (the real prompt and contract, asked once more when a quote is written
nowhere, as a run does); code finds the quote and works the label out. Held for each pass
of each case: how many rivals were listed, how many quotes were given, how many were found
in what was read, and for each expected rival one of, best first:

    right      the label code works out is the expected one (a seller that is not a
               rival may also be left out)
    ungraded   it is listed, but its quote was found nowhere, so it has no label
    missed     it is not listed
    wrong      it has another label

The judge's set (tests/treadle/rivals/places.json). Made-up places for made-up trades, as
a map search returns them: a name, the map's type for it, its list of type words and its
website. Each has the answer a careful person gives: the trade itself (same), a
neighbouring trade that sells it as well (similar), or somewhere it cannot be bought
(different). For each place, best first:

    right      the judge's answer is the expected one
    near       same for similar or the other way about: the place is counted either way
    wrong      a place that should be counted was set aside, or one that should be set
               aside was counted

Both are scored twice over. The kept answers (answers.json, judgements.json: what the
models said, as it came) run in the suite for nothing and catch a change in the code.
The live ones (scripts/treadle_rival_set.py --live) ask again and catch a change in the
model or the prompt. Neither spends the report's credit: the model is Gemini only.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable, Mapping

from . import prep, quantity_reader, research
from .analysis import competitor_count, rivals

#: Each case and each trade is asked this many times: a model does not answer twice alike.
PASSES = 2
#: The expected rival that is not a seller: whatever customers do without buying.
NOW = "what customers do now"
#: Best first. A verdict later in its list than its baseline is a regression.
LABEL_VERDICTS = ("right", "ungraded", "missed", "wrong")
PLACE_VERDICTS = ("right", "near", "wrong")
#: What the judge is shown of a place. The expected answer is never among them.
PLACE_FIELDS = ("name", "category", "types", "website")

_SPEC = {
    "scope": "Who the venture's customers could buy from instead, and what they do when "
             "they buy from nobody.",
    "questions": ["Which sellers could the venture's own customers buy from the way the venture sells?",
                  "What does each seller sell, and to whom, in its own words?",
                  "What do the venture's customers do when they buy from nobody?"],
    "assumptions_to_test": [],
}
_CALLS_IT = re.compile(r"\b(?:in)?direct competitors?\b", re.I)

Model = Callable[..., "dict | None"]


def load(path: Path | str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- the models
def gemini(system: str, user: str, **_: Any) -> dict | None:
    """One JSON answer from Gemini, or None: never another backend, never a paid one."""
    return quantity_reader.ask_gemini(system, user, "frozen set")


class Recorded:
    """Kept answers given back in the order they were asked for, then nothing."""

    def __init__(self, raws: list[Any] | None) -> None:
        self._raws = list(raws or [])

    def __call__(self, system: str, user: str, **_: Any) -> dict | None:
        return self._raws.pop(0) if self._raws else None


# --------------------------------------------------------------------------- a case as a run
def _attributes(case: Mapping[str, Any]) -> dict:
    stated = {k: {"value": v, "basis": "customer_stated", "source_fields": [k]}
              for k, v in case["facts"].items() if v}
    return {**stated, "product": {"value": case["description"], "basis": "customer_stated",
                                  "source_fields": ["description"]}}


def context(case: Mapping[str, Any]) -> dict:
    """The run's context a case stands for: the survey's record and, when the case has one,
    the map count."""
    intake = {"facts": dict(case["facts"]), "reach": {"ways": list(case["ways"])}}
    if case.get("quantities"):
        # The typed reading a survey run holds: the one reader of the founder's figures.
        intake["quantities"] = list(case["quantities"])
    ctx: dict[str, Any] = {"prep": {"venture": {
        "attributes": _attributes(case),
        "customer_inputs": {"description": case["description"], "intake": intake}}}}
    if case.get("map"):
        ctx["competitor_count"] = {"data": {"available": True, **case["map"]}}
    return ctx


def material(case: Mapping[str, Any]) -> dict:
    """What the case's research read: its pages, and its search results."""
    pages = [{"source": "read_page", "payload": {"url": p["url"], "content": p["text"]}}
             for p in case.get("pages") or []]
    found = [{"source": "web_search", "payload": {"results": [
        {"title": s["title"], "url": s["url"], "snippet": s["snippet"]}]}}
        for s in case.get("searched") or []]
    return {"evidence": pages + found}


def request(case: Mapping[str, Any], section_key: str, spec: Mapping[str, Any]) -> dict:
    """What the section's writer is sent for a case, as a run sends it."""
    deliverables = prep.REPORT_SECTIONS[section_key]["required_deliverables"]
    return {"section_key": section_key,
            "research_specification": {**spec, "required_deliverables": deliverables},
            "context": {"prep": {"venture": {"attributes": _attributes(case)}}},
            "issues_to_address": [], "external_research": material(case),
            "metrics_contract": research.METRICS_CONTRACTS[section_key]}


# --------------------------------------------------------------------------- the writer's set
def _listed(raw: Any) -> list[dict]:
    metrics = raw.get("metrics") if isinstance(raw, dict) else None
    listed = metrics.get("competitors") if isinstance(metrics, dict) else None
    return [r for r in listed if isinstance(r, dict)] if isinstance(listed, list) else []


def _hit(key: str, rows: list[dict]) -> dict | None:
    """The graded rival an expected one is: by its name, or for what customers do now the
    first entry graded as that."""
    if key == NOW:
        return next((r for r in rows if r["label"] == rivals.STATUS_QUO), None)
    return next((r for r in rows if key.casefold() in r["name"].casefold()), None)


def label_verdict(want: str, hit: Mapping[str, Any] | None) -> str:
    """The verdict on one expected rival. A seller that is not a rival is right when it is
    graded as that, and right when it is left out."""
    if hit is None:
        return "right" if want == rivals.NOT_A_RIVAL else "missed"
    if hit["label"] == want:
        return "right"
    return "ungraded" if hit["label"] == rivals.UNGRADED else "wrong"


def run(case: Mapping[str, Any], model: Model) -> dict:
    """One pass of one case: the writer asked, asked once more when a quote it gave is
    written nowhere it was given, and its answer grounded and graded by the pack's own
    code. Holds the writer's answers as they came, the counts, each rival as graded, and
    for each expected one the label it got and the verdict on it."""
    ctx, read, body = context(case), material(case), request(case, "competitive_landscape", _SPEC)
    raws: list[Any] = []

    def ask(system: str, payload: dict) -> dict:
        raws.append(model(system, json.dumps(payload, ensure_ascii=False)))
        return raws[-1] if isinstance(raws[-1], dict) else {}

    raw = ask(research._SYSTEM, body)
    available = bool(raw)
    problem = research._unquoted(raw, ctx, read) if isinstance(raw.get("metrics"), dict) else None
    if problem:
        again = ask(research._SYSTEM + research._REASK, {**body, "previous_answer_rejected": problem})
        # A second answer with no list leaves the first standing, as it does in a run.
        raw = again if _listed(again) else raw
    listed = _listed(raw)
    grounded = research._ground_metrics("competitive_landscape", {"competitors": listed}, read, ctx)
    graded = rivals.graded({**ctx, "competitive_landscape": {"metrics": grounded}})
    said = " ".join(str(x) for x in [raw.get("narrative") or "", *(raw.get("findings") or [])])
    return {
        "raws": [r for r in raws if r is not None], "available": available, "calls": len(raws),
        "listed": len(graded),
        "quotes": sum(isinstance(r.get("quote"), str) and bool(r["quote"].strip()) for r in listed),
        "found": sum(bool(r["quote_in"]) for r in graded),
        "calls_a_rival_direct": bool(_CALLS_IT.search(said)),
        "rivals": [{k: r.get(k) for k in ("name", "label", "need", "offer", "buyers", "access",
                                           "channel", "quote_in", "reason")} for r in graded],
        "got": {key: (_hit(key, graded) or {}).get("label") for key in case["expect"]},
        "labels": {key: label_verdict(want, _hit(key, graded)) for key, want in case["expect"].items()},
    }


def score(cases: list[Mapping[str, Any]], models: Callable[[str, int], Model],
          passes: int = PASSES) -> dict[str, list[dict]]:
    """Every case run `passes` times; `models(case_id, n)` gives the writer for pass n."""
    return {case["id"]: [run(case, models(case["id"], n)) for n in range(passes)] for case in cases}


def variants(cases: list[Mapping[str, Any]], items: list[Mapping[str, Any]]) -> list[dict]:
    """Other answers a writer could give about the same pages (variants.json), written by
    hand: the rivals as listed, and the label each must then get. A writer does not judge a
    rival the same way twice, and the kept answers show only what it said on one day: these
    hold what code must make of the other things it could say (every answer "same" for a
    seller the map puts out of reach, a quote in its own words, a quote that is only a
    name). Returns, for each, the labels given and what it failed to hold."""
    by_id = {case["id"]: case for case in cases}
    out = []
    for item in items:
        case = {**by_id[item["case"]], "expect": item["expect"]}
        one = run(case, Recorded([{"metrics": {"competitors": item["answer"]}}]))
        unmet = [f"{key}: " + (f"labelled {one['got'][key]}" if one["got"].get(key) else "not listed")
                 + f" (should be {want})" for key, want in item["expect"].items() if one["labels"][key] != "right"]
        out.append({"case": item["case"], "why": item["why"], "got": one["got"], "unmet": unmet})
    return out


def table(results: Mapping[str, list[dict]]) -> dict[str, list[dict]]:
    """The counts and verdicts alone, by case and pass: what is kept as the baseline."""
    return {case: [{"listed": p["listed"], "quotes": p["quotes"], "found": p["found"],
                    "labels": dict(p["labels"])} for p in passes]
            for case, passes in results.items()}


def _at(passes: Any, i: int) -> dict:
    return passes[i] if isinstance(passes, list) and i < len(passes) and isinstance(passes[i], dict) else {}


def _step(verdict: str, was: Any, order: tuple[str, ...]) -> int:
    """How far a verdict moved from its baseline: above 0 is worse, below 0 better."""
    return order.index(verdict) - order.index(was) if was in order and verdict in order else 0


def worse(now: Mapping[str, list[dict]], baseline: Mapping[str, Any]) -> list[str]:
    """Every rival whose verdict is worse than its baseline, and every pass in which fewer
    quotes were found in what was read."""
    out = []
    for case, passes in now.items():
        for i, got in enumerate(passes):
            was = _at(baseline.get(case), i)
            if isinstance(was.get("found"), int) and got["found"] < was["found"]:
                out.append(f"{case} pass {i + 1}: {got['found']} quotes found (was {was['found']})")
            out += [f"{case} pass {i + 1} {key}: {verdict} (was {(was.get('labels') or {})[key]})"
                    for key, verdict in got["labels"].items()
                    if _step(verdict, (was.get("labels") or {}).get(key), LABEL_VERDICTS) > 0]
    return out


def better(now: Mapping[str, list[dict]], baseline: Mapping[str, Any]) -> list[str]:
    """Everything better than its baseline: the baseline is then out of date."""
    out = []
    for case, passes in now.items():
        for i, got in enumerate(passes):
            was = _at(baseline.get(case), i)
            if isinstance(was.get("found"), int) and got["found"] > was["found"]:
                out.append(f"{case} pass {i + 1}: {got['found']} quotes found (was {was['found']})")
            out += [f"{case} pass {i + 1} {key}: {verdict} (was {(was.get('labels') or {})[key]})"
                    for key, verdict in got["labels"].items()
                    if _step(verdict, (was.get("labels") or {}).get(key), LABEL_VERDICTS) < 0]
    return out


def totals(kept: Mapping[str, list[dict]]) -> dict[str, int]:
    """The whole set in one line of counts."""
    count = {**dict.fromkeys(LABEL_VERDICTS, 0), "listed": 0, "quotes": 0, "found": 0}
    for passes in kept.values():
        for one in passes:
            for key in ("listed", "quotes", "found"):
                count[key] += one[key]
            for verdict in one["labels"].values():
                count[verdict] += 1
    return count


def agreement(results: Mapping[str, list[dict]]) -> dict[str, int]:
    """Over the rivals named in the first two passes of a case: how many got the same label
    both times, and how many did not."""
    agree = differ = 0
    for passes in results.values():
        if len(passes) < 2:
            continue
        first, second = ({r["name"].casefold(): r["label"] for r in p["rivals"]} for p in passes[:2])
        for name in set(first) & set(second):
            agree += first[name] == second[name]
            differ += first[name] != second[name]
    return {"agree": agree, "differ": differ}


def printed(results: Mapping[str, list[dict]]) -> str:
    """The writer's scorecard as text: each pass, each rival as graded, and what went wrong."""
    lines = []
    for case, passes in results.items():
        for i, one in enumerate(passes):
            asked = f"{one['calls']} call{'' if one['calls'] == 1 else 's'}"
            lines.append(f"{case} pass {i + 1}: {one['listed']} listed, {one['quotes']} quotes given, "
                         f"{one['found']} found, {asked}"
                         + (", the write-up calls a rival direct or indirect" if one["calls_a_rival_direct"] else ""))
            for r in one["rivals"]:
                lines.append(f"   {str(r['label']):17} {r['name'][:34]:34} need={r['need']} offer={r['offer']} "
                             f"buyers={r['buyers']} access={r['access']} quote in {r['quote_in']}")
            lines += [f"   {verdict.upper():8} {key}: " + (f"labelled {one['got'][key]}" if one["got"].get(key) else "not listed")
                      for key, verdict in one["labels"].items() if verdict != "right"]
    count, same = totals(table(results)), agreement(results)
    lines.append("")
    lines.append("labels: " + ", ".join(f"{k} {count[k]}" for k in LABEL_VERDICTS)
                 + f" | rivals listed {count['listed']}, quotes given {count['quotes']}, found {count['found']}"
                 + f" | the same rival in both passes: label agrees {same['agree']}, differs {same['differ']}")
    return "\n".join(lines)


# --------------------------------------------------------------------------- the judge's set
def place_verdict(want: str, got: Any) -> str:
    if got == want:
        return "right"
    counted = {competitor_count.SAME, competitor_count.SIMILAR}
    return "near" if want in counted and got in counted else "wrong"


def judge(trade: Mapping[str, Any], model: Model) -> dict:
    """One pass of one trade: the pack's judge asked about every place, through its own
    function. Holds the judge's answer as it came, what was said of each place and the
    verdict on each."""
    places = [{k: p.get(k) for k in PLACE_FIELDS} for p in trade["places"]]
    raws: list[Any] = []

    def recording(system: str, user: str, **kwargs: Any) -> dict | None:
        raws.append(model(system, user, **kwargs))
        return raws[-1]

    kept, other, judged = competitor_count.in_trade(trade["trade"], places, model=recording)
    said = {row["name"]: row.get("offer") for row in [*kept, *other]} if judged else {}
    return {"raw": next((r for r in reversed(raws) if isinstance(r, dict)), None),
            "available": judged is True, "calls": len(raws), "answers": said,
            "verdicts": {p["name"]: place_verdict(p["expect"], said.get(p["name"]))
                         for p in trade["places"]} if judged else {}}


def judged(trades: list[Mapping[str, Any]], models: Callable[[str, int], Model],
           passes: int = PASSES) -> dict[str, list[dict]]:
    """Every trade judged `passes` times; `models(trade_id, n)` gives the judge for pass n."""
    return {trade["id"]: [judge(trade, models(trade["id"], n)) for n in range(passes)] for trade in trades}


def place_table(results: Mapping[str, list[dict]]) -> dict[str, list[dict[str, str]]]:
    """The verdicts alone, by trade and pass: what is kept as the baseline."""
    return {trade: [dict(p["verdicts"]) for p in passes] for trade, passes in results.items()}


def _places_moved(now: Mapping[str, list[dict]], baseline: Mapping[str, Any], sign: int) -> list[str]:
    out = []
    for trade, passes in now.items():
        for i, got in enumerate(passes):
            was = _at(baseline.get(trade), i)
            out += [f"{trade} pass {i + 1} {name}: {verdict} (was {was[name]})"
                    for name, verdict in got.items()
                    if _step(verdict, was.get(name), PLACE_VERDICTS) * sign > 0]
    return out


def places_worse(now: Mapping[str, list[dict]], baseline: Mapping[str, Any]) -> list[str]:
    """Every place whose verdict is worse than its baseline."""
    return _places_moved(now, baseline, 1)


def places_better(now: Mapping[str, list[dict]], baseline: Mapping[str, Any]) -> list[str]:
    """Every place whose verdict is better than its baseline: the baseline is then out of date."""
    return _places_moved(now, baseline, -1)


def place_totals(kept: Mapping[str, list[dict[str, str]]]) -> dict[str, int]:
    count = dict.fromkeys(PLACE_VERDICTS, 0)
    for passes in kept.values():
        for one in passes:
            for verdict in one.values():
                count[verdict] += 1
    return count


def place_agreement(results: Mapping[str, list[dict]]) -> dict[str, int]:
    """Over every place: how many got the same answer in the first two passes."""
    agree = differ = 0
    for passes in results.values():
        if len(passes) < 2 or not (passes[0]["available"] and passes[1]["available"]):
            continue
        for name, answer in passes[0]["answers"].items():
            agree += passes[1]["answers"].get(name) == answer
            differ += passes[1]["answers"].get(name) != answer
    return {"agree": agree, "differ": differ}


def printed_places(trades: list[Mapping[str, Any]], results: Mapping[str, list[dict]]) -> str:
    """The judge's scorecard as text: one line a pass, and each place it did not get right."""
    lines = []
    for trade in trades:
        want = {p["name"]: p["expect"] for p in trade["places"]}
        for i, one in enumerate(results.get(trade["id"]) or []):
            if not one["available"]:
                lines.append(f"{trade['id']} pass {i + 1}: the judge gave no answer")
                continue
            right = sum(v == "right" for v in one["verdicts"].values())
            lines.append(f"{trade['id']} pass {i + 1}: {right} of {len(want)} right")
            lines += [f"   {verdict.upper():6} {name[:44]:44} said {one['answers'].get(name)}, expected {want[name]}"
                      for name, verdict in one["verdicts"].items() if verdict != "right"]
    count, same = place_totals(place_table(results)), place_agreement(results)
    lines.append("")
    lines.append("places: " + ", ".join(f"{k} {count[k]}" for k in PLACE_VERDICTS)
                 + f" | the same place in both passes: answer agrees {same['agree']}, differs {same['differ']}")
    return "\n".join(lines)
