"""How a venture reaches its customers, and whether its landscape has a rival for each way.

A rival of a way of selling is a seller that way's customers could buy from instead. So
every way the business sells by needs one in the landscape, or the report says that none
was found: a rival met in person where the business is met in person, a rival that sells
online or by delivery where nobody travels for the sale.

Found 2026-11-19: every in-person venture in the audit was compared only with rivals on its
own street. A shop selling cleaning products by weight never met the brands that post
refills. So a business met in person is also asked for a rival that sells online.

Found 2026-12-08: that was the only check. A business nobody travels for got no search, no
word to the researcher and no check, and one whose landscape listed only shops near its
founder went through in silence. The reverse is not asked: an online business does not
have to list shops.
"""
from __future__ import annotations

import re
from typing import Any

from . import base, competitor_count

IN_PERSON, ONLINE, BOTH = "in_person", "online", "both"
#: How many search results reach the researcher as leads.
LEADS = 6


def venture_channel(context: dict) -> str | None:
    """in_person, online or both, from the survey's record (reach.py); None when it has
    none. Lists of words read the delivery answer until 2026-12-08, and a second list
    guessed "local unless it sounds like software" when that answer was empty."""
    from .. import reach

    return reach.of(context).channel()


def sold_by(context: dict) -> frozenset[str]:
    """The ways the business sells today, as the landscape names a rival's: in_person,
    online, or both of them. Empty when the survey holds no record."""
    channel = venture_channel(context)
    return frozenset({IN_PERSON, ONLINE} if channel == BOTH else {channel} if channel else ())


def _wanted(context: dict) -> list[tuple[str, bool]]:
    """Each kind of rival the landscape needs, and whether the business itself sells that
    way: its own ways, and for a business met only in person, online too."""
    sold = sold_by(context)
    wanted = [(way, True) for way in (IN_PERSON, ONLINE) if way in sold]
    if sold == {IN_PERSON}:
        wanted.append((ONLINE, False))
    return wanted


def _lacking(context: dict, rivals: Any) -> list[tuple[str, bool]]:
    rows = rivals if isinstance(rivals, list) else []
    listed = {r["channel"] for r in rows if isinstance(r, dict) and isinstance(r.get("channel"), str)}
    return [(way, own) for way, own in _wanted(context) if not listed & {way, BOTH}]


_ASK = {
    (IN_PERSON, True): "the venture serves customers in person, and no rival listed does. "
                       "Research the sellers near enough for the same customers to go to "
                       "instead, and list them with channel in_person, or state plainly that "
                       "none was found.",
    (ONLINE, True): "the venture sells online or by delivery, and no rival listed does. A "
                    "seller that only serves people who visit it is not a rival for those "
                    "customers. Research the sellers its customers could buy the same thing "
                    "from online, by post or by subscription, and list them with channel "
                    "online, or state plainly that none was found.",
    (ONLINE, False): "the venture serves customers in person, and no rival listed sells "
                     "online or by delivery. Research sellers customers could buy the same "
                     "thing from online, by post or by subscription, and list them with "
                     "channel online, or state plainly that none was found.",
}
_NONE = {
    (IN_PERSON, True): "No rival that customers could go to in person instead was found in this "
                       "research, so the business is not compared with one here.",
    (ONLINE, True): "No rival selling the same thing online or by delivery was found in this "
                    "research, so the business is not compared with one that sells the way it does.",
    (ONLINE, False): "No rival selling the same thing online or by delivery was found in this "
                     "research, so customers who might buy it that way are not compared here.",
}
#: Kept by name: what a report from before 2026-12-08 says.
NONE_FOUND = _NONE[(ONLINE, False)]


def missing(context: dict, rivals: Any) -> str | None:
    """What the landscape writer is told when a way the business sells by has no rival
    listed; None when each has one, or the survey holds no record."""
    lacking = _lacking(context, rivals)
    return "competitive_landscape: " + " Also: ".join(_ASK[k] for k in lacking) if lacking else None


def none_found(context: dict, rivals: Any) -> list[str]:
    """What the report says, a sentence for each way that still has no rival."""
    return [_NONE[k] for k in _lacking(context, rivals)]


def search_query(context: dict) -> str | None:
    """The search for sellers nobody has to travel to: the trade, sold online, in the
    business's country. The country is the record's; "UK" was added when a pound sign
    appeared in the answers, and no other country was ever named (2026-12-08)."""
    from .. import money, reach

    category = competitor_count.category_phrase(context)
    if not category:
        return None
    found = reach.of(context)
    anywhere = any(w.where == "world" for w in found.now())
    country = "" if anywhere else money.country_name(found.country)
    words = category if "online" in category.lower().split() else f"{category} online"
    return f"{words}{' ' + country if country else ''}"


def leads(context: dict, registry: Any = None) -> list[dict]:
    """Search results naming possible rivals that sell online: for a business nobody
    travels for, the rivals on its own way of selling; for one met in person, the sellers
    in the way it does not use. None for a business with no record.

    Leads, not sources: the researcher reads the pages it uses. Empty on any failure.
    """
    if not sold_by(context):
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
    except Exception as exc:  # noqa: BLE001 - a lead search must never stop the section
        from treadle import run_files
        # Kept, because an empty list here reads downstream as "no sellers were found".
        run_files.note_exception("lead search", exc, layer=run_files.TOOL, tool="web_search",
                                 effect="no sellers were handed to the researcher")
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


def _said(names: tuple) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def routes_said(context: dict) -> list[str]:
    """Where the rivals of each way the business sells by are, a sentence for each kind of
    way, for whoever researches the landscape."""
    from .. import money, reach

    found = reach.of(context)
    near, far = [], []
    for route in found.routes():
        way = route.way
        names = _said(way.names) if way.names else ""
        if route.rivals != "web":
            near.append(names)
        if route.rivals != "map":
            country = money.country_name(found.country)
            far.append("anywhere" if way.where == "world" else
                       f"across the whole country ({country})" if way.where == "country" and country
                       else "across the whole country" if way.where == "country"
                       else f"in and around {names}" if names else "")
    said = []
    if near:
        places = _said(tuple(dict.fromkeys(n for n in near if n)))
        said.append(f"The venture serves customers in person{' around ' + places if places else ''}. "
                    "Its rivals on this route are sellers near enough for the same customers to go "
                    "to instead: list them with channel in_person.")
    if far:
        where = _said(tuple(dict.fromkeys(w for w in far if w)))
        said.append("The venture sells without anyone travelling, online or by delivery, to "
                    f"customers {where or 'wherever they are'}. Its rivals on this route are the "
                    "sellers those customers can buy the same thing from the same way: research "
                    "them, read their pages, and list them with channel online. A seller that only "
                    "serves people who visit it, or whom it visits, in one area is not a rival on "
                    "this route.")
    elif near:
        said.append("Also research rivals customers could buy the same thing from online, by "
                    "post or by subscription, read their pages, and list them with channel online.")
    return said
