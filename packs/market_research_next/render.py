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
        limitations = _unique_text(business.get("limitations", []))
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
        parts.append(f"<p>{escape(str(block.get('narrative', '')))}</p>")
        if analysis and isinstance(block.get("data"), dict):
            # The module escapes every value it renders (analysis/base.py helpers).
            parts.append(analysis_registry.module(key).render_data(block["data"]))
        if block.get("metrics"):
            parts.append("<h3>Calculations and figures</h3><table><tbody>")
            for label, value in _metric_rows(block["metrics"]):
                parts.append(f"<tr><th scope='row'>{escape(label)}</th>"
                             f"<td>{escape(value)}</td></tr>")
            parts.append("</tbody></table>")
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
    return "".join(parts)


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
