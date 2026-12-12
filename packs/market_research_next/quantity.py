"""The founder's numbers as typed quantities: read once, checked against their words, used
everywhere.

Until now every section re-read each answer by its wording, and a phrasing no pattern knew
left that business without the figure: "£32 a day per dog" gave no price, "3 batches a week"
of "48 jars" gave no capacity, and a goal in clinics was multiplied by a price per seat. A
review of eight reports on 2026-12-02 traced most critical errors to that (out/review-1202).

Here a number is a `Quantity`: what kind of figure it is, the amount, its currency, what one
amount is for (`per`), how often (`period`), what it counts (`of`), and the founder's exact
words (`said`). A `Ratio` carries the conversions founders state in passing ("5 seats a
clinic", "one batch is 48 jars"), and `Units` uses them, so a goal in clinics can be priced
per seat without guessing.

The quantities travel in the survey record as `intake["quantities"]`, beside the text
answers, which stay as they are: the readers of those answers are not touched. Who fills
them is the survey's business (it reads the answers with a model); what is accepted is
decided here, by `accepted()`: a quantity whose quote is not the founder's own words, or
whose amount is not in its quote, is refused. The calculator uses an accepted quantity
first and falls back to reading the text, so nothing changes for a record without them.
"""
from __future__ import annotations

import dataclasses
import re
import unicodedata
from typing import Any, Iterable, Mapping

from . import day_names, money, said_amount

#: What a figure is. A goal is sales coming in, pay the founder keeps, or a count of
#: customers; a ceiling is the most customers the founder can serve, not a rate.
#: A start-up cost is paid once, before opening: never a month's cost (step 8, 2026-12-10).
KINDS = ("price", "unit_cost", "fixed_cost", "capacity", "ceiling", "goal_sales", "goal_pay",
         "goal_count", "count", "startup_cost", "churn", "retention", "acquisition_cost", "commission",
         "sale_value")
#: A share of the customers each period: those who leave (churn) or those who stay (retention),
#: as the founder said it. Code turns one into the other; the reader never does (step 8).
_RATE_KINDS = frozenset({"churn", "retention"})
#: The label of a price code worked out (a commission's share of one sale), not one said.
WORKED_OUT = "worked out from the commission"
PERIODS = ("day", "week", "month", "year")
#: How many of each period a year holds, for a figure with no working days of its own.
PER_YEAR = {"day": 365, "week": 52, "month": 12, "year": 1}
#: The founder saying the business opens or works every day: seven days a week. Said of
#: opening or working, so "I post on Instagram every day" and "returns within 365 days" are
#: not the days; and "16 cuts every day" is the rate said another way (a review, 2026-12-10).
EVERY_DAY = re.compile(r"\b(?:open|opens|work|works|working|trade|trades|trading|operate|operates|operating|run|"
                       r"runs|running|available)\s+(?:\w+\s+){0,2}?(?:every\s+(?:single\s+)?day|daily|"
                       r"(?:7|seven)\s+days(?:\s+(?:a|per|each|every)\s+week)?|7\s*/\s*7|24\s*/\s*7|"
                       r"365\s+days(?:\s+a\s+year)?|all\s+week)(?!\w)", re.I)
#: Words in the same sentence that take days away: "open every day except Sunday", "not open
#: every day", "open daily but closed Mondays".
_NOT_EVERY_DAY = re.compile(r"\b(?:not|never|except|excepting|but|apart\s+from|other\s+than|bar|save|closed|shut)\b|n't\b", re.I)



def every_day_said(text: str) -> bool:
    """Whether the founder's words say the business opens or works every day of the week,
    in a sentence that takes no day away."""
    return any(EVERY_DAY.search(part) and not _NOT_EVERY_DAY.search(part)
               for part in re.split(r"(?<=[.!?;])\s+|\n", str(text or "")))


_MONEY_KINDS = frozenset({"price", "unit_cost", "fixed_cost", "goal_sales", "goal_pay", "startup_cost",
                          "acquisition_cost", "sale_value"})
_COUNT_KINDS = frozenset({"capacity", "ceiling", "goal_count", "count"})
#: The survey field a founder's correction is kept under, as their own words. A quantity
#: found there is the founder's later word on that figure and outranks an earlier one.
CORRECTIONS_FIELD = "number_corrections"
#: The figures a founder can be asked about on the review page. What they type in answer
#: to "what is your cost of each sale?" is kept under ANSWER_PREFIX + "unit_cost", and is
#: that figure whole: it stands in place of everything read for it before. A correction
#: typed without being asked is one line put right, and replaces only the line it names.
ASKED = ("price", "unit_cost", "fixed_costs", "capacity", "goal", "startup_costs", "churn", "acquisition_cost")
#: The question about the days of one cost by the day is asked under DAYS_PREFIX + that
#: line's own words (`day_key`). Its answer replaces that line and no other: asked under
#: the fixed costs, an answer naming one cost replaced every other (a review, 2026-12-11).
DAYS_PREFIX = "days_"
ANSWER_PREFIX = "number_answer_"
_ASKED_AS = {"price": "price", "unit_cost": "unit_cost", "fixed_cost": "fixed_costs", "capacity": "capacity",
             "goal_sales": "goal", "goal_pay": "goal", "goal_count": "goal", "startup_cost": "startup_costs",
             "churn": "churn", "retention": "churn", "acquisition_cost": "acquisition_cost"}
#: The kinds of figure an answer to each question may give: the figure asked for, and for the
#: price of a business paid a commission, its share and what one sale comes to.
_GIVEN_BY = {key: frozenset(kind for kind, asked in _ASKED_AS.items() if asked == key) for key in ASKED}
_GIVEN_BY["price"] = _GIVEN_BY["price"] | {"commission", "sale_value"}
_GIVEN_BY["capacity"] = _GIVEN_BY["capacity"] | {"ceiling"}
#: The kind of figure each survey answer is asked for: what a figure the reader gave no
#: kind is refused as, so the founder is asked for that figure. "One zirconia disc is $90",
#: given no kind, was refused as a "figure", matched no question, and the cost of a sale
#: stood at the one line left (the unseen sets, 2026-12-10).
_KIND_OF_ANSWER = {"business_model": "price", "unit_economics": "unit_cost", "fixed_costs": "fixed_cost",
                   "monthly_cost_estimate": "fixed_cost", "service_capacity": "capacity",
                   "success_target": "goal_sales"}


def _kind_given(item: Mapping[str, Any], field: str) -> str:
    """The kind a refused figure is named by: the reader's, else that of the answer it is in."""
    kind = str(item.get("kind") or "")
    if kind:
        return kind
    asked = next((k for k, key in _ASKED_AS.items() if field == ANSWER_PREFIX + key), None)
    return asked or _KIND_OF_ANSWER.get(field, "figure")
#: Fields code sets from where and how the quote sits in the founder's words. A reader's
#: value for them is never used.
CODE_OWNED = ("total", "context", "order", "added", "times", "every", "usual")
_IRREGULAR = {"children": "child", "people": "person", "men": "man", "women": "woman", "feet": "foot",
              "loaves": "loaf", "shelves": "shelf", "halves": "half", "knives": "knife", "scarves": "scarf",
              "leaves": "leaf", "tomatoes": "tomato", "potatoes": "potato"}
#: Nouns whose singular ends in -ie: "cookies" is "cookie", where "parties" is "party".
_IE = frozenset({"cook", "brown", "smooth", "mov", "hood", "calor", "zomb", "freeb", "vegg", "pix", "good"})


#: A word of letters in any script: "колеса", "kazán" and "dog" are each one word. Units
#: were Latin letters alone until 2026-12-10, and a count of "поста" had no unit at all:
#: the gate then raised on it and the founder's figures were lost with nothing asked (the
#: unseen sets of 2026-12-10).
_LETTERS = re.compile(r"[^\W\d_]+")


def _words(text: Any) -> list[str]:
    """The words of `text`, lower case, in any script, each with its vowel signs and other
    marks: "किलो" is one word, and not "क" and "ल" (a review, 2026-12-10)."""
    out, word = [], ""
    for c in str(text or "").lower():
        if c.isalpha() or (word and unicodedata.category(c).startswith("M")):
            word += c
        elif word:
            out.append(word)
            word = ""
    return out + ([word] if word else [])


def _unit(word: Any) -> str | None:
    """A unit as one lower-case singular noun phrase: "Dog days" -> "dog-day"."""
    if not isinstance(word, str) or not word.strip():
        return None
    parts = _words(word)
    if not parts:
        return None
    last = parts[-1]
    if last in _IRREGULAR:
        last = _IRREGULAR[last]
    elif last.endswith("ies") and len(last) > 4:
        last = last[:-3] + ("ie" if last[:-3] in _IE else "y")
    elif last.endswith(("ches", "shes", "sses", "xes", "zes")):
        last = last[:-2]                                  # batches, boxes, glasses
    elif last.endswith("s") and not last.endswith(("ss", "us", "is")) and len(last) > 3:
        last = last[:-1]
    return "-".join(parts[:-1] + [last])


def _key(word: Any) -> str | None:
    """A unit as it is compared: any noun in -ie and its plural are one unit, listed above
    or not ("selfie" and "selfies"). Never shown; `_unit` is the spelling a reader sees."""
    unit = _unit(word)
    return unit[:-2] + "y" if unit and unit.endswith("ie") and len(unit) > 3 else unit


@dataclasses.dataclass(frozen=True)
class Quantity:
    """One founder figure. `amount` is None for a cost the founder names but cannot price
    yet ("business rates I don't know"): named, never invented. `share` is a part of the
    price instead of an amount ("Square takes 3%" is a unit cost of 0.03 of the price)."""
    kind: str
    amount: float | None = None
    currency: str | None = None
    per: str | None = None
    period: str | None = None
    of: str | None = None
    share: float | None = None
    days_a_week: int | None = None
    weeks_a_year: int | None = None
    #: The days of the year a business open part of the year is open, when the founder
    #: says the number ("open 120 days a year"). A daily rate runs over these.
    days_open_a_year: int | None = None
    #: The months of the year a cost by the month or the week is paid in, when the founder
    #: says it is paid in some months only ("£80 a month from April to October"). Kept only
    #: from what the founder typed on the review page; in the survey's answers such a cost
    #: is asked (`accepted`).
    months_a_year: float | None = None
    channel: str | None = None
    vat: str | None = None
    by: str | None = None
    label: str | None = None
    #: A fixed cost that is the founder's own pay, as the reader marks it. No word pattern
    #: second-guesses it (two reviews, 2026-12-10, found each one wrong both ways): it is shown
    #: back to the founder as its own line on the review page, to confirm or correct.
    owner_pay: bool = False
    said: str = ""
    field: str = ""
    #: The founder's own total of the figures beside it ("so about £2 all in"). Set by
    #: `accepted` from the words around the quote, never by the reader.
    total: bool = False
    #: How many of a thing a cost given for each of them is paid for: "two drivers ₹15,000
    #: a month each" is that cost twice. Set by `accepted` (`_each`), never by the reader.
    times: float = 1.0
    #: A price the founder's own words call the one a sale usually comes to, or sum up
    #: from the prices beside it ("so think of it as £48 a tree"). Set by `accepted` from
    #: the words around the quote, which the reader's quote may leave out.
    usual: bool = False
    #: How many of its periods a figure is for: "€180 every two months" is 180 for 2 months,
    #: "$150 a fortnight" 150 for 2 weeks. Set by `accepted` from the founder's words.
    every: float = 1.0
    #: For a correction, the whole of what the founder typed: which earlier line it puts
    #: right is read from these words. Set by `accepted`.
    context: str = ""
    #: Where the quote sits in what the founder typed, later being larger. Set by `accepted`.
    order: int = 0
    #: Said as something more ("plus card fees of 2%"): its own clause says it adds. Set
    #: by `accepted`.
    added: bool = False

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"unknown kind {self.kind!r}")
        if self.amount is not None and (isinstance(self.amount, bool) or not isinstance(self.amount, (int, float))):
            raise ValueError("an amount is a number")
        if self.share is not None and (self.kind not in ("unit_cost", "commission", *_RATE_KINDS) or self.amount is not None):
            raise ValueError("a share is a cost of one sale or a share of customers, with no amount of its own")
        if self.kind in _RATE_KINDS and self.share is None:
            raise ValueError(f"a {self.kind} is a share of customers")
        if self.kind == "commission" and self.share is None:
            raise ValueError("a commission is a share of a sale")
        if self.amount is None and self.share is None and self.kind != "fixed_cost":
            raise ValueError(f"a {self.kind} needs its amount")
        if self.period is not None and self.period not in PERIODS:
            raise ValueError(f"unknown period {self.period!r}")
        if self.currency is not None and not money.known(self.currency):
            # Any currency there is, by its standard code (money.py). Three were known
            # until 2026-12-08, and a price in rupees, yen or francs was no price at all.
            raise ValueError(f"unknown currency {self.currency!r}")
        if self.amount is not None and (self.amount != self.amount or self.amount < 0):
            raise ValueError("an amount is a number of zero or more")
        if self.share is not None and not 0 < self.share < 1:
            raise ValueError("a share of the price is between 0 and 1")
        if self.days_a_week is not None and not 1 <= self.days_a_week <= 7:
            raise ValueError("days a week are 1 to 7")
        if self.weeks_a_year is not None and not 1 <= self.weeks_a_year <= 52:
            raise ValueError("weeks a year are 1 to 52")
        if self.days_open_a_year is not None and not 1 <= self.days_open_a_year <= 366:
            raise ValueError("days open a year are 1 to 366")
        if self.months_a_year is not None and (self.kind != "fixed_cost" or not 1 <= self.months_a_year < 12):
            raise ValueError("months a year are 1 to 11, for a cost")
        if self.vat is not None and self.vat not in ("included", "excluded"):
            raise ValueError("vat is included or excluded")
        if self.kind in _MONEY_KINDS and self.amount is not None and self.share is None and self.currency is None:
            raise ValueError(f"a {self.kind} in money needs its currency")
        # Each unit as it is kept, before it is checked: a unit with no word in it ("×")
        # is no unit, and is refused here rather than met as None later in the gate.
        object.__setattr__(self, "per", _unit(self.per))
        object.__setattr__(self, "of", _unit(self.of))
        if self.kind in _COUNT_KINDS and self.of is None:
            raise ValueError(f"a {self.kind} needs what it counts (of)")

    # ----------------------------------------------------------------- periods
    def days_a_year(self) -> int | None:
        """The days worked a year, when the founder said which days a week or weeks a year,
        or how many days of the year they are open: their own count of the year stands
        over one worked out from the week."""
        if self.days_open_a_year is not None:
            return self.days_open_a_year
        if self.days_a_week is None:
            # Weeks alone do not say the days: "46 weeks a year" was taken as seven days in
            # each (step 8, 2026-12-10). The review page asks.
            return None
        return self.days_a_week * (self.weeks_a_year or 52)

    def yearly(self) -> float | None:
        """A year of this figure: a daily rate over the days worked, a monthly one twelve
        times. None for a figure with no period or no amount."""
        if self.amount is None or self.period is None:
            return None
        if self.period == "day" and self.days_a_year():
            return self.amount * self.times * self.days_a_year() / self.every
        if self.period == "day" and self.weeks_a_year:
            # The weeks said and not the days: the most it could be is every day of those
            # weeks, and it is counted so while the days are asked (a review, 2026-12-10:
            # dropping the weeks made it every day of the year).
            return self.amount * self.times * 7 * self.weeks_a_year / self.every
        if self.period == "week" and self.weeks_a_year:
            return self.amount * self.times * self.weeks_a_year / self.every
        # Months a year only for a cost said by the month in some months; "1,500 every 3 months"
        # is four times a year by its span, and the reader's months a year (4) on top of it
        # divided it twice (set F, 2026-12-11).
        part = (self.months_a_year / 12 if self.months_a_year and self.period in ("week", "month")
                and not self.whole_year_by_span() else 1.0)
        return self.amount * self.times * PER_YEAR[self.period] * part / self.every

    def whole_year_by_span(self) -> bool:
        """Whether a cost said every few months has months a year that are only its payments
        over the whole year ("every 3 months", four times): its span says it already. Months
        that with the span do not make a year ("every 2 months, March to October") are a
        season, and stand (a review, 2026-12-11)."""
        return self.every != 1 and bool(self.months_a_year) and abs(self.months_a_year * self.every - 12) <= 0.5

    def monthly(self) -> float | None:
        year = self.yearly()
        return None if year is None else year / 12

    def month(self) -> float:
        """What this cost comes to in a month, for all of the things it is paid for: the
        one figure every sum of costs is made of."""
        return float((self.monthly() if self.period else (self.amount or 0.0) * self.times) or 0.0)

    @property
    def sign(self) -> str:
        """How the figure's currency is written before an amount in the report: the one
        form that says whose currency it is, "CA$" and not "$" for a Canadian business
        (money.before)."""
        return money.before(self.currency)

    def as_dict(self) -> dict[str, Any]:
        return {k: v for k, v in dataclasses.asdict(self).items()
                if v not in (None, "") and v is not False and k != "order" and not (k in ("times", "every") and v == 1)}

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "Quantity":
        fields = {f.name for f in dataclasses.fields(cls)}
        return cls(**{k: v for k, v in raw.items() if k in fields})


