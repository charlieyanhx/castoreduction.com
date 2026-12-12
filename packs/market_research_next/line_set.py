"""The line set: made-up businesses placed along the lines every business sits on, and
what the survey's readers and the code make of each.

A business is a point on a set of lines (docs/treadle/SPECTRUM_PLAN_2026-12-08.md): how far
its customers are, what moves in a sale, who buys, how it charges, and so on. The other
frozen sets ask whether one reader is right on businesses near the middle of those lines.
This one asks a different question: for each line, at each end and in between, does the
engine read the business rightly, ask the founder, say plainly that it cannot, or get it
wrong in silence. The answer is given line by line, and each failure with the layer it
belongs to (treadle/run_files.py LAYERS), so that a gap is counted and not come across.

Each case is a made-up business with the survey answers a founder would type, its point on
each line (`at`), and what a right reading holds (`expect`): one entry for each thing that
can be checked, tagged with the line it tests. The two readers are the survey's own
(reach_reader, quantity_reader), with the free model; their raw answers are kept, so the
suite scores the same answers offline. Nothing here spends the report's credit.

A line the survey's record holds nothing for is in LINES with `held` empty. A case still
sits on it, and what is checked there is the consequence: a business that charges a
commission has no price for each sale, and the right outcome is a question or no figure,
never a price made of its percentage.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Mapping

from treadle import run_files

from . import coverage, quantity_reader, quantity_set, reach, reach_reader

#: The verdicts, best first. "asked": the survey's review page puts a question that covers
#: it, so the founder settles it before a report starts. "missing": nothing was read and
#: nothing is asked. "wrong": something else stands in its place, in silence.
VERDICTS = ("right", "asked", "missing", "wrong")

#: Where a line is seen: in the founder's answers, or only once the research is done. The
#: research lines are listed so the whole set of lines is in one place; no case here can
#: test them, and the rival and sizing sets do.
SURVEY, RESEARCH = "survey", "research"

#: Every line, with its group, its points in order, and the checks that see it directly in
#: the record handed to a run. An empty `held` is a finding: the record has no place for it.
LINES: dict[str, dict[str, Any]] = {
    "reach": {"group": "where the customers are", "points": ("one place", "a region", "a country", "the world"),
              "held": ("ways", "method", "place")},
    "who is there": {"group": "where the customers are", "points": ("residents", "both", "visitors"),
                     "held": ("present",)},
    "country": {"group": "where the customers are",
                "points": ("area data held", "another country", "more than one country"),
                "held": ("country", "area_data")},
    "money": {"group": "where the customers are",
              "points": ("pounds or dollars", "its own sign", "a sign several currencies share", "said in words"),
              "held": ("currency", "figure_currency")},
    "language": {"group": "where the customers are", "points": ("English", "English with other words", "another language"),
                 "held": ()},
    "what moves": {"group": "how the sale happens",
                   "points": ("the customer", "the business", "goods", "information", "more than one"),
                   "held": ("ways", "rivals")},
    "through whom": {"group": "how the sale happens", "points": ("direct", "both", "through others"), "held": ()},
    "buyer size": {"group": "who buys", "points": ("a person", "a small firm", "a large organisation"),
                   "held": ("buyers",)},
    "how narrow": {"group": "who buys", "points": ("anyone nearby", "a kind of buyer", "a named few"), "held": ()},
    "who decides, pays, uses": {"group": "who buys", "points": ("one person", "two", "three"), "held": ()},
    "form": {"group": "what is sold", "points": ("goods", "a service", "software", "content"), "held": ()},
    "how charged": {"group": "what is sold",
                    "points": ("each sale", "by time", "a subscription", "a commission", "a quote", "not decided"),
                    "held": ("price",)},
    "how often bought": {"group": "what is sold", "points": ("once", "now and then", "on a rhythm"), "held": ()},
    "rules": {"group": "what is sold", "points": ("none said", "a tax rule", "a licence or a cap in law"), "held": ()},
    "stage": {"group": "the business itself", "points": ("an idea", "first sales", "trading"), "held": ()},
    "scale": {"group": "the business itself", "points": ("one person's hours", "the size of a place", "no cap said"),
              "held": ("capacity",)},
    "rhythm": {"group": "the business itself", "points": ("all year", "part of the week", "a season"), "held": ()},
    "what the founder wants": {"group": "the business itself",
                               "points": ("a sales figure", "a wage", "a count of customers", "not said"),
                               "held": ("goal",)},
    "rivals named": {"group": "the field", "points": ("by name", "as a kind", "none"), "held": ()},
    "crowding": {"group": "the field", "points": (), "held": (), "seen": RESEARCH},
    "how public the market is": {"group": "the evidence", "points": (), "held": (), "seen": RESEARCH},
    "how sure each fact is": {"group": "the evidence", "points": (), "held": (), "seen": RESEARCH},
}

#: The checks, by the reading each is made from. A tool check asks the map, live only: what
#: the map answers is not kept in any tracked file.
REACH_CHECKS = ("ways", "buyers", "present", "country", "currency")
ROUTE_CHECKS = ("method", "rivals")
FIGURE_CHECKS = quantity_set.FIGURES
CODE_CHECKS = ("figure_currency", "area_data")
#: "place": the map finds the named place where it is. "area": a count of the people or
#: firms in the business's reach is made ("counted"), or the report is told why not ("said").
TOOL_CHECKS = ("place", "area")
CHECKS = REACH_CHECKS + ROUTE_CHECKS + FIGURE_CHECKS + CODE_CHECKS + TOOL_CHECKS

#: A way with no place said: where its "where" would be. In `expect`, None stands for any.
UNPLACED = "?"
#: How far from where a place is the map's answer may be and still be it, in kilometres.
PLACE_WITHIN_KM = 40.0
_KIND_OF = {"price": ("price",), "unit_cost": ("unit_cost",), "fixed_costs": ("fixed_cost",),
            "capacity": ("capacity", "ceiling"), "goal": ("goal_sales", "goal_pay", "goal_count")}


def load(path: Path | str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def survey_lines() -> list[str]:
    return [line for line, about in LINES.items() if about.get("seen", SURVEY) == SURVEY]


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _well_formed(check: str, want: Any) -> bool:
    """Whether what a case wants of a check has the shape that check is judged in."""
    if check == "ways":
        return isinstance(want, list) and all(
            isinstance(w, list) and len(w) == 3 and w[0] in reach.MOVES and w[2] in reach.WHEN
            and (w[1] is None or w[1] == UNPLACED or w[1] in reach.WHERE) for w in want)
    if check in ("method", "rivals"):
        return isinstance(want, list) and want == sorted(want) and all(isinstance(w, str) for w in want)
    if check in ("buyers", "present", "country", "currency", "figure_currency"):
        return isinstance(want, str)
    if check == "area_data":
        return want in ("counted", "said")
    if check == "area":
        return want in ("counted", "said", "asked")
    if check == "place":
        return (isinstance(want, Mapping) and isinstance(want.get("name"), str) and isinstance(want.get("near"), list)
                and len(want["near"]) == 2 and all(_number(n) for n in want["near"]))
    if want is None:
        return True                           # a figure that should not be worked out
    if check == "price":
        return isinstance(want, Mapping) and _number(want.get("amount")) and isinstance(want.get("unit"), str)
    if check == "goal":
        return isinstance(want, Mapping) and (_number(want.get("count")) or (
            _number(want.get("yearly")) and isinstance(want.get("basis"), str)))
    return _number(want)


def problems(cases: list[Mapping[str, Any]]) -> list[str]:
    """What is wrong with the set itself, as sentences: a case off a line, a point no case
    sits on, an expectation that names no line or no check. Empty when the set is whole."""
    out, sat = [], {line: set() for line in survey_lines()}
    seen_ids: set[str] = set()
    for case in cases:
        name = str(case.get("id"))
        if name in seen_ids:
            out.append(f"{name}: the id is used twice")
        seen_ids.add(name)
        at = case.get("at") or {}
        for line in survey_lines():
            if at.get(line) not in LINES[line]["points"]:
                out.append(f"{name}: no point on the line '{line}' (has {at.get(line)!r})")
            else:
                sat[line].add(at[line])
        out += [f"{name}: '{line}' is not a line seen in a survey" for line in at if line not in sat]
        if not isinstance(case.get("answers"), Mapping) or not isinstance(case.get("description"), str):
            out.append(f"{name}: it has no description or no answers")
        keys: set[str] = set()
        for item in case.get("expect") or []:
            if not isinstance(item, Mapping):
                out.append(f"{name}: an expectation is not a record")
                continue
            if item.get("line") not in sat:
                out.append(f"{name}: an expectation names the line {item.get('line')!r}")
            if item.get("check") not in CHECKS:
                out.append(f"{name}: an expectation names the check {item.get('check')!r}")
            elif not _well_formed(item["check"], item.get("want")):
                out.append(f"{name}: what is wanted of '{item['check']}' is not in its shape ({item.get('want')!r})")
            key = f"{item.get('line')} / {item.get('check')}"
            if key in keys:
                out.append(f"{name}: '{key}' is expected twice")
            keys.add(key)
        if not case.get("expect"):
            out.append(f"{name}: nothing is expected of it")
    for line, points in sat.items():
        out += [f"no case sits at '{point}' on the line '{line}'" for point in LINES[line]["points"]
                if point not in points]
    return out


# --------------------------------------------------------------------------- one case read
def read(case: Mapping[str, Any], reach_model: Callable[[str, str], dict | None],
         quantity_model: Callable[[str, str], dict | None],
         second_model: Callable[[str, str], dict | None] | None = None) -> dict:
    """The two readings of one case, as the survey makes them: {"reach", "quantity"}, each
    the reader's raw answer, or None when the reader could not be reached. With
    `second_model`, the second reader's reach answer too, as "reach_second"
    (docs/treadle/SECOND_READER_2026-12-12.md); None there is a second reader not reached."""
    kept: dict[str, Any] = {}

    def keeping(name: str, model: Callable) -> Callable:
        def ask(system: str, user: str) -> dict | None:
            kept[name] = model(system, user)
            return kept[name]
        return ask

    answers, description = dict(case["answers"]), case["description"]
    where = reach_reader.read(answers, description, model=keeping("reach", reach_model))
    numbers = quantity_reader.read(answers, description, [], model=keeping("quantity", quantity_model), answered={})
    # Which model made each reading, kept beside it: the same words were read two ways by
    # two models under one name (2026-12-09), and a recording has to say whose it is.
    readings = [("reach", where), ("quantity", numbers)]
    if second_model is not None:
        readings.append(("reach_second", reach_reader.read(answers, description, model=keeping("reach_second",
                                                                                                   second_model))))
    by = {name: reading.read_by for name, reading in readings if reading.read_by}
    return {"reach": kept.get("reach"), "quantity": kept.get("quantity"),
            **({"reach_second": kept.get("reach_second")} if second_model is not None else {}),
            **({"read_by": by} if by else {})}


def seen(case: Mapping[str, Any], raws: Mapping[str, Any]) -> dict:
    """What the engine holds for a case, from the readers' raw answers: the reach record
    and what the review page asks about it, the five figures and what is asked about them,
    and the context the calculators are given."""
    answers, description = dict(case["answers"]), case["description"]
    words = {"description": description, **answers}
    reading = reach_reader.read(answers, description, model=lambda s, u: raws.get("reach"))
    found = reach.accepted(reading.reach, words) if reading.available else reach.Reach()
    numbers = quantity_reader.read(answers, description, [], model=lambda s, u: raws.get("quantity"), answered={})
    context = quantity_reader._context(answers, description, list(numbers.quantities), found.as_dict())
    try:
        # The review page's questions are worked out from the same calculators.
        shown = quantity_reader.payload(answers, description, numbers, [], None, {})
        figures, raised = quantity_reader._figures(context), ""
    except Exception as exc:                  # a calculator that raises is a finding of the set
        shown, figures, raised = {"questions": []}, {}, f"{type(exc).__name__}: {str(exc)[:160]}"
    asked = reach.questions(found, words) if reading.available else []
    if reading.available and raws.get("reach_second") is not None:
        # The second reader, as the review page uses it: a label it gives differently is asked.
        other = reach_reader.read(answers, description, model=lambda s, u: raws.get("reach_second"))
        second = reach.accepted(other.reach, words) if other.available else reach.Reach()
        asked = asked + reach.label_questions(found, second)
    return {
        "reach": found, "reach_available": reading.available, "reach_refused": list(reading.refused),
        "reach_asked": asked,
        "figures": figures, "figures_raised": raised, "figures_available": numbers.available,
        "figures_refused": list(numbers.refused),
        "figures_asked": [k for q in shown["questions"] for k in (q.get("covers") or [q["key"]])],
        "context": context}


# --------------------------------------------------------------------------- the checks
def _ways(found: reach.Reach) -> set[tuple]:
    return ({(w.moves, w.where, w.when) for w in found.ways}
            | {(w.moves, UNPLACED, w.when) for w in found.unplaced})


def _ways_match(got: set[tuple], want: list) -> bool:
    """Each way wanted is one way got, and none is left over. None for "where" is any."""
    left = set(got)
    # The ways wanted in one place first, so a way wanted anywhere does not take theirs.
    for moves, where, when in sorted(want, key=lambda w: w[1] is None):
        hit = next((g for g in sorted(left, key=str) if g[0] == moves and g[2] == when
                    and (where is None or g[1] == where)), None)
        if hit is None:
            return False
        left.discard(hit)
    return not left


def _one(values: set) -> Any:
    return next(iter(values)) if len(values) == 1 else "both" if values <= {"public", "business", "both",
                                                                           "residents", "visitors"} and values else None


def _got(check: str, state: Mapping[str, Any], live: Mapping[str, Any] | None = None) -> Any:
    found: reach.Reach = state["reach"]
    if check == "ways":
        return sorted(_ways(found), key=str)
    if check == "buyers":
        return _one({w.buyers for w in found.now()})
    if check == "present":
        return _one({w.present for w in found.now()})
    if check == "currency":
        # The currency a run uses: the record's, else the one its country uses
        # (quantity.py and intake.py both fall back so). A founder who writes no sign was
        # counted "missing" here while every figure was in the right money (2026-12-10).
        from . import money
        return found.currency or money.of_country(found.country)
    if check == "country":
        return found.country
    if check == "method":
        return sorted({r.method for r in found.routes()})
    if check == "rivals":
        return sorted({r.rivals for r in found.routes()})
    if check in FIGURE_CHECKS:
        if state["figures_raised"]:
            raise RuntimeError(state["figures_raised"])
        return state["figures"].get(check)
    if check == "figure_currency":
        from .analysis import sizing
        return sizing.venture_currency(state["context"])
    if check == "area_data":
        held = coverage.has_area_data(state["context"])
        # Not held is right only when the report is told so in a sentence.
        return "counted" if held else "said" if held is False and coverage.limits(state["context"]) else None
    if check in TOOL_CHECKS:
        return (live or {}).get(check)
    raise ValueError(f"no such check: {check}")


def _km(a: Any, b: Any) -> float:
    from math import asin, cos, radians, sin, sqrt
    (lat1, lon1), (lat2, lon2) = ((radians(float(p[0])), radians(float(p[1]))) for p in (a, b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371.0 * asin(sqrt(h))


def questioned(check: str, state: Mapping[str, Any]) -> bool:
    """Whether a reach question on the review page covers this check."""
    return any(check in (q.get("covers") or ("ways",) + ROUTE_CHECKS) for q in state["reach_asked"])


def judged(check: str, want: Any, got: Any, state: Mapping[str, Any]) -> str:
    """The verdict on one expectation."""
    if check in FIGURE_CHECKS:
        got = tuple(got) if isinstance(got, list) else got
        if check == "price" and isinstance(want, Mapping) and "sign" not in want and isinstance(got, tuple) and len(got) == 3:
            # No sign wanted: how the currency is printed is not what is checked (the
            # currency itself has its own check).
            want = {**want, "sign": got[2]}
        return quantity_set.judged(check, want, got, check in state["figures_asked"])
    # The review page's question about how customers are reached settles the ways, and the
    # method that follows from them. It does not settle a country or a currency. A question
    # about one label two readers gave differently settles the checks it names.
    asked = questioned(check, state)
    if check == "ways":
        right = _ways_match({tuple(g) for g in got}, want)
        empty = not got
    elif check == "place":
        # The map's answer is the place when it is near where the place is.
        right = isinstance(got, (list, tuple)) and len(got) == 2 and _km(got, want["near"]) <= PLACE_WITHIN_KM
        empty = got is None
    elif check == "area":
        # No count and a sentence saying why is something missing; no count and no
        # sentence is the report wrong in silence. The survey asking how far is a question.
        if got == "asked":
            return "right" if want == "asked" else "asked"
        right, empty = got == want, got == "said"
    else:
        right = got == want
        empty = got in (None, [], "")
    return "right" if right else "asked" if asked else "missing" if empty else "wrong"


def _raw_holds(check: str, want: Any, raws: Mapping[str, Any]) -> bool:
    """Whether the reader's own answer, before any rule of the code, already held what
    was wanted: what tells a reader's miss from a rule's refusal."""
    if check in REACH_CHECKS:
        raw = raws.get("reach") if isinstance(raws.get("reach"), Mapping) else {}
        ways = [w for w in raw.get("ways") or [] if isinstance(w, Mapping)]
        if check == "ways":
            return _ways_match({(str(w.get("moves")), str(w.get("where")), str(w.get("when") or "now")) for w in ways},
                               [[m, None if wh == UNPLACED else wh, t] for m, wh, t in want])
        if check in ("buyers", "present"):
            return _one({str(w.get(check)) for w in ways if (w.get("when") or "now") == "now"}) == want
        return raw.get(check) == want
    if check in FIGURE_CHECKS:
        raw = raws.get("quantity") if isinstance(raws.get("quantity"), Mapping) else {}
        mine = [q for q in raw.get("quantities") or [] if isinstance(q, Mapping) and q.get("kind") in _KIND_OF[check]]
        if want is None:
            return not mine
        mine = [q for q in mine if _number(q.get("amount"))]
        near = lambda got, wanted: abs(got - wanted) <= 0.02 * abs(wanted)      # noqa: E731
        if check == "fixed_costs":
            # A sum of lines: the reader held it when its lines add up to it, a line said
            # for each of several ("18,000 a month each", of two) counted that many times.
            many = [q["amount"] for q in raw.get("quantities") or [] if isinstance(q, Mapping)
                    and q.get("kind") == "count" and _number(q.get("amount")) and not q.get("period")]
            sums = {sum(q["amount"] * (n if q.get("per") else 1) for q in mine) for n in [1, *many]}
            return bool(mine) and any(near(total, want) for total in sums)
        if check == "capacity" or (check == "goal" and isinstance(want, Mapping) and "yearly" in want):
            # Said for a day, a week or a month: held when the reader's own figure comes to it over a year.
            return any(near(_a_year(q), want["yearly"] if isinstance(want, Mapping) else want) for q in mine)
        amount = want.get("amount", want.get("count")) if isinstance(want, Mapping) else want
        return any(near(q["amount"], amount) for q in mine)
    return False


def _a_year(q: Mapping[str, Any]) -> float:
    """What a reader's figure for a period comes to over a year, by its own fields."""
    weeks = q["weeks_a_year"] if _number(q.get("weeks_a_year")) else 52
    days = q["days_a_week"] if _number(q.get("days_a_week")) else 7
    in_a_year = q["days_open_a_year"] if _number(q.get("days_open_a_year")) else days * weeks
    each = {"day": in_a_year, "week": weeks, "month": 12, "year": 1}.get(q.get("period"), 1)
    return q["amount"] * each


