"""Print for the market-research pack: the report as the PDF a founder receives.

    html, result = print_html(report, date="20 November 2026")
    pdf = treadle.print.render_pdf(html)

The layout, house rules and PDF engine are the frame's (treadle.print); this package says
where a market-research report keeps each value and how its pages are arranged.
"""
from __future__ import annotations

from treadle.print import Result, Rules, print_doc

from .adapter import RULES, VERDICTS, to_print
from .theme import CASTOR


def print_html(report, *, date: str, test_brief: bool = False, rules: Rules = RULES) -> tuple[str, Result]:
    """Checked print HTML for a report, or treadle.print.Refused naming the broken rules."""
    return print_doc(to_print(report, date=date, test_brief=test_brief), CASTOR, rules)


def checked(report) -> dict:
    """Whether the report prints, and why not: the run's last step records this, so a
    refused print is known when the run ends, not when a founder clicks Download."""
    from treadle.print import check

    try:
        result = check(to_print(report, date=""), RULES)
    except Exception as exc:  # a report print cannot lay out is recorded, never raised
        return {"ok": False, "errors": [f"print could not lay this report out ({type(exc).__name__})"],
                "warnings": []}
    return {"ok": result.ok, "errors": result.errors[:10], "warnings": result.warnings[:10]}


def report_text(report, *, date: str = "") -> str:
    """The report as a reader sees it, in plain text: what the workshop's analyst reads."""
    from treadle.print.text import as_text

    return as_text(to_print(report, date=date))


__all__ = ["CASTOR", "RULES", "VERDICTS", "checked", "print_html", "report_text", "to_print"]
