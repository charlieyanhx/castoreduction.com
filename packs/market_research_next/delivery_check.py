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
_MONEY = re.compile(r"([$£€])\s?(\d[\d,]*(?:\.\d+)?)\s?(k\b)?", re.I)
_A_NUMBER = re.compile(r"\d")
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
_SIGN_OF = {"$": "USD", "£": "GBP", "€": "EUR"}


# --------------------------------------------------------------------------- reading
def _facts(result: dict) -> dict[str, str]:
    from .analysis import base

    return {k: str(v) for k, v in base.intake_facts(result).items() if isinstance(v, (str, int, float))}


def _economics(result: dict) -> dict[str, dict]:
    """The figures as the report printed them; worked out again only for a report that kept
    no record of them (an empty list is a record: nothing was read)."""
    printed = ((result.get("revenue") or {}).get("metrics") or {}).get("economics")
    if not isinstance(printed, list):
        from .analysis import economics
        printed = economics.figures(result).get("figures") or []
    return {f["key"]: f for f in printed if isinstance(f, dict) and f.get("key")}


def _years(result: dict) -> list[dict]:
    rows = ((result.get("revenue") or {}).get("metrics") or {}).get("years") or []
    return [r for r in rows if isinstance(r, dict) and isinstance(r.get("units"), (int, float))]


def _sentences(text: str) -> list[tuple[str, str]]:
    """Every sentence or table row of the printed report, with the heading it is under."""
    out, heading = [], "report"
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        if len(line) < 70 and not line.endswith((".", ":")) and "\t" not in line:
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


def coverage(result: dict, figures: dict, years: list[dict]) -> list[dict]:
    from .analysis import founder_costs

    facts, out = _facts(result), []
    for fields, shown, what, so in _READ_AS:
        said = next(((f, facts[f]) for f in fields if facts.get(f) and _A_NUMBER.search(facts[f])), None)
        if said is None or any(k in figures for k in shown):
            continue
        if what == "monthly costs" and founder_costs.unknown_costs(result):
            continue          # the report already says the costs are not worked out yet
        if what == "goal" and years:
            continue          # a goal given as a count of customers is read into the yearly rows
        if what == "cost of one sale" and "price" not in figures:
            continue          # no price was read either: that finding says it once
        severity = "critical" if what in ("price", "cost of one sale", "monthly costs") else "major"
        out.append(_finding(
            f"unread_{what.replace(' ', '_')}", severity,
            f"The founder's {what} answer (\"{_quote(said[1])}\") could not be read as a figure, {so}.",
            f"field {said[0]}"))
    return out


# --------------------------------------------------------------------------- 2. units
_RATIO = r"(\d[\d,]*(?:\.\d+)?)\s+{a}s?\s+(?:a|an|per|each|in\s+(?:a|an|each))\s+{b}\b"