@dataclasses.dataclass(frozen=True)
class Ratio:
    """`amount` of `unit` in one `per`: "5 seats a clinic" is Ratio(5, "seat", "clinic").
    An amount of 1 between two words for the same sale ("each house is one visit") makes
    them the same unit."""
    amount: float
    unit: str
    per: str
    said: str = ""
    field: str = ""

    def __post_init__(self) -> None:
        if not self.amount or self.amount <= 0:
            raise ValueError("a ratio is a positive number")
        object.__setattr__(self, "unit", _unit(self.unit))
        object.__setattr__(self, "per", _unit(self.per))
        if not self.unit or not self.per or self.unit == self.per:
            raise ValueError("a ratio joins two different units")

    def as_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "Ratio":
        return cls(**{k: raw[k] for k in ("amount", "unit", "per", "said", "field") if k in raw})


class Units:
    """Conversions between the units a founder counts in, from the ratios they stated.
    A chain is followed ("48 jars a batch", "3 batches a week"), never guessed."""

    def __init__(self, ratios: Iterable[Ratio] = ()) -> None:
        self._edges: dict[str, dict[str, float]] = {}
        for r in ratios:
            unit, per = _key(r.unit), _key(r.per)
            self._edges.setdefault(per, {})[unit] = r.amount
            self._edges.setdefault(unit, {})[per] = 1 / r.amount

    def factor(self, from_unit: str | None, to_unit: str | None) -> float | None:
        """How many `to_unit` one `from_unit` is; None when no stated ratio connects them."""
        a, b = _key(from_unit), _key(to_unit)
        if not a or not b:
            return None
        if a == b:
            return 1.0
        seen, frontier = {a}, [(a, 1.0)]
        while frontier:
            unit, so_far = frontier.pop()
            for nxt, k in self._edges.get(unit, {}).items():
                if nxt == b:
                    return so_far * k
                if nxt not in seen:
                    seen.add(nxt)
                    frontier.append((nxt, so_far * k))
        return None

    def convert(self, amount: float, from_unit: str | None, to_unit: str | None) -> float | None:
        k = self.factor(from_unit, to_unit)
        return None if k is None else amount * k


# --------------------------------------------------------------------------- acceptance
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
          "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
          "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
          "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "a hundred": 100,
          "a thousand": 1000, "a dozen": 12, "half": 0.5, "a quarter": 0.25, "a third": 1 / 3}
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?|\b(?:" + "|".join(
    w.replace(" ", r"\s+") for w in sorted(_WORDS, key=len, reverse=True)) + r")\b", re.I)
#: Where one figure's words end: a comma, colon or full stop that is not inside a number.
_CLAUSE_END = re.compile(r"[;:!?\n]|[,.](?!\d)")
#: Words that can make an amount the founder's own total of the ones beside it. Words
#: alone decide nothing in an answer: "rent £800 so far" and "fuel £150 a month in total"
#: are single costs, and "total: £1,100" has its word outside the clause. There the
#: amount must also be the sum of the lines beside it (`_sums`), as the words path asks
#: of a total. In a correction the words are enough: the founder was telling us the figure.
_TOTAL = re.compile(r"\b(?:so(?!\s+far\b)|total(?:s|ling|led)?|altogether|overall|all[\s-]in|all\s+told|all\s+up|in\s+all|"
                    r"comes?\s+to|adds?\s+up\s+to|works?\s+out|bring(?:s|ing)\s+it\s+to)\b|=", re.I)
#: A correction that gives the whole figure rather than one line of it: it names the
#: figure, or says plainly that it is the total. Not "so" or "overall": "I forgot
#: insurance, so add £60 a month" is one more line, and read as the whole figure it left
#: £60 where £1,260 had been (fourth review, 2026-12-06).
_WHOLE_FIGURE = re.compile(r"\b(?:fixed\s+costs?|overheads?|outgoings|running\s+costs?|monthly\s+costs?|"
                           r"costs?\s+(?:are|is|come|comes|total)|cost\s+of\s+(?:a|one|each)\s+sale|"
                           r"in\s+total|all[\s-]in|all\s+told|altogether|comes?\s+to|adds?\s+up\s+to)\b", re.I)
#: A correction that adds a line rather than putting one right.
_ADDS = re.compile(r"\b(?:forgot|forgotten|also|another|plus|as\s+well|on\s+top|extra|too|missed|left\s+out|"
                   r"add|added|more)\b", re.I)
#: A clause that only says how the figure before it is billed: "..., billed annually".
_BILLED = re.compile(r"\s*(?:and\s+)?(?:is\s+|it'?s\s+|that'?s\s+)?(?:billed|paid|charged|invoiced|payable|due)\b", re.I)
#: A cost paid once is not a cost of every month.
_ONE_OFF = re.compile(r"\bone[\s-]?(?:time|off)\b|\bonce\b|\bup[\s-]?front\b", re.I)
#: The words that say a cost is paid once to open: "a £2,000 deposit", "bought outright",
#: "fitting out the shop", "to set up", "before opening".
_STARTING = re.compile(r"\b(?:one[\s-]?(?:time|off)|once|up[\s-]?front|deposit|outright|set(?:ting)?[\s-]?up|"
                       r"start(?:ing)?[\s-]?up|fit(?:ting)?[\s-]?out|to\s+(?:open|start|launch|get\s+(?:started|going))|"
                       r"before\s+(?:opening|launch|we\s+open|i\s+open|we\s+start|i\s+start))\b", re.I)
_PAID = r"[$£€]\s?[\d,.]+k?\s?"
_PERIOD_SAID = {
    "day": re.compile(r"\b(?:day|daily)\b|/\s?day\b", re.I),
    "week": re.compile(r"\b(?:week|weekly|wk|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\b|/\s?w(?:ee)?k\b", re.I),
    "month": re.compile(rf"\b(?:month|monthly|pcm)\b|/\s?mo(?:nth)?\b|{_PAID}(?:pm|p\.m\.?)(?![a-z])", re.I),
    "year": re.compile(rf"\b(?:year|yearly|annual|annually|annum|yr)\b|/\s?y(?:ea)?r\b|{_PAID}(?:pa|p\.a\.?)(?![a-z])",
                       re.I),
}
#: Any word about which days are worked, for a reader's count of them to rest on.
_DAYS_SAID = re.compile(r"\b(?:mon|tues?|wed|weds|thur?s?|fri|sat|sun)(?:s|days?|sdays?|nesdays?|urdays?)?\b|"
                        r"\bweek(?:day|end)s?\b|\bdays\b", re.I)
#: Kinds whose period, left out by the reader, is taken from the words when they name one:
#: unread, a yearly premium is a monthly cost and a monthly goal is a year's.
_PERIOD_FILLED = frozenset({"fixed_cost", "capacity", "goal_sales", "goal_pay"})
#: Something in the answer that says the price is the whole of what is paid, for a VAT
#: basis to rest on. A price that includes something named says only that: "including
#: postage" was shown back as "VAT included" (a paid run, 2026-12-09). So the tax is
#: named, or the price is said to be inclusive with nothing named as what it includes.
_VAT_SAID = re.compile(r"\bVAT\b|\btax(?:es)?\b|\ball[\s-]in\b|\b(?:all|everything|fully)(?:\s+is)?[\s-]inclu\w*|"
                       r"\binclu\w*\s+everything\b|\binclusive\b(?!\s+of\b)|"
                       r"\b(?:what|price)\s+(?:[a-z']+\s+){0,3}?pays?\b", re.I)
#: Answers about other people: what customers use today and who the rivals are. A price or
#: a cost found there is theirs, whatever kind the reader gave it; a count may still be the
#: founder's ("the two B&Bs on Fore Street").
_ABOUT_OTHERS = frozenset({"named_competitors", "status_quo"})


def _signs_in(text: str) -> set[str]:
    """The currency signs a founder's words show: the signs that are not letters, which
    cannot be a word of the sentence ("$", "£", "₹"; not "kr" or "R")."""
    return {s for s in money.signs() if s in text and not any(c.isalnum() for c in s)}


#: Words in a capacity's own clause that make it what the founder expects to begin with.
_AT_FIRST = re.compile(r"\b(?:at\s+first|initially|to\s+start(?:\s+with)?|to\s+begin\s+with|in\s+(?:the\s+)?(?:first|early)\s+"
                       r"(?:weeks?|months?|year))\b", re.I)
#: Two amounts said as a range: "£800-£1,000", "£50-100", "£10 to £20". With "to" the
#: second amount must carry its sign: "£500 to 3 suppliers" is not a range.
_RANGE = re.compile(r"[$£€]\s?\d[\d,]*(?:\.\d+)?k?\s*(?:[-–—]\s*[$£€]?|\bto\s+[$£€])\s?\d[\d,]*(?:\.\d+)?k?")


def _in_a_range(text: str, start: int, end: int, amount: float | None = None, code: str | None = None) -> bool:
    """Whether the words from `start` to `end` hold an end of a range of amounts: one
    written with its signs ("£800-£1,000"), or any range one of whose ends is `amount`
    ("two hundred to three hundred pounds", "8 to 10 pounds"). The second came with the
    reading of amounts in words (said_amount.py): until then an end said in words was
    refused for not being in its quote, and so was never taken."""
    if any(m.start() < end and start < m.end() for m in _RANGE.finditer(text)):
        return True
    if amount is None:
        return False
    from .said_amount import ranges

    near = lambda n: abs(amount - n) <= max(0.005, 0.001 * abs(n))      # noqa: E731
    return any(s < end and start < e and (near(a) or near(b)) for a, b, s, e in ranges(text, code))


