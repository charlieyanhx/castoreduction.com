"""Yearly revenue from what the founder stated, worked out in code.

Left to the writer, one brief's first year was $12,000 in one run and $2.4B in the next,
and briefs with no target got volumes nobody stated. Year 1 is now the founder's target at
the founder's price. Later years hold where year 1 leaves them, with the most the business
could do beside them where the founder gave a capacity or a limit (`_held`). No target means no rows, and a target bigger than the customers
counted, or than stated capacity, is refused with the reason. None means the answers could
not be read and the writer's rows stand.

The price is what the founder charges, read from how they make money first: on Gate 2 the
unit-cost answer's "$6 per bay-hour" was taken for the price of a $45 hour. A count reached
"by month 12" is where year 1 ends, not what it averages.
"""
from __future__ import annotations

import math
import re
from typing import Any

from . import base, lineage, sizing

NO_TARGET = ("No yearly revenue is shown because the founder stated no sales target to work "
             "it out from.")
_PERIODS = {"day": 365, "week": 52, "month": 12}
_SCALE = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6}
_NUMBER = r"(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|m|million)?\b"
_NOUN = r"[a-z]+(?:-[a-z]+)*"
_RATE = re.compile(rf"(?<![$£€\d,.]){_NUMBER}\s+({_NOUN})\s+(?:a|an|per|each)\s+(day|week|month)\b",
                   re.I)
_COUNT = re.compile(rf"(?<![$£€\d,.]){_NUMBER}\s+(?:(?:paying|active|new|regular|monthly)\s+)?([a-z]+)",
                    re.I)
_MONEY = re.compile(rf"[$£€]{_NUMBER}", re.I)
_SENTENCE = re.compile(r"(?<=[.!?;])\s+|,\s+(?=(?:he|she|they|and|but)\b)")
#: A figure someone else stated ("my old boss reckons the branch turns over £1.2m") is not
#: the founder's target: on 2026-11-18 it was read as one.
_SOMEONE_ELSE = re.compile(r"\b(?:he|she|they|his|her|their)\b|\breckons?\b|\baccording\s+to\b|"
                           r"\bmy\s+(?:old\s+|former\s+)?(?:boss|cousin|friend|brother|sister|dad|mum|"
                           r"mom|father|mother|uncle|aunt|neighbou?r|mate|colleague|manager)\b", re.I)
#: The period money is said for: "$8k a month" is a rate, and a year of it is twelve.
#: Until 2026-11-18 a monthly amount was read as the whole year; from then until
#: 2026-12-01 it was dropped, so "£10k a month coming in" missed the VAT threshold.
_MONEY_PERIOD = re.compile(r"\s*(?:(?:a|an|per|each|every|/)\s*(day|week|month|year|annum)\b|"
                           r"(daily|weekly|monthly|yearly|annually))", re.I)
_PER_YEAR = {"day": 365, "daily": 365, "week": 52, "weekly": 52, "month": 12, "monthly": 12,
             "year": 1, "yearly": 1, "annum": 1, "annually": 1}
#: A goal for what the founder keeps, not what comes in: "take home $6,000 a month",
#: "clear $50k", "$40k profit". Read as sales, one report's year 1 was a month's pay
#: (2026-12-01).
#: The words count only where they govern the amount: before it ("clear $50k", "net $5k",
#: "a salary of $40k") or straight after it ("$60k profit", "$5k a month net"). Read
#: anywhere in the sentence, "a 15% profit margin", "enough to make a living", "net of
#: refunds" and "a clear target" each turned a sales goal into pay (review, 2026-12-06).
_PAY_BEFORE = re.compile(r"\b(?:take[\s-]?home|clear(?:s|ing)?|net(?:ting)?|pocket(?:ing)?|"
                         r"pay(?:ing)?\s+(?:myself|ourselves|me)|(?:salary|wage|profit)\s+of)\s+"
                         r"(?:(?:of|about|around|roughly|maybe|like|say|at\s+least|over|up\s+to)\s+)*$", re.I)
#: Straight after the amount, never across a comma: "$10k a month, profit will follow" and
#: "$20k a month, wages included" are sales (third review, 2026-12-06).
_PAY_AFTER = re.compile(
    r"\s*(?:(?:a|an|per|each|every)\s+(?:day|week|month|year)\s*)?(?:"
    r"(?:(?:in|of|as)\s+)?(?:(?:my|our|a|the)\s+)?(?:take[\s-]?home\b|net\b(?!\s+of\b)|"
    r"(?:net\s+|pure\s+|clear\s+)?profit\b(?!\s+margin)|(?:own\s+)?pockets?\b|salary\b|"
    r"wages?\b(?!\s+(?:for|included|bill)))"
    r"|,?\s*(?:enough\s+)?for\s+(?:myself|me|ourselves|us)\b"
    r"|after\s+(?:all\s+)?(?:costs|expenses|tax|bills)\b"
    r"|to\s+live\s+on\b|(?:would\s+be\s+)?(?:a\s+)?(?:good\s+|decent\s+|fair\s+)?living\b)", re.I)
