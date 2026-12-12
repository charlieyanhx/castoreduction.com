"""One author for the report's body.

Until 2026-12-08 the body was written by its sections: about sixteen writers, each with
its own slice of the research, each restating the price, the costs and the rivals in its
own words. One report in the stored set said its price in eleven places. The only part
with one author was the verdict, some 220 words of 6,650. Read against a report one model
writes whole, the difference was plain: one voice, each fact once, every part arguing the
same conclusion (docs/treadle/ONE_AUTHOR_2026-12-08.md).

So the sections stay what they are good at, finding things out, and their text becomes
notes. This pass is given the founder's answers, the figures code worked out, the notes
and the verdict already reached, and writes the body a reader is shown: one text for each
part of the report, written back from the verdict.

It is held to the rule the verdict is held to (compose.py): every number it writes is a
number it was given, a rival's price is one that rival publishes, and the founder is never
addressed as "you". What fails is asked for again and then left out, never shipped. With
no usable answer the report reads as it did before, from its sections.

It writes after the last check (audit.py) has read the notes, and its own text is then read
once against exactly what it was given (added). Run as a step of the workflow, before the
check, it copied claims from the notes that the check went on to cut, and lost them twice.

What that reading strikes goes back to the author once, with the rule each sentence broke,
before anything is deleted: the check can only name a sentence, and deleting alone left
passages that read as cut ("The business differs on two points", with no points after it).
The rewrite is held to the same rules and read once more; what still fails is deleted, and
a rewrite never leaves a part worse than deletion would have (phase 2, 2026-12-12).

It writes every customer report unless switched off (TREADLE_AUTHOR=0).
"""
from __future__ import annotations

import dataclasses
import json
import logging
import os
from typing import Any, Callable

from treadle import run_files

from . import compose
from .analysis import number_guard, rival_prices

_log = logging.getLogger(__name__)

KEY = "author"
LABEL = "The report's body, by one author"
#: The parts of the report (document.PARTS) the author writes, with what each is for. The
#: open questions are a list code keeps, and the appendix is marked as simulated: neither
#: is the author's.
PARTS: dict[str, str] = {
    "short_answer": "the case in brief: what the business is, the verdict, and the two or three facts it rests on",
    "your_business": "what one sale earns, what a month costs, what breaks even, the goal set against capacity",
    "customers": "who buys, what they do today, and what evidence there is that they would buy this",
    "competition": "who the rivals are, what they charge, and where this business differs from them",
    "size": "how large the market is and how that figure was reached, with what it rests on",
    "win": "how the business should compete, and the pressures on it",
    "launch": "what to do first, in the order that settles the verdict's open question soonest",
}
#: Sections whose text is not research: the plan's own record, the map data, the verdict
#: (given on its own) and the simulated points of view.
_NOT_NOTES = frozenset({"prep", "brief", "site_map", "composition", "multi_perspective", KEY})
MAX_WORDS = 380
MIN_WORDS = 40
ATTEMPTS = 2
#: The words that turn the author off, in any case; anything else, or nothing, leaves it on.
#: The words tiering takes for LLM_TIERING.
OFF = frozenset({"0", "off", "false", "no"})
#: Why the check strikes a sentence, in its own words (audit._RULES), shown back with each.
STRUCK_BECAUSE = {
    "founder": "it says the founder said, has, did or decided something the founder's answers do not say, "
               "or changes its number, period, strength or certainty",
    "unsourced": "it states a specific figure, price, rating, count, size or named fact about an outside "
                 "business, market, authority or source that is not in the notes",
    "figure": "it gives a value for something the worked-out figures or the notes give differently, or its "
              "own arithmetic does not follow from the inputs it states",
    "contradiction": "it contradicts another sentence in the text",
    "label": "it rates a competitive force, or names a generic strategy or a market label, which nothing in "
             "this report measures: say what the drivers and tables show, or that it is not measured",
}
#: The parts whose sections were held to the strategy labels' rule (analysis/labels.py, step
#: 9): no force rated, no generic strategy picked, since code measures neither. The author
#: writes them now. The rule's pattern is not a gate on its text (under review it caught "the
#: main threat is low footfall in January"): a sentence it finds goes back to the author with
#: the rule, as the check's own strikes do, and only one still found after the rewrite is cut.
LABELLED = frozenset({"win", "launch"})