def _norm(text: str) -> str:
    text = (text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"'))
    return re.sub(r"\s+", " ", text).strip().lower()


def _numbers_in(text: str) -> set[float]:
    """Every number a phrase says, in digits or words, as the amount it means: "$9.5k" is
    9500, "65 cents" is 0.65, "3%" is 0.03, "£1.2m" is 1.2 million, "two hundred quid" is
    200, "one pound fifty" is 1.5, "4.5 lakh" is 450,000. Only that amount: with the bare
    digits accepted as well, "65 cents" passed as $65. One recogniser (said_amount.py)."""
    from .said_amount import numbers_in

    return numbers_in(text)


def _amount_said(value: float, said: str) -> bool:
    # A share below one is matched within 2% of itself: 0.01 is not "0.5%", and 0.33 is "a
    # third" (two reviews, 2026-12-11).
    return any(abs(value - n) <= (0.02 * max(abs(value), abs(n)) if 0 < value < 1 else max(0.005, 0.001 * abs(n)))
               for n in _numbers_in(said))


def _find(quote: str, text: str) -> int | None:
    """Where `quote` sits in `text` as whole words and whole numbers; None when it does not.
    "£12" is not in "£125 a visit", and "5 days" is not in "15 days"."""
    at = text.find(quote)
    while at >= 0:
        end = at + len(quote)
        before, after = text[at - 1:at], text[end:end + 2]
        cut_before = quote[0].isalnum() and (before.isalnum() or (
            quote[0].isdigit() and before in (".", ",") and text[at - 2:at - 1].isdigit()))
        cut_after = quote[-1].isalnum() and (after[:1].isalnum() or (
            quote[-1].isdigit() and after[:1] in (".", ",") and after[1:2].isdigit()))
        if not cut_before and not cut_after:
            return at
        at = text.find(quote, at + 1)
    return None


def _parts(founder_text: Any) -> list[tuple[str, str]]:
    """The founder's words as (field, text) parts. A quote must sit inside one part: joined
    into one string, a quote could run from the end of one answer into the next."""
    if isinstance(founder_text, str):
        return [("", _norm(founder_text))]
    if isinstance(founder_text, Mapping):
        # Each correction is its own part (they are kept one to a line): a quote does not
        # run from one into the next, and a correction's own words are known whole.
        return [(str(k), _norm(part)) for k, v in founder_text.items() if v
                for part in (str(v).split("\n") if k == CORRECTIONS_FIELD else [str(v)]) if part.strip()]
    return [("", _norm(str(v))) for v in founder_text or [] if v]


def _clause(text: str, start: int, end: int) -> str:
    """The words one figure is said in: around the quote, out to the nearest breaks."""
    left = max((m.end() for m in _CLAUSE_END.finditer(text, 0, start)), default=0)
    right = _CLAUSE_END.search(text, end)
    return text[left:right.start() if right else len(text)]



def _own_words(clause: str, quote: str) -> str:
    """The part of a clause that is about this figure: its quote, and what follows up to
    the next figure. In "rent £800 and insurance £60 a year" the year is the insurance's."""
    at = clause.find(quote)
    if at < 0:
        return clause
    after = _NUMBER.search(clause, at + len(quote))
    return clause[at:after.start() if after else len(clause)]


def _billing(text: str, end: int) -> str:
    """The clause after a figure's own when it only says how the figure is billed:
    "$390 per seat, billed annually". Any other clause is about something else."""
    stop = _CLAUSE_END.search(text, end)
    if not stop:
        return ""
    after = _CLAUSE_END.search(text, stop.end())
    said = text[stop.end():after.start() if after else len(text)]
    return said if _BILLED.match(said) and not _NUMBER.search(said) else ""


def plain_periods(text: str) -> str:
    from . import plain
    return plain.periods(text)


def _words_after(q: "Quantity", sentences: Mapping[tuple[str, str], str] | None) -> str:
    """The founder's words just after a quote: from its end to the next number or clause
    break, found as whole words (`_find`), never another figure's."""
    sentence = after_sentence(q, sentences)
    quote = _norm(q.said or "")
    at = _find(quote, sentence) if quote and sentence else None
    if at is None:
        return ""
    rest = sentence[at + len(quote):]
    stop = min([m.start() for m in _CLAUSE_END.finditer(rest)][:1] + [m[1] for m in said_amount.spans(rest)][:1]
               + [len(rest)])
    return rest[:stop]


def after_sentence(q: "Quantity", sentences: Mapping[tuple[str, str], str] | None) -> str:
    return _norm((sentences or {}).get((q.field, q.said)) or "")


def _upto_next_number(words: str, amount: float | None) -> str:
    """`words` up to the first number after the one that is `amount`."""
    spans = said_amount.spans(words)
    mine = next((i for i, (v, _, _) in enumerate(spans) if amount is not None
                 and abs(v - amount) <= max(0.005, 0.001 * abs(v))), None)
    if mine is None or mine + 1 >= len(spans):
        return words
    return words[:spans[mine + 1][1]]


def _lead(text: str, start: int) -> str:
    """The words in a figure's own clause that lead into it: since the last number or the
    last break of a clause. "₹15,000 a month each, so ₹60,000 in all": "so" leads to the
    total, and the "each" belongs to the figure before it (2026-12-10)."""
    before = text[:start]
    cut = max([m.end() for m in _NUMBER.finditer(before)] + [m.end() for m in _CLAUSE_END.finditer(before)] + [0])
    return before[cut:]


def _led_by(text: str, start: int) -> str:
    """The words that lead up to a figure and belong to it: since the figure before it, or
    the start of its sentence. "Small £30 and large £60 and the usual is £45": "the usual"
    leads to the third and to neither of the others."""
    before = text[:start]
    cut = max([m.end() for m in _NUMBER.finditer(before)] + [m.end() for m in _SENTENCE_END.finditer(before)] + [0])
    return before[cut:]


def _summed_up(q: Quantity, lead: str, others: Iterable[Quantity], text: str) -> bool:
    """Whether a price is the founder's own sum of a sale from a price beside it: led by
    words that sum up, and equal to another price of the same answer times a number the
    answer says ("£8 a foot ... six footers ... think of it as £48 a tree"). The sum is
    what code can check; the words without it mark any fee ("postage comes to £4")."""
    if q.kind != "price" or not q.amount or not _SUMS_UP.search(lead):
        return False
    from . import plain

    said = {n for n in _numbers_in(plain.plain(text)) if n not in (0, 1)}
    return any(o is not q and o.kind == "price" and o.amount and o.field == q.field
               and any(abs(o.amount * n - q.amount) <= 1e-6 * q.amount for n in said) for o in others)


def _said_as_a_rate(quote: str, amount: float) -> bool:
    """Whether a quote says this number as a rate ("35 per cut", "1200 a month"): how a
    price or a cost is said when no sign is put on it."""
    return any(abs(value - amount) <= 1e-6 * max(abs(value), 1.0) and _RATE_NEXT.match(quote, end)
               for value, _, end in said_amount.spans(quote))


def _lead_in(text: str, start: int) -> str:
    """The words leading into a figure's clause when they hold no figure of their own:
    the "total" of "total: £1,100 a month"."""
    ends = [m for m in _CLAUSE_END.finditer(text, 0, start)]
    if not ends:
        return ""
    before = text[ends[-2].end() if len(ends) > 1 else 0:ends[-1].start()]
    return "" if _NUMBER.search(before) else before


#: A stretch of time that is how often a thing is paid and no number of months.
_NO_MONTHS = re.compile(r"\b(?:a|per|each|every|for\s+the|the\s+whole)\s+(season|term|semester)\b", re.I)
_CAPACITY_FIELD = "service_capacity"
_RATE_NEXT = re.compile(r"\s*(?:/|p/|(?:a|an|per|each|every|for)\b)", re.I)
#: A figure for more than one of its periods: (the period, how many of it).
_EVERY = re.compile(r"\bevery\s+(other|second|[2-9]|1[0-2])\s+(day|week|month|year)s?\b", re.I)
_SPANS = ((re.compile(r"\bfortnight(?:ly)?\b", re.I), ("week", 2.0)),
          # A quarter of the year, not of a pound, an hour or a mile: nothing it could be
          # a quarter of comes after it.
          (re.compile(r"\b(?:(?:a|per|each|every)\s+quarter(?!-|\s+(?!(?:for|on|in|to|and|or|plus|but|so|which|that|is|"
                      r"at|from|we|i|it|each|per|total|all|now|then)\b)[a-z])|quarterly)\b", re.I), ("month", 3.0)))


def _spanned(words: str) -> tuple[str, float] | None:
    """The period a figure's own words give it when that is several of one: "every two
    months" is ("month", 2), "a fortnight" ("week", 2), "a quarter" ("month", 3). Read as
    one month, a bill paid every two months was counted twice over (2026-12-10)."""
    from . import plain

    words = plain.plain(words)
    found = _EVERY.search(words)
    # (in full plain form here: "every two months" is "every 2 months")
    if found:
        n = found.group(1).lower()
        return found.group(2).lower(), 2.0 if n in ("other", "second") else float(n)
    return next((span for said, span in _SPANS if said.search(words)), None)


def _periods_said(text: str, unit: str | None = None, days_are_days: bool = False) -> set[str]:
    """The calendar periods a phrase names, leaving out one that is part of the unit: in
    "£45 a day per child", priced per child day, the day is what is bought. With
    `days_are_days`, a range of days' names says which days and not "a week": "Thursday to
    Sunday, five jobs a night" is a rate by the day on four days (set D, 2026-12-11)."""
    from . import plain

    inside = set((unit or "").split("-"))
    if days_are_days:
        text = _DAY_NAME.sub(" ", text)
    # With each period said one way: "$290/mth" is a month, and was no period at all
    # (2026-12-10). Only the periods: a day's name in another language is left as it is.
    return {p for p, said in _PERIOD_SAID.items() if said.search(plain.periods(text)) and p not in inside}


#: A range of days in English ("Thursday to Sunday", "Mon-Fri"): which days a capacity runs,
#: not that it is weekly. A single day ("each Friday") still says weekly (a review, 2026-12-11).
_DAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)(?:day)?s?|(?:mon|tue|wed|thu|fri|sat|sun)"
_DAY_NAME = re.compile(rf"\b(?:{_DAY})\s*(?:to|through|thru|till|until|-|–)\s*(?:{_DAY})\b", re.I)
_PERIOD_OF = {"daily": "day", "weekly": "week", "monthly": "month", "yearly": "year", "annually": "year",
              "nightly": "night", "hourly": "hour"}


def _vocabulary(parts: list[tuple[str, str]]) -> set[str]:
    """Every word the founder used, as units are compared. "weekly" is also their "week"."""
    words = {_key(w) for _, text in parts for w in _words(text)}
    return words | {_PERIOD_OF[w] for w in words if w in _PERIOD_OF}


def _in_words(unit: str | None, vocabulary: set[str]) -> bool:
    """Whether a unit is made of the founder's own words. "sale" always is: it is what the
    calculator itself calls one of whatever is sold when the founder says "£30 each"."""
    return all(w == "sale" or _key(w) in vocabulary or _stem_in(w, vocabulary) for w in (unit or "").split("-") if w)


def _stem_in(word: str, vocabulary: set[str]) -> bool:
    """A word outside English letters met with another ending: the reader writes the
    dictionary form ("человек", "άτομο") of the founder's "за человека", "ανά άτομα". English
    words are met whole, as `_key` makes them (a review, 2026-12-10)."""
    if word.isascii() or len(word) < 4:
        return False
    stem = max(4, len(word) - 2)
    return any(not v.isascii() and v[:stem] == word[:stem] for v in vocabulary if v and len(v) >= stem)


def _only(periods: set[str]) -> str | None:
    return next(iter(periods)) if len(periods) == 1 else None



def _checked(q: Quantity, text: str, at: int, field: str, vocabulary: set[str], order: int,
             weeks_given: frozenset[int] = frozenset()) -> Quantity | str:
    """`q` with every label the words can settle taken from the words, or why it is refused.
    The reader proposes; where the founder's own words say otherwise, the words stand."""
    quote = _norm(q.said)
    clause = _clause(text, at, at + len(quote))
    asked = field[len(ANSWER_PREFIX):] if field.startswith(ANSWER_PREFIX) else ""
    if asked in ASKED and q.kind not in _GIVEN_BY.get(asked, ()) | {"count"}:
        # Asked for one figure, the founder's answer gives that figure: "I keep about 13 shekel
        # from one bottle", typed in answer to the price, was read as a cost of each sale and
        # set against the price (a paid report, 2026-12-12). Anything else from it is refused,
        # and that question stays open.
        return f"{q.kind} in the answer about the {asked.replace('_', ' ')}, which gives that figure only"
    if field.startswith(ANSWER_PREFIX + DAYS_PREFIX) and q.kind != "fixed_cost":
        # The answer about one cost's days gives that cost and nothing else (a review).
        return f"{q.kind} in the answer about one cost's days, which gives that cost only"
    if field in _ABOUT_OTHERS and q.kind != "count":
        return f"{q.kind} from an answer about someone else ({field})"
    if q.kind == "capacity" and (starting := _AT_FIRST.search(clause)):
        # What the founder expects to sell to begin with is not the most they can serve:
        # the figure's own clause says which it is.
        return f"{q.kind} said as a start, not a limit ({starting.group(0)})"
    if q.kind in ("goal_sales", "goal_pay") and q.per and _unit(q.per) not in PERIODS:
        # "I keep about £6 a sale" is a margin. Read as the goal it stood as £6 a year
        # (found 2026-12-06). A goal is an amount for a period.
        return f"{q.kind} per {q.per.replace('-', ' ')}, an amount for each sale and not a goal"
    if not _in_words(q.per, vocabulary) or not _in_words(q.of, vocabulary):
        # A unit is the founder's word for what they sell or count: one they never used
        # cannot be matched to their other figures, and is the reader's invention.
        return f"{q.kind} in a unit the founder never used ({(q.per or q.of or '').replace('-', ' ')})"
    if q.kind == "price" and not _later(field) and not _in_words(q.per, _vocabulary([(field, text)])):
        # What a price is per is said where the price is said. "£35 an hour per student"
        # read as per lesson, a word from the capacity answer, made the cost of a lesson
        # and the lessons a day fit a price they were never said of (answer set, 2026-12-06).
        # A correction may lean on the answer it corrects, so this is asked of answers only.
        return f"price per {q.per.replace('-', ' ')}, which its own answer does not say"
    label = q.label if q.label and _in_words(_unit(q.label), {_key(w) for w in _words(clause)}
                                             - {"sale"}) else None
    # What is counted, without the words that only say they pay: "300 paying instructors"
    # counts instructors, the unit the price is per.
    of = "-".join(w for w in (q.of or "").split("-") if w not in ("paying", "active")) or q.of
    if q.kind in _COUNT_KINDS and of and _unit(of) in {_unit(w) for w in said_amount.MONEY_WORDS | said_amount.SCALE_WORDS}:
        # Money or a scale word is never the thing a count is of: "1,800 pounds a month" is
        # no goal of 1,800 customers (the rewording set, 2026-12-09; the guard was the older
        # reader's until 2026-12-11).
        return f"{q.kind} of {of}, which is money or a scale, not a thing counted"
    by = re.sub(r"^by\s+", "", q.by.strip(), flags=re.I) if q.by else q.by
    signs = _signs_in(quote)
    if q.currency and signs and not any(q.currency.upper() in money.could_be(s) for s in signs):
        # The sign the founder wrote cannot be this currency. A "$" may be any dollar: which
        # one is the business's to say (founder_numbers), not refused here.
        return f"{q.kind} in {q.currency}, but its quote is in {'/'.join(sorted(signs))}"
    # The period the figure's own words give it. Where they name one and the reader gave
    # another, the words stand ("£600 a year" tagged monthly); where they name none, the
    # reader's stands, since it may rest on words further off ("£600, billed annually")
    # that code reads badly: borrowing the next clause's period made "insurance £420, we
    # open daily" a daily cost (third review, 2026-12-06). The read-back shows the founder
    # each period that was used.
    days_are_days = q.kind == "capacity"
    said = _periods_said(_own_words(clause, quote), q.per or q.of, days_are_days) or _periods_said(
        _billing(text, at + len(quote)), q.per or q.of, days_are_days)
    # Whether a cost is paid once is read in its own words and the words leading into them,
    # never the rest of the sentence: "Rent is £900, and the deposit is £1,800 up front" made
    # the rent a cost paid once (a review, 2026-12-10).
    # Refused as a monthly cost on the wider words (since the last number, the reader's
    # label): a wrong refusal is a question. Accepted as paid once only on the narrow ones.
    its_words = _lead(text, at) + " " + _own_words(clause, quote)
    wide = _led_by(text, at) + " " + _own_words(clause, quote) + " " + (q.label or "")
    if q.kind == "fixed_cost" and _STARTING.search(wide) and not said:
        # Begun with its kind, as every refusal is, so the review page asks: begun "a cost
        # paid once", wages of R56,000 a month left the sum with no question (2026-12-10).
        return "fixed_cost paid once is not a monthly cost"     # "£60 once a week" is a weekly cost
    own_periods = _periods_said(_own_words(clause, quote), None)
    if q.kind in _RATE_KINDS:
        # A share of customers each period, with its period in its own words: "we lose 5% a
        # month". With none, or with one borrowed from the price beside it, it is asked; read
        # as monthly, "annual churn 20%" was a lifetime of five months (step 8, 2026-12-11).
        if len(own_periods) != 1 or len(said_amount.spans(_own_words(clause, quote))) > 1:
            # Another figure in the same words may own the period ("£20 a month and churn is
            # about 6%"): code cannot tell, so the founder is asked.
            return f"{q.kind} with no one period in its own words"
        q = dataclasses.replace(q, period=_only(own_periods))
    if q.kind == "acquisition_cost" and own_periods:
        # The cost of winning one customer has no period: "£600 a month on ads for about 20
        # new customers" is a running cost and a count, which code does not divide.
        return "acquisition_cost said with a period, which is a running cost and not the cost of one customer"
    if q.kind == "acquisition_cost" and len(said_amount.spans(_own_words(clause, quote))) > 1:
        # No other figure to divide by: "£600 on ads got me 20 customers" is asked. What one
        # amount is for ("a lead", "a click") is the reader's to say and the founder's to
        # confirm on the review page: word lists for it were wrong both ways (two reviews).
        return "acquisition_cost beside another figure in its own words"
    if q.kind == "startup_cost":
        # Paid once, before opening: the founder's words say so, or they are the answer to
        # being asked for those costs. A cost with a period of its own is not paid once.
        if said:
            return "startup_cost said with a period of its own"
        if not (field == ANSWER_PREFIX + "startup_costs" or _STARTING.search(its_words)):
            return "startup_cost not said to be paid once"
        q = dataclasses.replace(q, period=None)
    period, per = q.period, q.per
    span = _spanned(_own_words(clause, quote))
    if span and q.kind in ("fixed_cost", "goal_sales", "goal_pay"):
        # "Every two months", "a fortnight", "a quarter": the words give the period and
        # how many of it, whatever the reader made of them. For a cost of the month or a
        # goal only, whose period is always the calendar's: a price "a fortnight" is a
        # price for a fortnight of the thing, and its fortnight is its unit.
        said = {span[0]}
        period = span[0]
    if not said and q.kind in ("fixed_cost", "goal_sales", "goal_pay") and (
            unknown := _NO_MONTHS.search(_sentence(text, at))):
        # "Two students every season, £1,750 between them": a season is how often, and no
        # number of months. Taken as a month's cost it was twelve seasons a year (third
        # unseen set, 2026-12-10). Code cannot turn it into a month, so the founder is asked.
        return f"{q.kind} for a {unknown.group(1).lower()}, which is no number of months"
    if said and period not in said and (period or q.kind in _PERIOD_FILLED):
        period = _only(said) or period
    elif not said and q.kind in ("price", "unit_cost"):
        # A price is billed by the calendar only when its own words say so: a period the
        # reader adds to a price per use changes every figure after it.
        period = None
    if q.kind == "price" and per and (two := _TWO_UNITS.search(_own_words(clause, quote))):
        # "£35 an hour per student", "£30 a night per guest": the price is for one of each,
        # a student-hour. Read as "per hour" alone, two students in an hour were one sale
        # (the quantity set, 2026-12-10). Periods of the calendar are left to the period.
        first, second = _unit(two.group(1)), _unit(two.group(2))
        if (per in (first, second) and first in _SERVED and second not in _CALENDAR | _SERVED | _NOT_A_THING
                and first != second):
            per = f"{second}-{first}"
    if q.kind == "price" and period in ("day", "week"):
        # A price by the day or the week is a price for a day or a week of the thing: what
        # is sold is the dog-day. Kept as a billing period it was made a month of 30 days
        # a dog, thirty times the price (second review, 2026-12-06).
        per, period = (f"{per}-{period}" if per else period), None
    days, weeks = q.days_a_week, q.weeks_a_year
    if q.kind == "fixed_cost" and period == "day" and (days or weeks or q.days_open_a_year):
        # A cost by the day keeps the days the reader gives it only where its own answer's
        # words bear them out, as a capacity's are checked; code fills nothing in and refuses
        # nothing. Unborne, they are dropped and the question about that line's days asks
        # (`quantity_reader._cost_days`; a review, 2026-12-11: days borrowed from the
        # capacity answer closed it).
        from . import plain

        worded = plain.plain(text)
        heard = day_names.days_a_week_said(worded)
        # The count code reads, or where it reads none, the reader's said as a number of days
        # in the answer ("he works the six days"); never one borrowed from another answer.
        days = days if days is not None and (heard == days if heard is not None else day_names.counted(text, days)) else None
        weeks = weeks if weeks and day_names.weeks_said(worded, weeks) and (
            day_names.weeks_a_year_said(worded) in (None, weeks)) else None
        q = dataclasses.replace(q, days_open_a_year=q.days_open_a_year if q.days_open_a_year and day_names.counted(
            text, q.days_open_a_year) and q.days_open_a_year <= 7 * (weeks or 53) else None)
    if q.kind == "capacity":
        from . import plain

        # The days and weeks are the reader's count, checked against the answer in its plain
        # form ("thirty-eight weeks a year" is 38 weeks; the rewording set, 2026-12-10). Code
        # never fills one in (one reader per figure, 2026-12-11): a count its words do not
        # bear out is left unset, and the review page asks a rate by the day for its days.
        worded = plain.plain(text)
        heard = day_names.days_a_week_said(worded)
        # Where the answer says the days plainly the reader's count must be that one; where
        # it speaks of days in a way code does not count ("alternate Saturdays", "closed
        # Mondays"), in any language, the reader's count stands; where it says nothing of
        # days, there is none.
        spoken = _DAYS_SAID.search(text) or day_names.named(text)
        days = (days if (days is not None and (days == heard if heard is not None else spoken)) else None
                ) if period == "day" else None
        if period == "day" and days is None and heard is None and every_day_said(text):
            days = 7          # "open every day", "open seven days a week": the founder's own words
        # The weeks: the reader's count, from any record of this answer, where the answer
        # says that number of weeks and not as weeks off ("48 weeks a year", "call it 30
        # weeks"), and where a number of weeks a year it says is not another. One such
        # number, or none is taken.
        counted = day_names.weeks_a_year_said(worded)
        said = {n for n in weeks_given | ({q.weeks_a_year} if q.weeks_a_year else set())
                if day_names.weeks_said(worded, n) and (counted is None or n == counted)}
        weeks = said.pop() if len(said) == 1 else None
        # A number of days open the words bear out is the founder's own count of the year,
        # and makes the weeks no matter ("60 rides a day, 10 weeks a year, 60 days in all").
        counted_days = bool(q.days_open_a_year and period == "day" and day_names.counted(text, q.days_open_a_year)
                            and q.days_open_a_year <= 7 * (counted or 53))
        if weeks is None and period in ("day", "week") and not _later(field) and not counted_days and (
                other := day_names.weeks_in_other_words(text)):
            # Weeks counted in another language ("socotim 30 de saptamani"): whether they
            # are worked, shut ("cierro 3 semanas"), every other one ("cada 2 semanas") or a
            # course's length is said in the words around them, which code reads in English
            # only. Left unread the rate ran 52 weeks, in silence (the unseen sets,
            # 2026-12-10). The founder is asked; what they type in answer is their word, and
            # stands.
            return f"{q.kind} over {other[0]:g} weeks said in words read in English only"
        if weeks is None and period in ("day", "week") and not _later(field) and not counted_days and (
                placed := [v for v, _, _ in said_amount.spans(worded) if 1 <= v <= 52 and v == int(v)
                           and day_names.weeks_said(worded, int(v))]):
            # Weeks said as worked ("which I count as 30 weeks") that no reading placed: the
            # reader gave none, so the rate ran 52 weeks in silence (a fourth reading of the
            # unseen sets, 2026-12-10). Asked, as weeks said in another language are.
            return f"{q.kind} over {placed[0]:g} weeks said in words read in English only"
    # The days open in the year are the founder's own number or none: one the answer never
    # says is the reader's sum of a season, and is dropped as an unsaid amount is refused.
    # It is said as a number of days ("120 seats" is not days open), and is no more than
    # the weeks worked allow.
    # The weeks the words say bound it as a check, whether or not a reading placed them.
    bound = weeks or (day_names.weeks_a_year_said(plain_periods(text)) if q.days_open_a_year else None)
    open_days = q.days_open_a_year if q.kind == "fixed_cost" else q.days_open_a_year if (q.kind == "capacity" and period == "day" and q.days_open_a_year is not None
                                       and day_names.counted(text, q.days_open_a_year)
                                       and q.days_open_a_year <= 7 * (bound or 53)) else None
    vat = q.vat if q.vat and _VAT_SAID.search(text) else None
    return dataclasses.replace(q, per=per, period=period, days_a_week=days, weeks_a_year=weeks, vat=vat,
                               days_open_a_year=open_days, times=1.0, every=span[1] if span and period == span[0] else 1.0,
                               usual=q.kind == "price" and bool(_SAID_AS_AVERAGE.search(_led_by(text, at) + " " + _own_clause(q))),
                               label=label, of=of, by=by, field=field, order=order,
                               total=bool(_TOTAL.search(clause) or _TOTAL.search(_lead_in(text, at))),
                               added=bool(_ADDS.search(clause)),
                               context=text if field == CORRECTIONS_FIELD or field.startswith(ANSWER_PREFIX) else "")


