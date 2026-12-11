"""Assemble the fixed report from accepted section results, without another model call."""
from __future__ import annotations

from html import escape
import json
import re

from treadle.run import Report

from . import FULL_ORDER, REPORT_ORDER
from . import money as currencies
from .analysis import registry as analysis_registry
from .prep import REPORT_SECTIONS


_STYLE = ("body{max-width:850px;margin:48px auto;padding:0 24px;color:#17242b;"
          "font:16px/1.6 system-ui,sans-serif}h1,h2{line-height:1.2}"
          "h2{margin-top:44px;border-top:2px solid #17242b;padding-top:20px}"
          "h3{margin-top:28px}"
          ".notice{padding:16px;background:#f7f1df;border-left:3px solid #8b661d}"
          ".legend{font-size:14px;color:#3d4d55}.badge{font-size:12px;font-weight:600;"
          "padding:1px 6px;border-radius:4px;background:#e8eef1;white-space:nowrap}"
          ".badge.estimate{background:#f7e6c4}"
          "p{white-space:pre-wrap}li{margin:6px 0}small{color:#52616b}"
          "table.data{border-collapse:collapse;margin:12px 0;font-size:14px}"
          "table.data th,table.data td{border:1px solid #cbd5db;padding:4px 8px;"
          "text-align:left;vertical-align:top}.statement{font-size:18px;font-weight:600}"
          ".lead{font-size:17px;padding:4px 0 4px 16px;border-left:3px solid #17242b}"
          "@media print{body{margin:0;max-width:none}h2{break-after:avoid}}")


def render_html(report: Report) -> str:
    """The report in the template's order (document.build), every value escaped."""
    from . import document

    doc = document.build(report)
    parts = ["<!doctype html><html lang='en'><head><meta charset='utf-8'>",
             "<meta name='viewport' content='width=device-width,initial-scale=1'>",
             f"<title>{escape(doc['title'])}</title><style>{_STYLE}</style></head><body>",
             f"<h1>{escape(doc['title'])}</h1>"]
    if not doc["complete"]:
        parts.append("<p class='notice'>This report is incomplete: some research did not "
                     "finish or has unresolved findings. Each is listed under What we don't know "
                     "yet.</p>")
    parts.append("<p class='legend'>" + " &middot; ".join(
        f"<span class='badge{' estimate' if name == 'Estimate' else ''}'>{escape(name)}</span> "
        f"{escape(meaning)}" for name, meaning in doc["legend"]) + "</p>")
    for part in doc["parts"]:
        if part["id"] == "unknowns":
            parts.append(_gaps_html(doc["gaps"]))
            continue
        if not part["sections"] and part["id"] != "your_business":
            continue
        # Double-quoted ids: the PDF's contents list reads only those (report/pdf.py).
        parts.append(f'<section><h2 id="{part["id"]}">{escape(part["title"])}</h2>')
        if part["id"] == "short_answer" and doc["short_answer"]:
            parts.append(f"<p class='lead'>{escape(doc['short_answer'])}</p>")
        if part["id"] == "your_business":
            parts.append(key_figures(report.result))
            parts.append(sensitivity_html(report.result))
        if part["id"] == "size" and doc["estimate"]:
            parts.append(_estimate_html(doc["estimate"]))
        for section in part["sections"]:
            parts.append(_section_html(section))
        if part["id"] == "launch" and doc["plan"]:
            parts.append(_plan_html(doc["plan"]))
        parts.append("</section>")
    parts.append("</body></html>")
    return for_reader("".join(parts))


def _section_html(section: dict) -> str:
    from .analysis import registry as registry_

    out = [f"<h3 id=\"{section['key']}\">{escape(section['title'])}</h3>"]
    if section.get("missing"):
        return "".join(out + [f"<p class='notice'>{escape(section['missing'])}</p>"])
    block = {"narrative": section["narrative"], "data": section.get("data")}
    if section["narrative"] and not _restates_statement(block):
        out.append(prose_html(section["narrative"]))
    if section.get("data"):
        # The module escapes every value it renders (analysis/base.py helpers).
        out.append(registry_.module(section["key"]).render_data(section["data"]))
    if section.get("rivals"):
        out.append(_rival_grid(section["rivals"]))
    if section.get("cautions"):
        out.append("<div class='notice'><strong>Money cautions</strong><ul>"
                   + "".join(f"<li>{escape(c)}</li>" for c in section["cautions"]) + "</ul></div>")
    for field, label in (("findings", "What the research found"), ("assumptions", "Assumptions")):
        if section.get(field):
            out.append(f"<h4>{label}</h4><ul>"
                       + "".join(f"<li>{escape(v)}</li>" for v in section[field]) + "</ul>")
    return "".join(out)


