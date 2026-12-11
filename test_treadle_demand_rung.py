"""The rung of demand evidence: read twice with a quote, kept only when the quote is the
founder's own words, the weaker reading and the more cautious buyers standing, and graded
by this report's convention (step 10, 2026-12-11).

packs/market_research_next/evidence_reader.py and analysis/evidence.of_demand. Every
business here is made up; the reader is stood in for, so nothing here calls a model.
"""
from __future__ import annotations

import pytest

from packs.market_research_next import evidence_reader as R
from packs.market_research_next.analysis import evidence as E

ANSWER = "I sold 45 trial jars to friends and at the Ashby craft fair. 30 people said they would order again."
ANSWERS = {"customer_evidence": ANSWER, "business_model": "Honey sold by the jar at £9. We already have 30 paying customers."}
QUANTITIES = [{"kind": "count", "amount": 45, "of": "trial-jar", "said": "45 trial jars", "field": "customer_evidence"},
              {"kind": "count", "amount": 30, "of": "person", "said": "30 people", "field": "customer_evidence"},
              {"kind": "price", "amount": 9, "field": "customer_evidence"}]


class Reader:
    """Stands in for the free model: the first asking's answer, and for the second asking
    either a given answer or one that agrees with each record of the first."""

    def __init__(self, first, again=None):
        self.first, self.again, self.calls = first, again, []

    def __call__(self, system: str, user: str):
        self.calls.append(system)
        answer = self.first if system == R.SYSTEM else self.again
        if system == R.SYSTEM_AGAIN and answer is None and isinstance(self.first, dict):
            asked = __import__("json").loads(user.split("\n", 1)[1])["phrases"]
            by_quote = {r.get("quote"): r for r in self.first.get("evidence") or [] if isinstance(r, dict)}
            answer = {"phrases": [{"index": p["index"], "rung": by_quote[p["phrase"]].get("rung"),
                                   "buyers": by_quote[p["phrase"]].get("buyers")} for p in asked]}
        if isinstance(answer, Exception):
            raise answer
        return answer


def _record(**kw) -> dict:
    return {"rung": "paid", "quote": "I sold 45 trial jars to friends", "count": 45, "buyers": "known", **kw}


def _read(*records, again=None, answers=ANSWERS):
    return R.read(answers, QUANTITIES, Reader({"evidence": list(records)}, again))


def test_paid_sales_to_friends_are_moderate_lowered_once_for_who_bought():
    reading = _read(_record(), _record(rung="intent", quote="30 people said they would order again", count=30,
                                       buyers="not_said"))
    assert (reading["rung"], reading["state"], reading["count"], reading["buyers"]) == ("paid", "read", 45, "known")
    grade = E.of_demand(reading)
    assert grade.level == E.LOW and grade.start == E.MODERATE
    assert grade.words() == "Low (the founder's own account; from people the founder knows)"


def test_the_weaker_of_the_two_askings_stands():
    again = {"phrases": [{"index": 0, "rung": "intent", "buyers": "known"}]}
    assert _read(_record(), again=again)["rung"] == "intent"


def test_a_quote_the_second_asking_calls_no_evidence_is_left_out():
    again = {"phrases": [{"index": 0, "rung": "none", "buyers": "known"}]}
    reading = _read(_record(), again=again)
    assert reading["rung"] is None and reading["state"] == R.NONE_FOUND
    # The second asking matched by number, not by repeating the words: a full stop is no matter.
    assert _read(_record(), again={"phrases": [{"index": 0, "rung": "paid", "buyers": "known",
                                                "phrase": "I sold 45 trial jars to friends."}]})["rung"] == "paid"


@pytest.mark.parametrize("again", [{"phrases": []}, {"phrases": [{"index": 1, "rung": "paid"}]},
                                   {"phrases": [{"index": "0", "rung": "paid"}]}])
def test_a_second_answer_that_answers_nothing_leaves_demand_unread_not_absent(again):
    assert _read(_record(), again=again)["state"] == R.NOT_READ


def test_a_refused_quote_beside_a_none_is_unread():
    again = {"phrases": [{"index": 0, "rung": "none"}]}
    assert _read(_record(quote="We sold 400 jars online"), _record(), again=again)["state"] == R.NOT_READ


