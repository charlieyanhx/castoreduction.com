"""Read each competitor's own pricing page, one competitor at a time.

This replaces a planner model for this job. On a live run the planner read one page, ran
one search for the other four competitors and stopped, so prices it saw only in search
snippets could not be verified. Finding a page and reading it needs no judgement: the same
steps run for every competitor, and the writing model gets the pages, not a summary.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any
from urllib.parse import urlparse

from treadle.core import Evidence
from treadle import run_files
from treadle.execution_limits import charge_tool_call
from treadle.harness.agent import AgentResult, Step

from ..open_tools import HREF as _HREF, MAX_PAGE_CHARS, plain
from . import base

#: Tool calls for one section: up to three searches and a read for four competitors, and
#: two reads of a menu or plans page linked from a homepage. execution_limits leases a task
#: at least this many.
MAX_CALLS = 18
#: Companies whose name was taken buy these: usemotion.com, getbarista.ai.
_DOMAIN_PREFIX = re.compile(r"^(?:get|use|try|my|the|go)(?=.)")
_NOT_THE_NAME = frozenset({"the", "a", "an", "and", "of", "by", "co", "inc", "llc", "ltd"})
#: Words that mark a page holding prices, strongest first. A page matching one of the
#: first four needs no further link.
_PRICE_WORDS = ("pricing", "prices", "plans", "menu", "rates", "packages", "services")
_IS_PRICE_PAGE = 4
_PRICE = re.compile(r"[$€£]\s?\d|\d\s?(?:usd|cad|eur|gbp)\b", re.I)
#: A page's share of the writer's evidence: pricing cuts each item at 6,000 characters.
PAGE_CHARS = 5500
_BEFORE, _AFTER, _GAP = 120, 80, " ... "
#: The top of a page kept before its prices: its name and title, not its menus.
_HEAD = 300
#: How far a window's edge moves to reach a space.
_SNAP = 30


def brand(name: str) -> str:
    """The word a competitor's own domain will hold: "jane" for Jane App."""
    words = [w for w in re.findall(r"[a-z0-9]+", name.casefold()) if w not in _NOT_THE_NAME]
    return words[0] if words else ""


def own_site(name: str, url: Any) -> bool:
    """The address is the competitor's own, not an article or a namesake.

    The domain must open with the brand: a word inside it proves nothing, and on a live
    run artlybaristabot.com passed as the Portland cafe called Barista.
    """
    key = brand(name)
    if not key or not isinstance(url, str):
        return False
    label = base.registered_domain(url).split(".")[0]
    return label.startswith(key) or _DOMAIN_PREFIX.sub("", label).startswith(key)


#: A page priced for people, not firms: for a venture selling to businesses, a competitor's
#: "personal-nutrition-pricing" page tied with its /pricing page and gave the report its
#: consumer plan (2026-11-19).
_CONSUMER = re.compile(r"personal|consumer|home[-_ ]?use|student|family|families|kids|hobby",
                       re.I)


def _rank(url: str, title: str = "", business: bool = False) -> float:
    text = f"{urlparse(url).path} {title}".casefold()
    rank = next((i for i, word in enumerate(_PRICE_WORDS) if word in text), len(_PRICE_WORDS))
    return rank + 0.5 if business and _CONSUMER.search(text) else rank


def consumer_page(url: str, title: str = "") -> bool:
    return bool(_CONSUMER.search(f"{urlparse(url).path} {title}"))


def best_hit(name: str, hits: Any, business: bool = False) -> str | None:
    """The competitor's own page among the search results, its pricing page first."""
    own = [h for h in hits or [] if isinstance(h, dict) and own_site(name, h.get("url"))]
    return min(own, key=lambda h: _rank(h["url"], str(h.get("title") or ""), business))["url"] \
        if own else None


def price_link(links: list[str], business: bool = False) -> str | None:
    """The site's own link most likely to hold prices."""
    priced = [u for u in links if _rank(u) < len(_PRICE_WORDS)]
    return min(priced, key=lambda u: (_rank(u, business=business), len(u))) if priced else None


def price_spots(text: str) -> list[tuple[int, int]]:
    """Where amounts of money are on a page, as (start, end), one for each amount, in every
    currency the pack knows: a sign or a code before the number (`money.amounts`, "CHF 24",
    "₹450"), or after it ("24,90 €", "1,980￥", "24 CHF", "120 kr", "45p"). The old test knew
    only $, € and £ before the number, so a page priced any other way was cut at its top and
    said to show no prices. Matches of one amount by several patterns ("$24 USD") are one."""
    spans = sorted(m.span() for rx in _price_patterns() for m in rx.finditer(text)
                   if not _a_word_code(text, m))
    merged: list[tuple[int, int]] = []
    for a, b in spans:
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else:
            merged.append((a, b))
    return merged


