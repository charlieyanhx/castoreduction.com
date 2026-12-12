"""Reading the founder's numbers once, in the survey, into typed quantities.

The calculator reads each answer by its wording, and a phrasing it does not know leaves
that business without the figure (quantity.py says why). Here the survey asks a model to
read every answer into quantity.SCHEMA, and code decides what is kept:

  * a value is accepted only when it quotes the founder's own words and its number is in
    the quote (quantity.accepted), so the model may read but never paraphrase or compute;
  * one reader, and one recogniser of an amount (said_amount.py): where the gate refuses a
    figure, two figures of the founder's stand for one thing, a figure cannot be put in
    the unit sold, or an answer holds a number and nothing was read from it, the founder
    is asked on the review page instead of any figure being chosen;
  * what was read is shown back, line by line, for the founder to confirm or correct, and
    a correction is kept as their own words, so the quote check still holds for it.

The model is Gemini and only Gemini: the chain the rest of the product uses falls through
to the paid backend when the operator allows it, and a survey step must never spend the
report's credit. No Gemini key, a throttle or a bad answer leaves the record without
quantities: no figure is worked out, and nothing is read from the words in its place.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import logging
import re
import threading
from typing import Any, Callable, Mapping

from . import quantity
from .quantity import (_key, ANSWER_PREFIX, CORRECTIONS_FIELD, PER_YEAR, UNITS_PREFIX, every_day_said, FounderNumbers, Quantity, accepted,
                       correction_fields, founder_numbers, readback, same_unit_sentence, says_not_known)

_log = logging.getLogger(__name__)

MAX_TOKENS = 6000
GEMINI_MODEL = "gemini-3.5-flash"
#: Two readings of one figure agree within this share.

SYSTEM = """You read a founder's survey answers and list every number they give, as typed records. You are a careful transcriber, not an analyst: you never work anything out, round, convert or guess.

Return one JSON object {"quantities": [...]} where each item is a figure or a conversion the founder stated. Fields (leave out any that do not apply):

- kind: one of price, unit_cost, fixed_cost, capacity, ceiling, goal_sales, goal_pay, goal_count, count, startup_cost, churn, retention, acquisition_cost, commission, sale_value. For a conversion between two units, give ratio: true instead of kind.
- amount: the number exactly as the founder gave it. "£9.5k" is 9500, "65 cents" is 0.65, "five" is 5. Leave it out when the founder names a cost but gives no figure ("rates, I don't know yet"): the cost is still listed, with its label, and nothing is invented.
- currency: the three-letter code of the currency (USD, GBP, EUR, CAD, INR, CHF and so on), from the symbol or words and from where the business is: a bare "$" is the dollar of the country the business is in. Required for any amount of money.
- per: what one amount is for, as one or two words: "visit", "guest night", "seat". For a price per use, this is the thing used, never a time word. For a share of the price (see share), leave it out.
- period: day, week, month or year, only when the figure is billed or counted by the calendar: "$39 per seat per month" has period month; "£30 a night per guest" does not (a night is the thing bought, so per is "guest night").
- of: for capacity, ceiling, goal_count and count: what is counted, as one or two words ("tray", "guest night", "client").
- unit and per, for a conversion (ratio: true): "4 desks a team" is amount 4, unit "desk", per "team"; "one tray is 24 pies" is amount 24, unit "pie", per "tray". When the founder uses two words for the same sale (priced "per visit", capacity in "houses a day"), give amount 1, unit "house", per "visit".
- share: a cost taken as a fraction of each sale, as a decimal: "the card reader takes 3%" is a unit_cost with share 0.03 and no amount.
- days_a_week and weeks_a_year: for a capacity given per day or per week, when the founder says which days ("5 days a week", "open Tuesday to Saturday" is 5, "50 weeks a year").
- days_open_a_year: for a capacity given per day, only when the founder says how many days of the year they are open ("open 120 days a year", "April to October, which is 214 days"). The number is theirs: never work it out from a season or from dates.
- months_a_year: for a fixed_cost said by the week or the month that the founder says is paid in only some months of the year ("only in summer", "during the season, Feb to May"), how many months a year it is paid, when they say or name them; leave it out when they do not limit it to part of the year.
- channel: a second price for the same thing ("$7 a pie wholesale to shops" has channel "wholesale"; a yearly option "$390 a seat if they pay for the year" is a second price with channel "annual" and period year).
- vat: for a GBP price only: "included" when the founder says the price is what the customer pays, all in, or includes VAT; "excluded" when it is plus VAT.
- by: for goal_count, when the goal is reached by a date ("by the end of 2027").
- label: a short name for a fixed_cost ("rent", "insurance", "two helpers").
- owner_pay: true on a fixed_cost that is the founder's own pay ("my wage £2,000", "I pay myself £1,500"); leave it out for anyone else's pay.
- said: the founder's exact words for this figure, copied character for character from their answer, long enough to hold the number and what it is for. Never reworded, never completed, never joined from two places.
- field: which answer it came from (the key in the input).

Kinds:
- price: what a customer pays for one thing. unit_cost: what one sale costs the founder. fixed_cost: a recurring cost not tied to a sale, with its period as given (a yearly cost stays yearly; a cost per week stays weekly). capacity: the most that can be served as a rate with a period. ceiling: the most customers that can be handled, with no period ("maybe 200 accounts before we hire"). goal_sales: money coming in. goal_pay: money the founder keeps ("take home", "clear", "pay myself", "profit"). goal_count: a number of paying customers. count: any other number of things the founder states that a later figure depends on (people, rooms, days).
- A founder's own worked total is a figure ("6 a day, 5 days a week, so about 120 a month": list the rate with days_a_week 5, and also the 120 a month, each quoting its own words).
- A number of rooms, beds, chairs, vans or staff is a count of things, not a capacity: give it kind count. Capacity is how many of the thing sold can be served in a period ("about 400 guest nights a month"). "8 beds, open Friday to Sunday" is a count of 8 beds (with days_a_week 3), and the capacity is whatever total the founder gives.
- The founder's overall estimate of their monthly costs ("about £1,300 a month all told") is not a cost line: when they also list the items, list the items only; when it is the only cost figure they give, list it as one fixed_cost labelled "all costs".
- A number in a rule or a condition ("a certificate is needed for more than six beds", "the licence allows 20 at once") is a count, never a capacity or a ceiling. A ceiling is only what the founder says they themselves can handle.
- A figure someone else states ("my cousin clears about $8k") is not the founder's goal: leave it out. A rival's price, or what customers pay somewhere else today, is not the founder's price: leave it out. When the business is paid only a share of what someone else charges the customer (a commission or a cut it keeps), that charge is not its price: give the share as kind commission (share, and per: what it is a share of, "booking"), and what one such sale usually comes to as kind sale_value (amount and per), and give no price. A share that a platform, an agent or a card company takes of the business's own price is a unit_cost with share.
- A cost paid once (a deposit, a piece of kit bought outright, setting up, fitting out) is not a fixed_cost: it is a startup_cost, with a label and no period.
- churn: the share of the founder's own customers who leave each period, as a decimal in share, with the period said ("we lose about 5% a month" is share 0.05, period month). retention: the share who stay or renew each period, the same way ("95% renew each month" is retention 0.95). Give the one the founder said; never work one out from the other. Another business's rate is not the founder's: leave it out.
- acquisition_cost: what the founder pays to win one new customer, with no period ("it costs me £30 in ads to get a customer").
- The input may hold number_corrections: the founder's later corrections. List each figure a correction gives as its own item, quoting the correction as said, with field "number_corrections". A correction replaces the earlier reading of the same figure. A total the founder gives in a correction ("fixed costs are £1,740 a month in total") is one fixed_cost labelled "all costs".

