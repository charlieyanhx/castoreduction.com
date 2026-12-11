"""One plain form for what a founder says of a figure.

The older readers of a founder's words are patterns, and each knows a few ways of saying a
thing: a number in digits, a sign touching it, "a month", a day's name in English. A
founder knows more ways. Each time one turned up, one pattern learned it, and the others
did not; the rewording set (reworded.py) showed 47 of 345 restatements of one set of
businesses changing what was read, and a review found the same gap in the check that an
answer "could not be read" (2026-12-09).

So the ways of saying are settled once, here, before any pattern reads: an answer is put
in one plain form, and every pattern reads that. Nothing is worked out and nothing is
added. Each rule is an equivalence a careful reader would grant without knowing the
business:

- a number said in words is that number in digits ("forty" is 40, "twelve hundred" is 1200,
  "2.5 lakh" is 250000), by the recogniser the gate uses (said_amount.py);
- money marked another way is money marked with its sign on the number ("250 pounds",
  "GBP 250" and "£ 250" are "£250");
- a period said another way is "a" period ("per month", "each month", "/month", "pcm" and
  a number's "monthly" are "a month");
- a day of the week named in another language is that day (Babel's tables).

The typed reader and its gate (quantity.py) still read the founder's own words, and what a
report quotes is still what the founder typed. This form is for the patterns only.
"""
from __future__ import annotations

import functools
import re

from . import money, said_amount

#: The survey's answers that are read for a figure. Names of places and of rivals are in
#: other answers, and are never restated: "Seven Sisters Road" is not a 7.
FIGURE_FIELDS = frozenset({"business_model", "unit_economics", "fixed_costs", "monthly_cost_estimate",
                           "service_capacity", "success_target"})

_DIGITS = re.compile(r"[0-9][0-9,]*(?:\.[0-9]+)?")
#: Not numbers when they stand alone: "no one pays yet", "a one-off".
_NOT_A_NUMBER = frozenset({"one", "a", "an"})
#: The sign a word for money means. "cents" belong to whichever currency the business has.
_SIGN_OF = {"pound": "£", "pounds": "£", "quid": "£", "pence": "£", "dollar": "$", "dollars": "$",
            "buck": "$", "bucks": "$", "euro": "€", "euros": "€", "rupee": "₹", "rupees": "₹"}
_MONEY_WORD = re.compile(r"\b(" + "|".join(sorted(said_amount.MONEY_WORDS, key=len, reverse=True)) + r")\b", re.I)
_SENTENCE_END = re.compile(r"[.!?:;\n]\s*$")
#: Money said with no mark of whose: a note named for its worth, or cents as "30c".
_OWN_MONEY = re.compile(r"\b(?:fiver|tenner)\b|^[0-9][0-9,.]*c$", re.I)
_CAPITAL_NEXT = re.compile(r"\s+[A-Z][a-z]")


def _digits(value: float) -> str:
    """A number as the patterns read one: no commas, and pence only where there are pence."""
    return str(int(value)) if float(value).is_integer() else f"{value:.2f}"


def _a_name(text: str, start: int, end: int) -> bool:
    """A number word written with a capital in the middle of a sentence, before another
    capital, is part of a name: "the Three Horseshoes", "Seven Dials"."""
    if not text[start:start + 1].isupper() or not _CAPITAL_NEXT.match(text, end):
        return False
    before = text[:start]
    return bool(before.strip()) and not _SENTENCE_END.search(before)


def _not_restated(said: str, value: float) -> bool:
    """A share ("15%") is not an amount, and a part with nothing it is a part of ("half
    day", "a quarter of them") is not a number of anything."""
    if "%" in said or "percent" in said.lower():
        return True
    return value < 1 and not any(c.isdigit() for c in said) and not _MONEY_WORD.search(said)


def _sign(written: str, code: str | None) -> str:
    """The one sign a mark of money means, or "": a sign, a code or a word."""
    written = written.strip().rstrip(".").strip()
    if not written:
        return ""
    if written.lower() in _SIGN_OF:
        return _SIGN_OF[written.lower()]
    if written.lower() in said_amount.MONEY_WORDS:
        # Cents: of the business's own currency, where that is one counted in cents.
        own = money.sign(code) if code and money.known(code) else ""
        return own if own in ("$", "€") else ""
    if written.isalpha():
        if not money.known(written.upper()):
            return ""
        sign = money.sign(written.upper())
        return sign if sign and not any(c.isalnum() for c in sign) else ""
    return written.replace(" ", "")


