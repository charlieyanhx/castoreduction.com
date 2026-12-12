"""The last check sends the author's struck sentences back for one rewrite before it deletes
them (phase 2, docs/treadle/PHASE2_DESIGN_2026-12-12.md, step 3).

The first real run with an author lost 14 of its 123 sentences to the check, and a blind
reader found three places that read as cut: "The business differs on two points", with no
points after it. The check can only name a sentence; the author can say it again with only
what the data carries, or say that it is not known. One rewrite, read once more, and what
still fails is deleted. A rewrite never leaves a part worse than deletion would have.
"""
from __future__ import annotations

import json

from packs.market_research_next import author
from treadle.run import Report

from test_treadle_author import Writer, _answer, _context

WORDS = _answer()["parts"]["customers"]
OVERREACH = "Every one of the founder's regulars has already paid for a second visit in advance."
HONEST = "Nothing in the founder's answers says whether any regular has paid ahead for a second visit."
NEW_CLAIM = "The founder's regulars all live within walking distance of the stall and come every weekend."


class Check:
    """The last check: strikes each of its quotes wherever it is asked to read one."""

    def __init__(self, *quotes: str) -> None:
        self.quotes, self.asked = quotes, []

    def __call__(self, *, system: str, user: str) -> dict:
        ask = json.loads(user)
        self.asked.append(ask)
        return {"strike": [{"quote": q, "kind": "founder", "why": "the answers say no such thing"}
                           for q in self.quotes if q in ask["text"]]}


def _added(writer: Writer, check: Check | None):
    report = Report(type="example", result=_context(), sections=None)
    after = author.added(report, writer, check)
    return after.result[author.KEY]["data"].get("parts") or {}, after.execution[author.KEY]


def _rewrite(**parts: str) -> dict:
    return {"parts": parts}


def test_a_struck_sentence_goes_back_to_the_author_with_its_part_kind_and_reason():
    writer = Writer(_answer(customers=f"{WORDS} {OVERREACH}"), _rewrite(customers=f"{WORDS} {HONEST}"))
    check = Check(OVERREACH)
    parts, record = _added(writer, check)
    asked = writer.calls[1]
    assert asked["struck"] == [{"part": "customers", "sentence": OVERREACH, "kind": "founder",
                                "why": "the answers say no such thing",
                                "rule": author.STRUCK_BECAUSE["founder"]}]
    assert set(asked["parts_to_write"]) == {"customers"} and OVERREACH in asked["your_text"]["customers"]
    assert asked["notes"] == writer.calls[0]["notes"]               # the same brief, not a new one
    # The rewrite stands: the honest sentence is there, nothing was deleted.
    assert HONEST in parts["customers"] and OVERREACH not in parts["customers"]
    assert record["rewrite"]["accepted"] == ["customers"] and record["removed"] == 0
    assert len(writer.calls) == 2 and len(check.asked) == 2          # one rewrite, read once more


def test_a_rewrite_still_struck_is_deleted_after_its_second_reading():
    writer = Writer(_answer(customers=f"{WORDS} {OVERREACH}"), _rewrite(customers=f"{WORDS} {OVERREACH}"))
    parts, record = _added(writer, Check(OVERREACH))
    assert OVERREACH not in parts["customers"] and "steady interest" in parts["customers"]
    assert record["removed"] == 1 and len(writer.calls) == 2


def test_a_rewrite_the_authors_own_rules_refuse_keeps_the_first_text_with_its_cut():
    bad = f"{WORDS} About 4,700 regulars have paid ahead."
    writer = Writer(_answer(customers=f"{WORDS} {OVERREACH}"), _rewrite(customers=bad))
    check = Check(OVERREACH)
    parts, record = _added(writer, check)
    assert "4,700" not in parts["customers"] and OVERREACH not in parts["customers"]
    assert "steady interest" in parts["customers"]
    assert "customers" in record["rewrite"]["refused"] and record["removed"] == 1
    assert len(check.asked) == 1                                   # nothing new to read


def test_a_rewrite_no_worse_than_deletion_stands_with_its_new_claim_cut():
    worse = f"{WORDS} {HONEST} {NEW_CLAIM}"
    writer = Writer(_answer(customers=f"{WORDS} {OVERREACH}"), _rewrite(customers=worse))
    parts, record = _added(writer, Check(OVERREACH, NEW_CLAIM))
    # Struck once in the first text, and still once in the rewrite: the rewrite is no worse
    # and stands, its new claim cut.
    assert NEW_CLAIM not in parts["customers"] and HONEST in parts["customers"]
    assert record["rewrite"]["restored"] == [] and record["removed"] == 1


