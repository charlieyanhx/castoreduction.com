"""The report as a founder reads it: the template's parts, in order, with every gap in one place.

Added 2026-11-20. The page used to follow the engine's order (key figures, summary,
positioning, personas, simulated perspectives, market size...), printed each section's own
"Uncertainties" where it stood, and showed "n/a" 111 times across fourteen reports. Here the
sections are arranged into the template's parts, a section's open questions are gathered
into "What we don't know yet", and every figure carries a label saying whose it is.

This builds data, not HTML: render.py draws it, and a composing pass or another formatter
can take the same structure.
"""
from __future__ import annotations

import re
from typing import Any

from treadle.run import Report

from . import FULL_ORDER
from .analysis import registry as analysis_registry
from .analysis import strategy_legacy
from .prep import REPORT_SECTIONS

#: The template's parts, in the order a founder reads them, and the sections in each.
PARTS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("short_answer", "Executive summary", ("summary",)),
    ("your_business", "The business on paper", ("revenue",)),
    ("customers", "Customers", ("target_personas", "customer_voice", "community_discovery")),
    ("competition", "Competition",
     ("competitive_landscape", "competitor_count", "pricing", "differentiators")),
    ("size", "Market size", ("market_size", "sizing")),
    ("win", "Strategy", ("positioning", "generic_strategy", "five_forces", "analog_markets")),
    ("launch", "Launch plan", ("go_to_market",)),
    ("unknowns", "Open questions", ()),
    ("appendix", "Appendix", ("multi_perspective",)),
)
#: Section headings in plain words, with the framework's own name after them: a founder
#: or adviser looks for "Porter's five forces" or "the 4 Ps" by name (2026-11-20).
PLAIN_TITLES = {
    "summary": "In brief",
    "revenue": "Revenue and break-even",
    "five_forces": "Pressures in this market (Porter's five forces)",
    "generic_strategy": "Price and difference (where the business sits against rivals)",
    "positioning": "Positioning statement",
    "sizing": "Sizing the market",
    "analog_markets": "Lessons from similar markets (analog markets)",
    "multi_perspective": "Three points of view (simulated, not evidence)",
    "competitor_count": "Rivals nearby",
    "community_discovery": "Where customers talk",
    "go_to_market": "The 4 Ps: product, price, place and promotion",
    # Step 9: a persona is a hypothesis, not evidence (Chapman and Milham 2006), and says so.
    "target_personas": "Target customers (personas, hypotheses not yet tested)",
}
#: What each label on a figure means, shown once at the top of the report.
LEGEND = (("Founder", "from the founder's answers, not independently checked"),
          ("Worked out", "calculated from the founder's figures"),
          ("Sourced", "from a published source, linked"),
          ("Estimate", "our assumption where no source exists, with the reason"),
          ("Evidence grade", "High, Moderate, Low or Very low: how far a claim about the market can "
                             "rest on its source, worked out from where it came from"))
#: Kinds of gap, as the reader sees them.
GAP_KINDS = {
    "open": "Open question",
    "no_source": "No published figure",
    "unfinished": "Research did not finish",
    "your_answers": "Not in the founder's answers",
    "check": "Unresolved check",
}


def _label(key: str) -> str:
    if key in PLAIN_TITLES:
        return PLAIN_TITLES[key]
    if key in analysis_registry.ANALYSIS:
        return analysis_registry.label(key)
    return REPORT_SECTIONS.get(key, {}).get("label", key.replace("_", " ").capitalize())


def _part_of(key: str) -> str:
    """The part a section sits in; for the appendix, the section itself, since
    "Appendix" tells the reader nothing about what a question affects."""
    title = next((title for _, title, keys in PARTS if key in keys), "Appendix")
    return _label(key) if title == "Appendix" else title


def _texts(values: Any) -> list[str]:
    """Section texts once each, an em dash a writer slipped in read as a comma (the writers
    are told not to use one; on 2026-11-23 an open question still carried one)."""
    return list(dict.fromkeys(_no_dash(str(v).strip()) for v in values or [] if str(v).strip()))


def _no_dash(text: str) -> str:
    return re.sub(r"\s*\u2014\s*", ", ", text)


def _engine_note(text: str) -> bool:
    """A note the engine wrote about its own pass, which is not the founder's question."""
    from .analysis.analog_markets import UNVERIFIED_SHARING
    from .analysis.community_discovery import ARCHIVE_FAILED
    from .business_object.integration import ENGINE_NOTE_STARTS
    from .business_object.readiness import ENGINE_NOTES

    return (text in ENGINE_NOTES or text in (UNVERIFIED_SHARING, strategy_legacy.ANALOG_UNVERIFIED_SHARING,
                                             ARCHIVE_FAILED)
            or text.startswith(ENGINE_NOTE_STARTS))