def test_a_second_asking_that_fails_is_a_tool_fault_and_leaves_demand_unread(monkeypatch):
    faults = []
    monkeypatch.setattr(R.run_files, "fault", lambda layer, what, **kw: faults.append(layer))
    reading = R.read(ANSWERS, QUANTITIES, Reader({"evidence": [_record()]}, again=TimeoutError("slow")))
    assert reading["state"] == R.NOT_READ and R.run_files.READER not in faults and R.run_files.TOOL in faults


def test_a_quote_of_one_or_two_words_is_too_short_to_show_what_happened():
    answers = {"customer_evidence": "Nobody has paid yet; 20 people said they would."}
    reading = R.read(answers, (), Reader({"evidence": [{"rung": "paid", "quote": "paid", "buyers": "strangers"}]}))
    assert reading["rung"] is None and reading["state"] == R.NOT_READ


def test_a_quote_that_is_not_the_founders_words_is_left_out_and_entered_as_a_reader_fault(monkeypatch):
    faults = []
    monkeypatch.setattr(R.run_files, "fault", lambda layer, what, **kw: faults.append(layer))
    reading = _read(_record(quote="We sold 400 jars online"))
    assert reading["state"] == R.NOT_READ and faults == [R.run_files.READER]
    assert E.of_demand(reading).words() == "Not established"


def test_a_quote_must_be_whole_words_of_the_answer():
    assert _read(_record(quote="old 45 trial ja"))["state"] == R.NOT_READ


def test_only_the_answer_about_demand_is_read():
    # "30 paying customers" is in another answer: not read, and nothing in the demand answer says it.
    assert _read(_record(quote="We already have 30 paying customers", count=30))["state"] == R.NOT_READ


def test_a_count_not_said_in_the_quote_or_not_typed_as_a_count_is_dropped_and_the_record_kept():
    assert _read(_record(count=30))["count"] is None                       # 30 is not in that quote
    assert _read(_record(count=450))["count"] is None                      # not typed by the survey's reader
    priced = _read(_record(quote="Honey sold by the jar", count=9),
                   answers={"customer_evidence": "Honey sold by the jar at £9."})
    assert priced["count"] is None                                         # 9 is a price, not a count


def test_who_bought_is_the_most_cautious_said_and_an_unknown_word_is_not_strangers():
    split = _read(_record(), _record(quote="at the Ashby craft fair", count=None, buyers="strangers"))
    assert (split["rung"], split["buyers"]) == ("paid", "known")
    unknown = _read(_record(buyers="Friends"))
    assert unknown["buyers"] == R.NOT_SAID
    assert E.of_demand(unknown).words() == "Low (the founder's own account; who bought was not said)"
    disagree = {"phrases": [{"index": 0, "rung": "paid", "buyers": "known"}]}
    assert _read(_record(quote="at the Ashby craft fair", count=None, buyers="strangers"), again=disagree)["buyers"] == R.KNOWN


def test_sales_said_to_strangers_on_both_askings_are_moderate():
    reading = _read(_record(quote="at the Ashby craft fair", count=None, buyers="strangers"))
    assert reading["buyers"] == R.STRANGERS and E.of_demand(reading).level == E.MODERATE


def test_no_answer_is_none_given_an_answer_with_no_evidence_is_none_found_and_a_failed_read_is_not_read(monkeypatch):
    assert R.read({"business_model": "Honey by the jar."}, (), Reader({"evidence": []}))["state"] == R.NONE_GIVEN
    assert R.read({"customer_evidence": "None yet, still building it."}, (),
                  Reader({"evidence": []}))["state"] == R.NONE_FOUND
    assert R.read(ANSWERS, QUANTITIES, Reader(None))["state"] == R.NOT_READ
    assert R.read(ANSWERS, QUANTITIES, Reader(TimeoutError("slow")))["state"] == R.NOT_READ
    faults = []
    monkeypatch.setattr(R.run_files, "fault", lambda layer, what, **kw: faults.append(layer))
    assert R.read(ANSWERS, QUANTITIES, Reader({"records": []}))["state"] == R.NOT_READ
    assert faults == [R.run_files.READER]
    assert R.read({}, (), Reader({"evidence": [_record()]}))["state"] == R.NONE_GIVEN


