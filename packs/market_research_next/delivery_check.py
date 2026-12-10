"""The check a report passes on its way to the founder: plain code, no model.

The calculator reads each founder answer by its wording. When a phrasing is not one it
knows, it returns nothing, every figure built on that answer disappears, and a writer fills
the gap: on 2026-12-02 one report in eight had no price, margin or break-even at all
("£32 a day per dog"), and nothing told the founder their price had not been read. A review
of eight reports also found figures restated with another value, revenue rows counting a
different thing from the price, years past the stated capacity and writer instructions
printed as questions.

So the finished report is checked here, and what fails is said in the report, in plain
words, and kept with the run. Nothing is rewritten: a check that rewrote could introduce
the mistake it guards against. Each finding is

    {"code", "severity", "audience", "message", "detail"}

`audience` is "founder" for what the reader must be told and "internal" for what only we
need (an engine word that reached the page). `severity` is "critical" when it can change a
headline number or the decision, else "major" or "minor".
"""
from __future__ import annotations

import dataclasses
import logging
import math
import re
from typing import Any

_log = logging.getLogger(__name__)

KEY = "delivery_check"
_NOT_SECTIONS = frozenset({"prep", "brief", "site_map"})
_MONEY = re.compile(r"([$£€])\s?(\d[\d,]*(?:\.\d+)?)\s?(k\b)?", re.I)     # the checks written for these three
_A_NUMBER = re.compile(r"\d")
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")


# --------------------------------------------------------------------------- reading
def _facts(result: dict) -> dict[str, str]:
    from .analysis import base

    return {k: str(v) for k, v in base.intake_facts(result).items() if isinstance(v, (str, int, float))}


def _revenue_metrics(result: dict) -> dict:
    revenue = result.get("revenue")
    metrics = revenue.get("metrics") if isinstance(revenue, dict) else None
    return metrics if isinstance(metrics, dict) else {}


def _economics(result: dict) -> dict[str, dict]:
    """The figures as the report printed them; worked out again only for a report that kept
    no record of them (an empty list is a record: nothing was read)."""
    printed = _revenue_metrics(result).get("economics")
    if not isinstance(printed, list):
        from .analysis import economics
        printed = economics.figures(result).get("figures") or []
    return {f["key"]: f for f in printed if isinstance(f, dict) and f.get("key")}


def _years(result: dict) -> list[dict]:
    rows = _revenue_metrics(result).get("years") or []
    return [r for r in rows if isinstance(r, dict) and isinstance(r.get("units"), (int, float))]


def _plural(noun: str | None) -> str:
    from .quantity import _plural as plural
    return plural(noun or "")


_FILLER = frozenset({"paying", "active", "new", "monthly", "a", "the"})
_TIME = frozenset({"night", "day", "week", "month", "year", "hour", "session", "visit"})


def _same_thing(a: str, b: str) -> bool:
    """Two names for one unit: "paying inspector seats" and "inspector" count the same
    thing. Said to be different, a report was told its revenue counted one at the price of
    the other (review, 2026-12-06)."""
    x = {_singular(w) for w in re.findall(r"[a-z]+", a.lower())} - _FILLER
    y = {_singular(w) for w in re.findall(r"[a-z]+", b.lower())} - _FILLER
    # A word of time makes it another thing: a room night is not a room.
    return bool(x and y) and (x <= y or y <= x) and not (x ^ y) & _TIME


def _sentences(text: str) -> list[tuple[str, str]]:
    """Every sentence or table row of the printed report, with the heading it is under."""
    # A page that marks its headings has no others: its cover lines are not headings.
    out, heading, marked = [], "report", bool(re.search(r"^\s*#", text, re.M))
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            # The page's own headings, as a reader sees them: "### Positioning (where...)".
            heading, marked = re.sub(r"\s*\(.*\)\s*$", "", line.lstrip("# ").strip()) or heading, True
            continue
        if not marked and len(line) < 70 and not line.endswith((".", ":")) and "\t" not in line and " | " not in line:
            heading = line
        out += [(heading, s.strip()) for s in _SENTENCE.split(line) if s.strip()]
    return out


def _amounts(text: str) -> list[float]:
    return [float(m.group(2).replace(",", "")) * (1000 if m.group(3) else 1) for m in _MONEY.finditer(text)]


def _singular(word: str) -> str:
    from .analysis.revenue_plan import singular
    return singular(word or "")