List every figure, one item each, even when you are unsure of the kind; code checks each quote against the answers and drops what it cannot verify. Output only the JSON object."""


@dataclasses.dataclass(frozen=True)
class Reading:
    """What one pass read, what it refused and why, and the raw answer for the record."""
    quantities: tuple[dict, ...] = ()
    refused: tuple[str, ...] = ()
    read_from: str = ""           # a digest of the words the reading was made from
    available: bool = True        # False when no model could be reached
    read_by: str = ""             # the model that served the answer, when it says (`served_by`)

    def as_dict(self) -> dict[str, Any]:
        return {"quantities": list(self.quantities), "refused": list(self.refused),
                "read_from": self.read_from, "available": self.available,
                **({"read_by": self.read_by} if self.read_by else {})}


# --------------------------------------------------------------------------- the words
def founder_text(answers: Mapping[str, str], description: str, corrections: list[str] = ()) -> str:
    """Everything the quote check may match against: the founder's own words only."""
    parts = [description or "", *(str(v) for v in answers.values() if v), *corrections]
    return " ".join(p for p in parts if p)


def digest(answers: Mapping[str, str], description: str, corrections: list[str] = (),
           answered: Mapping[str, str] | None = None) -> str:
    body = json.dumps({"d": description or "", "a": dict(answers), "c": list(corrections),
                       "q": dict(answered or {})}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:24]


# --------------------------------------------------------------------------- the model
def gemini_model(system: str, user: str) -> dict | None:
    """One JSON answer from Gemini, or None: never another backend, never a paid one."""
    return ask_gemini(system, user)


#: How long a throttled reader waits before asking the same model again, each try, before
#: another model is asked. A minute in all: the free tier's limit is counted by the minute.
#: Another model reads some answers another way, so it is the last resort and not the first.
SAME_MODEL_WAITS = (5.0, 15.0, 40.0)

#: The model that served the last reader's answer on this thread. The name asked for is
#: not the model that answers: the provider serves a newer one under it, and a throttled
#: call falls through to another. Two of them read the same words two ways (measured
#: 2026-12-09), and no reading said which had made it.
_SERVED = threading.local()


def served_by() -> str:
    """The model behind the last answer `ask_gemini` gave on this thread, read once; ""
    when there was none or the reader was stood in for."""
    name = getattr(_SERVED, "model", "") or ""
    _SERVED.model = ""
    return name


def ask_gemini(system: str, user: str, reader: str = "quantity reader") -> dict | None:
    """The call itself, for any reader of the survey's answers (reach_reader.py has its own
    seam on it, so one reader can be stood in for without the other)."""
    from treadle.llm import _call_gemini, _parse_payload_ex, _served, backend_configured

    if not backend_configured("gemini"):
        return None
    _SERVED.model = ""
    try:
        text, _, _ = _call_gemini(system, user, MAX_TOKENS, GEMINI_MODEL, json_mode=True,
                                  same_model_waits=SAME_MODEL_WAITS)
    except Exception as exc:  # a throttle or an outage: the words are read as before
        _log.warning("%s: Gemini unavailable: %s", reader, type(exc).__name__)
        return None
    _SERVED.model = _served(GEMINI_MODEL)
    if _SERVED.model != GEMINI_MODEL:
        _log.info("%s: asked %s, served by %s", reader, GEMINI_MODEL, _SERVED.model)
    obj, error, _ = _parse_payload_ex(text or "")
    if not isinstance(obj, dict):
        _log.warning("%s: no JSON object (%s)", reader, (error or "")[:120])
        return None
    return obj


def read(answers: Mapping[str, str], description: str, corrections: list[str] = (),
         model: Callable[[str, str], dict | None] | None = None,
         answered: Mapping[str, str] | None = None,
         earlier: Mapping[str, Any] | None = None) -> Reading:
    """Read the founder's answers into accepted quantities. `model` takes (system, user)
    and returns the parsed JSON object or None; Gemini when not given. `answered` is what
    the founder typed when asked for a figure again, by figure (quantity.ASKED).

    `earlier` is the last reading of these same answers. An answer is read once: with it,
    what was read from the answers stands as it was, and only what the founder has typed
    since (a correction, an answer to a question) is taken from the new reading. The
    reader does not give the same answer twice, and a founder who settles one figure must
    not find another one changed."""
    answers = {k: str(v) for k, v in (answers or {}).items() if isinstance(v, (str, int, float)) and str(v).strip()}
    corrections = [c for c in corrections if isinstance(c, str) and c.strip()]
    later = correction_fields(corrections, answered)
    payload: dict[str, Any] = {"description": description or "", "answers": answers}
    if later:
        # The reader is given them all alike; which figure each answers is code's to know.
        payload[CORRECTIONS_FIELD] = corrections + [v for k, v in later.items() if k != CORRECTIONS_FIELD]
    user = ("Schema for each item: " + json.dumps(quantity.SCHEMA["properties"]["quantities"]["items"],
                                                 sort_keys=True)
            + "\n\nThe founder's answers, as data:\n" + json.dumps(payload, ensure_ascii=False, indent=1))
    served_by()                               # nothing left over from another reader's call
    raw = (model or gemini_model)(SYSTEM, user)
    read_by = served_by()
    # (kept on every reading below, the empty ones most of all: which model gave nothing)
    stamp = digest(answers, description, corrections, answered)
    if raw is None:
        return Reading(read_from=stamp, available=False, read_by=read_by)
    items = raw.get("quantities") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        return Reading(refused=("the answer held no quantities list",), read_from=stamp, read_by=read_by)
    # By field, so a quote is found inside one answer and code knows which: the answer a
    # figure came from, and whether it is a correction, are never the model's to say.
    kept, ratios, refused = accepted(items, {"description": description or "", **answers, **later})
    records = [q.as_dict() for q in kept] + [{"ratio": True, **r.as_dict()} for r in ratios]
    if later and isinstance(earlier, Mapping) and earlier.get("available", True) and earlier.get("quantities"):
        since = lambda q: _typed_since(str(q.get("field") or ""))       # noqa: E731
        records = [dict(q) for q in earlier["quantities"] if not since(q)] + [q for q in records if since(q)]
    return Reading(tuple(records), tuple(refused), stamp, read_by=read_by)


def _typed_since(field: str) -> bool:
    """Whether a field holds what the founder typed after the survey's own answers."""
    return field == CORRECTIONS_FIELD or field.startswith(ANSWER_PREFIX)