def layer(check: str, want: Any, state: Mapping[str, Any], raws: Mapping[str, Any], line: str,
          live: Mapping[str, Any] | None = None, ways_wanted: list | None = None) -> str:
    """The layer a failed expectation belongs to (run_files.LAYERS), as far as the readings
    tell. The reader: its own answer did not hold what was wanted. A rule: its answer did,
    and code refused it, changed it or built something else; or the record has no place for
    the line at all. The orchestrator: the reading was right and the method chosen for it
    was not. A tool: the map, or a reader that could not be reached."""
    if check in TOOL_CHECKS:
        # The map was not asked when the record held no such name: that is the reading's.
        return run_files.READER if (live or {}).get("unnamed") else run_files.TOOL
    if check in REACH_CHECKS + ROUTE_CHECKS and not state["reach_available"]:
        return run_files.TOOL
    if check in FIGURE_CHECKS and not state["figures_available"]:
        return run_files.TOOL
    if check in ROUTE_CHECKS:
        # The method follows the ways. With the ways right it is the choice of method that
        # failed; with them wrong it is whoever got them wrong.
        if ways_wanted is None or _ways_match(_ways(state["reach"]), ways_wanted):
            return run_files.ORCHESTRATOR
        return run_files.RULE if _raw_holds("ways", ways_wanted, raws) else run_files.READER
    if check == "figure_currency":
        # The currency of the figures is the record's when it has one: a reader that gave
        # the wrong one is the reader's, once.
        raw = raws.get("reach") if isinstance(raws.get("reach"), Mapping) else {}
        return run_files.READER if state["reach"].currency != want and raw.get("currency") != want else run_files.RULE
    if check in CODE_CHECKS or not LINES[line]["held"]:
        return run_files.RULE
    return run_files.RULE if _raw_holds(check, want, raws) else run_files.READER


