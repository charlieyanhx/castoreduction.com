"""The verdict, chosen in code from the founder's own figures and the grade of the evidence
of demand (step 10 of the spectrum plan, 2026-12-11).

Until this step a model picked the verdict from four labels with no rule tying it to the
evidence. Now code picks it, by the table in `decide`, and the model writes only the words
around a verdict it is given (compose.py). Everything here is worked out from a stored
report with no model and no network, so a stored report can be judged again for nothing.

Two things move the verdict, and nothing else:

  - the economics, as the founder states them (analysis/economics.py): whether break-even
    fits within what the founder says can be made. Every test is a boundary of logic (a
    share of capacity above one, fewer sales so far than one month at break-even), never a
    norm: no accepted figure exists for a time to break even or a level of use of capacity
    (the 2026-12-08 literature audit found none);
  - the evidence of demand so far, by its rung (evidence_reader.py). The one line drawn
    is between a commitment (money paid, money put down, a signature) and words (people
    saying they would buy, the founder's expectation): stated against revealed behaviour.

What else is graded (rivals' prices) adds a condition and never decides; rivals nearby and
the size of the market are shown beside the verdict and do not move it: since step 6 no
figure in code connects a market's size to this business's sales.
"""
from __future__ import annotations

import math
import re
from typing import Any, Mapping

from treadle import run_files

from . import evidence_reader
from .analysis import evidence

PROCEED, CONDITIONS, DO_NOT, NOT_ENOUGH = (
    "Proceed", "Proceed with conditions", "Do not proceed", "Not enough evidence to judge")
#: The verdict's scale, strongest first.
OUTCOMES = (PROCEED, CONDITIONS, DO_NOT, NOT_ENOUGH)
#: Stored with every verdict this rule chose; a verdict without it was a model's.
RULE_VERSION = "2026-12-11"

#: Economics states.
UNWORKED, BEYOND, WITHIN, CAPACITY_UNKNOWN = (
    "unworked", "beyond_capacity", "within_capacity", "capacity_unknown")

#: The figures break-even is worked out from, and what each is called where it is missing.
_NEEDED = (("price", "a price"), ("unit_cost", "the cost of one sale"),
           ("fixed_costs_month", "the fixed costs a month"))
_UNPAID = ", before any pay for the founder"
#: What economics.py says in the formula of a capacity it counted over every day of the
#: year because the days worked were not said (its _capacity_rows).
_DAYS_UNSAID = "since the days worked were not said"
#: Break-evens of the plan in another case than the one stated: each is set against
#: capacity for a condition. The stated plan is the founder's mix where one is given.
_STATED_MIX, _WITH_MEMBERS = "break_even_month_blended", "break_even_month_with_members"
#: The founder's own planned hire is part of the plan: beyond capacity, it is a condition.
_PLANNED = re.compile(r"^break_even_month_after_hire$")
#: "If every sale were wholesale" and "once VAT is charged" are cases the plan may never
#: meet (the second is worked out for every price that includes VAT, registered or not):
#: beyond capacity, they are said beside the verdict and do not move it.
_WHAT_IF = re.compile(r"^break_even_month_(?:after_vat|all_\w+)$")

#: What each rung of demand evidence is called on the page.
RUNG_WORDS = {"paid": "money paid", "preorder": "pre-orders or deposits",
              "letter": "a signed letter of intent", "intent": "people saying they would buy",
              "belief": "the founder's expectation"}
#: The longest quote of the founder printed beside the verdict.
_QUOTE_CHARS = 160


def _by_key(figures: Any) -> dict[str, dict]:
    return {f["key"]: f for f in figures or [] if isinstance(f, Mapping) and isinstance(f.get("key"), str)}


def _value(by_key: Mapping[str, dict], key: str) -> float | None:
    value = (by_key.get(key) or {}).get("value")
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return float(value)
    return None


def _unit(by_key: Mapping[str, dict], key: str = "break_even_month") -> str:
    return str((by_key.get(key) or {}).get("unit") or "sales")


def _plan(by_key: Mapping[str, dict]) -> tuple[str, float] | None:
    """The break-even of the plan as the founder states it: at their mix of sales where
    they give one, else at the one price."""
    for key in (_STATED_MIX, "break_even_month"):
        value = _value(by_key, key)
        if value is not None and value > 0:
            # Whole sales, as the calculator gives its own break-even: the sale that covers
            # the costs is the next whole one.
            return key, float(math.ceil(value - 1e-9))
    return None