def _unit_of(figure: dict | None) -> str | None:
    """The thing a price is per: "$ per therapist" -> "therapist"."""
    unit = str((figure or {}).get("unit") or "")
    said = re.search(r"\bper\s+([a-z][a-z -]*)$", unit, re.I)
    return _singular(said.group(1).split()[-1]) if said else None


def _quote(text: str, limit: int = 110) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "..."


def _finding(code: str, severity: str, message: str, detail: str = "",
             audience: str = "founder") -> dict[str, str]:
    return {"code": code, "severity": severity, "audience": audience, "message": message,
            "detail": detail}


# --------------------------------------------------------------------------- 1. coverage
#: Founder answers that hold a figure the calculator is meant to read, and the printed
#: figure that shows it was read.
_READ_AS = (
    (("business_model", "pricing"), ("price",), "price",
     "so the margin, break-even and revenue in this report are not worked out from it"),
    (("unit_economics",), ("unit_cost",), "cost of one sale",
     "so the margin and break-even are not worked out from it"),
    (("fixed_costs", "monthly_cost_estimate"), ("fixed_costs_month",), "monthly costs",
     "so break-even is not worked out from them"),
    (("service_capacity",), ("capacity_year", "capacity_month"), "capacity",
     "so the report does not test the goal or the yearly figures against it"),
    (("success_target",), ("target_revenue", "target_take_home"), "goal",
     "so the report does not say what reaching it would take"),
)


#: An amount of money in an answer: a sign, or a number with a money word after it.
#: Or a number said for one of something ("30 a visit", "30/visit", "I charge 30 for a
#: visit"): founders leave the sign off, and those answers are unread prices too.
#: Not a time of day ("5 p.m."), and not a number of things in a period ("6 a day", which
#: is a rate): each was reported as a price that could not be read.
_NOT_A_UNIT = r"(?!(?:day|week|month|year|time|bit|lot|few|while|go)\b)"
_MONEY_SAID = re.compile(
    r"[$£€]\s?\d|\b(?:gbp|usd|eur)\s?\d|"
    r"\d[\d,.]*\s?(?:k\b|gbp\b|usd\b|eur\b|dollars?\b|pounds?\b|euros?\b|quid\b|bucks?\b|pence\b|p\b(?!\.m)|cents?\b)|"
    rf"\d[\d,.]*\s*(?:/\s*{_NOT_A_UNIT}[a-z]|(?:a|an|per|each|for\s+(?:a|an|each|one))\s+{_NOT_A_UNIT}[a-z])|"
    r"\b(?:charg\w*|pric\w*|fees?|costs?)\s+(?:(?:is|are|of|about|around|them|it|me|us|from|at)\s+)*\d", re.I)
#: A rate: a number of things in a period ("6 dogs a day", "120 a month", "20 customers
#: daily", "20 clients/week"). Not a number of days or hours ("open 5 days a week").
_NOT_TIME = r"(?!(?:days?|hours?|weeks?|months?|mornings?|afternoons?|evenings?|nights?|shifts?)\b)"
_RATE_SAID = re.compile(rf"\d[\d,]*\s+{_NOT_TIME}(?:[a-z-]+\s+){{0,3}}?(?:(?:a|an|per|each|every)\s+(?:day|week|month|year)|"
                        r"daily|weekly|monthly|yearly|annually)\b|"
                        rf"\d[\d,]*\s*{_NOT_TIME}[a-z-]*\s*/\s*(?:day|week|month|year)\b", re.I)
_YEAR_DATE = re.compile(r"\b20\d\d\b")
#: What an answer has to hold for its figure to have been readable at all. Any digit was
#: enough, so "A 12-week coaching programme" with no price in it put "the price answer
#: could not be read" first on the page (review, 2026-12-06).
_HOLDS_A_FIGURE = {"price": _MONEY_SAID, "cost of one sale": _MONEY_SAID, "monthly costs": _MONEY_SAID,
                   "capacity": _RATE_SAID, "goal": _A_NUMBER}


