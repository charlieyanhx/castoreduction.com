"""Money: an amount in the business's own currency.

Until 2026-12-08 the engine knew dollars and pounds, and in places euros, each by a
one-character sign. The same made-up cafe priced sixteen ways gave no price and no
break-even for nine of them (rupees, yen, francs, kronor, pesos, rand, "4 €"); Canadian
and Australian dollars were worked out as US dollars; euros were sized in US dollars.

A currency is known by its standard three-letter code (ISO 4217), and everything about how
it is written comes from the Unicode Common Locale Data Repository, which Babel carries:
which currencies exist, which one each country uses, how many decimal places it has, and
how it is written where it is used. A Canadian writes Canadian dollars "$" and everybody
else writes "CA$", so a sign is the sign for the country the business is in. No list of
currencies is kept here.

The business's currency is said once, in the survey's record of how it reaches its
customers (reach.py), and every figure is in it.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from babel import Locale, UnknownLocaleError, numbers


def code(value: Any) -> str | None:
    """The standard code a value names, in capitals; None when it names no currency."""
    text = str(value).strip().upper() if isinstance(value, str) else ""
    return text if len(text) == 3 and numbers.is_currency(text) else None


def known(value: Any) -> bool:
    return code(value) is not None


def of_country(country: Any) -> str | None:
    """The currency a country uses today, by the country's two-letter code."""
    text = str(country).strip().upper() if isinstance(country, str) else ""
    try:
        found = numbers.get_territory_currencies(text) if len(text) == 2 else []
    except Exception:                                         # noqa: BLE001
        found = []
    return found[0] if found else None


@lru_cache(maxsize=None)
def _locale(country: str) -> Locale | None:
    """English as written in the country when there is such a thing, since the report is in
    English: a Japanese founder's report says "¥", not the full-width sign of ja_JP."""
    try:
        return Locale.parse(f"en_{country}")
    except (UnknownLocaleError, ValueError):
        return None


@lru_cache(maxsize=None)
def sign(value: Any, country: Any = None) -> str:
    """How a currency is written. In the country that uses it, as it is written there
    ("$" for Canadian dollars in Canada); anywhere else, or with no country known, the form
    that says whose it is ("CA$"). Empty for no currency."""
    known_code = code(value)
    if known_code is None:
        return ""
    home = str(country).strip().upper() if isinstance(country, str) else ""
    local = _locale(home) if home and of_country(home) == known_code else None
    return numbers.get_currency_symbol(known_code, locale=local or "en")


@lru_cache(maxsize=None)
def _by_sign() -> dict[str, frozenset[str]]:
    """Every sign a currency is written with, at home or abroad, and the currencies each
    may be: "$" is the dollar of some twenty countries, "kr" the crown of three."""
    found: dict[str, set[str]] = {}
    for currency in numbers.list_currencies():
        found.setdefault(sign(currency), set()).add(currency)
    for country in Locale("en").territories:
        currency = of_country(country) if len(country) == 2 else None
        if not currency:
            continue
        found.setdefault(sign(currency, country), set()).add(currency)
        try:
            # And as the country's own language writes it, which a founder may use.
            own = numbers.get_currency_symbol(currency, locale=Locale.parse(f"und_{country}"))
        except (UnknownLocaleError, ValueError):
            continue
        found.setdefault(own, set()).add(currency)
    return {s: frozenset(c) for s, c in found.items() if s}


def could_be(written: str) -> set[str]:
    """The currencies a written sign may mean."""
    return set(_by_sign().get(written, ()))


def principal(written: str) -> str | None:
    """The currency a sign means when nothing says which: the one written that way by
    people outside its own country. "$" is the US dollar and "£" the pound sterling to the
    world at large, though each is also the home sign of other currencies."""
    named = [c for c in could_be(written) if sign(c) == written]
    return named[0] if len(named) == 1 else None


def _words(known_code: str) -> set[str]:
    """What a currency is called in words: "pound" and "pounds" for the pound sterling."""
    names = (numbers.get_currency_name(known_code, locale="en"),
             numbers.get_currency_name(known_code, count=2, locale="en"))
    return {n.split()[-1].lower() for n in names if n and n != known_code}


@lru_cache(maxsize=None)
def _by_word() -> dict[str, frozenset[str]]:
    found: dict[str, set[str]] = {}
    for currency in numbers.list_currencies():
        for word in _words(currency):
            found.setdefault(word, set()).add(currency)
    return {w: frozenset(c) for w, c in found.items()}


def written_as(text: str, value: Any) -> list[str]:
    """Every way a text names this currency: by its code, by a sign of it, by its name in
    words. Empty when nothing in the text says it is this currency."""
    known_code = code(value)
    if not known_code or not text:
        return []
    found = [known_code] if re.search(rf"\b{known_code}\b", text) else []
    for written, codes in _by_sign().items():
        if known_code not in codes or written == known_code:
            continue
        if not written.isalnum():
            found += [written] if written in text else []
        elif re.search(rf"(?<![A-Za-z]){re.escape(written)}\s?\d|\d\s?{re.escape(written)}(?![A-Za-z])", text):
            found.append(written)                             # letters are a sign only beside a number
    return found + [w for w in sorted(_words(known_code)) if re.search(rf"\b{re.escape(w)}\b", text, re.I)]