_SYSTEM = """You are the one author of a venture research report. Researchers have gathered
notes section by section, a calculator has worked out the figures, and a verdict has been
reached. You write the body of the report the reader is shown.

You are given, as data:
- founder_answers: what the founder said about the business, in their own words.
- worked_out_figures: the figures code worked out from those answers. These are the
  report's figures for price, cost, margin, break-even, capacity and goals.
- yearly_plan: the yearly revenue rows code worked out, or why there are none.
- verdict: the verdict already reached, its reasons and the question that would change it,
  with the first steps and the 90-day plan the report prints after your last part.
- notes: the researchers' notes by section. They repeat each other and sometimes disagree.
- open_questions: what the research could not establish.
- exhibits: for each part, the tables and charts the report prints after your text.

Write one text for each part named in "parts_to_write". Rules:

1. Write back from the verdict. Each part opens with its own conclusion in one sentence,
   then gives the evidence for it, and says how it bears on the verdict.
2. Say each fact once in the whole report, in the part where it matters most. A later part
   may refer to it but does not state it again with its figure.
3. Use only numbers that are in the data you were given. For price, cost, margin,
   break-even, capacity and goals use worked_out_figures exactly as given: do not work a
   figure out again, round it differently or give an illustration of your own. A figure
   that has "as_percent" is a share: write it as that percent. Where the notes disagree
   on a figure that code did not work out, say that they disagree.
4. Keep three things apart in the wording: what the founder said, what the research
   found (name the source where the notes do), and what is assumed. Start an assumption
   with "Assumed:". Say something is the founder's only if founder_answers says it, and
   only as far as it says it. Say something was found only if the notes record it. What
   is in neither does not go in the report, however likely it seems.
5. A rival's price is only a price the notes record that rival as publishing. Set the
   founder's price against a rival's tier with the same name, or else give the rival's
   range of prices: a rival's cheapest tier is not the equivalent of the founder's offer.
6. Third person throughout: "the founder", "the business". Never "you" or "your".
7. Plain words and short sentences. No headings, no lists, no tables. The exhibits named
   for a part are printed after your text as they stand: refer to one by its name where
   it helps, do not repeat its rows, and refer to no table or chart that is not named
   there. Where your reading of the evidence differs from an exhibit, say so and why;
   never contradict one in silence. The same holds for the verdict's first steps and
   90-day plan: what you say to do first agrees with them. No dash used as punctuation.
8. Each part is one to three paragraphs, separated by a blank line, and no more than
   350 words. Shorter is better where there is little to say; where the research found
   nothing for a part, say so in one or two sentences and say what that leaves open.
9. In "win" and "launch", rate no competitive force (no "rivalry is high", "low barriers"),
   name no generic strategy (cost leadership, differentiation or focus strategy, stuck in
   the middle) and call no market fragmented or concentrated: none of these is measured.
   Say what the drivers and tables measure, and what they leave unmeasured.

Return one JSON object and nothing else: {"parts": {"<part>": "<text>", ...}} with
exactly the parts named in "parts_to_write"."""

_REWRITE = _SYSTEM + """

This is a second pass. A last check read the text you wrote, given as "your_text", against
exactly the data above, and struck the sentences listed in "struck", each with the rule it
broke ("rule") and why ("why"). "other_parts" is the rest of the text as it stands, for
reference only: do not return it. Write again each part named in "parts_to_write", starting
from your_text. For each struck sentence, take the claim out, or say only what the data
carries, or say plainly that it is not known. Leave every other sentence as it is. Add no
claim that was not in your_text. Every rule above still holds."""


