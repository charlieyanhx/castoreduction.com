"""A run keeps what a diagnosis needs: a section's own output, the stack of one that was
stopped, and the message of an error whose class name is all the record may hold."""
from __future__ import annotations

import json
import time

import pytest

from treadle import run_files
from treadle.core.section import Section
from treadle.isolated import ManagedCall
from treadle.workflow import _bounded_work


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setenv("CASTOR_TRANSCRIPT_DIR", str(tmp_path))
    folder = run_files.begin("job-123")
    yield folder
    run_files.end()


def _wait(call, seconds=8):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        receipt = call.poll()
        if receipt is not None:
            return receipt
        time.sleep(0.02)
    raise AssertionError("no receipt")


def _logs(folder):
    return {p.name: p.read_text(encoding="utf-8", errors="replace") for p in folder.glob("*.log")}


def _speaks():
    import sys
    print("counted 12 rivals on the map", file=sys.stderr)
    print("and wrote them to standard output")
    return {"ok": True}


def test_a_run_has_a_folder_of_its_own_beside_its_transcript(run, tmp_path):
    assert run == tmp_path / "job-123" and run.is_dir()
    assert run_files.current() == run and run_files.run_id() == "job-123"


def test_a_section_process_leaves_what_it_printed_in_the_runs_folder(run):
    call = ManagedCall.start(_speaks, deadline=time.monotonic() + 8, model_calls=1, tool_calls=1,
                             label="r0-competitor_count")
    try:
        assert _wait(call).status == "ok"
    finally:
        call.close()
    (name, text), = _logs(run).items()
    assert name.startswith("r0-competitor_count.") and "counted 12 rivals" in text and "standard output" in text


def test_an_error_in_a_section_process_is_kept_once_by_the_process_that_ran_it(run):
    def fails(context):
        raise ValueError("no price on the page")

    call = ManagedCall.start(_bounded_work, args=(Section("pricing", fails), {}, frozenset(), None, None, ()),
                             deadline=time.monotonic() + 8, model_calls=1, tool_calls=1, label="r0-pricing")
    try:
        receipt = _wait(call)
    finally:
        call.close()
    assert receipt.value["verdict"]["reason"] == "RuntimeError: producer raised ValueError"
    (kept,) = [json.loads(line) for line in (run / "errors.jsonl").read_text().splitlines()]
    assert kept["type"] == "ValueError" and kept["message"] == "no price on the page" and "fails" in kept["traceback"]


def test_a_section_that_says_nothing_leaves_no_file(run):
    call = ManagedCall.start(lambda: {"ok": True}, deadline=time.monotonic() + 8, model_calls=1, tool_calls=1,
                             label="r0-quiet")
    try:
        assert _wait(call).status == "ok"
    finally:
        call.close()
    assert _logs(run) == {}


def test_with_no_run_in_hand_nothing_is_written_anywhere(tmp_path, monkeypatch):
    monkeypatch.setenv("CASTOR_TRANSCRIPT_DIR", str(tmp_path))
    call = ManagedCall.start(_speaks, deadline=time.monotonic() + 8, model_calls=1, tool_calls=1, label="r0-x")
    try:
        assert _wait(call).status == "ok"
    finally:
        call.close()
    assert list(tmp_path.rglob("*.log")) == [] and run_files.append("x.jsonl", {"a": 1}) is False


def test_a_process_that_is_stopped_leaves_where_it_was(run):
    def stuck_reading_a_page():
        while True:
            time.sleep(10)

    started = time.monotonic()
    call = ManagedCall.start(stuck_reading_a_page, deadline=time.monotonic() + 0.6, model_calls=1, tool_calls=1,
                             label="r0-site_map")
    try:
        receipt = _wait(call)
    finally:
        call.close()
    assert receipt.status == "timeout" and receipt.error == "DeadlineExceeded"
    assert time.monotonic() - started < 2                         # still stopped as fast as before
    text = next(iter(_logs(run).values()))
    assert "stuck_reading_a_page" in text and "most recent call first" in text    # where it was when stopped


def test_a_producers_error_keeps_its_message_in_the_folder_and_only_its_class_in_the_record(run):
    def fails(context):
        raise ValueError("price table had no rows for 'guest night'")

    out = _bounded_work(Section("pricing", fails), {}, frozenset(), None, None, ())
    # The record a customer's page may be built from says the class, as before.
    assert "ValueError" in out["verdict"]["reason"] and "guest night" not in json.dumps(out)
    kept = [json.loads(line) for line in (run / "errors.jsonl").read_text().splitlines()]
    assert kept[0]["where"] == "section pricing" and kept[0]["type"] == "ValueError"
    assert "no rows for 'guest night'" in kept[0]["message"] and "in fails" in kept[0]["traceback"]


def test_key_shaped_strings_are_taken_out_of_what_is_kept(run):
    # Made up, and put together here so no scanner takes them for the real thing. Built
    # before the raise: a stack quotes the line that raised.
    said = ("401 for key " + "AIza" + "Sy" + "x" * 24 + " and " + "sk-ant-" + "api03-" + "y" * 20
            + ", Authorization: Bearer abcdef1234567890xyz")
    try:
        raise RuntimeError(said)
    except RuntimeError as exc:
        run_files.note_exception("probe", exc)
    text = (run / "errors.jsonl").read_text()
    assert "AIzaSy" not in text and "sk-ant" not in text and "abcdef1234567890xyz" not in text
    assert "401 for key" in text


def test_a_run_that_has_ended_takes_nothing_more_and_its_folder_can_be_removed(run):
    assert run_files.append("notes.jsonl", {"step": "audit", "removed": 3}) is True
    run_files.end()
    assert run_files.current() is None and run_files.append("notes.jsonl", {"late": True}) is False
    assert json.loads((run / "notes.jsonl").read_text())["removed"] == 3
    run_files.remove("job-123")
    assert not run.exists()


def test_a_job_opens_and_closes_its_folder_with_its_transcript(tmp_path, monkeypatch):
    from treadle import jobs
    monkeypatch.setenv("CASTOR_TRANSCRIPT_DIR", str(tmp_path))
    handle = jobs._attach_transcript("job-456")
    try:
        assert run_files.current() == tmp_path / "job-456"
        assert run_files.worker_env() == {"TREADLE_RUN_DIR": str(tmp_path / "job-456"), "TREADLE_RUN_ID": "job-456"}
    finally:
        jobs._detach_transcript(handle)
    assert run_files.current() is None and run_files.worker_env() == {}