def _capacity_month(by_key: Mapping[str, dict]) -> float | None:
    year = _value(by_key, "capacity_year")
    return year / 12 if year and year > 0 else None


def _critical(critical: Any) -> list[str]:
    items = [critical] if isinstance(critical, str) else critical if isinstance(critical, (list, tuple)) else []
    return [str(c).strip() for c in items if str(c).strip()]


def economics_state(figures: Any, critical: Any = (), failed: bool = False) -> dict:
    """Where the founder's own figures leave break-even: not worked out (and why), beyond
    capacity, within it, or no capacity to test it against."""
    by_key = _by_key(figures)
    critical = _critical(critical)
    plan, cap = _plan(by_key), _capacity_month(by_key)
    out = {"state": UNWORKED, "missing": [], "critical": critical, "no_margin": False,
           "break_even": plan[1] if plan else None, "break_even_key": plan[0] if plan else None,
           "share": None, "members_needed": False, "failed": failed,
           "uses": [k for k in ("price", "unit_cost", "unit_margin", "fixed_costs_month",
                                "break_even_month", _STATED_MIX, "capacity_year") if k in by_key]}
    if critical or failed:
        return out
    if plan is None:
        margin = _value(by_key, "unit_margin")
        out["no_margin"] = margin is not None and margin <= 0
        out["missing"] = [] if out["no_margin"] else [w for k, w in _NEEDED if _value(by_key, k) is None]
        return out
    if cap is None:
        return {**out, "state": CAPACITY_UNKNOWN}
    stored = _value(by_key, "break_even_share_of_capacity")
    share = stored if plan[0] == "break_even_month" and stored is not None else plan[1] / cap
    if share <= 1:
        return {**out, "state": WITHIN, "share": share}
    members = _value(by_key, _WITH_MEMBERS)
    covered = (_value(by_key, "membership_revenue_month") or 0) >= (_value(by_key, "fixed_costs_month") or math.inf)
    if covered or (members is not None and members / cap <= 1):
        # The calculator gives no break-even with members where the member target alone
        # covers the fixed costs: within capacity once that target is met.
        # Beyond capacity on sales alone, within it once the founder's member target is met.
        return {**out, "state": WITHIN, "share": share, "members_needed": True}
    return {**out, "state": BEYOND, "share": share}


def _pct(share: float) -> str:
    """A share as the numbers table prints it (one decimal place), so the verdict states no
    figure the report does not; never contradicting which side of one it is on."""
    shown = f"{share:.1%}"
    if share > 1 and float(shown.rstrip("%")) <= 100:
        return "more than 100%"
    if share < 1 and float(shown.rstrip("%")) >= 100:
        return "nearly 100%"
    return shown


def _count(value: float) -> str:
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.1f}"


def _amount(value: float, unit: str) -> str:
    """Break-even in words: a count of paying subscribers is a standing count, not a month's
    new ones."""
    return (f"{_count(value)} {unit} at any one time" if unit.startswith("paying ")
            else f"{_count(value)} {unit} a month")


def _condition(code: str, text: str, step: str) -> dict:
    return {"code": code, "text": text, "step": step}


