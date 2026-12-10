"""The amount a phrase says: one recogniser for a number as a founder writes or says it.

The check that a reader's amount is in the founder's own words (quantity.accepted) rests on
this. It knew digits, a "k", cents, a percentage and one number word at a time, so money a
founder wrote out was read rightly by the reader and then refused: "two hundred quid",
"one pound fifty", "fifteen hundred pounds", "4.5 lakh" (the line set, 2026-12-09). The
rule here is the grammar numbers are said in, not a longer list of phrases:

- A number is digits or number words. Words are put together as English says them: tens
  and ones ("twenty-five"), hundreds ("two hundred and fifty", "fifteen hundred"), then a
  scale ("three thousand", "a million"). Two numbers side by side that do not make one
  ("one two-hour session", "nine to five") stay two.
- A scale word multiplies the number before it, digits or words: hundred, thousand, lakh,
  crore, million, billion; and "k", "mn", "bn" written against digits. "m" is a million
  only against money, since "12m" is twelve metres far more often.
- A fraction goes with what it is a fraction of: "half a million" is 500,000, "two and a
  half thousand" is 2,500, "half a dozen" is 6.
- What follows can change what it means: pence or cents make it hundredths, a percent sign
  or word a share, and pounds, dollars, euros or rupees followed by a number from ten to
  ninety-nine makes pounds and pence ("one pound fifty"), unless that number counts the
  next thing ("twelve pounds fifty jars").
- Two numbers joined by "to" or a dash are a range, which is not a figure: its ends are
  reported (`ranges`) so that neither is taken as one.

Only the amount meant is given: with the parts given as well, "65 cents" passed as 65,
"one pound fifty" would pass as 1 and "half a million" as a million. Never raises: it is
called on whatever a founder typed. Standard library and the pack's money tables only.
"""
from __future__ import annotations

import re

from . import money

_ONES = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9}
_TEENS = {"ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
          "seventeen": 17, "eighteen": 18, "nineteen": 19}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80,
         "ninety": 90}
#: What multiplies the number before it, in words. Lakh and crore are how amounts are said
#: across South Asia: a hundred thousand and ten million.
_SCALES = {"thousand": 1e3, "grand": 1e3, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "million": 1e6,
           "crore": 1e7, "crores": 1e7, "billion": 1e9}
#: The same, as written against digits: "9.5k", "3 mn".
_SHORT = {"k": 1e3, "mn": 1e6, "bn": 1e9}
_FRACTIONS = {"half": 0.5, "quarter": 0.25, "third": 1 / 3}
#: A banknote named for what it is worth: "a tenner a hurl" is ten of the business's money.
_NOTES = {"fiver": 5.0, "tenner": 10.0}
_MINOR = frozenset({"cent", "cents", "pence", "¢"})
#: The money English says as "one pound fifty": a whole unit of a hundred parts, named. Not
#: every currency's name: the table of them holds "units", "mark", "real" and "won", which
#: are ordinary words, and "100 units 20 a day" was read as 100.20 (review, 2026-12-09).
_MAJOR = frozenset({"pound", "pounds", "quid", "dollar", "dollars", "buck", "bucks", "euro", "euros",
                    "rupee", "rupees"})
#: A word after "one pound fifty" that makes it a rate and not fifty of something. Not "to"
#: or "or": "ten pounds twenty or thirty" is two prices.
_RATE = frozenset({"a", "an", "per", "each", "every", "for"})
#: Every word that scales a number, or names its money: never the thing a count is of
#: ("4.5 lakh" is not 4.5 of anything, and "1,800 pounds" is not 1,800 customers).
SCALE_WORDS = frozenset(_SCALES) | frozenset(_SHORT) | {"hundred", "dozen"}
MONEY_WORDS = _MAJOR | _MINOR

#: Digits with commas between them ("1,200", "4,50,000"), not after them: "£1,000, or" ends at the last nought.
#: And thousands set apart by a space, as much of the world writes them and the SI asks
#: ("9 000 zł", "2 800"): groups of three after the first, and no digit either side.
_SPACED = r"(?<![0-9])[0-9]{1,3}(?:[ \u00a0\u202f\u2009][0-9]{3})+(?![0-9])"
_TOKEN = re.compile(_SPACED + r"|[0-9]+(?:,[0-9]+)*(?:\.[0-9]+)?|[a-z]+|\S", re.I)
_NOT_DIGITS = re.compile(r"[, \u00a0\u202f\u2009]")
_LETTER_SIGN = re.compile(r"(?<![A-Za-z])([A-Za-z]{1,3})$")
Token = tuple[str, int, int]


