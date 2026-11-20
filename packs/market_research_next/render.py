"""Assemble the fixed report from accepted section results, without another model call."""
from __future__ import annotations

from html import escape
import json
import re

from treadle.run import Report

from . import FULL_ORDER, REPORT_ORDER
from .analysis import registry as analysis_registry
from .prep import REPORT_SECTIONS


def render_html(report: Report) -> str:
    """Escape all model/customer content and preserve missing sections visibly."""
    verdicts = {item["key"]: item for item in (report.sections or {}).get("sections", [])}
    parts = ["<!doctype html><html lang='en'><head><meta charset='utf-8'>",
             "<meta name='viewport' content='width=device-width,initial-scale=1'>",
             "<title>Venture research report</title><style>",
             "body{max-width:850px;margin:48px auto;padding:0 24px;color:#17242b;"
             "font:16px/1.6 system-ui,sans-serif}h1,h2{line-height:1.2}"
             "h2{margin-top:40px;border-top:1px solid #cbd5db;padding-top:24px}"
             ".notice{padding:16px;background:#f7f1df;border-left:3px solid #8b661d}"
             "p{white-space:pre-wrap}li{margin:6px 0}small{color:#52616b}"
             "table.data{border-collapse:collapse;margin:12px 0;font-size:14px}"
             "table.data th,table.data td{border:1px solid #cbd5db;padding:4px 8px;"
             "text-align:left;vertical-align:top}.statement{font-size:18px;font-weight:600}"
             "@media print{body{margin:0;max-width:none}h2{break-after:avoid}}",
             "</style></head><body><h1>Venture research report</h1>"]
    if not report.ok:
        parts.append("<p class='notice'>This report contains unresolved findings or "
                     "incomplete research. Review the limitations before using its conclusions.</p>")
    prep = report.result.get("prep", {})
    attrs = prep.get("venture", {}).get("attributes", {})
    unknowns = [name.replace("_", " ") for name, item in attrs.items()
                if item.get("basis") == "unknown"]
    if unknowns:
        parts.append("<p><strong>Business details still unknown:</strong> "
                     + escape(", ".join(unknowns)) + ".</p>")
    business = prep.get("business_context")
    if not isinstance(business, dict) and prep.get("limitations"):
        parts.append("<aside class='notice'><strong>Business description limitations</strong><ul>")
        parts.extend(f"<li>{escape(item)}</li>" for item in _unique_text(prep["limitations"]))
        parts.append("</ul></aside>")
    if isinstance(business, dict):
        from .business_object.readiness import ENGINE_NOTES

        limitations = [item for item in _unique_text(business.get("limitations", []))
                       if item not in ENGINE_NOTES]
        if limitations:
            parts.append("<aside class='notice'><strong>Business description limitations</strong><ul>")
            parts.extend(f"<li>{escape(item)}</li>" for item in limitations)
            parts.append("</ul></aside>")
        readiness = business.get("readiness", {}).get("sections", {})
        questions = _unique_text([
            item.get("question")
            for key in REPORT_ORDER
            for item in readiness.get(key, {}).get("missing_requirements", [])
            if isinstance(item, dict)
        ])
        if questions:
            parts.append("<details><summary>Questions unanswered in the starting information</summary>"
                         "<p>Section findings may address these questions through research; "
                         "the starting business description did not establish their answers.</p><ul>")
            parts.extend(f"<li>{escape(question)}</li>" for question in questions)
            parts.append("</ul></details>")
    parts.append(key_figures(report.result))
    for key in FULL_ORDER:
        analysis = key in analysis_registry.ANALYSIS
        if analysis and key not in report.result and key not in verdicts:
            continue  # not part of this report type's plan
        label = analysis_registry.label(key) if analysis else REPORT_SECTIONS[key]["label"]
        parts.append(f'<section><h2 id="{key}">{escape(label)}</h2>')
        block = report.result.get(key)
        if not isinstance(block, dict):
            reason = plain_reason(verdicts.get(key, {}).get("reason"))
            parts.append(f"<p class='notice'>{escape(reason)}</p></section>")
            continue
        # research_note is the run's own account (tool counts, stop reasons): kept in the
        # saved report for audits, never shown to the founder.
        if not _restates_statement(block):
            parts.append(f"<p>{escape(str(block.get('narrative', '')))}</p>")
        if analysis and isinstance(block.get("data"), dict):
            # The module escapes every value it renders (analysis/base.py helpers).
            parts.append(analysis_registry.module(key).render_data(block["data"]))
        # Metrics are the report's data, not reader text: the figures in them are shown
        # once, with their origin, under Key figures.
        for field, label in (("findings", "Findings"), ("assumptions", "Assumptions"),
                             ("uncertainties", "Uncertainties")):
            values = block.get(field, [])
            if values:
                parts.append(f"<h3>{label}</h3><ul>")
                parts.extend(f"<li>{escape(str(value))}</li>" for value in values)
                parts.append("</ul>")
        parts.append("</section>")
    issues = (report.execution or {}).get("issues", [])
    if issues:
        parts.append("<section><h2>Unresolved review findings</h2><p>Problems the report's "
                     "own checks found and could not fix. Read the sections they name with "
                     "care.</p><ul>")
        parts.extend(f"<li>{escape(plain_finding(item['message']))}</li>" for item in issues)
        parts.append("</ul></section>")
    parts.append("</body></html>")
    return for_reader("".join(parts))