def _rival_grid(rows: list[dict]) -> str:
    """How close each rival is, a row each and a column a question, so a founder can
    disagree with one answer instead of a label (analysis/rivals.py)."""
    from .analysis.base import render_table

    against = lambda r: ", ".join(                                            # noqa: E731
        [r["need"]] + [r[f][0].lower() + r[f][1:] for f in ("offer", "buyers")])
    table = render_table(
        ("Rival", "How close", "Against the business", "How it is reached", "Why"),
        [(r["name"], r["label"], against(r), r["access"], r["reason"]) for r in rows])
    return ("<p class='note'>Each rival is judged on three questions from what was read about "
            "it: whether it meets the same need, with the same kind of thing, for the same "
            "buyers. How it is reached is measured. How close it is follows from those four."
            "</p><p>How close each rival is, and why:</p>" + table + _rival_words(rows))


def _rival_words(rows: list[dict]) -> str:
    """The words each rival's answers were read from, and where: a founder who disagrees
    with an answer can see what it rests on. Only a quote code found where it was said to
    be is kept (analysis/rivals.py `grounded`), so each line is a real passage."""
    from .analysis.base import esc

    lines = []
    for r in rows:
        if not r.get("said"):
            continue
        where = r.get("said_by") or ""
        link = (f' (<a href="{esc(r["said_on"])}" rel="noopener noreferrer">{esc(where or "source")}</a>)'
                if str(r.get("said_on") or "").startswith(("https://", "http://")) else
                f" ({esc(where)})" if where else "")
        lines.append(f"<li><strong>{esc(r['name'])}</strong>: \u201c{esc(r['said'])}\u201d{link}</li>")
    if not lines:
        return ""
    return "<p>The words each judgement was read from:</p><ul>" + "".join(lines) + "</ul>"


_MD_ITEM = re.compile(r"^\s*(?:[-*\u2022]|(\d+)[.)])\s+(.*)$")
_MD_HEADING = re.compile(r"^\s*#{1,6}\s+(.*?)\s*#*\s*$")


def _md_inline(text: str) -> str:
    return escape(re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: m.group(1) or m.group(2), text).strip())


def prose_html(text: str) -> str:
    """A writer's narrative as paragraphs, headings and lists. Writers answer in markdown
    ("### Purchase Criteria", "- **Buying Triggers:** ..."), and one <p> around all of it
    printed a 1,100-character paragraph with the dashes inline (Clearline IT, 2026-11-25)."""
    out: list[str] = []
    para: list[str] = []
    items: list[str] = []
    ordered = False

    def flush_para() -> None:
        if para:
            out.append(f"<p>{_md_inline(' '.join(para))}</p>")
            para.clear()

    def flush_items() -> None:
        if items:
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{_md_inline(i)}</li>" for i in items) + f"</{tag}>")
            items.clear()

    for line in str(text).splitlines():
        heading, item = _MD_HEADING.match(line), _MD_ITEM.match(line)
        if not line.strip():
            flush_para()
            flush_items()
        elif heading:
            flush_para()
            flush_items()
            out.append(f"<h4>{_md_inline(heading.group(1))}</h4>")
        elif item:
            flush_para()
            if not items:
                ordered = item.group(1) is not None
            items.append(item.group(2))
        elif items:
            items[-1] += " " + line.strip()
        else:
            para.append(line.strip())
    flush_para()
    flush_items()
    return "".join(out)


def _plan_html(plan: dict) -> str:
    """The composing pass's 30/60/90 day plan, drawn only from the report."""
    from .compose import PERIODS

    out = ["<h3 id='first-90-days'>The first 90 days (30/60/90 plan)</h3><p>What to do "
           "next, in order, drawn from this report: first what settles the biggest unknowns, "
           "then what the launch sections recommend.</p>"]
    for key, title in PERIODS:
        if plan.get(key):
            out.append(f"<h4>{escape(title)}</h4><ul>"
                       + "".join(f"<li>{escape(str(i))}</li>" for i in plan[key]) + "</ul>")
    return "".join(out)