def coverage(result: dict, figures: dict, years: list[dict]) -> list[dict]:
    from .analysis import base, founder_costs
    from .quantity import founder_numbers

    facts, out = _facts(result), []
    for fields, shown, what, so in _READ_AS:
        said = next(((f, facts[f]) for f in fields
                     if facts.get(f) and _HOLDS_A_FIGURE[what].search(_YEAR_DATE.sub(" ", facts[f]))), None)
        if said is None or any(k in figures for k in shown):
            continue
        if what == "capacity" and founder_numbers(result).ceiling() is not None:
            continue          # a limit on customers was read, and the yearly rows stop at it
        if what == "monthly costs" and founder_costs.unknown_costs(result):
            continue          # the report already says the costs are not worked out yet
        if what == "goal" and years:
            continue          # a goal given as a count of customers is read into the yearly rows
        if what == "cost of one sale" and "price" not in figures:
            continue          # no price was read either: that finding says it once
        severity = "critical" if what in ("price", "cost of one sale", "monthly costs") else "major"
        # The founder's words are quoted when the printed report may carry them. They are
        # stored as typed, and a dash or an "n/a" in the quoted answer made the print
        # refuse a finished report (fourth review, 2026-12-06).
        # As typed: the patterns read the answer in its plain form, and the founder is
        # shown their own words.
        typed = base.founder_words(result).get(said[0]) or said[1]
        quoted = f"The founder's {what} answer (\"{_quote(_plain(typed))}\") could not be read as a figure, {so}."
        plain = f"The founder's {what} answer could not be read as a figure, {so}."
        out.append(_finding(f"unread_{what.replace(' ', '_')}", severity,
                            quoted if _printable(quoted) else plain, f"field {said[0]}"))
    return out


def _plain(text: str) -> str:
    """The founder's words as the page can carry them inside quotation marks: the dashes a
    phone keyboard makes turned into commas, and their own double quotes into single ones.
    An inch mark in one quoted answer paired with the quotation mark of the next, and the
    print read the second answer as the report's own words (fifth review, 2026-12-06)."""
    return re.sub(r"\s*[—–]\s*", ", ", re.sub(r"[\"“”]", "'", str(text)))


def _printable(text: str) -> bool:
    """Whether the printed report's own rules let this sentence be shown."""
    try:
        from treadle.print.check import Result, _text_rules
        from .print import RULES

        seen = Result()
        _text_rules("Disclosures", text, RULES, seen)
        return seen.ok
    except Exception:
        return False


# --------------------------------------------------------------------------- 2. units
_RATIO = r"(\d[\d,]*(?:\.\d+)?)\s+{a}s?\s+(?:a|an|per|each|in\s+(?:a|an|each))\s+{b}\b"


_IN_A_YEAR = {"day": 365, "week": 52, "month": 12}


def _a_year_of(figures: dict, row: dict, counted: str, sold: str) -> bool:
    """Whether the yearly rows count customers at a year of a price said by the day, week
    or month: 100 members at $260 beside "$5 a member-week" is the same price, a year of
    it, and not members counted at one week's price (third review, 2026-12-06)."""
    extra = set(re.findall(r"[a-z]+", sold)) - set(re.findall(r"[a-z]+", counted))
    price, yearly = (figures.get("price") or {}).get("value"), row.get("price")
    if len(extra) != 1 or not extra <= _IN_A_YEAR.keys() or not set(re.findall(r"[a-z]+", counted)) <= set(
            re.findall(r"[a-z]+", sold)):
        return False
    return (isinstance(price, (int, float)) and isinstance(yearly, (int, float)) and yearly > 0
            and abs(yearly - price * _IN_A_YEAR[next(iter(extra))]) <= 0.01 * yearly)


def units(result: dict, figures: dict, years: list[dict]) -> list[dict]:
    """Revenue rows count one thing and price another: clinics at one seat's price."""
    sold = _unit_of(figures.get("price"))
    if not sold or not years:
        return []
    counted = _singular(str(years[0].get("unit") or ""))
    if not counted or counted == sold or _same_thing(counted, sold) or _a_year_of(figures, years[0], counted, sold):
        return []
    from .analysis import revenue_plan

    if revenue_plan.same_sale(result, counted, sold):
        return []
    from .analysis import sizing

    said = " ".join(_facts(result).values())
    # The price's own words name the unit two ways ("per therapist seat"): either may be
    # the one the founder counts per customer ("5 seats a clinic").
    words = list(dict.fromkeys(w for w in (sold, _singular(sizing.priced_per(result) or "")) if w))
    ratio = next((m for w in words if (m := re.search(_RATIO.format(a=re.escape(w), b=re.escape(counted)), said, re.I))), None)
    told = (f" The founder's answers say {ratio.group(1)} {_plural(_singular(ratio.group(0).split(' ')[1]))} a "
            f"{counted}, so each {counted} would bring {ratio.group(1)} times the revenue shown." if ratio else "")
    return [_finding(
        "units_mismatch", "critical",
        f"The yearly revenue counts {_plural(counted)} at the price of one {sold}.{told} Treat the yearly "
        "revenue figures as a floor.",
        f"years unit {counted}, price unit {sold}")]


