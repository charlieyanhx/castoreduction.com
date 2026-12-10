"""The same business, said another way, must give the same figures.

A founder's words reach the calculators through code that knows a finite number of ways to
say a thing, and a founder knows more. Each fault the line set found on 2026-12-09 was one
of those: a number in words, a day of the week in Spanish. Finding them one made-up
business at a time finds what the writer of the business thought of.

This finds them by rule instead. Each rewording below changes how something is said and
nothing of what is said: "a month" to "per month", "£250" to "250 pounds", "1,200" to
"twelve hundred", "Monday" to "lunes". It is applied to the founder's answers and to the
words each reader quoted from them, so the readers' answers stand as they were and only
the code that checks and uses them meets new words. A figure that changes, goes missing or
starts being asked about is a hole in that code, with the rewording as its cause.

Free, offline and repeatable: no model is asked.
"""
from __future__ import annotations

import copy
import re
from typing import Any, Callable, Mapping

from . import line_set

_PERIOD = r"(day|week|month|year)"
#: Not "a year ago" or "a day off": there the words are not a rate.
_NOT_A_RATE = r"(?!\s+(?:ago|off|old|later|earlier|before|after)\b)"
_A_PERIOD = re.compile(rf"\b(?:a|per)\s+{_PERIOD}\b{_NOT_A_RATE}", re.I)
_SIGNS = {"£": ("pound", "pounds", "GBP"), "$": ("dollar", "dollars", "USD"), "€": ("euro", "euros", "EUR"),
          "₹": ("rupee", "rupees", "INR")}
_MONEY = re.compile(r"(?<![A-Za-z])([£$€₹])\s?(\d{1,3}(?:,\d{3})+|\d+)(\.\d\d)?(?![\d.,]*\d|k\b|m\b|\s?(?:k|m|bn|lakh|crore|million|thousand|hundred)\b)", re.I)
_GROUPED = re.compile(r"(?<![\d.,])(\d{1,3}(?:,\d{3})+)(?![\d,]*\.\d|\d)")
_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_DAY = re.compile(r"\b(" + "|".join(_DAYS) + r")\b", re.I)          # one day, not "Saturdays"
_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
         "seventeen eighteen nineteen").split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()