def _economic_conditions(by_key: Mapping[str, dict], state: Mapping[str, Any]) -> list[dict]:
    out, cap = [], _capacity_month(by_key)
    be, unit = state.get("break_even"), _unit(by_key, state.get("break_even_key") or "break_even_month")
    start = _value(by_key, "starting_volume_month")
    if be and start is not None and start < be:
        start_unit = _unit(by_key, "starting_volume_month")
        start_unit = unit if start_unit in ("months", "month") else start_unit
        out.append(_condition(
            "start_below_break_even",
            f"The founder's own estimate of sales at first, {_count(start)} {start_unit} a month, is below "
            f"the break-even of {_count(be)}; sales must grow before the costs are covered.",
            "Plan what carries the costs until sales reach break-even."))
    capacity = by_key.get("capacity_year") or {}
    if _DAYS_UNSAID in str(capacity.get("formula") or "") and state.get("state") == WITHIN:
        out.append(_condition(
            "capacity_days_unsaid",
            "Capacity was counted as every day of the year, since the days worked were not said.",
            "State the days a week and the weeks a year the business works."))
    if state.get("members_needed"):
        out.append(_condition(
            "members_needed",
            "Break-even fits within capacity only once the founder's member target is met.",
            "Count paying members against the member target before committing."))
    if state.get("state") in (WITHIN, BEYOND):
        for text in beyond_capacity(by_key, _PLANNED):
            out.append(_condition("hire_beyond_capacity", text,
                                  "Plan the capacity the hire needs before making it."))
    if ("target_over_capacity" in by_key or any((_value(by_key, k) or 0) > 1 for k in (
            "target_share_of_capacity", "take_home_share_of_capacity"))):
        out.append(_condition("goal_beyond_capacity",
                              "The founder's goal needs more sales than the stated capacity allows.",
                              "Set the goal within capacity, or plan the capacity it needs."))
    if "target_below_fixed_costs" in by_key:
        out.append(_condition("goal_below_fixed_costs",
                              "The founder's revenue target is less than a year of fixed costs.",
                              "Set a revenue target that covers a year of fixed costs."))
    label = str((by_key.get(state.get("break_even_key") or "break_even_month") or {}).get("label") or "")
    if label.endswith(_UNPAID) and "target_take_home" not in by_key:
        out.append(_condition("founder_unpaid", "Break-even is worked out before any pay for the founder.",
                              "Work out break-even again with the founder's own pay in the fixed costs."))
    if state.get("state") == CAPACITY_UNKNOWN:
        out.append(_condition("capacity_unknown",
                              "No capacity was stated, so whether break-even can be reached was not tested.",
                              "State the most the business can sell or serve in a month."))
    return out


def beyond_capacity(by_key: Mapping[str, dict], which: re.Pattern) -> list[str]:
    """A sentence for each break-even of another case `which` names that needs more than the
    most the founder says can be made; break-even in whole sales, as the calculator gives
    its own."""
    cap, out = _capacity_month(by_key), []
    for key in sorted(k for k in by_key if which.match(k)) if cap else []:
        value = _value(by_key, key)
        if value is None or value / cap <= 1:
            continue
        label = str(by_key[key].get("label") or "")
        label = label[: -len(_UNPAID)] if label.endswith(_UNPAID) else label
        case = re.sub(r"^Break-even a month\s*", "", label).strip() or "in another case"
        out.append(f"Break-even {case} needs {_amount(math.ceil(value - 1e-9), _unit(by_key, key))}, "
                   "more than the most the founder says can be made.")
    return out


def _demand_conditions(demand: Mapping[str, Any], be: float | None, unit: str) -> list[dict]:
    out, rung, count = [], demand.get("rung"), demand.get("count")
    if rung == "letter":
        out.append(_condition("letter_only", "The only commitment so far is a signed letter, with no money paid.",
                              "Turn the signed letter into a paid order or a deposit."))
    counted = isinstance(count, (int, float)) and not isinstance(count, bool)
    if rung in ("paid", "preorder") and be and not counted:
        out.append(_condition(
            "demand_uncounted", "The founder's account of sales so far gives no count to set against break-even.",
            f"Count the paid sales so far against the break-even of {_amount(be, unit)}."))
    if (rung in ("paid", "preorder") and be and counted and count < be):
        out.append(_condition(
            "demand_below_break_even",
            f"The sales the founder reports so far, {_count(count)}, are fewer than break-even needs: "
            f"{_amount(be, unit)}.",
            f"Take paid orders until sales reach the break-even of {_amount(be, unit)}."))
    if rung in evidence.COMMITTED and demand.get("buyers") != evidence_reader.STRANGERS:
        known = demand.get("buyers") == evidence_reader.KNOWN
        out.append(_condition("demand_from_known_buyers" if known else "demand_buyers_unsaid",
                              "The evidence of demand so far comes from people the founder knows." if known else
                              "The evidence of demand so far does not say whether the buyers were people the "
                              "founder knows.",
                              "Take paid orders from people the founder does not know."))
    return out


def _price_condition(price: evidence.Grade | None) -> list[dict]:
    step = "Find the published prices of at least two close rivals and set the founder's price against them."
    if price is None:
        return [_condition("price_unconfirmed",
                           "No rival's published price was confirmed to set the founder's price against.", step)]
    if price.level in (evidence.LOW, evidence.VERY_LOW):
        return [_condition("price_thin",
                           f"The rivals' prices the founder's price is set against are thin: evidence grade "
                           f"{price.words()}.", step)]
    return []