def _numbers(text: str, code: str | None) -> str:
    """Every number in digits, and every amount of money with its sign on it."""
    out, at = [], 0
    for value, start, end in said_amount.spans(text):
        if start < at:
            continue
        said = text[start:end]
        from_, to, before, after = said_amount._marked(text, start, end, code)
        inside = _MONEY_WORD.search(said)
        in_digits = bool(_DIGITS.fullmatch(said))
        if _OWN_MONEY.search(said):
            # "A tenner", "30c": money of the business's own currency with no mark of its
            # own. Restated only with that currency's sign on it; where this form has no
            # sign for the currency the words are left, since a bare number is no longer
            # money to the patterns that read it.
            own = money.sign(code) if code and money.known(code) else ""
            if own in ("£", "$", "€"):
                out.append(text[at:start] + own + _digits(value))
                at = end
            continue
        if not in_digits and (said.lower() in _NOT_A_NUMBER or _a_name(text, start, end) or _not_restated(said, value)):
            continue
        sign = (_sign(inside.group(1), code) if inside else
                _sign(text[from_:start], code) if before else
                _sign(text[end:to], code) if after else "")
        if (inside or before or after) and not sign:
            # Money in a mark this form has no sign for ("AED 120", "R350"): the number is
            # put in digits where it stands, and its mark is left as the founder wrote it.
            from_, to = start, end
            if inside:
                continue
        number = said if in_digits else _digits(value)
        out.append(text[at:from_] + sign + number)
        at = to
    return "".join(out) + text[at:]


_PERIOD = r"(day|week|month|year)"
#: Not "a year ago" or "a day off": there the words are not a rate.
_NOT_A_RATE = r"(?!\s+(?:ago|off|old|later|earlier|before|after)\b)"
_PER = re.compile(rf"\b(?:per|each|every)\s+{_PERIOD}\b{_NOT_A_RATE}", re.I)
_SLASH = re.compile(rf"(?<=[0-9a-z])\s*/\s*{_PERIOD}\b", re.I)
_ANNUM = re.compile(r"\b(?:per|a)\s+annum\b", re.I)
#: A period cut short, after a slash or a word that makes it a rate: "$79/mo", "$290/mth",
#: "$9,600/yr", "20 a wk".
_CUT = {"wk": "week", "mo": "month", "mth": "month", "mnth": "month", "yr": "year"}
#: "£10 p/w", "€ 389,- p/m": per, cut to a letter.
_P_CUT = {"h": "hour", "hr": "hour", "d": "day", "w": "week", "wk": "week", "m": "month", "mo": "month", "mth": "month",
          "y": "year", "yr": "year", "a": "year"}
_P_SLASH = re.compile(r"(?<![a-z])p\s?/\s?(" + "|".join(sorted(_P_CUT, key=len, reverse=True)) + r")\b", re.I)
#: "R28k each pm", "R100k pa": per month and per year, after an amount of money only: a
#: sign, letters written against the number ("r28k" once lowercased) or a code. After a time
#: ("closes at 5 pm") it is the afternoon.
_PM_PA = re.compile(r"((?:[£$€¥₹₦₱₩₪₫₴₸₺₼₽₾₵]\s?|\b[A-Za-z]{1,3}(?=\d)|\b[A-Z]{3}\s)[0-9][0-9,.]*(?:\s?(?i:k|m|bn)\b)?"
                    r"(?:\s+(?i:each|a\s+head|per\s+head))?)\s+((?i:pm|pa|p\.m\.|p\.a\.))(?!\w)(?!\.\w)")
_PM_PA_WORD = {"pm": "a month", "p.m.": "a month", "pa": "a year", "p.a.": "a year"}
_CUT_SHORT = re.compile(r"(?:(?<=[0-9a-z])\s*/\s*|\s+(?:per|a|each|every)\s+)(wk|mo|mth|mnth|yr)\b\.?", re.I)
#: "monthly" after a number and what it counts ("£250 monthly", "20 clients weekly"), which
#: is a rate. Before it ("monthly rent £900") it is a kind of cost, and is left.
_LY = {"daily": "day", "weekly": "week", "monthly": "month", "yearly": "year", "annually": "year"}
#: Not where a word between them makes it the kind of the thing named next: "500 on
#: yearly insurance" is a kind of insurance, "20 for the daily coffee" a coffee, "40 sales
#: and a yearly review" a review.
_NUMBER_LY = re.compile(r"([0-9][0-9,.]*k?(?:\s+(?!(?:the|a|an|on|of|for|my|our|this|that|and|or|in|to|with|is|are)\b)[a-z-]+){0,3}?)"
                        r"\s+(daily|weekly|monthly|yearly|annually)\b", re.I)
