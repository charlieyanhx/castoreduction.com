"""What a person sees when a page they opened cannot be served.

Every error was JSON, so a founder who clicked an old email link read
{"detail":"that link has expired or was already used"} on a blank page, and a mistyped
report address read {"detail":"job not found"} (site check, 2026-11-23). A browser that
asks for a page now gets a short page in the site's own style; the site's scripts, which
ask with fetch() and read the JSON detail, still get JSON.
"""
from __future__ import annotations

from html import escape

from fastapi import Request

#: What each status means to a reader, when the route's own words are not for them.
TITLES = {
    400: "That link did not work",
    401: "Please sign in",
    403: "This page is not yours to open",
    404: "We could not find that page",
    409: "Not available for this report yet",
    410: "That page has gone",
    429: "Too many tries in a row",
}
#: Route details written for developers; the reader gets the title alone instead.
_INTERNAL = {"not found", "job not found", "method not allowed"}


def wants_page(request: Request) -> bool:
    """A browser opening a page: a GET that accepts HTML. fetch() sends */*, so the site's
    own scripts keep their JSON."""
    return request.method == "GET" and "text/html" in (request.headers.get("accept") or "")


def page(status: int, detail: object) -> str:
    """The page for an error: a title, the route's own sentence when it is meant for a
    reader, and the ways back."""
    title = TITLES.get(status, "Something went wrong")
    said = detail.strip() if isinstance(detail, str) else ""
    words = "" if not said or said.casefold() in _INTERNAL else said[:1].upper() + said[1:]
    if words and not words.endswith((".", "!", "?")):
        words += "."
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{escape(title)} · Castor</title>
<link rel="stylesheet" href="/brand.css">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: var(--brand-sans, system-ui, sans-serif); background: var(--brand-paper, #f6f4ef);
         color: var(--brand-ink, #1f2a1f); font-size: 15px; line-height: 1.55;
         min-height: 100vh; display: grid; place-items: center; padding: 24px; }}
  .card {{ width: 100%; max-width: 440px; background: var(--brand-surface, #fff);
          border: 1px solid var(--brand-line, #e5e2da); border-radius: 14px; padding: 30px 28px; }}
  h1 {{ font-size: 22px; font-weight: 800; letter-spacing: -.01em; margin-bottom: 8px; }}
  p {{ color: var(--brand-ink-dim, #5b6258); margin-bottom: 20px; }}
  nav {{ display: flex; gap: 10px; flex-wrap: wrap; }}
  a {{ font-weight: 600; font-size: 14px; text-decoration: none; padding: 9px 15px;
       border-radius: 9px; border: 1px solid var(--brand-line, #e5e2da);
       color: var(--brand-ink, #1f2a1f); }}
  a.main {{ background: var(--brand-action, #2B3C2B); border-color: var(--brand-action, #2B3C2B);
            color: #fff; }}
</style>
</head>
<body>
<div class="card">
  <h1>{escape(title)}</h1>
  <p>{escape(words) if words else "Check the address, or go back to your reports."}</p>
  <nav><a class="main" href="/dashboard.html">Your reports</a><a href="/">Home</a></nav>
</div>
</body>
</html>"""