def units(result: dict, figures: dict, years: list[dict]) -> list[dict]:
    """Revenue rows count one thing and price another: clinics at one seat's price."""
    sold = _unit_of(figures.get("price"))
    if not sold or not years:
        return []
    counted = _singular(str(years[0].get("unit") or ""))
    if not counted or counted == sold:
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
    told = (f" The founder's answers say {ratio.group(0).split(' ')[0]} {ratio.group(0).split(' ')[1].rstrip('s')}s a "
            f"{counted}, so each {counted} would bring {ratio.group(1)} times the revenue shown." if ratio else "")
    return [_finding(
        "units_mismatch", "critical",
        f"The yearly revenue counts {counted}s at the price of one {sold}.{told} Treat the yearly "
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
                f"Year {worst.get('year')} assumes {worst['units']:,.0f} {sold}s, "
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


def restated(result: dict, figures: dict, sentences: list[tuple[str, str]]) -> list[dict]:
    """A figure the code worked out, restated elsewhere with another value."""
    out, sold = [], _unit_of(figures.get("price"))
    legit, known = _legit_break_evens(figures), _known(figures)
    if sold and legit:
        pattern = re.compile(rf"\b(\d[\d,]*)\s+(?:[a-z]+\s+)?{re.escape(sold)}s?\s+(?:a|per|each)\s+month\b", re.I)
        seen: set[float] = set()
        for key, s in sentences:
            if not re.search(r"\bbreak[- ]?even\b", s, re.I) or re.search(r"\b(?:if|when|at|once|after|with)\b.{0,40}\b(?:%|percent|price|cost)", s, re.I):
                continue
            for m in pattern.finditer(s):
                said = float(m.group(1).replace(",", ""))
                if said not in known and said not in seen and all(abs(said - v) > 0.5 for v in legit):
                    seen.add(said)
                    out.append(_finding(
                        "break_even_restated", "major",
                        f"One section gives break-even as {said:,.0f} {sold}s a month, but the figures table "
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


def currency(result: dict, figures: dict, sentences: list[tuple[str, str]]) -> list[dict]:
    """A founder's own amount shown in another currency: "$24" for a £24 haircut."""
    price = figures.get("price") or {}
    mine = next((sign for sign in _SIGN_OF if sign in str(price.get("unit") or "")), None)
    if not mine:
        return []
    own = {a for text in _facts(result).values() for a in _amounts(text)}
    out, seen = [], set()
    for key, s in sentences:
        for m in _MONEY.finditer(s):
            sign, amount = m.group(1), float(m.group(2).replace(",", "")) * (1000 if m.group(3) else 1)
            if sign != mine and amount in own and amount not in seen:
                seen.add(amount)
                out.append(_finding(
                    "wrong_currency", "major",
                    f"The figure {sign}{amount:,.2f}".rstrip("0").rstrip(".")
                    + f" appears in one section; the founder's answers give it in {_SIGN_OF[mine]}.",
                    f"{key}: {_quote(s, 160)}"))
    return out


#: An amount said as the VAT threshold: "the £85,000 threshold", "threshold of £85k",
#: "registration once turnover exceeds £85,000".
_THRESHOLD = re.compile(r"£\s?(\d[\d,]*(?:\.\d+)?)(k\b)?\s+(?:VAT\s+)?(?:registration\s+)?threshold|"
                        r"threshold\s+(?:of|is|at|stands at|sits at)?\s*(?:about\s+)?£\s?(\d[\d,]*(?:\.\d+)?)(k\b)?|"
                        r"(?:turnover|takings|sales)\s+(?:exceeds?|passes|goes over|is over|tops)\s+£\s?(\d[\d,]*(?:\.\d+)?)(k\b)?",
                        re.I)


def vat_threshold(result: dict, figures: dict, sentences: list[tuple[str, str]]) -> list[dict]:
    from .analysis import vat

    if "£" not in str((figures.get("price") or {}).get("unit") or "") and "£" not in " ".join(_facts(result).values()):
        return []
    out, seen = [], set()
    for key, s in sentences:
        if not re.search(r"\bVAT\b", s):
            continue
        said = []
        for m in _THRESHOLD.finditer(s):
            number, k = next((m.group(i), m.group(i + 1)) for i in (1, 3, 5) if m.group(i))
            said.append(float(number.replace(",", "")) * (1000 if k else 1))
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
    sentences = _sentences(printed_text(report) if text is None else text)
    found: list[dict] = []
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
    findings = check(report)
    if findings:
        _log.warning("delivery check: %d finding(s): %s", len(findings),
                     ", ".join(sorted({f["code"] for f in findings})))
    record = {"findings": findings,
              "ok": not any(f["audience"] == "founder" and f["severity"] == "critical" for f in findings)}
    return dataclasses.replace(report, execution={**(report.execution or {}), KEY: record})


def told(report: Any, severity: str | None = None) -> list[str]:
    """What the founder is told, in the order of importance, each once; only the critical
    ones with severity="critical"."""
    record = ((getattr(report, "execution", None) or {}).get(KEY) or {})
    return list(dict.fromkeys(f["message"] for f in record.get("findings") or []
                              if f.get("audience") == "founder" and f.get("message")
                              and (severity is None or f.get("severity") == severity)))