# --------------------------------------------------------------------------- the figures
def _context(answers: Mapping[str, str], description: str, quantities: list[dict] | None,
             reach: Mapping[str, Any] | None = None) -> dict:
    intake: dict[str, Any] = {"facts": dict(answers)}
    if quantities:
        intake["quantities"] = list(quantities)
    if reach:
        intake["reach"] = dict(reach)       # where the business is: its figures are in its currency
    return {"prep": {"venture": {"customer_inputs": {"description": description or "", "intake": intake}}}}


def _figures(ctx: dict) -> dict[str, Any]:
    """The five figures the calculator rests on, from one context, each or None."""
    from .analysis import economics, founder_costs, revenue_plan

    out: dict[str, Any] = {}
    priced = economics.price(ctx)
    out["price"] = (round(priced[0], 2), priced[1], priced[2]) if priced else None
    cost = economics.unit_cost(ctx, priced[1] if priced else None, priced[0] if priced else None) if priced else None
    out["unit_cost"] = round(cost, 2) if isinstance(cost, (int, float)) else None
    lines = founder_costs.fixed_lines(ctx)
    out["fixed_costs"] = round(sum(l["amount"] for l in lines), 2) if lines else None
    cap = revenue_plan.stated_capacity(ctx, priced[1]) if priced else None
    out["capacity"] = round(cap["yearly"]) if cap and cap.get("yearly") else None
    goal = revenue_plan.goal_of(ctx)
    out["goal"] = (round(goal["yearly"]), goal["basis"]) if goal else None
    if goal is None:
        # A goal said as a count of customers is a goal read: asked "we could not read a
        # figure for your goal" beside its own read-back line (live reading, 2026-12-06).
        count = revenue_plan._typed_customers(ctx)
        out["goal"] = ((round(count["yearly"]), count["noun"]) if count and count.get("rate") else
                       (round(count["amount"]), "customers") if count else None)
    return out


#: The figures behind lifetime value, asked about only when one could not be checked.
_LIFE_WHAT = {"churn": "share of customers lost each period", "acquisition_cost": "cost to win a customer"}
_WHAT = {"price": "price", "unit_cost": "cost of each sale", "fixed_costs": "fixed costs a month",
         "capacity": "capacity", "goal": "goal", "startup_costs": "costs paid once before opening"}
#: The kinds of quantity each figure rests on, for the "already corrected" rule.
_KINDS = {"price": ("price",), "unit_cost": ("unit_cost",), "fixed_costs": ("fixed_cost",),
          "capacity": ("capacity",), "goal": ("goal_sales", "goal_pay", "goal_count"),
          "startup_costs": ("startup_cost",), "churn": ("churn", "retention"),
          "acquisition_cost": ("acquisition_cost",)}
#: The answers each figure is read from, for the "could not read" question.
_ANSWERS_FOR = {"price": ("business_model",), "unit_cost": ("unit_economics",),
                "fixed_costs": ("fixed_costs", "monthly_cost_estimate"),
                "capacity": ("service_capacity",), "goal": ("success_target",),
                "startup_costs": ("fixed_costs", "monthly_cost_estimate", "constraints")}
_HAS_NUMBER = re.compile(r"\d")


def _has_number(text: str) -> bool:
    """Whether an answer says a number at all, in digits or in words. With digits alone, a
    price written out ("from three hundred and fifty pounds for a flat") that no reader
    could use was left with no figure and no question (the rewording set, 2026-12-09)."""
    from .said_amount import spans

    # Any number but the bare word "one", as often a pronoun ("no one pays yet") as a
    # number: "one pound fifty a pint" is a price in words all the same.
    return bool(_HAS_NUMBER.search(text)) or any(text[a:b].strip().lower() != "one" for _, a, b in spans(text))
#: The read-back line each figure is shown under (quantity.readback).
_READ_AS = {"price": "Price", "unit_cost": "Cost of each sale", "fixed_costs": "Fixed costs",
            "capacity": "Capacity", "goal": "Goal", "startup_costs": "Costs paid once"}


def invited(answers: Mapping[str, str], numbers: FounderNumbers) -> list[dict[str, str]]:
    """What the review page asks for and does not wait on: a figure no answer gave, and the
    report can do without. Today only what is paid once before opening: never read means
    never said, so the founder is asked once, and "none" or "I don't know yet" is an answer
    (step 8, 2026-12-10). Left blank, the report shows no such figure."""
    key = "startup_costs"
    if numbers.of_kind("startup_cost") or str(answers.get(ANSWER_PREFIX + key) or "").strip():
        return []
    return [{"key": key, "what": _WHAT[key], "optional": True,
             "ask": ("What will you pay once, before opening: a deposit, equipment bought outright, fitting out? "
                     "List each with its amount, or type none. You can leave this blank.")}]


def _shown(key: str, value: Any, sign: str) -> str:
    if value is None:
        return "nothing"
    if key == "price":
        return f"{value[2]}{value[0]:,.2f} per {value[1]}".replace(".00 ", " ")
    if key == "goal":
        if value[1] == "customers":
            return f"{value[0]:,.0f} paying customers"
        return f"{sign}{value[0]:,.0f} a year " + ("kept as pay" if value[1] == "take_home" else "in sales")
    if key == "capacity":
        return f"{value:,.0f} a year"
    return f"{sign}{value:,.2f}".replace(".00", "")





def _a_day_and_no_days(numbers: FounderNumbers, answers: Mapping[str, str]) -> str | None:
    """The capacity in use, as the founder said it, where it is a rate by the day and
    nothing says on which days: no days a week, no days open in the year, and no word that
    it is every day. Weeks alone do not say the days ("46 weeks a year" was 7 days in each)."""
    price = numbers.price()
    cap = numbers.capacity(price.per if price is not None else None)
    if not cap or cap.get("period") != "day" or cap.get("days_a_week") or cap.get("days_open_a_year"):
        return None
    line = next((q for q in numbers.of_kind("capacity") if q.said == cap.get("said")), None)
    if line is None:
        return None
    # As typed: the plain form writes "every day" as the rate "a day".
    # Outside the rate's own words: "16 cuts every day" is the rate said another way.
    said = " ".join(str(answers.get(f) or "") for f in dict.fromkeys((*_ANSWERS_FOR["capacity"], line.field or "")))
    return None if every_day_said(said) else f"\"{str(cap['said'])[:90]}\""


def _is_later(q: Quantity) -> bool:
    """Whether the founder typed this on the review page, after the survey's own answers."""
    return _typed_since(q.field or "")


def _settled(numbers: FounderNumbers, open_before: list[str] | None) -> set[str]:
    """The figures the founder has settled, so asking again would loop. Their answer to
    being asked for a figure settles it. So does an unasked correction of a price, a
    capacity or a goal: it is the figure itself. An unasked correction to the fixed costs,
    or to the cost of a sale, settles their sum only when it was not asked about before any
    correction (`open_before`, the figures asked about then), so the only difference now is
    the correction; `questions` still asks when a correction moved a sum a long way. A sum
    in question stays asked: one corrected rent hid fixed costs whose reading was in doubt
    (review, 2026-12-06)."""
    out = set()
    for key, kinds in _KINDS.items():
        if numbers.answered(*kinds):
            out.add(key)
        elif numbers.corrected(*kinds) and (key not in _SUMS or (open_before is not None and key not in open_before)):
            out.add(key)
    return out