def conditions(figures: Any, state: Mapping[str, Any], demand: Mapping[str, Any],
               price: evidence.Grade | None) -> list[dict]:
    """What must hold for the plan to work as stated, each a boundary of logic or an
    absence, in a fixed order, each with its sentence and a step that would settle it."""
    by_key = _by_key(figures)
    unit = _unit(by_key, state.get("break_even_key") or "break_even_month")
    return (_economic_conditions(by_key, state) + _demand_conditions(demand, state.get("break_even"), unit)
            + _price_condition(price))


def decide(state: Mapping[str, Any], demand: Mapping[str, Any], found: list[dict]) -> tuple[str, int]:
    """The outcome and the row of the table that chose it; the first row that matches wins.

      1  break-even not worked out                   -> Not enough evidence to judge
      2  break-even beyond capacity                  -> Do not proceed
      3  demand only words (intent, belief)          -> Not enough evidence to judge
      4  demand evidence given and not read          -> Not enough evidence to judge
      5  no demand evidence given                    -> Not enough evidence to judge
      6  a commitment, and a condition to meet       -> Proceed with conditions
      7  a commitment, within capacity, no condition -> Proceed
    """
    economics, rung = state.get("state"), demand.get("rung")
    if economics == UNWORKED:
        return NOT_ENOUGH, 1
    if economics == BEYOND:
        return DO_NOT, 2
    if rung in ("intent", "belief"):
        return NOT_ENOUGH, 3
    if rung not in evidence.COMMITTED:
        # Read and holding no evidence, or no answer at all, is row 5; given and not read, 4.
        return NOT_ENOUGH, 4 if demand.get("state") == evidence_reader.NOT_READ else 5
    if found or economics != WITHIN:
        return CONDITIONS, 6
    return PROCEED, 7


def _economics_sentence(figures: Any, state: Mapping[str, Any]) -> str:
    by_key = _by_key(figures)
    be, share, kind = state.get("break_even"), state.get("share"), state.get("state")
    unit = _unit(by_key, state.get("break_even_key") or "break_even_month")
    mix = " at the founder's stated mix of sales" if state.get("break_even_key") == _STATED_MIX else ""
    if kind == UNWORKED and state.get("failed"):
        return "The founder's figures could not be worked out, so break-even was not worked out."
    if kind == UNWORKED and state.get("critical"):
        return ("A figure the verdict needs could not be read from the founder's answers, so break-even "
                "was not worked out. " + " ".join(state["critical"]))
    if kind == UNWORKED and state.get("no_margin"):
        return ("On the figures read, one sale costs at least its price, which is more often a misreading "
                "than a plan, so break-even was not worked out.")
    if kind == UNWORKED:
        missing = ", ".join(state.get("missing") or []) or "the margin on one sale"
        return f"Break-even could not be worked out: the report holds no usable figure for {missing}."
    if kind == CAPACITY_UNKNOWN:
        return f"Break-even needs {_amount(be, unit)}{mix}; no capacity was stated to set it against."
    # The share is printed only where the numbers table prints it: the stated mix's is not.
    where = (f"{_pct(share)} of the most the founder says can be made" if not mix
             else ("more than" if kind == BEYOND else "within") + " the most the founder says can be made")
    said = f"Break-even needs {_amount(be, unit)}{mix}, {where}"
    if kind == BEYOND:
        return said + ", so the plan as stated cannot cover its costs."
    if state.get("members_needed"):
        members = _value(by_key, _WITH_MEMBERS)
        return said + ("; with the founder's member target met it needs "
                       + (f"{_amount(math.ceil(members - 1e-9), _unit(by_key, _WITH_MEMBERS))}." if members
                          else "none: the members' fees cover the fixed costs."))
    return said + "."


def _quoted(text: Any) -> str:
    """The founder's words as they can be printed inside double quotes: their own double
    quotes made single, dashes made commas, and cut at a word near the length limit."""
    said = str(text or "").strip()
    if len(said) > 1 and said[0] in "\"\u201c" and said[-1] in "\"\u201d":
        said = said[1:-1]                          # the reader's own quotation marks
    said = re.sub(r"[\u201c\u201d\u201e\"]", "'", said)
    said = re.sub(r"\s*[\u2014\u2013]\s*", ", ", said)
    said = " ".join(said.split())
    if len(said) > _QUOTE_CHARS:
        said = said[:_QUOTE_CHARS].rsplit(" ", 1)[0].rstrip(",;:") + "..."
    return said


