"""treadle.print: a finished report as the document a reader receives.

A pack turns its report into a `Doc` (model.py); `check` refuses a document that breaks the
house rules; `to_html` lays it out; `render_pdf` prints it. Print makes no judgement: every
word and number on the page comes from the document it was given, and the same document
always gives the same HTML.
"""
from __future__ import annotations

from .check import Result, Rules, check
from .layout import to_html
from .model import (Card, Chart, Chip, Columns, Cover, Doc, Exhibit, Heading, Items, Lead, Meta, Notice, Panel,
                    Para, Part, Quote, Ranked, Rating, Run, Section, Steps, Table, Text, Tiles, plain, text)
from .pdf import PrintUnavailable, render_pdf
from .theme import FontFile, Theme


class Refused(ValueError):
    """The document breaks a house rule; its errors say which."""

    def __init__(self, result: Result):
        self.result = result
        super().__init__("; ".join(result.errors[:5]))


def print_doc(doc: Doc, theme: Theme, rules: Rules = Rules()) -> tuple[str, Result]:
    """Checked HTML for a document, or Refused. Warnings ride along with the HTML."""
    result = check(doc, rules)
    if not result.ok:
        raise Refused(result)
    return to_html(doc, theme), result


__all__ = ["Card", "Chart", "Chip", "Columns", "Cover", "Doc", "Exhibit", "FontFile", "Heading", "Items",
           "Lead", "Meta", "Notice", "Panel", "Para", "Part", "PrintUnavailable", "Quote", "Ranked",
           "Rating", "Refused", "Result", "Rules", "Run", "Section", "Steps", "Table", "Text", "Theme",
           "Tiles", "check", "plain", "print_doc", "render_pdf", "text", "to_html"]
