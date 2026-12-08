"""The house rules, checked on the print document before it is laid out.

Errors stop printing; warnings print anyway. A pack adds its own phrases that must never
reach a reader (engine notes, formulas) through `Rules.forbidden`.
"""
from __future__ import annotations

import dataclasses
import math
import re
from dataclasses import dataclass, field

from .model import (Card, Chart, Columns, Doc, Exhibit, Heading, Items, Notice, Panel, Para, Quote, Ranked,
                    Rating, Steps, Table, Tiles, plain)

#: A whole value that is a placeholder, not an answer. Matched without case except "None":
#: lowercase "none" is an answer ("network effects: none"); "None" is a value that leaked.
PLACEHOLDERS = {"n/a", "null", "nan", "undefined", "tbd"}
LEAKED = {"None", "NaN", "null"}
_PLACEHOLDER_IN_TEXT = re.compile(r"(?<![\w/])(n/a|NaN)(?![\w/])", re.I)
#: "you" on its own, not inside a compound such as do-it-yourself or pick-your-own.
_SECOND = re.compile(r"(?<![\w-])you(?:r|rs|rself|'re|'ve|'ll|'d)?(?![\w-])", re.I)
_QUOTED = re.compile(r"\"[^\"]*\"|“[^”]*”")
#: A number as written, with the "k" a writer puts on thousands: "$15k" is the "$15,000"
#: shown elsewhere. Read as 15, the verdict's own figure "appeared nowhere else in the
#: report" and a finished report was refused its PDF (fourth review, 2026-12-06).
_NUMBER = re.compile(r"(\d[\d,]*(?:\.\d+)?)(k\b)?", re.I)
_TABLE_ROWS_LIMIT = 80


@dataclass(frozen=True)
class Rules:
    #: Phrases a reader must never see, matched case-insensitively.
    forbidden: tuple[str, ...] = ()
    second_person: bool = True
    em_dash: bool = True


@dataclass
class Result:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def numbers(s: str) -> set[float]:
    found = set()
    for n, thousands in _NUMBER.findall(s):
        try:
            found.add(float(n.replace(",", "")) * (1000 if thousands else 1))
        except ValueError:
            pass
    return found


def _texts(block) -> list[str]:
    """Every string a reader sees in a block."""
    if isinstance(block, (Para, Notice, Quote)):
        return [plain(block.runs)]
    if isinstance(block, Heading):
        return [block.text]
    if isinstance(block, Items):
        return [plain(i) for i in block.items]
    if isinstance(block, Card):
        return [block.title] + [plain(i) for i in block.items]
    if isinstance(block, Tiles):
        return [s for tile in block.tiles for s in tile]
    if isinstance(block, Rating):
        return [block.label, block.value, block.headline, block.body, block.footnote_title, block.footnote]
    if isinstance(block, Steps):
        return [block.title] + [s for item in block.items for s in item]
    if isinstance(block, Panel):
        return [block.title] + (_texts(block.body) if isinstance(block.body, Items) else [])
    if isinstance(block, Columns):
        return [s for b in block.blocks for s in _texts(b)]
    if isinstance(block, Exhibit):
        out = [block.title, block.source, block.note]
        body = block.body
        if isinstance(body, Table):
            out += list(body.head) + [g for _, g in body.groups]
            out += [c if isinstance(c, str) else f"{c.label} {c.text}" for row in body.rows for c in row]
        elif isinstance(body, Ranked):
            out += [s for item in body.items for s in item]
        return out
    return []


def _cells(block) -> list[str]:
    """The table cells and ranked-list entries a block shows, as _texts gives them."""
    if isinstance(block, Exhibit) and isinstance(block.body, Table):
        return [c if isinstance(c, str) else f"{c.label} {c.text}" for row in block.body.rows for c in row]
    if isinstance(block, Exhibit) and isinstance(block.body, Ranked):
        return [s for item in block.body.items for s in item]
    return []


def _charts(block) -> list[Chart]:
    if isinstance(block, Exhibit):
        if isinstance(block.body, Chart):
            return [block.body]
        if isinstance(block.body, Ranked):
            return [block.body.chart]
    if isinstance(block, Panel) and isinstance(block.body, Chart):
        return [block.body]
    if isinstance(block, Columns):
        return [c for b in block.blocks for c in _charts(b)]
    return []


def _walk(doc: Doc):
    """(where, block) for every block, cover and lead first."""
    for b in doc.lead.blocks:
        yield f"{doc.lead.eyebrow}", b
    for p in doc.parts:
        for b in p.intro:
            yield p.title, b
        for s in p.sections:
            for b in s.blocks:
                yield f"{p.title} > {s.title}", b


def _close(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-9)


def _shown_as(n: float, shown: float) -> bool:
    """n is the figure the report shows as `shown` after rounding it for the reader
    (76.7% shown as 77%, 178.3 shown as 178)."""
    return shown == int(shown) and n != int(n) and round(n) == shown