#: Room for a position inside one part of what the founder typed (`Quantity.order`).
_PART = 1_000_000


def _part_of_the_year(months: Any) -> float | None:
    """The months a year the reader says a cost is paid in, when fewer than twelve; given
    as a number or as text ("3")."""
    try:
        value = float(str(months).strip()) if not isinstance(months, bool) and months is not None else None
    except ValueError:
        return None
    return value if value is not None and 1 <= value < 12 else None


def _after_amount(text: str, at: int, quote: str, figure: float | None) -> str:
    """The founder's words after a figure's amount, to the next amount or the end of its
    sentence: where they say what the amount is for ("a month from April to October"). Not
    the words of the figures beside it ("Rent £600, plus the pitch £80 from April")."""
    place = _amount_place(figure, text, at, quote)
    start = place[1] if place else at + len(quote)
    # A span said straight after the amount is its own ("300 every 2 months, March to
    # October"): its number is no next amount, or the months after it went unread (a review,
    # 2026-12-11).
    lead = re.match(r"[\s,]*", text[start:]).end()
    span = _EVERY.match(text, start + lead)
    end = _NEXT_AMOUNT.search(text, span.end() if span else start)
    return text[start:end.start() if end else len(text)]


_NEXT_AMOUNT = re.compile(r"\d|(?<!\d)[.!?;](?!\d)|\n")


def _later(field: str) -> int:
    """How late a part is in what the founder typed: an answer to being asked, then an
    unasked correction, then the survey's own answers."""
    return 2 if field.startswith(ANSWER_PREFIX) else 1 if field == CORRECTIONS_FIELD else 0


def accepted(raw: Iterable[Mapping[str, Any]], founder_text: Any) -> tuple[list[Quantity], list[Ratio], list[str]]:
    """The quantities and ratios a record may use, and why each other one was refused.

    A value is used only when its quote is the founder's own words, found whole inside one
    of their answers, and its number is in that quote as the amount it means: an extractor
    that paraphrases or computes is refused, never trusted (2026-12-02; see
    extractor-paraphrase-is-not-founder-speech). Its period, working days, VAT basis, the
    answer it came from and whether it is the founder's own total are then taken from the
    words around the quote (`_checked`), so a wrong label from the reader cannot pass
    (review, 2026-12-06). `founder_text` is the answers by field, or their text.
    A worked total ("so like 120 a month") is the founder's own words and passes.

    Words the founder typed later stand over the same words typed before: a quote found in
    a correction and in the answer it corrects is the correction's. Asked "which is
    right?", founders retype the figure they meant, in the words they first used."""
    parts = _parts(founder_text)
    vocabulary = _vocabulary(parts)
    quantities, ratios, refused, seen = [], [], [], set()
    sentences: dict[tuple[str, str], str] = {}
    weeks_given = _given(raw, "weeks_a_year", 52)
    led: dict[int, tuple[str, str]] = {}
    places: list[tuple | None] = []
    for item in raw or []:
        if not isinstance(item, Mapping):
            refused.append("not an object")
            continue
        if not item.get("kind") and item.get("amount") is None and not item.get("ratio") and (
                item.get("days_a_week") or item.get("weeks_a_year")):
            # The days or weeks alone, on a record of their own. The weeks are read by
            # `_given` and checked against the words; the days are counted from the words
            # by code or not at all.
            continue
        # A quote's closing stop is not its words: kept, the words read around it ran on into
        # the next sentence, and "once a year" there made a monthly wage a cost paid once
        # (the line set, 2026-12-10).
        said = str(item.get("said") or "").strip().rstrip(".!?;:").rstrip()
        quote = _norm(said)
        hint = str(item.get("field") or "")
        found = [(order, field, text, _find(quote, text)) for order, (field, text) in enumerate(parts)] if quote else []
        found = [f for f in found if f[3] is not None]
        if not found:
            refused.append(f"{_kind_given(item, hint)} quote not in the founder's answers: {said[:80]!r}")
            continue
        # Which part the quote is from, when it is in several. The answer to being asked
        # for this very figure claims it. A correction claims it only when the reader says
        # the item came from a correction: "£40" also turning up in a correction about
        # something else does not make the price a correction (third review).
        asked = ANSWER_PREFIX + _ASKED_AS.get(str(item.get("kind") or ""), "-")
        later = [f for f in found if f[1] == asked] or (
            [f for f in found if _later(f[1])] if _later(hint) else [])
        order, field, text, at = (max(later, key=lambda f: (_later(f[1]), f[0])) if later
                                  else next((f for f in found if f[1] == hint), found[0]))
        if (field.startswith(ANSWER_PREFIX + UNITS_PREFIX) and item.get("kind") in ("capacity", "count", "ceiling")
                and item.get("of") and item.get("per") and not item.get("period") and item.get("amount")):
            # Asked whether one of the unit sold is one of another, "No. One tour carries up to
            # 11 heads" says how many of the one are in the other: that conversion, never a
            # capacity with no period (set F, 2026-12-11).
            item = {"ratio": True, "amount": item["amount"], "unit": item["of"], "per": item["per"], "said": said,
                    "field": field}
        try:
            if item.get("ratio") or ("unit" in item and "per" in item and "kind" not in item):
                ratio = Ratio.from_dict({**item, "field": field})
                if not _in_words(ratio.unit, vocabulary) or not _in_words(ratio.per, vocabulary):
                    refused.append(f"ratio between units the founder never used: {said[:80]!r}")
                    continue
                if ratio.amount == 1:
                    # No number to check, so the two units must both be in the quote.
                    words = {_key(w) for w in _words(quote)}
                    if not {_key(w) for w in f"{ratio.unit}-{ratio.per}".split("-")} <= words:
                        refused.append(f"ratio of one, but its units are not in its quote: {said[:80]!r}")
                        continue
                elif not _amount_said(ratio.amount, quote):
                    refused.append(f"ratio {ratio.amount:g} not in its quote: {said[:80]!r}")
                    continue
                ratios.append(ratio)
                continue
            months = _part_of_the_year(item.get("months_a_year")) if item.get("kind") == "fixed_cost" else None
            q = Quantity.from_dict({**{k: v for k, v in item.items() if k not in CODE_OWNED and k != "months_a_year"},
                                    "months_a_year": months})
        except (TypeError, ValueError) as exc:
            refused.append(f"{_kind_given(item, field)} could not be read ({exc}): {said[:80]!r}")
            continue
        figure = q.share if q.share is not None else q.amount
        article = _ARTICLE_BEFORE.search(text, max(0, at - 4), at) if figure is not None else None
        if article and _amount_said(figure, quote) and not _amount_said(figure, text[article.start():at + len(quote)]):
            # The other way round: "buck fifty a head" read as 50, where the founder wrote
            # "a buck fifty a head". The words the founder wrote mean another amount.
            refused.append(f"{q.kind} {figure:g} is not what its words say with the \"{article.group(1)}\" "
                           f"before them: {said[:80]!r}")
            continue
        if article and not _amount_said(figure, quote) and _amount_said(
                figure, text[article.start():at + len(quote)]):
            # The reader cut the "a" an amount begins with: "buck fifty a head" is fifty,
            # and the founder wrote "a buck fifty a head". The figure is checked against
            # the founder's whole words, which are put back (a paid run, 2026-12-10: the
            # founder was asked about two figures already read).
            at, quote = article.start(), text[article.start():at + len(quote)]
            said = f"{article.group(1)} {said}"
            q = dataclasses.replace(q, said=said)
        if figure is not None and not _amount_said(figure, quote):
            refused.append(f"{q.kind} {figure:g} not in its quote: {said[:80]!r}")
            continue
        marked = _money_in(said, q.currency) if q.kind in _MONEY_KINDS and q.share is None and q.amount is not None else []
        if marked and not any(abs(m - q.amount) <= 1e-6 * max(abs(m), 1.0) for m in marked) and not _said_as_a_rate(
                said, q.amount):
            # The quote marks an amount as money and this is another number in it, one not
            # said as a rate: "a 5 kW system is around Rs. 8.5 lac" was read as a price of
            # 5 (third unseen set, 2026-12-10). Where a quote says which number is the
            # money, that is the money. "35 per cut, kids 20 pounds" is still two prices.
            refused.append(f"{q.kind} {q.amount:g} is not the amount of money in its quote: {said[:80]!r}")
            continue
        if q.kind in _MONEY_KINDS and q.share is None and _in_a_range(text, at, at + len(quote), q.amount, q.currency):
            # "£800-£1,000" is one figure the founder has not settled, not two to add: a
            # live reading summed such a range (found 2026-12-07). Neither end is taken;
            # the review page asks.
            refused.append(f"{q.kind} from a range, not one figure: {said[:80]!r}")
            continue
        # Later is by where the words sit: first by the part they are in, then by where
        # in that part, so what follows a figure in one answer is known to follow it.
        checked = _checked(q, text, at, field, vocabulary, order * _PART + min(at, _PART - 1),
                           weeks_given.get(field, frozenset()))
        if isinstance(checked, str):
            refused.append(f"{checked}: {said[:80]!r}")
            continue
        if checked.kind == "fixed_cost" and checked.period in ("week", "month") and not _later(field) and not (
                checked.whole_year_by_span() and not day_names.part_of_the_year(_after_amount(text, at, quote, figure))) and (
                checked.months_a_year or day_names.part_of_the_year(_after_amount(text, at, quote, figure))):
            # A cost by the month paid in some months only ("FB ads 15k a month during the
            # season, Feb to May and Aug to Nov") was counted for twelve (the unseen sets,
            # 2026-12-10). How many months is in words code cannot check in every language
            # ("только летом"), so the reader says when the founder limits it, code looks
            # for months named after the amount, and either way the founder is asked.
            # What the founder types on the review page is their answer, and stands with
            # its months (`months_a_year`).
            refused.append(f"fixed_cost paid in some months of the year only: {said[:80]!r}")
            continue
        same = (checked.kind, figure, quote, field, checked.per, checked.of)
        if same in seen:
            continue        # the same figure listed twice is one figure
        seen.add(same)
        # One place in the founder's words is one figure, however much of the sentence
        # around it a record quotes: "Rent $2,100 a month" and "$2,100 a month" were two
        # rents, added (2026-12-10). The record that quotes more of the words is kept.
        place = _amount_place(figure, text, at, quote)
        # The same words quoted whole by two records with different units are two figures
        # that happen to share an amount ("$50 a session, $50 for kids"); words that only
        # overlap are one figure read twice.
        twin = next((i for i, (o, where) in enumerate(zip(quantities, places))
                     if place is not None and where == (order, *place) and o.kind == checked.kind
                     and (o.said != checked.said or (o.per, o.of) == (checked.per, checked.of))), None)
        if twin is not None:
            # The record whose words hold this amount alone is the one that means it; of
            # two such, the one that quotes more of the sentence around it.
            if _plainer(checked.said, quantities[twin].said):
                led.pop(id(quantities[twin]), None)
                quantities[twin] = checked
                sentences[(field, checked.said)] = _sentence(text, at)
                led[id(checked)] = (_led_by(text, at), text)
            continue
        # By the part the words are in: two corrections on their own lines are two places.
        places.append((order, *place) if place is not None else None)
        quantities.append(checked)
        sentences[(field, checked.said)] = _sentence(text, at)
        led[id(checked)] = (_led_by(text, at), text)
    quantities = [dataclasses.replace(q, usual=True) if _summed_up(q, led[id(q)][0], quantities, led[id(q)][1]) else q
                  for q in quantities]
    kept = []
    for q in quantities:
        each = _each(q, quantities, sentences)
        if isinstance(each, str):
            refused.append(f"{each}: {q.said[:80]!r}")
        else:
            kept.append(each)
    return kept, ratios, refused


