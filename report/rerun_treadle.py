"""report/rerun_treadle.py: what a founder can change before re-running a new report.

Three kinds of input, each kept in the workshop's input edits under its own key:

  survey answers     the field name ("geography"); a correction replaces the answer in the
                     survey record the new run reads.
  assumptions        "a:<hash>"; what the report assumed where it had no source, which the
                     founder can correct.
  open questions     "q:<hash>"; what the report could not establish, which the founder can
                     answer.

The hash is of the item's text, so a key still names the same item on the next read, and
an edit whose item has gone (a rewrite never changes these; a code change might) is dropped
rather than sent as an orphan. Corrections and answers reach the new run in its brief, in
the founder's words beside the report's.
"""
from __future__ import annotations

import hashlib

#: Sections whose assumptions are notes on method (how the search was done), written by
#: code, not claims about the business a founder could correct.
_METHOD = frozenset({"community_discovery", "competitor_count", "sizing", "pricing"})
#: Gaps a founder cannot answer: a section that did not finish, a check the review raised.
_UNANSWERABLE = frozenset({"unfinished", "check"})
ASSUMPTION, QUESTION = "a:", "q:"


def key(prefix: str, text: str) -> str:
    return prefix + hashlib.sha1(text.strip().casefold().encode("utf-8")).hexdigest()[:10]


def items(report) -> dict:
    """{"assumptions": [...], "questions": [...]}, each {key, text, part}, questions also
    {how, kind}; in the report's order, the questions with a recommended step first and
    then those the founder's answers left open."""
    from packs.market_research_next import document

    built = document.build(report)
    assumed = []
    for part in built["parts"]:
        for section in part.get("sections") or []:
            if section.get("key") in _METHOD:
                continue
            for text in section.get("assumptions") or []:
                assumed.append({"what": text, "part": part["title"]})
    assumptions = [{"key": key(ASSUMPTION, a["what"]), "text": a["what"], "part": a["part"]}
                   for a in document.merge_similar(assumed)]
    rank = {"open": 2, "no_source": 2, "your_answers": 1}
    gaps = [g for g in built["gaps"] if g.get("kind") not in _UNANSWERABLE]
    gaps = sorted(gaps, key=lambda g: (0 if g.get("how") else rank.get(g.get("kind"), 3)))
    questions = [{"key": key(QUESTION, g["what"]), "text": g["what"], "part": g["affects"],
                  "how": g.get("how") or "", "kind": g.get("kind") or ""} for g in gaps]
    return {"assumptions": assumptions, "questions": questions}


def survey_edits(edits: dict, fields) -> dict:
    """The edits that correct a survey answer."""
    return {f: v for f, v in edits.items() if f in set(fields)}


def brief_additions(edits: dict, found: dict) -> str:
    """The corrected assumptions and the answered questions, for the new run's brief."""
    by_key = {i["key"]: i for kind in ("assumptions", "questions") for i in found[kind]}
    corrected, answered = [], []
    for k, value in edits.items():
        item = by_key.get(k)
        if not item or not str(value).strip():
            continue
        if k.startswith(ASSUMPTION):
            corrected.append(f'({len(corrected) + 1}) The report assumed: "{item["text"]}" '
                             f"The founder: {value.strip()}")
        elif k.startswith(QUESTION):
            answered.append(f'({len(answered) + 1}) The report asked: "{item["text"]}" '
                            f"The founder's answer: {value.strip()}")
    parts = []
    if corrected:
        parts.append("The founder corrected these assumptions of the previous report. Each is "
                     "first-hand knowledge of the business and overrides the assumption: "
                     + " ".join(corrected))
    if answered:
        parts.append("The founder answered these open questions of the previous report. Use "
                     "each answer as a stated fact of the business: " + " ".join(answered))
    return " ".join(parts)