#: The figures that are sums of lines, and how far an unasked correction may move one
#: before the founder is asked to confirm it. Whether "actually it's £1,740 a month
#: overall" is the whole figure or one more line is read from its words, and read wrongly
#: it trebles or wipes a total; a move this large is put to the founder either way
#: (fifth review, 2026-12-06).
_SUMS = ("fixed_costs", "unit_cost", "startup_costs")
_FAR = 0.25


#: The reader's kinds as the founder would say them, for showing back what their words were read as.
_SAID_AS = {"price": "a price", "unit_cost": "a cost of each sale", "fixed_cost": "a fixed cost",
            "capacity": "what you can serve", "ceiling": "the most you can serve", "goal_sales": "a sales goal",
            "goal_pay": "pay you keep", "goal_count": "a number of customers", "startup_cost": "a cost paid once",
            "churn": "customers lost", "retention": "customers kept", "acquisition_cost": "a cost to win a customer",
            "commission": "a share you keep", "sale_value": "what one sale comes to"}


def _read_as(quote: str, why: str, what: str, instruct: bool = True) -> str:
    """The question about a figure of another kind in the answer to one question, saying what
    the words were read as, so the founder sees why it is asked again (a review, 2026-12-12).
    `what` is said as it follows "not" ("your price", "what you keep from one sale"); with
    `instruct` off, only what was read, for a question that gives its own instruction."""
    kind = why.split(":", 1)[1] if ":" in why else ""
    said = f"We read \"{quote[:90]}\" as {_SAID_AS.get(kind, 'another figure')}, not {what}."
    return said + (f" Type {what} again in figures, or type \"I don't know yet\"." if instruct else "")


def _ask_untied(what: str, mine: str, theirs: str) -> str:
    mine, theirs = mine.replace("-", " "), theirs.replace("-", " ")
    return (f"Your {what} is given per {mine}, and your price is per {theirs}. Nothing says how the two "
            f"relate, so no figure is worked out from it. Type your {what} per {theirs}, in your own words.")



#: The kinds of cost a refused line may be, whatever the reader called it.
_COST_KINDS = frozenset({"unit_cost", "fixed_cost", "startup_cost"})


def _reason_parts(reason: Any) -> tuple[str, str]:
    """A refusal's head ("fixed_cost may be for each of several") and the founder's words it
    quotes. The quote is the reason's last part, written as a Python string: found from the
    end, so a reason that holds ": " itself does not garble it (a review, 2026-12-10)."""
    import ast

    reason = str(reason)
    cut = max(reason.rfind(": '"), reason.rfind(': "'))
    head, tail = (reason[:cut], reason[cut + 2:]) if cut >= 0 else reason.partition(": ")[::2]
    try:
        quote = str(ast.literal_eval(tail))
    except (ValueError, SyntaxError):
        quote = tail.strip("'\"")
    return head, quote


def _uncovered(key: str, numbers: FounderNumbers, answers: Mapping[str, str], refused: Any) -> str:
    """A number in an answer a sum is read from that no reading quotes, and that is not the
    founder's own total of the lines read: the words around it, or empty. A line the reader
    left out ("insurance £30" dropped from three costs), or the count of "two van leases at
    £420 each" quoted without its "two", left the sum short in silence once nothing read the
    words a second time (the review of one reader, 2026-12-11). Asked, never filled in."""
    from .quantity import _find, _norm
    from .said_amount import spans

    quotes = ([q.said for q in numbers.quantities if not _is_later(q)] + [r.said for r in numbers.ratios]
              + [_reason_parts(r)[1] for r in refused or ()])
    read = [q for q in numbers.of_kind(*_KINDS[key]) if q.amount is not None and not _is_later(q)]
    if not read:
        return ""                 # nothing read at all: asked as "could not read a figure"
    if key == "capacity" and any(q.total for q in read):
        # The founder's own worked total of their capacity ("8 beds, open Friday to Sunday,
        # so about 400 guest nights a month"): the numbers before it are what it is made of.
        return ""
    totals = {round(sum(q.month() for q in read), 2), round(sum(float(q.amount) for q in read), 2)}
    # A number read into a record's own days, weeks or days open is read ("16 cuts a day,
    # five days a week").
    parts = {float(v) for q in read for v in (q.days_a_week, q.weeks_a_year, q.days_open_a_year) if v}

    for field in _ANSWERS_FOR[key]:
        text = _norm(str(answers.get(field) or ""))
        covered = [(at, at + len(said)) for q in quotes
                   if (said := _norm(str(q or ""))) and (at := _find(said, text)) is not None]
        for value, a, b in spans(text):
            word = text[a:b].strip()
            if (any(x <= a and b <= y for x, y in covered) or word == "one" or value in parts
                    or (value == int(value) and 1900 <= value <= 2100 and word.isdigit())
                    or any(abs(value - t) <= 0.05 * t for t in totals if t)):
                continue
            return f"\"{text[max(0, a - 40):b + 40].strip()}\""
    return ""


def _total_apart(key: str, numbers: FounderNumbers) -> str:
    """The founder's own total of a sum that the lines beside it in the same answer do not
    add up to: "about £3,200 a month: rent 1,800, staff 900"; "so call it £3 all in" after
    £2.50 and 30p. Both cannot stand and code cannot say which: the quotes, or empty. A
    total is an amount the founder's words say is one. In the answer that asks what a
    month costs in all, two or more amounts of which none is the others' sum are a total
    and its items that disagree, or items alone, and code cannot say which. Whether an
    amount names anything is not used: a quote of the amount alone ("£620 a month") names
    nothing either, and the reader's label is kept only where the founder's words hold it."""
    from .quantity import _sums

    if key not in ("fixed_costs", "unit_cost"):
        return ""
    lines = [q for q in numbers.of_kind(*_KINDS[key])
             if q.amount and q.share is None and not _is_later(q) and q.field != "scalability"
             and not q.field.startswith(ANSWER_PREFIX)]
    for q in lines:
        beside = [o for o in lines if o is not q and o.field == q.field and not o.total]
        if q.total and beside and not _sums(q, lines):
            return ", ".join(f'"{o.said[:60]}"' for o in [q, *beside][:3])
    whole = [q for q in lines if q.field == "monthly_cost_estimate"]
    if key == "fixed_costs" and len(whole) >= 2 and not any(_sums(q, whole) for q in whole):
        return ", ".join(f'"{o.said[:60]}"' for o in whole[:3])
    if key == "fixed_costs":
        from .analysis import founder_costs

        # The founder's own figure for a month, in the answer that asks for it, against the
        # items the other answer lists: "about £11,500 a month" beside items that come to
        # £11,800 ("£900 (3 x £300)" read twice). The older reader's total chose between two
        # readings; with one, the founder says which (the review of one reader, 2026-12-11).
        both = founder_costs.stated_total(numbers)
        if both and abs(both[0] - both[1]) > 0.05 * max(both[:2]):
            return f'"{both[2][:60]}" against the items, which come to {both[1]:,.0f} a month'
        # A cost of each sale said again as a fixed cost: "flour and butter $2,000 a month"
        # beside "$2 in flour and butter" a loaf is counted twice. The same things named in
        # both, by the founder's own words, is the structure; which it is, is theirs to say.
        from . import money
        from .quantity import _content, _key
        from .said_amount import MONEY_WORDS, SCALE_WORDS

        def things(q: Quantity) -> set[str]:
            # What a cost names, never the money it is said in ("pounds", "GBP").
            return {w for w in _content(q.label or q.said) if not money.known(w.upper())} - {
                _key(w) for w in MONEY_WORDS | SCALE_WORDS}

        per_sale = [q for q in numbers.of_kind("unit_cost") if q.amount and q.share is None and not _is_later(q)]
        for q in lines:
            named = things(q)
            twice = next((u for u in per_sale if named & things(u)), None)
            if twice is not None:
                return f'"{q.said[:60]}" and "{twice.said[:60]}", which may be the same costs counted twice'
    if key == "unit_cost":
        own = numbers.own_unit_total()
        used = numbers.unit_cost()
        if own is not None and used is not None and abs(own - used) > 0.005 * max(own, used, 1.0):
            # "About £8 a pot all in" beside a marketplace's 15% read from another answer:
            # the founder's own total for a sale, and the costs read, are two figures.
            return f"your own total of {own:,.2f} for one sale against {used:,.2f} from the costs read"
    return ""