def run(case: Mapping[str, Any], raws: Mapping[str, Any], live: Mapping[str, Any] | None = None) -> list[dict]:
    """One case scored: an entry for each expectation, with the line, the check, what was
    wanted and got, the verdict, and for a failure its layer. A tool check is left out
    unless the map was asked (`live` holds its answer)."""
    state = seen(case, raws)
    ways_wanted = next((e.get("want") for e in case["expect"] if e["check"] == "ways"), None)
    out = []
    for item in case["expect"]:
        check, want, line = item["check"], item.get("want"), item["line"]
        if check in TOOL_CHECKS and not (live and check in live):
            continue
        try:
            got = _got(check, state, live)
        except Exception as exc:              # a calculator that raises is a finding, not a crash of the set
            got, verdict = f"{type(exc).__name__}: {str(exc)[:120]}", "wrong"
        else:
            # Not guarded: a case in the wrong shape is the set's own fault (problems()).
            verdict = judged(check, want, got, state)
        entry = {"line": line, "check": check, "want": want, "got": list(got) if isinstance(got, tuple) else got,
                 "verdict": verdict}
        if raws.get("reach_second") is not None and any(
                q.get("label") and check in q["covers"] for q in state["reach_asked"]):
            # A right label asked about anyway is a question the founder did not need: the
            # verdict says right, and this says what it cost.
            entry["questioned"] = True
        if verdict not in ("right", "asked"):
            entry["layer"] = layer(check, want, state, raws, line, live, ways_wanted)
        if item.get("why"):
            entry["why"] = item["why"]
        if live and (live.get("said") or {}).get(check):
            entry["said"] = live["said"][check]
        out.append(entry)
    return out


