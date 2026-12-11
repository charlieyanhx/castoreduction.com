"""Days, as any language says them: whether words name a day of the week, and whether a
number is said as a count of days.

A founder says which days they work in their own language: "Abierto jueves a domingo",
"Ouvert du mardi au samedi". The reader counts those days; code lets the count stand only
where the answer speaks of days at all, and that check knew English alone, so a cart open
four days a week was given every day of the year (the line set, 2026-12-09).

The words are the published ones for every language (the Unicode CLDR, through Babel), not
a list kept here. A handful of day names are ordinary words in English ("china" is a day
in one language): where one is met, the reader's count stands as it would have with a day
named, which is the reader's reading of the same words and never a number from nowhere.
"""
from __future__ import annotations

import functools
import re
import unicodedata

from . import said_amount

_WORD = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*")
#: Scripts written with no space between words: a name in one is looked for as it stands.
_UNSPACED = ("CJK", "HIRAGANA", "KATAKANA", "HANGUL", "THAI", "LAO", "KHMER", "MYANMAR", "TIBETAN")


def _unspaced(name: str) -> bool:
    return any(unicodedata.name(c, "").startswith(_UNSPACED) for c in name)


def _sorted(found: set[str]) -> tuple[frozenset[str], re.Pattern | None, tuple[str, ...]]:
    """The words apart three ways: one word of letters (met as a whole word), anything else
    in a script that parts its words (met between two edges of a word), and a name in a
    script that does not (met as it stands)."""
    one = frozenset(n for n in found if _WORD.fullmatch(n) and not _unspaced(n))
    joined = tuple(sorted(n for n in found if _unspaced(n)))
    rest = sorted((n for n in found if n not in one and not _unspaced(n)), key=len, reverse=True)
    between = re.compile(r"(?<![^\W\d_])(?:" + "|".join(map(re.escape, rest)) + r")(?![^\W\d_])") if rest else None
    return one, between, joined


def _locales():
    from babel import Locale, localedata

    for ident in localedata.locale_identifiers():
        try:
            yield Locale.parse(ident)
        except Exception:                     # a locale Babel lists and cannot load
            continue


@functools.lru_cache(maxsize=1)
def _names():
    found: set[str] = set()
    for locale in _locales():
        for context in ("format", "stand-alone"):
            found.update(str(name).casefold().strip() for name in locale.days[context]["wide"].values())
    return _sorted({n for n in found if len(n) >= (2 if _unspaced(n) else 4)})


def _folded(text: str) -> str:
    """`text` with its accents taken off: founders type "saptamani" for "săptămâni"."""
    # Put back together after: Hangul syllables come apart into their letters, and "120일"
    # was no longer a count of days (a review, 2026-12-10).
    return unicodedata.normalize("NFC", "".join(c for c in unicodedata.normalize("NFKD", text)
                                                if not unicodedata.combining(c)))


@functools.lru_cache(maxsize=4)
def _unit_words(unit: str = "day", foreign: bool = False):
    """The word for a day or a week after a number, one and many, in every language:
    "day", "days", "días", "jours", "Tage", "日"; "săptămâni", "Wochen". `foreign`: those
    of every language but English. Each also without its accents."""
    found: set[str] = set()
    english: set[str] = set()
    for locale in _locales():
        widths = (locale._data.get("unit_patterns") or {}).get(f"duration-{unit}") or {}
        for width in ("long", "short"):
            for form, pattern in (widths.get(width) or {}).items():
                if form != "per" and isinstance(pattern, str) and "{0}" in pattern:
                    word = pattern.replace("{0}", "").casefold().strip()
                    # The short form only where it is a word of the script ("日"), never "d".
                    if width == "long" or _unspaced(word):
                        (english if locale.language == "en" else found).add(word)
    words = {w for w in (found - english if foreign else found | english)
             if w and (len(w) >= 3 or _unspaced(w)) and not w.startswith("/")}
    return _sorted(words | {_folded(w) for w in words if not _unspaced(w)})


def _day_words():
    return _unit_words("day")


def _met(said: str, words, plural: bool = False) -> bool:
    """`plural`: a word that is one of the words with a short ending on it is met too
    ("sábados", "samedis", "Samstage"): Babel gives each day's name for one day."""
    one, between, joined = words
    found = _WORD.findall(said)
    if any(w in one for w in found) or bool(between and between.search(said)) or any(j in said for j in joined):
        return True
    if not plural:
        return False
    # A day's name with the ending that makes it many: "s", "es", "en", or "e". Any other
    # ending makes another word ("marti" is Tuesday, "martial" and "martini" are not). An
    # "e" alone is not enough for one word ("Montage" is Mondays, and "montage" a film):
    # there a second day has to be named the same way.
    met = {(w[:-len(end)], end) for w in found if len(w) >= 6
           for end in ("es", "en", "s", "e") if w.endswith(end) and len(w) - len(end) >= 5 and w[:-len(end)] in one}
    return any(end != "e" for _, end in met) or len({stem for stem, _ in met}) >= 2


