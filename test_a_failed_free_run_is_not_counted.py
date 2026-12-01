"""A free run that produced nothing gives its daily run back.

Found 2026-11-18 before the beta: a tester who met a failed run (the model service down,
a misconfigured server) lost one of their three daily runs for each failure, because the
run ledger had no inverse. A partial report the tester can read still counts: they got
something, and re-running is what the allowance is for.
"""
from __future__ import annotations

import os
from unittest.mock import patch

from test_a_crashed_run_gives_the_credit_back import _App


class AFailedFreeRunIsNotCounted(_App):
    def setUp(self):
        super().setUp()
        for k in ("STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET"):
            os.environ.pop(k, None)

    def _left(self, c):
        return c.get("/billing/status").json()["free_runs_left"]

    def test_a_run_that_raises_gives_the_daily_run_back(self):
        def explode(*a, **k):
            raise RuntimeError("the model service went away")

        c, owner, cap = self._paid_run(explode, paid=False)
        self.assertEqual(self._left(c), 2, "the run is counted while it runs")
        with self.assertRaises(RuntimeError):
            cap["work"]()
        self.assertEqual(self._left(c), 3)

    def test_a_failed_report_gives_the_daily_run_back(self):
        from packs.market_research_next.customer_pipeline import CustomerPipelineIncomplete

        def failed(*a, **k):
            raise CustomerPipelineIncomplete({"_treadle_status": "failed"})

        c, owner, cap = self._paid_run(failed, paid=False)
        with self.assertRaises(CustomerPipelineIncomplete):
            cap["work"]()
        self.assertEqual(self._left(c), 3)

    def test_a_partial_report_still_counts(self):
        from packs.market_research_next.customer_pipeline import CustomerPipelineIncomplete

        def partial(*a, **k):
            raise CustomerPipelineIncomplete({"_treadle_status": "incomplete"})

        c, owner, cap = self._paid_run(partial, paid=False)
        with self.assertRaises(CustomerPipelineIncomplete):
            cap["work"]()
        self.assertEqual(self._left(c), 2)

    def test_a_finished_report_counts(self):
        c, owner, cap = self._paid_run(
            lambda *a, **k: {"_pipeline": "treadle", "_treadle_status": "complete"}, paid=False)
        cap["work"]()
        self.assertEqual(self._left(c), 2)

    def test_a_server_that_cannot_run_reports_counts_nothing(self):
        from packs.market_research_next import customer_pipeline

        c = self._client()
        with patch.object(customer_pipeline, "validate_customer_pipeline_config",
                          side_effect=ValueError("no model configured")):
            r = c.post("/plan", json={"description": "A mobile repair service for "
                                                     "small offices in one city."})
        self.assertEqual(r.status_code, 503)
        self.assertEqual(self._left(c), 3)

    def test_giving_a_run_back_twice_gives_back_one(self):
        import quota

        quota.claim_run_slot("acct-1", job_id="job-1")
        quota.release_run_slot("acct-1")
        quota.claim_run_slot("acct-1", job_id="job-2")
        quota.release_run_slot("acct-1")
        self.assertTrue(quota.refund_daily_run("job-1"))
        self.assertFalse(quota.refund_daily_run("job-1"))
        self.assertEqual(quota.runs_today("acct-1"), 1)