#: Engine reasons a section was not produced, and what the founder is told instead.
_REASONS = (
    (re.compile(r"run_deadline|deadline", re.I), "This section was not produced because the "
     "report ran out of time before reaching it."),
    (re.compile(r"workflow stopped|call_budget", re.I), "This section was not produced because "
     "the report ran out of its allowance before reaching it."),
    (re.compile(r"budget_exceeded|BudgetExceeded", re.I), "This section was not produced "
     "because it used up its allowance of research calls."),
    (re.compile(r"timeout", re.I), "This section was not produced because it took too long "
     "and was stopped."),
    (re.compile(r"absent or empty|skipped|depends", re.I), "This section was not produced "
     "because a section it depends on did not finish."),
    (re.compile(r"provider|billing|auth|rate.?limit|unavailable", re.I), "This section was not "
     "produced because the AI service was unavailable."),
)
_FALLBACK_REASON = ("This section could not be completed: its research or write-up did not "
                    "pass the report's checks.")
#: Sentences in a finding that speak to the writer, not the reader.
_TO_THE_WRITER = re.compile(r"[^.]*\b(?:do not mention this check|Correct whichever|"
                            r"make plain in the text)\b[^.]*\.?\s*", re.I)
_SECTION_KEY = re.compile(r"\b[a-z]+(?:_[a-z]+)+\b|\b(?:summary|pricing|revenue|sizing|prep)\b")


def _restates_statement(block: dict) -> bool:
    """A positioning narrative that opens with the statement code assembled and shows
    below it: on 2026-11-19 a tester's report printed the statement twice."""
    statement = str(((block.get("data") or {}) if isinstance(block.get("data"), dict) else {})
                    .get("statement") or "")
    said = str(block.get("narrative") or "")
    return bool(statement) and said[:60].casefold() == statement[:60].casefold()


def plain_reason(reason: str | None) -> str:
    """Why a section is missing, in the founder's words, never the engine's."""
    text = str(reason or "")
    return next((told for pattern, told in _REASONS if pattern.search(text)),
                _FALLBACK_REASON if text else "This section was not produced.")


def plain_finding(message: str) -> str:
    """A review finding with section names in place of keys and no writer instructions."""
    from .analysis.base import section_label

    known = set(REPORT_ORDER) | set(analysis_registry.ANALYSIS)
    text = _TO_THE_WRITER.sub("", str(message)).strip()
    return _SECTION_KEY.sub(lambda m: section_label(m.group(0)) if m.group(0) in known
                            else m.group(0), text)


_TIER_WORDS = {"primary": "government statistics or a filing", "research": "an analyst estimate",
               "press": "a news report", "content_mill": "a market-research storefront",
               "community": "a forum or review site", "padding": "a vendor page",
               "unknown": "a web page"}


