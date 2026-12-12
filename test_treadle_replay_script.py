"""The free replay (scripts/treadle_replay.py): every model call answered from a file, an
unanswered one written out as the exact message, and blind readers' quotes checked against
the version they name. No paid call is made by any of it. Every text here is made up."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "treadle_replay", Path(__file__).resolve().parent / "scripts" / "treadle_replay.py")
replay = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(replay)


def test_an_unanswered_call_is_written_out_once_and_an_answered_one_is_served(tmp_path):
    model = replay.FileModel(tmp_path)
    with pytest.raises(LookupError):
        model(system="Write the body.", user='{"notes": 1}')
    with pytest.raises(LookupError):
        model(system="Write the body.", user='{"notes": 1}')
    key = replay.FileModel.key("Write the body.", '{"notes": 1}')
    assert model.waiting == [key]
    assert (tmp_path / "asks" / f"{key}.system.txt").read_text() == "Write the body."
    assert json.loads((tmp_path / "asks" / f"{key}.user.json").read_text()) == {"notes": 1}
    (tmp_path / "answers").mkdir()
    (tmp_path / "answers" / f"{key}.json").write_text('{"parts": {}}')
    assert replay.FileModel(tmp_path)(system="Write the body.", user='{"notes": 1}') == {"parts": {}}
    assert replay.FileModel.model_name == "replay:in-session"


def test_the_tally_counts_by_version_and_sets_aside_a_quote_not_in_the_version_named(tmp_path):
    job = tmp_path / "job"
    here = job / "blind" / "reader1"
    here.mkdir(parents=True)
    (here / "A.txt").write_text("The founder sells candles at markets. Every buyer returns weekly.")
    (here / "B.txt").write_text("The founder sells candles at markets.")
    (job / "blind-key.json").write_text(json.dumps({"reader1": {"A": "old", "B": "new"}}))
    (here / "answer.json").write_text(json.dumps({
        "prefer": "B",
        "unsupported_claims": [{"version": "A", "quote": "Every buyer returns weekly."},
                               {"version": "B", "quote": "Every buyer returns weekly."}],
        "filler_paragraphs": {"A": 2, "B": 0}}))
    counts = replay.tally(tmp_path, "job")
    assert counts["prefer"] == {"old": 0, "new": 1, "none": 0}
    assert counts["old"] == {"unsupported_claims": 1, "filler_paragraphs": 2}
    assert counts["new"] == {"filler_paragraphs": 0} and counts["quotes_set_aside"] == 1