def named(text: str) -> bool:
    """Whether `text` names a day of the week in any language."""
    said = str(text or "").casefold()
    return bool(said.strip()) and _met(said, _names(), plural=True)


def counted(text: str, number: float, unit: str = "day", foreign: bool = False) -> bool:
    """Whether `text` says `number` as a count of days: "120 days", "a hundred and twenty
    days", "120 días", "120日". The number said of something else ("120 seats") is not.
    `unit` "week" for weeks ("30 de saptamani"); `foreign` for another language's words only."""
    said = _folded(str(text or "").casefold())
    one, between, joined = _unit_words(unit, foreign)
    for value, start, end in said_amount.spans(said):
        if abs(value - number) > 1e-6:
            continue
        after = said[end:].lstrip("  -")
        word = _WORD.match(after)
        if (word and word.group(0) in one) or any(after.startswith(j) for j in joined) or (
                between and (m := between.match(after)) and m.start() == 0):
            return True
        # One word that says what kind of days: "90 flying days", "200 trading days".
        then = _WORD.match(after, word.end() + 1) if word and after[word.end():word.end() + 1] == " " else None
        if then and then.group(0) in one:
            return True
    return False


def weeks_in_other_words(text: str) -> list[float]:
    """The numbers `text` counts as weeks in a language other than English: "socotim 30 de
    saptamani", "cierro 3 semanas en agosto". Whether such weeks are worked, shut, every
    other one or a course's length is said in words around them that code reads in English
    alone, so a figure over them is the founder's to settle (the unseen sets, 2026-12-10)."""
    said = str(text or "")
    return [v for v, _, _ in said_amount.spans(said.casefold()) if counted(said, v, "week", foreign=True)]


#: Words that join two months as a span, in the languages founders have written them in:
#: "Feb to May", "de abril a octubre", "din aprilie pana in octombrie", "von Mai bis Juli".
_SPAN = frozenset({"to", "till", "til", "until", "thru", "through", "-", "–", "—", "a", "al", "à", "au", "bis",
                   "hasta", "do", "tot", "fino", "ate", "pana", "in", "la", "ke", "hanggang", "sa", "jusqu", "into",
                   "kadar", "tới", "den", "fram", "til"})
_ENGLISH = {"jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4,
            "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9,
            "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12}


@functools.lru_cache(maxsize=1)
def _months() -> dict[str, frozenset[int]]:
    """The names of the months in every language, without their accents, each with the
    month or months it names, and the English short forms. A name of four letters or fewer
    from another language is left out: "sept" is French for seven, "here" Breton October."""
    found: dict[str, set[int]] = {w: {n} for w, n in _ENGLISH.items()}
    for locale in _locales():
        for context in ("format", "stand-alone"):
            for index, name in locale.months[context]["wide"].items():
                word = _folded(str(name).casefold().strip())
                if len(word) >= 5 and _WORD.fullmatch(word) and not _unspaced(word):
                    found.setdefault(word, set()).add(int(index))
    return {w: frozenset(n) for w, n in found.items()}


def part_of_the_year(text: str) -> bool:
    """Whether `text` limits something to part of the year by naming months: a span of
    them ("Feb to May", "de abril a octubre") or two or more ("in July and August"). A span
    of the whole year ("Jan to Dec") is no part of it, and English "may" counts only
    written as a month, with a capital."""
    raw = re.findall(r"[^\W\d_]+|[-–—]", str(text or ""))
    months = _months()
    found = [(n, _folded(w.casefold())) for n, w in enumerate(raw)
             if _folded(w.casefold()) in months and (w.casefold() != "may" or w == "May")]
    spans = []
    for (a, x), (b, y) in zip(found, found[1:]):
        between = [_folded(w.casefold()) for w in raw[a + 1:b]]
        if 1 <= len(between) <= 2 and all(w in _SPAN for w in between):
            first, last = months[x], months[y]
            whole = any((end - start) % 12 == 11 for start in first for end in last)
            spans.append(not whole)
    if spans:
        return any(spans)
    return len({w for _, w in found}) >= 2


def month_span(text: str) -> bool:
    """Whether `text` names a span of months that is part of the year."""
    return part_of_the_year(text)