def _estimate_html(found: dict) -> str:
    """The composing pass's market estimate: the range, then each thing it rests on."""
    lines = found.get("lines") or []
    head = found.get("headline") or found.get("text") or ""
    return ("<div class='notice'><p><span class='badge estimate'>Estimate</span> "
            f"<strong>{escape(head)}</strong></p>"
            + ("<ul>" + "".join(f"<li>{escape(line)}</li>" for line in lines) + "</ul>"
               if lines else "") + "</div>")


def _gaps_html(gaps: list[dict]) -> str:
    from .document import GAP_KINDS

    if not gaps:
        return ""
    # Questions with a step from the composing pass lead, in a table with that step; the
    # rest follow as a list, so no cell is ever a placeholder.
    stepped = [g for g in gaps if g.get("how")]
    rest = [g for g in gaps if not g.get("how")]
    out = ["<section><h2 id=\"unknowns\">What we don't know yet</h2><p>Everything this report "
           "could not establish, in one place. Each is a question worth answering before "
           "rely on the parts it affects.</p>"]
    if stepped:
        out.append("<table class='data'><thead><tr><th>What we don't know</th><th>Affects</th>"
                   "<th>How to find out</th></tr></thead><tbody>"
                   + "".join(f"<tr><td>{escape(g['what'])}</td><td>{escape(g['affects'])}</td>"
                             f"<td>{escape(g['how'])}</td></tr>" for g in stepped)
                   + "</tbody></table>")
    if rest:
        if stepped:
            out.append("<h3 id=\"also-open\">Also open</h3>")
        out.append("<table class='data'><thead><tr><th>What we don't know</th><th>Affects</th>"
                   "<th>Why</th></tr></thead><tbody>"
                   + "".join(f"<tr><td>{escape(g['what'])}</td><td>{escape(g['affects'])}</td>"
                             f"<td>{escape(GAP_KINDS.get(g['kind'], g['kind']))}</td></tr>"
                             for g in rest)
                   + "</tbody></table>")
    return "".join(out) + "</section>"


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
    sign, rest = currencies.split(unit)
    if sign:
        return f"{currencies.show(value, sign)} {rest}".strip()
    number = f"{value:,.0f}" if abs(value) >= 100 else f"{value:,.1f}".rstrip("0").rstrip(".")
    return f"{number} {unit}".strip()


def key_figures(result: dict) -> str:
    """The figures this report rests on, once each: the founder's economics, the revenue
    years and the sourced market figures, each with where it came from."""
    revenue = (result.get("revenue") or {}).get("metrics") or {}
    rows = (_economics_rows(revenue) + _year_rows(revenue, _currency(result, revenue)) + _survival_rows(revenue)
            + _market_rows(result))
    if not rows:
        return ""
    html = ["<h3 id='key-figures'>The numbers</h3><p>The figures this report rests on, each "
            "once, with where it came from.</p><table class='data'><thead><tr>"
            "<th>Figure</th><th>Value</th><th>Where it comes from</th></tr></thead><tbody>"]
    html += [f"<tr><td>{escape(label)}</td><td>{escape(value)}</td><td>{origin}</td></tr>"
             for label, value, origin in rows]
    html.append("</tbody></table>")
    return "".join(html)


def sensitivity_html(result: dict) -> str:
    """Break-even again with the price, the cost of one sale or the fixed costs changed:
    the same formula on the figures above, nothing new assumed (analysis/sensitivity.py)."""
    from .analysis import sensitivity

    figures = ((result.get("revenue") or {}).get("metrics") or {}).get("economics") or []
    found = sensitivity.rows(figures)
    if not found:
        return ""
    unit = sensitivity.unit_of(figures)
    body = "".join(
        f"<tr><td>{escape(r['label'])}</td><td>"
        + (escape(f"{r['break_even']:,.0f} {unit} a month") if r["break_even"] is not None
           else "Never: each sale loses money")
        + "</td><td>" + ("" if r["change"] is None or r["label"] == "As stated"
                         else escape(f"{r['change']:+.0%}")) + "</td></tr>"
        for r in found)
    return ("<h3 id='sensitivity'>What moves break-even (sensitivity)</h3><p>"
            + _badge("Worked out") + "Break-even worked out again with one figure changed "
            "at a time, from the figures above. The change column is against break-even as "
            "stated it.</p><table class='data'><thead><tr><th>If</th><th>Break-even</th>"
            "<th>Change</th></tr></thead><tbody>" + body + "</tbody></table>")