def _notes(section: dict) -> dict:
    """A section as notes: everything its researcher recorded, and the data it gathered.
    Not a note the engine wrote about its own pass, which the layout leaves out of what a
    reader is shown (document._engine_note): handed "a community archive lookup failed", the
    author reworded it, and the reworded note passed the printed report's rule against it."""
    from .document import _engine_note

    keep = {k: section.get(k) for k in ("narrative", "findings", "assumptions", "cautions", "uncertainties")}
    keep = {k: [item for item in v if not (isinstance(item, str) and _engine_note(item))] if isinstance(v, list) else v
            for k, v in keep.items()}
    keep = {k: v for k, v in keep.items() if v}
    data = section.get("data")
    return {**keep, **({"data": data} if isinstance(data, (dict, list)) and data else {})}


def payload(context: dict) -> dict:
    """What the author is given: everything the report rests on, and the verdict."""
    from . import reach
    from .analysis import competitor_count, economics, revenue_plan

    prep = context.get("prep") or {}
    verdict = ((context.get("composition") or {}).get("data") or {})
    plan = None
    try:
        plan = revenue_plan.plan(context)
    except Exception as exc:                                  # noqa: BLE001
        run_files.note_exception("author: revenue plan", exc)
    unit = competitor_count.stated_unit(context)
    return {"founder_answers": reach.for_writer((prep.get("venture") or {}).get("customer_inputs"), unit),
            "worked_out_figures": [_figure(f) for f in economics.figures(context).get("figures") or []],
            "yearly_plan": plan,
            # The whole verdict a reader is shown, its steps and plan with it: given the
            # reasons alone, the author told the founder to ask one pool where the plan
            # printed under its text said to ask all three.
            "verdict": {**{k: verdict.get(k) for k in ("verdict", "headline", "rationale", "deciding_question",
                                                       "short_answer", "estimate", "how_to_find_out",
                                                       "first_90_days") if verdict.get(k)},
                        # The reasons and conditions code chose the verdict on (verdict.py).
                        **({"reasons": (verdict.get("rule") or {}).get("basis"),
                            "conditions": [c.get("text") for c in (verdict.get("rule") or {}).get("conditions") or []]}
                           if isinstance(verdict.get("rule"), dict) else {})},
            # Every distance as words in the founder's unit (`reach.for_writer`).
            "notes": reach.for_writer({key: _notes(value) for key, value in context.items()
                                       if key not in _NOT_NOTES and isinstance(value, dict)}, unit),
            "open_questions": compose.open_questions(context),
            "exhibits": _exhibits(context),
            "parts_to_write": PARTS}


def _exhibits(context: dict) -> dict[str, list[str]]:
    """What the report prints after the author's text in each part, by the name a reader
    sees: the sections that keep a table of their own (document._by_one_author), and the
    figures. The first version pointed readers at a "market size table" no report had."""
    from . import document
    from .analysis import economics, registry

    out: dict[str, list[str]] = {}
    for part, _, keys in document.PARTS:
        if part not in PARTS:
            continue
        names = [document._label(key) for key in keys if key in registry.ANALYSIS
                 and isinstance((context.get(key) or {}).get("data"), dict) and context[key]["data"]]
        if part == "your_business" and economics.figures(context).get("figures"):
            names.insert(0, "The numbers")
        out[part] = names
    return out


def _figure(figure: dict) -> dict:
    """A figure as the author is given it. A share is held as a fraction (1.7647 of
    capacity) and read as a percent: handed only the fraction, the first author wrote
    "1.7647 times the yearly capacity"."""
    out = {k: figure.get(k) for k in ("label", "value", "unit", "formula")}
    if figure.get("unit") == "fraction" and isinstance(figure.get("value"), (int, float)):
        out["as_percent"] = round(figure["value"] * 100, 1)
    return out


def _plain(text: str) -> str:
    """The text with the marks the printed report refuses taken out of it."""
    return " ".join(str(text).replace("—", ", ").replace("–", ", ").replace(" ,", ",").split(" ")).strip()


