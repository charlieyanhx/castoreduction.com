"""Printing as the run's last step (print plan phase 6, 2026-11-23).

A report type that declares a printer gets report.pdf beside report.html, dated by the
run's start so the same run prints the same bytes. Printing never fails a run: a report the
house rules refuse keeps its HTML, and status.json lists the rules it broke.
"""
from __future__ import annotations

import json
import threading
import urllib.request

import pytest

from treadle.print import (Cover, Doc, Lead, Meta, Para, Part, Refused, Result, Section, Theme, print_doc,
                           text)
from treadle.print.theme import TOKENS
from treadle.registry import REPORT_TYPES
from treadle.run import Report
from treadle.service.core import Service
from treadle.service.errors import ServiceError
from treadle.service.http import make_server
from treadle.service.runs import RunStore
from treadle.spec import ReportType
from treadle.workflow import Section as Step

THEME = Theme(name="t", tokens=tuple((k, "#222222") for k in TOKENS), fonts=(), family="sans-serif",
              lockup="<b>Brand</b>")


def _doc(body: str, date: str) -> Doc:
    return Doc(meta=Meta(title="Report", running="Brand", page_size="A4", footer_note="Note."),
               cover=Cover(kicker="K", title="Title", subtitle="Place", headline="Head.", art_svg="<svg></svg>",
                           footer_left=date, footer_right="r"),
               lead=Lead(eyebrow="At a glance", blocks=(Para(text(body)),)),
               parts=(Part(id="p", title="Part", icon_svg="", intro=(), sections=(Section("S", (Para(text(body)),)),)),),
               legend=(), disclosures=(("Nature", "General."),))


def _printer(report, *, date):
    return print_doc(_doc(report.result["title"], date), THEME)


def _step():
    return [Step("title", lambda ctx: ctx["brief"]["name"], consumes=("brief",), label="Title")]


PRINTS = ReportType(key="prints_for_service", label="Prints", sections=lambda b: _step(),
                    render=lambda r: "<p>" + r.result["title"] + "</p>", printer=_printer)
REFUSES = ReportType(key="refuses_for_service", label="Refuses", sections=lambda b: _step(),
                     render=lambda r: "<p>x</p>",
                     printer=lambda r, date: print_doc(_doc("Your price is high.", date), THEME))


@pytest.fixture
def service(tmp_path):
    for rt in (PRINTS, REFUSES):
        REPORT_TYPES.register(rt.key, rt)
    svc = Service(tmp_path)
    yield svc
    svc.close()
    for rt in (PRINTS, REFUSES):
        REPORT_TYPES.pop(rt.key, None)


def _pdf_or_skip(service, run_id):
    status = service.runs.wait(run_id)
    if status.get("print", {}).get("error_type") == "PrintUnavailable":
        pytest.skip("no Chromium to print with")
    return status


def test_a_printing_type_gets_a_pdf_beside_its_html(service, tmp_path):
    run = service.start_run(report_type=PRINTS.key, brief={"name": "Lisbon"})
    status = _pdf_or_skip(service, run["run_id"])
    assert status["status"] == "completed" and status["html"] is True and status["pdf"] is True
    pdf = service.report_pdf(run["run_id"])
    assert pdf.startswith(b"%PDF") and (tmp_path / run["run_id"] / "report.pdf").is_file()


def test_the_pdf_is_dated_by_the_run_so_it_prints_the_same_bytes(tmp_path):
    from treadle.service.runs import engine_printer

    REPORT_TYPES.register(PRINTS.key, PRINTS)
    try:
        report = Report(PRINTS.key, {"title": "Lisbon"}, None)
        try:
            first = engine_printer(report, 1_763_510_400.0)  # 2025-11-19 UTC
        except Exception as exc:
            pytest.skip(f"no Chromium to print with: {type(exc).__name__}")
        assert engine_printer(report, 1_763_510_400.0 + 3600) == first  # an hour later, same day
        assert b"D:20251119000000" in first
    finally:
        REPORT_TYPES.pop(PRINTS.key, None)


def test_a_refused_print_keeps_the_run_and_names_the_rules(service):
    run = service.start_run(report_type=REFUSES.key, brief={"name": "x"})
    status = service.runs.wait(run["run_id"])
    assert status["status"] == "completed" and status["html"] is True and status["pdf"] is False
    assert any("second person" in e for e in status["print"]["refused"])
    with pytest.raises(ServiceError) as missing:
        service.report_pdf(run["run_id"])
    assert missing.value.code == "unavailable"


def test_a_printer_failure_records_only_its_class(tmp_path):
    def boom(report, started_at):
        raise RuntimeError("/Users/someone/secret/path exploded")

    REPORT_TYPES.register(PRINTS.key, PRINTS)
    svc = Service(tmp_path, runs=RunStore(tmp_path, printer=boom))
    try:
        run = svc.start_run(report_type=PRINTS.key, brief={"name": "x"})
        status = svc.runs.wait(run["run_id"])
        assert status["status"] == "completed" and status["print"] == {"error_type": "RuntimeError"}
        assert "secret" not in json.dumps(status)
    finally:
        svc.close()
        REPORT_TYPES.pop(PRINTS.key, None)


def test_the_http_service_serves_the_pdf_as_a_download(service):
    run = service.start_run(report_type=PRINTS.key, brief={"name": "Lisbon"})
    _pdf_or_skip(service, run["run_id"])
    server = make_server(service, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host = f"127.0.0.1:{server.server_address[1]}"
    try:
        req = urllib.request.Request(f"http://{host}/runs/{run['run_id']}/report.pdf", headers={"Host": host})
        with urllib.request.urlopen(req, timeout=10) as response:
            assert response.headers["Content-Type"] == "application/pdf"
            assert response.headers["Content-Disposition"].startswith("attachment")
            assert response.read().startswith(b"%PDF")
    finally:
        server.shutdown()
        server.server_close()


def test_a_type_without_a_printer_records_no_pdf(service, tmp_path):
    plain = ReportType(key="plain_for_service", label="Plain", sections=lambda b: _step())
    REPORT_TYPES.register(plain.key, plain)
    try:
        run = service.start_run(report_type=plain.key, brief={"name": "x"})
        status = service.runs.wait(run["run_id"])
        assert status["pdf"] is False and "print" not in status
    finally:
        REPORT_TYPES.pop(plain.key, None)


def test_refused_is_a_value_error_carrying_its_result():
    assert issubclass(Refused, ValueError)
    assert Refused(Result(errors=["x"])).result.errors == ["x"]