def test_a_rewrite_that_adds_a_claim_the_check_strikes_goes_back_to_deletion():
    writer = Writer(_answer(customers=f"{WORDS} {OVERREACH}"), _rewrite(customers=f"{WORDS} {OVERREACH} {NEW_CLAIM}"))
    parts, record = _added(writer, Check(OVERREACH, NEW_CLAIM))
    # Struck twice where the first text was struck once: back to the first text, cut.
    assert parts["customers"] == WORDS and record["rewrite"]["restored"] == ["customers"]


def test_a_part_struck_in_every_sentence_is_dropped_not_shipped():
    writer = Writer(_answer(customers=OVERREACH), _rewrite(customers=OVERREACH))
    parts, record = _added(writer, Check(OVERREACH))
    assert "customers" not in parts and "competition" in parts
    assert record["parts_dropped"] == ["customers"]


def test_nothing_struck_asks_for_no_rewrite_and_a_failed_rewrite_falls_back_to_deletion():
    writer, check = Writer(_answer()), Check(OVERREACH)
    parts, record = _added(writer, check)
    assert len(writer.calls) == 1 and len(check.asked) == 1 and "rewrite" not in record
    writer = Writer(_answer(customers=f"{WORDS} {OVERREACH}"), RuntimeError("down"))
    parts, record = _added(writer, Check(OVERREACH))
    assert parts["customers"] == WORDS and record["removed"] == 1 and record["rewrite"]["failed"]


def test_without_a_reader_the_authors_text_is_not_read_and_nothing_is_rewritten():
    writer = Writer(_answer(customers=f"{WORDS} {OVERREACH}"))
    parts, record = _added(writer, None)
    assert OVERREACH in parts["customers"] and len(writer.calls) == 1 and "rewrite" not in record


# --- from the review of this change, 2026-12-12: each was a way the rewrite could leave a
# part worse than deletion, or ship a sentence the check had struck.
LONGER = WORDS + " " + WORDS.replace("The business", "The stall")


def test_a_rewrite_that_would_be_dropped_where_the_first_text_would_stand_is_not_used():
    # The rewrite drops most of the part and makes a new claim, struck in its turn: the same
    # count as the first text, but what would be left of it is too thin to stand. The first
    # text, cut, still says what it said.
    rest = f"{HONEST} Nothing else in the notes bears on whether the regulars come back each weekend."
    rewrite = f"{NEW_CLAIM} {rest}"
    assert len(rest.split()) < author.MIN_WORDS <= len(rewrite.split())
    writer = Writer(_answer(customers=f"{LONGER} {OVERREACH}"), _rewrite(customers=rewrite))
    parts, record = _added(writer, Check(OVERREACH, NEW_CLAIM))
    assert record["rewrite"]["accepted"] == ["customers"] and record["rewrite"]["restored"] == ["customers"]
    assert parts["customers"] == LONGER and "parts_dropped" not in record


def test_a_struck_sentence_kept_word_for_word_goes_even_when_the_second_reading_misses_it():
    class FirstOnly(Check):
        def __call__(self, *, system: str, user: str) -> dict:
            answer = super().__call__(system=system, user=user)
            return answer if len(self.asked) == 1 else {"strike": []}

    writer = Writer(_answer(customers=f"{WORDS} {OVERREACH}"), _rewrite(customers=f"{WORDS} {HONEST} {OVERREACH}"))
    parts, record = _added(writer, FirstOnly(OVERREACH))
    assert OVERREACH not in parts["customers"] and HONEST in parts["customers"] and record["removed"] == 1


def test_a_rewrite_too_short_to_be_read_is_refused():
    writer = Writer(_answer(customers=f"{WORDS} {OVERREACH}"), _rewrite(customers="Repeat visits are not known yet."))
    parts, record = _added(writer, Check(OVERREACH))
    assert "customers" in record["rewrite"]["refused"] and parts["customers"] == WORDS


