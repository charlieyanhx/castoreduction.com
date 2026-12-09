"""What two paid test reports showed on 2026-12-09, each kept as a test.

1. A street given with its town and state ("on Mill Street in Halden, Ohio") was refused by
   the map lookup: the wider area was compared whole with each single area the map lists
   for a place, and "Halden, Ohio" is two of them.
2. A section's answer ran out of room and was cut off. It was asked again the same way,
   three times, and cut off three times; the section failed and the report was partial.

Every business and place here is made up.
"""
from __future__ import annotations

import pytest

from packs.market_research_next.analysis import base, service_area
from test_treadle_service_area import KEY, LUDLOW, _place
from treadle import llm

STREET = _place("Mill Street", "Mill St, Halden, OH 43000, USA", 40.0, -83.0, "US", ["route"],
                ("Halden", "Halden", ["locality", "political"]),
                ("Marlow County", "Marlow County", ["administrative_area_level_2"]),
                ("Ohio", "OH", ["administrative_area_level_1"]))


@pytest.fixture
def find(monkeypatch):
    def ask(answer, place, **kwargs):
        monkeypatch.setattr(service_area.base, "http_json", lambda method, url, **_: answer)
        return service_area.find(place, env=KEY, **kwargs)
    return ask


def test_a_wider_area_of_two_parts_is_each_of_them(find):
    assert find(STREET, "Mill Street", within="Halden, Ohio", country="US") is not None
    assert find(STREET, "Mill Street", within="Halden, OH", country="US") is not None
    assert find(STREET, "Mill Street", within="Halden Ohio", country="US") is not None       # no comma typed
    assert find(STREET, "Mill Street", within="Ohio, Halden", country="US") is not None      # either way round
    assert find(STREET, "Mill Street", within="Halden, Marlow County, Ohio", country="US") is not None


def test_every_part_of_the_wider_area_must_be_one_the_place_lies_in(find):
    assert find(STREET, "Mill Street", within="Halden, Texas", country="US") is None
    assert find(STREET, "Mill Street", within="Springfield, Ohio", country="US") is None
    assert find(STREET, "Mill Street", within="Marlow", country="US") is None                # part of a name is not the name
    assert find(STREET, "Mill Street", within="County Ohio", country="US") is None
    # And one part is as it was.
    assert find(LUDLOW, "Ludlow", within="Shropshire") is not None
    assert find(LUDLOW, "Ludlow", within="Massachusetts") is None
    assert find(LUDLOW, "Ludlow", within=", ") is not None                                  # nothing said is nothing to hold it to


# --------------------------------------------------------------- an answer that ran out of room
def _cut(room_needed):
    calls = []

    def model(system, user, *, max_tokens, tier):
        calls.append(max_tokens)
        if max_tokens < room_needed:
            return {"_parse_error": f"invalid after 1 attempt(s): {llm.TRUNCATED}: ends in an unterminated string"}
        return {"ok": True}

    model.calls = calls
    return model


def test_an_answer_cut_off_for_room_is_asked_again_with_twice_the_room():
    model = _cut(room_needed=6000)
    assert base.call_model("Write it.", {"a": 1}, model=model, max_tokens=4000) == {"ok": True}
    assert model.calls == [4000, 8000]


def test_it_is_asked_again_once_and_then_the_section_fails_as_before():
    model = _cut(room_needed=50_000)
    with pytest.raises(base.AnalysisError, match="no usable JSON"):
        base.call_model("Write it.", {"a": 1}, model=model, max_tokens=4000)
    assert model.calls == [4000, 8000]


def test_an_answer_that_is_wrong_another_way_is_not_asked_again_here():
    calls = []

    def model(system, user, *, max_tokens, tier):
        calls.append(max_tokens)
        return {"_parse_error": "invalid after 1 attempt(s): not an object"}

    with pytest.raises(base.AnalysisError):
        base.call_model("Write it.", {"a": 1}, model=model)
    assert calls == [4000]


def test_the_word_for_cut_off_is_the_one_the_reader_of_answers_uses():
    answer, problem, _ = llm._parse_payload_ex('{"plans": [{"name": "Full gro')
    assert answer is None and problem.startswith(llm.TRUNCATED)
