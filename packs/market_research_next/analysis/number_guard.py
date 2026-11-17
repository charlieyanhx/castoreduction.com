"""Every number a model writes must come from what it was given.

A writer is handed the founder's answers, the sections before it, the figures code
computed and the pages its research read. A number it writes that is in none of those,
and is no simple arithmetic on the founder's numbers or code's figures, was made up:
"staff resist onboarding over 30 minutes", repeated ten times as evidence, or "an
estimated 10,000 small practices" that gave a second market size (audit, 2026-11-13).

The guard is deliberately narrow about arithmetic. With sums, products and ratios of
every pair of numbers allowed, random numbers of the same size matched 94 to 96% of the
time. So a number passes when it is something the writer was given; a key figure (the
founder's numbers and code's economics) over another period; or one step of arithmetic on
numbers written in the same sentence ("$29.99 for 20 lb is $1.50 a pound"). Measured on
three reports, it flags 3 to 6% of numbers, mostly real inventions; it cannot catch a
wrong value that lands near another real number (26 to 63% of such swaps pass), which is
why key arithmetic is code's (analysis/economics.py), not the writer's. A number matches within its own rounding: "1.3%" is 1.25 to
1.35%. Small counts, list numbers and years are not checked.
"""
from __future__ import annotations

import bisect
import itertools
import json
import re
from typing import Any, Iterable

NUMBER = re.compile(
    r"(?P<cur>[$£€])?\s?(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s?"
    r"(?P<scale>trillion|billion|million|thousand|bn|mn|[TBMK](?![a-z]))?\s?(?P<pct>%|percent)?",
    re.I)
_SCALE = {"t": 1e12, "trillion": 1e12, "b": 1e9, "bn": 1e9, "billion": 1e9, "m": 1e6,
          "mn": 1e6, "million": 1e6, "k": 1e3, "thousand": 1e3}
_YEAR = re.compile(r"^(?:19|20)\d\d$")
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'(*-])")
#: Periods a founder's figure is restated over: a month as a year, a day as a year.
PERIODS = (12, 52, 365, 30, 7, 4.33)
TOLERANCE = 0.012
#: "$4.1K" stands for 4,142: an abbreviated figure is rounded harder.
ROUNDED_TOLERANCE = 0.03
#: Search results are where to look, not what was read: their numbers do not count.
_UNREAD_SOURCES = frozenset({"web_search", "filter_aggregator_domains"})


def _parsed(match: re.Match) -> tuple[float, float, bool]:
    """(value, half a unit in its last written digit, whether it carries a unit)."""
    raw = match.group("num")
    decimals = len(raw.split(".")[1]) if "." in raw else 0
    scale = _SCALE.get((match.group("scale") or "").lower(), 1)
    divisor = 100 if match.group("pct") else 1
    value = float(raw.replace(",", "")) * scale / divisor
    half = 0.5 * 10 ** -decimals * scale / divisor
    return value, half, bool(match.group("cur") or match.group("scale") or match.group("pct"))


def _checked(match: re.Match) -> bool:
    raw = match.group("num")
    value, _, marked = _parsed(match)
    return marked or not (_YEAR.match(raw) or (value <= 12 and value == int(value)))


def numbers(text: str) -> list[tuple[float, str]]:
    """(value, as written) for each number in the text worth checking.

    A year, a list number and a small count ("3 bays", "Year 2") are skipped; a number
    with a currency sign, a scale word or a percent sign is always checked.
    """
    return [(_parsed(m)[0], m.group(0).strip()) for m in NUMBER.finditer(text or "")
            if _checked(m)]


def values_in(value: Any, *, skip_unread: bool = True) -> set[float]:
    """Every number in a JSON value: numeric leaves and numbers written in its text.

    Search-result payloads are skipped: a figure seen only in a snippet was not read.
    """
    out: set[float] = set()
    if isinstance(value, bool) or value is None:
        return out
    if isinstance(value, (int, float)):
        out.add(float(value))
    elif isinstance(value, str):
        for number, _ in numbers(value):
            out.add(number)
        for match in NUMBER.finditer(value):  # also bare small numbers and raw forms
            out.add(float(match.group("num").replace(",", "")))
    elif isinstance(value, dict):
        if skip_unread and value.get("source") in _UNREAD_SOURCES:
            return out
        for item in value.values():
            out |= values_in(item, skip_unread=skip_unread)
    elif isinstance(value, list):
        for item in value:
            out |= values_in(item, skip_unread=skip_unread)
    return out