def test_a_part_written_short_keeps_what_was_not_struck():
    short = "The founder sells candles at weekend markets. Buyers ask for refills there. " + OVERREACH
    writer = Writer(_answer(short_answer=short), RuntimeError("down"))
    parts, record = _added(writer, Check(OVERREACH))
    assert parts["short_answer"] == "The founder sells candles at weekend markets. Buyers ask for refills there."


def test_an_unread_rewrite_is_not_shipped_and_the_second_reading_cuts_every_part():
    class SecondFails(Check):
        def __call__(self, *, system: str, user: str) -> dict:
            if self.asked:
                self.asked.append("second")
                raise RuntimeError("timed out")
            return super().__call__(system=system, user=user)

    writer = Writer(_answer(customers=f"{WORDS} {OVERREACH}"), _rewrite(customers=f"{WORDS} {HONEST}"))
    parts, record = _added(writer, SecondFails(OVERREACH))
    assert parts["customers"] == WORDS and record["rewrite"]["restored"] == ["customers"]
    assert record["recheck"]["ok"] is False
    # A sentence the second reading strikes in a part that was not rewritten goes too.
    late = "Two rivals at the market have closed this year, as the notes record of both stalls."
    writer = Writer(_answer(customers=f"{WORDS} {OVERREACH}", competition=f"{WORDS} {late}"),
                    _rewrite(customers=f"{WORDS} {HONEST}"))

    class SecondStrikes(Check):
        def __call__(self, *, system: str, user: str) -> dict:
            self.quotes = (OVERREACH,) if not self.asked else (late,)
            return super().__call__(system=system, user=user)

    parts, record = _added(writer, SecondStrikes())
    assert late not in parts["competition"] and HONEST in parts["customers"] and record["removed"] == 1


def test_of_two_struck_parts_one_rewrite_may_stand_and_the_other_be_refused():
    other = "Every stall at the market sells out by noon each Saturday, the founder said."
    writer = Writer(_answer(customers=f"{WORDS} {OVERREACH}", size=f"{WORDS} {other}"),
                    _rewrite(customers=f"{WORDS} {HONEST}", size=f"{WORDS} About 4,700 stalls sell out."))
    check = Check(OVERREACH, other)
    parts, record = _added(writer, check)
    assert record["rewrite"]["accepted"] == ["customers"] and "size" in record["rewrite"]["refused"]
    assert HONEST in parts["customers"] and parts["size"] == WORDS and "4,700" not in parts["size"]
    asked = writer.calls[1]
    assert set(asked["your_text"]) == {"customers", "size"} and "competition" in asked["other_parts"]


def test_a_check_that_breaks_leaves_the_author_out_and_never_the_report():
    class Broken(Check):
        def __call__(self, *, system: str, user: str) -> dict:
            raise ValueError("unreadable")

    report = Report(type="example", result=_context(), sections=None)
    import packs.market_research_next.audit as audit
    original = audit.read_against
    try:
        audit.read_against = lambda *a, **k: (_ for _ in ()).throw(KeyError("broken"))
        after = author.added(report, Writer(_answer()), Broken())
    finally:
        audit.read_against = original
    assert after.result[author.KEY]["data"]["available"] is False
    assert after.execution[author.KEY]["check_failed"] == "KeyError"


def test_a_part_goes_back_to_its_first_text_only_where_that_is_cut_the_same_way_and_still_stands():
    # Re-check of the review, 2026-12-12: the first text was judged by the first reading's
    # cuts alone, then cut by both, and dropped where the rewrite would have stood.
    a = "The business grooms dogs from a van that parks outside the owner's home on a set day each fortnight."
    s = "Every owner on the founder's list has already booked a second groom for next month."
    u = "Owners in the area say on local forums that they would pay more to avoid the drive."
    extra = ("The notes record two rivals with vans nearby, and neither says how often it visits, so how "
             "often owners would book is not known yet.")
    n1, n2 = "The founder has a waiting list of forty owners.", "Most owners want a groom every two weeks."
    writer = Writer(_answer(customers=f"{a} {s} {u}"), _rewrite(customers=f"{a} {u} {extra} {n1} {n2}"))

    class Readings(Check):
        def __call__(self, *, system: str, user: str) -> dict:
            self.quotes = (s,) if not self.asked else (u, n1, n2)
            return super().__call__(system=system, user=user)

    parts, record = _added(writer, Readings())
    assert record["rewrite"]["restored"] == [] and "parts_dropped" not in record
    assert parts["customers"] == f"{a} {extra}"
