"""The two model calls the beta audit found unlimited (2026-11-18).

/intake/start makes a model call to open the survey's interview, and /match starts a
background model job; neither counted against anything, so a script could call them in a
loop and spend the operator's model budget. /match now draws on the auxiliary allowance
like /discover. /intake/start is limited per address in a short window instead: it opens
the survey, often while a report is running, so the one-run-at-a-time slot would refuse a
founder for doing the obvious thing.
"""
from __future__ import annotations

import os
import tempfile
import unittest
from unittest.mock import patch


class _App(unittest.TestCase):
    def setUp(self):
        self._env = patch.dict(os.environ, {
            "JOBS_DB_PATH": os.path.join(tempfile.mkdtemp(), "t.sqlite"),
            "CASTOR_DAILY_AUX_RUNS": "2"})
        self._env.start()
        self.addCleanup(self._env.stop)
        import jobs
        jobs._reset_for_tests()
        self.addCleanup(jobs._reset_for_tests)

    def _client(self):
        from fastapi.testclient import TestClient

        import api
        return TestClient(api.app)


class TheInterviewStart(_App):
    def test_many_starts_from_one_address_are_refused_with_429(self):
        import intake
        c = self._client()
        with patch.object(intake, "start_session", return_value={"session_id": "s"}):
            codes = [c.post("/intake/start", json={"initial_message": "A small bakery."}).status_code
                     for _ in range(12)]
        self.assertEqual(codes[:10], [200] * 10)
        self.assertEqual(codes[10:], [429, 429])

    def test_the_refusal_is_in_plain_words(self):
        import intake
        c = self._client()
        with patch.object(intake, "start_session", return_value={"session_id": "s"}):
            for _ in range(10):
                c.post("/intake/start", json={"initial_message": "A small bakery."})
            told = c.post("/intake/start", json={"initial_message": "A small bakery."}).json()
        self.assertIn("try again", told["detail"])
        self.assertNotIn("login", told["detail"].lower())


class TheMatchJob(_App):
    def test_match_draws_on_the_auxiliary_allowance(self):
        import jobs
        c = self._client()
        body = {"idea": "valid idea string", "taste_profile": {"brand": "x"}}
        with patch.object(jobs, "run_async", lambda *a, **k: None):
            codes = []
            for _ in range(3):
                codes.append(c.post("/match", json=body).status_code)
                import quota
                quota.release_run_slot(c.get("/auth/me").json()["owner"])
        self.assertEqual(codes, [200, 200, 429])


class SignedInTestersOnOneNetwork(_App):
    def test_each_account_has_its_own_allowance(self):
        import intake
        alice, bob = self._client(), self._client()
        for c, who in ((alice, "alice"), (bob, "bob")):
            c.post("/auth/signup", json={"email": f"{who}@example.com",
                                         "password": "a-long-enough-password"})
        with patch.object(intake, "start_session", return_value={"session_id": "s"}):
            for _ in range(10):
                alice.post("/intake/start", json={"initial_message": "A small bakery."})
            r = bob.post("/intake/start", json={"initial_message": "A small bakery."})
        self.assertEqual(r.status_code, 200, "the same address, a different account")
