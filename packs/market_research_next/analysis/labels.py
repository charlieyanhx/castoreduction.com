"""Labels the strategy sections' prose may not print, because code never derives them.

Step 9 (docs/treadle/STEP9_DESIGN_2026-12-11.md): the five forces are shown as measured
drivers, with no High, Medium or Low, no profit potential and no governing force; no generic
strategy is picked; no market is called fragmented or concentrated. The tables follow from
code, but a section's narrative and findings are still written by a model until the one
author writes them (phase 2), and a writer told the old frame reaches for its words. Here
is the check: an answer that uses one is asked again once with the reason, and a sentence
still carrying one is taken out, never failing the section.

A shape check, not a list of businesses: every pattern is a rating word next to a force, a
force with a rating after it, or a framework's verdict by its name. Left alone: Porter's
own sub-factor names ("High exit barriers"), a place name ("High Street"), and a sentence
that says the thing is not measured.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

from .structure import SUBFACTORS

_RATING = (r"(?:high|higher|highest|medium|moderate|low|lower|lowest|strong|stronger|weak|weaker|"
           r"intense|fierce|limited|significant|considerable|substantial|minimal|negligible|"
           r"modest|severe|heavy|easy|hard|difficult|tough|stiff)")
#: A force by its name. "Power" and "entry" alone name too much else ("power costs", "the
#: entry price"): power needs its holder, and entry is a force only as a subject on its own.
_FORCE = (r"(?:threats?|rivalry|competition|competitive\s+(?:pressure|intensity)|barriers?|"
          r"(?:bargaining|buyer|buyers'|supplier|suppliers'|market|pricing)\s+power|substitution|"
          r"entry|entering\s+the\s+(?:market|trade))")
#: What may stand between a force and its verb: a phrase saying what it is of or among
#: ("of new entrants", "among the many cafes, including Brindle Beans,"), or another force
#: word ("entry barriers"). Any other noun there is the real subject ("entry costs").
_GAP = (rf"(?:\s+{_FORCE})?(?:,?\s+(?:of|from|to|for|among|between|in|here|there|facing|against)"
        r"(?:,?\s+[\w'&-]+){0,8}?,?)?")
#: What a force word is often followed by in a sentence that measures, not rates.
_NOT_A_RATING = r"(?!\s+(?:data|figures?|information|research|analysis|counts?|list)\b)"
#: A rating word that describes a thing's kind, not a force's level ("high quality").
_NOT_A_QUALITY = r"(?!\s+(?:quality|standards?|end|grade|value|street))"
#: What a sub-factor's name is replaced by before the check: a name is not a rating, but a
#: name rated is.
_FACTOR_TOKEN = "subfactorname"
_VERB = (r"(?:is|are|was|were|remains?|seems?|looks?|appears?|stays?|"
         r"(?:will|would|could|may|might|can|is\s+likely\s+to)\s+be)")
_DEGREE = r"(?:(?:very|fairly|quite|relatively|rather|comparatively|extremely|highly)\s+)?"
FORCED = re.compile(
    # "high rivalry", "low barriers to entry", "moderate to high threat"
    rf"\b{_RATING}(?:\s+(?:to\s+{_RATING}|level\s+of|degree\s+of))?\s+(?:[\w-]+\s+)?{_FORCE}\b{_NOT_A_RATING}"
    r"|\blittle\s+(?:competition|rivalry)\b"
    # "rivalry is high", "the threat of new entrants is significant", "barriers remain fairly low"
    rf"|\b{_FORCE}{_GAP}\s+{_VERB}\s+{_DEGREE}{_RATING}\b{_NOT_A_QUALITY}"
    # a sub-factor rated by name: "switching costs are high"
    rf"|\b{_FACTOR_TOKEN}\s+{_VERB}\s+{_DEGREE}{_RATING}\b{_NOT_A_QUALITY}"
    # the old tables: "Rivalry: High"
    rf"|\b{_FORCE}\s*:\s*{_RATING}\b"
    r"|\bprofit\s+potential\b|\bgoverning\s+forces?\b"
    r"|\bcost\s+leadership\b|\bstuck\s+in\s+the\s+middle\b"
    r"|\b(?:focus|differentiation|generic)\s+strateg(?:y|ies)\b"
    # a verdict on the market as a whole
    r"|\b(?:markets?|industry|industries|trades?|sectors?|fields?|competition)(?:\s+[\w'-]+){0,4}?\s+"
    rf"{_VERB}\s+{_DEGREE}(?:un)?(?:attractive|concentrated|fragmented|saturated|consolidated|crowded|"
    r"commoditi[sz]ed)\b"
    r"|\b(?:highly\s+)?(?:un)?(?:attractive|concentrated|fragmented|saturated|consolidated|"
    r"commoditi[sz]ed)\s+(?:markets?|industry|industries|trades?|sectors?|fields?)\b"
    r"|\b(?:a|an|the|near|local)\s+(?:monopoly|duopoly)\b|\bmonopolistic\b|\bduopolies\b"
    r"|\bwinner[\s-]takes?[\s-]all\b",
    re.I)
#: A label that a "not measured" governs may be named: "Whether rivalry is high is not
#: measured." Only in its own clause: "Rivalry is high, though buyer power is not measured"
#: still rates rivalry.
_SAID_UNMEASURED = re.compile(r"^\W*(?:is|are|was|were)?\s*not\s+(?:measured|known|assessed|counted|rated)\b",
                              re.I)
_CLAUSE_END = re.compile(r"[,;:]|\b(?:but|though|although|while|whereas|and)\b", re.I)
#: A rating word that is the first of a proper name ("High Street", "Low Fell").
_PROPER = re.compile(r"\b(?:High|Low|Strong|Weak|Heavy|Easy|Hard)\s+(?=[A-Z][a-z])")
_NAMES = re.compile("|".join(re.escape(f) for factors in SUBFACTORS.values() for f in factors), re.I)
#: Where a sentence ends. Not after a short abbreviation ("approx.", "e.g.", "St.").
_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(“])")
_ABBREVIATION = re.compile(r"(?:\b(?:approx|e\.g|i\.e|vs|Mr|Mrs|Ms|Dr|St)\.)$", re.I)
#: The fields of an answer a founder reads as prose. Not a narrative: no strategy section asks
#: for one since phase 2, and one sent anyway is not printed, so it costs no re-ask.
PROSE_FIELDS = ("findings", "assumptions", "uncertainties")


def sentences(text: str) -> list[str]:
    """A text in sentences, not broken after a short abbreviation."""
    out: list[str] = []
    for piece in _END.split(text.strip()):
        if out and _ABBREVIATION.search(out[-1]):
            out[-1] += " " + piece
        else:
            out.append(piece)
    return [s for s in out if s]


def _masked(sentence: str) -> str:
    return _PROPER.sub("", _NAMES.sub(_FACTOR_TOKEN, sentence))


def _governed(sentence: str, end: int) -> bool:
    """Whether the words right after a label say it is not measured, in the same clause."""
    return bool(_SAID_UNMEASURED.search(_CLAUSE_END.split(sentence[end:], maxsplit=1)[0]))


def found(text: Any) -> list[str]:
    """Each forced label in a text, as written, sentence by sentence."""
    if not isinstance(text, str):
        return []
    out = []
    for sentence in sentences(text):
        masked = _masked(sentence)
        out += [m.group(0) for m in FORCED.finditer(masked) if not _governed(masked, m.end())]
    return out


def _texts(answer: Mapping[str, Any], fields: Iterable[str]) -> list[str]:
    out = []
    for field in fields:
        value = answer.get(field)
        out += [v for v in value if isinstance(v, str)] if isinstance(value, list) else \
            [value] if isinstance(value, str) else []
    implications = answer.get("implications")
    for item in implications if isinstance(implications, list) else []:
        text = item.get("text") if isinstance(item, dict) else item
        out += [text] if isinstance(text, str) else []
    return out


def problem(answer: Mapping[str, Any], fields: Iterable[str] = PROSE_FIELDS) -> str | None:
    """The re-ask message for prose that prints a label code did not derive; None when clean.
    Reads the prose fields and any implications' text."""
    if not isinstance(answer, Mapping):
        return None
    labels = sorted({label.lower() for text in _texts(answer, fields) for label in found(text)})
    if not labels:
        return None
    return ("the prose rates a force or names a strategy or market label that this report does "
            f"not measure ({'; '.join(labels)}); say what the measured drivers show instead, "
            "or that a driver is not measured")


def strip(text: str) -> str:
    """The text without the sentences that carry a forced label."""
    return " ".join(s for s in sentences(text) if not found(s)).strip()


def stripped(items: Iterable[str]) -> list[str]:
    """A list of prose items, each without its forced sentences; an item left empty goes."""
    return [t for t in (strip(item) for item in items if isinstance(item, str)) if t]
