"""Several customer reports at once, each in a process of its own (2026-11-19).

Reports ran one at a time server-wide, because one process holds one LEDGER, one hook BUS
and one provenance.reset(), and two runs on two threads mixed each other's records (audit
criticals #2/#3). At five to seven minutes a report, thirty testers starting together left
the last waiting about three hours. CASTOR_MAX_RUNS now lets N Treadle customer runs go at
once, each in a child process whose globals are its own; unset, nothing changes.

What these pin:
  * unset, the second run waits for the first, in process or isolated;
  * with CASTOR_MAX_RUNS=2, two runs really overlap, and each run's ledger events,
    transcript, checkpoints and result stay its own;
  * in-process (legacy) runs stay one at a time whatever the setting;
  * a child that raises, crashes, overruns or loses its parent ends cleanly, and the
    route still marks the job errored, refunds the credit or the free run, and frees the
    owner's slot.

The fake runs below are module functions because the child imports its target by name:
a patch in the test process would not reach it. No model is called.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

import pytest

ROOT = Path(__file__).resolve().parent
HERE = Path(__file__).stem


# ------------------------------------------------------------ what the children run

def _fake_run(marker: str, rendezvous: str, partner: str, progress=None) -> dict:
    """A run that records into this interpreter's LEDGER, and that cannot finish unless
    its partner is running at the same moment: serialized, it times out."""
    from treadle.persistence.ledger import LEDGER

    LEDGER.start()        # what provenance.reset() does: it would clear a shared ledger
    for i in range(5):
        LEDGER.record_step(f"{marker}-{i}")
        progress({"marker": marker, "i": i})
        time.sleep(0.02)
    Path(rendezvous, marker).touch()
    deadline = time.time() + 30
    while not Path(rendezvous, partner).exists():
        if time.time() > deadline:
            raise TimeoutError("the other run never ran alongside this one")
        time.sleep(0.02)
    for i in range(5, 10):
        LEDGER.record_step(f"{marker}-{i}")
        progress({"marker": marker, "i": i})
        time.sleep(0.02)
    events = LEDGER.events()
    return {"marker": marker, "pid": os.getpid(),
            "steps": [e["name"] for e in events if e.get("layer") == "step"],
            "run_ids": sorted({e.get("run_id", "") for e in events})}


def _fake_raise(progress=None, **_):
    raise ValueError("boom")


def _fake_crash(progress=None, **_):
    os._exit(9)


def _fake_sleep(pidfile: str, progress=None) -> None:
    Path(pidfile).write_text(str(os.getpid()))
    time.sleep(120)


def _customer_crash(description, progress=None, **_):
    os._exit(1)


def _customer_failed(description, progress=None, **_):
    from packs.market_research_next.customer_pipeline import CustomerPipelineIncomplete
    raise CustomerPipelineIncomplete({"_pipeline": "treadle", "_treadle_status": "failed"})


def _customer_partial(description, progress=None, **_):
    from packs.market_research_next.customer_pipeline import CustomerPipelineIncomplete
    partial = {"_pipeline": "treadle", "_treadle_status": "incomplete",
               "profile": {"name": "partial"}}
    progress(partial)
    raise CustomerPipelineIncomplete(partial)


def _customer_complete(description, intake=None, report_style=None, geo=None,
                       progress=None):
    progress({"_pipeline": "treadle", "_treadle_status": "running"})
    return {"_pipeline": "treadle", "_treadle_status": "complete",
            "profile": {"name": description[:20]}, "geo": geo, "style": report_style,
            "pid": os.getpid()}


# ------------------------------------------------------------------- fixtures

class _Env:
    """A temp jobs DB and transcript dir, and CASTOR_MAX_RUNS as given (None = unset)."""

    KEYS = ("JOBS_DB_PATH", "CASTOR_TRANSCRIPT_DIR", "CASTOR_MAX_RUNS")

    def __init__(self, max_runs: str | None):
        self.max_runs = max_runs

    def __enter__(self):
        self._d = tempfile.TemporaryDirectory()
        self._prev = {k: os.environ.get(k) for k in self.KEYS}
        os.environ["JOBS_DB_PATH"] = str(Path(self._d.name) / "jobs.sqlite")
        os.environ["CASTOR_TRANSCRIPT_DIR"] = self._d.name
        if self.max_runs is None:
            os.environ.pop("CASTOR_MAX_RUNS", None)
        else:
            os.environ["CASTOR_MAX_RUNS"] = self.max_runs
        import jobs
        jobs._reset_for_tests()
        return Path(self._d.name)

    def __exit__(self, *exc):
        for k, v in self._prev.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        import jobs
        jobs._reset_for_tests()
        self._d.cleanup()


def _await(job_ids, timeout=60.0):
    import jobs
    deadline = time.time() + timeout
    while time.time() < deadline:
        rows = [jobs.get(j) or {} for j in job_ids]
        if all(r.get("state") in ("complete", "error") for r in rows):
            return rows
        time.sleep(0.05)
    raise AssertionError([(j, (jobs.get(j) or {}).get("state")) for j in job_ids])


def _blocking_pair(isolated: bool):
    """Two in-process jobs; the first holds until released. Returns what the test needs."""
    import jobs
    release = threading.Event()
    started = {"a": threading.Event(), "b": threading.Event()}

    def make(name):
        def fn():
            started[name].set()
            if name == "a":
                assert release.wait(20)
            return {"name": name}
        return fn

    a = jobs.create("plan", {}, owner_id="owner-a")
    b = jobs.create("plan", {}, owner_id="owner-b")
    jobs.run_async(a, make("a"), isolated=isolated)
    assert started["a"].wait(10)
    jobs.run_async(b, make("b"), isolated=isolated)
    return a, b, release, started


# ---------------------------------------------------------------------- tests

class UnsetMeansOneAtATime(unittest.TestCase):
    def test_the_setting_defaults_to_one_and_refuses_nonsense(self):
        import jobs
        with _Env(None):
            self.assertEqual(jobs.max_runs(), 1)
        for raw, want in (("", 1), ("abc", 1), ("0", 1), ("-3", 1), ("2", 2), ("999", 16)):
            with _Env(raw):
                self.assertEqual(jobs.max_runs(), want, raw)

    def test_the_second_run_waits_for_the_first(self):
        import jobs
        for isolated in (False, True):
            with self.subTest(isolated=isolated), _Env(None):
                a, b, release, started = _blocking_pair(isolated)
                time.sleep(0.4)
                self.assertFalse(started["b"].is_set(), "the second run started alongside")
                self.assertEqual(jobs.get(b)["state"], "pending")
                release.set()
                self.assertEqual([r["state"] for r in _await([a, b])],
                                 ["complete", "complete"])

    def test_a_route_run_stays_on_the_worker_thread(self):
        """Unset, post_plan is what it was: the in-process pipeline, not isolated."""
        with _Env(None):
            calls = _post_plan_capture(self, paid=False)
            self.assertFalse(calls["isolated"])
            calls["work"]()
            calls["in_process"].assert_called_once()


class TwoRunsAtOnceKeepTheirOwnRecords(unittest.TestCase):
    def test_two_runs_overlap_and_nothing_crosses(self):
        import jobs
        from treadle.persistence import transcript as T
        from treadle.persistence.ledger import LEDGER

        with _Env("2") as d:
            rendezvous = d / "rendezvous"
            rendezvous.mkdir()
            seen: dict[str, list] = {"red": [], "blue": []}
            ids = {}
            for marker, partner in (("red", "blue"), ("blue", "red")):
                ids[marker] = job_id = jobs.create("plan", {}, owner_id=f"owner-{marker}")

                def work(progress=None, _m=marker, _p=partner, _j=job_id):
                    from treadle.run_process import run_in_child

                    def relay(payload):
                        seen[_m].append(payload)
                        progress(payload)
                    return run_in_child(_j, f"{HERE}:_fake_run",
                                        {"marker": _m, "rendezvous": str(rendezvous),
                                         "partner": _p}, relay)
                jobs.run_async(job_id, work, isolated=True)

            rows = dict(zip(ids, _await(list(ids.values()))))
            for marker, row in rows.items():
                self.assertEqual(row["state"], "complete", row.get("error"))
                result = row["result"]
                job_id = ids[marker]
                self.assertEqual(result["marker"], marker)
                self.assertEqual(result["steps"], [f"{marker}-{i}" for i in range(10)],
                                 "the ledger lost or gained events")
                self.assertEqual(result["run_ids"], [job_id])
                self.assertNotEqual(result["pid"], os.getpid())
                self.assertEqual([p["i"] for p in seen[marker]], list(range(10)))
                self.assertTrue(all(p["marker"] == marker for p in seen[marker]))
                events = T.read_events(T.path_for(job_id))
                steps = [e["name"] for e in events if e.get("layer") == "step"]
                self.assertEqual(steps, [f"{marker}-{i}" for i in range(10)],
                                 "the transcript holds another run's events")
                self.assertEqual({e.get("run_id") for e in events}, {job_id})
            self.assertNotEqual(rows["red"]["result"]["pid"], rows["blue"]["result"]["pid"])
            self.assertNotIn(LEDGER.run_id, set(ids.values()),
                             "the parent's ledger was pointed at an isolated run")

    def test_in_process_runs_stay_one_at_a_time(self):
        import jobs
        with _Env("2"):
            a, b, release, started = _blocking_pair(isolated=False)
            time.sleep(0.4)
            self.assertFalse(started["b"].is_set(),
                             "two runs shared this process's ledger")
            release.set()
            _await([a, b])

    def test_an_isolated_run_does_not_wait_for_an_in_process_one(self):
        import jobs
        with _Env("2"):
            release = threading.Event()
            a = jobs.create("plan", {}, owner_id="owner-a")
            b = jobs.create("plan", {}, owner_id="owner-b")
            jobs.run_async(a, lambda: {"held": release.wait(20)})
            jobs.run_async(b, lambda: {"ran": True}, isolated=True)
            self.assertEqual(_await([b], timeout=10)[0]["state"], "complete")
            self.assertEqual(jobs.get(a)["state"], "running")
            release.set()
            _await([a])

    def test_the_third_run_waits_for_a_slot(self):
        import jobs
        with _Env("2"):
            release = threading.Event()
            started = []
            ids = [jobs.create("plan", {}, owner_id=f"o{i}") for i in range(3)]
            for j in ids:
                def fn(_j=j):
                    started.append(_j)
                    assert release.wait(20)
                    return {}
                jobs.run_async(j, fn, isolated=True)
            time.sleep(0.5)
            self.assertEqual(len(started), 2)
            release.set()
            _await(ids)


class AChildThatFailsEndsCleanly(unittest.TestCase):
    def test_an_exception_keeps_its_name_and_message(self):
        from treadle.run_process import ChildRunFailed, run_in_child
        with self.assertRaises(ChildRunFailed) as caught:
            run_in_child("job-raise", f"{HERE}:_fake_raise", {})
        self.assertEqual(type(caught.exception).__name__, "ValueError")
        self.assertEqual(str(caught.exception), "boom")

    def test_a_crash_is_a_failure_not_a_hang(self):
        from treadle.run_process import ChildRunFailed, run_in_child
        with self.assertRaises(ChildRunFailed) as caught:
            run_in_child("job-crash", f"{HERE}:_fake_crash", {})
        self.assertIn("code 9", str(caught.exception))

    def test_a_run_past_its_wall_clock_is_stopped(self):
        from treadle.run_process import ChildRunFailed, run_in_child
        pidfile = Path(tempfile.mkdtemp()) / "pid"
        with self.assertRaises(ChildRunFailed) as caught:
            run_in_child("job-slow", f"{HERE}:_fake_sleep", {"pidfile": str(pidfile)},
                         wall_clock_s=3)
        self.assertEqual(type(caught.exception).__name__, "TimeoutError")
        self.assertFalse(_alive(int(pidfile.read_text())))

    def test_a_child_does_not_outlive_its_server(self):
        """A restart must find the row unattended, not a run still spending in the dark."""
        pidfile = Path(tempfile.mkdtemp()) / "pid"
        server = subprocess.Popen(
            [sys.executable, "-c",
             "from treadle.run_process import run_in_child; "
             f"run_in_child('job-orphan', '{HERE}:_fake_sleep', {{'pidfile': {str(pidfile)!r}}})"],
            cwd=str(ROOT))
        try:
            deadline = time.time() + 30
            while not pidfile.exists() or not pidfile.read_text():
                self.assertLess(time.time(), deadline, "the child never started")
                time.sleep(0.05)
            child = int(pidfile.read_text())
            self.assertTrue(_alive(child))
            server.send_signal(signal.SIGKILL)
            server.wait(10)
            deadline = time.time() + 10
            while _alive(child) and time.time() < deadline:
                time.sleep(0.05)
            self.assertFalse(_alive(child), "the run outlived the server")
        finally:
            if server.poll() is None:
                server.kill()


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # A zombie still answers kill(0); it has stopped running, which is what matters.
    try:
        out = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True,
                             text=True, timeout=5).stdout.strip()
    except Exception:                                        # noqa: BLE001
        return True
    return bool(out) and not out.startswith("Z")


# ------------------------------------------------- the route, with CASTOR_MAX_RUNS=2

BRIEF = ("An independent specialty coffee shop on NW 23rd Avenue in Portland, Oregon, "
         "serving espresso and pour-over at about $6 a drink, with roughly 15 seats.")


def _post_plan_capture(case, *, paid: bool):
    """POST /plan with run_async captured; the in-process pipeline is a Mock that an
    isolated run must never call."""
    import billing
    import jobs
    from fastapi.testclient import TestClient

    import api
    from packs.market_research_next import customer_pipeline

    c = TestClient(api.app)
    owner = c.get("/auth/me").json()["owner"]
    if paid:
        billing._record(owner, "report", 1, None, None)
    calls: dict = {"client": c, "owner": owner}
    in_process = Mock(return_value={"_pipeline": "treadle", "_treadle_status": "complete"})

    def capture(job_id, fn, isolated=False):  # absent when unset, as stubs expect
        calls.update(job_id=job_id, work=fn, isolated=isolated)
    with patch.object(jobs, "run_async", capture), \
         patch.object(customer_pipeline, "validate_customer_pipeline_config", lambda: None), \
         patch.object(customer_pipeline, "run_customer_pipeline", in_process):
        r = c.post("/plan", json={"description": BRIEF})
    case.assertEqual(r.status_code, 200, r.text)
    calls["in_process"] = in_process
    return calls


class TheRouteWithTwoSlots(unittest.TestCase):
    def setUp(self):
        self._keys = ("CASTOR_DAILY_RUNS", "STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET",
                      "CASTOR_REQUIRE_LOGIN")
        self._old = {k: os.environ.get(k) for k in self._keys}
        os.environ["CASTOR_DAILY_RUNS"] = "3"
        os.environ.pop("CASTOR_REQUIRE_LOGIN", None)
        self._env = _Env("2")
        self._env.__enter__()

    def tearDown(self):
        self._env.__exit__(None, None, None)
        for k, v in self._old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def _paid(self, on: bool):
        if on:
            os.environ["STRIPE_SECRET_KEY"] = "sk_test_x"
            os.environ["STRIPE_WEBHOOK_SECRET"] = "whsec_x"
        else:
            os.environ.pop("STRIPE_SECRET_KEY", None)
            os.environ.pop("STRIPE_WEBHOOK_SECRET", None)

    def _run(self, target: str, *, paid: bool):
        from packs.market_research_next import customer_pipeline
        self._paid(paid)
        calls = _post_plan_capture(self, paid=paid)
        self.assertTrue(calls["isolated"], "with two slots the run must be isolated")
        checkpoints: list = []
        with patch.object(customer_pipeline, "_CHILD_TARGET", f"{HERE}:{target}"):
            try:
                calls["result"] = calls["work"](progress=checkpoints.append)
            except BaseException as exc:                       # noqa: BLE001
                calls["error"] = exc
        calls["checkpoints"] = checkpoints
        calls["in_process"].assert_not_called()
        return calls

    def _free_left(self, c):
        return c.get("/billing/status").json()["free_runs_left"]

    def test_a_crashed_paid_run_refunds_and_frees_the_slot(self):
        import billing
        calls = self._run("_customer_crash", paid=True)
        self.assertIn("error", calls)
        self.assertEqual(billing.balance(calls["owner"], "report"), 1, "credit not refunded")
        # The owner's slot is free: claiming it again does not raise QuotaExceeded.
        import quota
        quota.claim_run_slot(calls["owner"], job_id="next", count_daily=False)
        quota.release_run_slot(calls["owner"])

    def test_a_free_run_that_produced_nothing_gives_the_day_back(self):
        from packs.market_research_next.customer_pipeline import CustomerPipelineIncomplete
        calls = self._run("_customer_failed", paid=False)
        self.assertIsInstance(calls["error"], CustomerPipelineIncomplete)
        self.assertEqual(self._free_left(calls["client"]), 3)

    def test_a_partial_free_run_still_counts_and_its_checkpoint_arrives(self):
        from packs.market_research_next.customer_pipeline import CustomerPipelineIncomplete
        calls = self._run("_customer_partial", paid=False)
        self.assertIsInstance(calls["error"], CustomerPipelineIncomplete)
        self.assertEqual(calls["error"].result["_treadle_status"], "incomplete")
        self.assertEqual(calls["checkpoints"][-1]["profile"], {"name": "partial"})
        self.assertEqual(self._free_left(calls["client"]), 2)

    def test_a_finished_run_comes_back_from_its_own_process(self):
        import billing
        calls = self._run("_customer_complete", paid=True)
        self.assertNotIn("error", calls)
        result = calls["result"]
        self.assertEqual(result["_treadle_status"], "complete")
        self.assertEqual(result["style"], "full")
        self.assertNotEqual(result["pid"], os.getpid())
        self.assertEqual(billing.balance(calls["owner"], "report"), 0, "a good report is kept")

    def test_through_the_worker_a_crash_marks_the_job_errored(self):
        import billing
        import jobs
        from packs.market_research_next import customer_pipeline
        self._paid(True)
        calls = _post_plan_capture(self, paid=True)
        with patch.object(customer_pipeline, "_CHILD_TARGET", f"{HERE}:_customer_crash"):
            jobs.run_async(calls["job_id"], calls["work"], isolated=calls["isolated"])
            row = _await([calls["job_id"]])[0]
        self.assertEqual(row["state"], "error")
        self.assertIn("exited", row["error"])
        self.assertEqual(billing.balance(calls["owner"], "report"), 1)


if __name__ == "__main__":
    unittest.main()