def _demand_sentence(demand: Mapping[str, Any], grade: evidence.Grade) -> str:
    state, rung = demand.get("state"), demand.get("rung")
    if rung in RUNG_WORDS:
        quote = _quoted(demand.get("quote"))
        said = f', in the founder\'s words "{quote}"' if quote else ""
        how = "as the founder ticked it" if state == evidence_reader.CONFIRMED else "as read from the founder's answers"
        return (f"The evidence of demand so far is {RUNG_WORDS[rung]}{said}, {how}. "
                f"Evidence grade: {grade.words()}.")
    if state == evidence_reader.NOT_READ:
        return "The founder's account of demand so far could not be read, so demand is not established."
    if state == evidence_reader.NONE_FOUND:
        return ("The founder's answer about demand so far gives no evidence that people have bought or "
                "would buy, so demand is not established.")
    return "No evidence of demand so far was given, so demand is not established."


def _test(outcome: str, figures: Any, state: Mapping[str, Any], demand: Mapping[str, Any],
          found: list[dict]) -> dict:
    """What would settle the weakest thing the verdict rests on: the claim, and a step with
    the report's own figure as the mark to reach, never a new one."""
    by_key = _by_key(figures)
    be = state.get("break_even")
    unit = _unit(by_key, state.get("break_even_key") or "break_even_month")
    if state.get("state") == UNWORKED:
        return {"claim": "economics", "text": (
            "Check the founder's figures and work out break-even again." if state.get("failed")
            else "Answer the question the review raised about the founder's figures." if state.get("critical")
            else "Check the price and the cost of one sale with the founder." if state.get("no_margin")
            else "Give the missing figures so break-even can be worked out.")}
    if state.get("state") == BEYOND:
        return {"claim": "economics", "text": "Find a plan whose break-even fits within what can be made: a "
                "higher price, a lower cost of each sale, lower fixed costs, or more capacity."}
    if demand.get("rung") not in evidence.COMMITTED:
        mark = f" The mark to reach is the break-even of {_amount(be, unit)}." if be else ""
        return {"claim": "demand", "text": "Take paid orders or deposits before committing." + mark}
    if found:
        return {"claim": found[0]["code"], "text": found[0]["step"]}
    return {"claim": "demand", "text": f"Keep counting paid sales against the break-even of {_amount(be, unit)}."
            if be else "Keep counting paid sales."}


def _demand(demand: Any) -> dict:
    """A demand reading safe to judge: an unknown or malformed rung is no rung."""
    demand = dict(demand) if isinstance(demand, Mapping) else {}
    rung = demand.get("rung")
    demand["rung"] = rung if isinstance(rung, str) and rung in evidence_reader.RUNGS else None
    return demand


def of(result: Mapping[str, Any], demand: Mapping[str, Any] | None = None, critical: Any = ()) -> dict:
    """The whole verdict for a report, from its stored result alone."""
    from .analysis import economics

    failed = False
    try:
        figures = economics.figures(dict(result)).get("figures") or []
    except Exception as exc:                                  # noqa: BLE001
        run_files.note_exception("verdict: the founder's figures", exc, layer=run_files.RULE)
        figures, failed = [], True
    demand = _demand(demand if demand is not None else evidence_reader.of(result))
    state = economics_state(figures, critical, failed)
    price = evidence.of_price_claim(result)
    found = conditions(figures, state, demand, price)
    outcome, row = decide(state, demand, found)
    grade = evidence.of_demand(demand)
    basis = [_economics_sentence(figures, state), _demand_sentence(demand, grade)]
    shown = found if outcome == CONDITIONS else []
    if state["state"] in (WITHIN, BEYOND):
        other = beyond_capacity(_by_key(figures), _WHAT_IF)
        if other:
            basis.append("In cases the plan may not meet: " + " ".join(other))
    return {"verdict": outcome, "rule_version": RULE_VERSION, "row": row,
            "economics": {k: v for k, v in state.items()},
            "demand": {**{k: demand.get(k) for k in evidence_reader.KEPT},
                       "grade": grade.label, "grade_words": grade.words()},
            "conditions": shown, "basis": basis, "test": _test(outcome, figures, state, demand, shown),
            "evidence": _roles(evidence.claims(result, demand), row)}


def _roles(rows: list[dict], row: int) -> list[dict]:
    """The evidence rows, each saying what it did to this verdict: where the founder's
    figures decided it (rows 1 and 2), demand was not reached."""
    if row > 2:
        return rows
    return [{**r, "role": evidence.CONTEXT} if r.get("claim") == "Demand" else r for r in rows]
