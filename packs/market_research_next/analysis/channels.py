"""How a venture reaches its customers, and rivals in the channel it does not use.

Found 2026-11-19: every in-person venture in the audit was compared only with rivals on its
own street. The local count is a Places search by design, the planner briefed the landscape
from the founder's own list of rivals, and nothing asked about sellers that deliver, ship or
subscribe. A shop selling cleaning products by weight never met the brands that post
refills. Here code reads the venture's channel, finds leads in the other one, and says when
the landscape still has none.
"""
from __future__ import annotations

import re
from typing import Any

from . import base, competitor_count

IN_PERSON, ONLINE, BOTH = "in_person", "online", "both"
_IN_PERSON = re.compile(r"\bin[\s-]person\b|\bon[\s-]site\b|\bface[\s-]to[\s-]face\b|\bwalk[\s-]in\b|"
                        r"\bat\s+(?:the\s+|our\s+|my\s+|their\s+)?(?:customer'?s?|door|home|"
                        r"shop|store|studio|kitchen|premises|venue|markets?)\b", re.I)
_ONLINE = re.compile(r"\bonline\b|\bship(?:s|ping)?\b|\bdeliver(?:y|ed|s)?\b|\bpost(?:ed)?\b|"
                     r"\bweb(?:site)?\b|\bapp\b|\bremote(?:ly)?\b|\bvirtual(?:ly)?\b|\bsaas\b", re.I)
_BOTH = re.compile(r"\bboth\b|\bmix(?:ed)?\b|\bhybrid\b", re.I)
#: Words that make a venture with no channel answer something other than a local business.
_SOFTWARE = re.compile(r"\b(?:online|app|apps|software|platform|saas|website|web|ai|digital|"
                       r"subscription box|e-?commerce|marketplace)\b", re.I)


def _what_it_is(context: dict) -> str:
    facts = base.intake_facts(context)
    stated = " ".join(str(base.stated(context, k) or "") for k in ("product", "business_model"))
    return " ".join([stated, str(facts.get("description") or ""), str(facts.get("business_model") or "")])


#: How many search results reach the researcher as leads.
LEADS = 6


def venture_channel(context: dict) -> str | None:
    """in_person, online or both: from the survey's record when it has one (reach.py), else
    from the founder's delivery answer by the word lists above; None when unsaid."""
    from .. import reach

    found = reach.of(context)
    if found.known():
        return found.channel()
    said = competitor_count._delivery_mode(context)
    if not said.strip():
        # Never said, but a local business in a named place with nothing online about it:
        # in person. The channel question is optional, and skipping it lost the
        # online-rival search (2026-11-19). Software with a region named is not local.
        local = competitor_count.inapplicable(context) is None
        return IN_PERSON if local and not _SOFTWARE.search(_what_it_is(context)) else None
    person, online = bool(_IN_PERSON.search(said)), bool(_ONLINE.search(said))
    if _BOTH.search(said) or (person and online):
        return BOTH
    if online:
        return ONLINE
    return IN_PERSON if person else None


def missing(context: dict, rivals: Any) -> str | None:
    """What the landscape writer is told when an in-person venture has no rival that sells
    online; None when it has one, or the venture is not in person only."""
    if venture_channel(context) != IN_PERSON:
        return None
    listed = [r for r in rivals or [] if isinstance(r, dict)]
    if any(r.get("channel") in (ONLINE, BOTH) for r in listed):
        return None
    return ("competitive_landscape: the venture serves customers in person, and no rival listed "
            "sells online or by delivery. Research sellers customers could buy the same thing "
            "from online, by post or by subscription, and list them with channel online, or "
            "state plainly that none was found.")


NONE_FOUND = ("No rival selling the same thing online or by delivery was found in this "
              "research, so customers who might buy it that way are not compared here.")


def search_query(context: dict) -> str | None:
    """The search for rivals in the other channel: the trade, sold online, in the country."""
    category = competitor_count.category_phrase(context)
    if not category:
        return None
    said = " ".join(str(v) for v in base.intake_facts(context).values())
    where = " UK" if "£" in said else ""
    return f"{category} online{where}"


def leads(context: dict, registry: Any = None) -> list[dict]:
    """Search results naming possible rivals that sell online, for an in-person venture.

    Leads, not sources: the researcher reads the pages it uses. Empty on any failure.
    """
    if venture_channel(context) != IN_PERSON:
        return []
    query = search_query(context)
    if not query:
        return []
    try:
        from treadle.execution_limits import charge_tool_call

        if registry is None:
            from ..open_tools import research_tools
            registry = research_tools()
        charge_tool_call()
        evidence = registry["web_search"].fn(query=query)
    except Exception:  # noqa: BLE001 - a lead search must never stop the section
        return []
    if getattr(evidence, "error", None):
        return []
    payload = getattr(evidence, "payload", None)
    hits = payload.get("results") if isinstance(payload, dict) else payload
    found = []
    for hit in hits if isinstance(hits, list) else []:
        if isinstance(hit, dict) and isinstance(hit.get("url"), str):
            found.append({"title": str(hit.get("title") or ""), "url": hit["url"]})
    return found[:LEADS]