# --------------------------------------------------------------------------- 3. bounds
def bounds(result: dict, figures: dict, years: list[dict]) -> list[dict]:
    out = []
    capacity = (figures.get("capacity_year") or {}).get("value")
    sold = _unit_of(figures.get("price"))
    if isinstance(capacity, (int, float)) and capacity > 0:
        over = [y for y in years if _singular(str(y.get("unit") or "")) == sold and y["units"] > capacity * 1.001]
        if over:
            worst = max(over, key=lambda y: y["units"])
            out.append(_finding(
                "years_over_capacity", "critical",
                f"Year {worst.get('year')} assumes {worst['units']:,.0f} {_plural(sold)}, "
                f"{worst['units'] / capacity:.0%} of the {capacity:,.0f} a year the founder's stated capacity allows, "
                "so the later yearly revenue is not reachable without more capacity.",
                f"{len(over)} rows over capacity"))
    fixed = (figures.get("fixed_costs_month") or {}).get("value")
    even = (figures.get("break_even_month") or {}).get("value")
    first = years[0] if years else None
    if (first and isinstance(fixed, (int, float)) and isinstance(even, (int, float))
            and _singular(str(first.get("unit") or "")) == sold and first.get("revenue") is not None
            and first["units"] >= even * 12 and first["revenue"] < fixed * 12 * 0.999):
        out.append(_finding(
            "year_one_contradiction", "critical",
            "Year 1 sells more than break-even yet brings in less than a year of fixed costs, so one of "
            "the two is built on a different unit or price; check both before relying on either.",
            f"units {first['units']} vs break-even {even}/month; revenue {first['revenue']} vs fixed {fixed * 12}"))
    return out


# --------------------------------------------------------------------------- 4. one value
def _known(figures: dict) -> set[float]:
    """Every value the calculator printed, as written and rounded either way: a number it
    produced is another of its figures, never a restatement of this one ("55 visits a
    month the goal requires" beside break-even 11)."""
    out: set[float] = set()
    for f in figures.values():
        value = f.get("value")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            out |= {float(value), float(round(value)), float(math.ceil(value - 1e-9)), round(float(value), 2)}
    return out


def _legit_break_evens(figures: dict) -> set[float]:
    from .analysis import sensitivity

    found = {round(float(f["value"])) for k, f in figures.items()
             if k.startswith("break_even_month") and isinstance(f.get("value"), (int, float))}
    for row in sensitivity.rows(list(figures.values())):
        if isinstance(row.get("break_even"), (int, float)):
            found.add(round(row["break_even"]))
    return found


#: An amount said as the monthly fixed costs, the amount and the words side by side.
#: Only linking words between them: "fixed costs include Sam's £2,150 wage" is one cost.
_FIXED_AFTER = re.compile(r"\bfixed\s+(?:monthly\s+|operating\s+)?(?:costs|overheads)\s*(?:\(|,)?\s*"
                          r"(?:(?:of|are|is|were|total(?:ling|ing)?|comes?\s+to|amount\s+to|run\s+(?:to|at)|"
                          r"sum\s+to|at|=|:)\s*)?(?:about|around|roughly|approximately|a\s+total\s+of)?\s*"
                          r"([$£€])\s?(\d[\d,]*(?:\.\d+)?)(k\b)?", re.I)
_FIXED_BEFORE = re.compile(r"([$£€])\s?(\d[\d,]*(?:\.\d+)?)(k\b)?\s*(?:a|per)?\s*(?:month\s+)?"
                           r"(?:in|of)\s+(?:monthly\s+)?fixed\s+(?:costs|overheads)\b", re.I)


#: Where a sentence turns to something else: what follows is not said of what came before.
_TURN = re.compile(r";|\b(?:while|whereas|but|although|though|compared\s+(?:to|with)|versus|vs\.?)\b", re.I)
_BREAK_EVEN = re.compile(r"\bbreak(?:s|ing)?[- ]?even\b", re.I)