def score(cases: list[Mapping[str, Any]], answers: Mapping[str, Mapping[str, Any]],
          lives: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, list[dict]]:
    return {case["id"]: run(case, answers.get(case["id"]) or {}, (lives or {}).get(case["id"]))
            for case in cases}


# --------------------------------------------------------------------------- the baseline
def table(results: Mapping[str, list[dict]]) -> dict[str, list[dict[str, str]]]:
    """{case: [{"line / check": verdict}]}: the shape quantity_set's baseline functions take."""
    return {name: [{f"{e['line']} / {e['check']}": e["verdict"] for e in entries}]
            for name, entries in results.items()}


def worse(now: Mapping[str, list[dict[str, str]]], baseline: Mapping[str, list[dict[str, str]]]) -> list[str]:
    """Every check whose verdict is worse than its baseline, and every check the baseline
    holds that is no longer made. A verdict already "wrong" in the baseline is a known gap
    of the engine, which this set exists to keep count of: it is not a failure of the
    suite, and a new one is."""
    out = []
    for name, steps in now.items():
        before = (baseline.get(name) or [{}])[0]
        for key, verdict in (steps[0] if steps else {}).items():
            # What a tool answered is not kept, so it has no baseline to be worse than.
            was = before.get(key, None if key.endswith(tuple(f"/ {c}" for c in TOOL_CHECKS)) else "right")
            if was in VERDICTS and VERDICTS.index(verdict) > VERDICTS.index(was):
                out.append(f"{name}: '{key}' is {verdict} (was {was})")
    for name, steps in baseline.items():
        out += [f"{name}: '{key}' is no longer checked" for key in (steps[0] if steps else {})
                if name in now and key not in (now[name][0] if now[name] else {})
                and not key.endswith(tuple(f"/ {c}" for c in TOOL_CHECKS))]
    return out