def parse(raw: Any, ask: dict, allowed: number_guard.Allowed, rivals: "rival_prices.Check | None",
          *, lenient: bool = False, parts: tuple[str, ...] = tuple(PARTS)) -> dict:
    """The author's parts, each held to the verdict's rules. Strict, a part that breaks one
    raises ValueError naming what to fix; lenient, its failing sentences are left out and
    a part with too little left is dropped (the report then shows that part's sections).
    `parts` are the parts asked for: all of them, or those a rewrite was asked for."""
    given = raw.get("parts") if isinstance(raw, dict) else None
    if not isinstance(given, dict):
        raise ValueError('the answer needs "parts", an object with a text for each part')
    out: dict[str, str] = {}
    left_out = 0
    # The verdict code chose (verdict.py): the author names no other.
    said = str(((ask.get("verdict") or {}) if isinstance(ask, dict) else {}).get("verdict") or "")
    outcome = said if said in compose.VERDICTS else None
    for part in parts:
        paragraphs = [_plain(p) for p in str(given.get(part) or "").split("\n\n") if p.strip()]
        text = "\n\n".join(paragraphs)
        if not text:
            if lenient:
                continue
            raise ValueError(f'the part "{part}" is missing')
        if len(text.split()) > MAX_WORDS:
            if not lenient:
                raise ValueError(f'the part "{part}" is {len(text.split())} words; no more than 350')
            paragraphs = paragraphs[:3]
        if lenient:
            kept = [compose._kept(p, allowed, rivals, outcome) for p in paragraphs]
            before = sum(len(number_guard.sentences(p)) for p in paragraphs)
            text = "\n\n".join(p for p in kept if p)
            left_out += before - sum(len(number_guard.sentences(p)) for p in kept if p)
            if len(text.split()) < MIN_WORDS:
                continue
        else:
            for paragraph in paragraphs:
                compose._checked(f'part "{part}"', paragraph, allowed, rivals, outcome)
        out[part] = text
    if not out:
        raise ValueError("no part of the answer could be used")
    return {"parts": out, **({"sentences_left_out": left_out} if left_out else {})}


def _rules(context: dict, ask: dict) -> tuple[number_guard.Allowed, rival_prices.Check]:
    """The numbers the author may write and the rivals' published prices, from its brief."""
    shares = {f["value"] * 100 for f in ask["worked_out_figures"]
              if isinstance(f.get("value"), (int, float)) and (0 < f["value"] < 1 or f.get("unit") == "fraction")}
    founder = number_guard.values_in(ask["founder_answers"])
    allowed = number_guard.Allowed(number_guard.given_by(ask) | shares, founder)
    return allowed, rival_prices.Check(context, founder | number_guard.given_by(ask["worked_out_figures"]) | shares)


def produce(context: dict, *, model: Callable[..., dict] | None = None) -> dict:
    """The body by one author, or an empty envelope saying why; never an exception."""
    ask = payload(context)
    allowed, rivals = _rules(context, ask)
    writer = model or compose._model()
    problem, last, rejections = None, None, []
    for attempt in range(1, ATTEMPTS + 1):
        body = ask if problem is None else {**ask, "previous_answer_rejected": problem}
        try:
            raw = writer(system=_SYSTEM, user=json.dumps(body, ensure_ascii=False, default=str))
        except Exception as exc:                              # noqa: BLE001
            run_files.note_exception("author call", exc)
            rejections.append(f"attempt {attempt}: {type(exc).__name__}")
            run_files.append("author.jsonl", {"attempt": attempt, "outcome": "failed", "reason": type(exc).__name__})
            continue
        last = raw if isinstance(raw, dict) else None
        try:
            data = parse(raw, ask, allowed, rivals)
        except (ValueError, KeyError, TypeError) as exc:
            problem = str(exc)
            rejections.append(f"attempt {attempt}: {problem}"[:400])
            run_files.append("author.jsonl", {"attempt": attempt, "outcome": "rejected", "reason": problem, "answer": raw})
            continue
        run_files.append("author.jsonl", {"attempt": attempt, "outcome": "accepted", "reason": "", "answer": raw})
        return _envelope({"available": True, **data, "written_by": getattr(writer, "model_name", None),
                          **({"rejections": rejections} if rejections else {})})
    if last is not None:
        try:
            data = parse(last, ask, allowed, rivals, lenient=True)
            run_files.append("author.jsonl", {"attempt": ATTEMPTS, "outcome": "salvaged", "reason": problem or ""})
            return _envelope({"available": True, **data, "salvaged": problem, "rejections": rejections,
                              "written_by": getattr(writer, "model_name", None)})
        except (ValueError, KeyError, TypeError) as exc:
            rejections.append(f"nothing to salvage: {exc}"[:400])
    _log.warning("the author pass gave no usable answer: %s", rejections[-1:] or "no answer")
    return _envelope({"available": False, "reason": "no usable answer", "rejections": rejections})