def _doubted(refused: Any, numbers: FounderNumbers | None = None,
             answers: Mapping[str, str] | None = None) -> dict[str, tuple[str, bool, str]]:
    """Each figure the reader gave and the gate refused: the words it was read from, and
    whether it was refused as given for each of several with no count of them. The gate's
    reasons begin with the kind refused ("goal_sales 50000 not in its quote: '...'"); a
    reason that names no kind of figure (a count, a ratio) doubts none."""
    kinds = {kind: key for key, group in _KINDS.items() for kind in group}
    out: dict[str, tuple[str, bool, str]] = {}
    also: dict[str, tuple[str, bool, str]] = {}
    from .quantity import DAYS_PREFIX

    day_words = " ".join(" ".join(str(v).casefold().split()) for k, v in (answers or {}).items()
                         if str(k).startswith(ANSWER_PREFIX + DAYS_PREFIX))
    for reason in refused or ():
        head, quote = _reason_parts(reason)
        if day_words and quote.strip() and " ".join(quote.casefold().split()) in day_words:
            continue              # the question about that line's days is open already
        kind = head.split(" ", 1)[0]
        key = kinds.get(kind)
        wrong = re.search(r" in the answer about the ([a-z ]+), which gives that figure only", head)
        if wrong:
            # A figure of another kind in the answer to one question: that question stays open,
            # and no other is asked (a paid report, 2026-12-12).
            asked = wrong.group(1).replace(" ", "_")
            if asked in _KINDS and asked not in out:
                out[asked] = (quote, False, f"kind:{kind}")
            continue
        why = ("months" if "some months" in head else "weeks" if "weeks said in words" in head
               else "season" if "no number of months" in head else "")
        if kind in _COST_KINDS and quote.strip() and answers:
            # A cost refused in the answer about another sum leaves that sum short, whatever
            # kind the reader gave it: "One zirconia disc is $90", read as a cost paid once
            # and refused, left the cost of a crown at its glaze alone (the unseen sets). Not
            # a sum read from the same answer as its own: that one is asked already.
            words = " ".join(quote.casefold().split())
            own = set(_ANSWERS_FOR.get(key or "", ()))
            for other in _SUMS:
                if other != key and not own & set(_ANSWERS_FOR[other]) and any(
                        words in " ".join(str(answers.get(f) or "").casefold().split()) for f in _ANSWERS_FOR[other]):
                    also.setdefault(other, (quote, False, why))
        if not key or key in out:
            continue
        if key not in _SUMS and numbers is not None and quote.strip() and any(
                " ".join(str(q.said)[:80].split()) == " ".join(quote.split()) for q in numbers.of_kind(*_KINDS[key])):
            # A second, mistaken record of words a figure was already read from is the
            # reader's slip, and asks nothing. A sum is short by any line refused; and a
            # refusal of other words (a range beside the price read) is still the founder's.
            continue
        out[key] = (quote, " given for each " in head, why)
    # A sum's own refusal says more than another's line found in its answer.
    return {**also, **out}


def _rival_figures(key: str, numbers: FounderNumbers) -> str:
    """Two or more figures of the survey's own answers for one thing, with different
    amounts and nothing to say which is meant, as the founder said them ("9,500 a box",
    "8,000"); empty when there are none. One thing is one unit, one period and, for a
    price, one currency and no channel ("wholesale" is another price, not a rival). A
    price the founder calls the usual or the average one, a figure given for each of
    several and multiplied out, and anything typed on the review page settle it."""
    if key == "price":
        if any(q.usual for q in numbers.prices()):
            return ""
        # From any of the survey's own answers: a price in the description ("I used to sell
        # at £9 a loaf") beside the one in the answer about pricing is two prices, and the
        # reader's order of listing them decides nothing (the review of one reader, 2026-12-11).
        lines = [q for q in numbers.prices() if not q.channel and not _is_later(q)]
        group = lambda q: (_key(q.per), q.currency, q.period, q.vat)           # noqa: E731
    elif key == "goal":
        # Two goals of money that come to different years, or two counts of customers: one
        # may be someone else's ("my cousin clears £80k a year") or an old one. Which is the
        # founder's goal is theirs to say.
        # Of one kind: a goal of sales beside one of pay is two goals, not two readings of one
        # ("TOP 300,000 in sales and to keep TOP 80,000").
        lines = [q for q in numbers.of_kind(*_KINDS[key]) if q.amount is not None and not _is_later(q)]
        group = lambda q: (q.kind, bool(q.period) if q.kind == "goal_count" else True)   # noqa: E731
        years = lambda q: q.amount * (PER_YEAR[q.period] / q.every if q.period else 1)  # noqa: E731
        if any(q.field.startswith(ANSWER_PREFIX) or q.field == CORRECTIONS_FIELD for q in numbers.of_kind(*_KINDS[key])):
            return ""
        groups: dict[str, list] = {}
        for q in lines:
            groups.setdefault(group(q), []).append(q)
        for same in groups.values():
            for x in same:
                for y in same:
                    if x is y:
                        continue
                    a, b = years(x), years(y)
                    # Over one period, two amounts are two goals ("my cousin clears 80,000 a year",
                    # "I'd be happy with 70,000 a year"); over two, about the same year is one
                    # goal said two ways (two reviews, 2026-12-11).
                    apart = (a != b if (x.period, x.every) == (y.period, y.every)
                             else min(a, b) < (1 - _FAR) * max(a, b))
                    if apart:
                        return ", ".join(f'"{q.said[:60]}"' for q in same[:3])
        return ""
    else:
        lines = [q for q in numbers.of_kind("capacity") if q.amount is not None and q.period
                 and q.field == "service_capacity"]
        group = lambda q: (_key(q.of), q.period)                               # noqa: E731
    if any(q.field.startswith(ANSWER_PREFIX) or q.field == CORRECTIONS_FIELD for q in numbers.of_kind(*_KINDS[key])):
        return ""
    groups: dict[tuple, list] = {}
    for q in lines:
        groups.setdefault(group(q), []).append(q)
    for same in groups.values():
        if len({round(float(q.amount) * q.times, 6) for q in same}) > 1:
            return ", ".join(f'"{q.said[:60]}"' for q in same[:3])
    if key == "capacity":
        # A rate by the day and one by the week agree when they come to about the same
        # year ("10 a day, 5 days a week, so 50 a week"). Rates that do not are two parts
        # or two capacities: "12 crowns a day" and "6 on Saturday", read as 6 a week, kept
        # the week's 312 a year (the unseen sets). A month or a year is the founder's own
        # count of the days they work and stands, as `capacity` keeps it ("3 weddings a
        # month in season, about 20 a year"). A rate by the day with no days said has no
        # year to compare, and is asked about its days.
        by_unit: dict[str, list] = {}
        for q in lines:
            if q.period == "week" or (q.period == "day" and (q.days_a_week or q.days_open_a_year)):
                by_unit.setdefault(_key(q.of), []).append(q)
        for same in by_unit.values():
            years = [(q.yearly() or 0.0) * q.times for q in same]
            if years and min(years) < (1 - _FAR) * max(years):
                return ", ".join(f'"{q.said[:60]}"' for q in same[:3])
        # A rate by the day with no days beside a rate of another period for the same thing:
        # no year to compare it by, and two figures for one capacity all the same ("12 crowns a
        # day" and "6 on Saturday"); the week was kept in silence once code no
        # longer filled in days from the words (2026-12-11).
        for q in lines:
            if q.period == "day" and not (q.days_a_week or q.days_open_a_year):
                other = [o for o in lines if o is not q and o.period == "week" and _key(o.of) == _key(q.of)]
                if other:
                    return ", ".join(f'"{x.said[:60]}"' for x in [q, *other][:3])
    return ""