def _said_of_break_even(sentence: str, at: int) -> bool:
    """Whether the number at `at` is in the part of the sentence that speaks of break-even:
    "break-even needs 11 visits a month, while a busy rival handles 60" says 60 of the
    rival (review, 2026-12-06)."""
    start = max((m.end() for m in _TURN.finditer(sentence, 0, at)), default=0)
    turn = _TURN.search(sentence, at)
    return bool(_BREAK_EVEN.search(sentence[start:turn.start() if turn else len(sentence)]))


def restated(result: dict, figures: dict, sentences: list[tuple[str, str]]) -> list[dict]:
    """A figure the code worked out, restated elsewhere with another value."""
    out, sold = [], _unit_of(figures.get("price"))
    legit, known = _legit_break_evens(figures), _known(figures)
    if sold and legit:
        pattern = re.compile(rf"\b(\d[\d,]*)\s+(?:[a-z]+\s+)?{re.escape(sold)}s?\s+(?:a|per|each)\s+month\b", re.I)
        seen: set[float] = set()
        for key, s in sentences:
            if not _BREAK_EVEN.search(s) or re.search(r"\b(?:if|when|at|once|after|with)\b.{0,40}\b(?:%|percent|price|cost)", s, re.I):
                continue
            for m in pattern.finditer(s):
                said = float(m.group(1).replace(",", ""))
                if not _said_of_break_even(s, m.start()):
                    continue
                if said not in known and said not in seen and all(abs(said - v) > 0.5 for v in legit):
                    seen.add(said)
                    out.append(_finding(
                        "break_even_restated", "major",
                        f"One section gives break-even as {said:,.0f} {_plural(sold)} a month, but the figures table "
                        f"gives {', '.join(f'{v:,.0f}' for v in sorted(legit)[:3])}. They should agree; check which is right.",
                        f"{key}: {_quote(s, 160)}"))
    fixed = (figures.get("fixed_costs_month") or {}).get("value")
    if isinstance(fixed, (int, float)):
        stated = set(_amounts(_facts(result).get("monthly_cost_estimate", "")))
        allowed = {fixed, fixed * 12} | stated | {a * 12 for a in stated} | known
        seen = set()
        for key, s in sentences:
            said = [float(m.group(2).replace(",", "")) * (1000 if m.group(3) else 1)
                    for m in list(_FIXED_AFTER.finditer(s)) + list(_FIXED_BEFORE.finditer(s))]
            for amount in said:
                # Within half and twice the sum: a salary or a goal beside the words is not one.
                if (fixed * 0.5 <= amount <= fixed * 2 and all(abs(amount - a) > 1.01 for a in allowed)
                        and amount not in seen):
                    seen.add(amount)
                    out.append(_finding(
                        "fixed_costs_restated", "major",
                        f"One section gives the monthly fixed costs as {amount:,.0f}, but the figures table "
                        f"gives {fixed:,.0f}. They should agree; check which is right against the founder's own list.",
                        f"{key}: {_quote(s, 160)}"))
    return out


def _ways(named: Any) -> set[str]:
    """Every way the currency a record names may be written before an amount: a record
    saying "USD" covers a sentence's "$40" and "US$40"."""
    from . import money

    text = named.strip() if isinstance(named, str) else ""
    head = text.split()[0] if text else ""
    # A code is the whole of what is named ("usd"), or opens a unit in capitals ("USD per
    # month"): "cups per day" does not name the Cuban peso.
    code = money.code(text) or (money.code(head) if head.isupper() else None) \
        or money.code(money.principal(money.split(text)[0]) or "")
    if not code:
        sign = money.split(text)[0]
        return {sign} if sign and not sign.isalpha() else set()
    return {code, money.sign(code)} | {s for s in money.signs() if code in money.could_be(s)}


def _in_text(text: str, own: str = "") -> list[tuple[str, float]]:
    """Every amount a text gives with a sign: (sign, amount)."""
    from . import money

    return [(m.group(1), float(m.group(2).replace(",", "")) * (1000 if m.group(3) else 1))
            for m in money.amounts(own).finditer(text)]