#: "each bin", "per rider": the thing a figure is for each of, in its own words.
_EACH_OF = re.compile(r"\b(?:each|every|per)\s+([a-z]+)\b", re.I)
#: Words of the calendar, left to a figure's period and never made a unit of it.
_CALENDAR = frozenset({*PERIODS, "annum", "fortnight", "quarter", "yr", "mo", "mth", "wk", "term", "season", "semester",
                       "daily", "weekly", "monthly", "yearly", "annually", "annual", "quarterly", "fortnightly", "nightly"})
#: Words after "each" that are no thing: "each of them", "each one", "each time".
_NOT_A_THING = frozenset({"of", "the", "a", "an", "one", "other", "time", "times", "and", "or", "to", "in", "at",
                          "for", "with", "is", "was", "way", "pay", "paid"})
#: The units a stretch of service is sold in, which a price can be for each person of.
_SERVED = frozenset({"hour", "hr", "night", "minute", "min", "session", "lesson", "class", "shift", "visit"})
#: A price for one of each of two things: "an hour per student", "a night per guest".
_TWO_UNITS = re.compile(r"\b(?:a|an|per|each)\s+([a-z]+)\s+(?:per|a|an|each|for\s+each)\s+([a-z]+)\b", re.I)
#: The article an amount said in words begins with: "a hundred", "a buck fifty", "an eighth".
_ARTICLE_BEFORE = re.compile(r"\b(a|an)\s+$", re.I)


def _amount_place(figure: float | None, text: str, at: int, quote: str) -> tuple[int, int] | None:
    """Where in the founder's words a figure's own amount is: (start, end) in `text`.
    None when code cannot place it (a share, or an amount it reads only another way)."""
    if figure is None:
        return None
    # Placed only where the quote says the amount once: "rent £500, adverts £500 a month"
    # holds two figures of 500, and which one a record means is not code's to guess (a
    # review, 2026-12-10: the rent was merged into the adverts and lost).
    found = [(at + start, at + end) for value, start, end in said_amount.spans(quote)
             if abs(value - figure) <= max(0.005, 0.001 * abs(value))]
    return found[0] if len(found) == 1 else None


def _plainer(said: str | None, other: str | None) -> bool:
    """Whether `said` is the better quote of one figure than `other`: the one that holds
    no other amount, and of two alike the one with more words around the amount."""
    def score(text: str | None) -> tuple[bool, int]:
        return len(said_amount.spans(text or "")) == 1, len(text or "")
    return score(said) > score(other)


def _given(raw: Any, name: str, most: int) -> dict[str, frozenset[int]]:
    """The weeks a year, or the days a week, the reader gave, by the answer each was read
    from, on whatever record it put them ("40 a week" on one, "I work 48 weeks" on another)."""
    out: dict[str, set[int]] = {}
    for item in raw or []:
        n = item.get(name) if isinstance(item, Mapping) else None
        if isinstance(n, (int, float)) and not isinstance(n, bool) and 1 <= n <= most and n == int(n):
            out.setdefault(str(item.get("field") or ""), set()).add(int(n))
    return {field: frozenset(found) for field, found in out.items()}


_MONEY_WORD_IN = re.compile(r"\b(?:" + "|".join(sorted(said_amount.MONEY_WORDS, key=len, reverse=True)) + r")\b", re.I)


def _money_in(quote: str, code: str | None) -> list[float]:
    """The amounts a quote marks as money: with a sign, a code or a money word on them."""
    out = []
    for value, start, end in said_amount.spans(quote):
        _, _, before, after = said_amount._marked(quote, start, end, code)
        if before or after or _MONEY_WORD_IN.search(quote[start:end]):
            out.append(value)
    return out


#: The founder's word that a cost is for each of several.
_EACH_SAID = re.compile(r"\b(?:each|apiece|a\s+piece|per\s+(?!day\b|week\b|month\b|year\b)[a-z]+)\b", re.I)


_SENTENCE_END = re.compile(r"[.!?](?=\s|$)|\n")


def _sentence(text: str, at: int) -> str:
    """The sentence of `text` that position `at` is in."""
    left = max((m.end() for m in _SENTENCE_END.finditer(text, 0, at)), default=0)
    right = _SENTENCE_END.search(text, at)
    return text[left:right.start() if right else len(text)]


def _each(q: Quantity, quantities: list[Quantity], sentences: Mapping[tuple[str, str], str] | None = None) -> Quantity | str:
    """`q` with how many of a thing it is for, when it is given for each of them, or why
    it is refused. "Two drivers ₹15,000 a month each" is that cost twice; "each van is out
    5 nights a week" with four vans is twenty nights. Counted once whatever the count, a
    kitchen with two riders was shown a third short of its costs (the line set, 2026-12-09).

    A figure is for each of several when the founder's own words say so ("each", "apiece",
    "per rider"), or when it is a cost by the hour. What it is for each of is not the thing
    sold: a cost for each sale is a cost of each sale. It is multiplied by the one count of
    that thing the same answer holds: the thing the reader names, or, where it names none,
    the one thing counted in the cost's own sentence ("2 farm boys, 50k each monthly"). A
    cost said to be for each of several
    with no such count is not a figure for a month, and is refused, so that the founder is
    asked (fourteen new businesses, 2026-12-10: "25 hrs a week at $65 an hour" stood as $65
    a month). So is a capacity (2026-12-11)."""
    if q.kind not in ("fixed_cost", "capacity") or q.amount is None:
        return q
    # The founder's clause around the quote, not the quote alone: "5 nights a week" quoted
    # from "each van is out about 5 nights a week" lost the vans (2026-12-10).
    # The figure's own words, up to the next number: "12 jobs a day across all of them with
    # each van doing 4" is a total, and the "each" belongs to the 4. Words leading into the
    # quote are not read: reading them made "fuel £300 a month" after "£400 a month each" a
    # cost for each van (two reviews, 2026-12-10). Where the reader quotes too little, the
    # number left out of every quote is asked (quantity_reader._uncovered).
    whole = _own_clause(q) or q.said
    own = _upto_next_number(whole, q.amount)
    per = q.per if q.per and _unit(q.per) not in PERIODS else None
    named = next((m for m in _EACH_OF.finditer(plain_periods(own))
                  if _unit(m.group(1)) not in _CALENDAR | _NOT_A_THING), None)
    if per is None and named:
        per = _unit(named.group(1))       # "each bin": the thing it is for, in its own words
    if own != whole and _EACH_SAID.search(plain_periods(own)):
        # Another number follows in the same words, and the "each" may be its own ("12 jobs
        # a day across all of them with each van doing 4"): code cannot tell, so a capacity
        # is asked, a capacity as a cost: "10 cuts a day each, the three of us" stood as 10 in
        # silence once nothing read the words a second time (one reader per figure, 2026-12-11).
        return f"{q.kind} given for each of several, beside another figure in the same words"
    if not _EACH_SAID.search(plain_periods(own)) and not (q.kind == "fixed_cost" and per and _unit(per) == "hour"):
        # No "each" in the figure's own words. One just after the quote, naming a thing the
        # same answer counts ("2 techs at $62K/yr each" quoted as "$62K/yr"), may make it a
        # figure for each of them, or belong to another clause ("rent £1,200 a month and I see
        # each client"): code cannot tell, so the founder is asked; never multiplied, never
        # dropped in silence (three reviews, 2026-12-10 and 11).
        after = _words_after(q, sentences)
        m = next((m for m in _EACH_OF.finditer(plain_periods(after)) if _unit(m.group(1)) not in _CALENDAR | _NOT_A_THING),
                 None)
        if m and any(o.kind == "count" and o.of and o.field == q.field and _key(o.of) == _key(_unit(m.group(1)))
                     for o in quantities):
            return f"{q.kind} may be for each {_unit(m.group(1))}, said after its own words"
        if after and _EACH_SAID.search(plain_periods(after)) and not m and any(
                o.kind == "count" and o.field == q.field and _norm(o.said) in _norm(after_sentence(q, sentences))
                for o in quantities):
            return f"{q.kind} may be for each of several, said after its own words"
        return q
    hourly = q.kind == "fixed_cost" and bool(per) and _unit(per) == "hour"
    from . import plain

    # With periods said one way: "£250 each month" is a month's cost, not one for each of several.
    if not hourly and not _EACH_SAID.search(plain.periods(own)):
        return q
    if q.kind == "fixed_cost" and per and any(o.kind == "price" and o.per and _key(o.per) == _key(per) for o in quantities):
        return q          # a cost for each sale is a cost of each sale, not of each of several
    beside = [o for o in quantities if o.kind == "count" and o.amount and not o.period and o.field == q.field
              and o.of and o.amount >= 1 and o.amount == int(o.amount)]
    if per:
        counts = {float(o.amount) for o in beside if _key(o.of) == _key(per)}
    else:
        sentence = _norm((sentences or {}).get((q.field, q.said)) or own)
        counts = {float(o.amount) for o in beside if _norm(o.said) in sentence}
    if len(counts) == 1:
        return dataclasses.replace(q, times=counts.pop())
    times = _CALENDAR | {"hour", "hr", "night", "minute", "min", "shift", "evening", "morning", "afternoon"}
    said_each = {_unit(m.group(1)) for m in _EACH_OF.finditer(plain_periods(own))} | ({_unit(per)} if per else set())
    things = {t for t in said_each if t and t not in times | _NOT_A_THING and not day_names.named(t)}
    if q.kind == "capacity" and not things and said_each:
        # "3 weddings each Friday", "40 covers per night", "each night we can do 40": the
        # rate's own time, not one for each of several things. Only where no each or per names
        # a thing: "each groomer does 6 dogs per shift" and "per van we do 12 drops each
        # morning" are for each of several (two reviews, 2026-12-11).
        return q
    # With no one count beside it, a capacity for each of several is asked as a cost is:
    # "each chair can do 8 cuts a day" with the chairs counted in another answer, or "14 a
    # day each, me and Robin", stood as said for one once nothing read the words again.
    of = f"each {per}" if per else "each of several"
    return f"{q.kind} given for {of}, with no one count of them beside it"


# --------------------------------------------------------------------------- reading
def _is_answer(q: Quantity) -> bool:
    """The founder's answer to being asked for this very figure on the review page."""
    return q.field == ANSWER_PREFIX + _ASKED_AS.get(q.kind, "-")


def _is_correction(q: Quantity) -> bool:
    return (q.field == CORRECTIONS_FIELD or q.field.startswith(ANSWER_PREFIX)) and not _is_day_answer(q)


def _is_day_answer(q: Quantity) -> bool:
    """The founder's answer to the question about one cost by the day (`day_key`)."""
    return q.field.startswith(ANSWER_PREFIX + DAYS_PREFIX)


def day_key(q: Quantity, nth: int = 1) -> str:
    """The question about the days of one cost by the day: named by the answer it is in and
    its amount (and which of several alike it is), so its answer is that line's, never the
    whole of the fixed costs, and the name holds however the line is worded or quoted."""
    amount = f"{float(q.amount or 0):g}".replace(".", "_")
    return f"{DAYS_PREFIX}{q.field or 'cost'}_{amount}" + (f"_{nth}" if nth > 1 else "")


def day_keys(lines: list[Quantity]) -> dict[int, str]:
    """`day_key` for each line by the day, by id: the second of two alike is the second."""
    seen: dict[str, int] = {}
    out = {}
    for q in sorted((q for q in lines if q.period == "day"), key=lambda q: q.order):
        base = day_key(q)
        seen[base] = seen.get(base, 0) + 1
        out[id(q)] = day_key(q, seen[base])
    return out