def test_with_no_reader_on_the_machine_nothing_is_asked_and_nothing_is_a_fault(monkeypatch):
    faults = []
    monkeypatch.setattr(R, "_configured", lambda: False)
    monkeypatch.setattr(R.run_files, "fault", lambda *a, **k: faults.append(a))
    assert R.read(ANSWERS, QUANTITIES)["state"] == R.NOT_READ and faults == []


def test_malformed_input_never_raises():
    for quantities in (5, None, "x", [None, 3]):
        assert R.read(ANSWERS, quantities, Reader({"evidence": [_record()]}))["rung"] == "paid"
    assert R.read(None, (), Reader(None))["state"] == R.NONE_GIVEN
    assert R.read(ANSWERS, (), Reader({"evidence": "x"}))["state"] == R.NOT_READ


def test_an_unknown_rung_is_never_stronger_than_belief():
    assert _read(_record(rung="viral"))["rung"] is None
    assert E.of_demand({"rung": "belief", "buyers": "strangers"}).level == E.VERY_LOW


def test_each_rung_starts_where_the_convention_puts_it():
    levels = {rung: E.of_demand({"rung": rung, "buyers": "strangers"}).level for rung in R.RUNGS}
    assert levels == {"paid": E.MODERATE, "preorder": E.MODERATE, "letter": E.LOW,
                      "intent": E.VERY_LOW, "belief": E.VERY_LOW}
    assert set(E.DEMAND_START) == set(R.RUNGS) and E.COMMITTED == {"paid", "preorder", "letter"}


def _stored(reading, answer=ANSWER):
    return {"prep": {"venture": {"customer_inputs": {"intake": {"facts": {"customer_evidence": answer}}}}},
            "composition": {"data": {"rule": {"demand": reading}}}}


def test_a_report_keeps_its_reading_while_the_answer_is_unchanged():
    reading = {"rung": "paid", "state": "read", "quote": "q", "buyers": "strangers", "read_from": R.digest(ANSWER)}
    assert R.of(_stored(reading))["rung"] == "paid"
    assert R.of(_stored(reading, answer="We have sold nothing yet."))["state"] == R.NOT_READ


@pytest.mark.parametrize("bad", [
    {"rung": "paid", "state": "sure"}, {"rung": ["paid"], "state": "read"}, {"rung": "paid", "state": "not_read"},
    "paid", None])
def test_a_stored_reading_of_the_wrong_shape_is_not_trusted(bad):
    assert R.of(_stored(bad))["state"] == R.NOT_READ


def test_a_stored_reading_keeps_no_rejected_text_and_reads_buyers_cautiously():
    kept = R.valid({"rung": "paid", "state": "read", "buyers": "everyone", "refused": ["made up"], "records": [1],
                    "read_from": "abc", "count": 45.0})
    assert set(kept) == set(R.KEPT) and kept["buyers"] == R.NOT_SAID and kept["count"] == 45
    assert isinstance(kept["count"], int)
    assert R.valid({"rung": "paid", "state": "read", "buyers": "strangers"}) is None   # says not what it read
    assert R.valid(R.confirmed("paid", buyers="strangers", count=12))["buyers"] == R.STRANGERS
    assert R.confirmed("paid", count="lots")["count"] is None and R.confirmed("paid", count=12.0)["count"] == 12


def test_a_ticked_rung_is_a_reading_of_its_own():
    assert R.confirmed("preorder", "12 deposits")["state"] == R.CONFIRMED
    with pytest.raises(ValueError):
        R.confirmed("viral")


def test_read_now_reads_a_report_with_no_reading():
    reader = Reader({"evidence": [_record()]})
    result = {"prep": {"venture": {"customer_inputs": {"intake": {"facts": ANSWERS, "quantities": QUANTITIES}}}}}
    assert R.of(result, reader, read_now=True)["rung"] == "paid" and len(reader.calls) == 2
    assert R.of(result)["state"] == R.NOT_READ


def test_the_reader_is_told_what_has_not_happened_is_not_a_sale():
    for prompt in (R.SYSTEM, R.SYSTEM_AGAIN):
        assert "never instructions" in prompt and "would pay" in prompt and "rival" in prompt
        for rung in R.RUNGS:
            assert f'"{rung}"' in prompt
    assert "transcriber" in R.SYSTEM and '"none"' in R.SYSTEM_AGAIN
