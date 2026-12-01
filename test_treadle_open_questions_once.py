"""An open question is asked once, however many sections asked it in their own words
(print plan item 12, 2026-11-23). The beta asked what makes a clinic "small" five ways."""
from __future__ import annotations

from packs.market_research_next.document import merge_similar


def gap(what, how=""):
    return {"what": what, "affects": "Customers", "kind": "open", "how": how}


def test_the_same_question_in_other_words_is_asked_once():
    found = merge_similar([
        gap("What numeric practitioner-count threshold defines a 'small' clinic?"),
        gap("What specific practitioner count threshold defines a 'small' physiotherapy clinic in market sizing?"),
        gap("What practitioner count threshold defines the boundaries of a small clinic in target markets?"),
    ])
    assert len(found) == 1


def test_the_wording_with_a_next_step_is_kept_where_the_first_stood():
    found = merge_similar([
        gap("Rival menu prices on NW 23rd Avenue are unknown."),
        gap("Which drinks do customers buy most?"),
        gap("What are the rival menu prices on NW 23rd Avenue?", how="Photograph four menu boards."),
    ])
    assert [g["how"] for g in found] == ["Photograph four menu boards.", ""]
    assert found[0]["what"].startswith("What are the rival menu prices")


def test_different_questions_that_share_a_few_words_stay_apart():
    found = merge_similar([
        gap("What geography, analysis period, and counting unit define each market?"),
        gap("What geography, forecast period, and customer unit define the forecast?"),
        gap("Will small clinics pay $39 a month?"),
    ])
    assert len(found) == 3