def _envelope(data: dict) -> dict:
    return {"title": LABEL, "narrative": "", "findings": [], "assumptions": [], "uncertainties": [],
            "metrics": {}, "data": data}


def validate(value: Any) -> None:
    if not isinstance(value, dict) or not isinstance(value.get("data"), dict):
        raise ValueError("the author's section needs its data")
    data = value["data"]
    if not isinstance(data.get("available"), bool):
        raise ValueError("the author's section must say whether it is available")
    if data["available"] and not (isinstance(data.get("parts"), dict) and data["parts"]):
        raise ValueError("an available body needs its parts")


def chosen() -> Callable[..., dict] | None:
    """The model for this pass, on the composing model; none where it is switched off
    (TREADLE_AUTHOR=0, off, false or no). On by default since phase 2 (2026-12-12): the
    sections' prose is the author's notes, and a report without it reads from notes."""
    return None if os.environ.get("TREADLE_AUTHOR", "").strip().lower() in OFF else compose._model()


def added(report: Any, model: Callable[..., dict] | None,
          reader: Callable[..., dict] | None = None) -> Any:
    """The report with its body written by one author, from the notes as the last check
    left them; then, where there is a `reader`, that text read once against what the author
    was given. The report unchanged when there is no model, and when the report printed
    before the author's text and would not with it: an author never costs a founder the
    report."""
    from . import audit

    result = getattr(report, "result", None)
    if model is None or not isinstance(result, dict):
        return report
    context = {key: value for key, value in result.items() if key != KEY}
    body = produce(context, model=model)
    record: dict = {"available": bool(parts_of({KEY: body}))}
    if record["available"] and reader is not None:
        try:
            parts, checked = _checked(context, body["data"]["parts"], model, reader)
        except Exception as exc:                                  # noqa: BLE001
            # Never the reason a founder loses the report. Text the check broke on is not
            # shipped: the parts read from their sections. (A reading that fails without
            # breaking strikes nothing, as the notes' own check does, and says so in
            # check.ok.)
            run_files.note_exception("author check", exc)
            parts, checked = {}, {"check_failed": type(exc).__name__}
        record = {**record, **checked, "available": bool(parts)}
        why = ("the last check could not finish reading it" if "check_failed" in checked
               else "every part was struck by the last check")
        body = (_envelope({**body["data"], "parts": parts}) if parts else
                _envelope({"available": False, "reason": why}))
    execution = {**(getattr(report, "execution", None) or {})}
    after = dataclasses.replace(report, result={**context, KEY: body}, execution={**execution, KEY: record})
    if record["available"] and not audit._prints(after) and audit._prints(report):
        _log.warning("the author's text was left out: the report would not print with it")
        return dataclasses.replace(report, execution={**execution, KEY: {**record, "withheld": True}})
    return after