def _day_answered(q: Quantity, answers: list[Quantity], key: str | None) -> Quantity:
    """`q`, or the founder's answer about its days in its place: the latest figure read from
    the answer to that line's own question, with the line's name and whose pay it is."""
    mine = [a for a in answers if key and a.field == ANSWER_PREFIX + key]
    if not mine:
        return q
    answer = max(mine, key=lambda a: a.order)
    return dataclasses.replace(answer, label=q.label or answer.label, owner_pay=q.owner_pay or answer.owner_pay)


def _latest(items: list[Quantity]) -> Quantity | None:
    """The founder's last word on a figure: their answer to being asked for it, else their
    latest correction, else the first stated. Which the reader listed first decides
    nothing: later is by where the words sit in what the founder typed."""
    answers = [q for q in items if _is_answer(q)]
    corrected = [q for q in items if _is_correction(q)]
    later = answers or corrected
    return max(later, key=lambda q: q.order) if later else min(items, key=lambda q: q.order, default=None)


#: Words a correction uses to speak of the figure itself, which name no line of it.
_OF_THE_FIGURE = frozenset({"fixed", "overhead", "outgoing", "running", "monthly", "sale", "figure", "true",
                            "real", "said", "spend", "everything", "come", "overall", "altogether", "thought",
                            "nearer", "closer", "more", "less", "than"})


def _whole(q: Quantity) -> bool:
    """Whether an unasked correction gives the whole figure rather than one line of it: it
    speaks of the figure, does not say it is adding, and names nothing else. "The insurance
    costs are now £70 a month" names the insurance, and read as the whole figure it left
    £70 where £1,270 belonged (fifth review, 2026-12-06)."""
    return bool(q.context and q.field == CORRECTIONS_FIELD and _WHOLE_FIGURE.search(q.context)
                and not _ADDS.search(q.context) and not _content(q.context, q.per, q.of) - _OF_THE_FIGURE)


_STOP = frozenset({"the", "and", "for", "now", "has", "have", "are", "was", "per", "month", "week", "year",
                   "day", "about", "gone", "from", "with", "that", "this", "its", "our", "new", "going",
                   "actually", "really", "each", "every", "cost", "costing", "pay", "paying", "will", "not",
                   "forgot", "also", "another", "one", "off", "all", "told", "total"})


def _content(text: str | None, *units: str | None) -> set[str]:
    """The words of a phrase that say what it is about, as units are compared."""
    skip = {_key(w) for unit in units for w in (unit or "").split("-") if w}
    return {_key(w) for w in _words(text) if len(w) >= 3} - _STOP - skip


def _settle(items: list[Quantity]) -> tuple[list[Quantity], dict[int, Quantity]]:
    """The lines of one figure after the founder's corrections, and for each correction
    that took a line's place, the line first stated there (by id of the correction).

    Their answer to being asked for the figure is the figure: nothing else stands. A
    correction typed unasked puts one line right. It replaces the line it names: the one
    whose whole name is in what the founder typed ("storage has gone up, the unit is £110 a
    month" replaces "storage unit £90 a month"), a later correction of the same line
    included. A correction that names no line is a cost they had left out: "I forgot the
    van fuel" shares a word with "van insurance" and is not it. Corrections are taken in
    the order typed; when one sentence gives several figures, each must name its line in
    its own words. Matched by a label alone, a correction was added beside the line it
    corrected and the cost counted twice (live reading, 2026-12-06)."""
    answers = [q for q in items if _is_answer(q)]
    if answers:
        return sorted(answers, key=lambda q: q.order), {}
    lines = [q for q in items if not _is_correction(q)]
    free = sorted((q for q in items if _is_correction(q)), key=lambda q: q.order)
    several = {c.context for c in free if sum(1 for other in free if other.context == c.context) > 1}
    first: dict[int, Quantity] = {}

    def name(line: Quantity) -> set[str]:
        origin = first.get(id(line), line)
        return _content(origin.label or origin.said, origin.per, origin.of)

    for c in free:
        typed = _content(c.context or c.said, c.per, c.of)
        own = _content(c.said, c.per, c.of) | _content(c.label)
        # 1. A line the correction names whole; the longest name when it names several.
        named = [(len(name(line)), -i) for i, line in enumerate(lines)
                 if name(line) and name(line) <= typed and (c.context not in several or name(line) & own)]
        at = -max(named)[1] if named else None
        if at is None and own:
            # 2. The one line whose name holds the correction's own: "insurance is £50 a
            # month now" is the "van insurance". Two such lines, and it is not said which.
            partly = [i for i, line in enumerate(lines) if own <= name(line)]
            at = partly[0] if len(partly) == 1 else None
        if at is None and not _whole(c) and not _ADDS.search(c.context or ""):
            # 3. The only line of its sort, when one of the two has no name to tell them
            # apart: "the snacks are now £4 a child a day" corrects the one cost given.
            alike = [i for i, line in enumerate(lines) if (line.share is None) == (c.share is None)]
            if len(alike) == 1 and (not own or not name(lines[alike[0]])):
                at = alike[0]
        if at is None:
            lines.append(c)
        else:
            origin = first.get(id(lines[at]), lines[at])
            if lines[at].owner_pay and not c.owner_pay:
                # A correction of the founder's own pay is still their pay (a review, 2026-12-10).
                c = dataclasses.replace(c, owner_pay=True)
            first[id(c)] = origin
            lines[at] = c
    return lines, first


def _sums(total: Quantity, lines: list[Quantity], least: int = 1) -> bool:
    """Whether `total` is the sum of the lines beside it in the same answer, as amounts of
    one month. A word like "total" or "so" beside an amount is not enough to make it one:
    "fuel £150 a month in total" is a cost. The words path asks the same of a total."""
    beside = [q for q in lines if q is not total and q.amount is not None and q.field == total.field and not q.total]
    return len(beside) >= least and abs(total.month() - sum(q.month() for q in beside)) <= 0.05 * total.month()


#: Words that say an amount is rough, and name nothing.
_ROUGHLY = frozenset({"roughly", "around", "approximately", "approx", "maybe", "probably", "say", "some",
                      "just", "only", "like", "ish"})


def _unnamed_total(q: Quantity, lines: list[Quantity]) -> bool:
    """Whether `q` is the founder's total of the lines beside it though no word says so:
    it names nothing, and at least two lines of the same answer add up to it. "About £90
    a month: £55 for the till, £30 for the card reader, the phone £5" is £90; a live report
    summed such a total with its parts and doubled it (found 2026-12-06). A cost with a name of its own is a
    cost whatever the others add up to: arithmetic alone decides nothing."""
    names = _content(q.label or _own_clause(q), q.per, q.of) - _OF_THE_FIGURE - _ROUGHLY
    return not names and not q.total and _sums(q, lines, least=2)


def _own_clause(q: Quantity) -> str:
    """The words of a quote that are about its own amount: the clause the amount is in,
    and a label put straight before it ("Rent: £700 a month"). A reader may quote the whole
    sentence for a total ("£700 a month: £200 hosting and £500 adverts"), and the names of
    its parts are not its name (a paid run, 2026-12-09: the three were added)."""
    said = q.said or ""
    cuts = [0] + [m.end() for m in _CLAUSE_END.finditer(said)] + [len(said)]
    parts = [said[a:b] for a, b in zip(cuts, cuts[1:]) if said[a:b].strip()]
    for at, part in enumerate(parts):
        if q.amount in _numbers_in(part):
            first = at
            while first and not _NUMBER.search(parts[first - 1]):
                first -= 1
            return " ".join(parts[first:at + 1])
    return said


def _said_once(costs: list[Quantity]) -> list[Quantity]:
    """The costs of a sale without those said again in another answer. Founders repeat
    themselves: the description, the cost answer and the fixed-cost answer each said what
    the helper is paid for a sale, the three were added, and the cost of a sale came to the
    price (found 2026-12-06). The same amount, in the same unit, in a different answer is
    the same cost, and the answer that asks for the cost of a sale is the one kept. Two
    equal amounts in one answer are two costs; a correction is never dropped here."""
    kept: list[Quantity] = []
    for q in sorted(costs, key=lambda q: (q.field != "unit_economics", q.order)):
        again = any(o.field != q.field and o.share == q.share and o.amount == q.amount
                    and (o.per is None or q.per is None or _key(o.per) == _key(q.per)) for o in kept)
        if _is_correction(q) or not again:
            kept.append(q)
    return [q for q in costs if any(q is k for k in kept)]


def _items(priced: list[Quantity], answered: bool) -> list[Quantity]:
    """The fixed costs that stand as items, from the two answers that give them. Not the
    founder's total of the others; in the answer asking what a month costs in all, not a
    lone amount beside items given in the other answer (their whole figure, which the review
    page sets against the items) that the items make up, nor an amount the other answer
    gives again. Every other line of that answer is a cost: "utilities and the rest $2,500",
    said only there, was dropped (2026-12-11); a lone amount the items do not make up stands
    beside them, and the review page asks which is right. And a total said straight after a
    rate is the founder's own month of it: "$25 a Sunday, so $100" is one cost of $100."""
    listed = [q for q in priced if q.field != "monthly_cost_estimate"]
    estimate = [q for q in priced if q.field == "monthly_cost_estimate"]

    def kept(q: Quantity) -> bool:
        if (q.total and _sums(q, priced)) or _unnamed_total(q, priced):
            return False
        if q.field == "monthly_cost_estimate" and not answered and listed:
            month = sum(o.month() for o in listed)
            if len(estimate) == 1 and abs(q.month() - month) <= 0.05 * max(q.month(), month, 1.0):
                return False            # the founder's whole figure, which the items make up
            if any(abs(o.month() - q.month()) <= 0.005 * max(o.month(), q.month(), 1.0) for o in listed):
                return False
        return True

    items = [q for q in priced if kept(q)]
    for q in [q for q in items if q.total]:
        if not any(q is o for o in items):
            continue
        # The rate's own clause may hold the "so" too: what is before is by place alone.
        before = [o for o in items if o is not q and o.field == q.field and o.order < q.order]
        last = max(before, key=lambda o: o.order, default=None)
        if last is not None and abs(last.month() - q.month()) <= 0.25 * q.month():
            items = [o for o in items if o is not last]
    return items


