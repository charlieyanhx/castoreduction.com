"""The model reviewer is off by default (phase 2, docs/treadle/PHASE2_DESIGN_2026-12-12.md,
step 4).

It read the sections' prose for contradictions and sent sections back to be written again.
With one author writing the body, that prose is the author's notes, and the text a reader is
shown is read against its brief by the last check, on the composing model: another family
from the free model the sections and the reviewer ran on. In the stored test runs the
reviewer raised something in 2 of 20 reports, both a section's own arithmetic that code now
works out. TREADLE_REVIEW=1 brings it back while two paid runs show nothing is lost. A
section that fails is still sent back by the frame itself, with or without a reviewer.
"""
from __future__ import annotations

from packs.market_research_next import build_report_type, consistency_review
from treadle import register, run_report
from treadle.registry import REPORT_TYPES
from test_treadle_business_pipeline import minimal_business_model
from test_treadle_market_workflow import prep_response, section_payload


def test_no_model_reviewer_unless_one_is_asked_for(monkeypatch):
    monkeypatch.delenv("TREADLE_REVIEW", raising=False)
    assert build_report_type().workflow.review is None
    monkeypatch.setenv("TREADLE_REVIEW", "1")
    assert build_report_type().workflow.review is consistency_review
    for off in ("0", "", "off"):
        monkeypatch.setenv("TREADLE_REVIEW", off)
        assert build_report_type().workflow.review is None, off
    mine = lambda result, verdicts: ()                                    # noqa: E731
    assert build_report_type(review=mine).workflow.review is mine


def test_a_section_that_fails_is_still_sent_back_without_a_reviewer(monkeypatch):
    monkeypatch.delenv("TREADLE_REVIEW", raising=False)
    counts: dict[str, int] = {}

    def research(name, ctx, **kwargs):
        counts[name] = counts.get(name, 0) + 1
        if name == "market_size" and counts[name] == 1:
            raise RuntimeError("the first answer was unusable")
        return section_payload(name)

    pack = build_report_type(analysis=False, key="venture_no_reviewer", prep_model=prep_response,
                             business_model=minimal_business_model, research=research, limits=None)
    register(pack)
    try:
        report = run_report(pack.key, {"description": "Dental receptionist"})
    finally:
        REPORT_TYPES.pop(pack.key, None)
    assert report.ok and report.execution["correction_rounds"] == 1
    assert counts["market_size"] == 2
