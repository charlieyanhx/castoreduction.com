"""The report's last check removes a sentence it cannot stand behind, and nothing else."""
from __future__ import annotations

from packs.market_research_next import audit
from treadle.run import Report

FOUNDER = "Maybe a dozen of my regulars said they would follow me. I charge $50 a visit."
WRONG = "The founder has twelve committed customers who signed up for weekly visits."
RIGHT = "About a dozen regulars said they might follow, which is intent and not a booking."
INVENTED = "The largest rival, Northgate Services, charges $64 a visit and holds 900 reviews."


def _result() -> dict:
    return {"prep": {"venture": {"customer_inputs": {"description": FOUNDER, "note": WRONG}}},
            "customer_voice": {"title": "Customers", "narrative": f"{RIGHT} {WRONG}",
                               "findings": [INVENTED, RIGHT], "assumptions": [],
                               "uncertainties": [], "metrics": {}, "data": {}},
            "positioning": {"title": "Positioning", "narrative": RIGHT, "findings": [],
                            "assumptions": [], "uncertainties": [], "metrics": {},
                            "data": {"rows": [{"label": "Service", "evidence": WRONG,
                                               "url": "https://example.test/a-long-address-that-is-not-prose"}]}}}


class Reader:
    def __init__(self, *rounds):
        self.rounds, self.asked = list(rounds), []

    def __call__(self, *, system: str, user: str) -> dict:
        self.asked.append(user)
        answer = self.rounds.pop(0) if self.rounds else {"strike": []}
        if isinstance(answer, Exception):
            raise answer
        return answer


def _strike(*quotes):
    return {"strike": [{"quote": q, "kind": "founder", "why": "not what the founder said"} for q in quotes]}


def test_a_struck_sentence_is_removed_and_the_rest_stands():
    cleaned, record = audit.clean(_result(), Reader(_strike(WRONG, INVENTED)))
    assert cleaned["customer_voice"]["narrative"] == RIGHT
    assert cleaned["customer_voice"]["findings"] == [RIGHT]
    # The same sentence as a note beside a sourced record is emptied; the record stays.
    assert cleaned["positioning"]["data"]["rows"][0] == {
        "label": "Service", "evidence": "", "url": "https://example.test/a-long-address-that-is-not-prose"}
    assert record["removed"] == 3 and record["passes"] == 2          # the second round found nothing


def test_a_sentence_that_is_the_whole_of_its_field_stays_and_is_recorded():
    result = _result()
    result["positioning"]["narrative"] = INVENTED
    cleaned, record = audit.clean(result, Reader(_strike(INVENTED)))
    assert cleaned["positioning"]["narrative"] == INVENTED          # a section is not left with no text
    assert record["unresolved"] == 1 and record["remaining"] == [INVENTED]


def test_the_founders_own_answers_are_never_touched():
    before = _result()
    cleaned, _ = audit.clean(before, Reader(_strike(WRONG)))
    assert cleaned["prep"] == before["prep"]
    assert WRONG in before["customer_voice"]["narrative"]          # the input is not mutated


def test_a_quote_that_is_not_in_the_report_removes_nothing():
    cleaned, record = audit.clean(_result(), Reader(_strike("A sentence the report never contained at all.")))
    assert cleaned == _result() and record["removed"] == 0


def test_the_reader_is_given_the_answers_and_only_the_reports_prose():
    reader = Reader()
    audit.clean(_result(), reader)
    assert FOUNDER in reader.asked[0] and RIGHT in reader.asked[0]
    assert "a-long-address-that-is-not-prose" not in reader.asked[0].split('"text"')[1]


def test_a_failed_request_leaves_the_report_as_it_was():
    report = Report(type="t", result=_result(), sections=None)
    after = audit.cleaned(report, Reader(RuntimeError("down")))
    assert after.result == report.result and after.execution["audit"]["removed"] == 0
    assert after.execution["audit"]["ok"] is False
    assert audit.cleaned(report, None) is report


def test_what_was_struck_is_kept_with_the_run():
    report = Report(type="t", result=_result(), sections=None)
    after = audit.cleaned(report, Reader(_strike(INVENTED)))
    assert after.execution["audit"]["struck"][0]["quote"] == INVENTED
    assert INVENTED not in str(after.result["customer_voice"])