def parts_of(result: dict) -> dict[str, str]:
    """The author's text by part, for the report's layout; empty when there is none."""
    data = ((result or {}).get(KEY) or {}).get("data") or {}
    parts = data.get("parts") if data.get("available") else None
    return {str(k): str(v) for k, v in parts.items() if k in PARTS and str(v).strip()} if isinstance(parts, dict) else {}


def _section(parts: dict[str, str]) -> dict:
    return {"title": LABEL, "data": {"parts": parts}}


def _checked(context: dict, parts: dict[str, str], model: Callable[..., dict],
             reader: Callable[..., dict]) -> tuple[dict[str, str], dict]:
    """The author's parts after the last check, and the record of it.

    One reading against exactly what the author was given. What it strikes goes back to the
    author once, with every reason each sentence was struck; the rewrite, held to the
    author's own rules, is read once more. Then every sentence either reading struck is
    deleted, wherever it stands, so a struck sentence kept word for word in a rewrite still
    goes. The strategy labels are found again on the text finally chosen, in their own part
    only: a rewrite that drops the label keeps the rest of its sentence. A rewritten part
    stands only where it is no worse than the first text with its cuts. Unread (the second
    reading failed), it is not shipped. A part struck in every sentence is dropped, and so
    is one the cuts leave too short that was not written short; a dropped part reads from
    its sections."""
    from . import audit

    brief = payload(context)
    read, failed = audit.read_against(_section(parts), brief, reader)
    struck = {part: _struck(part, text, read) for part, text in parts.items()}
    struck = {part: found for part, found in struck.items() if found}
    record: dict = {"check": _reading(audit.reading(read, failed)), **_labels_record(parts)}
    readings, final = read, dict(parts)
    if struck:
        rewritten, record["rewrite"] = _rewrite(context, brief, parts, struck, model)
        if rewritten:
            candidate = {**parts, **rewritten}
            read_again, failed_again = audit.read_against(_section(candidate), brief, reader)
            record["recheck"] = {**_reading(audit.reading(read_again, failed_again)),
                                 **_labels_record(rewritten)}
            readings = read + read_again
            restored = [part for part, text in rewritten.items()
                        if failed_again or not _no_worse(part, text, parts[part], readings)]
            final.update({part: text for part, text in rewritten.items() if part not in restored})
            record["rewrite"] = {**record["rewrite"], "restored": restored}
    kept, removed, dropped = {}, 0, []
    for part, text in final.items():
        cut, gone, stays = _cut(text, readings + _labelled(part, text))
        if not stays:
            dropped.append(part)
            continue
        kept[part] = cut
        removed += gone
    return kept, {**record, "removed": removed, **({"parts_dropped": dropped} if dropped else {})}


def _labelled(part: str, text: str) -> list[dict]:
    """A finding for each sentence of a LABELLED part that carries a label code does not
    derive, in the check's own form; none for any other part."""
    from . import audit
    from .analysis import labels

    if part not in LABELLED:
        return []
    return [{"quote": sentence.strip(), "kind": "label",
             "why": f"it says {', '.join(said)}, which nothing in this report measures"}
            for line in text.split("\n") for sentence in audit._sentences(line)
            if (said := labels.found(sentence))]


def _labels_record(parts: dict[str, str]) -> dict:
    """The sentences the labels' pattern found, by part, so a run record shows what it
    caught (and what it caught wrongly)."""
    found = {part: [f["quote"][:240] for f in _labelled(part, text)] for part, text in parts.items()}
    found = {part: quotes for part, quotes in found.items() if quotes}
    return {"labelled": found} if found else {}


def _struck(part: str, text: str, readings: list[dict]) -> list[tuple[str, dict]]:
    """A part's struck sentences, each with the finding that struck it; a sentence struck
    for two reasons (the check's and a label) is given once for each, so the rewrite is
    told both."""
    from . import audit

    return audit.struck_in(text, readings) + audit.struck_in(text, _labelled(part, text))


def _reading(record: dict) -> dict:
    """A reading's record without a count of its own cuts: what is deleted is decided after
    both readings, and recorded once, as "removed"."""
    return {k: v for k, v in record.items() if k not in ("removed", "unresolved")}