def _amount(value: float, unit: str) -> str:
    """A figure as a reader reads it: money with its sign, a share as a percent."""
    if unit == "fraction":
        return f"{value:.1%}"
    money = unit[:1] in "$£€"
    rest = unit[1:].strip() if money else unit
    number = (f"{value:,.0f}" if abs(value) >= 100 else f"{value:,.2f}".rstrip("0").rstrip(".")
              if money else f"{value:,.1f}".rstrip("0").rstrip("."))
    return f"{unit[0]}{number} {rest}".strip() if money else f"{number} {rest}".strip()


def key_figures(result: dict) -> str:
    """The figures this report rests on, once each: the founder's economics, the revenue
    years and the sourced market figures, each with where it came from."""
    revenue = (result.get("revenue") or {}).get("metrics") or {}
    rows = (_economics_rows(revenue) + _year_rows(revenue, _currency(result, revenue))
            + _market_rows(result))
    if not rows:
        return ""
    html = ["<section><h2 id='key-figures'>Key figures</h2><p>The figures this report rests "
            "on, each once, with where it came from.</p><table class='data'><thead><tr>"
            "<th>Figure</th><th>Value</th><th>Where it comes from</th></tr></thead><tbody>"]
    html += [f"<tr><td>{escape(label)}</td><td>{escape(value)}</td><td>{origin}</td></tr>"
             for label, value, origin in rows]
    html.append("</tbody></table></section>")
    return "".join(html)


#: One Key figures row: label and value as plain text, and the origin cell as HTML that
#: is already escaped. Only a market figure's origin carries markup, its source link.
_Row = tuple[str, str, str]


def _currency(result: dict, revenue: dict) -> str:
    """The founder's currency: the sign on their price, else the first in their answers."""
    from .analysis import base, founder_costs

    for figure in revenue.get("economics") or []:
        if figure.get("key") == "price" and str(figure.get("unit"))[:1] in "$£€":
            return str(figure["unit"])[0]
    return founder_costs.symbol(*(str(v) for v in base.intake_facts(result).values()))


def _economics_rows(revenue: dict) -> list[_Row]:
    return [(str(figure.get("label")), _amount(figure["value"], str(figure.get("unit"))),
             escape("Stated by the founder" if figure.get("basis") == "founder"
                    else f"Calculated: {figure.get('formula')}"))
            for figure in revenue.get("economics") or []]


def _year_rows(revenue: dict, cur: str) -> list[_Row]:
    rows = []
    for year in revenue.get("years") or []:
        basis = str(year.get("basis") or "")
        unit = str(year.get("unit") or "")
        # "12,775 sale" read wrong, and a basis already saying "Assumed" got it twice.
        units = year.get("units")
        unit = unit + "s" if unit and not unit.endswith("s") and units != 1 and " " not in unit else unit
        rows.append((f"Year {year.get('year')} revenue",
                     f"{cur}{year.get('revenue'):,.0f} ({units:,} {unit} at {cur}{year.get('price'):g})",
                     escape(basis)))
    return rows


def _market_rows(result: dict) -> list[_Row]:
    from .analysis import sizing, source_quality

    rows, currency = [], sizing.venture_currency(result)
    for raw in ((result.get("market_size") or {}).get("metrics") or {}).get("figures") or []:
        figure, _ = sizing.read_figure(raw, currency)
        if not figure:
            continue
        url = figure["citation"]["url"]
        shown = (sizing.money(figure["value"], currency)
                 if figure["kind"] in ("market_value", "price", "broader_spend")
                 else f"{figure['value']:,.0f} {figure['unit']}" if figure["value"] >= 1
                 else f"{figure['value']:.1%}")
        kind = _TIER_WORDS[source_quality.classify(url).value]
        rows.append((figure["name"], shown,
                     f"Source: <a href='{escape(url)}'>{escape(figure['citation']['title'])}</a>, "
                     f"{escape(kind)}"))
    return rows


def _unique_text(values):
    return list(dict.fromkeys(value.strip() for value in values
                              if isinstance(value, str) and value.strip()))