def test_a_customer_run_gets_the_last_check(monkeypatch):
    # The composing pass was once left out of every customer run by the same wiring.
    import pytest
    import packs.market_research_next.customer_pipeline as pipeline

    seen = {}

    def capture(report, model):
        seen["model"] = model
        raise RuntimeError("stop at the last check")

    monkeypatch.setattr(pipeline, "validate_customer_pipeline_config", lambda: None)
    monkeypatch.setattr(pipeline, "build_report_type", lambda **kwargs: object())
    monkeypatch.setattr(pipeline, "register", lambda pack: None)
    monkeypatch.setattr(pipeline, "run_report", lambda *a, **k: Report(type="t", result={}, sections=None))
    monkeypatch.setattr(pipeline.audit, "cleaned", capture)
    monkeypatch.setenv("TREADLE_PREP_MODEL", "claude-opus-5-5")
    with pytest.raises(RuntimeError, match="stop at the last check"):
        pipeline.run_customer_pipeline("A van that cleans windows in a market town.")
    assert seen["model"] is not None


def test_the_second_reading_is_of_the_whole_report_at_once():
    reader = Reader()
    audit.clean(_result(), reader)
    # One section per part here, so the first reading is one request and so is the second:
    # what matters is that the second holds every section together.
    assert len(reader.asked) == 2 and "## Customers" in reader.asked[1] and "## Positioning" in reader.asked[1]


def test_a_reading_that_removes_nothing_does_not_stop_the_whole_reading():
    cleaned, record = audit.clean(_result(), Reader({"strike": []}, _strike(INVENTED)))
    assert INVENTED not in str(cleaned["customer_voice"]) and record["passes"] == 3


def test_a_statement_row_struck_whole_goes_with_its_statement():
    result = _result()
    result["positioning"]["data"]["rows"] = [{"label": "Service", "evidence": WRONG},
                                             {"label": "Price", "evidence": RIGHT}]
    cleaned, record = audit.clean(result, Reader(_strike(WRONG)))
    assert [r["label"] for r in cleaned["positioning"]["data"]["rows"]] == ["Price"]
    assert record["unresolved"] == 0
    # The only row of a table stays: a table is not emptied.
    result["positioning"]["data"]["rows"] = [{"label": "Service", "evidence": WRONG}]
    alone, record = audit.clean(result, Reader(_strike(WRONG)))
    assert len(alone["positioning"]["data"]["rows"]) == 1 and record["unresolved"] == 1


# --- review 2026-12-06
ASSUMED = "Assumed for illustration: a steady climb to the stated capacity by the third year."


def test_a_row_of_figures_never_goes_when_its_note_is_struck():
    # A struck "basis" took years 2 and 3 out of a revenue table; a struck note took a rival
    # with a source out of the price table.
    result = _result()
    result["revenue"] = {"title": "Revenue", "narrative": RIGHT, "data": {}, "metrics": {"years": [
        {"year": 1, "units": 100, "revenue": 5000, "basis": "The founder's own first-year figure, as stated."},
        {"year": 2, "units": 200, "revenue": 10000, "basis": ASSUMED},
        {"year": 3, "units": 300, "revenue": 15000, "basis": ASSUMED}]}}
    result["pricing"] = {"title": "Pricing", "narrative": RIGHT, "metrics": {}, "data": {"competitors": [
        {"competitor": "A", "url": "https://example.test/a", "notes": INVENTED},
        {"competitor": "B", "url": "https://example.test/b", "notes": RIGHT}]}}
    result["five_forces"] = {"title": "Forces", "narrative": RIGHT, "metrics": {}, "data": {"subfactors": [
        {"factor": "Rivalry", "rating": "High", "justification": INVENTED},
        {"factor": "Entry", "rating": "Low", "justification": RIGHT}]}}
    reader = Reader(_strike(ASSUMED, INVENTED))
    cleaned, record = audit.clean(result, reader)
    # A table of figures keeps every row and every note: where no worked-out plan took its
    # place a writer's note sits there, so it is read, and a struck one is counted as left in.
    assert cleaned["revenue"]["metrics"] == result["revenue"]["metrics"] and ASSUMED in reader.asked[0]
    # A record the research found stays, and its struck note is emptied.
    assert cleaned["pricing"]["data"]["competitors"] == [
        {"competitor": "A", "url": "https://example.test/a", "notes": ""},
        {"competitor": "B", "url": "https://example.test/b", "notes": RIGHT}]
    # A rated row stays whole: its reason cannot be emptied, so it is counted as left in.
    assert [r["justification"] for r in cleaned["five_forces"]["data"]["subfactors"]] == [INVENTED, RIGHT]
    assert record["unresolved"] == 2 and sorted(record["remaining"]) == sorted([INVENTED, ASSUMED])


