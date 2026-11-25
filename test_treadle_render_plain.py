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


# --- reader text (2026-11-18): every one of 14 audited pages leaked these
from packs.market_research_next.render import for_reader


def test_section_keys_in_prose_become_section_names():
    told = for_reader("<p>Buyers hold power, as detailed in five_forces (competitive_landscape).</p>")
    assert "Five forces" in told and "Competitive landscape" in told
    assert "five_forces" not in told and "competitive_landscape" not in told


def test_a_list_of_sections_names_the_founders_answers_for_prep():
    told = for_reader("<td>prep, target_personas</td><p>Rests on: positioning, target_personas, prep</p>")
    assert "prep" not in told and "target_personas" not in told
    assert "The founder's answers" in told and "Target personas" in told


def test_prep_inside_ordinary_words_is_left_alone():
    assert for_reader("<p>A meal prep kitchen and the Prep Room.</p>") == \
        "<p>A meal prep kitchen and the Prep Room.</p>"


def test_field_names_become_words_but_links_and_subreddits_do_not():
    told = for_reader("<p>TAM = market_value; see r/small_business</p>"
                      "<a href='https://x.example/a_b'>https://x.example/a_b</a>")
    assert "market value" in told and "market_value" not in told
    assert "r/small_business" in told and "href='https://x.example/a_b'" in told
    assert ">https://x.example/a_b<" in told


def test_markdown_becomes_formatting():
    told = for_reader("<p>### Direct rivals\n- **Acme**: from $9 a month</p>")
    assert "**" not in told and "###" not in told
    assert "<strong>Direct rivals</strong>" in told and "<strong>Acme</strong>" in told


def test_em_dashes_become_commas():
    assert for_reader("<p>Two rivals—both small — open late.</p>") == \
        "<p>Two rivals, both small, open late.</p>"


def test_long_decimals_on_counts_are_rounded_but_prices_are_not():
    told = for_reader("<p>Break-even needs 743.59 hours a month or 3,435.6725 customers; "
                      "a plan is $4.99 or USD 12.50 per month, and 2.61 staff a site.</p>")
    assert "744 hours" in told and "3,436 customers" in told
    assert "$4.99" in told and "USD 12.50" in told and "2.61 staff" in told


def test_the_style_block_is_not_touched():
    page = "<html><head><style>a{x:1}</style></head><body><p>a—b</p></body></html>"
    assert for_reader(page) == "<html><head><style>a{x:1}</style></head><body><p>a, b</p></body></html>"


def test_plain_words_that_are_also_keys_stay_words():
    told = for_reader("<p>This affects revenue, pricing and growth.</p><td>summary</td>")
    assert told == "<p>This affects revenue, pricing and growth.</p><td>summary</td>"


def test_a_key_ending_a_sentence_and_prep_in_prose_are_named():
    told = for_reader("<li>Owners want alerts, as noted in target_personas. Sales peak in winter, "
                      "as noted in prep.</li><li>price rests on pricing, positioning, and prep</li>"
                      "<li>prep outlines the limits.</li><li>See a_b.example for more.</li>")
    assert "target_personas" not in told and "Target personas." in told
    assert "as noted in the founder's answers." in told
    assert "rests on Pricing, Positioning, The founder's answers" in told
    assert "The founder's answers outlines" in told and "a_b.example" in told


def test_the_reports_own_machinery_is_not_named():
    told = for_reader("<p>Counts are not provided in upstream inputs. Upstream analysis found 3. "
                      "Costs remain unstated in available business context.</p>")
    assert "upstream" not in told.lower() and "business context" not in told


def test_many_decimals_on_small_numbers_are_cut():
    told = for_reader("<p>About 8.7037 practitioners daily, a share of 0.1315 (13.15%), $4.9999.</p>")
    # A share of 10% or more reads whole, and money past its pence is rounded (2026-11-20).
    assert "8.7 practitioners" in told and "0.13 (13%)" in told and "$5.00" in told


def test_a_replacement_keeps_the_sentences_capital():
    assert for_reader("<p>Upstream analysis found 3.</p>") == "<p>Earlier analysis found 3.</p>"


def test_the_survey_is_called_the_founders_answers():
    told = for_reader("<p>Your intake notes highlight limits, as named in your business intake.</p>")
    assert told == "<p>The founder's answers highlight limits, as named in the founder's answers.</p>"