_PAY_SAID = re.compile(r"\btake[\s-]?home\b", re.I)
#: The amount said as money coming in, which settles it whatever else the sentence says:
#: "$5,000 a month in sales so I can pay myself" is sales.
_SALES_AFTER = re.compile(r"\s*(?:(?:a|an|per|each|every)\s+(?:day|week|month|year)\s*)?,?\s*"
                          r"(?:(?:in|of)\s+)?(?:sales|revenue|turnover|takings)\b|\s*(?:a|per)\s+\w+\s+coming\s+in\b",
                          re.I)


def _is_pay(part: str, money: re.Match) -> bool:
    """Whether the amount is what the founder keeps rather than what comes in."""
    if _SALES_AFTER.match(part, money.end()):
        return False
    return bool(_PAY_SAID.search(part) or _PAY_BEFORE.search(part[:money.start()])
                or _PAY_AFTER.match(part, money.end()))
_NOT_A_COUNT = frozenset({"a", "and", "at", "by", "days", "in", "month", "months", "of", "on", "or",
                          "percent", "per", "the", "to", "week", "weeks", "year", "years"})
_CHARGE = re.compile(rf"\bcharges?\s+(?:about\s+|around\s+)?([$£€])(\d+(?:\.\d+)?)\s+"
                     rf"(?:per|a|an|each)\s+({_NOUN})", re.I)
_ITEM_COSTS = re.compile(r"([$£€])(\d+(?:\.\d+)?)\s+([a-z]+)\s+costs?\b", re.I)
_PER_UNIT = re.compile(rf"([$£€])(\d+(?:\.\d+)?)\s+(?:per|a|an|each)\s+"
                       rf"(?!(?:day|week|month|year)\b)({_NOUN})", re.I)
#: An amount the founder calls the price in so many words: "£120 per walk is the price",
#: "the price is £120 a walk". Said in the cost answer it is still the price: a live
#: report had no figure at all because nothing read it there (found 2026-12-06).
_CALLED_PRICE = re.compile(rf"([$£€])(\d+(?:\.\d+)?)\s+(?:per|a|an|each)\s+({_NOUN})\s+is\s+(?:the|our|my)\s+price\b",
                           re.I)
_PRICE_IS = re.compile(rf"\b(?:the|our|my)\s+price\s+is\s+(?:about\s+|around\s+)?([$£€])(\d+(?:\.\d+)?)\s+"
                       rf"(?:per|a|an|each)\s+({_NOUN})", re.I)
#: Where a price is said, and how: the unit-cost answer gives prices only in forms that say
#: they are one, because its "per item" amounts are what an item costs the founder.
_PRICE_SAID = (("business_model", (_CHARGE, _ITEM_COSTS, _CALLED_PRICE, _PRICE_IS, _PER_UNIT)),
               ("pricing", (_CHARGE, _ITEM_COSTS, _CALLED_PRICE, _PRICE_IS, _PER_UNIT)),
               ("unit_economics", (_CHARGE, _ITEM_COSTS, _CALLED_PRICE, _PRICE_IS)))
_TIER = re.compile(r"\b([A-Z][a-z]+)\s+([$£€])(\d+(?:\.\d+)?)\s+(?:a|per)\s+month\b")
_MIX = re.compile(r"(\d{1,3})\s?%\s+([A-Z][a-z]+)")
#: A goal for the end of the second year, not the first.
_BY_YEAR_TWO = re.compile(r"\b(?:year\s+(?:two|2)|(?:the\s+)?second\s+year|two\s+years|2\s+years|24\s+months|month\s+24)\b",
                          re.I)
_BY_YEAR_END = re.compile(r"\bby (?:the )?(?:end of )?(?:month 12|month twelve|year[- ]end|"
                          r"(?:the )?end of (?:the )?(?:first )?year|(?:the )?end of (?:20\d\d|next year))\b",
                          re.I)


def answer_to(context: dict, name: str) -> str:
    """What the founder said, never what a model inferred from it."""
    record = base.attribute(context, name)
    stated = record.get("value") if record.get("basis") == "customer_stated" else None
    return base.intake_facts(context).get(name) or (stated if isinstance(stated, str) else "")


def _amount(match: re.Match) -> float:
    return float(match.group(1).replace(",", "")) * _SCALE.get((match.group(2) or "").lower(), 1)


def _singular(noun: str) -> str:
    noun = noun.lower()
    if noun.endswith("ies"):
        return noun[:-3] + "y"
    return noun[:-1] if noun.endswith("s") and not noun.endswith("ss") else noun


def singular(noun: str) -> str:
    """A noun's singular, as this module reads units: "visits" is "visit"."""
    return _singular(noun)


def _rates(text: str) -> list[dict]:
    return [{"amount": _amount(m), "noun": m.group(3).lower(), "period": m.group(4).lower(),
             "yearly": _amount(m) * _PERIODS[m.group(4).lower()]} for m in _RATE.finditer(text)]


def _rate(text: str) -> dict | None:
    found = _rates(text)
    return found[0] if found else None


def _comparable(noun: str, unit: str) -> bool:
    """A bay-hour is an hour of capacity; a drink is a drink."""
    a, b = _singular(noun), _singular(unit)
    return a == b or a.endswith(f"-{b}") or b.endswith(f"-{a}")


#: A rate said as a hope for the first months, not a limit: "maybe 40 a week at first".
_STARTING = re.compile(r"\b(?:at first|initially|maybe|perhaps|expect(?:ed|s)?|hope|estimate)\b",
                       re.I)