def could_mean(written: str) -> set[str]:
    """The currencies a code, a sign or a name in words may mean: "dollars" and "$" are the
    dollar of some twenty countries; "USD" is one."""
    if code(written) == written and written not in _by_sign():
        return {written}
    return could_be(written) | set(_by_word().get(written.lower(), ())) | ({written} if code(written) == written else set())


def signs() -> frozenset[str]:
    """Every sign and code a figure's unit may open with."""
    return frozenset(_by_sign()) | frozenset(numbers.list_currencies())


def named(value: Any) -> str:
    """A currency in words with its sign, for a founder to check: "Canadian dollars (CA$)"."""
    known_code = code(value)
    return f"{numbers.get_currency_name(known_code, count=2, locale='en')} ({sign(known_code)})" if known_code else ""


def country_name(country: Any) -> str:
    """A country in words, by its two-letter code; empty for anything that is not a
    country with a currency of its own."""
    text = str(country).strip().upper() if isinstance(country, str) else ""
    return Locale("en").territories.get(text, "") if of_country(text) else ""


@lru_cache(maxsize=None)
def in_use() -> frozenset[str]:
    """The currencies some country uses today. The table also keeps every one that has
    ever been, the mark and the franc among them."""
    return frozenset(c for t in Locale("en").territories if len(t) == 2 and (c := of_country(t)))


@lru_cache(maxsize=None)
def choices() -> dict[str, list]:
    """Every country with the currency it uses, and every currency a country uses today,
    for a founder to choose from."""
    countries = sorted(([c, country_name(c), of_country(c)] for c in Locale("en").territories
                        if len(c) == 2 and country_name(c)), key=lambda row: row[1])
    used = sorted({row[2] for row in countries}, key=lambda c: named(c).lower())
    return {"countries": countries, "currencies": [[c, named(c)] for c in used]}


@lru_cache(maxsize=None)
def _own_sign(currency: str) -> str:
    """For a currency English at large writes as its code ("ZAR", "NGN"): the sign that is
    its alone, as it goes before an amount, or empty when it has none. First as English is
    written where the currency is used ("R480" in South Africa, "Ksh 500" in Kenya, spaced
    as it is there), else a sign that is not letters ("₦"). "kr" is the crown of three
    countries and is nobody's own. A founder who typed "R480" was shown "ZAR 480"
    (fourteen new businesses, 2026-12-10)."""
    for country in sorted(c for c in Locale("en").territories if len(c) == 2 and of_country(c) == currency):
        local = _locale(country)
        written = numbers.get_currency_symbol(currency, locale=local) if local else currency
        if written != currency and could_be(written) == {currency}:
            shown = numbers.format_currency(1, currency, locale=local)
            return written if written + "1" in shown or not written[-1:].isalpha() else written + " "
    marks = [s for s, codes in _by_sign().items() if codes == {currency} and not any(c.isalnum() for c in s)]
    return marks[0] if len(marks) == 1 else ""


def before(value: Any) -> str:
    """A currency's sign as it goes straight before an amount: "$" in "$4", "CHF " in
    "CHF 4". A sign made of letters stands apart from the number, so it brings its space,
    and every place that prints sign then amount is right without knowing which currency
    it has. Takes a code or a sign; empty for neither."""
    written = sign(value) or (value.strip() if isinstance(value, str) and value.strip() in signs() else "")
    if written and code(value) is None and len(could_be(written)) == 1:
        # A sign that is one currency's alone, and is how that currency is shown, is shown
        # as that currency is: "R" and "ZAR" are the rand, one way. A sign the tables give
        # to one currency that is shown another way ("C$" is filed under the córdoba) is
        # left as the founder wrote it.
        shown = before(next(iter(could_be(written))))
        if shown.strip() == written:
            return shown
    if written.isalpha() and written == code(value):
        own = _own_sign(written)
        if own:
            return own
    return written + " " if written[-1:].isalpha() else written


def show(amount: float, written: str) -> str:
    """An amount with its sign, as the report has always shown money: whole from a hundred
    up, else to the penny with no trailing noughts."""
    number = f"{amount:,.0f}" if abs(amount) >= 100 else f"{amount:,.2f}".rstrip("0").rstrip(".")
    return f"{before(written) or written}{number}"


@lru_cache(maxsize=None)
def amounts(own: str = "") -> re.Pattern:
    """An amount written sign first in running text: the sign, the number, a "k" for
    thousands. Read as a sign: anything that is not a word ("$", "CA$", "₹"), the code of
    a currency in use ("CHF 24"), and the business's own sign (`own`). Other signs that are
    plain letters are not, since "Q4" is a quarter far more often than four quetzales. A
    code that is also a word in capitals ("TOP 10") is still read: nothing here can tell."""
    read = {s for s in signs() if not s.isalnum() or s in in_use()} | ({own.strip()} if own.strip() else set())
    marks = "|".join(re.escape(s) for s in sorted(read, key=len, reverse=True))
    return re.compile(rf"(?<![A-Za-z])({marks})\s?(\d[\d,]*(?:\.\d+)?)\s?(k\b)?")


def split(unit: str) -> tuple[str, str]:
    """A figure's unit as its sign and the rest: "CHF per coffee" is ("CHF", "per coffee").
    ("", unit) when it does not open with a currency."""
    head, _, rest = (unit or "").strip().partition(" ")
    return (head, rest.strip()) if head in signs() else ("", unit or "")
