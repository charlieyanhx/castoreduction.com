"""Pages for the operator are not served to the public in production (2026-11-18).

/docs served the investor proposal and the eval scorecards to anyone on the live domain;
/usage, /architecture, /benchmarks and /api/tools, /api/skills are operator views too.
"""
from __future__ import annotations

import os
import unittest
from unittest.mock import patch

PRIVATE = ("/docs", "/docs/", "/docs/README.md", "/usage", "/architecture", "/benchmarks",
           "/api/tools", "/api/skills", "/api/agents", "/api/agents/demand_signal_agent")


class _Env(unittest.TestCase):
    def _client(self, env):
        import tempfile

        from fastapi.testclient import TestClient
        self._patch = patch.dict(os.environ, {
            **env, "JOBS_DB_PATH": os.path.join(tempfile.mkdtemp(), "t.sqlite")})
        self._patch.start()
        self.addCleanup(self._patch.stop)
        import api
        return TestClient(api.app)


class InProduction(_Env):
    def test_operator_pages_are_not_found(self):
        c = self._client({"CASTOR_ENV": "production", "SESSION_SECRET": "x" * 64})
        for path in PRIVATE:
            self.assertEqual(c.get(path).status_code, 404, path)

    def test_the_product_still_answers(self):
        c = self._client({"CASTOR_ENV": "production", "SESSION_SECRET": "x" * 64})
        self.assertEqual(c.get("/healthz").status_code, 200)
        self.assertEqual(c.get("/survey").status_code, 200)
        self.assertNotEqual(c.get("/docsearch").status_code, 500)


class InDevelopment(_Env):
    def test_operator_pages_still_open(self):
        c = self._client({"CASTOR_ENV": ""})
        self.assertEqual(c.get("/docs").status_code, 200)
