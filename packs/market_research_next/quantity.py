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
from typing import Any, Iterable, Mapping

#: What a figure is. A goal is sales coming in, pay the founder keeps, or a count of
#: customers; a ceiling is the most customers the founder can serve, not a rate.
KINDS = ("price", "unit_cost", "fixed_cost", "capacity", "ceiling", "goal_sales", "goal_pay",
         "goal_count", "count")
PERIODS = ("day", "week", "month", "year")
#: How many of each period a year holds, for a figure with no working days of its own.
PER_YEAR = {"day": 365, "week": 52, "month": 12, "year": 1}
CURRENCIES = {"USD": "$", "GBP": "£", "EUR": "€"}
_MONEY_KINDS = frozenset({"price", "unit_cost", "fixed_cost", "goal_sales", "goal_pay"})
_COUNT_KINDS = frozenset({"capacity", "ceiling", "goal_count", "count"})


def _unit(word: Any) -> str | None:
    """A unit as one lower-case singular noun phrase: "Dog days" -> "dog-day"."""
    if not isinstance(word, str) or not word.strip():
        return None
    parts = re.findall(r"[a-z]+", word.lower())
    if not parts:
        return None
    last = parts[-1]
    if last.endswith("ies") and len(last) > 4:
        last = last[:-3] + "y"
    elif last.endswith(("ches", "shes", "sses", "xes", "zes")):
        last = last[:-2]                                  # batches, boxes, glasses
    elif last.endswith("s") and not last.endswith(("ss", "us", "is")) and len(last) > 3:
        last = last[:-1]
    return "-".join(parts[:-1] + [last])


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
    channel: str | None = None
    vat: str | None = None
    by: str | None = None
    label: str | None = None
    said: str = ""
    field: str = ""

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"unknown kind {self.kind!r}")
        if self.period is not None and self.period not in PERIODS:
            raise ValueError(f"unknown period {self.period!r}")
        if self.currency is not None and self.currency not in CURRENCIES:
            raise ValueError(f"unknown currency {self.currency!r}")
        if self.amount is not None and (self.amount != self.amount or self.amount < 0):
            raise ValueError("an amount is a number of zero or more")
        if self.share is not None and not 0 < self.share < 1:
            raise ValueError("a share of the price is between 0 and 1")
        if self.days_a_week is not None and not 1 <= self.days_a_week <= 7:
            raise ValueError("days a week are 1 to 7")
        if self.weeks_a_year is not None and not 1 <= self.weeks_a_year <= 52:
            raise ValueError("weeks a year are 1 to 52")
        if self.vat is not None and self.vat not in ("included", "excluded"):
            raise ValueError("vat is included or excluded")
        if self.kind in _MONEY_KINDS and self.amount is not None and self.share is None and self.currency is None:
            raise ValueError(f"a {self.kind} in money needs its currency")
        if self.kind in _COUNT_KINDS and self.of is None:
            raise ValueError(f"a {self.kind} needs what it counts (of)")
        object.__setattr__(self, "per", _unit(self.per))
        object.__setattr__(self, "of", _unit(self.of))

    # ----------------------------------------------------------------- periods
    def days_a_year(self) -> int | None:
        """The days worked a year, when the founder said which days a week or weeks a year."""
        if self.days_a_week is None and self.weeks_a_year is None:
            return None
        return (self.days_a_week or 7) * (self.weeks_a_year or 52)

    def yearly(self) -> float | None:
        """A year of this figure: a daily rate over the days worked, a monthly one twelve
        times. None for a figure with no period or no amount."""
        if self.amount is None or self.period is None:
            return None
        if self.period == "day" and self.days_a_year():
            return self.amount * self.days_a_year()
        if self.period == "week" and self.weeks_a_year:
            return self.amount * self.weeks_a_year
        return self.amount * PER_YEAR[self.period]

    def monthly(self) -> float | None:
        year = self.yearly()
        return None if year is None else year / 12

    @property
    def sign(self) -> str:
        return CURRENCIES.get(self.currency or "", "")

    def as_dict(self) -> dict[str, Any]:
        return {k: v for k, v in dataclasses.asdict(self).items() if v not in (None, "")}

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
            self._edges.setdefault(r.per, {})[r.unit] = r.amount
            self._edges.setdefault(r.unit, {})[r.per] = 1 / r.amount

    def factor(self, from_unit: str | None, to_unit: str | None) -> float | None:
        """How many `to_unit` one `from_unit` is; None when no stated ratio connects them."""
        a, b = _unit(from_unit), _unit(to_unit)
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
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
                     r"a\s+dozen|half|a\s+quarter|a\s+third)\b", re.I)
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
          "ten": 10, "eleven": 11, "twelve": 12, "a dozen": 12, "half": 0.5, "a quarter": 0.25,
          "a third": 1 / 3}