@lru_cache(maxsize=1)
def _price_patterns() -> tuple[re.Pattern, ...]:
    from .. import money

    # Not the marks that are only spacing or direction in the standard table.
    marks = sorted((s for s in money.signs() if not s.isalnum() and s.strip(" \u200b\u200e\u200f")),
                   key=len, reverse=True)
    after = "|".join(re.escape(m) for m in marks)
    codes = "|".join(sorted(money.in_use()))
    return (
        _PRICE,
        money.amounts(),
        # A sign after the number: "24,90 €", "24,90€", "1,980円".
        re.compile(rf"(?<![\d.,])\d[\d,.\s]*?\d?\s?(?:{after})"),
        # A code after the number, "24 CHF", and kr and zł written as most shops write them.
        re.compile(rf"(?<![\d.,])\d(?:[\d,.]*\d)?\s?(?:{codes}|kr|zł)\b"),
        # Pence: "45p", never "1080p" or a page number with more figures.
        re.compile(r"(?<![\d.,])\d{1,2}p\b"),
    )


def _a_word_code(text: str, match: re.Match) -> bool:
    """A code that is also a word in capitals ("4 ALL NEW", "10 TOP PICKS"): the amount is
    taken only when no capital word follows it."""
    found = match.group(0)
    if not re.search(r"[A-Z]{3}$", found):
        return False
    return bool(re.match(r"\s+[A-Z]{2,}\b", text[match.end():]))


def shows_prices(text: str) -> bool:
    return bool(price_spots(text))


def price_cut(text: str, limit: int) -> tuple[str, int, int]:
    """The page cut to `limit`, keeping the text around its prices, with how many amounts
    the page holds and how many of them the cut keeps whole.

    A pricing page often opens with thousands of characters of navigation and feature
    copy: one live page showed its first price at character 8,286, past the cut the
    writer used to get. So the top of the page is kept only for its name, the text round
    each amount is kept from word to word, and windows that touch are joined: a list of
    prices a few characters apart is one stretch of the page, read once, not the same
    lines over and over. Each stretch is the page's own text, so a quote from it is found
    on the page, and none ends inside an amount.
    """
    spans = price_spots(text)
    if len(text) <= limit:
        return text, len(spans), len(spans)
    if not spans:
        return _to_word(text, 0, limit), 0, 0
    head = _to_word(text, 0, _HEAD)
    head = text[:_clear_of(spans, len(head))]
    runs = _runs(text, [a for a, _ in spans], len(head))
    room = limit - len(head)
    chosen: list[tuple[int, int]] = []
    # The stretches with most amounts for their length first, then laid back in page order.
    for start, end in sorted(runs, key=lambda r: -_count(spans, r) / (r[1] - r[0])):
        cost = end - start + len(_GAP)
        if cost <= room:
            chosen.append((start, end))
            room -= cost
        elif room > _BEFORE + _AFTER + len(_GAP):
            cut = _clear_of(spans, start + len(_to_word(text, start, room - len(_GAP))))
            if cut > start:
                chosen.append((start, cut))
                room -= cut - start + len(_GAP)
        if room <= len(_GAP):
            break
    chosen.sort()
    kept = _count(spans, (0, len(head))) + sum(_count(spans, r) for r in chosen)
    return _GAP.join([head, *(text[a:b] for a, b in chosen)]), len(spans), kept


def _clear_of(spans: list[tuple[int, int]], end: int) -> int:
    """`end`, moved back to before an amount it would cut through: "£869.99" is never "£86"."""
    for a, b in spans:
        if a < end < b:
            return a
    return end


def price_text(text: str, limit: int) -> str:
    return price_cut(text, limit)[0]


def _to_word(text: str, start: int, size: int) -> str:
    """At most `size` characters from `start`, ending at a word's end where one is near."""
    piece = text[start:start + size]
    if start + size >= len(text):
        return piece
    space = piece.rfind(" ")
    return piece[:space] if space > size // 2 else piece


def _runs(text: str, spots: list[int], after: int) -> list[tuple[int, int]]:
    """The text round each amount, from the start of a word to the end of one, joined where
    they touch, and none inside the kept top of the page."""
    runs: list[tuple[int, int]] = []
    for spot in spots:
        start = max(after, spot - _BEFORE)
        end = min(len(text), spot + _AFTER)
        if start >= end:
            continue
        # To a word's edge, a few characters at most: a window must not start inside a
        # number ("1,299" read as "299"), nor run on through a page with no spaces.
        low, high = max(after, start - _SNAP), min(len(text), end + _SNAP)
        while start > low and not text[start - 1].isspace():
            start -= 1
        while end < high and not text[end].isspace():
            end += 1
        if runs and start <= runs[-1][1] + len(_GAP):
            runs[-1] = (runs[-1][0], max(end, runs[-1][1]))
        else:
            runs.append((start, end))
    return runs


def _count(spans: list[tuple[int, int]], run: tuple[int, int]) -> int:
    """The amounts wholly inside a stretch."""
    return sum(1 for a, b in spans if run[0] <= a and b <= run[1])