better = quantity_set.better


# --------------------------------------------------------------------------- said by line
def by_line(cases: list[Mapping[str, Any]], results: Mapping[str, list[dict]]) -> dict[str, dict]:
    """For each line: whether the record holds it, and for each of its points the cases
    there and the verdicts on what was checked of that line in them."""
    out: dict[str, dict] = {}
    for line in survey_lines():
        points = {point: {"cases": [], **{v: 0 for v in VERDICTS}, "failures": []} for point in LINES[line]["points"]}
        for case in cases:
            point = points.get((case.get("at") or {}).get(line))
            if point is None:
                continue
            point["cases"].append(case["id"])
            for entry in results.get(case["id"], []):
                if entry["line"] != line:
                    continue
                point[entry["verdict"]] += 1
                if "layer" in entry:
                    point["failures"].append({"case": case["id"], **entry})
        out[line] = {"group": LINES[line]["group"], "held": bool(LINES[line]["held"]), "points": points}
    return out


def by_layer(results: Mapping[str, list[dict]]) -> dict[str, int]:
    out = {name: 0 for name in run_files.LAYERS}
    for entries in results.values():
        for entry in entries:
            if "layer" in entry:
                out[entry["layer"]] += 1
    return {name: n for name, n in out.items() if n}


def totals(results: Mapping[str, list[dict]]) -> dict[str, int]:
    out = {v: 0 for v in VERDICTS}
    for entries in results.values():
        for entry in entries:
            out[entry["verdict"]] += 1
    return out


