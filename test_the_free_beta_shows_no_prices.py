"""With the paywall off, nothing on the site offers a price (2026-11-18, before the beta).

The home page said "Reports from $29" and carried a pricing table, and /billing/status
still listed offers, so a tester at the daily limit was offered "Buy this report" on an
instance that was meant to be free.
"""
from __future__ import annotations

import os
import unittest
from unittest.mock import patch


class _Env(unittest.TestCase):
    ENV = {"CASTOR_PAYWALL_OFF": "1", "STRIPE_SECRET_KEY": "sk_test_x",
           "STRIPE_PRICE_REPORT": "price_x", "STRIPE_WEBHOOK_SECRET": "whsec_x"}

    def setUp(self):
        import tempfile
        self._patch = patch.dict(os.environ, {
            **self.ENV, "JOBS_DB_PATH": os.path.join(tempfile.mkdtemp(), "t.sqlite")})
        self._patch.start()
        self.addCleanup(self._patch.stop)

    def _client(self):
        from fastapi.testclient import TestClient

        import api
        return TestClient(api.app)


class NoPriceWhileFree(_Env):
    def test_billing_status_offers_nothing(self):
        st = self._client().get("/billing/status").json()
        self.assertEqual(st["offers"], [])
        self.assertFalse(any(st["buyable"].values()))
        self.assertFalse(st["needs_purchase"])

    def test_the_home_page_has_no_prices(self):
        page = self._client().get("/").text
        self.assertNotIn("Reports from $29", page)
        self.assertNotIn("$29 beta", page)
        self.assertNotIn('castor-col" style="text-align: center;">$29', page)
        self.assertNotIn("$29 flat, no credit", page)
        self.assertNotIn('id="pricing"', page)
        self.assertNotIn('href="#pricing"', page)
        self.assertIn("Free while in beta", page)


class PricesWhileSelling(_Env):
    ENV = {**_Env.ENV, "CASTOR_PAYWALL_OFF": ""}

    def test_the_home_page_keeps_its_prices(self):
        self.assertIn("$29", self._client().get("/").text)


class FreeInProduction(_Env):
    ENV = {**_Env.ENV, "CASTOR_ENV": "production", "SESSION_SECRET": "x" * 64}

    def test_the_home_page_says_an_account_is_needed(self):
        page = self._client().get("/").text
        self.assertIn("Free while in beta. Create a free account to start.", page)
        self.assertNotIn("No account required", page)


class NoPricingBadge(_Env):
    def test_the_badge_and_footer_say_free(self):
        page = self._client().get("/").text
        self.assertNotIn("Beta Pricing Active", page)
        self.assertNotIn("Prices subject to change", page)
        self.assertIn(">Free Beta<", page)