#: What bounds a rate within its sentence: "5 a day, 5 days a week, 48 working weeks a year".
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


def _days_a_week(sentence: str) -> int | None:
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


#: A rate said for each person working: "14 a day each, me and Sam".
_RATE_EACH = re.compile(r"\b(?:a|per)\s+(?:day|week|month)\s+each\b", re.I)
_ME_AND = re.compile(r"\bme((?:,\s*[A-Za-z]+)*)\s+and\s+(?:my\s+)?[A-Za-z]+", re.I)
_OF_US = re.compile(r"\b(?:the\s+)?(two|three|four|five|six|both|\d)\s+of\s+us\b", re.I)
#: The founder's own total after a rate: "6 a day, 5 days a week. so like 120 a month".
_OWN_TOTAL = re.compile(r"\bso\s+(?:like\s+|about\s+|roughly\s+|around\s+|maybe\s+)?(\d[\d,]*)\s+"
                        r"(?:a|per)\s+(week|month)\b", re.I)


def _people(text: str) -> int | None:
    """How many people a rate "each" is for: "me and Sam" is two; None when not said."""
    named = _ME_AND.search(text)
    if named:
        return 2 + named.group(1).count(",")
    said = _OF_US.search(text)
    if said:
        word = said.group(1).lower()
        return _HOW_MANY.get(word) or int(word)
    return None
#: "38 weeks a year", said any of the ways a year is said after a number of weeks. With
#: "every year" unread, a term-time club was given all 52 (the rewording set, 2026-12-09).
_WEEKS_A_YEAR = re.compile(r"\b([1-5]?\d)\s+(?:working\s+)?weeks?\s*(?:(?:a|per|each|every|in\s+(?:a|the|each|every)|"
                           r"of\s+(?:the|each|every)|out\s+of\s+(?:the|each|every))\s+year\b|/\s*year\b|yearly\b|annually\b)",
                           re.I)
#: A rate stated for each of something the venture has several of: "Each van can do 5".
_EACH_RESOURCE = re.compile(r"\beach\s+([a-z]+)\s+(?:can|could|will|would|does|do)\b", re.I)
_HOW_MANY = {"two": 2, "both": 2, "three": 3, "four": 4, "five": 5, "six": 6}


#: Words that make a number of weeks the weeks not worked: "closed 4 weeks of the year".
_WEEKS_NOT_WORKED = re.compile(r"\b(?:no|not|never|closed?|shuts?|off|holidays?|breaks?|away|vacation|except|"
                               r"excluding|apart\s+from)\b", re.I)
_CLAUSE = re.compile(r"[^.;:!?()\n,]+")


def weeks_a_year(text: str) -> int | None:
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


def _bounded(rate: dict, sentence: str) -> dict:
    """A daily or weekly rate over the days and weeks the sentence says it runs, instead
    of every day of the year (2026-11-19: "5 jobs a day, 5 days a week, 48 weeks a year"
    was read as 5 x 365)."""
    days, weeks = _days_a_week(sentence), weeks_a_year(sentence)
    per_year = weeks or 52
    if rate["period"] == "day" and days:
        worked = days * per_year
        # The days worked a year, so a daily break-even is per working day (2026-11-20).
        return {**rate, "yearly": rate["amount"] * worked, "days_a_year": worked}
    if rate["period"] == "day" and weeks:
        # The weeks and not the days: the most is every day of those weeks, and there are no
        # working days to divide a break-even by (step 8, 2026-12-10).
        return {**rate, "yearly": rate["amount"] * 7 * weeks}
    elif rate["period"] == "week" and weeks:
        yearly = rate["amount"] * per_year
    else:
        return rate
    return {**rate, "yearly": yearly}


def _how_many(context: dict, resource: str) -> int | None:
    """How many of a resource the answers say there are: "two vans", "both vans", "3 chairs"."""
    said = " ".join(str(v) for v in base.intake_facts(context).values())
    noun = re.escape(_singular(resource.lower()))
    m = re.search(rf"\b(\d{{1,2}}|{'|'.join(_HOW_MANY)})\s+{noun}s?\b", said, re.I)
    if not m:
        return None
    word = m.group(1).lower()
    return _HOW_MANY.get(word) or int(word)


#: Units of measure: a cost per ton or per hour is never the sale under another word.
_MEASURE = frozenset({"ton", "tonne", "kg", "kilo", "lb", "pound", "ounce", "oz", "gram", "litre",
                      "liter", "gallon", "mile", "km", "hour", "minute", "foot", "metre", "meter",
                      "yard", "acre"})
_COST_PER = re.compile(r"[$£€]\s?\d[\d,.]*\s+(?:per|a|an|each)\s+([a-z]+)", re.I)
#: Who buys, as against what is sold: a cost per client is not a cost per sale.
_BUYER = re.compile(r"^(?:client|customer|account|member|subscriber|household|famil|person|"
                    r"people|business|compan|office|site|user)", re.I)