def _rival_check(result: dict) -> "rival_prices.Check":
    """The last rival-price check, over every section at once. The writers mostly never
    see the pricing section (competitive landscape runs before it; the strategy sections
    are written elsewhere), so on 2026-11-20's fresh runs no sentence was checked there."""
    from .analysis import economics, number_guard, rival_prices

    prep = result.get("prep") if isinstance(result.get("prep"), dict) else {}
    founder = number_guard.values_in((prep.get("venture") or {}).get("customer_inputs"))
    try:
        figures = number_guard.given_by([f.get("value") for f in
                                         economics.figures(result).get("figures") or []])
    except Exception:  # the check still runs on the founder's own figures
        figures = set()
    shares = {v * 100 for v in figures if 0 < v < 1}
    return rival_prices.Check(result, founder | figures | shares)


def _section_block(key: str, block: dict, verdict: dict,
                   rivals: "rival_prices.Check | None" = None, grid: list | None = None) -> dict:
    """One section as the reader sees it; its open questions go to the gaps, not here."""
    if not isinstance(block, dict):
        from .render import plain_reason
        return {"key": key, "title": _label(key), "missing": plain_reason(verdict.get("reason"))}
    if rivals is not None and key != "pricing":
        block, _ = rivals.strip(block)
    data = block.get("data") if isinstance(block.get("data"), dict) else None
    title = _label(key)
    if key == "sizing":
        from .analysis import sizing
        # A sizing stored before 2026-12-08 holds a winnable figure, and its heading says so.
        title = sizing.STORED_TITLE if sizing.is_stored(data) else title
    elif data is not None and key in strategy_legacy.STORED_TITLES and not strategy_legacy.is_current(data):
        # A strategy section stored before step 9 holds a picked strategy: its old heading.
        title = strategy_legacy.STORED_TITLES[key]
    shown = _in_table(key, data)
    narrative = str(block.get("narrative") or "")
    return {"key": key, "title": title, "narrative": "" if shown(narrative) else narrative,
            "data": data if key in analysis_registry.ANALYSIS else None,
            "findings": [f for f in _texts(block.get("findings")) if not shown(f)],
            "assumptions": _texts(block.get("assumptions")),
            "cautions": _texts(block.get("cautions")),
            # How close each rival is, a row each (analysis/rivals.py); empty for a report
            # stored before the grades.
            **({"rivals": grid} if grid and key == "competitive_landscape" else {})}


def _in_table(key: str, data: dict | None):
    """Whether a text is one the section's own table already prints. Since phase 2 a
    section's findings can be the very words code wrote into its table (the price and
    difference section has no model at all), and a part read from its sections printed
    each of them twice."""
    from html import escape

    try:
        html = analysis_registry.module(key).render_data(data) if key in analysis_registry.ANALYSIS and data else ""
    except Exception as exc:  # a table that cannot be drawn here is drawn, or refused, by the layout
        from treadle import run_files

        run_files.note_exception(f"document: {key} table for the duplicate check", exc)
        html = ""
    return lambda text: bool(html) and bool(text.strip()) and escape(text.strip()) in html


def _planned(report: Report, verdicts: dict) -> list[str]:
    """The sections this report planned, in engine order."""
    return [key for key in FULL_ORDER
            if key not in analysis_registry.ANALYSIS or key in report.result or key in verdicts]


def gaps(report: Report) -> list[dict]:
    """Everything the report could not establish, once each, with what it affects.

    From each section's uncertainties (less the money cautions, shown with the figures),
    sections that did not finish, details missing from the founder's answers, and checks
    the review could not settle."""
    from .render import plain_finding, plain_reason

    verdicts = {v["key"]: v for v in (report.sections or {}).get("sections", [])}
    found: list[dict] = []
    seen: set[str] = set()

    def add(what: str, key: str | None, kind: str) -> None:
        text = what.strip()
        if text and text.casefold() not in seen:
            seen.add(text.casefold())
            found.append({"what": text, "affects": _part_of(key) if key else "The whole report",
                          "kind": kind})

    for key in _planned(report, verdicts):
        block = report.result.get(key)
        if not isinstance(block, dict):
            add(f"{_label(key)}: {plain_reason(verdicts.get(key, {}).get('reason'))}", key,
                "unfinished")
            continue
        cautions = set(_texts(block.get("cautions")))
        kind = "no_source" if key in ("sizing", "market_size") else "open"
        for text in _texts(block.get("uncertainties")):
            if text not in cautions and not _engine_note(text):
                add(text, key, kind)
    prep = report.result.get("prep") or {}
    business = prep.get("business_context") if isinstance(prep.get("business_context"), dict) else {}
    for text in _texts(business.get("limitations") or prep.get("limitations")):
        if not _engine_note(text):
            add(text, None, "your_answers")
    readiness = ((business.get("readiness") or {}).get("sections") or {})
    for key, needs in readiness.items():
        for item in (needs or {}).get("missing_requirements") or []:
            if isinstance(item, dict) and item.get("question"):
                add(str(item["question"]), key, "your_answers")
    attrs = (prep.get("venture") or {}).get("attributes") or {}
    for name, item in attrs.items():
        if isinstance(item, dict) and item.get("basis") == "unknown":
            add(f"The {name.replace('_', ' ')} was not in the founder's answers.", None, "your_answers")
    for issue in (report.execution or {}).get("issues", []) or []:
        add(plain_finding(str(issue.get("message") or "")), None, "check")
    return found