def questions(answers: Mapping[str, str], description: str, numbers: FounderNumbers,
              open_before: list[str] | None = None, refused: Any = (),
              own_currency: str | None = None) -> list[dict[str, str]]:
    """What the founder is asked on the review page, from the one reading of their words:
    a figure the gate refused, two figures for one thing, a figure that cannot be put in
    the unit sold, a rate by the day with no days, and an answer with a number in it that
    no figure was read from. Each is {"key", "what", "ask"}. A figure read and checked is
    shown back for the founder to confirm (`readback`), and not asked about."""
    ratios = [{"ratio": True, **r.as_dict()} for r in numbers.ratios]
    typed = [q.as_dict() for q in numbers.quantities] + ratios
    both = _figures(_context(answers, description, typed))
    # The figures as the survey's own answers gave them, before anything typed on the
    # review page: what a correction is measured against.
    first = _figures(_context(answers, description, [q.as_dict() for q in numbers.quantities
                                                     if not _is_later(q)] + ratios))
    sign = next((q.sign for q in numbers.quantities if q.sign), "")
    # "I don't know yet" is an answer: nothing more is asked, and nothing is worked out
    # from that figure (quantity.not_known).
    settled = _settled(numbers, open_before) | {key for key in _WHAT if says_not_known(answers.get(ANSWER_PREFIX + key))}
    out: list[dict[str, str]] = []
    doubted = _doubted(refused, numbers, answers)
    for key, what in _WHAT.items():
        a, b = first.get(key), both.get(key)
        if ((key in settled or numbers.corrected(*_KINDS[key])) and key in _SUMS and not numbers.answered(*_KINDS[key])
                and isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(b - a) > _FAR * abs(a)):
            out.append({"key": key, "what": what,
                        "ask": (f"Your corrections change your {what} from {_shown(key, a, sign)} to "
                                f"{_shown(key, b, sign)}. If that is right, type the new figure here in your "
                                "own words; if it is not, type the right one.")})
            continue
        if key in settled:
            # Not after the founder's own answer to being asked: an answer in their language
            # that code cannot read the days of would be asked again and again.
            daily = (_a_day_and_no_days(numbers, answers)
                     if key == "capacity" and not numbers.answered(*_KINDS[key]) else None)
            if daily and not says_not_known(answers.get(ANSWER_PREFIX + key)):
                # A settled capacity still has its days asked when they are not said: "actually
                # 10 a day" settles the rate and says nothing of the days (a review, 2026-12-11).
                out.append({"key": key, "what": what, "days": True,
                            "ask": (f"We could not tell on how many days of the year you can do {daily}. Left as "
                                    "it is, that is every day of the year. Type it again with the days a week and "
                                    "the weeks a year you are open, in figures.")})
            continue
        if key in doubted:
            # The reader gave a figure and the gate could not find it in the founder's
            # words ("fifty grand", "18 mil", "a tenner"). Until 2026-12-10 the figure was
            # dropped and nothing was asked, so the older reading stood in its place
            # in silence: a goal of fifty thousand became fifty customers. A figure nobody
            # could check is the founder's to say.
            # A sum is short by any line refused; a single figure that was read and
            # accepted needs no second one ("£50 a session", and a second, mistaken record
            # of the same words, asked the founder about a price already read).
            quote, for_each, why = doubted[key]
            out.append({"key": key, "what": what, "doubted": True,
                        "ask": (_read_as(quote, why, f"your {what}") if why.startswith("kind:") else
                                f"Your capacity is given for each of several (\"{quote[:90]}\"), and we could not "
                                "tell how many there are. Type what the whole business can do, with the days a week "
                                "and the weeks a year, in figures." if for_each and key == "capacity" else
                                f"One of your costs is given for each of several (\"{quote[:90]}\"), and we "
                                "could not tell how many there are. Type what your fixed costs come to "
                                "in a month in all, in figures." if for_each else
                                f"One of your costs is paid in some months of the year only (\"{quote[:90]}\"). "
                                "Type each cost with the months a year you pay it, in figures." if why == "months" else
                                f"We could not tell how many weeks a year \"{quote[:90]}\" is for. Type it again "
                                "with the days a week and the weeks a year you are open, in figures." if why == "weeks" else
                                f"Your {what} is said for a season (\"{quote[:90]}\"), and we cannot tell how many months "
                                "that is. Type it for a whole year, in figures (for example \"60,000 a year\"), or type "
                                "\"I don't know yet\"." if why == "season" and key == "goal" else
                                f"One of your costs is said for a season (\"{quote[:90]}\"), and we cannot tell how many "
                                "months that is. Type what your fixed costs come to in a month in all, in figures."
                                if why == "season" and key == "fixed_costs" else
                                f"We could not check a figure for your {what} against your words: "
                                f"\"{quote[:90]}\". Type it in figures, with what it is per and how often.")})
            continue
        if apart := _total_apart(key, numbers):
            # The founder's total and the lines beside it disagree: the old second reading
            # read the total, this one the lines, and nothing said which (the review of one
            # reader, 2026-12-11).
            out.append({"key": key, "what": what, "rival": True,
                        "ask": (f"We read figures for your {what} that do not agree: {apart}. "
                                "Type each item with its amount, or the total, in figures.")})
            continue
        # Not the price answer: the amounts in it no reading quotes are mostly other people's
        # prices, which the reader is right to leave out ("they sell it at £5.50", a rival's
        # $19.99, a deposit), and asking about them asked about nothing (2026-12-11).
        if (b is not None and key in ("fixed_costs", "unit_cost", "capacity")
                and (missed := _uncovered(key, numbers, answers, refused))):
            # Only beside a figure in use: with none, the question below says why (a unit
            # nothing ties to the price's, or nothing read), and is the one to answer.
            out.append({"key": key, "what": what, "uncovered": True,
                        "ask": (f"We could not read every figure in {missed} into your {what}. Type each item "
                                "with its amount and how often it is paid, in figures." if key in _SUMS else
                                f"We could not read every figure in {missed} into your {what}. Type your {what} "
                                "again in figures, with what it is per and how often.")})
            continue
        if key in ("price", "capacity", "goal") and (rival := _rival_figures(key, numbers)):
            # Two figures for the same thing and nothing in the founder's words says which
            # is meant: "last crop 9,500 a box, this crop 8,000"; "12 crowns a day, 6 on
            # Saturday". One was kept, the first or the largest, in silence (the unseen
            # sets, 2026-12-10). Which is the founder's to say.
            out.append({"key": key, "what": what, "rival": True,
                        "ask": (f"We read more than one {what} for the same thing: {rival}. Type the one to use, "
                                + ("the price a sale comes to now, in your own words." if key == "price" else
                                   "your own goal, in your own words, and whether it is sales or what you keep."
                                   if key == "goal" else
                                   "with the days a week and the weeks a year it is for, in figures."))})
            continue
        if key == "startup_costs":
            # A line read and refused is asked above, as any figure in doubt. One never read
            # is no figure in doubt: it is invited, and does not hold the report (`invited`).
            continue
        if key == "capacity" and (daily := _a_day_and_no_days(numbers, answers)):
            # A rate by the day with no days said was a year of 365 days, in silence: a
            # barber's "16 cuts a day" was 5,840 cuts. Which days a business opens is the
            # founder's to say (step 7, 2026-12-10); said as every day, it is every day.
            out.append({"key": key, "what": what, "days": True,
                        "ask": (f"We could not tell on how many days of the year you can do {daily}. Left as it "
                                "is, that is every day of the year. Type it again with the days a week and the "
                                "weeks a year you are open, in figures.")})
            continue
        untied = numbers.untied_cost() if key == "unit_cost" and b is None else None
        price = both.get("price")
        if untied:
            # The typed costs cannot be put in the unit sold, so the calculator works out no
            # cost of a sale (economics.unit_cost). Said as that.
            out.append({"key": key, "what": what, "ask": _ask_untied(what, *untied), "untied": untied})
        elif key == "unit_cost" and isinstance(b, (int, float)) and price and b >= price[0]:
            # A sale that costs what it sells for, or more, is a misreading far more often
            # than a business: a month of supplier costs read as one order's (2026-12-07).
            out.append({"key": key, "what": what,
                        "ask": (f"The costs we read for each sale add up to {_shown(key, b, sign)}, which is not less "
                                f"than your price of {_shown('price', price, sign).split(' per ')[0]}. Type what one "
                                "sale costs you, in your own words.")})
        elif key == "capacity" and b is None and numbers.ceiling() is not None and not numbers.of_kind("capacity"):
            # The answer was read, as the most the founder can serve before something has
            # to change: that is its figure, and it is shown back as one.
            continue
        elif b is None:
            # Nothing to use: no figure was read, or the one read is counted in a unit
            # nothing ties to the unit sold.
            said = next((answers[f] for f in _ANSWERS_FOR[key] if answers.get(f) and _has_number(str(answers[f]))), None)
            price = numbers.price()
            other = next((q.per or q.of for q in numbers.of_kind(*_KINDS[key])
                          if (q.amount is not None) and (q.per or q.of)), None)
            if said and other and price is not None and price.per and key in ("unit_cost", "capacity"):
                # Read, but in a unit nothing ties to the unit sold: said as that, since
                # "we could not read a figure" beside its own read-back line is not true.
                out.append({"key": key, "what": what, "ask": _ask_untied(what, other, price.per),
                            "untied": (other, price.per)})
            elif said:
                out.append({"key": key, "what": what,
                            "ask": (f"We could not read a figure for your {what} from \"{str(said)[:90]}\". "
                                    f"Type it in your own words, with what it is per and how often.")})
    # The figures behind lifetime value: asked only when the reader gave one the gate could not
    # check against the founder's words (no period of its own, a running cost read as the
    # cost of one customer). Nothing is asked of a founder who said nothing of either.
    if numbers.paid_by_commission():
        # A business paid a commission is asked about its price only as below: what it keeps
        # of one sale, never the whole sale (a review, 2026-12-11).
        out = [q for q in out if q["key"] != "price"]
    if (numbers.commission() is not None and numbers.price() is None and "price" not in settled
            and not says_not_known(answers.get(ANSWER_PREFIX + "price"))):
        # A business paid a commission with no one value of a sale to take it from: asked,
        # never the whole sale taken as its price (a pre-review, 2026-12-11). It stands in
        # place of "we could not read your price", which its share is not.
        c = numbers.commission()
        why = doubted.get("price", ("", False, ""))
        out.append({"key": "price", "what": "price", "commission": True,
                    "ask": ((_read_as(why[0], why[2], "what you keep from one sale", instruct=False) + " "
                             if why[2].startswith("kind:")
                             else "") + f"You keep {c.share * 100:g}% of each {(c.per or 'sale').replace('-', ' ')}. Type what you "
                            "keep from one, in figures, for example \"£80 a booking\".")})
    elif (numbers.price() is None and both.get("price") is None
          and "price" not in settled and not any(q["key"] == "price" for q in out)
          and not says_not_known(answers.get(ANSWER_PREFIX + "price")) and str(answers.get("business_model") or "").strip()):
        # No price in any answer ("it depends, I quote each one"): asked, not left out.
        out.append({"key": "price", "what": "price",
                    "ask": ("We could not find a price in your answers. Type what a customer usually pays you for "
                            "one sale, in figures, for example \"£1,200 a job\".")})
    out += _cost_days(numbers, answers) + _other_currency(numbers, answers, {q["key"] for q in out}, own_currency)
    for key, ask in (("churn", "We could not tell what share of your customers you lose, and over what period, "
                      "from \"{quote}\". Type it as a percentage with its period, for example \"5% a month\"."),
                     ("acquisition_cost", "We could not tell what it costs you to win one new customer from "
                      "\"{quote}\". Type that one figure, for example \"£30 a customer\".")):
        two = key == "churn" and len(numbers.churns()) > 1 and not numbers.answered("churn", "retention")
        if two and not says_not_known(answers.get(ANSWER_PREFIX + key)):
            out.append({"key": key, "what": _LIFE_WHAT[key],
                        "ask": ("You gave more than one share of customers you lose. Type the one share for a "
                                "usual period, for example \"5% a month\".")})
            continue
        if key in doubted and key not in settled and not says_not_known(answers.get(ANSWER_PREFIX + key)):
            out.append({"key": key, "what": _LIFE_WHAT[key], "doubted": True,
                        "ask": ask.format(quote=doubted[key][0][:90])})
    return _about_the_unit(out, answers)


