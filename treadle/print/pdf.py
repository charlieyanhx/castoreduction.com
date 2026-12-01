"""HTML to PDF. The only module that touches a browser.

Production runs Playwright's own Chromium (installed in the Dockerfile). Where that is not
installed, a local Google Chrome is used through Playwright's "chrome" channel; set
TREADLE_PRINT_CHROME to a channel name or an executable path to choose explicitly.
"""
from __future__ import annotations

import datetime as _dt
import os
import re

#: Chrome stamps the moment of printing as D:YYYYMMDDHHmmSS followed by a zone. The digits
#: have a fixed width, so they are replaced in place with the report's own date: every
#: offset in the file stays valid and the same report gives the same bytes on every print.
_STAMP = re.compile(rb"(/(?:CreationDate|ModDate) \(D:)(\d{14})")
EPOCH = _dt.date(2000, 1, 1)


class PrintUnavailable(RuntimeError):
    """No browser to print with. Printing is optional: the run keeps its HTML."""


def _launch(p):
    choice = os.environ.get("TREADLE_PRINT_CHROME", "").strip()
    if choice:
        if os.path.sep in choice:
            return p.chromium.launch(executable_path=choice)
        return p.chromium.launch(channel=choice)
    try:
        return p.chromium.launch()
    except Exception:
        try:
            return p.chromium.launch(channel="chrome")
        except Exception as exc:
            raise PrintUnavailable("no Chromium for printing: run `playwright install chromium` "
                                   "or set TREADLE_PRINT_CHROME") from exc


def stamp(pdf: bytes, day: _dt.date = EPOCH) -> bytes:
    """The PDF dated `day`: its creation and modification stamps rewritten in place, the
    same width as Chrome wrote them."""
    digits = f"{day:%Y%m%d}000000".encode()
    return _STAMP.sub(lambda m: m.group(1) + digits, pdf)


def render_pdf(html: str, *, day: _dt.date = EPOCH, timeout_ms: int = 60_000) -> bytes:
    """The page as a PDF: page size and margins from its own @page rules, backgrounds
    printed, tagged for accessibility. Fonts are embedded in the HTML, so nothing loads.
    Dated `day`, the report's own date, so the same page always gives the same bytes."""
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except ImportError as exc:  # the library itself is optional
        raise PrintUnavailable("playwright is not installed") from exc
    if not _loop_running():
        return _render(html, day, timeout_ms)
    # Playwright's sync API will not start where an event loop runs (an async route, or a
    # test that left one going), so the browser gets a thread of its own.
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(_render, html, day, timeout_ms).result()


def _loop_running() -> bool:
    import asyncio

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def _render(html: str, day: _dt.date, timeout_ms: int) -> bytes:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = _launch(p)
        try:
            page = browser.new_page()
            page.set_default_timeout(timeout_ms)
            page.set_content(html, wait_until="load")
            page.evaluate("document.fonts.ready.then(() => true)")
            return stamp(page.pdf(prefer_css_page_size=True, print_background=True, tagged=True), day)
        finally:
            browser.close()