#: Words that say nothing about what a question asks.
_QUESTION_WORDS = frozenset("""a an and are as at be by can could do does each exact for from has have how
in into is it its long make of on or over per rather remain remains specific than that the their there
these this to unstated unverified using what whether which while will with within without would""".split())
#: Two questions are the same when the shorter shares this much of its content with the other.
_SAME_QUESTION = 0.75
_MIN_WORDS = 4


def _content_words(text: str) -> frozenset[str]:
    words = (w.rstrip("s") for w in re.findall(r"[a-z]+", text.lower()))
    return frozenset(w for w in words if len(w) > 2 and w not in _QUESTION_WORDS)


def merge_similar(found: list[dict]) -> list[dict]:
    """One question once, however many sections asked it in their own words.

    The 2026-11-20 beta asked what makes a clinic "small" five ways in one report. Two
    questions are the same when the shorter one's content words mostly appear in the other;
    the wording with a recommended step is kept, in the place the first one stood."""
    kept: list[dict] = []
    words: list[frozenset[str]] = []
    for gap in found:
        mine = _content_words(gap["what"])
        same = next((i for i, theirs in enumerate(words)
                     if min(len(mine), len(theirs)) >= _MIN_WORDS
                     and len(mine & theirs) / min(len(mine), len(theirs)) >= _SAME_QUESTION), None)
        if same is None:
            kept.append(gap)
            words.append(mine)
        elif gap.get("how") and not kept[same].get("how"):
            kept[same] = gap
            words[same] = mine
    return kept


def build(report: Report) -> dict:
    """The report in the template's order: its parts, the legend and the gaps."""
    verdicts = {v["key"]: v for v in (report.sections or {}).get("sections", [])}
    planned = _planned(report, verdicts)
    placed = {key for _, _, keys in PARTS for key in keys}
    rivals = _rival_check(report.result or {})
    from .analysis import rivals as rival_grades
    grid = rival_grades.grid(report.result or {})
    parts = []
    for part_id, title, keys in PARTS:
        wanted = [k for k in keys if k in planned]
        if part_id == "appendix":
            wanted += [k for k in planned if k not in placed]
        parts.append({"id": part_id, "title": title,
                      "sections": [_section_block(k, report.result.get(k), verdicts.get(k, {}),
                                                  rivals, grid) for k in wanted]})
    from . import author
    parts = _by_one_author(parts, author.parts_of(report.result or {}))
    composed = composition(report)
    steps = {k.casefold(): v for k, v in composed["how_to_find_out"].items()}
    found = merge_similar([{**g, "how": steps.get(g["what"].casefold(), "")} for g in gaps(report)])
    return {"title": "Venture research report", "legend": LEGEND, "parts": parts,
            "gaps": found, "complete": bool(report.ok),
            "short_answer": composed["short_answer"], "estimate": composed["estimate"],
            "plan": composed["plan"]}


#: The heading the author's text for a part is set under.
AUTHOR_TITLES = {"short_answer": "In brief", "your_business": "How the numbers stand",
                 "customers": "Who buys, and why", "competition": "Who else, and at what price",
                 "size": "How big the market is", "win": "How to compete", "launch": "What to do first"}


def _by_one_author(parts: list[dict], authored: dict[str, str]) -> list[dict]:
    """The parts with the author's text in place of their sections' own (author.py). A part
    the author wrote opens with that text; its sections keep what code made, their tables,
    charts and money cautions, and lose their own prose and lists, which were the notes the
    author wrote from. A section left with nothing is not shown. A part the author did not
    write reads as it did before."""
    out = []
    for part in parts:
        text = authored.get(part["id"])
        if not text or not part["sections"]:
            out.append(part)
            continue
        lead = {"key": f"author_{part['id']}", "title": AUTHOR_TITLES.get(part["id"], part["title"]),
                "narrative": text, "data": None, "findings": [], "assumptions": [], "cautions": []}
        kept = [{**s, "narrative": "", "findings": [], "assumptions": []} for s in part["sections"] if "missing" not in s]
        out.append({**part, "sections": [lead] + [s for s in kept if s.get("data") or s.get("cautions")]})
    return out


def composition(report: Report) -> dict:
    """What the composing pass (compose.py) added: the short answer, the market estimate
    and a step for each unknown; empty when it did not run or had no usable answer."""
    data = ((report.result or {}).get("composition") or {}).get("data") or {}
    if not data.get("available"):
        return {"short_answer": "", "estimate": None, "how_to_find_out": {}, "plan": None}
    return {"short_answer": str(data.get("short_answer") or ""),
            "estimate": data.get("estimate") if isinstance(data.get("estimate"), dict) else None,
            "how_to_find_out": {str(k): str(v) for k, v in
                                (data.get("how_to_find_out") or {}).items()},
            "plan": data.get("first_90_days") if isinstance(data.get("first_90_days"), dict)
            else None}