def spelled(n: int) -> str:
    """A whole number as English says it: 1250 is "one thousand two hundred and fifty"."""
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10 - 2] + ("-" + _ONES[n % 10] if n % 10 else "")
    if n < 1000:
        return _ONES[n // 100] + " hundred" + (" and " + spelled(n % 100) if n % 100 else "")
    for size, name in ((10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand")):
        if n >= size:
            rest = n % size
            join = " and " if 0 < rest < 100 else " "
            return spelled(n // size) + " " + name + (join + spelled(rest) if rest else "")
    return str(n)


#: A bare whole number that counts something: not money, a share, a decimal, a time of day,
#: a year or a date, not one a scale word follows ("3 thousand"), and not part of a number
#: written with a space for its thousands ("9 000 zł": spelling its "9" makes another number).
_COUNTED = re.compile(r"(?<![£$€₹\w.,/:-])(?<!\d[ \u00a0\u202f])(\d{1,4})(?![\d.,]*\d|[ \u00a0\u202f]\d{3}(?!\d)|%|[:/-]\d|"
                      r"\s?(?:am|pm|k|m|bn|st|nd|rd|th|percent|lakh|crore|"
                      r"million|thousand|hundred)\b|[A-Za-z])", re.I)


def _counted(m: re.Match) -> str:
    n = int(m.group(1))
    return m.group(0) if n < 2 or 1900 <= n <= 2100 else spelled(n)


def _same_case(new: str, old: str) -> str:
    return new.capitalize() if old[:1].isupper() else new


def _in_words(m: re.Match) -> str:
    sign, whole, pence = m.group(1), int(m.group(2).replace(",", "")), m.group(3)
    one, many, _ = _SIGNS[sign]
    if not whole:
        return m.group(0)                     # "€0.14" is said in cents, which differ by currency
    if pence and int(pence[1:]):
        return f"{spelled(whole)} {one if whole == 1 else many} {spelled(int(pence[1:]))}" if int(pence[1:]) >= 10 else m.group(0)
    return f"{spelled(whole)} {one if whole == 1 else many}"


def _thousands(m: re.Match) -> str:
    whole = int(m.group(2).replace(",", ""))
    return f"{m.group(1)}{whole // 1000}k" if not m.group(3) and whole >= 1000 and whole % 1000 == 0 else m.group(0)


def _named_after(m: re.Match) -> str:
    whole = int(m.group(2).replace(",", ""))
    return f"{m.group(2)}{m.group(3) or ''} {_SIGNS[m.group(1)][0 if whole == 1 and not m.group(3) else 1]}"


def _day_in(names: tuple[str, ...]) -> Callable[[str], str]:
    return lambda text: _DAY.sub(lambda m: _same_case(names[_DAYS.index(m.group(1).lower())], m.group(1)), text)


#: Each a way of saying the same thing. A rewording that changes nothing in a business's
#: words is not counted for it.
REWORDINGS: dict[str, Callable[[str], str]] = {
    "per month": lambda t: re.sub(rf"\ba\s+{_PERIOD}\b{_NOT_A_RATE}", r"per \1", t, flags=re.I),
    "each month": lambda t: _A_PERIOD.sub(r"each \1", t),
    "every month": lambda t: _A_PERIOD.sub(r"every \1", t),
    "monthly": lambda t: _A_PERIOD.sub(lambda m: {"day": "daily", "week": "weekly", "month": "monthly",
                                                    "year": "yearly"}[m.group(1).lower()], t),
    "/month": lambda t: re.sub(rf"(?<=\d)\s+(?:a|per)\s+{_PERIOD}\b{_NOT_A_RATE}", r"/\1", t, flags=re.I),
    "money in words": lambda t: _MONEY.sub(_in_words, t),
    "pounds after": lambda t: _MONEY.sub(_named_after, t),
    # Not "$": whose dollar it is depends on the business, and the code would say.
    "code before": lambda t: _MONEY.sub(lambda m: m.group(0) if m.group(1) == "$" else
                                        f"{_SIGNS[m.group(1)][2]} {m.group(2)}{m.group(3) or ''}", t),
    "thousands as k": lambda t: _MONEY.sub(_thousands, t),
    "counts in words": lambda t: _COUNTED.sub(_counted, t),
    "per annum": lambda t: re.sub(r"(?<=\d)\s+(?:a|per)\s+year\b" + _NOT_A_RATE, " per annum", t, flags=re.I),
    "pcm": lambda t: re.sub(r"([£$€₹]\d[\d,]*(?:\.\d\d)?)\s+(?:a|per)\s+month\b" + _NOT_A_RATE, r"\1 pcm", t, flags=re.I),
    "no commas": lambda t: _GROUPED.sub(lambda m: m.group(1).replace(",", ""), t),
    "space after sign": lambda t: re.sub(r"([£$€₹])(?=\d)", r"\1 ", t),
    "small letters": lambda t: t.lower(),
    "hard spaces": lambda t: re.sub(r"(?<=\d) (?=[A-Za-z])", " ", t),
    "days short": _day_in(("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")),
    "days in Spanish": _day_in(("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")),
    "days in German": _day_in(("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")),
}


def _each_said(raws: Mapping[str, Any]):
    """Every record of the readers' answers that quotes the founder."""
    for record in ((raws.get("quantity") or {}).get("quantities") or []):
        if isinstance(record, dict):
            yield record
    for way in ((raws.get("reach") or {}).get("ways") or []):
        if isinstance(way, dict):
            yield way


def apply(case: Mapping[str, Any], raws: Mapping[str, Any], rewrite: Callable[[str], str]) -> tuple[dict, dict] | None:
    """The case and the readers' answers with every word of the founder's rewritten, or
    None when the rewording changes nothing here, or cannot be made the same way in an
    answer and in a quote from it (a quote that ends in the middle of what is rewritten)."""
    answers = {k: rewrite(v) if isinstance(v, str) else v for k, v in case["answers"].items()}
    description = rewrite(case["description"])
    if answers == dict(case["answers"]) and description == case["description"]:
        return None
    new_raws = copy.deepcopy(dict(raws))
    whole = "\n".join([description, *[v for v in answers.values() if isinstance(v, str)]])
    for record in _each_said(new_raws):
        if isinstance(record.get("said"), str):
            record["said"] = rewrite(record["said"])
            if record["said"] not in whole:
                return None
    return {**case, "answers": answers, "description": description}, new_raws


def held(case: Mapping[str, Any], raws: Mapping[str, Any]) -> dict[str, Any]:
    """What the engine holds for a case that must not depend on how it was said: the five
    figures, which of them are asked about, and the ways the business reaches customers."""
    try:
        state = line_set.seen(case, raws)
    except Exception as exc:                  # a rewording that breaks the engine is a finding, not the end of the run
        return {"raised": f"{type(exc).__name__}: {str(exc)[:160]}"}
    out = dict(state["figures"])
    out["asked"] = sorted(state["figures_asked"])
    out["ways"] = sorted((w.moves, w.where or "", w.when) for w in state["reach"].ways)
    out["reach asked"] = sorted(q.get("key", "") for q in state["reach_asked"])
    if state["figures_raised"]:
        out["raised"] = state["figures_raised"]
    return out


def _alike(a: Any, b: Any) -> bool:
    """The same, to what a machine's arithmetic allows and no more: a pound lost in a
    thousand is a figure changed."""
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= 1e-9 * max(abs(a), abs(b), 1.0)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_alike(x, y) for x, y in zip(a, b))
    return a == b


def run(cases: list[Mapping[str, Any]], answers: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Every rewording of every case: how many could be made, and each one that changed
    what the engine holds, with what changed."""
    made, holes, unread, apart = 0, [], [], 0
    for case in cases:
        raws = answers.get(case["id"]) or {}
        if not raws.get("reach") and not raws.get("quantity"):
            unread.append(case["id"])         # no recording: nothing a rewording could change
            continue
        before = held(case, raws)
        for name, rewrite in REWORDINGS.items():
            pair = apply(case, raws, rewrite)
            if pair is None:
                apart += rewrite(case["description"] + "\n".join(map(str, case["answers"].values()))) != (
                    case["description"] + "\n".join(map(str, case["answers"].values())))
                continue
            made += 1
            after = held(*pair)
            changed = {k: (before.get(k), after.get(k)) for k in sorted(set(before) | set(after))
                       if not _alike(before.get(k), after.get(k))}
            if changed:
                holes.append({"case": case["id"], "rewording": name, "changed": changed,
                              "kind": _kind(changed, after)})
    return {"made": made, "holes": holes, "unread": unread, "apart": apart}


#: What a rewording did, worst first. A figure that changes, appears or is lost without a
#: question reaches the report as said; a question more or fewer costs the founder a
#: minute and no figure.
KINDS = ("figure", "unasked", "asks more", "asks less")
SERIOUS = ("figure", "unasked")
_FIGURES = ("price", "unit_cost", "fixed_costs", "capacity", "goal", "ways", "raised")
assert not {"asked", "reach asked"} & set(_FIGURES)


def _kind(changed: Mapping[str, tuple], after: Mapping[str, Any]) -> str:
    was, now = changed.get("asked", ((), ()))
    dropped = set(was or ()) - set(now or ())
    lost = False
    for key in _FIGURES:
        if key in changed:
            # Lost, and asked about: the founder is given the question, not a wrong figure.
            if changed[key][1] is None and key in (after.get("asked") or ()):
                lost = True
                continue
            return "figure"
    if any(after.get(key) is None for key in dropped):
        return "unasked"
    return "asks more" if lost or set(now or ()) - set(was or ()) or "reach asked" in changed else "asks less"


def table(result: Mapping[str, Any]) -> dict[str, list[str]]:
    """The holes as a baseline keeps them: for each rewording, the "case / figure" it changes."""
    out: dict[str, list[str]] = {}
    for hole in result["holes"]:
        out.setdefault(hole["rewording"], []).extend(f"{hole['case']} / {k}" for k in hole["changed"])
    return {name: sorted(keys) for name, keys in sorted(out.items())}


def beyond(result: Mapping[str, Any], kept: Mapping[str, list[str]]) -> list[str]:
    """Each change the baseline does not hold, as "rewording: case / what"."""
    return [f"{name}: {key}" for name, keys in table(result).items() for key in keys
            if key not in (kept.get(name) or [])]


def printed(result: Mapping[str, Any]) -> str:
    holes = result["holes"]
    lines = [f"{result['made']} rewordings made, {result['made'] - len(holes)} hold, {len(holes)} change something: "
             + ", ".join(f"{sum(1 for h in holes if h['kind'] == k)} {k}" for k in KINDS)]
    if result.get("apart"):
        lines.append(f"{result['apart']} not made: a quote ends in the middle of what the rewording changes")
    if result.get("unread"):
        lines.append("no recording, so nothing reworded: " + ", ".join(result["unread"]))
    by_name: dict[str, int] = {}
    by_figure: dict[str, int] = {}
    for hole in holes:
        by_name[hole["rewording"]] = by_name.get(hole["rewording"], 0) + 1
        for key in hole["changed"]:
            by_figure[key] = by_figure.get(key, 0) + 1
    lines.append("by rewording: " + ", ".join(f"{k} {v}" for k, v in sorted(by_name.items(), key=lambda kv: -kv[1])))
    lines.append("by figure: " + ", ".join(f"{k} {v}" for k, v in sorted(by_figure.items(), key=lambda kv: -kv[1])))
    for hole in holes:
        for key, (was, now) in hole["changed"].items():
            lines.append(f"  [{hole['kind']}] {hole['case']} | {hole['rewording']} | {key}: {was!r} became {now!r}")
    return "\n".join(lines)