def _badge(name: str) -> str:
    return f"<span class='badge{' estimate' if name == 'Estimate' else ''}'>{escape(name)}</span> "


#: One Key figures row: label and value as plain text, and the origin cell as HTML that
#: is already escaped. Only a market figure's origin carries markup, its source link.
_Row = tuple[str, str, str]


def _currency(result: dict, revenue: dict) -> str:
    """The sign that goes before the founder's amounts: the one on their price, else their
    business's own, else the first in their answers."""
    from .analysis import base, founder_costs

    for figure in revenue.get("economics") or []:
        sign = currencies.split(str(figure.get("unit")))[0] if figure.get("key") == "price" else ""
        if sign:
            return currencies.before(sign)
    return founder_costs.symbol(*(str(v) for v in base.intake_facts(result).values()), context=result)


def _economics_rows(revenue: dict) -> list[_Row]:
    return [(str(figure.get("label")), _amount(figure["value"], str(figure.get("unit"))),
             _badge("Founder") if figure.get("basis") == "founder"
             else _badge("Worked out") + escape(str(figure.get("formula"))))
            for figure in revenue.get("economics") or []]


def _year_rows(revenue: dict, cur: str) -> list[_Row]:
    rows = []
    for year in revenue.get("years") or []:
        basis = str(year.get("basis") or "")
        unit = str(year.get("unit") or "")
        # "12,775 sale" read wrong, and a basis already saying "Assumed" got it twice.
        units = year.get("units")
        unit = unit + "s" if unit and not unit.endswith("s") and units != 1 and " " not in unit else unit
        most = year.get("up_to") if isinstance(year.get("up_to"), dict) else None
        # The two things known about a later year: held where year 1 leaves it, and the
        # most there could be. No figure between them is given (revenue_plan._held).
        top = (f", and at most {cur}{most['revenue']:,.0f} ({most['units']:,} {unit})"
               if most and isinstance(most.get("revenue"), (int, float)) and isinstance(most.get("units"), (int, float)) else "")
        rows.append((f"Year {year.get('year')} revenue",
                     f"{cur}{year.get('revenue'):,.0f} ({units:,} {unit} at {cur}{year.get('price'):g}){top}",
                     _badge("Estimate" if basis.lower().startswith("assum") else "Worked out")
                     + escape(basis)))
    return rows


def _survival_rows(revenue: dict) -> list[_Row]:
    """The published record of new businesses staying open, under the years it bears on."""
    held = revenue.get("survival")
    if not isinstance(held, dict) or not isinstance(held.get("source"), dict):
        return []
    from .analysis import evidence

    source = held["source"]
    grade = evidence.of_survival(held)
    return [(str(held.get("label")), str(held.get("value")),
             _badge("Sourced") + f"<a href='{escape(str(source.get('url')))}'>{escape(str(source.get('name')))}</a>, "
             f"{escape(str(source.get('year')))}. {escape(str(held.get('note')))}"
             + (f" Evidence grade: {escape(grade.words())}." if grade else ""))]


def _market_rows(result: dict) -> list[_Row]:
    from .analysis import evidence, sizing, source_quality

    rows, currency = [], sizing.venture_currency(result)
    for raw in ((result.get("market_size") or {}).get("metrics") or {}).get("figures") or []:
        grade = evidence.of_market_figure(raw)
        figure, _ = sizing.read_figure(raw, currency)
        if not figure:
            continue
        url = figure["citation"]["url"]
        shown = (sizing.money(figure["value"], currency)
                 if figure["kind"] in ("market_value", "price", "broader_spend", "seller_takings")
                 else f"{figure['value']:,.0f} {figure['unit']}" if figure["value"] >= 1
                 else f"{figure['value']:.1%}")
        kind = _TIER_WORDS[source_quality.classify(url).value]
        rows.append((figure["name"], shown,
                     _badge("Sourced")
                     + f"<a href='{escape(url)}'>{escape(figure['citation']['title'])}</a>, "
                     f"{escape(kind)}. Evidence grade: {escape(grade.words())}."))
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
                   r"highlighted|set out|captured|recorded|derived|taken|drawn)\s+(?:in|from)\s+)"
                   r"prep\b|"
                   r"(^|[.!?]\s+|\n\s*)prep\s+(?=(?:outlines|states|says|notes|shows|lists|gives|"
                   r"records|describes)\b)")