#: What marks a record as something the research found somewhere, and the fields of such
#: a record that hold a price.
_FOUND_AT = frozenset({"source_url", "url", "citation", "website", "sources", "source_urls", "source_domains"})
_PRICE_FIELD = re.compile(r"price|amount|fee|rate|cost|min|max|low|high|from|monthly|annual|value", re.I)


def _researched_money(result: dict) -> set[tuple[str, float]]:
    """Every amount the research itself holds in a record with a source, with its sign: a
    rival's "$40" found by the research is that rival's, however like the founder's £40 it
    looks. Only such records: read from every section's text, the report's own "$40 a
    visit" excused itself (second review, 2026-12-06)."""
    found: set[tuple[str, float]] = set()

    def walk(value: Any, sourced: bool) -> None:
        if isinstance(value, dict):
            sourced = sourced or bool(_FOUND_AT & value.keys())
            signs = _ways(value.get("currency") or value.get("unit"))
            for key, child in value.items():
                if (sourced and signs and isinstance(child, (int, float)) and not isinstance(child, bool)
                        and _PRICE_FIELD.search(str(key))):
                    found.update((sign, float(child)) for sign in signs)
                elif sourced and isinstance(child, str):
                    found.update(_in_text(child))
                else:
                    walk(child, sourced)
        elif isinstance(value, list):
            for child in value:
                walk(child, sourced)

    for key, section in result.items():
        if key not in _NOT_SECTIONS and key != "composition" and isinstance(section, dict):
            walk(section.get("data"), False)
            walk(section.get("metrics"), False)       # research figures are kept there with their source
    return found


def currency(result: dict, figures: dict, sentences: list[tuple[str, str]]) -> list[dict]:
    """A founder's own amount shown in another currency: "$24" for a £24 haircut. An
    amount the research found in that currency is someone else's and is left alone."""
    from . import money
    from .quantity import currency_of_the_business

    mine = money.split(str((figures.get("price") or {}).get("unit") or ""))[0]
    if not mine:
        return []
    # Which currency the sign on the price is: the business's own, else what the world
    # means by that sign.
    code = currency_of_the_business(result) or money.principal(mine) or mine
    own = {amount for text in _facts(result).values() for _, amount in _in_text(text, mine)}
    theirs = _researched_money(result)
    out, seen = [], set()
    for key, s in sentences:
        for sign, amount in _in_text(s, mine):
            # "$24" is the business's own for a Canadian one: only a sign that cannot be
            # its currency is another currency.
            other = sign != mine and code not in (money.could_be(sign) | {sign})
            if other and amount in own and amount not in seen and (sign, amount) not in theirs:
                seen.add(amount)
                out.append(_finding(
                    "wrong_currency", "major",
                    f"The figure {money.show(amount, sign)} appears in one section; the founder's "
                    f"answers give it in {code}.",
                    f"{key}: {_quote(s, 160)}"))
    return out


#: An amount said as the VAT threshold: "the £85,000 threshold", "threshold of £85k",
#: "registration once turnover exceeds £85,000". The last only as a rule ("once", "when",
#: "if"): "the founder's year 2 turnover exceeds £110,000" is a fact about the business,
#: and it was reported as a wrong threshold (review, 2026-12-06).
_THRESHOLD = re.compile(r"£\s?(\d[\d,]*(?:\.\d+)?)(k\b)?\s+(?:VAT\s+)?(?:registration\s+)?threshold|"
                        r"threshold[,\s]+(?:(?:of|is|at|stands at|sits at|currently|now|was)\s+)?(?:about\s+)?"
                        r"£\s?(\d[\d,]*(?:\.\d+)?)(k\b)?|"
                        r"(?:turnover|takings|sales)\s+(?:exceeds?|passes|goes over|is over|tops)\s+£\s?(\d[\d,]*(?:\.\d+)?)(k\b)?",
                        re.I)
#: What makes "turnover exceeds £X" a statement of the rule rather than of the business:
#: X is a threshold the rule once had. Told by its wording ("once", "must"), "the founder
#: must register because turnover exceeds £110,000" was reported as a threshold of
#: £110,000 (third review, 2026-12-06).
_PAST_THRESHOLDS = frozenset({85_000, 83_000, 82_000, 81_000, 79_000, 77_000, 73_000, 70_000, 68_000, 67_000})