def _searches(name: str, category: Any, local: bool = False) -> list[str]:
    """Ways to find a site, best first. The trade tells Rover from Land Rover, and one try
    is not enough: results change between calls, and Jane App's site came back 1 time in 6."""
    trade = [f"{name} {category} pricing"] if category else []
    return [*trade, f"{name} pricing", f"{name} menu" if local else f"{name} official website"]


_RAN_OUT = "the calls for pricing ran out before it"


def gather(goal: str, *, context: str, registry: Any = None, **_: Any) -> AgentResult:
    """The pages for one pricing section, in the shape the agent loop returns.

    Only pages read count as evidence. Search results find a page and are dropped, so a
    price seen in a snippet can never be cited as confirmed. A competitor left without
    prices gets a failed step saying why.
    """
    if registry is None:
        from ..open_tools import research_tools
        registry = research_tools()
    result = AgentResult(goal=goal, answer="")
    calls, failure, no_site = 0, "", ""
    unread: dict[str, str] = {}
    moved: dict[str, str] = {}
    priced: set[str] = set()

    def call(tool: str, **args: Any) -> Any:
        nonlocal calls, failure
        calls += 1
        charge_tool_call()
        evidence = registry[tool].fn(**args)
        failure = evidence.error or ""
        return None if evidence.error else evidence.payload

    def missed(name: str, why: str, layer: str | None = None, cause: str = "") -> None:
        result.steps.append(Step(len(result.steps), "pricing_lookup", {"competitor": name},
                                 False, "", why))
        if layer:
            # A failed read or a redirect is entered where the page was read (open_tools.recorded).
            run_files.fault(layer, f"{name}: {why}", tool="pricing_lookup", effect="no price for this rival",
                            **({"cause": cause} if cause else {}))

    def site_of(name: str, venture: dict) -> str | None:
        nonlocal no_site
        no_site = "it was chosen to be priced and the search found no site of its own"
        for query in _searches(name, venture.get("product"), bool(venture.get("local"))):
            if calls + 2 > MAX_CALLS:
                no_site = _RAN_OUT
                return None
            hits = call("web_search", query=query)
            if hits is None:
                no_site = "the search for its site failed"
            if url := best_hit(name, hits, business):
                return url
        return None

    def read(name: str, url: str) -> list[str]:
        page = call("read_page", url=url, max_chars=MAX_PAGE_CHARS)
        if not isinstance(page, dict):
            unread[name] = failure or "no page came back"
            return []
        if isinstance(page.get("landed"), str):
            # Still read: a page that moved on its own site can hold the prices. But the
            # reader is told that what was read is not the page first found.
            moved.setdefault(name, page["landed"])
        content, on_page, kept = price_cut(page["content"], PAGE_CHARS)
        if on_page:
            priced.add(name)
        cut = {"cut": True, "amounts_on_page": on_page, "amounts_kept": kept} \
            if len(content) < len(page["content"]) else {}
        result.evidence.append(Evidence(
            source="read_page", category="scrape", count=1,
            payload={"url": url, "competitor": name, "content": content, **cut}))
        return page["links"]

    opened = []
    brief = json.loads(context)
    venture = brief.get("venture") or {}
    business = bool(venture.get("business_buyers"))
    for competitor in brief["competitors"]:
        name, url = competitor["name"], competitor.get("url")
        if not own_site(name, url):
            url = site_of(name, venture)
        if url and calls < MAX_CALLS:
            opened.append((name, url, read(name, url)))
        else:
            # Three things the reader is told in the same words, and the record tells apart:
            # the search for its site broke (the tool); the calls for pricing ran out before
            # it; or a place among the rivals to price went to one with no site to find.
            cause = _RAN_OUT if url else no_site
            missed(name, "no website of its own was found",
                   run_files.TOOL if "failed" in cause else run_files.ORCHESTRATOR, cause)
    for name, url, links in opened:
        # A business buyer who landed on a consumer pricing page tries the plain one too.
        wrong_plan = business and consumer_page(url)
        link = (price_link(links, business) if _rank(url) >= _IS_PRICE_PAGE or wrong_plan
                else None)
        if wrong_plan and link and consumer_page(link):
            link = None
        guess = not link and name not in priced and name not in unread
        if guess:
            parts = urlparse(url)
            link = f"{parts.scheme}://{parts.netloc}/pricing"
        if link and base.norm_url(link) != base.norm_url(url) and calls < MAX_CALLS:
            read(name, link)
            if guess:  # A site with no such page was still read.
                unread.pop(name, None)
    for name, landed in moved.items():
        missed(name, f"the address found for it led to another page ({landed}), so what was read "
                     "may not be the page first found")
    for name in dict.fromkeys(name for name, _, _ in opened):
        if name in unread and name not in priced:
            missed(name, f"its website could not be read ({unread[name]})")
        elif name not in priced:
            missed(name, "its pages show no prices without a browser", run_files.TOOL)
    result.completed, result.stop_reason = True, "done"
    return result
