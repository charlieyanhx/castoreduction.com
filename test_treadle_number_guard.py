"""The number guard: what a writer may write, and what it may not.

Examples are written for these tests, not taken from any eval brief.
"""
from __future__ import annotations

from packs.market_research_next.analysis import number_guard as ng


def allowed(given=(), keys=()):
    return ng.Allowed(given, keys)


def test_a_number_the_writer_was_given_passes_and_an_invented_one_does_not():
    pool = allowed(given={50883, 468})
    assert ng.untraced("There are 50,883 offices.", pool) == []
    assert ng.untraced("An estimated 10,000 small practices exist.", pool) == ["10,000"]


def test_a_rounded_number_passes_within_half_its_last_digit():
    pool = allowed(given={0.0132, 4142})
    assert ng.untraced("SOM is 1.3% of SAM.", pool) == []
    assert ng.untraced("Households spend $4.1K a year.", pool) == []
    assert ng.untraced("SOM is 1.9% of SAM.", pool) == ["1.9%"]


def test_arithmetic_on_numbers_in_the_same_sentence_passes():
    pool = allowed(given={20, 29.99})  # the bag size and price came from a page read
    assert ng.untraced("A 20 lb bag for $29.99 is $1.50 per pound.", pool) == []
    assert ng.untraced("A 20 lb bag for $29.99 is $3.10 per pound.", pool) == ["$3.10"]


def test_arithmetic_on_a_key_figure_needs_the_figure_in_the_sentence():
    # Key figures in one-step arithmetic let 75% of wrong numbers through (2026-11-13).
    pool = allowed(given={2000}, keys={3.42})
    assert ng.untraced("At 2,000 subscribers the margin is $6,840 a month.", pool) == ["$6,840"]
    assert ng.untraced("At 2,000 subscribers and $3.42 each, the margin is $6,840.", pool) == []


def test_a_key_figure_over_a_period_passes():
    pool = allowed(keys={36})
    assert ng.untraced("The margin is $432 a year.", pool) == []


def test_small_counts_years_and_list_numbers_are_not_checked():
    assert ng.untraced("In 2024, 3 bays opened; see step 2.", allowed()) == []


def test_sentences_with_untraced_numbers_are_cut_and_reported():
    section = {"narrative": "There are 50,883 offices. An estimated 10,000 practices exist.",
               "findings": ["50,883 offices", "10,000 practices"], "assumptions": [],
               "uncertainties": []}
    kept, removed = ng.strip(section, allowed(given={50883}))
    assert kept["narrative"] == "There are 50,883 offices."
    assert kept["findings"] == ["50,883 offices"]
    assert len(removed) == 2


def test_numbers_in_search_results_do_not_count_as_given():
    given = ng.given_by({"evidence": [
        {"source": "web_search", "payload": [{"snippet": "worth $8.5 billion"}]},
        {"source": "read_page", "payload": {"content": "valued at $6.2 billion"}}]})
    pool = allowed(given=given)
    assert ng.untraced("It is worth $6.2 billion.", pool) == []
    assert ng.untraced("It is worth $8.5 billion.", pool) == ["$8.5 billion"]