def same_sale(context: dict, word: str, unit: str) -> bool:
    """Whether a noun is the sale under another word: "$7 a dog" and "6 dogs a day" beside
    "$110 a groom". It is when the founder counts their capacity in it, or prices a cost by
    it and never says how many of it a sale or a customer has. A stated count ("about 35
    plants", "2 visits a month"), a buyer ("per client") or a unit of measure is a different
    unit. Until 2026-12-01 any other word was, so the margin on a job priced one way and
    costed another fell to the writer."""
    word, unit = _singular(word), _singular(unit or "")
    if not unit or word == unit or word in _MEASURE or word in _PERIODS or _BUYER.match(word):
        return False
    facts = base.intake_facts(context)
    elsewhere = " ".join(str(v) for k, v in facts.items() if k != "service_capacity")
    # "35 plants", "2 monthly visits": a count. "$6 a house" is a price by it, not a count.
    if re.search(rf"\b\d[\d,]*\s+(?:(?!(?:a|an|per|each)\b)[a-z]+\s+)?{re.escape(word)}s?\b",
                 elsewhere, re.I):
        return False
    costed = {_singular(m.group(1).lower()) for m in _COST_PER.finditer(str(facts.get("unit_economics") or ""))}
    return word in costed


def _capacity_rates(context: dict, unit: str, *, starting: bool) -> list[dict]:
    """The capacity answer's rates in the unit sold, from its limits or its hedged
    starting estimates. A rate for each of several resources counts them all; when how
    many is not said, that rate is left out rather than read as the whole capacity."""
    sentences = re.split(r"(?<=[.!?])\s+", answer_to(context, "service_capacity") or "")
    found = []
    for sentence in sentences:
        if bool(_STARTING.search(sentence)) != starting:
            continue
        each = _EACH_RESOURCE.search(sentence)
        times = _how_many(context, each.group(1)) if each else 1
        if not each and _RATE_EACH.search(sentence):
            times = _people(sentence)
        if times is None:
            continue
        for rate in _rates(sentence):
            if _comparable(rate["noun"], unit) or same_sale(context, rate["noun"], unit):
                rate = _bounded(rate, sentence)
                found.append({**rate, "yearly": rate["yearly"] * times})
    own = _OWN_TOTAL.search(answer_to(context, "service_capacity") or "")
    if own and found and not starting:
        # The founder's own total stands over one worked out from their rate: "6 a day, 5
        # days a week. so like 120 a month" printed as 130 beside their 120 (2026-12-01).
        yearly = float(own.group(1).replace(",", "")) * _PERIODS[own.group(2).lower()]
        top = max(found, key=lambda r: r["yearly"])
        found = [{**r, "yearly": yearly} if r is top else r for r in found]
    return found


def stated_capacity(context: dict, unit: str) -> dict | None:
    """The most the founder says can be served, in the unit sold. The largest is used:
    "open 70 hours a week, so 210 bay-hours" means 210. A starting estimate ("maybe 40
    a week at first") is not a limit and is left out (2026-11-17). A typed capacity is used
    first, converted to the unit sold through the founder's own ratios (quantity.py)."""
    from ..quantity import founder_numbers

    from ..quantity import not_known

    if not_known(context, "capacity"):
        return None
    numbers = founder_numbers(context)
    if numbers.of_kind("capacity"):
        typed = numbers.capacity(unit)
        if typed:
            lineage.read("capacity", typed["yearly"], text=typed["said"], field="service_capacity", how="typed",
                         note="put in the unit sold and over a year by quantity.FounderNumbers.capacity")
            return typed
        # Counted in a unit no ratio ties to the unit sold ("6 dogs a day", priced per
        # groom). The wording reader checks what is counted in its own way: where it reads
        # the same year as one of the typed lines, the two agree and it stands. Otherwise
        # no figure, and the review page asks.
        years = [q.yearly() for q in numbers.of_kind("capacity") if q.amount is not None and q.period]
        said = max(_capacity_rates(context, unit, starting=False), key=lambda r: r["yearly"], default=None)
        if said and any(y and abs(y - said["yearly"]) <= 0.005 * said["yearly"] for y in years):
            lineage.read("capacity", said["yearly"], pattern=_RATE, field="service_capacity",
                         text=f"{said['amount']:g} {said['noun']} a {said['period']}",
                         note="the wording, which agrees with a typed line in another unit")
            return said
        return None
    found = _capacity_rates(context, unit, starting=False)
    top = max(found, key=lambda r: r["yearly"], default=None)
    if top:
        lineage.read("capacity", top["yearly"], pattern=_RATE, field="service_capacity",
                     text=f"{top['amount']:g} {top['noun']} a {top['period']}",
                     note="the largest rate said, over a year")
    return top


def starting_volume(context: dict, unit: str) -> dict | None:
    """What the founder expects to sell at first, when the capacity answer hedges a rate
    as a starting estimate."""
    first = next(iter(_capacity_rates(context, unit, starting=True)), None)
    if first:
        lineage.read("starting", first["yearly"], pattern=_RATE, field="service_capacity",
                     text=f"{first['amount']:g} {first['noun']} a {first['period']}",
                     note="a rate hedged as a starting estimate (_STARTING)")
    return first


def _customers(text: str) -> dict | None:
    """A count of something the founder aims at: "300 paying instructors". Never a number
    with its own scale word taken for the thing counted: "4.5 lakh a month in sales" was
    read as a goal of 4.5 "lakh", and shown as 4 customers (the line set, 2026-12-09)."""
    from ..said_amount import MONEY_WORDS, SCALE_WORDS

    # Nor money taken for it: "1,800 pounds a month" was 1,800 paying customers to this
    # reader, and the review page asked which of the two goals was right (the rewording
    # set, 2026-12-09).
    not_counted = _NOT_A_COUNT | SCALE_WORDS | MONEY_WORDS
    return next(({"amount": _amount(m), "noun": m.group(3).lower()} for m in _COUNT.finditer(text)
                 if m.group(3).lower() not in not_counted), None)


