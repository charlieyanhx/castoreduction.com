"""Prepared 2026-11-25 for moving the site to www.castor-advisory.com: other names in the
domain redirect there once CASTOR_CANONICAL_HOST is set, and nothing moves before then."""
from __future__ import annotations

import os
import tempfile

import pytest
from fastapi.testclient import TestClient

from api import canonical_redirect

WWW = "www.castor-advisory.com"


def test_off_until_the_canonical_name_is_set(monkeypatch):
    monkeypatch.delenv("CASTOR_CANONICAL_HOST", raising=False)
    assert canonical_redirect("app.castor-advisory.com", "GET", "/survey", "") is None


def test_the_other_names_go_to_the_canonical_one_with_their_path(monkeypatch):
    monkeypatch.setenv("CASTOR_CANONICAL_HOST", WWW)
    assert canonical_redirect("app.castor-advisory.com", "GET", "/jobs/x/report.html", "a=1") == \
        "https://www.castor-advisory.com/jobs/x/report.html?a=1"
    assert canonical_redirect("castor-advisory.com", "HEAD", "/", "") == "https://www.castor-advisory.com/"


def test_posts_the_canonical_name_and_other_hosts_are_left_alone(monkeypatch):
    monkeypatch.setenv("CASTOR_CANONICAL_HOST", WWW)
    assert canonical_redirect("app.castor-advisory.com", "POST", "/billing/webhook", "") is None
    assert canonical_redirect("www.castor-advisory.com", "GET", "/", "") is None
    assert canonical_redirect("127.0.0.1:8765", "GET", "/healthz", "") is None
    assert canonical_redirect("evil-castor-advisory.com", "GET", "/", "") is None


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("JOBS_DB_PATH", os.path.join(tempfile.mkdtemp(), "t.sqlite"))
    import jobs
    jobs._reset_for_tests()
    import api
    with TestClient(api.app) as c:
        yield c
    jobs._reset_for_tests()


def test_the_app_redirects_once_switched_on(client, monkeypatch):
    monkeypatch.setenv("CASTOR_CANONICAL_HOST", WWW)
    r = client.get("/survey", headers={"host": "app.castor-advisory.com"}, follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == "https://www.castor-advisory.com/survey"
    assert client.get("/healthz").status_code == 200
