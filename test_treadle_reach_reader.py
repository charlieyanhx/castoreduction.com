"""Reading answers already given into the reach record
(packs/market_research_next/reach_reader.py): a way is kept only when it quotes the
founder, a distance only when its number is theirs, and no reader means no record."""
from __future__ import annotations

import json

from packs.market_research_next import reach, reach_reader

ANSWERS = {"delivery_mode": "I go to the customer's house or office with the van.",
           "geography": "Reading and about 10 miles around it."}


class Model:
    def __init__(self, answer):
        self.answer, self.asked = answer, []

    def __call__(self, system: str, user: str):
        self.asked.append((system, user))
        return self.answer


def _way(**more):
    return {"moves": "business", "where": "point", "names": ["Reading"], "when": "now", "buyers": "public",
            "present": "residents", "said": "I go to the customer's house or office", "field": "delivery_mode", **more}


def test_what_the_reader_finds_is_kept_when_it_quotes_the_founder():
    model = Model({"ways": [_way(distance={"amount": 10, "unit": "miles"})], "sells": "mobile bicycle repair",
                   "currency": "GBP", "country": "GB"})
    reading = reach_reader.read(ANSWERS, "A van that fixes bikes where they are.", model=model)
    found = reach.accepted(reading.reach, {"description": "A van that fixes bikes where they are.", **ANSWERS})
    assert reading.available and not reading.refused
    way = found.ways[0]
    assert (way.moves, way.where, way.names, way.source) == ("business", "point", ("Reading",), "read")
    assert round(way.km, 1) == 16.1                    # ten miles, converted in code
    assert (found.sells, found.currency, found.country) == ("mobile bicycle repair", "GBP", "GB")
    # The reader is sent the founder's answers and nothing else to go on.
    sent = json.loads(model.asked[0][1].split("as data:\n", 1)[1])
    assert sent["answers"] == ANSWERS and sent["description"].startswith("A van")


def test_a_way_the_founder_did_not_say_is_refused():
    model = Model({"ways": [_way(said="We also post parts anywhere in the country", moves="goods",
                                 where="country", names=["UK"])]})
    reading = reach_reader.read(ANSWERS, "", model=model)
    assert not reading.reach["ways"] and "quote not in the founder's answers" in reading.refused[0]


def test_a_distance_is_the_founders_number_or_it_is_left_out():
    # The way stands; a distance the answer does not hold is the reader's own, and goes.
    model = Model({"ways": [_way(distance={"amount": 25, "unit": "km"})]})
    kept = reach_reader.read(ANSWERS, "", model=model).reach["ways"][0]
    assert "km" not in kept and kept["names"] == ["Reading"]
    timed = Model({"ways": [_way(said="drive about 20 minutes", field="geography",
                                 distance={"amount": 20, "unit": "minutes"})]})
    answers = {**ANSWERS, "geography": "Reading. I would drive about 20 minutes."}
    assert reach_reader.read(answers, "", model=timed).reach["ways"][0]["minutes"] == 20


def test_no_reader_means_no_record_and_not_a_guess():
    reading = reach_reader.read(ANSWERS, "", model=Model(None))
    assert reading.available is False and reading.reach == {"ways": []}
    assert not reach.accepted(reading.reach).known()
    assert reach_reader.read(ANSWERS, "", model=Model({"nothing": 1})).refused


def test_the_same_words_give_the_same_stamp_and_changed_words_another():
    first = reach_reader.read(ANSWERS, "d", model=Model({"ways": []}))
    again = reach_reader.read(dict(ANSWERS), "d", model=Model({"ways": []}))
    other = reach_reader.read({**ANSWERS, "geography": "Leeds."}, "d", model=Model({"ways": []}))
    assert first.read_from == again.read_from != other.read_from


def test_the_reader_is_told_the_three_things_real_answers_showed_it_needed():
    # A salon's street was lost to the districts its customers come from; a state was read
    # as a third town; software for sole traders came back as sold to "both".
    rules = reach_reader.SYSTEM
    assert "where the business is" in rules and "within" in rules and "for their work" in rules
    model = Model({"ways": [_way(names=["Tavistock", "Okehampton"], within="Devon")]})
    kept = reach_reader.read(ANSWERS, "", model=model).reach["ways"][0]
    assert kept["within"] == "Devon" and kept["names"] == ["Tavistock", "Okehampton"]


# --- a run that did not come through the survey
def test_a_brief_with_no_record_is_read_once_before_the_run_and_one_with_a_record_is_left_alone(monkeypatch):
    # A script or a test brief hands over answers as sentences. Nothing downstream reads a
    # sentence any more, so the record is made here, once, or the run does nothing local.
    model = Model({"ways": [_way()], "sells": "mobile bicycle repair"})
    monkeypatch.setattr(reach_reader, "gemini_model", model)
    intake = {"facts": dict(ANSWERS)}
    made = reach_reader.with_record(intake, "A van that fixes bikes where they are.")
    assert made["reach"]["ways"][0]["moves"] == "business" and "reach" not in intake      # a copy: the caller's is untouched
    assert reach_reader.with_record(made, "A van.") is made and len(model.asked) == 1
    # No reader, no answers, or nothing usable read: the brief goes on as it came.
    monkeypatch.setattr(reach_reader, "gemini_model", Model(None))
    assert reach_reader.with_record(intake, "A van.") is intake
    assert reach_reader.with_record({"facts": {}}, "") == {"facts": {}}
    assert reach_reader.with_record(None, "A van.") is None