def item_price(context: dict) -> tuple[float, str, str] | None:
    """The founder's price for one item, its unit and currency: what they charge. The
    typed price first, as the figures use it: read from the wording alone, a price per
    person-session became a price per session, and the plan said the target needed four
    times the capacity while the figures beside it said a third (found 2026-12-07)."""
    from ..quantity import founder_numbers

    from ..quantity import not_known

    if not_known(context, "price"):
        return None
    numbers = founder_numbers(context)
    typed = numbers.price()
    if numbers.paid_by_commission():
        # A commission business: the typed price or none, never the words (a review).
        if typed is None:
            return None
        lineage.read("price", float(typed.amount), typed)
        return float(typed.amount), typed.per or "sale", typed.sign or "$"
    if typed is not None and typed.per and not typed.period:
        lineage.read("price", float(typed.amount), typed)
        return float(typed.amount), typed.per, typed.sign or "$"
    for name, patterns in _PRICE_SAID:
        text = answer_to(context, name)
        for pattern in patterns:
            for match in pattern.finditer(text):
                # Only "£4 a dog" can be a cost: "charges £45 per groom" and "a £14 basket
                # costs" say a price in their own words.
                if pattern is not _PER_UNIT or not _in_a_cost(text, match.start()):
                    lineage.read("price", float(match.group(2)), match, field=name)
                    return float(match.group(2)), _singular(match.group(3)), match.group(1)
    return None


#: What the founder spends, said in the clause before an amount: "products cost about £4".
_COST_WORDS = re.compile(r"\b(?:costs?|spend|spends|spent|expenses?|supplies|stock)\b", re.I)


def _in_a_cost(text: str, at: int) -> bool:
    """An amount in a sentence about what the founder spends is not their price
    (2026-11-20, live: "Shampoo and products cost about £4 a dog" was read as the price)."""
    start = max(text.rfind(c, 0, at) for c in ".;!?,\n") + 1
    return bool(_COST_WORDS.search(text[start:at]))


def monthly_tiers(context: dict) -> list[tuple[str, float, str]]:
    """The founder's monthly plans as (name, price, currency sign): "Starter $39 a month"."""
    text = answer_to(context, "business_model") or answer_to(context, "pricing") or ""
    return [(m.group(1), float(m.group(3)), m.group(2)) for m in _TIER.finditer(text)]


def _tier_price(context: dict) -> tuple[float, str] | None:
    """A yearly price weighted by the tier mix the founder expects; None without a full mix."""
    text = answer_to(context, "business_model") or answer_to(context, "pricing")
    found = list(_TIER.finditer(text))
    tiers = {m.group(1): float(m.group(3)) for m in found}
    mix = {m.group(2): float(m.group(1)) for m in _MIX.finditer(text)}
    if len(tiers) < 2 or not mix or not set(mix) <= set(tiers) or abs(sum(mix.values()) - 100) > 1:
        return None
    monthly = sum(tiers[name] * share / 100 for name, share in mix.items())
    said = ", ".join(f"{share:g}% {name}" for name, share in mix.items())
    cur = found[0].group(2) if found else "$"
    return monthly * 12, f"at the expected mix of {said}, {cur}{monthly:g} a month on average"


def _market(context: dict) -> dict | None:
    """The largest count of customers in the founder's first market."""
    raw = ((base.upstream(context, "market_size") or {}).get("metrics") or {}).get("figures")
    figures = [read[0] for item in raw or [] if (read := sizing.read_figure(item))[0]]
    where = answer_to(context, "geography") or None
    return max(sizing.customer_base(figures, None, where)[0], key=lambda f: f["value"], default=None)


def _row(year: int, units: float, unit: str, price: float, basis: str, up_to: dict | None = None) -> dict[str, Any]:
    units = round(units)
    row = {"year": str(year), "units": units, "unit": unit, "price": price,
           "revenue": round(units * price, 2), "basis": basis, **({"up_to": up_to} if up_to else {})}
    lineage.made(row, read=("goal", "capacity", "price"), helpers=("_row", "_held", "later"))
    return row