def test_a_reading_that_failed_is_recorded_as_one_and_not_as_a_clean_reading():
    _, clean = audit.clean(_result(), Reader())
    assert clean["ok"] is True and clean["failed_requests"] == 0
    for bad in (RuntimeError("down"), "not an object", {"strike": "all"}):
        _, record = audit.clean(_result(), Reader(bad))
        assert record["ok"] is False and record["failed_requests"] == 1, bad
    report = Report(type="t", result=_result(), sections=None)

    def broken(**_):
        raise RuntimeError("down")

    assert audit.cleaned(report, broken).execution["audit"]["ok"] is False


def test_what_is_still_in_the_report_is_counted_from_the_report_across_every_reading():
    # Each reading leaves one sentence it could not remove: both are counted, not the last.
    result = _result()
    result["positioning"]["narrative"] = INVENTED
    result["customer_voice"]["narrative"] = WRONG
    _, record = audit.clean(result, Reader(_strike(INVENTED), _strike(WRONG)))
    assert record["unresolved"] == 2 and sorted(record["remaining"]) == sorted([INVENTED, WRONG])


def test_a_companys_name_ends_a_sentence_and_the_next_one_can_be_struck_alone():
    result = _result()
    result["customer_voice"]["narrative"] = f"The nearest rival is Northgate Services Ltd. {WRONG} {RIGHT}"
    cleaned, _ = audit.clean(result, Reader(_strike(WRONG)))
    assert cleaned["customer_voice"]["narrative"] == f"The nearest rival is Northgate Services Ltd. {RIGHT}"


def test_a_request_that_hangs_is_given_up_on_and_said_to_have_failed():
    import threading
    import time
    release = threading.Event()

    def hangs(**_):
        release.wait(10)
        return _strike(INVENTED)

    failed, started = [], time.monotonic()
    try:
        # The reading's own limit, not the check between readings: one reading, already late.
        found = audit.find(_result(), hangs, failed=failed, stop_at=time.monotonic())
    finally:
        release.set()
    assert found == [] and failed == ["out of time before every reading"]
    assert time.monotonic() - started < 5                       # it did not wait the request out
    assert audit.find(_result(), lambda **_: _strike(INVENTED), failed=failed, stop_at=time.monotonic() + 30)


def test_a_company_name_inside_a_sentence_does_not_end_it():
    whole = "Northgate Services Ltd. is the largest rival in the town, with 900 reviews online."
    result = _result()
    result["customer_voice"]["narrative"] = f"{RIGHT} {whole}"
    cleaned, _ = audit.clean(result, Reader(_strike(whole)))
    assert cleaned["customer_voice"]["narrative"] == RIGHT            # no "Northgate Services Ltd." left behind


def test_the_verdicts_sentences_are_counted_once_and_only_the_verdicts():
    result = _result()
    result["composition"] = {"title": "Verdict", "narrative": f"{RIGHT} {WRONG}", "data": {
        "short_answer": f"{RIGHT} {WRONG}", "rationale": RIGHT, "first_90_days": {"weeks": INVENTED + " " + RIGHT}}}
    _, record = audit.clean(result, Reader(_strike(WRONG, INVENTED)))
    assert record["verdict_sentences_removed"] == 1        # the short answer's, once; the plan's is not the verdict's


def test_a_withheld_check_records_that_nothing_was_removed(monkeypatch):
    report = Report(type="t", result=_result(), sections=None)
    monkeypatch.setattr(audit, "_prints", lambda r: r.result == report.result)     # any cut breaks the print
    after = audit.cleaned(report, Reader(_strike(INVENTED)))
    record = after.execution["audit"]
    assert after.result == report.result and record["withheld"] and record["removed"] == 0
    assert record["remaining"] == [INVENTED]


def test_sentences_taken_out_of_the_verdict_are_counted():
    result = _result()
    result["composition"] = {"title": "Verdict", "data": {"rationale": f"{RIGHT} {WRONG}", "figures_to_check": []}}
    cleaned, record = audit.clean(result, Reader(_strike(WRONG)))
    assert cleaned["composition"]["data"]["rationale"] == RIGHT and record["verdict_sentences_removed"] == 1


def test_an_abbreviation_does_not_end_a_sentence_so_no_fragment_is_left():
    whole = "We have approx. 15 regulars who would follow the founder to a new shop."
    result = _result()
    result["customer_voice"]["narrative"] = f"{RIGHT} {whole} Rivals are few in the town."
    cleaned, _ = audit.clean(result, Reader(_strike(whole)))
    assert cleaned["customer_voice"]["narrative"] == f"{RIGHT} Rivals are few in the town."


