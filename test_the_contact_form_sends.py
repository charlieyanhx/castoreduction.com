"""The landing page's contact form is sent by the server, and says so only when it was.

2026-11-25: the form built a mailto: link and showed "Message received" before anything had
been sent, so a visitor with no mail app set up lost the message while being told it arrived.
"""
from __future__ import annotations

import os
import tempfile
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

GOOD = {"topic": "session", "name": "Ada Lovelace", "email": "ada@example.com",
        "organization": "Engines Ltd", "message": "Could we talk through my report?"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("JOBS_DB_PATH", os.path.join(tempfile.mkdtemp(), "t.sqlite"))
    import jobs
    jobs._reset_for_tests()
    import api
    with TestClient(api.app) as c:
        yield c
    jobs._reset_for_tests()


def test_a_message_is_mailed_to_the_team_with_the_sender_as_reply_to(client):
    with patch("mailer.send", return_value=True) as send:
        r = client.post("/contact", json=GOOD)
    assert r.status_code == 200, r.text
    to, subject, text = send.call_args.args
    assert to == "education.castor.llc@gmail.com"
    assert subject == "Session request from Ada Lovelace"
    assert "ada@example.com" in text and "Could we talk through my report?" in text
    assert send.call_args.kwargs["reply_to"] == "ada@example.com"


def test_a_message_that_was_not_sent_is_not_called_received(client):
    with patch("mailer.send", return_value=False):
        r = client.post("/contact", json=GOOD)
    assert r.status_code == 503
    assert "education.castor.llc@gmail.com" in r.json()["detail"]


def test_a_bad_address_or_a_newline_in_the_name_cannot_shape_the_mail(client):
    with patch("mailer.send", return_value=True) as send:
        assert client.post("/contact", json={**GOOD, "email": "not-an-address"}).status_code == 422
        assert client.post("/contact", json={**GOOD, "topic": "anything"}).status_code == 422
        client.post("/contact", json={**GOOD, "name": "Ada\nBcc: x@example.com"})
    assert "\n" not in send.call_args.args[1]


def test_one_address_cannot_flood_the_inbox(client):
    import routes.pages as contact
    with patch("mailer.send", return_value=True):
        codes = [client.post("/contact", json=GOOD).status_code for _ in range(contact.CONTACT_PER_WINDOW + 1)]
    assert codes[:contact.CONTACT_PER_WINDOW] == [200] * contact.CONTACT_PER_WINDOW
    assert codes[-1] == 429
