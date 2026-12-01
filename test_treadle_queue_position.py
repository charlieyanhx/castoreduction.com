"""A queued report says how many are ahead of it (2026-11-19 load check).

Reports ran one at a time server-wide, so at a launch moment the thirtieth tester waits
hours behind a page that only said "queued". The count is of reports waiting or running
that were submitted earlier; it names no one.
"""
from __future__ import annotations

import os
import tempfile
import time
from unittest.mock import patch

import pytest


@pytest.fixture
def jobs_db():
    with patch.dict(os.environ, {"JOBS_DB_PATH": os.path.join(tempfile.mkdtemp(), "q.sqlite")}):
        import jobs
        jobs._reset_for_tests()
        yield jobs
        jobs._reset_for_tests()


def test_the_count_is_of_earlier_reports_still_waiting_or_running(jobs_db):
    first = jobs_db.create("plan", {}, owner_id="a")
    second = jobs_db.create("plan", {}, owner_id="b")
    third = jobs_db.create("plan", {}, owner_id="c")
    jobs_db.update(first, state="running")
    assert jobs_db.ahead_of(third) == 2
    assert jobs_db.ahead_of(second) == 1
    jobs_db.update(first, state="complete")
    assert jobs_db.ahead_of(third) == 1


def test_the_page_shows_the_count_and_a_rough_wait():
    page = open(os.path.join(os.path.dirname(__file__), "web", "progress.html"), encoding="utf-8").read()
    assert "queue_ahead" in page and "ahead of yours" in page


def test_a_waiting_job_reports_its_queue_and_a_finished_one_does_not(jobs_db):
    from fastapi.testclient import TestClient

    import api
    c = TestClient(api.app)
    owner = c.get("/auth/me").json()["owner"]
    jobs_db.update(jobs_db.create("plan", {}, owner_id="someone-else"), state="running")
    mine = jobs_db.create("plan", {"description": "x"}, owner_id=owner)
    assert c.get(f"/jobs/{mine}").json()["queue_ahead"] == 1
    jobs_db.update(mine, state="complete")
    assert "queue_ahead" not in c.get(f"/jobs/{mine}").json()


def test_with_several_slots_the_runs_alongside_are_not_ahead(jobs_db):
    """CASTOR_MAX_RUNS=N lets N reports run at once (2026-11-19), so the first N - 1
    earlier reports are not in front of this one. Never below zero."""
    ids = [jobs_db.create("plan", {}, owner_id=f"o{i}") for i in range(4)]
    jobs_db.update(ids[0], state="running")
    jobs_db.update(ids[1], state="running")
    for raw, want in ((None, [0, 1, 2, 3]), ("2", [0, 0, 1, 2]), ("3", [0, 0, 0, 1]),
                      ("10", [0, 0, 0, 0]), ("nonsense", [0, 1, 2, 3])):
        env = {} if raw is None else {"CASTOR_MAX_RUNS": raw}
        with patch.dict(os.environ, env):
            if raw is None:
                os.environ.pop("CASTOR_MAX_RUNS", None)
            assert [jobs_db.ahead_of(j) for j in ids] == want, raw