def _cut(text: str, findings: list[dict]) -> tuple[str, int, bool]:
    """A part without its struck sentences, how many went, and whether it stands: not when
    every sentence was struck, nor when the cuts leave it under MIN_WORDS where it was
    written longer (a part written short, where there was little to say, may stay short)."""
    from . import audit

    cut, gone, whole = audit.without_struck(text, findings)
    cut = "\n\n".join(p.strip() for p in cut.split("\n\n") if p.strip())
    thin = gone and len(cut.split()) < MIN_WORDS <= len(text.split())
    return cut, gone, not (whole or thin)


def _no_worse(part: str, rewrite: str, written: str, readings: list[dict]) -> bool:
    """Whether a rewrite is no worse than its first text, each cut as it would be if chosen:
    by what both readings struck and the labels found in it. Where only one of them would
    still stand after its cuts, that one; otherwise the one with no more sentences struck."""
    def judged(text: str) -> tuple[bool, int]:
        _, _, stands = _cut(text, readings + _labelled(part, text))
        return stands, len({sentence for sentence, _ in _struck(part, text, readings)})

    (stands, struck), (first_stands, first_struck) = judged(rewrite), judged(written)
    if stands != first_stands:
        return stands
    return struck <= first_struck


def _long_enough(rewrite: str, written: str) -> None:
    """A rewrite the check can read, and not cut short: under 50 characters the check reads
    nothing (audit._MIN_CHARS), and under MIN_WORDS where the part was written longer it
    is not what the part was for."""
    from . import audit

    if len(rewrite) < audit._MIN_CHARS or len(rewrite.split()) < MIN_WORDS <= len(written.split()):
        raise ValueError(f"the rewrite is {len(rewrite.split())} words, too short to stand for the part")


def _rewrite(context: dict, brief: dict, parts: dict[str, str],
             struck: dict[str, list[tuple[str, dict]]], model: Callable[..., dict]) -> tuple[dict[str, str], dict]:
    """The parts the author wrote again, each accepted only if it passes the author's own
    rules, and the record of the ask. One call; a failed call rewrites nothing."""
    allowed, rivals = _rules(context, brief)
    asked = {**brief,
             "parts_to_write": {part: PARTS[part] for part in struck},
             "your_text": {part: parts[part] for part in struck},
             # The rest of the text as it stands: a sentence struck as contradicting another
             # can only be put right with the other in view.
             "other_parts": {part: text for part, text in parts.items() if part not in struck},
             "struck": [{"part": part, "sentence": sentence, "kind": finding.get("kind"),
                         "why": finding.get("why"), "rule": STRUCK_BECAUSE.get(finding.get("kind"), "")}
                        for part, found in struck.items() for sentence, finding in found]}
    record: dict = {"asked": sorted(struck), "accepted": [], "refused": {}}
    try:
        raw = model(system=_REWRITE, user=json.dumps(asked, ensure_ascii=False, default=str))
    except Exception as exc:                                      # noqa: BLE001
        run_files.note_exception("author rewrite", exc)
        run_files.append("author.jsonl", {"attempt": "rewrite", "outcome": "failed", "reason": type(exc).__name__})
        return {}, {**record, "failed": type(exc).__name__}
    given = raw.get("parts") if isinstance(raw, dict) else None
    out: dict[str, str] = {}
    for part in struck:
        try:
            text = parse({"parts": {part: (given or {}).get(part)}}, brief, allowed, rivals,
                         parts=(part,))["parts"][part]
            _long_enough(text, parts[part])
            out[part] = text
            record["accepted"].append(part)
        except (ValueError, KeyError, TypeError) as exc:
            record["refused"][part] = str(exc)[:300]
    run_files.append("author.jsonl", {"attempt": "rewrite", "outcome": "accepted" if out else "refused",
                                      "reason": "; ".join(record["refused"].values()), "answer": raw})
    return out, record
