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


@functools.lru_cache(maxsize=1)
def _day_words():
    """The word for "day" after a number, one and many, in every language: "day", "days",
    "días", "jours", "Tage", "日"."""
    found: set[str] = set()
    for locale in _locales():
        widths = (locale._data.get("unit_patterns") or {}).get("duration-day") or {}
        for width in ("long", "short"):
            for form, pattern in (widths.get(width) or {}).items():
                if form != "per" and isinstance(pattern, str) and "{0}" in pattern:
                    word = pattern.replace("{0}", "").casefold().strip()
                    # The short form only where it is a word of the script ("日"), never "d".
                    if width == "long" or _unspaced(word):
                        found.add(word)
    return _sorted({w for w in found if w and (len(w) >= 3 or _unspaced(w)) and not w.startswith("/")})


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


def counted(text: str, number: float) -> bool:
    """Whether `text` says `number` as a count of days: "120 days", "a hundred and twenty
    days", "120 días", "120日". The number said of something else ("120 seats") is not."""
    said = str(text or "").casefold()
    one, between, joined = _day_words()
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