#: The short forms a figure is followed by in trade and letting: "£900 pcm", "£18 ph" is
#: left (an hour is not one of the periods), "£400 pw", "£30k pa".
_SHORT = {"pcm": "month", "pm": "month", "p/m": "month", "pw": "week", "p/w": "week", "pa": "year",
          "p.a.": "year", "p/a": "year"}
#: After money only, and never "pm" after a bare number, which is a time of day.
_NUMBER_SHORT = re.compile(r"((?:[£$€¥₹₦₱₩₪₫₴₸₺₼₽₾₵][0-9][0-9,.]*k?)|(?:[0-9][0-9,.]*k))\s?(pcm|p/m|pm|pw|p/w|pa|p\.a\.|p/a)(?![\w/])",
                           re.I)
_BARE_SHORT = re.compile(r"([0-9][0-9,.]*)\s?(pcm|p/m|pw|p/w|pa|p\.a\.|p/a)(?![\w/])", re.I)


def _pm_pa(m: re.Match) -> str:
    """"pm" or "pa" after money as a month or a year; three capitals before the number are
    money only when they are a currency's code ("Last orders SUN 4 pm" is a time)."""
    head = m.group(1)
    if head[:3].isalpha() and head[:3].isupper() and not money.known(head[:3]):
        return m.group(0)
    return f"{head} {_PM_PA_WORD[m.group(2).lower()]}"


def periods(text: str) -> str:
    """`text` with each period said one way, and nothing else of it changed."""
    text = _ANNUM.sub("a year", text)
    text = _P_SLASH.sub(lambda m: f"a {_P_CUT[m.group(1).lower()]}", text)
    text = _PM_PA.sub(_pm_pa, text)
    text = _CUT_SHORT.sub(lambda m: f" a {_CUT[m.group(1).lower()]}", text)
    text = _PER.sub(lambda m: f"a {m.group(1).lower()}", text)
    text = _SLASH.sub(lambda m: f" a {m.group(1).lower()}", text)
    text = _NUMBER_LY.sub(lambda m: f"{m.group(1)} a {_LY[m.group(2).lower()]}", text)
    text = _NUMBER_SHORT.sub(lambda m: f"{m.group(1)} a {_SHORT[m.group(2).lower()]}", text)
    return _BARE_SHORT.sub(lambda m: f"{m.group(1)} a {_SHORT[m.group(2).lower()]}", text)


@functools.lru_cache(maxsize=1)
def _days() -> tuple[dict[str, str], re.Pattern | None]:
    """Each day's name in every language Babel holds, with its name in English. A word two
    languages give to two different days is left out."""
    from babel import Locale

    from . import day_names

    english = Locale("en").days["format"]["wide"]
    found: dict[str, set[int]] = {}
    for locale in day_names._locales():
        for context in ("format", "stand-alone"):
            for index, name in locale.days[context]["wide"].items():
                word = str(name).casefold().strip()
                if len(word) >= 4 and not day_names._unspaced(word):
                    found.setdefault(word, set()).add(index)
    own = {str(n).casefold() for n in english.values()}
    names = {w: str(english[next(iter(i))]) for w, i in found.items() if len(i) == 1 and w not in own}
    if not names:
        return {}, None
    return names, re.compile(r"(?<![^\W\d_])(" + "|".join(re.escape(w) for w in sorted(names, key=len, reverse=True))
                             + r")(?![^\W\d_])", re.I)


def _day_names(text: str) -> str:
    names, pattern = _days()
    return pattern.sub(lambda m: names.get(m.group(1).casefold(), m.group(0)), text) if pattern else text


@functools.lru_cache(maxsize=4096)
def plain(text: str, code: str | None = None) -> str:
    """`text` in the one form the patterns read. `code` is the business's currency, when
    known, for an amount marked with it. The same text comes back where nothing in it is
    said another way, and a text already plain comes back unchanged."""
    text = str(text or "")
    if not text.strip():
        return text
    return periods(_day_names(_numbers(text, code)))


def facts(answers: dict[str, str], code: str | None = None) -> dict[str, str]:
    """A survey's answers with those read for a figure put in plain form. What the founder
    typed since the survey (an answer to a question about a figure, a correction) is read
    for a figure too."""
    from .quantity import ANSWER_PREFIX, CORRECTIONS_FIELD

    return {key: plain(value, code) if (key in FIGURE_FIELDS or key == CORRECTIONS_FIELD
                                        or key.startswith(ANSWER_PREFIX)) else value
            for key, value in answers.items()}