def _held(first: float, unit: str, price: float, basis: str, most: float | None,
          limit: str = "the customers counted", of: str = "year 1", *, own: bool = False,
          a_year: bool = True) -> list[dict]:
    """Year 1, then years 2 and 3 as two things that are known: sales held where year 1
    leaves them, and the most the business itself could do, where the founder gave one
    (the stated capacity, or their own limit).

    Until 2026-12-10 year 2 was "twice year 1" and year 3 "three times", or a climb to
    capacity "by year 3": numbers nobody gave and nothing supports (step 7 of the spectrum
    plan). Nothing the founder said or the research found says how sales change after the
    first year, so no point between the two is picked. The row's own figure is the lower
    one; the upper is kept beside it as `up_to`, and only when it is the business's `own`
    limit: every customer counted in the market is a cap on the rows and no forecast of
    them (a review, 2026-12-10: "at most" 50,883 clinics). `a_year` is whether the units
    are sold in a year or are a count of customers held."""
    from ..quantity import _plural

    first = round(first)
    cap = math.floor(most) if most else None
    level = min(first, cap) if cap else first
    top = cap if own and cap and cap > level else None
    if cap and first > cap:
        # Year 1 is above the limit, so the later years are the limit and not year 1.
        held = f"Assumed: sales hold at {limit}, which {of} is above, since nothing says how they change after that."
    else:
        held = f"Assumed: sales hold at {of}, since nothing says how they change after the first year."
    if top:
        held += f" The most they could be is {top:,} {_plural(unit, top)}{' a year' if a_year else ''}: {limit}."

    def later(year: int) -> dict:
        return _row(year, level, unit, price, held,
                    {"units": top, "unit": unit, "revenue": round(top * price, 2), "limit": limit} if top else None)

    return [_row(1, first, unit, price, basis), later(2), later(3)]


def _rate_met(goal: dict, price: float | None) -> dict:
    """A rate of sales as a year at that rate (the share figures read it, share.py)."""
    return {"kind": "rate", "said": f"{goal['amount']:,.0f} {goal['noun']} a {goal['period']}",
            "units": goal["yearly"], "unit": _singular(goal["noun"]), "price": price, "a_year": True}


def _from_rate(goal: dict, context: dict, money: str) -> dict | None:
    """A target such as 200 drinks a day, climbing to stated capacity when there is one."""
    capacity = stated_capacity(context, goal["noun"])
    said = f"{goal['amount']:,.0f} {goal['noun']} a {goal['period']}"
    item = item_price(context)
    met = _rate_met(goal, item[0] if item else None)
    if capacity and goal["yearly"] > capacity["yearly"]:
        limit = f"{capacity['amount']:,.0f} {capacity['noun']} a {capacity['period']}"
        return {"years": [], "goal": met,
                "reason": f"The target of {said} is more than the stated capacity of "
                          f"{limit}, so no revenue was worked out from it."}
    if item is None:
        return None
    price, unit, cur = item[0], _singular(goal["noun"]), item[2]
    basis = (f"{said} for a full year at {cur}{price:g}."
             + (f" The founder's own target is {money}." if money else ""))
    first = goal["yearly"]
    if capacity is None:
        return {"years": _held(first, unit, price, basis, None), "reason": None, "goal": met}
    limit = (f"the stated capacity of {capacity['amount']:,.0f} {capacity['noun']} a {capacity['period']}")
    return {"years": _held(first, unit, price, basis, capacity["yearly"], limit, own=True), "reason": None, "goal": met}


def _from_customers(goal: dict, context: dict, market: dict | None) -> dict | None:
    """A target such as 100 paying clinics, at the founder's yearly price."""
    from ..quantity import _plural

    # The typed unit is kept in the singular: "600 subscriber" (a paid run, 2026-12-09).
    met = {"kind": "count", "said": f"{goal['amount']:,.0f} {_plural(_singular(goal['noun']), goal['amount'])}",
           "units": goal["amount"],
           "unit": _singular(goal["noun"]), "price": None, "a_year": False}
    if market and goal["amount"] > market["value"]:
        return {"years": [], "goal": met, "reason": (
            f"The target of {goal['amount']:,.0f} {goal['noun']} is more than the "
            f"{market['value']:,.0f} {market['unit']} counted ({market['geography']}), so no "
            "revenue was worked out from it.")}
    # In the founder's own currency: asked in dollars, a price in pounds billed by the
    # month had no year, and a UK subscription got no rows at all (found 2026-12-07).
    currency = sizing.venture_currency(context)
    annual, mix = sizing.founder_price(context, currency)[0], ""
    if tiered := _tier_price(context):
        # The founder's own mix of their tiers, whichever tier was read as the price:
        # "Starter $39, Pro $99, about 70% Starter" is $57 a month, not $39 (2026-12-07).
        annual, mix = tiered[0], f", {tiered[1]}"
    if annual is None:
        return None
    unit, per = _singular(goal["noun"]), sizing.priced_per(context, currency)
    from ..quantity import founder_numbers

    # "5 seats a clinic": a goal in clinics is priced at five seats each, not one (a review
    # of eight reports found one clinic priced as one seat, 2026-12-02).
    each = founder_numbers(context).units.factor(unit, per) if per and per != unit else None
    if each and each != 1:
        annual, mix = annual * each, f", at {each:g} {per}s a {unit}"
    floor = (f", at one {per} each, which is a floor" if per and per != unit and not mix and not each
             else "")
    basis = f"{goal['amount']:,.0f} {goal['noun']} paying for all twelve months{floor}{mix}."
    # A count reached by year end is where later years hold, not year 1's ramped average.
    of = (f"the {goal['amount']:,.0f} {goal['noun']} reached by the end of year 1"
          if goal.get("by_year_end") else "year 1")
    most, limit, own = (market["value"] if market else None), "the customers counted", False
    ceiling = founder_numbers(context).ceiling()
    if ceiling is not None and ceiling.amount and ceiling.of == unit and (most is None or ceiling.amount < most):
        # "maybe 200 inspectors before we need to hire": later years stop at the founder's
        # own limit instead of passing it unremarked (2026-12-02).
        most, limit, own = ceiling.amount, f"the founder's stated limit of {ceiling.amount:,.0f} {unit}s", True
    years = _held(goal["amount"], unit, annual, basis, most, limit, of=of, own=own, a_year=False)
    if goal.get("by_year_two"):
        # Reached at the end of year two: read as month 12, year one was twice what the
        # founder's own goal gives (found 2026-12-07).
        reached = f"{goal['amount']:,.0f} {goal['noun']}"
        ramp = f"A straight ramp from none to {reached} by the end of year 2{floor}{mix}. Assumed: no ramp was given."

        def year(number: int, units: float, said: str) -> dict:
            held = bool(most and units > most)
            return _row(number, most if held else units, unit, annual, said + (f" Held at {limit}." if held else ""))

        years = [year(1, goal["amount"] / 4, f"{ramp} About {goal['amount'] / 4:,.0f} pay on average through year 1."),
                 year(2, goal["amount"] * 3 / 4, f"{ramp} About {goal['amount'] * 3 / 4:,.0f} pay on average through year 2."),
                 year(3, goal["amount"], f"Assumed: sales hold at the {reached} reached by the end of year 2, all year.")]
    elif goal.get("by_year_end"):
        # The count is where year 1 ends, so a year at that count is a run rate, not year 1.
        average = goal["amount"] / 2
        years[0] = _row(1, average, unit, annual, (
            f"A straight ramp from none to {goal['amount']:,.0f} {goal['noun']} by month 12, so "
            f"about {average:,.0f} pay on average through year 1{floor}{mix}. Assumed: no ramp was given."))
    return {"years": years, "reason": None, "goal": {**met, "price": annual}}


