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
    assert record["removed"] == 2 and record["passes"] == 2          # the second round found nothing


def test_a_sentence_that_is_the_whole_of_its_field_stays_and_is_recorded():
    cleaned, record = audit.clean(_result(), Reader(_strike(WRONG)))
    assert cleaned["positioning"]["data"]["rows"][0]["evidence"] == WRONG
    assert record["unresolved"] == 1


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


def test_a_table_row_whose_statement_is_struck_whole_goes_with_it():
    result = _result()
    result["positioning"]["data"]["rows"].append({"label": "Price", "evidence": RIGHT})
    cleaned, record = audit.clean(result, Reader(_strike(WRONG)))
    assert [r["label"] for r in cleaned["positioning"]["data"]["rows"]] == ["Price"]
    assert record["unresolved"] == 0
    # The only row of a table stays: a table is not emptied.
    alone, record = audit.clean(_result(), Reader(_strike(WRONG)))
    assert len(alone["positioning"]["data"]["rows"]) == 1 and record["unresolved"] == 1