@dataclasses.dataclass(frozen=True)
class FounderNumbers:
    """The accepted quantities of one founder, with the questions the calculator asks."""
    quantities: tuple[Quantity, ...] = ()
    ratios: tuple[Ratio, ...] = ()
    refused: tuple[str, ...] = ()

    def __bool__(self) -> bool:
        return bool(self.quantities)

    @property
    def units(self) -> Units:
        return Units(self.ratios)

    def of_kind(self, *kinds: str) -> list[Quantity]:
        return [q for q in self.quantities if q.kind in kinds]

    def corrected(self, *kinds: str) -> list[Quantity]:
        """The quantities of these kinds the founder gave as a correction or an answer."""
        return [q for q in self.of_kind(*kinds) if _is_correction(q)]

    def answered(self, *kinds: str) -> list[Quantity]:
        """The quantities of these kinds given in answer to being asked for that figure."""
        return [q for q in self.of_kind(*kinds) if _is_answer(q)]

    def price(self, channel: str | None = None) -> Quantity | None:
        """The main price (the one with no channel; the corrected one when the founder
        corrected it), or a channel's. A business paid a commission has the price its share
        of one sale comes to; a price read beside a commission is not used unless the founder
        typed it when asked (it may be the whole sale, which is not theirs)."""
        if channel is None and self.commission() is not None:
            # The founder's answer or correction is their price; else the worked-out one.
            given = [q for q in self.prices() if _is_correction(q)]
            return _latest(given) if given else self.commission_price()
        prices = self.prices()
        if channel is not None:
            return _latest([q for q in prices if q.channel == channel])
        main = [q for q in prices if not q.channel] or prices
        listed = {q.amount for q in main}
        summed_up = [q for q in main if q.usual]
        if len(listed) > 1 and len(summed_up) == 1 and not any(_is_correction(q) for q in main):
            # One of several prices is said to be the average, the usual or the typical
            # one: that is the founder's own word on what a sale comes to, where the first
            # listed is only the first ("blow dry 120, mani-pedi 150, average bill per
            # visit 180", 2026-12-10).
            return summed_up[0]
        return _latest(main)

    def prices(self) -> list[Quantity]:
        return [q for q in self.of_kind("price") if q.amount is not None]

    def commission(self) -> Quantity | None:
        """The share of each sale the founder earns, when the business is paid a commission."""
        return _latest([q for q in self.of_kind("commission") if q.share is not None])

    def sale_value(self) -> Quantity | None:
        """What one sale the commission is a share of usually comes to: the founder's answer
        when asked, else the one such figure given. Two different ones are no one value."""
        values = [q for q in self.of_kind("sale_value") if q.amount is not None]
        answered = [q for q in values if _is_correction(q)]
        if answered:
            return _latest(answered)
        return values[0] if len({(q.amount, q.currency) for q in values}) == 1 else None

    def commission_price(self) -> Quantity | None:
        """The price of a business paid a commission: its share of one sale's usual value,
        worked out by code (step 8). None where either is not given once."""
        c, value = self.commission(), self.sale_value()
        if c is None or value is None:
            return None
        return Quantity(kind="price", amount=round(c.share * value.amount, 2), currency=value.currency,
                        per=value.per or c.per or "sale", period=value.period, label=WORKED_OUT,
                        said=c.said if c.said == value.said else f"{c.said}; {value.said}", field="",
                        order=max(c.order, value.order))

    def paid_by_commission(self) -> bool:
        """Whether the business is paid a share of each sale: then the price is the typed
        one or none, never a whole sale read from the wording (a review, 2026-12-11)."""
        return self.commission() is not None

    def sale_amount(self, price: Quantity | None = None) -> float | None:
        """What one customer pays in the calculator's month: the price itself for a price
        per use or per month, a twelfth of a price billed by the year. (A price by the day
        or the week is a price per use: `accepted` makes the day part of the unit.)"""
        price = price or self.price()
        if price is None or price.amount is None:
            return None
        return float(price.amount) / 12 if price.period == "year" else float(price.amount)

    def unit_cost(self, price: Quantity | None = None) -> float | None:
        """The cost of one sale of `price`'s unit: each cost converted to that unit, and each
        share taken of that price. A cost said by the day or the week against a price for
        a day or a week of the thing is the same unit ("$10 a week per dog" beside "$40 a
        week per dog"); against a price billed by the month or the year it is a month of
        it. None when a cost cannot be put in that unit."""
        price = price or self.price()
        each = self.sale_amount(price)
        costs = self.unit_costs()
        if price is None or each is None or not costs:
            return None
        total = sum(q.share * each for q in costs if q.share is not None)
        for q in (q for q in costs if q.share is None):
            amount = float(q.amount)
            period = q.period or _only(_periods_said(q.said, q.per))
            per_sale = self.units.factor(price.per, q.per) if q.per else 1.0
            if per_sale is None and q.per and period in ("day", "week"):
                per_sale, period = self.units.factor(price.per, f"{q.per}-{period}"), None
            elif per_sale is not None and period and period in (price.per or "").split("-"):
                period = None           # the price's own day or week, said again of the cost
            if per_sale is None:
                return None
            if period and price.period:
                amount = amount * PER_YEAR[period] / 12
            elif period and q.period:
                return None             # a cost by the calendar against a price per use
            total += amount * per_sale
        return round(total, 4)

    def own_unit_total(self) -> float | None:
        """The founder's own total of what one sale costs ("about £8 a pot all in"), when
        the cost answer gives one that its parts add up to; None otherwise. Their summary
        of a figure settles a disagreement between two readings of it."""
        amounts = [q for q in self.of_kind("unit_cost")
                   if q.share is None and q.amount is not None and not _is_correction(q)]
        said = [q for q in amounts if (q.total and _sums(q, amounts)) or _unnamed_total(q, amounts)]
        return float(said[-1].amount) if said else None

    def plain_unit_cost(self) -> float | None:
        """The costs of a sale added up as they stand, whatever each is said per: what a
        second reading of the same answer is compared with when units cannot be tied."""
        each, costs = self.sale_amount(), self.unit_costs()
        if each is None or not costs:
            return None
        return round(sum(q.share * each if q.share is not None else float(q.amount) for q in costs), 4)

    def untied_cost(self) -> tuple[str, str] | None:
        """The unit of a cost of a sale that nothing ties to the unit the price is per, with
        the price's unit; None when the costs add up or there are none. Such costs cannot
        be added, and no other reading of the answer is trusted in their place."""
        price = self.price()
        if price is None or not price.per or not self.of_kind("unit_cost") or self.unit_cost(price) is not None:
            return None
        return next(((q.per, price.per) for q in self.unit_costs()
                     if q.per and self.units.factor(price.per, q.per) is None), None)

    def unit_costs(self) -> list[Quantity]:
        """The costs of one sale the calculator adds up, after the founder's corrections:
        each share of the price, and each amount, or their own total in place of the
        amounts it sums."""
        # Not a cost of each sale: what it costs to win a customer, read from the answer
        # about how customers find the business ("$45 per new subscriber"). It is paid once
        # for a customer, and economics reads it as that.
        costs, first = _settle([q for q in self.of_kind("unit_cost") if q.field != "acquisition_channels"])
        costs = _said_once(costs)
        amounts = [q for q in costs if q.share is None and q.amount is not None]
        # A correction that gives the whole figure (and put no one line right) stands for
        # every amount before it, and one typed after it adds to it.
        whole = max((q for q in amounts if _whole(q) and id(q) not in first), key=lambda q: q.order, default=None)
        if whole is not None:
            amounts = [whole] + [q for q in amounts if _is_correction(q) and q.order > whole.order]
        # In an answer to being asked, an amount said as the total is the answer. In the
        # survey's own answer it must also be the sum of the amounts beside it.
        # ... or, with no such word, names nothing and is what the lines beside it add up
        # to: "Each loan costs us about £2.30: cleaning £1.20, wear £1.00, card fee £0.10"
        # is £2.30, the rule the fixed costs already follow (`_unnamed_total`).
        said = [q for q in amounts if q is not whole and (
            (q.total and (_is_answer(q) or _sums(q, amounts))) or _unnamed_total(q, amounts))]
        shares = [q for q in costs if q.share is not None]
        if said:
            # The founder's all-in total holds everything said with it: the amounts, and a
            # share of the price such as a card fee. Added again, the fee was counted twice.
            # Except what they say after it as something more: "comes to about £4.70, plus
            # card fees of 2%" lost its fee, and the margin was overstated (2026-12-08).
            total = said[-1]
            on_top = lambda q: q.added and q.order > total.order                  # noqa: E731
            amounts = [q for q in amounts if q.field != total.field or q is total or on_top(q)]
            shares = [q for q in shares if q.field != total.field or on_top(q)]
        return shares + amounts

    def fixed_costs(self) -> tuple[list[dict[str, Any]], list[str]]:
        """Each priced fixed cost as a month's amount, and the names of costs the founder
        could not price yet."""
        lines, unknown = [], []
        for q, name in self.fixed_cost_lines():
            if q.amount is None:
                unknown.append(name)
            else:
                lines.append({"name": name, "amount": round(q.month(), 2), "typed": True,
                              **({"own": True} if q.owner_pay else {})})
        return lines, unknown

    def fixed_cost_lines(self) -> list[tuple[Quantity, str]]:
        """The fixed costs the calculator uses, each with its name. The items stand over
        the founder's own total of them and over their overall estimate, as
        founder_costs.py decides for the words: the same money is not counted twice (a live
        reading summed both, 2026-12-05). A corrected line takes the place, and the name,
        of the line it puts right; a corrected total, or an answer to being asked for the
        figure, stands alone."""
        days = [q for q in self.of_kind("fixed_cost") if _is_day_answer(q) and q.amount is not None]
        lines = self._fixed_cost_lines_raw()
        keys = self._day_keys()
        # Each line the founder was asked the days of, with their answer in its place.
        return [(_day_answered(q, days, keys.get(id(q))), name) for q, name in lines]

    def _fixed_cost_lines_raw(self) -> list[tuple[Quantity, str]]:
        """The lines of `fixed_cost_lines` as read, before any answer about one line's days
        takes that line's place."""
        # Not a cost the founder has: one of nothing ("rent £0 for now"), and one they would
        # take on by growing. "Hire a technician at about 50 clients, roughly £2,200 a
        # month" was counted in today's costs and again as the planned hire (2026-12-07).
        costs, first = _settle([q for q in self.of_kind("fixed_cost")
                                if q.amount != 0 and q.field != "scalability" and not _is_day_answer(q)])
        answered = any(_is_answer(q) for q in costs)
        stands = max((q for q in costs if q.amount is not None and _whole(q) and id(q) not in first),
                     key=lambda q: q.order, default=None)
        said = [q for q in costs if answered and q.amount is not None and q.total]
        if said:
            # Asked for the figure, the founder gave its total: that is the answer, whether
            # or not the items typed beside it add up to it.
            costs = said[-1:]
        elif stands is not None and not answered:
            # The whole figure, and any line the founder added after giving it.
            costs = [stands] + [q for q in costs if _is_correction(q) and q.order > stands.order]
        else:
            # In the survey's own answer the items stand over the founder's total of them
            # ("rent 800, insurance 300, so £1,100 in all") and over their overall estimate.
            priced = [q for q in costs if q.amount is not None]
            items = _items(priced, answered)
            if items:
                costs = [q for q in costs if q.amount is None or any(q is item for item in items)]
        return [(q, (first[id(q)].label if id(q) in first else None) or q.label or q.said) for q in costs]

    def _day_keys(self) -> dict[int, str]:
        """Each fixed cost line's day question, numbered where it was first read: the survey's
        own lines among themselves, and the founder's corrections and answers among theirs.
        Numbered among the lines in use, a correction to the first of two alike costs passed
        its answer to the second (a review, 2026-12-11)."""
        costs = [q for q in self.of_kind("fixed_cost") if q.field != "scalability" and not _is_day_answer(q)]
        return {**day_keys([q for q in costs if not _is_correction(q)]),
                **day_keys([q for q in costs if _is_correction(q)])}

    def daily_lines(self) -> list[tuple[Quantity, Quantity, str]]:
        """Each fixed cost line as first read beside the figure in use for it: the line itself,
        or the founder's answer about its days. The question about a line's days is named by
        the line as read, never by an answer in its place, or an answer read again by the day
        would move the question to a key no later answer is looked for under (a review)."""
        days = [q for q in self.of_kind("fixed_cost") if _is_day_answer(q) and q.amount is not None]
        lines = [q for q, _ in self._fixed_cost_lines_raw()]
        keys = self._day_keys()
        return [(q, _day_answered(q, days, keys.get(id(q))), keys.get(id(q), "")) for q in lines]

    def capacity(self, unit: str | None = None) -> dict[str, Any] | None:
        """The most the founder can serve a year, in `unit` (the price's), through the stated
        ratios; None when none is stated or it cannot be put in that unit. Of the lines
        that can be: the founder's latest answer or correction, else the one said for the
        longest period, else the largest. "6 dogs a day" beside "about 120 dogs a month" is
        120 a month whichever was said first: the month is the founder's own count of the
        days they work. A count of beds read as capacity cannot be put in guest nights and
        never hides the line that can (2026-12-05); which line the reader listed first
        decides nothing."""
        found = [q for q in self.of_kind("capacity") if q.amount is not None and q.period]

        def into(q: Quantity) -> float | None:
            k = self.units.factor(q.of, unit) if unit else 1.0
            if k is None and q.period in ("day", "week") and _key(unit) == _key(f"{q.of}-{q.period}"):
                # "6 dogs a day" against a price per dog-day: each dog served in a day is
                # one dog-day. Unconverted, the founder's own capacity was lost the moment
                # the price was read by the day (third review, 2026-12-06).
                k = 1.0
            return k

        usable = [(q, k) for q in found if (k := into(q)) is not None]
        if not usable:
            return None
        if not any(_is_correction(q) for q, _ in usable):
            # The answer to how much can be served stands over a rate read from another
            # answer: "I do about 60 cuts a week" under what has been sold is what is done
            # now, and it hid "16 cuts on a full day" (third unseen set, 2026-12-10).
            # A rate by the day with no days said is still the founder's answer: the review
            # page asks its days (step 7). Passed over, a yearly figure from the price answer
            # stood in for it in silence ("2 kitchens a night" lost to "about 5 a year" for
            # the big kitchens, set C, 2026-12-11).
            usable = [pair for pair in usable if pair[0].field == _CAPACITY_FIELD] or usable
        last = _latest([q for q, _ in usable if _is_correction(q)])
        q, k = (next(pair for pair in usable if pair[0] is last) if last is not None else
                max(usable, key=lambda pair: (PERIODS.index(pair[0].period), (pair[0].yearly() or 0.0) * pair[1])))
        if _is_correction(q) and q.period == "day" and q.days_a_week is None:
            # A corrected rate keeps the days of the line it corrects: "actually 8 a day"
            # after "6 a day, 5 days a week" is still a five-day week. Dropped, the
            # corrected capacity ran every day of the year (fourth review, 2026-12-06).
            # Only the capacity answer's days: "6 a day, 3 days a week now" in another answer
            # is what is done now, not the days of the capacity (a review, 2026-12-11).
            before = next((o for o, _ in usable if not _is_correction(o) and o.days_a_week
                           and o.field == _CAPACITY_FIELD), None)
            if before is not None:
                q = dataclasses.replace(q, days_a_week=before.days_a_week,
                                        weeks_a_year=q.weeks_a_year or before.weeks_a_year)
        if _is_correction(q) and q.period == "day" and q.days_open_a_year is None:
            # And the days of the year it is open, for the same reason.
            season = next((o for o, _ in usable if not _is_correction(o) and o.days_open_a_year
                           and o.field == _CAPACITY_FIELD), None)
            if season is not None:
                q = dataclasses.replace(q, days_open_a_year=season.days_open_a_year)
        yearly = (q.yearly() or 0.0) * k
        return {"amount": q.amount * q.times * k, "noun": _unit(unit) or q.of, "period": q.period, "times": q.times,
                "yearly": yearly, "days_a_year": q.days_a_year(), "days_a_week": q.days_a_week,
                "days_open_a_year": q.days_open_a_year, "said": q.said}

    def ceiling(self) -> Quantity | None:
        return _latest(self.of_kind("ceiling"))

    def startup_costs(self, answers: Mapping[str, Any] | None = None) -> dict[str, Any] | None:
        """What the founder pays once, before opening: {"lines": [(name, amount)], "total",
        "none"}. The answer to being asked stands over what was read elsewhere; "none" in
        that answer is a total of nothing, said by the founder; nothing read and nothing
        said is None, and no figure is shown."""
        said = str((answers or {}).get(ANSWER_PREFIX + "startup_costs") or "")
        found = [q for q in self.of_kind("startup_cost") if q.amount is not None]
        answered = [q for q in found if _is_answer(q)]
        lines = answered or found
        if not lines:
            none = _NONE_SAID.match(said)
            return {"lines": [], "total": 0.0, "none": True, "read": (none,)} if none else None
        named = [(q.label or q.said, float(q.amount) * q.times) for q in lines]
        return {"lines": named, "total": sum(a for _, a in named), "none": False, "read": tuple(lines)}

    def churns(self) -> set[tuple[float, str]]:
        """Each different share lost a period the founder gave, as (share lost, period)."""
        return {(round(q.share if q.kind == "churn" else 1 - q.share, 6), q.period)
                for q in self.of_kind("churn", "retention") if q.share is not None and not _is_correction(q)}

    def churn(self) -> Quantity | None:
        """The share of customers lost each period, as said, or worked out from the share
        said to stay (1 - retention); the founder's answer when asked, else the one share
        given. Two different shares ("5% a month, 12% in winter") are no one rate: None."""
        answered = self.answered("churn", "retention")
        if not answered and len(self.churns()) > 1:
            return None
        q = _latest(answered or self.of_kind("churn", "retention"))
        if q is None or q.share is None:
            return None
        return q if q.kind == "churn" else dataclasses.replace(q, kind="churn", share=round(1 - q.share, 6))

    def said_churn(self) -> bool:
        """Whether the share used was said as customers lost, not worked out from those kept."""
        q = _latest(self.of_kind("churn", "retention"))
        return q is not None and q.kind == "churn"

    def acquisition_cost(self) -> Quantity | None:
        return _latest([q for q in self.of_kind("acquisition_cost") if q.amount is not None])

    def goal(self) -> Quantity | None:
        return _latest(self.of_kind("goal_sales", "goal_pay", "goal_count"))


#: The review page's question about a unit, "Is one groom one dog?", is asked under
#: UNITS_PREFIX + the unit ("units_dog"), and "yes" is kept as the sentence it agrees to.
UNITS_PREFIX = "units_"
_SAME_UNIT = re.compile(r"^\s*(?:yes[,.]?\s*)?one\s+([a-z][a-z -]*?)\s+is\s+one\s+([a-z][a-z -]*?)\s*\.?\s*$", re.I)


def asked_key(key: Any) -> bool:
    """Whether `key` names a question the review page asks."""
    return isinstance(key, str) and (key in ASKED or any(
        key.startswith(prefix) and len(key) > len(prefix) for prefix in (UNITS_PREFIX, DAYS_PREFIX)))


def same_unit_sentence(sold: str, other: str) -> str:
    """What a founder agrees to by answering yes: that the unit the price is per and the
    unit a cost or a capacity is given in are one sale."""
    return f"One {sold.replace('-', ' ')} is one {other.replace('-', ' ')}."


def _said_same(words: Mapping[str, str]) -> list[Ratio]:
    """The units the founder has said are one sale, each as a ratio of one."""
    out = []
    for field, text in words.items():
        found = _SAME_UNIT.match(_norm(text)) if field.startswith(ANSWER_PREFIX + UNITS_PREFIX) else None
        if found:
            try:
                out.append(Ratio(1, found.group(1), found.group(2), said=str(text), field=field))
            except ValueError:
                pass
    return out


#: What the review page sends when a founder ticks that they do not know a figure yet.
NOT_KNOWN = "I don't know yet"
_NOT_KNOWN = re.compile(r"\b(?:don'?t\s+know|do\s+not\s+know|not\s+sure|unsure|no\s+idea|unknown|tbd|n/?a|"
                        r"not\s+(?:yet\s+)?(?:known|worked\s+out|figured\s+out|decided|settled)|"
                        r"haven'?t\s+(?:worked|figured|decided))\b", re.I)


