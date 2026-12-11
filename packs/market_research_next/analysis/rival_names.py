"""Whether a rival the founder named is one business or a kind of business.

"Halden Refills" is a business: it can be looked up on the map, counted as one seller and
priced. "The chain places", "every electrician" and "supermarket own brands" are kinds: no
one place, no one price, and not one seller in a split. Until 2026-12-10 every part of the
founder's answer was looked up as a business, and pricing spent three of its five places on
kinds with no website (docs/treadle/SPECTRUM_PLAN_2026-12-08.md, open rows of step 5 and of
the paid runs).

The check reads the shape of the words, not a list of trades: the last word before a word
of place ("the barbers on Bondgate"), whether it carries a capital, whether the words open
with a word for how many ("every", "a few") or for which ("the", "local"), and whether that
last word is a plural. The only lists are small grammar words. Where the founder typed
nothing in capitals, a lowercase plural cannot be told from a lowercase business name
("mobile mechanics", "two brothers"), and it is UNSURE: looked up as a business, as before,
and the founder is asked.
"""
from __future__ import annotations

import re

FIRM, KIND, UNSURE, NONE = "firm", "kind", "unsure", "none"

#: Words that say where, after which a name says no more of what the thing is.
_PLACE_WORDS = frozenset("in on near at by around along off opposite outside inside across".split())
#: Words for how many, which open a kind and never a name.
_HOW_MANY = frozenset("all any each every most many some several various other others a an "
                      "few lots lot plenty loads".split())
#: Words for which, which open a kind when what follows is a plural.
_WHICH = frozenset("the local nearby these those big small independent".split())
#: "My neighbour", "our old supplier": someone, but not a name.
_MINE = frozenset("my our".split())
#: An answer that names no rival at all.
_NO_RIVAL = re.compile(r"^\s*(?:none|no one|nobody|nothing|n/?a|not sure|unsure|no idea|"
                       r"don'?t know|do not know|i don'?t know|not that i know)\b", re.I)
_WORD = re.compile(r"[\w'&.\-]+")


def capitals(answer: str) -> bool:
    """Whether the founder wrote capitals anywhere but the first letter: only then does a
    lowercase word say it is not a name."""
    return any(c.isupper() for c in str(answer).strip()[1:])


def _plural(word: str) -> bool:
    w = word.casefold().rstrip(".")
    return len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is", "'s"))


def _head(words: list[str]) -> str:
    """The last word before a word of place: what the thing is."""
    for i, word in enumerate(words[1:], 1):
        if word.casefold() in _PLACE_WORDS:
            return words[i - 1]
    return words[-1]


def shape(name: str, typed_capitals: bool = True) -> str:
    """FIRM, KIND, UNSURE or NONE for one part of the founder's answer. `typed_capitals`
    is whether the whole answer holds a capital past its first letter (`capitals`).

    KIND only where the words say so: an opening word for how many ("every electrician"),
    or for which before a plural ("the local shops"), or, in an answer whose names carry
    capitals, a capital that stops before a lowercase plural ("Etsy sellers"). A plural
    that is only lowercase ("fresh greens"), or one word in capitals ("Supermarkets",
    "Boots"), or "the" before a lowercase thing ("the supermarket") may be either, and is
    UNSURE: looked up as one business, and asked about."""
    if _NO_RIVAL.match(name):
        return NONE
    words = _WORD.findall(name)
    if not words:
        return NONE
    head = _head(words)
    first = words[0].casefold()
    if len(words) == 1:
        return UNSURE if _plural(head) and head[:1].isupper() else FIRM
    if not head.islower():
        return FIRM
    if first in _HOW_MANY:
        return KIND
    opened = words[0][:1].isupper() and typed_capitals
    if _plural(head) and (first in _WHICH or opened):
        return KIND
    if _plural(head) or first in _WHICH or first in _MINE:
        return UNSURE
    return FIRM


def opens_a_kind(text: str) -> bool:
    """Whether the words open with a word for how many or which ("The", "Every", "Local")."""
    words = _WORD.findall(text)
    return bool(words) and words[0].casefold() in _HOW_MANY | _WHICH | _MINE


def is_kind(name: str) -> bool:
    """For a name a writer listed, which the founder did not give: a writer writes names in
    capitals, so a lowercase plural there is a kind. A name the founder gave keeps the
    shape of the founder's own words (`rivals._a_kind`)."""
    words = _WORD.findall(name)
    if words and _plural(_head(words)) and _head(words).islower():
        return True
    return shape(name, True) == KIND