#: Words for the report's own machinery, and what the founder reads instead.
#: "intake" and "upstream" are also ordinary words ("water intake", "Upstream Brewing"),
#: so only the phrases a writer uses for the report's own steps are replaced.
_MACHINERY = ((re.compile(r"\b(?:the\s+|your\s+)?(?:customer|business)\s+intake(?:\s+(?:notes|answers|facts))?\b|"
                          r"\byour\s+intake(?:\s+(?:notes|answers|facts))?\b|"
                          r"\bintake\s+(?:notes|answers|facts)\b|\b(?:the\s+)?accepted\s+inputs\b",
                          re.I), "the founder's answers"),
              (re.compile(r"\b(?:structured\s+)?intake\s+records?\b", re.I), "answers"),
              (re.compile(r"\bintake\s+fields\b", re.I), "answers"),
              (re.compile(r"\bintake\s+field\b", re.I), "answer"),
              (re.compile(r"\b(?:available\s+)?business\s+context\b", re.I), "the founder's answers"),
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


#: Money written past its pence by a writer's arithmetic: "£53.6875" (2026-11-20).
#: An amount under 1 keeps its decimals: "$0.0345 per kWh" is a real unit price.
_LONG_MONEY = re.compile(r"([$£€])([1-9][\d,]*)\.(\d{3,})(?![\d%])")
#: A share of ten percent or more written to decimals: "32.32%" reads as 32%. A small
#: rate keeps its decimals ("a 1.75% card fee").
_LONG_PERCENT = re.compile(r"(?<![\d.])(\d{2,3})\.\d+%")
#: Cents on a large sum: "average receipts of $2,660,025.01" reads as $2,660,025. Ten
#: thousand and up only, so a price ("$99.50") keeps its cents (2026-11-25).
_BIG_CENTS = re.compile(r"([$£€])(\d[\d,]*)\.(\d{2})(?![\d%])")
_EMPTY_DECIMAL_COUNT = re.compile(r"(?<![$£€\d,.])(\d[\d,]*)\.0(?![\d%])(?=\s+[A-Za-z])")
_EMPTY_PENCE = re.compile(r"([$£€]\d{1,3}(?:,\d{3})+|[$£€]\d{3,})\.00(?!\d)")


def _known_keys() -> set[str]:
    return set(FULL_ORDER) | set(analysis_registry.ANALYSIS)


def _key_name(key: str) -> str:
    from .analysis.base import section_label

    return "The founder's answers" if key == "prep" else section_label(key)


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
    # Answers joined with "; " after their own full stop, in runs saved before 2026-11-20.
    text = text.replace(".; ", ". ")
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
    text = _PREP.sub(lambda m: m.group(1) + "the founder's answers" if m.group(1)
                     else m.group(2) + "The founder's answers ", text)
    for pattern, told in _MACHINERY:
        text = pattern.sub(lambda m, t=told: t[:1].upper() + t[1:] if m.group(0)[0].isupper() else t,
                           text)
    text = _HEADING.sub(r"<strong>\1</strong>", text)
    text = _BOLD.sub(r"<strong>\1</strong>", text)
    text = _LONG_COUNT.sub(lambda m: f"{round(float(m.group(1).replace(',', '') + '.' + m.group(2))):,}",
                           text)
    text = _LONG_MONEY.sub(lambda m: m.group(1) + f"{float(m.group(2).replace(',', '') + '.' + m.group(3)):,.2f}",
                           text)
    text = _LONG_PERCENT.sub(lambda m: f"{round(float(m.group(0)[:-1]))}%", text)
    text = _BIG_CENTS.sub(lambda m: m.group(0) if float(m.group(2).replace(",", "")) < 10_000
                          else m.group(1) + f"{round(float(m.group(2).replace(',', '') + '.' + m.group(3))):,}",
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
