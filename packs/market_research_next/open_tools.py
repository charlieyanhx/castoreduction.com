"""Repairs to the host's research tools, in this pack's own tool registry.

The tools live in the product's `tools/` package, which this engine does not edit, so the
agents here run over a registry where the broken ones are replaced. Each repair answers a
live check of every tool (2026-11-03):

- reddit_mentions: reddit.com/search.json answers 403 and the host tool read that as "no
  posts", so customer voice lost Reddit without any failure showing. search.rss needs no
  key and answers; a refusal is now reported as a failure, never as an empty result.
- osm_named_competitors, poi_competition: three of the four Overpass mirrors timed out and
  the one that answers was tried third, three rounds over, so one call could spend most of
  a section's deadline. The answering mirror goes first, one round each.
- bls_cex_spend: BLS has no coffee series, so "coffee" reads all food away from home ($4,142
  a year) by design. Nothing said so, and the figure could be reported as coffee spending.
  The result now says what the series covers.

One addition, read_page, because research sections could only search. They were kept from
fetch_page because it can start a browser outside the guarded network path, so on
2026-11-03 market_size ran three searches, opened no page and wrote from snippets. This
goes through the SSRF-guarded client and runs no page scripts.
"""
from __future__ import annotations

import dataclasses
import html
import re
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import urljoin

from defusedxml import ElementTree

from treadle.core import Evidence, Registry
from treadle.execution_limits import BudgetExceeded

#: What a planner or writer gets of one page.
PAGE_CHARS = 6000
#: The most a caller may ask for, which is what fetch_page allows.
MAX_PAGE_CHARS = 200_000
_MAX_LINKS = 40
_TEXT_TYPES = ("text/html", "text/plain", "application/xhtml")
HREF = re.compile(r"""href\s*=\s*["']([^"'#]+)["']""", re.I)
REDDIT_RSS = "https://www.reddit.com/search.rss"
USER_AGENT = "castor-research/1.0 (market research; contact via castor-advisory.com)"
_ATOM = "{http://www.w3.org/2005/Atom}"
_TAG = re.compile(r"<[^>]+>")
#: Reddit allows one anonymous request a minute per address (measured 2026-11-03: a second
#: call waited 52 s to pass), so a rate limit is waited out in full, once.
_RSS_TIMEOUT_S, _MAX_RATE_WAIT_S = 15, 60.0
#: The mirrors that answered, first. overpass-api.de and kumi.systems timed out at 25 s.
OVERPASS_MIRRORS = ("https://maps.mail.ru/osm/tools/overpass/api/interpreter",
                    "https://overpass-api.de/api/interpreter",
                    "https://overpass.kumi.systems/api/interpreter")
_OVERPASS_TIMEOUT_S = 25
#: What each curated BLS series measures, for a series that stands in for a narrower trade.
FOOD_AWAY_SERIES = "CXUFOODAWAYLB0101M"
#: The host's keyword lookup reads "boutique" as apparel, so a "boutique cafe" got clothing
#: spend. A food or drink venture goes to its series without that lookup.
_FOOD_AND_DRINK = re.compile(r"coffee|caf[eé]|espresso|restaurant|bakery|\bbar\b|meal|food|drink",
                             re.I)
SERIES_COVERS = {
    "CXUFOODAWAYLB0101M": "all food away from home (restaurants, cafes, takeout)",
    "CXUFOODHOMELB0101M": "all food at home",
    "CXUALCBEVGLB0101M": "all alcoholic beverages",
    "CXUPERSCARELB0101M": "all personal care products and services",
    "CXUAPPARELLB0101M": "all apparel and services",
    "CXUHEALTHLB0101M": "all healthcare",
    "CXUPETSLB0101M": "all pet spending",
    "CXUENTRTAINLB0101M": "all entertainment",
}


class RedditUnavailable(ValueError):
    """Reddit refused or could not be read. Never an empty result."""


def reddit_search(query: str, *, limit: int = 25, session: Any = None) -> list[dict]:
    """Posts from Reddit's public search feed, waiting out one rate limit."""
    if session is None:
        import requests as session
    params = {"q": query, "limit": min(limit, 100), "sort": "relevance", "type": "link"}
    response = _get(session, params)
    if response.status_code == 429:
        time.sleep(_rate_wait(response))
        response = _get(session, params)
    if response.status_code != 200:
        raise RedditUnavailable(f"Reddit search answered {response.status_code}")
    try:
        entries = ElementTree.fromstring(response.text).findall(f"{_ATOM}entry")
    except Exception:
        raise RedditUnavailable("Reddit search returned an unreadable feed") from None
    return [post for post in map(_post, entries) if post is not None]