def _cost_days(numbers: FounderNumbers, answers: Mapping[str, str]) -> list[dict[str, str]]:
    """One question for each fixed cost by the day with no days said ("Diesel is TOP 380
    for the day"), which counts every day of the year. Asked under that line's own key
    (quantity.day_key), so the answer is that line's and no other: asked under the fixed
    costs, an answer naming one cost replaced every other, and one that did not name it
    was added beside it (two reviews, 2026-12-11). The founder is asked for what it comes
    to in a year or a month, a figure the reader reads with its period; an answer no such
    figure is read from leaves the question open, and "I don't know yet" closes it with
    the cost as it was."""
    out = []
    for line, q, key in numbers.daily_lines():
        if (q.amount is None or q.period != "day" or q.days_a_week or q.days_open_a_year or q.weeks_a_year
                or line.period != "day" or every_day_said(str(answers.get(line.field) or ""))):
            continue
        typed = str(answers.get(ANSWER_PREFIX + key) or "").strip()
        if says_not_known(typed):
            continue
        said = str(line.said)[:90]
        out.append({"key": key, "what": "cost paid by the day", "days": True,
                    "ask": ((f"We could not read a figure for a year or a month in your answer about \"{said}\". "
                             if typed else
                             f"We could not tell on how many days of the year you pay \"{said}\". Left as it is, "
                             "that is every day of the year. ")
                            + "Type what it comes to in a year, or in a month, for all of them however many there "
                              "are, in figures, or type \"I don't know yet\".")})
    return out