def _norm(text: str) -> str:
    text = (text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"'))
    return re.sub(r"\s+", " ", text).strip().lower()


def _numbers_in(text: str) -> set[float]:
    """Every number a phrase says, in digits or words, with "k" read as thousands and a
    number of cents or pence as money: "$9.5k" 9500, "65 cents" 0.65, "five" 5."""
    out: set[float] = set()
    for m in _NUMBER.finditer(text):
        word = re.sub(r"\s+", " ", m.group(0).lower())
        if word in _WORDS:
            out.add(float(_WORDS[word]))
            continue
        value = float(word.replace(",", ""))
        out.add(value)
        tail = text[m.end():m.end() + 8].lower()
        if re.match(r"\s?k\b", tail):
            out.add(value * 1000)
        if re.match(r"\s?(?:cents?|p\b|pence|¢)", tail):
            out.add(round(value / 100, 4))
        if re.match(r"\s?%", tail):
            out.add(round(value / 100, 6))
    return out


def _amount_said(value: float, said: str) -> bool:
    numbers = _numbers_in(said)
    return any(abs(value - n) <= max(0.005, 0.001 * abs(n)) for n in numbers)


def accepted(raw: Iterable[Mapping[str, Any]], founder_text: str) -> tuple[list[Quantity], list[Ratio], list[str]]:
    """The quantities and ratios a record may use, and why each other one was refused.

    A value is used only when its quote is the founder's own words, found in what they
    typed, and its number is in that quote: an extractor that paraphrases or computes is
    refused, never trusted (2026-12-02; see extractor-paraphrase-is-not-founder-speech).
    A ratio is refused the same way. A worked total ("so like 120 a month") is the founder's
    own words and passes."""
    said_all = _norm(founder_text)
    quantities, ratios, refused = [], [], []
    for item in raw or []:
        if not isinstance(item, Mapping):
            refused.append("not an object")
            continue
        quote = str(item.get("said") or "")
        if not quote or _norm(quote) not in said_all:
            refused.append(f"quote not in the founder's answers: {quote[:80]!r}")
            continue
        try:
            if item.get("ratio") or ("unit" in item and "per" in item and "kind" not in item):
                ratio = Ratio.from_dict(item)
                if not _amount_said(ratio.amount, quote) and ratio.amount != 1:
                    refused.append(f"ratio {ratio.amount:g} not in its quote: {quote[:80]!r}")
                    continue
                ratios.append(ratio)
                continue
            q = Quantity.from_dict(item)
        except (TypeError, ValueError) as exc:
            refused.append(f"{exc}: {quote[:80]!r}")
            continue
        figure = q.share if q.share is not None else q.amount
        if figure is not None and not _amount_said(figure, quote):
            refused.append(f"{q.kind} {figure:g} not in its quote: {quote[:80]!r}")
            continue
        quantities.append(q)
    return quantities, ratios, refused


# --------------------------------------------------------------------------- reading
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

    def price(self, channel: str | None = None) -> Quantity | None:
        """The main price (the first stated, or the one with no channel), or a channel's."""
        prices = [q for q in self.of_kind("price") if q.amount is not None]
        if channel is not None:
            return next((q for q in prices if q.channel == channel), None)
        return next((q for q in prices if not q.channel), None) or next(iter(prices), None)

    def prices(self) -> list[Quantity]:
        return [q for q in self.of_kind("price") if q.amount is not None]

    def unit_cost(self, price: Quantity | None = None) -> float | None:
        """The cost of one sale of `price`'s unit: each cost converted to that unit, and each
        share taken of that price. None when a cost cannot be put in that unit."""
        price = price or self.price()
        costs = self.of_kind("unit_cost")
        if price is None or not costs:
            return None
        total = 0.0
        for q in costs:
            if q.share is not None:
                total += q.share * float(price.amount or 0)
                continue
            if q.amount is None:
                continue
            per_sale = self.units.factor(price.per, q.per) if q.per else 1.0
            if per_sale is None:
                return None
            total += q.amount * per_sale
        return round(total, 4)

    def fixed_costs(self) -> tuple[list[dict[str, Any]], list[str]]:
        """Each priced fixed cost as a month's amount, and the names of costs the founder
        could not price yet."""
        lines, unknown = [], []
        costs = self.of_kind("fixed_cost")
        # The founder's overall estimate ("about £1,300 a month all told") beside their
        # itemised list is the same money twice: the items stand, as founder_costs.py
        # decides for the words (a live reading summed both, 2026-12-05).
        if any(q.field == "fixed_costs" for q in costs):
            costs = [q for q in costs if q.field != "monthly_cost_estimate"]
        for q in costs:
            name = q.label or q.said
            if q.amount is None:
                unknown.append(name)
            elif q.period is None:
                lines.append({"name": name, "amount": q.amount})
            else:
                lines.append({"name": name, "amount": round(q.monthly() or 0.0, 2)})
        return lines, unknown

    def capacity(self, unit: str | None = None) -> dict[str, Any] | None:
        """The most the founder can serve a year, in `unit` (the price's), through the stated
        ratios; None when none is stated or it cannot be put in that unit."""
        found = [q for q in self.of_kind("capacity") if q.amount is not None and q.period]
        if not found:
            return None
        # The line already in the unit sold first, then any a stated ratio reaches: a
        # count of beds read as capacity hid the founder's own "400 guest nights a month"
        # behind it (2026-12-05).
        want = _unit(unit) if unit else None
        ranked = sorted(found, key=lambda q: (q.of != want, found.index(q)))
        q, k = next(((q, self.units.factor(q.of, unit) if unit else 1.0) for q in ranked
                     if (self.units.factor(q.of, unit) if unit else 1.0) is not None), (None, None))
        if q is None:
            return None
        yearly = (q.yearly() or 0.0) * k
        return {"amount": q.amount * k, "noun": _unit(unit) or q.of, "period": q.period,
                "yearly": yearly, "days_a_year": q.days_a_year(), "said": q.said}

    def ceiling(self) -> Quantity | None:
        return next(iter(self.of_kind("ceiling")), None)

    def goal(self) -> Quantity | None:
        return next(iter(self.of_kind("goal_sales", "goal_pay", "goal_count")), None)


def founder_numbers(context: Mapping[str, Any]) -> FounderNumbers:
    """The accepted quantities in a run's survey record; empty when the record has none."""
    inputs = ((context.get("prep") or {}).get("venture") or {}).get("customer_inputs") or {}
    intake = (inputs.get("intake") or {}) if isinstance(inputs, Mapping) else {}
    raw = intake.get("quantities") if isinstance(intake, Mapping) else None
    if not raw:
        return FounderNumbers()
    facts = intake.get("facts") or {}
    text = " ".join([str(inputs.get("description") or ""), *(str(v) for v in facts.values())])
    quantities, ratios, refused = accepted(raw, text)
    return FounderNumbers(tuple(quantities), tuple(ratios), tuple(refused))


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
            "currency": {"type": ["string", "null"], "enum": [*CURRENCIES, None]},
            "per": {"type": ["string", "null"]},
            "period": {"type": ["string", "null"], "enum": [*PERIODS, None]},
            "of": {"type": ["string", "null"]},
            "unit": {"type": ["string", "null"]},
            "share": {"type": ["number", "null"]},
            "days_a_week": {"type": ["integer", "null"]},
            "weeks_a_year": {"type": ["integer", "null"]},
            "channel": {"type": ["string", "null"]},
            "vat": {"type": ["string", "null"], "enum": ["included", "excluded", None]},
            "by": {"type": ["string", "null"]},
            "label": {"type": ["string", "null"]},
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

    for q in numbers.prices():
        each = f"{_money(q)} per {(q.per or 'sale').replace('-', ' ')}" + (f" per {q.period}" if q.period else "")
        vat = {"included": ", VAT included", "excluded": ", plus VAT"}.get(q.vat or "", "")
        line(f"{q.channel.capitalize()} price" if q.channel else "Price", each + vat, q.said)
    for q in numbers.of_kind("unit_cost"):
        read = (f"{q.share:.1%}".replace(".0%", "%") + " of each sale") if q.share is not None else \
            f"{_money(q)} per {(q.per or 'sale').replace('-', ' ')}"
        line("Cost of each sale", read, q.said)
    lines, unknown = numbers.fixed_costs()
    if lines:
        total = sum(l["amount"] for l in lines)
        sign = next((q.sign for q in numbers.of_kind("fixed_cost") if q.sign), "")
        line("Fixed costs", f"{sign}{total:,.0f} a month across {len(lines)} item{'s' if len(lines) != 1 else ''}",
             "; ".join(q.said for q in numbers.of_kind("fixed_cost") if q.amount is not None))
    if unknown:
        line("Not priced yet", ", ".join(unknown) + " (left out until you have a figure)")
    for q in numbers.of_kind("capacity"):
        days = f", {q.days_a_week} days a week" if q.days_a_week else ""
        line("Capacity", f"{q.amount:,g} {_plural(q.of, q.amount or 2)} a {q.period}{days}", q.said)
    for q in numbers.of_kind("ceiling"):
        line("Most you can serve", f"{q.amount:,g} {_plural(q.of, q.amount or 2)}", q.said)
    for r in numbers.ratios:
        line("Conversion", f"{r.amount:g} {_plural(r.unit, r.amount)} per {r.per.replace('-', ' ')}"
             if r.amount != 1 else f"one {r.unit.replace('-', ' ')} is one {r.per.replace('-', ' ')}", r.said)
    q = numbers.goal()
    if q is not None:
        if q.kind == "goal_count":
            read = f"{q.amount:,g} paying {_plural(q.of, q.amount or 2)}" + (f" by {q.by}" if q.by else "")
        else:
            what = "kept as pay, after costs" if q.kind == "goal_pay" else "in sales"
            year = f" ({_money(q, q.amount * PER_YEAR[q.period])} a year)" if q.period and q.period != "year" else ""
            read = f"{_money(q)}{(' a ' + q.period) if q.period else ''} {what}{year}"
        line("Goal", read, q.said)
    return out