def _metric_rows(metrics: dict, prefix: str = ""):
    for name, value in metrics.items():
        label = (prefix + " / " if prefix else "") + str(name).replace("_", " ")
        if isinstance(value, dict) and value:
            yield from _metric_rows(value, label)
        else:
            yield label, value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


# --------------------------------------------------------------------------- reader text
# On 2026-11-18 all 14 audited pages showed section keys ("as detailed in five_forces",
# "Rests on: positioning, prep"), field names ("TAM = market_value"), raw markdown, em
# dashes and counts like "743.59 hours". Writers and analysis modules each produce text,
# so the page is cleaned once, here, after it is built.
_TEXT = re.compile(r"(^|>)([^<]+)")
_KEY_LIST = re.compile(r"(?<![\w/])[a-z]+(?:_[a-z]+)*(?:\s*,\s*[a-z]+(?:_[a-z]+)*)*(?![\w/])")
_RESTS_ON = re.compile(r"(rests on:?\s*)([a-z_]+(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+)[a-z_]+)*)",
                       re.I)
_LIST_SEP = re.compile(r"\s*,\s*(?:and\s+)?|\s+and\s+")
_FIELD = re.compile(r"(?<![\w/.:=?&@#-])([a-z]+(?:_[a-z]+)+)(?![\w/@#]|\.\w)")
#: "prep" as the writer's name for the founder's answers, not the ordinary word.
_PREP = re.compile(r"\b((?:noted|detailed|established|outlined|described|stated|listed|given|"
                   r"highlighted|set out|captured|recorded)\s+in\s+)prep\b|"
                   r"(^|[.!?]\s+|\n\s*)prep\s+(?=(?:outlines|states|says|notes|shows|lists|gives|"
                   r"records|describes)\b)")
#: Words for the report's own machinery, and what the founder reads instead.
#: "intake" and "upstream" are also ordinary words ("water intake", "Upstream Brewing"),
#: so only the phrases a writer uses for the report's own steps are replaced.
_MACHINERY = ((re.compile(r"\b(?:the\s+|your\s+)?(?:customer|business)\s+intake(?:\s+(?:notes|answers|facts))?\b|"
                          r"\byour\s+intake(?:\s+(?:notes|answers|facts))?\b|"
                          r"\bintake\s+(?:notes|answers|facts)\b|\b(?:the\s+)?accepted\s+inputs\b",
                          re.I), "your answers"),
              (re.compile(r"\bintake\s+fields\b", re.I), "answers"),
              (re.compile(r"\bintake\s+field\b", re.I), "answer"),
              (re.compile(r"\b(?:available\s+)?business\s+context\b", re.I), "your answers"),
              (re.compile(r"\bupstream\s+(?:inputs?|information|data)\b", re.I), "the information so far"),
              (re.compile(r"\bupstream(?=\s+(?:[a-z]+\s+)?(?:analysis|calculations?|sections?|figures|"
                          r"research|estimates?)\b)", re.I), "earlier"))
_HEADING = re.compile(r"(?m)^[ \t]*#{1,6}[ \t]+(.+?)[ \t]*$")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_EM_DASH = re.compile(r"\s*\u2014\s*")
#: What follows a price, not a count: "19.99 a month", "12.50 an hour", "49.99 GBP".
_PRICE_AFTER = (r"(?!\s+(?:a|an|per|each|USD|GBP|EUR|CAD|AUD|dollars?|pounds?|euros?|cents?|"
                r"pence|p)\b)")
#: Three or more decimals on a number that is not money: "8.7037 practitioners", "0.1315",
#: "3,133.3333 per year". A rate over time is a count; "0.0345 per kWh" is a price.
_MANY_DECIMALS = re.compile(r"(?<![$£€\d,.])(?<!USD )(?<!GBP )(?<!EUR )(?<!CAD )(?<!AUD )"
                            r"(\d[\d,]*)\.(\d{3,})(?![\d%])"
                            r"(?!\s+(?:USD|GBP|EUR|CAD|AUD|dollars?|pounds?|euros?|cents?|pence|p)\b)"
                            r"(?!\s+(?:a|an|per|each)\s+(?!(?:day|week|month|year)\b))")