def _tokens(text: str) -> list[Token]:
    return [(m.group(0).lower(), m.start(), m.end()) for m in _TOKEN.finditer(text)]


def _word(tokens: list[Token], i: int) -> str:
    return tokens[i][0] if 0 <= i < len(tokens) else ""


def _below_a_hundred(tokens: list[Token], i: int) -> tuple[float, int] | None:
    """A number below a hundred in words: "seven", "fourteen", "twenty", "twenty-five"."""
    word = _word(tokens, i)
    if word in _ONES or word in _TEENS:
        return float(_ONES.get(word) or _TEENS[word]), i + 1
    if word in _TENS:
        j = i + 2 if _word(tokens, i + 1) == "-" else i + 1
        if _word(tokens, j) in _ONES:
            return float(_TENS[word] + _ONES[_word(tokens, j)]), j + 1
        return float(_TENS[word]), i + 1
    return None


def _after_hundred(value: float, tokens: list[Token], j: int) -> tuple[float, int]:
    """"two hundred" may go on: "and fifty", "fifty". An "and" is the number's own only
    when a number follows it."""
    rest = _below_a_hundred(tokens, j + 1 if _word(tokens, j) == "and" else j)
    return (value + rest[0], rest[1]) if rest else (value, j)


#: What may follow "grand" when it is a thousand of money and not a word about size ("a
#: grand opening", "2 grand pianos"): nothing, a mark, or a word that goes on about the amount.
_AFTER_GRAND = _RATE | {"or", "in", "on", "of", "to", "and", "from", "by", "at", "is", "more", "less", "now", "then",
                        "monthly", "weekly", "yearly", "daily", "max", "tops", "ish", "plus", "minus", "before",
                        "after", "upfront", "down", "easy", "easily", "minimum", "maximum", "if", "when", "but", "so"}


def _scale(tokens: list[Token], k: int) -> float | None:
    """The scale the word at `k` puts on the number before it, or None."""
    word = _word(tokens, k)
    if word == "grand" and _word(tokens, k + 1).isalpha() and _word(tokens, k + 1) not in _AFTER_GRAND:
        return None
    return _SCALES.get(word)


def _money_before(text: str, start: int) -> bool:
    before = text[max(0, start - 4):start]
    if any(sign in before for sign in money.signs() if not any(c.isalnum() for c in sign)):
        return True
    # A sign made of letters, written against the number: "R3m" is three million rand.
    letters = _LETTER_SIGN.search(before)
    return bool(letters and money.could_be(letters.group(1)))


def _group(tokens: list[Token], i: int, text: str) -> tuple[float, int] | None:
    """One number below a thousand, or one written in digits with what is written against
    it: (its value, the token after it). None when no number starts here."""
    word, start, end = tokens[i]
    if "0" <= word[0] <= "9":                 # not isdigit(): "²" is a digit to it, and no number
        value, j = float(_NOT_DIGITS.sub("", word)), i + 1
        nxt, gap = _word(tokens, j), (tokens[j][1] - end if j < len(tokens) else 9)
        if nxt in _SHORT and gap <= 1:
            return value * _SHORT[nxt], j + 1
        if nxt == "m" and gap == 0 and _money_before(text, start):
            return value * 1e6, j + 1
        if nxt == "hundred":
            return _after_hundred(value * 100, tokens, j + 1)
        return _and_a_half(value, tokens, j)
    if word == "half" or (word in ("a", "an") and _word(tokens, i + 1) in _FRACTIONS):
        # A fraction goes with what it is a fraction of: "half a million", "a quarter of a
        # million", "half a dozen". Alone it is itself.
        part, j = (0.5, i + 1) if word == "half" else (_FRACTIONS[_word(tokens, i + 1)], i + 2)
        k = j + 1 if _word(tokens, j) == "of" else j
        k = k + 1 if _word(tokens, k) in ("a", "an") else k
        if _scale(tokens, k) is not None:
            return part, k                    # the scale is applied by whoever asked
        if _word(tokens, k) in ("hundred", "dozen"):
            return part * (100 if _word(tokens, k) == "hundred" else 12), k + 1
        return part, j
    if word in _NOTES:
        return _NOTES[word], i + 1
    if word in ("a", "an"):
        nxt = _word(tokens, i + 1)
        if nxt in _NOTES:
            return _NOTES[nxt], i + 2
        if nxt == "hundred":
            return _after_hundred(100.0, tokens, i + 2)
        if nxt == "dozen":
            return 12.0, i + 2
        return (1.0, i + 1) if _scale(tokens, i + 1) is not None or nxt in _MAJOR else None
    small = _below_a_hundred(tokens, i)
    if small is None:
        return None
    value, j = small
    if _word(tokens, j) == "hundred":
        return _after_hundred(value * 100, tokens, j + 1)
    if _word(tokens, j) == "dozen":
        return value * 12, j + 1
    return _and_a_half(value, tokens, j)