# --- review 2026-11-18: real prices and real words are left alone
@pytest.mark.parametrize("text", [
    "Plans from 19.99 a month.", "Pay 12.50 an hour.", "It costs 49.99 GBP.",
    "About 1,250.00 euros.", "Energy at 0.0345 per kWh.", "Under the client intake form.",
    "Daily water intake matters.", "Upstream Brewing Co opened.", "See page#my_section now.",
])
def test_ordinary_text_is_not_changed(text):
    assert for_reader(f"<p>{text}</p>") == f"<p>{text}</p>"


def test_a_rate_over_time_is_a_count():
    told = for_reader("<p>261 a month (8.7037 per day, or 3,133.3333 per year).</p>")
    assert told == "<p>261 a month (8.7 per day, or 3,133 per year).</p>"


def test_more_ways_of_naming_the_reports_own_steps():
    told = for_reader("<p>Upstream economic analysis shows a gap. Analysis of accepted inputs "
                      "shows it. In the customer intake, each visit costs £9.</p>")
    assert told == ("<p>Earlier economic analysis shows a gap. Analysis of the founder's answers "
                    "shows it. In the founder's answers, each visit costs £9.</p>")


# --- 2026-11-19 journey check
def test_whole_numbers_lose_their_empty_decimals():
    told = for_reader("<p>Break-even is 400.0 baskets on £2,800.00 a month; a basket is £14.00.</p>")
    assert told == "<p>Break-even is 400 baskets on £2,800 a month; a basket is £14.00.</p>"


def test_the_readiness_engine_notes_are_not_shown():
    from packs.market_research_next.business_object.readiness import ENGINE_NOTES
    result = {"prep": {"venture": {"attributes": {}},
                       "business_context": {"limitations": [*ENGINE_NOTES, "Opening hours are unknown."]}}}
    page = render_html(Report("market_research_next", result, {"sections": []}))
    assert "Opening hours are unknown." in page
    assert not any(note in page for note in ENGINE_NOTES)


def test_a_positioning_narrative_that_restates_the_statement_is_not_shown_twice():
    statement = "For local residents who want less plastic, our shop is a refill store."
    result = {"prep": {"venture": {"attributes": {}}},
              "positioning": {"narrative": statement + " It suits the area.", "findings": [],
                              "assumptions": [], "uncertainties": [],
                              "data": {"statement": statement, "strategy": "focus", "fields": {
                                  name: {"text": "x", "from": ["prep"], "proven": True}
                                  for name in ("target_customer", "need", "product", "category",
                                               "key_benefit", "primary_competitor",
                                               "key_differentiator", "strategy")}}}}
    page = render_html(Report("market_research_next", result, {"sections": [{"key": "positioning", "status": "ok"}]}))
    assert page.count("our shop is a refill store") == 1


def test_an_intake_field_is_an_answer():
    assert for_reader("<p>One intake field contains a note. Two intake fields disagree.</p>") == \
        "<p>One answer contains a note. Two answers disagree.</p>"


def test_money_past_its_pence_and_long_shares_are_rounded():
    # 2026-11-20 fresh run: "a unit margin of £53.6875" and "32.32% of capacity".
    told = for_reader("<p>A margin of £53.6875 on costs of $1,234.5678, a 71.58% share, "
                      "32.32% of capacity, a 1.75% card fee and £14.50 a dog.</p>")
    assert "£53.69" in told and "$1,234.57" in told
    assert "72% share" in told and "32% of capacity" in told
    assert "1.75% card fee" in told and "£14.50 a dog" in told
    # Under 1 is a real unit price; from 1 up, it is arithmetic past the pence.
    told = for_reader("<p>At $0.0345 per kWh, £53.6875 per job.</p>")
    assert "$0.0345 per kWh" in told and "£53.69 per job" in told
    # 2026-11-25: "average receipts of $2,660,025.01"; a large sum drops its cents.
    told = for_reader("<p>Receipts of $2,660,025.01, VAT of £15,833.40, a price of $9,999.99.</p>")
    assert "$2,660,025," in told and "£15,833," in told and "$9,999.99" in told


def test_the_writers_names_for_the_founders_answers_are_replaced():
    told = for_reader("<p>Fees, derived from prep. No structured intake records were given.</p>")
    assert told == "<p>Fees, derived from the founder's answers. No answers were given.</p>"