def _from_money(target: float, cur: str, context: dict, market: dict | None,
                goal: dict | None = None) -> dict | None:
    """A target such as $120,000, or £10k a month, as the sales that reach it at the
    founder's price."""
    annual, item = sizing.founder_price(context, sizing.venture_currency(context))[0], item_price(context)
    if annual:
        price, unit = annual, "customer"
    elif item:
        price, unit, cur = item
    else:
        return None
    units = target / price
    capacity = None if annual else stated_capacity(context, unit)
    met = {"kind": "money", "units": units, "unit": unit, "price": price, "a_year": not annual,
           "said": (f"{goal['said']}, {cur}{target:,.0f} a year" if goal and goal["period"] != "year"
                    else f"{cur}{target:,.0f}")}
    if capacity and units > capacity["yearly"]:
        top = capacity["yearly"]
        return {"years": [], "goal": met, "reason": (
            f"The target of {cur}{target:,.0f} needs {units:,.0f} {unit}s a year at "
            f"{cur}{price:g}, more than the {top:,.0f} the stated capacity allows "
            f"({cur}{top * price:,.0f} a year at most), so no revenue was worked out from it.")}
    said = (f"{goal['said']}, {cur}{target:,.0f} a year" if goal and goal["period"] != "year"
            else f"{cur}{target:,.0f}")
    basis = f"The founder's target of {said} at {cur}{price:g} each."
    most = capacity["yearly"] if capacity else market["value"] if market and annual else None
    limit = "the stated capacity" if capacity else "the customers counted"
    return {"years": _held(units, unit, price, basis, most, limit, own=bool(capacity), a_year=not annual),
            "reason": None, "goal": met}


def _from_take_home(goal: dict, context: dict) -> dict:
    """A goal for what the founder keeps gives no yearly rows: the sales it needs are not
    a forecast, and shown as "Year 1" they read as one (2026-12-01). The figures carry what
    the goal takes (economics.sales_for_take_home)."""
    return {"years": [], "reason": (
        f"The founder's goal is to keep {goal['said']}, which is pay and not sales, so it "
        "is not shown as a year of revenue.")}


def goal_of(context: dict) -> dict | None:
    """The founder's money goal as read_target gives it: from a typed goal when the survey
    record has one, else read from the words."""
    from ..quantity import founder_numbers

    from ..quantity import not_known

    if not_known(context, "goal"):
        return None
    q = founder_numbers(context).goal()
    if q is not None and q.kind in ("goal_sales", "goal_pay") and q.amount is not None:
        period = q.period or "year"
        # "£6,000 a quarter" is 6,000 for every three months: the goal's own count of its periods.
        yearly = q.amount * _PER_YEAR[period] / q.every
        said = f"{q.sign}{q.amount:,.0f}" + (
            f" every {q.every:g} {period}s" if q.every != 1 else f" a {period}" if q.period else "")
        lineage.read("goal", yearly, q)
        return {"amount": q.amount, "sign": q.sign or "$", "period": period,
                "currency": q.currency, "yearly": yearly,
                "basis": "take_home" if q.kind == "goal_pay" else "revenue", "said": said}
    goal = read_target(answer_to(context, "success_target"))
    if goal:
        lineage.read("goal", goal["yearly"], pattern=_MONEY, text=goal["said"], field="success_target",
                     note=f"read as {goal['basis']} by read_target")
    return goal


def money_target_of(context: dict) -> float | None:
    """A year of the founder's sales goal in money, typed first; None otherwise."""
    from ..quantity import founder_numbers

    from ..quantity import not_known

    if not_known(context, "goal"):
        return None
    q = founder_numbers(context).goal()
    if q is not None:
        return q.amount * _PER_YEAR[q.period or "year"] / q.every if q.kind == "goal_sales" and q.amount else None
    return money_target(answer_to(context, "success_target"))