#: A count of ten or more written to two or more decimals; money and percents are left be.
_LONG_COUNT = re.compile(r"(?<![$£€\d,.])(?<!USD )(?<!GBP )(?<!EUR )(?<!CAD )(?<!AUD )"
                         r"(\d[\d,]*\d)\.(\d{2,})" + _PRICE_AFTER + r"(?=\s+[A-Za-z])")


_EMPTY_DECIMAL_COUNT = re.compile(r"(?<![$£€\d,.])(\d[\d,]*)\.0(?![\d%])(?=\s+[A-Za-z])")
_EMPTY_PENCE = re.compile(r"([$£€]\d{1,3}(?:,\d{3})+|[$£€]\d{3,})\.00(?!\d)")


def _known_keys() -> set[str]:
    return set(FULL_ORDER) | set(analysis_registry.ANALYSIS)


def _key_name(key: str) -> str:
    from .analysis.base import section_label

    return "Your answers" if key == "prep" else section_label(key)


def _names_for(listed: str, known: set[str], *, plain_ok: bool = False) -> str | None:
    """A comma list made only of section keys, in section names; None when it is not one.

    "revenue, pricing" is also plain English, so outside "Rests on:" a list counts only
    when one of its keys could not be a word ("target_personas", "prep")."""
    keys = [k.strip() for k in _LIST_SEP.split(listed) if k.strip()]
    if not all(k in known for k in keys):
        return None
    if not plain_ok and not any("_" in k or k == "prep" for k in keys):
        return None
    return ", ".join(_key_name(k) for k in keys)


def _reader_text(text: str, known: set[str]) -> str:
    text = _EM_DASH.sub(", ", text)
    text = _RESTS_ON.sub(lambda m: m.group(1) + (_names_for(m.group(2), known, plain_ok=True)
                                                 or m.group(2)), text)
    whole = _names_for(text.strip(), known) if text.strip() else None
    if whole is not None:
        return text.replace(text.strip(), whole)
    # A list of two or more keys ("prep, target_personas") anywhere in a sentence.
    text = _KEY_LIST.sub(lambda m: (_names_for(m.group(0), known) if "," in m.group(0) else None)
                         or m.group(0), text)
    text = _FIELD.sub(lambda m: _key_name(m.group(1)) if m.group(1) in known
                      else m.group(1).replace("_", " "), text)
    text = _PREP.sub(lambda m: m.group(1) + "your answers" if m.group(1)
                     else m.group(2) + "Your answers ", text)
    for pattern, told in _MACHINERY:
        text = pattern.sub(lambda m, t=told: t[:1].upper() + t[1:] if m.group(0)[0].isupper() else t,
                           text)
    text = _HEADING.sub(r"<strong>\1</strong>", text)
    text = _BOLD.sub(r"<strong>\1</strong>", text)
    text = _LONG_COUNT.sub(lambda m: f"{round(float(m.group(1).replace(',', '') + '.' + m.group(2))):,}",
                           text)
    text = _MANY_DECIMALS.sub(_cut_decimals, text)
    # "400.0 baskets" and "£2,800.00": a whole number with empty decimals. A price under
    # 100 keeps its pence ("£14.00").
    text = _EMPTY_DECIMAL_COUNT.sub(r"\1", text)
    return _EMPTY_PENCE.sub(r"\1", text)


def _cut_decimals(m: re.Match) -> str:
    value = float(m.group(0).replace(",", ""))
    return f"{value:,.0f}" if value >= 10 else f"{value:.{1 if value >= 1 else 2}f}"


def for_reader(page: str) -> str:
    """The page with its visible text in the founder's words; tags, links and the style
    block are left as they are."""
    head, mark, body = page.partition("<body")
    if not mark:
        head, body = "", page
    known = _known_keys() | {"prep"}
    return head + mark + _TEXT.sub(lambda m: m.group(1) + _reader_text(m.group(2), known), body)