def _and_a_half(value: float, tokens: list[Token], j: int) -> tuple[float, int]:
    """"two and a half", "one and a quarter": the fraction is part of the number before it."""
    if _word(tokens, j) == "and" and _word(tokens, j + 1) in ("a", "an") and _word(tokens, j + 2) in _FRACTIONS:
        return value + _FRACTIONS[_word(tokens, j + 2)], j + 3
    return value, j


def _number(tokens: list[Token], i: int, text: str) -> tuple[float, int] | None:
    """One whole number starting here: groups with their scales, largest first, as it is
    said ("one thousand two hundred and fifty")."""
    total, j, last, seen = 0.0, i, float("inf"), False
    while j < len(tokens):
        group = _group(tokens, j, text)
        if group is None:
            break
        value, k = group
        scale = _scale(tokens, k)
        if scale is not None and scale >= last:
            break                             # a second number, not the rest of this one
        if scale is None:
            return total + value, k
        total, last, seen = total + value * scale, scale, True
        j = k + 1
        # It goes on only in words, with or without an "and": "2 thousand 500" is two numbers.
        after = j + 1 if _word(tokens, j) == "and" else j
        if _below_a_hundred(tokens, after) is None:
            break
        j = after
    return (total, j) if seen else None


def _meant(value: float, tokens: list[Token], j: int, text: str) -> tuple[float, int]:
    """What the number means given what follows it: hundredths, a share, or pounds and pence."""
    word = _word(tokens, j)
    # "p." is a page and "p/w" is per week; "50p" is pence.
    if word in _MINOR or (word == "p" and text[tokens[j][2]:tokens[j][2] + 1] not in (".", "/")):
        return round(value / 100, 4), j + 1
    if (word == "c" and tokens[j][1] == tokens[j - 1][2] and not text[tokens[j][2]:tokens[j][2] + 1].isalnum()
            and (_word(tokens, j + 1) in _RATE or _word(tokens, j - 2) in ("+", "plus"))):
        # "30c" written against its number is thirty cents where it is said as a rate
        # ("30c a charge") or added to one ("2.9% + 30c"). "Room 30c" is a room.
        return round(value / 100, 4), j + 1
    if word in ("%", "percent"):
        return round(value / 100, 6), j + 1
    if word == "per" and _word(tokens, j + 1) == "cent":
        return round(value / 100, 6), j + 2
    if word in _MAJOR and value == int(value):
        joined = _word(tokens, j + 1) == "and"
        k = j + 2 if joined else j + 1
        small = _below_a_hundred(tokens, k)
        if small is None and re.fullmatch(r"[0-9]{1,2}", _word(tokens, k)):
            small = (float(_word(tokens, k)), k + 1)
        if small and small[0] > 0 and _word(tokens, small[1]) not in SCALE_WORDS:
            after = _word(tokens, small[1])
            if after in _MINOR or after == "p":
                return value + small[0] / 100, small[1] + 1
            # Without the pence named, it is pence only as it is said: two figures ("one
            # pound fifty", never "one pound five"), no "and", and nothing after it that it
            # could be a count of.
            if not joined and small[0] >= 10 and (not after.isalpha() or after in _RATE):
                return value + small[0] / 100, small[1]
    return value, j


def spans(text: str) -> list[tuple[float, int, int]]:
    """Every number a phrase says, in order: (the amount it means, where its words start,
    where they end)."""
    text = str(text or "")
    tokens, out, i = _tokens(text), [], 0
    while i < len(tokens):
        found = _number(tokens, i, text)
        if found is None:
            i += 1
            continue
        value, j = _meant(found[0], tokens, found[1], text)
        j = max(j, i + 1)
        # Rounded: 2.3 times a hundred thousand is 229999.99999999997 to a machine.
        out.append((round(value, 6), tokens[i][1], tokens[j - 1][2]))
        i = j
    return out


def numbers_in(text: str) -> set[float]:
    """Every number a phrase says, as the amount it means: "$9.5k" is 9500, "65 cents" is
    0.65, "3%" is 0.03, "two hundred quid" is 200, "one pound fifty" is 1.5, "4.5 lakh" is
    450,000, "half a million" is 500,000. Only that amount, never its parts."""
    return {value for value, _, _ in spans(text)}