def vat_threshold(result: dict, figures: dict, sentences: list[tuple[str, str]]) -> list[dict]:
    from .analysis import vat

    if "£" not in str((figures.get("price") or {}).get("unit") or "") and "£" not in " ".join(_facts(result).values()):
        return []
    out, seen = [], set()
    for key, s in sentences:
        if not re.search(r"\bVAT\b", s) or re.search(r"\bde-?regist", s, re.I):
            continue          # the deregistration threshold is another figure
        said = []
        for m in _THRESHOLD.finditer(s):
            number, k = next((m.group(i), m.group(i + 1)) for i in (1, 3, 5) if m.group(i))
            amount = float(number.replace(",", "")) * (1000 if k else 1)
            if m.group(5) and amount not in _PAST_THRESHOLDS:
                continue      # a fact about this business, not the rule
            said.append(amount)
        for amount in said:
            if 50_000 <= amount <= 150_000 and amount != vat.THRESHOLD_GBP and amount not in seen:
                seen.add(amount)
                out.append(_finding(
                    "vat_threshold", "major",
                    f"One section gives the VAT registration threshold as £{amount:,.0f}; it is "
                    f"£{vat.THRESHOLD_GBP:,} of taxable turnover a year.",
                    f"{key}: {_quote(s, 160)}"))
    return out


# --------------------------------------------------------------------------- 5. engine words
_SECTION_KEY = re.compile(r"\((?:prep|five_forces|competitive_landscape|customer_voice|market_size|"
                          r"target_personas|multi_perspective|go_to_market|generic_strategy|analog_markets|"
                          r"competitor_count|community_discovery|site_map|sizing|differentiators|positioning)\)")
_INSTRUCTION = re.compile(r"\b(?:never|do not|don't)\s+(?:show|name|mention|write|use)\s+(?:it|this|them)\b", re.I)


def engine_words(result: dict, figures: dict, sentences: list[tuple[str, str]]) -> list[dict]:
    out = []
    for key, s in sentences:
        if _SECTION_KEY.search(s):
            out.append(_finding("section_key_shown", "minor", "", f"{key}: {_quote(s, 160)}", "internal"))
        elif _INSTRUCTION.search(s):
            out.append(_finding("instruction_shown", "major", "", f"{key}: {_quote(s, 160)}", "internal"))
        elif "price" in figures and re.search(r"\bunit price\b", s, re.I) and re.search(r"not in the founder'?s answers", s, re.I):
            out.append(_finding("answered_marked_missing", "minor", "", f"{key}: {_quote(s, 160)}", "internal"))
    return out


# --------------------------------------------------------------------------- 6. the last steps
def receipts(report: Any, sentences: list[tuple[str, str]] | None = None) -> list[dict]:
    """What the run's own last steps left undone, said to the reader. The sentence check
    (audit.py) and the verdict's salvage (compose.py) each kept a record nobody read: a
    check that failed looked like one that found nothing, and sentences it could not
    remove stayed without a word (review, 2026-12-06).

    Only what the reader can see is counted and placed: the statements are found again in
    the printed report (`sentences`) and named by the heading they are under. They are not
    quoted: the check's own record also holds text that is never printed, and a quoted
    line of it made the print refuse the whole report (third review, 2026-12-06)."""
    execution = getattr(report, "execution", None) or {}
    result = getattr(report, "result", None) or {}
    out, audit = [], execution.get("audit")
    if isinstance(audit, dict):
        from . import audit as last_check

        quotes = [last_check._norm(s["quote"]) for s in audit.get("struck") or []
                  if isinstance(s, dict) and isinstance(s.get("quote"), str)]
        seen = [(heading, s) for heading, s in sentences or [] if quotes and last_check._struck(s, quotes)]
        left = len({s for _, s in seen})
        under = list(dict.fromkeys(heading for heading, _ in seen if heading != "report"))[:4]
        where = (" " + ("They are" if left != 1 else "It is") + " under: " + ", ".join(under) + ".") if under else ""
        count = f"{left} statement{'s' if left != 1 else ''}"
        if audit.get("withheld"):
            # The check ran and its removals broke a rule of the printed report, so the
            # report went out as written: said as that, not as a check that did not finish.
            out.append(_finding(
                "last_check_not_applied", "major",
                f"The final sentence-by-sentence check found {count if left else 'statements'} it could not "
                "confirm against the founder's answers or the evidence, but its removals could not be "
                f"applied to this report, so {'they remain' if left != 1 else 'it remains'} in it.{where}",
                "withheld"))
        else:
            if audit.get("ok") is False:
                out.append(_finding(
                    "last_check_unfinished", "major",
                    "The final sentence-by-sentence check of this report did not finish, so its statements "
                    "about rivals and about what the founder said were not all set against the evidence.",
                    ", ".join(audit.get("failures") or [])))
            if left:
                out.append(_finding(
                    "last_check_unresolved", "minor",
                    f"The final check could not confirm {count} in this report against the founder's answers "
                    f"or the evidence, and could not take {'them' if left != 1 else 'it'} out without "
                    f"leaving a gap.{where}", f"{left} still printed"))
        trimmed = audit.get("verdict_sentences_removed")
        if isinstance(trimmed, int) and trimmed > 0:
            out.append(_finding(
                "verdict_trimmed", "minor",
                f"The final check took {trimmed} sentence{'s' if trimmed != 1 else ''} out of the verdict's own "
                "wording, so what is written beside the verdict is shorter than the sections that support it.",
                f"{trimmed} removed from the verdict"))
    composition = result.get("composition")
    composed = composition.get("data") if isinstance(composition, dict) else None
    if isinstance(composed, dict) and composed.get("available") and composed.get("salvaged"):
        out.append(_finding(
            "verdict_salvaged", "minor",
            "Part of the wording written for the verdict failed a check and was left out, so what is "
            "written beside the verdict is shorter than the sections that support it.",
            str(composed.get("salvaged"))[:200]))
    return out