def _get(session: Any, params: dict) -> Any:
    try:
        return session.request("GET", REDDIT_RSS, params=params,
                               headers={"User-Agent": USER_AGENT}, timeout=_RSS_TIMEOUT_S)
    except Exception as exc:
        raise RedditUnavailable(f"Reddit search unreachable ({type(exc).__name__})") from None


def _rate_wait(response: Any) -> float:
    try:
        return min(float(response.headers.get("x-ratelimit-reset", 60)) + 1, _MAX_RATE_WAIT_S)
    except (TypeError, ValueError):
        return _MAX_RATE_WAIT_S


def _post(entry: Any) -> dict | None:
    """One post; subreddit entries (t5_) share the feed and are not posts."""
    if not (entry.findtext(f"{_ATOM}id") or "").startswith("t3_"):
        return None
    category = entry.find(f"{_ATOM}category")
    link = entry.find(f"{_ATOM}link")
    body = html.unescape(_TAG.sub(" ", entry.findtext(f"{_ATOM}content") or ""))
    return {"kind": "post", "title": (entry.findtext(f"{_ATOM}title") or "").strip(),
            "text": " ".join(body.split())[:1500],
            "subreddit": category.get("term", "").strip() if category is not None else "",
            "url": link.get("href", "") if link is not None else "",
            "created": entry.findtext(f"{_ATOM}published") or ""}


def reddit_mentions(query: str, limit: int = 25) -> Evidence:
    """Search Reddit's public posts for the query. Returns {title, text, subreddit, url}."""
    try:
        posts = reddit_search(query, limit=limit)
    except RedditUnavailable as exc:
        return Evidence(source="reddit_mentions", category="customer_voice", count=0,
                        skeleton=True, error=f"source unavailable ({exc}), not an empty result")
    return Evidence(source="reddit_mentions", category="customer_voice", count=len(posts),
                    payload=posts)


def _overpass_once(query: str, timeout: int = 30, attempts: int = 3) -> Any:
    """The answering mirror first, each once. The signature matches the host's."""
    from tools import geo

    for url in OVERPASS_MIRRORS:
        data = geo._http_json("POST", url, data={"data": query},
                              timeout=min(timeout, _OVERPASS_TIMEOUT_S))
        if data is not None:
            return data
    return None


def _with_bounded_overpass(tool: Callable[..., Evidence]) -> Callable[..., Evidence]:
    def run(*args: Any, **kwargs: Any) -> Evidence:
        from tools import geo

        # Set inside the research worker, so no other process's tools change.
        geo._overpass = _overpass_once
        return tool(*args, **kwargs)
    return run


def _with_series_coverage(tool: Callable[..., Evidence]) -> Callable[..., Evidence]:
    def run(category: str | None = None, series_id: str | None = None) -> Evidence:
        if series_id is None and category and _FOOD_AND_DRINK.search(category):
            series_id = FOOD_AWAY_SERIES
        evidence = tool(category=category, series_id=series_id)
        payload = evidence.payload
        covers = SERIES_COVERS.get(payload.get("series_id")) if isinstance(payload, dict) else None
        if covers is None:
            return evidence
        note = {"covers": covers}
        if category:
            note["limit"] = (f"BLS has no series for {category} alone. This figure is "
                             f"{covers}; never call it {category} spending.")
        return dataclasses.replace(evidence, payload={**payload, **note})
    return run


def plain(text: str) -> str:
    """Page text without tags, scripts or runs of whitespace."""
    if "<" in text:
        text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text)
        text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _site_links(page: str, url: str) -> list[str]:
    from .analysis.base import registered_domain

    home = registered_domain(url)
    found = dict.fromkeys(urljoin(url, href) for href in HREF.findall(page))
    return [link for link in found if registered_domain(link) == home and _a_page(link)][:_MAX_LINKS]


def _a_page(link: str) -> bool:
    """Whether an address is a page to read and not a file the page loads. Every href was
    taken: a stylesheet called "...menucart.min.css" was picked as a shop's price page
    because its name holds "menu" (found 2026-12-09)."""
    import mimetypes
    from urllib.parse import urlparse

    # The standard table of file kinds says what an ending is. One it does not know
    # ("/pricing.v2", "/plans.php", "/dr.smith") is a page; one it knows as something this
    # reader cannot read (a stylesheet, a script, a picture, a PDF) is not.
    kind = mimetypes.guess_type(urlparse(link).path.rsplit("/", 1)[-1])[0]
    return kind is None or kind.startswith(_TEXT_TYPES)


