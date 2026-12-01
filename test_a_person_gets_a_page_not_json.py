"""A browser that opens a broken or expired link gets a page; the site's scripts still get
JSON (error_pages.py, site check 2026-11-23). Every response carries the safety headers."""
from __future__ import annotations

import os
import tempfile
import unittest
from unittest.mock import patch

PAGE = {"accept": "text/html,application/xhtml+xml,*/*;q=0.8"}


class _Client(unittest.TestCase):
    env: dict = {}

    def setUp(self):
        from fastapi.testclient import TestClient
        p = patch.dict(os.environ, {**self.env,
                                    "JOBS_DB_PATH": os.path.join(tempfile.mkdtemp(), "t.sqlite")})
        p.start()
        self.addCleanup(p.stop)
        import api
        self.c = TestClient(api.app)


class ErrorPages(_Client):
    def test_an_expired_link_is_a_page_with_its_own_words(self):
        r = self.c.get("/auth/verify?token=old", headers=PAGE)
        self.assertEqual(r.status_code, 400)
        self.assertIn("text/html", r.headers["content-type"])
        self.assertIn("That link did not work", r.text)
        self.assertIn("That link has expired or was already used.", r.text)
        self.assertIn('href="/dashboard.html"', r.text)

    def test_a_missing_report_says_so_without_developer_words(self):
        r = self.c.get("/jobs/not-a-real-id/report.html", headers=PAGE)
        self.assertEqual(r.status_code, 404)
        self.assertIn("We could not find that page", r.text)
        self.assertNotIn("job not found", r.text)

    def test_the_sites_own_scripts_still_get_json(self):
        r = self.c.get("/jobs/not-a-real-id/report.html", headers={"accept": "*/*"})
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json(), {"detail": "job not found"})
        self.assertEqual(self.c.post("/auth/reset", json={"token": "x", "password": "y" * 14},
                                     headers=PAGE).headers["content-type"], "application/json")

    def test_route_text_is_escaped(self):
        import error_pages
        self.assertNotIn("<script>", error_pages.page(400, "<script>x</script>"))


class SafetyHeaders(_Client):
    def test_every_response_carries_them(self):
        r = self.c.get("/healthz")
        self.assertEqual(r.headers["x-content-type-options"], "nosniff")
        self.assertEqual(r.headers["x-frame-options"], "SAMEORIGIN")
        self.assertEqual(r.headers["referrer-policy"], "strict-origin-when-cross-origin")
        self.assertNotIn("strict-transport-security", r.headers)


class SafetyHeadersInProduction(_Client):
    env = {"CASTOR_ENV": "production", "SESSION_SECRET": "x" * 64}

    def test_https_is_pinned(self):
        self.assertEqual(self.c.get("/healthz").headers["strict-transport-security"],
                         "max-age=31536000")