# --------------------------------------------------------------------------- the check
CHECKS = (coverage, units, bounds, restated, currency, vat_threshold, engine_words)


def printed_text(report: Any) -> str:
    """The report as the founder reads it; empty when it cannot be printed."""
    from .print import report_text

    try:
        return report_text(report)
    except Exception as exc:
        _log.warning("delivery check could not print the report: %s", type(exc).__name__)
        return ""


def check(report: Any, text: str | None = None) -> list[dict]:
    """Every finding on a finished report, founder-facing first."""
    result = report.result or {}
    figures, years = _economics(result), _years(result)
    printed = printed_text(report) if text is None else text
    sentences = _sentences(printed)
    found: list[dict] = []
    if text is None and not printed.strip():
        # Nothing to read is not nothing found: the text checks did not run.
        found.append(_finding("report_not_printed", "major", "", "the report could not be printed", "internal"))
    try:
        found += receipts(report, sentences)
    except Exception as exc:
        _log.warning("delivery check receipts failed: %s", type(exc).__name__)
    for run in CHECKS:
        try:
            if run in (coverage, units, bounds):
                found += run(result, figures, years)
            else:
                found += run(result, figures, sentences)
        except Exception as exc:    # one broken check never hides the others or the report
            _log.warning("delivery check %s failed: %s", run.__name__, type(exc).__name__)
    order = {"critical": 0, "major": 1, "minor": 2}
    return sorted(found, key=lambda f: (f["audience"] != "founder", order.get(f["severity"], 3)))


def checked(report: Any) -> Any:
    """The report with its delivery check recorded in the execution receipt."""
    if not isinstance(getattr(report, "result", None), dict):
        return report
    try:
        findings = check(report)
    except Exception as exc:        # never the reason a finished report is lost
        _log.warning("delivery check failed: %s", type(exc).__name__)
        record = {"findings": [], "ok": False, "ran": False, "error": type(exc).__name__}
        return dataclasses.replace(report, execution={**(report.execution or {}), KEY: record})
    if findings:
        _log.warning("delivery check: %d finding(s): %s", len(findings),
                     ", ".join(sorted({f["code"] for f in findings})))
    record = {"findings": findings, "ran": not any(f["code"] == "report_not_printed" for f in findings),
              "ok": not any(f["audience"] == "founder" and f["severity"] == "critical" for f in findings)
              and not any(f["code"] == "report_not_printed" for f in findings)}
    return dataclasses.replace(report, execution={**(report.execution or {}), KEY: record})


def told(report: Any, severity: str | None = None) -> list[str]:
    """What the founder is told, in the order of importance, each once; only the critical
    ones with severity="critical"."""
    record = ((getattr(report, "execution", None) or {}).get(KEY) or {})
    return list(dict.fromkeys(f["message"] for f in record.get("findings") or []
                              if f.get("audience") == "founder" and f.get("message")
                              and (severity is None or f.get("severity") == severity)))
