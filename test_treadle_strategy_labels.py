"""Labels the strategy sections' prose may not print (2026-12-11, step 9).

The tables follow from code; the narrative is still a model's until one author writes it.
A writer told Porter's old frame reaches for "rivalry is high" or "cost leadership", which
no figure in the run supports. Such an answer is asked again once, and a sentence still
carrying one is taken out. Every business and figure below is made up.
"""
from __future__ import annotations

import json

import pytest

from packs.market_research_next.analysis import base, labels


@pytest.mark.parametrize("text", [
    "Rivalry is high in Marlow Cross.",
    "The threat of entry is low.",
    "Buyer power is strong because prices are public.",
    "There are low barriers to entry.",
    "Expect intense competition from the market stalls.",
    "Supplier power looks moderate.",
    "Profit potential is limited.",
    "The governing forces are rivalry and buyers.",
    "A cost leadership strategy fits the cart.",
    "Pursue a focus strategy on commuters.",
    "The business risks being stuck in the middle.",
    "The market is fragmented.",
    "A duopoly holds the town's deliveries.",
    "It is an attractive market.",
    "Coffee is a commoditised market.",
    "Rivalry: High.",
    "Substitute threat: low.",
    "Barriers to entry remain fairly low.",
    "Rivalry here is high.",
    "Competition among the many cafes in town is high.",
    "Rivalry is fierce.",
    "The threat of new entrants is significant.",
    "Entry is easy.",
    "Entry barriers are minimal.",
    "The market is highly concentrated.",
    "The industry is attractive.",
    "The trade is saturated.",
])
def test_a_rating_or_a_framework_verdict_is_found(text):
    assert labels.found(text)
    assert labels.strip(text) == ""


@pytest.mark.parametrize("text", [
    "Five sellers of the same trade were counted within reach.",
    "Two of the three rivals publish a price.",
    "The founder charges £0.40 more than Brindle Beans.",
    "Prices run from £1.50 to £4.50 per coffee.",
    "The cost of each sale is 30% of its price.",
    "High Street rent is the largest fixed cost.",
    "High Street competition comes from two chains.",
    "A low price per cup.",
    "Competition for the morning trade comes from two carts.",
    "High exit barriers is not measured here.",
    "Of the sub-factors, High strategic stakes and High exit barriers have no source.",
    "Whether rivalry is high is not measured.",
    "Strong pressure from rising rents squeezes the margin.",
    "A fragmented supply of beans comes from three roasters.",
    "There is limited competition data for the town.",
    "There are approx. 40 carts in the county.",
])
def test_a_measured_statement_is_left_alone(text):
    assert labels.found(text) == []
    assert labels.strip(text) == text


def test_only_the_sentence_carrying_a_label_is_taken_out():
    text = "Five sellers were counted. Rivalry is high. Two publish a price."
    assert labels.strip(text) == "Five sellers were counted. Two publish a price."
    assert labels.stripped(["Rivalry is high.", "Two publish a price.", 7]) == ["Two publish a price."]


def test_the_re_ask_names_the_labels_and_reads_every_prose_field():
    answer = {"narrative": "Five were counted.", "findings": ["Buyer power is strong."],
              "assumptions": [], "uncertainties": ["The market may be fragmented."], "data": "rivalry is high"}
    said = labels.problem(answer)
    assert "buyer power is strong" in said and "fragmented" in said
    assert "rivalry is high" not in said                 # not a prose field
    assert labels.problem({"narrative": "Five were counted.", "findings": []}) is None


class Sequence:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, system, user, **kwargs):
        self.calls.append(json.loads(user))
        return self.answers.pop(0)


def test_a_sections_own_check_earns_one_re_ask_and_never_fails_it():
    # Findings, not a narrative: no strategy section asks for one since phase 2.
    fake = Sequence({"findings": ["Rivalry is high."]}, {"findings": ["Five were counted."]})
    assert base.ask("s", {}, lambda raw: raw, model=fake, also=labels.problem)["findings"] == \
        ["Five were counted."]
    assert "rivalry is high" in fake.calls[1]["previous_answer_rejected"]
    stubborn = Sequence({"findings": ["Rivalry is high."]}, {"findings": ["Rivalry is high."]})
    assert base.ask("s", {}, lambda raw: raw, model=stubborn, also=labels.problem)["findings"] == \
        ["Rivalry is high."]
    assert len(stubborn.calls) == 2


@pytest.mark.parametrize("text", ["Barriers to entry are low.", "The threat from new carts is limited.",
                                  "Rivalry among the carts is intense."])
def test_a_rating_after_the_force_and_what_it_is_of_is_found(text):
    assert labels.found(text)


def test_an_abbreviation_does_not_end_a_sentence():
    text = "There are approx. 40 carts, e.g. Brindle Beans. Rivalry is high."
    assert labels.sentences(text) == ["There are approx. 40 carts, e.g. Brindle Beans.", "Rivalry is high."]
    assert labels.strip(text) == "There are approx. 40 carts, e.g. Brindle Beans."


def test_the_re_ask_reads_the_implications_too():
    assert "rivalry is high" in labels.problem({"narrative": "Five were counted.", "findings": [],
                                                "implications": [{"text": "Rivalry is high.", "rests_on": []}]})


def test_a_re_ask_for_wording_that_then_fails_keeps_the_first_answer():
    def parse(raw):
        if not raw.get("narrative"):
            raise ValueError("narrative requires nonempty text")
        return raw
    fake = Sequence({"narrative": "Rivalry is high. Five counted."}, {"narrative": ""})
    assert base.ask("s", {}, parse, model=fake, also=labels.problem)["narrative"] == \
        "Rivalry is high. Five counted."
    # A first answer that does not parse is still asked again, and a second failure fails.
    broken = Sequence({"narrative": ""}, {"narrative": ""})
    with pytest.raises(ValueError):
        base.ask("s", {}, parse, model=broken, also=labels.problem)


# --------------------------------------------------------------------------- review, part 2
@pytest.mark.parametrize("text", [
    "Entry costs are high at £40,000 for the fit-out.",
    "Power costs are high at £300 a month.",
    "The power bill is significant.",
    "The competition is high quality.",
    "The power of the brand is strong.",
    "Entry is via a side door that is hard to find.",
    "The entry price is low at £5.",
    "A hard cost is the van.",
    "It is an easy walk from the station.",
    "Heavy footfall on market days.",
    "Customers make significant savings.",
    "An entry fee of £5 is charged.",
])
def test_a_measured_sentence_with_a_force_word_in_it_is_left_alone(text):
    assert labels.found(text) == []


@pytest.mark.parametrize("text", [
    "Switching costs are high.",
    "Supplier concentration is high.",
    "Rivalry is high, though buyer power is not measured.",
    "The threat of substitutes, such as home brewing, is high.",
    "Competition from the chains, including Brindle Beans and Copper Kettle, is high.",
    "There is little competition.",
    "Competitive intensity is high.",
    "The market is crowded.",
    "Entering the market is easy.",
])
def test_a_rating_by_a_sub_factor_name_a_clause_or_a_list_is_found(text):
    assert labels.found(text)