def derived(keys: Iterable[float]) -> set[float]:
    """Simple arithmetic on the key numbers: periods, and sums, differences, products and
    ratios of two of them."""
    keys = sorted({k for k in keys if k})[:120]
    out = {k * p for k in keys for p in PERIODS} | {k / p for k in keys for p in PERIODS}
    for a, b in itertools.combinations(keys, 2):
        out |= {a + b, abs(a - b), a * b, a / b, b / a}
    return out


class Allowed:
    """The numbers a writer may use: what it was given, and key figures over a period."""

    def __init__(self, given: Iterable[float], keys: Iterable[float] = ()):
        self.keys = sorted({k for k in keys if k})
        periods = ({k * p for k in self.keys for p in PERIODS}
                   | {k / p for k in self.keys for p in PERIODS})
        self._pool = sorted(set(given) | set(self.keys) | periods)

    def __contains__(self, value: float) -> bool:
        return self.has(value, TOLERANCE * abs(value))

    def has(self, value: float, slack: float) -> bool:
        """Whether a given number lies within `slack` of value."""
        if value == 0:
            return True
        at = bisect.bisect_left(self._pool, value - slack)
        return at < len(self._pool) and self._pool[at] <= value + slack


def _slack(value: float, half: float) -> float:
    return max(TOLERANCE * abs(value), half)


def _one_step(value: float, slack: float, here: list[float], keys: list[float]) -> bool:
    """Whether value is one sum, difference, product or ratio of a number in the sentence
    with another number in it, or with a key figure."""
    del keys  # measured 2026-11-13: key figures here let 75% of wrong numbers through
    for a in here:
        for b in here:
            if a is b:
                continue
            for result in (a + b, abs(a - b), a * b, a / b if b else None, b / a if a else None):
                if result is not None and abs(result - value) <= slack:
                    return True
    return False


def untraced(text: str, allowed: Allowed) -> list[str]:
    """The numbers in a text that nothing the writer was given explains, as written."""
    out = []
    for sentence in _SENTENCE.split(text or ""):
        matches = list(NUMBER.finditer(sentence))
        values = [_parsed(m) for m in matches]
        for at, match in enumerate(matches):
            if not _checked(match):
                continue
            value, half, _ = values[at]
            slack = _slack(value, half)
            if allowed.has(value, slack):
                continue
            here = [v for i, (v, _, _) in enumerate(values) if i != at
                    and not _YEAR.match(matches[i].group("num"))]
            if not _one_step(value, slack, here, allowed.keys):
                out.append(match.group(0).strip())
    return list(dict.fromkeys(out))


def section_untraced(section: dict, allowed: Allowed) -> list[str]:
    """Untraced numbers across a section's narrative, findings, assumptions and
    uncertainties."""
    texts = [str(section.get("narrative") or "")]
    for field in ("findings", "assumptions", "uncertainties"):
        texts += [str(item) for item in section.get(field) or []]
    return list(dict.fromkeys(n for text in texts for n in untraced(text, allowed)))


def strip(section: dict, allowed: Allowed) -> tuple[dict, list[str]]:
    """A copy of the section without the sentences that hold untraced numbers, and what
    was removed. Used only after the writer was asked once to fix them itself."""
    removed: list[str] = []

    def keep(text: str) -> str:
        sentences = _SENTENCE.split(text)
        kept = [s for s in sentences if not untraced(s, allowed)]
        removed.extend(s.strip() for s in sentences if s not in kept)
        return " ".join(kept).strip()

    out = {**section, "narrative": keep(str(section.get("narrative") or ""))}
    for field in ("findings", "assumptions", "uncertainties"):
        items = [str(item) for item in section.get(field) or []]
        out[field] = [kept for kept in (keep(item) for item in items) if kept]
    return out, removed


def given_by(*values: Any) -> set[float]:
    """Numbers in everything a writer was handed: its request, as JSON-able values."""
    out: set[float] = set()
    for value in values:
        out |= values_in(json.loads(json.dumps(value, default=str)))
    return out