#: An answer that there is none: "none", "nothing", "no start-up costs", "zero", "0".
#: The whole answer, and nothing more: "no more than £5,000" and "nothing much, maybe £2k" give
#: figures, and "no idea" is not knowing (a review, 2026-12-10).
_NONE_SAID = re.compile(r"^\s*(?:none|nothing|nil|zero|0|no(?:\s+(?:start[\s-]?up\s+)?costs?)?|none\s+at\s+all|"
                        r"there\s+are\s+none|we\s+have\s+none)\s*[.!]?\s*$", re.I)


def says_not_known(text: Any) -> bool:
    """Whether an answer says the figure is not known and gives none: "I don't know yet".
    "Not sure, about £900 a month" gives one, and is read as a figure."""
    said = _norm(str(text or ""))
    return bool(said) and not re.search(r"\d", said) and bool(_NOT_KNOWN.search(said))


def not_known(context: Mapping[str, Any], key: str) -> bool:
    """Whether the founder, asked for this figure on the review page, said they do not
    know it yet. A check question has to be answered before a report starts (2026-12-07):
    a figure in question, unanswered, was used as if it were settled. "I don't know" is an
    answer, and the honest reading of it is that the figure is not stated: the calculator
    works out nothing from it."""
    return says_not_known(founder_words(context).get(ANSWER_PREFIX + key))


def correction_fields(corrections: Iterable[str] = (), answered: Mapping[str, str] | None = None) -> dict[str, str]:
    """The survey fields the founder's corrections are kept under, as their own words: the
    ones typed unasked one to a line, and each answer to being asked for a figure under
    that figure's own field."""
    out = {ANSWER_PREFIX + key: str(text).strip() for key, text in (answered or {}).items()
           if asked_key(key) and str(text).strip()}
    free = [str(c).strip() for c in corrections or [] if isinstance(c, str) and c.strip()]
    return {**({CORRECTIONS_FIELD: "\n".join(free)} if free else {}), **out}


def founder_words(context: Mapping[str, Any]) -> dict[str, str]:
    """Everything the founder typed, by field: what a quote may be found in."""
    inputs = ((context.get("prep") or {}).get("venture") or {}).get("customer_inputs") or {}
    inputs = inputs if isinstance(inputs, Mapping) else {}
    intake = inputs.get("intake") if isinstance(inputs.get("intake"), Mapping) else {}
    facts = intake.get("facts") if isinstance(intake.get("facts"), Mapping) else {}
    return {"description": str(inputs.get("description") or ""),
            **{str(k): str(v) for k, v in facts.items() if isinstance(v, (str, int, float))}}


def founder_numbers(context: Mapping[str, Any]) -> FounderNumbers:
    """The accepted quantities in a run's survey record; empty when the record has none."""
    inputs = ((context.get("prep") or {}).get("venture") or {}).get("customer_inputs") or {}
    intake = (inputs.get("intake") or {}) if isinstance(inputs, Mapping) else {}
    raw = intake.get("quantities") if isinstance(intake, Mapping) else None
    if not raw:
        return FounderNumbers()
    words = founder_words(context)
    quantities, ratios, refused = accepted(raw, words)
    # Units the founder said are one sale, when asked: code reads the sentence they agreed
    # to, so it does not rest on the reader finding it again.
    ratios += [r for r in _said_same(words) if not any({r.unit, r.per} == {o.unit, o.per} for o in ratios)]
    own = currency_of_the_business(context)
    quantities = [_in_its_currency(q, own) for q in quantities]
    return FounderNumbers(tuple(quantities), tuple(ratios), tuple(refused))


def currency_of_the_business(context: Mapping[str, Any]) -> str | None:
    """The business's own currency, from the survey's record of how it reaches its
    customers (reach.py): the currency it gives, else the one its country uses. None when
    the survey says neither."""
    from . import reach

    found = reach.of(context)
    return money.code(found.currency) or money.of_country(found.country)


def _in_its_currency(q: Quantity, own: str | None) -> Quantity:
    """A figure in the currency the founder's words mean for this business. The reader has
    to give every amount a currency, so where the words name none it guesses, and where
    they say "$" it picks America's. Neither is the reader's to pick: a figure is in the
    business's own currency unless the founder's words name another. "45" and "$45" and
    "45 dollars" are Canadian for a Canadian business; "£45" and "USD 45" stay as said."""
    if q.currency is None:
        return q
    currency = q.currency.upper()
    if own and currency != own:
        named = money.written_as(q.said, currency)
        if all(own in money.could_mean(way) for way in named):       # and so when it is not named at all
            currency = own
    return q if currency == q.currency else dataclasses.replace(q, currency=currency)


#: A price the founder's own words call the one a sale usually comes to.
_SAID_AS_AVERAGE = re.compile(r"\b(?:average|on\s+average|averag(?:es|ed|ing)|typical(?:ly)?|usual(?:ly)?)\b", re.I)
#: Or sum up themselves from a price beside it: "£8 a foot ... so think of it as £48 a tree".
#: The words alone say little ("delivery comes to £5"), so the sum is checked (`_summed_up`).
_SUMS_UP = re.compile(r"\b(?:think\s+of\s+it\s+as|call\s+it|works?\s+out\s+(?:at|to|as)|comes?\s+(?:out\s+)?(?:to|at))\b", re.I)
# --------------------------------------------------------------------------- the survey's side
#: What the survey's reader must return: one list of objects, each a Quantity or a Ratio.
#: A price per use is "per" the thing used ("dog-day", "session"); "period" is only for a
#: price billed by the calendar ("$39 per seat per month"). Each object quotes the founder's
#: own words in "said", copied exactly, with its number in them.
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["quantities"],
    "properties": {"quantities": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["said"],
        "properties": {
            "kind": {"type": "string", "enum": list(KINDS)},
            "ratio": {"type": "boolean"},
            "amount": {"type": ["number", "null"]},
            "currency": {"type": ["string", "null"], "pattern": "^[A-Z]{3}$"},
            "per": {"type": ["string", "null"]},
            "period": {"type": ["string", "null"], "enum": [*PERIODS, None]},
            "of": {"type": ["string", "null"]},
            "unit": {"type": ["string", "null"]},
            "share": {"type": ["number", "null"]},
            "days_a_week": {"type": ["integer", "null"]},
            "weeks_a_year": {"type": ["integer", "null"]},
            "days_open_a_year": {"type": ["integer", "null"]},
            "months_a_year": {"type": ["number", "null"]},
            "channel": {"type": ["string", "null"]},
            "vat": {"type": ["string", "null"], "enum": ["included", "excluded", None]},
            "by": {"type": ["string", "null"]},
            "label": {"type": ["string", "null"]},
            "owner_pay": {"type": ["boolean", "null"]},
            "said": {"type": "string"},
            "field": {"type": ["string", "null"]},
        }}}},
}


def _money(q: Quantity, amount: float | None = None) -> str:
    value = q.amount if amount is None else amount
    text = f"{q.sign}{value:,.2f}"
    return text[:-3] if text.endswith(".00") else text


def _plural(unit: str | None, n: float = 2) -> str:
    word = (unit or "").replace("-", " ")
    return word if n == 1 else (word[:-1] + "ies" if word.endswith("y") and not word.endswith(("ay", "ey", "oy"))
                                else word + ("es" if word.endswith(("s", "x", "ch", "sh")) else "s"))


def readback(numbers: FounderNumbers) -> list[dict[str, str]]:
    """How the numbers were read, one line each, for the founder to confirm or correct on
    the survey's review page: [{"what", "read", "said"}]. Addressed to the founder (the
    survey speaks to them; the report never does)."""
    out: list[dict[str, str]] = []

    def line(what: str, read: str, said: str = "") -> None:
        out.append({"what": what, "read": read, "said": said})

    # Each figure as the calculator will use it: a price the founder corrected is shown
    # once, as corrected, never beside the reading it replaced.
    main = numbers.price()
    channels = dict.fromkeys(q.channel for q in numbers.prices() if q.channel and q is not main)
    for q in [p for p in [main, *(numbers.price(c) for c in channels)] if p is not None]:
        each = f"{_money(q)} per {(q.per or 'sale').replace('-', ' ')}" + (f" per {q.period}" if q.period else "")
        vat = {"included": ", VAT included", "excluded": ", plus VAT"}.get(q.vat or "", "")
        # Only where the first said was taken for being first: not a price the founder called
        # the usual one, one worked out from a commission, or one they typed (a review).
        others = [o for o in numbers.prices() if not o.channel and o is not q and not q.channel
                  and not _is_correction(q) and not q.usual and q.label != WORKED_OUT
                  and o.amount != q.amount]
        if others:
            # Several prices for different things and none called the usual one: the first the
            # founder said stands for every sale, and the line says so with the others, so the
            # founder can see that a quote given as an example became the price (sets C and D).
            each += (f", the first of {len(others) + 1} prices you gave (also "
                     + ", ".join(f"{_money(o)} per {(o.per or 'sale').replace('-', ' ')}" for o in others[:3])
                     + "); used for every sale")
        line(f"{q.channel.capitalize()} price" if q.channel else "Price", each + vat, q.said)
    for q in numbers.unit_costs():
        read = (f"{q.share * 100:.2f}".rstrip("0").rstrip(".") + "% of each sale") if q.share is not None else \
            f"{_money(q)} per {(q.per or 'sale').replace('-', ' ')}"
        line("Cost of each sale", read, q.said)
    lines, unknown = numbers.fixed_costs()
    if lines:
        total = sum(l["amount"] for l in lines)
        sign = next((q.sign for q in numbers.of_kind("fixed_cost") if q.sign), "")
        # Each line with the month's amount it was read as, so a yearly cost read as a
        # monthly one, or the other way round, shows where the founder can see it.
        def shown(q: Quantity) -> str:
            month = q.month() / q.times     # one of them, for a month
            other = (f", from {q.sign}{q.amount:,.0f} every {q.every:g} {q.period}s" if q.every != 1 else
                     f", from {q.sign}{q.amount:,.0f} a {q.period}" if q.period not in (None, "month") else "")
            if q.period == "day" and not (q.days_a_week or q.days_open_a_year or q.weeks_a_year):
                other += ", every day of the year"
            if q.times != 1:
                return f"{q.said} ({q.sign}{q.month():,.0f} a month: {q.times:g} at {q.sign}{month:,.0f}{other})"
            return f"{q.said} ({q.sign}{month:,.0f} a month{other})"

        line("Fixed costs", f"{sign}{total:,.0f} a month across {len(lines)} item{'s' if len(lines) != 1 else ''}",
             "; ".join(shown(q) for q, _ in numbers.fixed_cost_lines() if q.amount is not None))
    if unknown:
        line("Not priced yet", ", ".join(unknown) + " (left out until you have a figure)")
    used = numbers.capacity(main.per) if main is not None and main.per else None
    # The founder's own answer or correction stands for the capacity, even where it cannot be
    # put in the unit sold: shown alone, never beside the line it replaced (set F, 2026-12-11).
    latest = numbers.answered("capacity") or numbers.corrected("capacity")
    for q in numbers.of_kind("capacity"):
        if used is not None and q.said != used["said"]:
            continue                # the line the calculator uses, not every rate beside it
        if used is None and latest and q not in latest:
            continue
        worked = used["days_a_week"] if used is not None else q.days_a_week
        season = used["days_open_a_year"] if used is not None else q.days_open_a_year
        days = f", {season} days a year" if season else f", {worked} days a week" if worked else ""
        # For each of several ("each van is out 5 nights a week", four vans): all of them,
        # and how that was made, so the founder sees the figure the report uses.
        each = (f" ({q.times:g} {_plural(q.per, q.times)} at {q.amount:,g} each)" if q.times != 1 and q.per
                else f" ({q.times:g} at {q.amount:,g} each)" if q.times != 1 else "")
        total = (q.amount or 0) * q.times
        # The year it comes to, so a rate for one of several read as the whole ("280 a day"
        # from "6 shearers x 280 a day") shows as the year the report will use.
        if used is not None and used.get("days_a_week") != q.days_a_week:
            q = dataclasses.replace(q, days_a_week=used.get("days_a_week"), weeks_a_year=used.get("weeks_a_year", q.weeks_a_year))
        year = q.yearly() or 0          # in the capacity's own unit, all of them, over its days
        a_year = f", so {year:,.0f} a year" if year and q.period != "year" else ""
        when = f" a {q.period}" if q.period else f" per {q.per.replace('-', ' ')}" if q.per else ""
        line("Capacity", f"{total:,g} {_plural(q.of, total or 2)}{when}{days}{each}{a_year}", q.said)
    for q in numbers.of_kind("ceiling"):
        line("Most you can serve", f"{q.amount:,g} {_plural(q.of, q.amount or 2)}", q.said)
    for r in numbers.ratios:
        line("Conversion", f"{r.amount:g} {_plural(r.unit, r.amount)} per {r.per.replace('-', ' ')}"
             if r.amount != 1 else f"one {r.unit.replace('-', ' ')} is one {r.per.replace('-', ' ')}", r.said)
    q = numbers.goal()
    if q is not None:
        if q.kind == "goal_count" and q.period:
            # A rate of sales, not a count of customers: "20 services a week".
            read = (f"{q.amount:,g} {_plural(q.of, q.amount or 2)} a {q.period} of sales "
                    f"({q.amount * PER_YEAR[q.period] / q.every:,.0f} a year)")
        elif q.kind == "goal_count":
            read = f"{q.amount:,g} paying {_plural(q.of, q.amount or 2)}" + (f" by {q.by}" if q.by else "")
        else:
            what = "kept as pay, after costs" if q.kind == "goal_pay" else "in sales"
            year = (f" ({_money(q, q.amount * PER_YEAR[q.period] / q.every)} a year)"
                    if q.period and (q.period != "year" or q.every != 1) else "")
            when = (f" every {q.every:g} {q.period}s" if q.every != 1 else f" a {q.period}") if q.period else ""
            read = f"{_money(q)}{when} {what}{year}"
        line("Goal", read, q.said)
    c = numbers.commission()
    if c is not None:
        line("Your commission", f"{c.share * 100:g}% of each {(c.per or 'sale').replace('-', ' ')}, what you keep "
             "(not a cost)", c.said)
        made = numbers.commission_price()
        if made is not None and not numbers.answered("price"):
            line("Price, worked out", f"{_money(made)} a {(made.per or 'sale').replace('-', ' ')}: "
                 f"{c.share * 100:g}% of {_money(numbers.sale_value())}", made.said[:160])
    churn = numbers.churn()
    if churn is not None:
        line("Customers lost each " + str(churn.period),
             f"{churn.share * 100:g}% lost each {churn.period}, {(1 - churn.share) * 100:g}% stay", churn.said)
    won = numbers.acquisition_cost()
    if won is not None:
        line("Cost to win a customer", f"{_money(won)} for each new customer won", won.said)
    own = [(q, name) for q, name in numbers.fixed_cost_lines() if q.owner_pay and q.amount is not None]
    if own:
        line("Your own pay", f"{own[0][0].sign}{sum(q.month() for q, _ in own):,.0f} a month, read as your own pay "
             "(if any of it is someone else's pay, say so below)", "; ".join(str(q.said) for q, _ in own)[:160])
    start = numbers.startup_costs()
    if start and start["lines"]:
        sign = next((q.sign for q in numbers.of_kind("startup_cost") if q.sign), "")
        line("Costs paid once", f"{sign}{start['total']:,.0f} before opening, across {len(start['lines'])} "
             f"item{'s' if len(start['lines']) != 1 else ''}",
             "; ".join(str(name) for name, _ in start["lines"])[:160])
    return out