def _other_currency(numbers: FounderNumbers, answers: Mapping[str, str], asked: set[str],
                    own: str | None = None) -> list[dict[str, str]]:
    """A figure in another currency than the business's: "540 USD for each student" beside
    costs and a goal in dinars. The calculator sets one against the other as if they were
    one money (set C, 2026-12-11). Which rate to convert at is the founder's to say, so the
    figure is asked for in the business's money: the one the survey's record holds, else
    the one the founder's costs and goal are in, else, with a price in one money and every
    other figure in another, the price is asked. Several prices in two currencies ("£40 a
    kit, about €46") are one price said twice, not this."""
    from . import money as currencies

    used = {"price": [numbers.price()], "goal": [numbers.goal()], "unit_cost": numbers.unit_costs(),
            "fixed_costs": [q for q, _ in numbers.fixed_cost_lines()]}
    used = {k: [q for q in v if q is not None and q.amount is not None and q.currency and not _is_later(q)]
            for k, v in used.items()}
    if own is None:
        others = [q.currency for k, v in used.items() if k != "price" for q in v]
        counts = {c: others.count(c) for c in set(others)}
        ranked = sorted(counts.items(), key=lambda kv: -kv[1])
        if not ranked or (len(ranked) > 1 and ranked[0][1] == ranked[1][1]):
            return []
        own = ranked[0][0]
    out = []
    for key in ("price", "unit_cost", "fixed_costs", "goal"):
        if key in asked or numbers.answered(*_KINDS[key]) or says_not_known(answers.get(ANSWER_PREFIX + key)):
            continue
        apart = next((q for q in used[key] if q.currency != own), None)
        if apart is None:
            continue
        into = currencies.named(own)
        out.append({"key": key, "what": _WHAT[key], "currency": True,
                    "ask": (f"Your {_WHAT[key]} is in {currencies.named(apart.currency)} (\"{str(apart.said)[:80]}\"), "
                            f"and the business's figures are in {into}. Type it in {into}, in figures.")})
    return out


def _about_the_unit(asked: list[dict], answers: Mapping[str, str]) -> list[dict]:
    """The questions with one about the unit in place of those it would settle. A cost
    "per dog" beside a price "per groom" was a question asking the founder to work the
    figure out again, and the capacity a second one, where all that is in doubt is
    whether a groom and a dog are the same sale: one question, and yes is one click.
    Asked once for each unit: when the founder has answered it some other way and the
    figures still cannot be tied, each figure is asked for as before."""
    out: list[dict] = []
    by_unit: dict[str, dict] = {}
    for q in asked:
        mine, sold = q.pop("untied", None) or (None, None)
        key = UNITS_PREFIX + re.sub(r"[^a-z]+", "_", str(mine or "").lower()).strip("_")
        if not mine or str(answers.get(ANSWER_PREFIX + key) or "").strip():
            out.append(q)
            continue
        if key in by_unit:
            by_unit[key]["covers"].append(q["key"])
            by_unit[key]["whats"].append(q["what"])
            continue
        by_unit[key] = {"key": key, "what": "units", "covers": [q["key"]], "whats": [q["what"]],
                        "units": (mine.replace("-", " "), sold.replace("-", " ")),
                        "yes": same_unit_sentence(sold, mine)}
        out.append(by_unit[key])
    for q in by_unit.values():
        whats, (mine, sold) = q.pop("whats"), q.pop("units")
        q["ask"] = (f"Your price is per {sold}, and your {' and your '.join(whats)} "
                    f"{'are' if len(whats) > 1 else 'is'} given per {mine}. Is one {sold} one {mine}? "
                    f"If not, say how many {mine}s go into one {sold}.")
    return out


# --------------------------------------------------------------------------- the payload
def payload(answers: Mapping[str, str], description: str, reading: Reading | Mapping[str, Any] | None,
            corrections: list[str] = (), open_before: list[str] | None = None,
            answered: Mapping[str, str] | None = None, reach: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """What the review page shows: the read-back lines, the questions, and the state.
    `open_before` is the figures asked about before any correction (see `_settled`).
    `reach` is the survey's record of the business, so a figure is read back in the
    currency the report will show it in."""
    raw = reading.as_dict() if isinstance(reading, Reading) else dict(reading or {})
    later = correction_fields(corrections, answered)
    facts = {**answers, **later}
    numbers = founder_numbers(_context(facts, description, raw.get("quantities") or [], reach))
    unknown = [{"what": _READ_AS[key], "read": "Not known yet, as you said. The report works nothing out from it.",
                "said": ""} for key in _WHAT if says_not_known(facts.get(ANSWER_PREFIX + key))]
    shown = readback(numbers)
    if says_not_known(facts.get(ANSWER_PREFIX + "churn")):
        shown = [l for l in shown if not l["what"].startswith("Customers lost each")]
    return {"available": bool(raw.get("available", True)),
            "lines": [l for l in shown if l["what"] not in {u["what"] for u in unknown}] + unknown,
            "questions": (questions(facts, description, numbers, open_before, raw.get("refused"),
                                    quantity.currency_of_the_business(_context(facts, description, [], reach)))
                          if raw.get("available", True) else []),
            "invited": invited(facts, numbers) if raw.get("available", True) else [],
            "refused": len(raw.get("refused") or []),
            "read": len(numbers.quantities) + len(numbers.ratios),
            "corrections": list(corrections) + [v for k, v in later.items() if k != CORRECTIONS_FIELD]}
