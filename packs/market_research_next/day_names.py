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


#: How a capacity's days and weeks are said, for the gate (quantity._checked) to check the
#: reader's count against: "5 days a week", "Tuesday to Saturday", "48 working weeks a year".
#: Code never fills a count in from these: a reader's count that they do not agree with is
#: left unset, and the review page asks.
_DAYS_A_WEEK = re.compile(r"\b([1-7]|one|two|three|four|five|six|seven)\s+days?\s+(?:a|per|each)\s+week\b",
                          re.I)
_DAY_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}
_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
#: A weekday by its name or its usual short forms, never any word that starts like one:
#: "month to month" was read as Monday to Monday, one day a week (review, 2026-12-06).
_DAY = r"(mon|tue|wed|thu|fri|sat|sun)(?:s|days?|sdays?|nesdays?|rs?|rsdays?|urdays?)?"
_DAY_RANGE = re.compile(rf"\b{_DAY}\s*(?:to|through|thru|until|-|–)\s*{_DAY}\b", re.I)
#: The same said other ways: "a 5-day week", "weekdays only", "weekends", "Mon, Wed and Fri".
#: Unread, the capacity ran over every day of the year (second review, 2026-12-06).
_DAY_WEEK = re.compile(r"\b([1-7]|one|two|three|four|five|six|seven)[\s-]day\s+week\b", re.I)
_WEEKDAYS_ONLY = re.compile(r"\bweekdays\b|\bmidweek\b", re.I)
_WEEKENDS_ONLY = re.compile(r"\bweekends\b", re.I)
_DAY_NAMED = re.compile(rf"\b{_DAY}\b", re.I)
_DAY_LIST = re.compile(rf"\b{_DAY}(?:\s*(?:,|and|&|\+)\s*(?:and\s+)?{_DAY})+\b", re.I)
_DAYS_NOT_COUNTED = re.compile(r"\b(?:no|not|never|closed|shut|except|excluding|apart\s+from|busiest|quietest)\b", re.I)


def days_a_week_said(sentence: str) -> int | None:
    """The days worked a week, said as a count ("5 days a week", "five days a week") or as
    the days themselves ("open tuesday to saturday"). Only digits were read until
    2026-12-01, so a shop open five days was given 365 days of capacity."""
    said = _DAYS_A_WEEK.search(sentence)
    if said:
        word = said.group(1).lower()
        return _DAY_WORDS.get(word) or int(word)
    week = _DAY_WEEK.search(sentence)
    if week:
        word = week.group(1).lower()
        return _DAY_WORDS.get(word) or int(word)
    # A range is the days worked whatever else is said: "Monday to Friday, no weekends".
    span = _DAY_RANGE.search(sentence)
    if span:
        first, last = (_WEEKDAYS.index(span.group(i).lower()) for i in (1, 2))
        return (last - first) % 7 + 1
    if _DAYS_NOT_COUNTED.search(sentence):
        # "closed Mondays", "no weekends", "busiest on Saturdays": days are named, and not
        # as the days worked. Counted, "6 a day, but no weekends" was a two-day week.
        return None
    weekdays, weekends = _WEEKDAYS_ONLY.search(sentence), _WEEKENDS_ONLY.search(sentence)
    named = {m.group(1).lower() for m in _DAY_NAMED.finditer(sentence)}
    if weekdays and weekends:
        return 7
    if weekdays or weekends:
        return None if named else 5 if weekdays else 2      # "weekdays plus Saturday" is not five
    # The days listed together: "Mon, Wed and Fri" is three. Days named apart ("I open on
    # Monday 3rd and the pilot ends Friday") are dates, not the days worked.
    listed = _DAY_LIST.search(sentence)
    return len({d.lower() for d in _DAY_NAMED.findall(listed.group(0))}) if listed else None


#: "38 weeks a year", said any of the ways a year is said after a number of weeks. With
#: "every year" unread, a term-time club was given all 52 (the rewording set, 2026-12-09).
_WEEKS_A_YEAR = re.compile(r"\b([1-5]?\d)\s+(?:working\s+)?weeks?\s*(?:(?:a|per|each|every|in\s+(?:a|the|each|every)|"
                           r"of\s+(?:the|each|every)|out\s+of\s+(?:the|each|every))\s+year\b|/\s*year\b|yearly\b|annually\b)",
                           re.I)
#: Words that make a number of weeks the weeks not worked: "closed 4 weeks of the year".
_WEEKS_NOT_WORKED = re.compile(r"\b(?:no|not|never|closed?|shuts?|off|holidays?|breaks?|away|vacation|except|"
                               r"excluding|apart\s+from)\b", re.I)
_CLAUSE = re.compile(r"[^.;:!?()\n,]+")


def weeks_a_year_said(text: str) -> int | None:
    """The weeks worked a year, where the words say them: "48 weeks a year", "38 weeks of
    the year". Not the weeks the same words say are not worked: "closed 4 weeks of the
    year" read as four weeks' work cut a year's capacity to a thirteenth (review,
    2026-12-09). Those are left unread, and the year stands whole."""
    for clause in _CLAUSE.finditer(text or ""):
        said = _WEEKS_A_YEAR.search(clause.group(0))
        if said and 1 <= int(said.group(1)) <= 52 and not _WEEKS_NOT_WORKED.search(clause.group(0)):
            return int(said.group(1))
    return None


def weeks_said(text: str, weeks: int) -> bool:
    """Whether `text` says `weeks` as a number of weeks, and not of weeks off: "call it 30
    weeks", "I work 48 weeks". Not "every 2 weeks", "3 weeks ago" or "6 weeks ahead"."""
    said = re.compile(rf"(?<![\d.,])(?<!every\s){int(weeks)}\s+(?:working\s+|full\s+)?weeks\b"
                      r"(?!\s+(?:ago|ahead|before|later|after|notice|old|out|in\s+advance)\b|')", re.I)
    return any(said.search(c.group(0)) and not _WEEKS_NOT_WORKED.search(c.group(0)) for c in _CLAUSE.finditer(text or ""))