#: Words of doubt before an amount, which change nothing of what it is.
_DOUBT = r"(?:(?:about|around|maybe|roughly|just|only|say|as\s+little\s+as|as\s+much\s+as)\s+)*"
#: What stands between the two ends of a range: "to" or a dash.
_BETWEEN = re.compile(r"\s*(?:-|–|—|\bto\b)\s*" + _DOUBT, re.I)
#: A range that says what each end is for: "from £400 for a porch to £7,000 for a barn",
#: "between £300 for a day and £2,000 for a week". The word that opens it, then the first
#: end; between the ends, words of one clause and no other number; then the word that
#: closes it. Read as two prices, the first listed was the price of every sale (the line
#: set, 2026-12-09).
_OPENS = re.compile(r"\b(from|between)\s+" + _DOUBT + r"$", re.I)
_CLOSES = {"from": re.compile(r"[^.;:!?()\n]*?\bto\s+" + _DOUBT, re.I),
           "between": re.compile(r"[^.;:!?()\n]*?\band\s+" + _DOUBT, re.I)}
_WORD_AFTER = re.compile(r"\s(?:" + "|".join(sorted(_MAJOR, key=len, reverse=True)) + r")\b", re.I)
_SIGN_BEFORE = re.compile(r"[^\w\s.,;:!?()'\"-]{1,3}\s?$")
_CODE_BEFORE = re.compile(r"\b([A-Za-z]{3})\s$")
#: A sign made of letters, with the full stop some put after it: "Rs. 8.5 lac", "Ksh 500".
_LETTERS_BEFORE = re.compile(r"(?<![A-Za-z])([A-Za-z]{1,3})\.?\s?$")


def _marked(text: str, start: int, end: int, code: str | None) -> tuple[int, int, bool, bool]:
    """A number with the mark of money that touches it, which is written in more ways than
    one: "£800", "£ 800", "GBP 800", "800 pounds". (where it starts with its mark, where it
    ends, whether a mark comes before it, whether one comes after.) A range was read only where a sign touched the
    number, so "from about GBP 800 ... to GBP 6,000" was two prices (the rewording set,
    2026-12-09). A code is a mark when it is written as one, in capitals, or is `code`,
    the business's own: "try" and "all" are words before they are currencies."""
    before, first = text[max(0, start - 5):start], start
    sign = _SIGN_BEFORE.search(before)
    named = _CODE_BEFORE.search(before)
    if sign:
        start -= len(sign.group(0))
    elif named and (named.group(1).upper() == (code or "").upper()
                    or (named.group(1).isupper() and money.known(named.group(1)))):
        start -= len(named.group(0))
    elif code and (letters := _LETTERS_BEFORE.search(before)) and any(code.upper() in money.could_be(w) for w in (
            {letters.group(1)} if len(letters.group(1)) == 1 and letters.group(0) == letters.group(1)
            else {letters.group(1), letters.group(1).capitalize(), letters.group(1).upper()} if len(letters.group(1)) > 1
            else ())):
        # Only as the sign of the business's own currency: "Rs" before a number is rupees
        # to a business in rupees, and two letters to any other. One letter is a sign as
        # it is written and against its number ("R480"); "room R 5" is a room.
        start -= len(letters.group(0))
    after = _WORD_AFTER.match(text, end)
    return start, (after.end() if after else end), start != first, bool(after)


def ranges(text: str, code: str | None = None) -> list[tuple[float, float, int, int]]:
    """Every range a phrase says: (one end, the other, where it starts, where it ends).
    "£800 to £1,000", "two hundred to three hundred pounds", "8-10", and "from £400 for a
    porch to £7,000 for a barn". A range is one figure the founder has not settled, so
    neither end is a figure to take. It runs from the lower to the higher, as a range is
    said: "from £20 a head, kids go to £10" is two prices. `code` is the currency the
    amounts are in, when known, for a range written with it."""
    text, out = str(text or ""), []
    found = [(value, *_marked(text, start, end, code)) for value, start, end in spans(text)]
    for (a, start, mid, _, unit_after), (b, back, end, mark_before, mark_after) in zip(found, found[1:]):
        if not a < b:
            continue
        between = text[mid:back]
        # "12 pounds to 14 staff": the unit said after the first number ends what it is a
        # number of, and a second number with no mark of money is a number of something else.
        bare_second = unit_after and not (mark_before or mark_after)
        opened = _OPENS.search(text[max(0, start - 40):start])
        if (_BETWEEN.fullmatch(between) and not bare_second) or (
                opened and _CLOSES[opened.group(1).lower()].fullmatch(between)):
            out.append((a, b, start, end))
    return out

