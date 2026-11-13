"""What the founder reads when something went wrong: plain words, never engine internals."""
from __future__ import annotations

import pytest

from packs.market_research_next.render import plain_reason, plain_finding, render_html
from treadle.run import Report


@pytest.mark.parametrize("reason, words", [
    ("workflow stopped: call_budget", "ran out of"),
    ("workflow stopped: run_deadline", "ran out of time"),
    ("worker budget_exceeded: BudgetExceeded", "research calls"),
    ("worker timeout: timeout", "took too long"),
    ("declared input(s) absent or empty: prep", "depends on"),
    ("RuntimeError: producer raised ResearchError", "could not be completed"),
    ("ValueError: output contract failed: ValueError", "could not be completed"),
    ("provider_billing", "AI service"),
])
def test_a_failure_is_told_in_plain_words(reason, words):
    told = plain_reason(reason)
    assert words in told
    assert not any(w in told for w in ("Error", "producer", "worker", "_"))


def test_a_finding_names_sections_and_drops_instructions_to_the_writer():
    raw = ('market_size says "TAM $5B" and summary says "TAM $4B". The figures $5B and $4B '
           "differ on the same topic (tam). Correct whichever is wrong. If both are right, make "
           "plain in the text what each one measures; do not mention this check.")
    told = plain_finding(raw)
    assert "Market size" in told and "Executive summary" in told
    assert "do not mention" not in told and "Correct whichever" not in told
    assert "market_size" not in told


def test_engine_notes_are_not_shown_to_the_founder():
    note = "External research returned 6 usable tool result(s); stop reason: done."
    result = {"prep": {"venture": {"attributes": {}}},
              "customer_voice": {"title": "Voice", "narrative": "What customers say.",
                                 "findings": [], "assumptions": [], "uncertainties": [],
                                 "research_note": note}}
    html = render_html(Report("market_research_next", result, None))
    assert "What customers say." in html and note not in html