def _restates(item: str, name: str, others: set[str]) -> bool:
    """The item carries the row's name and either two of its numbers, or one of its words
    (a plan, an address, a title) with one of its numbers, each as the table writes it."""
    if name not in item:
        return False
    numbers = [o for o in others if any(ch.isdigit() for ch in o) and o in item]
    words = [o for o in others if not any(ch.isdigit() for ch in o)
             and len(re.findall(r"[a-z]", o)) >= 3 and o in item]
    return len(numbers) >= 2 or (bool(words) and bool(numbers))


def _repeats_table(section_blocks) -> bool:
    """A list that restates a table row by row: three or more items, each restating a
    different row ("Barista: rating 4.4, 706 reviews"; "Rival: Pro USD 10 per month"). A
    summary of a rival's prices, or a sentence comparing with one of its plans, is not."""
    tables = [b.body for b in section_blocks if isinstance(b, Exhibit) and isinstance(b.body, Table)]
    lists = [b for b in section_blocks if isinstance(b, (Card, Items))]
    for t in tables:
        texts = [[(c if isinstance(c, str) else f"{c.label} {c.text}").strip().casefold() for c in row]
                 for row in t.rows]
        # A value most of a column shares ("medium" confidence, "one time") marks no row.
        common = {c for col in zip(*texts) for c in set(col) if len(t.rows) >= 3 and col.count(c) * 2 >= len(col)}
        rows = []
        for cells in texts:
            name = next((c for c in cells if len(re.findall(r"[a-z]", c)) >= 3), "")
            others = {c for c in cells if c and c != name and len(c) >= 2 and c not in common}
            if name and len(others) >= 2:
                rows.append((name, others))
        for lst in lists:
            items = [plain(i).casefold() for i in lst.items]
            used_rows, used_items = set(), set()
            for r, (name, others) in enumerate(rows):
                for i, item in enumerate(items):
                    if i not in used_items and _restates(item, name, others):
                        used_rows.add(r)
                        used_items.add(i)
                        break
            if len(used_rows) >= 3:
                return True
    return False


def check(doc: Doc, rules: Rules = Rules()) -> Result:
    res = Result()
    seen_numbers: set[float] = set()
    ratings: list[tuple[str, Rating]] = []
    cover = doc.cover
    for where, s in [("Cover", s) for s in (cover.kicker, cover.title, cover.subtitle, cover.footer_left, cover.footer_right)]:
        _text_rules(where, s, rules, res)
    for where, block in _walk(doc):
        if isinstance(block, Rating):
            ratings.append((where, block))
        cells = set(_cells(block))
        for s in _texts(block):
            if not s:
                continue
            # A table reproduces names and titles as written ("Swap your coffee gear here!" is
            # a community's title): it is not prose addressing the founder.
            _text_rules(where, s, dataclasses.replace(rules, second_person=False) if s in cells else rules, res)
            if not isinstance(block, Rating):
                seen_numbers |= numbers(s)
        for chart in _charts(block):
            extra = [d for d in chart.drawn if not any(_close(d, x) for x in chart.source)]
            if extra:
                res.errors.append(f"{where}: chart '{chart.label}' draws {extra[:3]} it was not given")
        if isinstance(block, Exhibit) and isinstance(block.body, Table) and len(block.body.rows) > _TABLE_ROWS_LIMIT:
            res.warnings.append(f"{where}: exhibit '{block.title}' has {len(block.body.rows)} rows")
    for where, r in ratings:
        loose = sorted(n for n in numbers(" ".join([r.headline, r.body, r.footnote]))
                       if not any(_close(n, x) or _shown_as(n, x) for x in seen_numbers))
        if loose:
            res.errors.append(f"{where}: the rating states {loose[:5]}, which appear nowhere else in the report")
    _text_rules("Cover", cover.headline, rules, res)
    for p in doc.parts:
        _text_rules("Part title", p.title, rules, res)
        for s in p.sections:
            _text_rules(f"{p.title} > section title", s.title, rules, res)
            if not s.blocks:
                res.warnings.append(f"{p.title} > {s.title}: no content")
            if _repeats_table(s.blocks):
                res.errors.append(f"{p.title} > {s.title}: a list repeats a table row by row")
    for title, body in doc.disclosures:
        _text_rules("Disclosures", f"{title} {body}", rules, res)
    return res


def text_errors(s: str, rules: Rules) -> list[str]:
    """What these rules refuse in one text, for a pack to hold a writer to before its text
    is accepted: a report refused at the printer is refused after it has been paid for."""
    res = Result()
    _text_rules("", s, rules, res)
    return [e.removeprefix(": ") for e in res.errors]


def _text_rules(where: str, s: str, rules: Rules, res: Result) -> None:
    if not s:
        return
    if s.strip() in LEAKED or s.strip().casefold() in PLACEHOLDERS or _PLACEHOLDER_IN_TEXT.search(s):
        res.errors.append(f"{where}: placeholder instead of a value: {s[:80]!r}")
    if rules.em_dash and "—" in s:
        res.errors.append(f"{where}: em dash: {s[:80]!r}")
    if rules.second_person and _SECOND.search(_QUOTED.sub("", s)):
        res.errors.append(f"{where}: second person: {s[:80]!r}")
    low = s.casefold()
    for phrase in rules.forbidden:
        if phrase.casefold() in low:
            res.errors.append(f"{where}: text a reader should not see ({phrase!r}): {s[:80]!r}")