def test_the_composing_pass_own_list_of_figures_to_check_is_never_read_or_cut():
    item = "The pricing section gives $24 a visit while the figures table gives $28 a visit."
    result = _result()
    result["composition"] = {"title": "Verdict", "data": {"figures_to_check": [item, RIGHT], "rationale": RIGHT}}
    reader = Reader(_strike(item))
    cleaned, _ = audit.clean(result, reader)
    assert cleaned["composition"]["data"]["figures_to_check"] == [item, RIGHT]
    assert item not in reader.asked[0]


def test_a_sentence_broken_at_a_full_stop_inside_it_goes_whole():
    for whole in ("It is the No. 1 provider in the town with 900 reviews online.",
                  "Owner J. Smith charges £40 a visit and holds 900 reviews online.",
                  "The rival is open Mon. to Fri. and holds 900 reviews across two sites."):
        result = _result()
        result["customer_voice"]["narrative"] = f"{RIGHT} {whole} Rivals are few in the town."
        cleaned, record = audit.clean(result, Reader(_strike(whole)))
        assert cleaned["customer_voice"]["narrative"] == f"{RIGHT} Rivals are few in the town.", whole


# --- found by the first real run with one author, 2026-12-08: the check told a section
# "the evidence gives no price" for a rival whose 26 published prices the run had stored.
# They were held inside the rival's record, and only a record's own lines were shown.
def test_a_record_with_a_source_is_shown_whole_with_the_records_inside_it():
    result = {**_result(), "pricing": {"title": "Pricing", "narrative": "", "data": {"competitors": [
        {"competitor": "Harbour Swim", "url": "https://example.test/prices", "confidence": "medium",
         "tiers": [{"name": "Quayside pool - 1 group lesson", "price": 21.0, "currency": "GBP", "unit": "per lesson"},
                   {"name": "Block of ten private lessons", "price": 480.0, "currency": "GBP", "unit": "per block"}]},
        {"competitor": "No Prices Found Ltd", "url": None, "tiers": []}]}}}
    lines = audit.evidence(result)
    group = [l for l in lines if "Quayside pool" in l]
    assert len(group) == 1 and "21.0" in group[0] and "Harbour Swim" in group[0]     # the price, and whose it is
    assert any("480.0" in l and "Harbour Swim" in l for l in lines)
    # A record with no source of its own, under no record that has one, is still not evidence.
    loose = {**_result(), "pricing": {"title": "Pricing", "data": {"guesses": [{"name": "A guess", "price": 99.0}]}}}
    assert not any("99.0" in l for l in audit.evidence(loose))


# --- and from the same run: a text written from the notes is read against those notes. Read
# against the short list of evidence instead, six true sentences were struck from the author.
BRIEF = {"founder_answers": {"description": FOUNDER},
         "notes": {"pricing": {"narrative": "Harbour Swim charges 21 a lesson.", "data": {"farther_away": 22}}}}
BODY = {"title": "The report", "narrative": "", "data": {"available": True, "parts": {
    "competition": f"{RIGHT} {INVENTED} The exhibit lists 22 places farther away from the pool than the founder's own."}}}


def test_a_text_is_held_to_the_brief_it_was_written_from():
    reader = Reader({"strike": [{"quote": INVENTED, "kind": "unsourced", "why": "not in the notes"}]})
    body, record = audit.held_to_brief(BODY, BRIEF, reader)
    assert INVENTED not in body["data"]["parts"]["competition"] and RIGHT in body["data"]["parts"]["competition"]
    assert record["removed"] == 1 and record["ok"] and record["struck"][0]["kind"] == "unsourced"
    assert BODY["data"]["parts"]["competition"].count(INVENTED) == 1          # the text handed in is not changed
    # One reading, of the whole text, beside exactly what its writer was given.
    assert len(reader.asked) == 1
    import json
    asked = json.loads(reader.asked[0])
    assert asked["notes"] == BRIEF["notes"] and asked["founder_answers"] == BRIEF["founder_answers"]
    assert INVENTED in asked["text"] and "evidence" not in asked


def test_a_reading_of_the_written_text_that_fails_leaves_it_whole_and_says_so():
    body, record = audit.held_to_brief(BODY, BRIEF, Reader(RuntimeError("down")))
    assert body == BODY and record["removed"] == 0 and record["ok"] is False