def _short(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= 110 else text[:107] + "..."


def printed(cases: list[Mapping[str, Any]], results: Mapping[str, list[dict]]) -> str:
    """The result, for a person: the totals, each line point by point, then each failure
    with its layer, what was wanted and what was got."""
    count, lines = totals(results), []
    lines.append(f"{len(results)} businesses, {sum(count.values())} checks: " + ", ".join(
        f"{count[v]} {v}" for v in VERDICTS))
    layers = by_layer(results)
    if layers:
        lines.append("Failures by layer: " + ", ".join(f"{n} {name}" for name, n in layers.items()))
    lines.append("")
    group = None
    for line, about in by_line(cases, results).items():
        if about["group"] != group:
            group = about["group"]
            lines.append(group.upper())
        lines.append(f"  {line}" + ("" if about["held"] else "   [the record holds nothing for this line]"))
        for point, at in about["points"].items():
            checked = sum(at[v] for v in VERDICTS)
            marks = ", ".join(f"{at[v]} {v}" for v in VERDICTS if at[v]) if checked else "nothing checked"
            lines.append(f"    {point:32} {len(at['cases'])} businesses: {marks}")
    failures = [(name, e) for name, entries in results.items() for e in entries if "layer" in e]
    if failures:
        lines += ["", "FAILURES"]
        for name, e in failures:
            lines.append(f"  [{e['layer']}] {name}, {e['line']} / {e['check']}: {e['verdict']}. "
                         f"Wanted {_short(e['want'])}, got {_short(e['got'])}."
                         + (f" {e['why']}" if e.get("why") else "")
                         + (f" The tool: {e['said']}" if e.get("said") else ""))
    return "\n".join(lines)