def _landed(asked: str, response: Any) -> str | None:
    """Where the address led, when that is another page: a different site, or a different
    path on the same one. A rival's product address answered with its shop in another
    country, and what was read was taken as the page asked for (found 2026-12-09)."""
    from urllib.parse import urlparse

    final = getattr(response, "url", None)
    if not isinstance(final, str) or not final.startswith(("http://", "https://")):
        return None

    def place(address: str) -> tuple[str, str]:
        parts = urlparse(address)
        return parts.netloc.lower().removeprefix("www."), parts.path.rstrip("/").lower()
    return final if place(final) != place(asked) else None


def read_page(url: str, max_chars: int = PAGE_CHARS, **_: Any) -> Evidence:
    """Read one web page as text, with its links on the same site.

    Use it on a result web_search found: search shows only a snippet, and this opens the
    page. No browser runs, so a page built by scripts can come back empty.
    """
    from scrape.http import request

    failed = lambda why: Evidence.empty("read_page", "scrape", error=why)  # noqa: E731
    try:
        response = request("GET", url)
    except BudgetExceeded:
        raise
    except Exception as exc:
        return failed(f"page could not be read ({type(exc).__name__})")
    if response is None or getattr(response, "status_code", 0) != 200:
        return failed(f"page answered {getattr(response, 'status_code', 'nothing')}")
    kind = str(response.headers.get("Content-Type") or "text/html").lower()
    if not kind.startswith(_TEXT_TYPES):
        return failed("not a text page")
    text = plain(response.text or "")
    if not text:
        return failed("page has no readable text")
    landed = _landed(url, response)
    return Evidence(source="read_page", category="scrape", count=1, payload={
        "url": url, "content": text[:min(max_chars, MAX_PAGE_CHARS)],
        "links": _site_links(response.text, landed or url),
        **({"landed": landed} if landed else {})})


def recorded(name: str, fn: Any) -> Any:
    """The tool, with each call of it entered in the run's record: which tool, what was
    asked, how it ended and how long it took (treadle/run_files.py). Every tool a run can
    call is handed out through `research_tools`, so the tally is kept in this one place
    and not at each caller. What the tool returns or raises is untouched, and outside a
    run nothing is kept."""
    import functools

    from treadle import run_files

    @functools.wraps(fn)
    def call(*args: Any, **kwargs: Any) -> Any:
        started = time.monotonic()
        asked = next((str(v) for v in (*kwargs.values(), *args) if isinstance(v, str) and v.strip()), "")

        def keep(outcome: str, **more: Any) -> None:
            try:
                run_files.tool_call(name, outcome, ms=(time.monotonic() - started) * 1000, asked=asked, **more)
            except Exception:                                # noqa: BLE001 - a note never costs the run
                pass
        try:
            with run_files.inside(name):
                evidence = fn(*args, **kwargs)
        except Exception as exc:
            keep(run_files.FAILED, why=f"raised {type(exc).__name__}")
            raise
        error, payload = getattr(evidence, "error", None), getattr(evidence, "payload", None)
        if error:
            keep(run_files.FAILED, why=error)
        elif not payload or not getattr(evidence, "count", 1):
            keep(run_files.EMPTY)
        else:
            landed = payload.get("landed") if isinstance(payload, dict) else None
            content = payload.get("content") if isinstance(payload, dict) else None
            keep(run_files.OK, **({"chars": len(content)} if isinstance(content, str) else {}),
                 **({"landed": landed} if landed else {}))
            if landed:
                # An answer that looks right and is not the page asked for.
                run_files.fault(run_files.TOOL, "the address led to another page", tool=name,
                                showed=run_files.PLAUSIBLE, asked=asked, landed=str(landed)[:300])
        return evidence
    return call


def research_tools() -> Registry:
    """The host's tools with the repairs above in place of the broken ones."""
    from treadle.defaults import default_tool_registry

    host = default_tool_registry()
    registry: Registry = Registry("tool")
    for name, meta in host.items():
        registry[name] = dataclasses.replace(meta, fn=recorded(name, meta.fn))
    repairs = {"reddit_mentions": reddit_mentions,
               "osm_named_competitors": _with_bounded_overpass(host["osm_named_competitors"].fn),
               "poi_competition": _with_bounded_overpass(host["poi_competition"].fn),
               "bls_cex_spend": _with_series_coverage(host["bls_cex_spend"].fn)}
    for name, fn in repairs.items():
        registry[name] = dataclasses.replace(host[name], fn=recorded(name, fn))
    registry["read_page"] = dataclasses.replace(
        host["fetch_via_wayback"], name="read_page", fn=recorded("read_page", read_page),
        signature="(url: str, max_chars: int = 6000) -> Evidence",
        docstring=read_page.__doc__, returns="{url, content, links}", args_model=None)
    return registry