def _typed_customers(context: dict) -> dict | None:
    """A goal stated as a count of customers, typed: "60 paying clinics by the end of 2027"."""
    from ..quantity import founder_numbers

    from ..quantity import not_known

    q = None if not_known(context, "goal") else founder_numbers(context).goal()
    if q is None or q.kind != "goal_count" or q.amount is None:
        return None
    lineage.read("goal", q.amount, q)
    later = bool(q.by and _BY_YEAR_TWO.search(q.by))
    return {"amount": q.amount, "noun": q.of, "by_year_end": bool(q.by) and not later, "by_year_two": later}


def plan(context: dict) -> dict | None:
    """{"years", "reason"} from the founder's answers, and "goal" (what is sold in a year at
    the goal) where a goal was read; None when they could not be read."""
    from ..quantity import not_known

    if not_known(context, "goal"):
        return {"years": [], "reason": NO_TARGET}
    target = answer_to(context, "success_target")
    typed = _typed_customers(context)
    if not target and typed is None:
        return {"years": [], "reason": NO_TARGET}
    if typed is not None:
        return _from_customers(typed, context, _market(context))
    goal = goal_of(context)
    said = goal["said"] if goal else ""
    rate = _rate(target)
    if rate:
        lineage.read("goal", rate["yearly"], pattern=_RATE, field="success_target",
                     text=f"{rate['amount']:g} {rate['noun']} a {rate['period']}", note="a rate of sales, over a year")
        return _from_rate(rate, context, said)
    if goal and goal["basis"] == "take_home":
        return _from_take_home(goal, context)
    market = _market(context)
    customers = _customers(target)
    if customers:
        lineage.read("goal", customers["amount"], pattern=_COUNT, field="success_target",
                     text=f"{customers['amount']:g} {customers['noun']}", note="a count of customers")
        customers["by_year_end"] = bool(_BY_YEAR_END.search(target))
        return _from_customers(customers, context, market)
    return _from_money(goal["yearly"], goal["sign"], context, market, goal) if goal else None


def goal_met(context: dict) -> dict | None:
    """The founder's goal as a year at the goal: {"kind", "said", "units", "unit", "price",
    "a_year"}. The same reading as `plan`, which carries it; a rate of sales with no price
    to put against it gives no plan and is still a goal. None when no goal could be read,
    or when the goal is what the founder keeps (economics works out the sales for that)."""
    planned = plan(context)
    if planned and planned.get("goal"):
        return planned["goal"]
    from ..quantity import not_known

    if planned is None and not not_known(context, "goal") and _typed_customers(context) is None:
        rate = _rate(answer_to(context, "success_target"))
        if rate:
            return _rate_met(rate, None)
        goal = goal_of(context)
        if goal and goal["basis"] == "revenue":
            said = goal["said"] if goal["period"] == "year" else f"{goal['said']}, {goal['sign']}{goal['yearly']:,.0f} a year"
            return {"kind": "money", "said": said, "units": None, "unit": None, "price": None,
                    "a_year": True, "revenue": goal["yearly"]}
    return None


def explain(context: dict) -> dict[str, Any]:
    """The yearly rows of `plan`, each with the function that decided it and how the
    founder's goal, capacity and price under it were read (lineage.py); the reason when
    there are no rows. For a diagnosis only."""
    with lineage.tracing() as trace:
        planned = plan(context)
        years = [{k: v for k, v in row.items() if k != "uses"} for row in trace.tree((planned or {}).get("years") or [])]
        return {"years": years, "reason": (planned or {}).get("reason") if planned else
                "no yearly rows: the goal, or a price to put against it, could not be read",
                "read": [] if years else trace.readings}


def read_target(text: str) -> dict | None:
    """The founder's own money goal, read one way for every section: the amount, its sign,
    the period it is said for, a year of it, and whether it is sales ("revenue") or what
    the founder keeps ("take_home"). A figure someone else stated is not the founder's.
    None when the goal names no amount."""
    for part in _SENTENCE.split(text or ""):
        if _SOMEONE_ELSE.search(part):
            continue
        money = _MONEY.search(part)
        if not money:
            continue
        said_for = _MONEY_PERIOD.match(part, money.end())
        period = (said_for.group(1) or said_for.group(2)).lower() if said_for else "year"
        amount, sign = _amount(money), money.group(0)[0]
        per = {"daily": "day", "weekly": "week", "monthly": "month", "yearly": "year",
               "annually": "year", "annum": "year"}.get(period, period)
        said = f"{sign}{amount:,.0f}" + (f" a {per}" if said_for else "")
        return {"amount": amount, "sign": sign, "period": per, "yearly": amount * _PER_YEAR[period],
                "basis": "take_home" if _is_pay(part, money) else "revenue", "said": said}
    return None


def money_target(text: str) -> float | None:
    """A year of the founder's sales target given as money ("$150,000 in year one",
    "£10k a month"); None when the target is a rate of sales, pay the founder keeps, or
    names no amount."""
    goal = read_target(text)
    if goal is None or goal["basis"] != "revenue" or _rate(text):
        return None
    return goal["yearly"]
