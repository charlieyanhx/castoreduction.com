"""Rivals, graded: how close each one is to the business, worked out in code.

The rule. How close a rival is is how much of the business's custom it could take, and
four things decide that. Each has its own evidence:

  need     does it meet the same need of the customer?         judged, with a quote
  offer    with the same thing, a similar one, a different     judged, with a quote
           one, or by buying nothing at all?
  buyers   for the same buyers?                                judged, with a quote
  access   can those buyers get it the way they get the        measured: the way it sells
           business's own?                                     against the ways the business
                                                               sells, and where the map puts it

The writer answers the first three for each rival and copies the words it answered from:
words on a page the research read, in a search result, or in the founder's own answers.
Code finds those words; answers resting on words found nowhere are dropped. Code measures
the fourth. The label follows from the four and nobody chooses it:

  direct             the same need, the same or a similar thing, the same buyers, and
                     reached the way the business is
  close              the same kind of thing for the need, but through other access, to only
                     some of the buyers, or for part of the need
  substitute         a different thing that meets the need
  status quo         what customers do without buying: nothing, or it themselves
  not a competitor   another need, or other buyers

The levels are the textbook levels of competition (the same form of product, the same
class, any product for the need, anything for the money), a substitute is "the same need
met another way", and access is asked the way competition authorities ask it: could these
buyers turn to that seller.

Before 2026-12-08 the writer gave each rival one word, "direct" or "indirect", that
nothing defined. On the stored reports the same rival got both words from two runs of the
same answers 8 times in 23, and a row of local sellers of the same service was "indirect"
in one report and "direct" in the next. Pricing ranked on the word.

This module reads the landscape and the map count and writes nothing: every reader calls
`graded`, so there is one answer.
"""
from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

from . import base

NEED = ("same", "partly", "different")
OFFER = ("same", "similar", "different", "none")
BUYERS = ("same", "some", "different")
CHOICES = {"need": NEED, "offer": OFFER, "buyers": BUYERS}

DIRECT, CLOSE, SUBSTITUTE, STATUS_QUO = "direct", "close", "substitute", "status_quo"
NOT_A_RIVAL, UNGRADED = "not_a_competitor", "ungraded"
LABELS = (DIRECT, CLOSE, SUBSTITUTE, STATUS_QUO, NOT_A_RIVAL, UNGRADED)
#: What a founder reads for each label.
WORDS = {DIRECT: "Direct rival", CLOSE: "Close rival", SUBSTITUTE: "Substitute",
         STATUS_QUO: "What customers do now", NOT_A_RIVAL: "Not a rival",
         UNGRADED: "Not graded"}
#: The order rivals are priced in: the same kind of thing first, whatever the access. A
#: habit has no price, and a seller for another need is not compared.
_PRICED = (DIRECT, CLOSE, UNGRADED, SUBSTITUTE)

IN_PERSON, ONLINE, BOTH = "in_person", "online", "both"
_WAYS = {IN_PERSON: frozenset({IN_PERSON}), ONLINE: frozenset({ONLINE}),
         BOTH: frozenset({IN_PERSON, ONLINE})}
SAME, DIFFERENT, UNKNOWN = "same", "different", "unknown"
WITHIN, BEYOND = "within", "beyond"

#: What the founder is taken to have said of a rival they named, when the research read
#: nothing about it: the survey asks "which company does the closest thing to this?".
_NAMED = {"need": "same", "offer": "similar", "buyers": "same"}


# --------------------------------------------------------------------------- the label
def label(need: str | None, offer: str | None, buyers: str | None, access: str = UNKNOWN) -> str:
    """The label the four answers give. Access demotes a rival only when it was measured
    and differs: an unmeasured one is not evidence either way."""
    if need not in NEED or offer not in OFFER or buyers not in BUYERS:
        return UNGRADED
    if need == "different":
        return NOT_A_RIVAL
    if offer == "none":
        return STATUS_QUO
    if buyers == "different":
        return NOT_A_RIVAL
    if offer == "different":
        return SUBSTITUTE
    if need == "same" and buyers == "same" and access != DIFFERENT:
        return DIRECT
    return CLOSE


def access(channel: str | None, sold_by: frozenset[str], reach: str | None) -> str:
    """Whether the business's buyers can get the rival's offer the way they get the
    business's own: it sells a way the business sells and, where that way is in person
    only, the map puts it within the business's reach. In person and not on the map at all
    is not measured: it was taken as within reach until 2026-12-09, and the report said a
    rival nobody had placed was "reached the way the business is"."""
    ways = _WAYS.get(channel) if isinstance(channel, str) else None
    if not ways or not sold_by:
        return UNKNOWN
    shared = ways & sold_by
    if not shared or (shared == {IN_PERSON} and reach == BEYOND):
        return DIFFERENT
    if shared == {IN_PERSON} and reach != WITHIN:
        return UNKNOWN
    return SAME


def _channel(value: Any) -> str | None:
    return value if isinstance(value, str) and value in _WAYS else None


# --------------------------------------------------------------------------- the quote
def _norm(text: Any) -> str:
    from ..quantity import _norm as norm

    return norm(text) if isinstance(text, str) else ""


_GAP = re.compile(r"\s*(?:\.{3,}|\u2026)\s*")


def _parts(quote: str) -> list[str]:
    """The stretches of copied words in a quote: a writer marks what it left out with an
    ellipsis and ends on a full stop the page may not have there."""
    return [p for p in (part.strip(" .,;:!?\"'()") for part in _GAP.split(quote)) if p]


def _says_nothing(quote: str, name: str) -> bool:
    """A quote that cannot say what a rival sells: its own name, or one more word. The name
    is on every page that lists it, and one word is on every page there is."""
    words = lambda t: re.findall(r"[a-z0-9]+", t.casefold())                 # noqa: E731
    return len(set(words(quote)) - set(words(name))) < 2


def _found(quote: str, pages: Mapping[str, str], named: str | None, words: Mapping[str, str],
           other: Sequence[str]) -> tuple[str | None, str | None]:
    """Where the quote is written, all of it in one text: ("page", its address), ("search",
    None) for anything else the research was handed, ("founder", None) for the founder's
    answers."""
    from ..quantity import _find

    parts = _parts(quote)

    def written(text: Any) -> bool:
        text = _norm(text if isinstance(text, str) else str(text))
        return bool(parts) and all(_find(part, text) is not None for part in parts)

    order = ([named] if named in pages else []) + [u for u in pages if u != named]
    for url in order:
        if written(pages[url]):
            return "page", url
    if any(written(said) for said in words.values()):
        return "founder", None
    if any(written(text) for text in other):
        return "search", None
    return None, None


def grounded(entry: Mapping[str, Any], *, pages: Mapping[str, str], words: Mapping[str, str],
             other: Sequence[str] | str = ()) -> dict:
    """A landscape entry as the report may use it: each answer one of its choices, and all
    three kept only when the words the writer says it answered from are found in what the
    research read or the founder wrote. A paraphrase is the writer's guess at what the
    rival is. The rival stays listed either way; ungrounded, it is not graded."""
    out = {k: v for k, v in entry.items() if k != "kind"}
    out["channel"] = _channel(entry.get("channel"))
    for field, choices in CHOICES.items():
        value = entry.get(field)
        value = value.strip().lower() if isinstance(value, str) else None
        out[field] = value if value in choices else None
    quote = _norm(entry.get("quote"))
    name = entry.get("name") if isinstance(entry.get("name"), str) else ""
    where = url = None
    if quote and not _says_nothing(quote, name):
        named = entry.get("quote_url") if isinstance(entry.get("quote_url"), str) else None
        from .base import norm_url

        by_url = {norm_url(u): u for u in pages}
        texts = [other] if isinstance(other, str) else [t for t in other if isinstance(t, str)]
        where, url = _found(quote, pages, by_url.get(norm_url(named)) if named else None, words, texts)
    out["quote_in"], out["quote_url"] = where, url
    if where is None:
        out.update({field: None for field in CHOICES})
    return out


# --------------------------------------------------------------------------- graded
def _fold(name: str) -> str:
    return re.sub(r"\s+", " ", name).strip().casefold()


def _listed(context: Mapping[str, Any]) -> list[dict]:
    raw = ((base.upstream(context, "competitive_landscape") or {}).get("metrics") or {}).get(
        "competitors")
    seen, out = set(), []
    for item in raw if isinstance(raw, list) else []:
        name = item.get("name") if isinstance(item, dict) else None
        if isinstance(name, str) and _fold(name) and _fold(name) not in seen:
            seen.add(_fold(name))
            out.append(item)
    return out


def _on_the_map(context: Mapping[str, Any]) -> tuple[list[tuple[str, dict]], str]:
    """Every place the map count holds, with where it fell: counted in the trade within
    reach, within reach in another trade, or beyond."""
    data = (base.upstream(context, "competitor_count") or {}).get("data") or {}
    places = []
    for key, reach, counted in (("competitors", WITHIN, True), ("other_places", WITHIN, False),
                                ("beyond", BEYOND, False)):
        for place in data.get(key) if isinstance(data.get(key), list) else []:
            if isinstance(place, dict) and isinstance(place.get("name"), str):
                places.append((_fold(place["name"]), {"reach": reach, "counted": counted,
                                                      "km": place.get("km")}))
    unit = data.get("distance_unit") if data.get("distance_unit") in ("km", "mi") else "km"
    return places, unit


def _place(name: str, places: list[tuple[str, dict]]) -> dict:
    """The map's place for a rival: the one of the same name, else the only one whose name
    carries every word of the rival's or the other way about ("Halden Refills" and "Halden
    Refills - Marlow Cross"). Two places that could each be it settle nothing, and letters
    that merely start alike ("A" and "A1 Cycles") are not the same name."""
    from .competitor_count import _name_words

    folded = _fold(name)
    exact = next((p for n, p in places if n == folded), None)
    if exact:
        return exact
    words = _name_words(name)
    close = [p for n, p in places if words and _name_words(n)
             and (words <= _name_words(n) or _name_words(n) <= words)]
    return close[0] if len(close) == 1 else {}


def _far(km: Any, unit: str) -> str:
    """How far a rival is, measured on the map, in the founder's unit (`reach.far`)."""
    from .. import reach

    return reach.far(km, unit, measured=True)


_HOW = {IN_PERSON: "in person", ONLINE: "online or by delivery", BOTH: "in person and online"}


def _reason(rival: dict, sold_by: frozenset[str], unit: str) -> str:
    kind, differs = rival["label"], []
    if kind == UNGRADED:
        return "Nothing the research read says what it sells or to whom, so it is not graded."
    if rival.get("floor") == "map":
        return ("The map lists it in the same trade within the business's reach, so it stays "
                "a rival whatever was judged of it.")
    if rival.get("floor") == "named":
        return "The founder named it as a rival, so it stays one whatever was judged of it."
    if kind == NOT_A_RIVAL:
        return ("It meets a different need." if rival["need"] == "different"
                else "It sells to different buyers.")
    if kind == STATUS_QUO:
        return "What customers do without buying this."
    if kind == SUBSTITUTE:
        return "A different thing that meets the same need."
    if kind == DIRECT:
        return "The same need, the same kind of thing, the same buyers" + (
            ", reached the way the business is." if rival["access"] == SAME
            else "; how it is reached was not measured.")
    if rival["need"] == "partly":
        differs.append("it meets part of the need")
    if rival["buyers"] == "some":
        differs.append("it sells to some of the same buyers")
    if rival["access"] == DIFFERENT:
        if rival["reach"] == BEYOND and _WAYS.get(rival["channel"], frozenset()) & sold_by:
            far = _far(rival.get("km"), unit)
            differs.append(f"it is {far} away, beyond the business's reach" if far
                           else "it is beyond the business's reach")
        else:
            differs.append(f"it sells {_HOW.get(rival['channel'], 'another way')} and the business does not")
    return "The same kind of thing, but " + " and ".join(differs or ["not on every count"]) + "."


def _named_by_founder(context: Mapping[str, Any]) -> list[dict]:
    """Every rival the founder named with its shape, past the cap on map lookups too: the
    cap is on what is looked up, not on what the founder said."""
    from .competitor_count import named

    try:
        return named(dict(context))
    except Exception:                                        # a record too broken to read names from
        return []


def _a_kind(name: str, founder: list[dict]) -> bool:
    """Whether a listed rival is a kind of business, not one. A name the founder gave keeps
    the shape the founder's own words have: one typed all in lowercase is not made a kind
    because a writer would have used capitals. Any other name is a kind by its shape."""
    from . import rival_names
    from .competitor_count import is_named

    said = [n for n in founder if is_named(n["name"], name)]
    if said:
        return any(n["shape"] == rival_names.KIND for n in said)
    return rival_names.is_kind(name)


#: What the grid and the reason say of a kind of business.
KIND_REASON = ("A kind of seller, not one business. It is kept as an alternative in the words "
               "it was named in; it has no single price and is not counted as one seller.")


def graded(context: Mapping[str, Any]) -> list[dict]:
    """The landscape's rivals, each with how it is reached and the label that follows.

    An entry written before the grades (it holds none of the three answers) is returned
    with no label and the writer's old word under "legacy": it is never regraded from
    nothing."""
    from . import channels
    from .competitor_count import is_named

    listed = _listed(context)
    if not listed:
        return []
    sold = channels.sold_by(dict(context))
    places, unit = _on_the_map(context)
    founder = _named_by_founder(context)
    out = []
    for item in listed:
        name = item["name"].strip()
        channel = _channel(item.get("channel"))
        legacy = item.get("kind") if item.get("kind") in ("direct", "indirect") else None
        if not any(f in item for f in CHOICES):
            out.append({"name": name, "url": item.get("url"), "channel": channel, "label": None,
                        "legacy": legacy})
            continue
        place = _place(name, places)
        named = any(is_named(said["name"], name) for said in founder)
        answers = {f: item.get(f) if item.get(f) in CHOICES[f] else None for f in CHOICES}
        if named:
            answers = {f: answers[f] or _NAMED[f] for f in CHOICES}
        rival = {"name": name, "url": item.get("url"), "channel": channel, **answers,
                 "why": item.get("why") if isinstance(item.get("why"), str) else None,
                 "quote": item.get("quote") if item.get("quote_in") else None,
                 "quote_in": item.get("quote_in"), "quote_url": item.get("quote_url"),
                 "reach": place.get("reach"), "km": place.get("km"), "named": named,
                 "legacy": None}
        rival["access"] = access(channel, sold, rival["reach"])
        rival["label"] = label(rival["need"], rival["offer"], rival["buyers"], rival["access"])
        if rival["label"] != STATUS_QUO and _a_kind(name, founder):
            # No one price and not one seller, whatever its label (`priceable`, share).
            rival["kind"] = True
            if rival["label"] in (DIRECT, CLOSE, NOT_A_RIVAL):
                # A kind of seller has no one place: a map listing that shares its words is
                # not it. A substitute keeps the reason that says what it is instead.
                rival.update({"reach": None, "km": None})
                rival["access"] = access(channel, sold, None)
                rival["label"] = label(rival["need"], rival["offer"], rival["buyers"], rival["access"])
        if rival["label"] == NOT_A_RIVAL and (named or (place.get("counted") and not rival.get("kind"))):
            # The founder's word and the map's listing are evidence too: one judgement does
            # not remove a rival either of them puts in the trade.
            rival["label"], rival["floor"] = CLOSE, "named" if named else "map"
        rival["reason"] = KIND_REASON if rival.get("kind") and rival["label"] in (DIRECT, CLOSE) \
            else _reason(rival, sold, unit)
        out.append(rival)
    return out


def is_graded(context: Mapping[str, Any]) -> bool:
    """Whether the landscape carries grades: False for one stored before them."""
    return any(r["label"] for r in graded(context))


def groups(context: Mapping[str, Any]) -> dict[str, list[str]]:
    """Names by the part each plays: rivalry is direct and close rivals, substitutes are
    substitutes and what customers do now, and left_out is what is not a rival."""
    rows = graded(context)
    pick = lambda *kinds: [r["name"] for r in rows if r["label"] in kinds]    # noqa: E731
    return {"direct": pick(DIRECT), "rivalry": pick(DIRECT, CLOSE),
            "substitutes": pick(SUBSTITUTE, STATUS_QUO), "left_out": pick(NOT_A_RIVAL),
            "ungraded": pick(UNGRADED)}


def priceable(context: Mapping[str, Any]) -> list[dict]:
    """The rivals whose prices are worth setting beside the founder's, closest first."""
    # A kind of business has no one price to set beside the founder's: pricing spent three
    # of its five places on kinds with no website (paid run, 2026-12-09).
    rows = [r for r in graded(context) if r["label"] in _PRICED and not r.get("kind")]
    return sorted(rows, key=lambda r: _PRICED.index(r["label"]))


# --------------------------------------------------------------------------- the grid
_SAYS = {"need": {"same": "The same need", "partly": "Part of the need", "different": "A different need"},
         "offer": {"same": "The same thing", "similar": "A similar thing",
                   "different": "A different thing", "none": "Nothing bought"},
         "buyers": {"same": "The same buyers", "some": "Some of the same buyers",
                    "different": "Different buyers"}}


def _access_words(rival: dict, unit: str) -> str:
    if rival.get("kind"):
        return "Not one seller, so how it is reached is not measured"
    how = _HOW.get(rival["channel"])
    far = _far(rival.get("km"), unit)
    parts = [f"Sells {how}" if how else "", f"{far} away" if far else ""]
    return ", ".join(p for p in parts if p)


def grid(context: Mapping[str, Any]) -> list[dict]:
    """One row a rival, a column a question, in words a founder reads, so they can disagree
    with one answer instead of a label. Empty for a list stored before the grades."""
    if not is_graded(context):
        return []
    _, unit = _on_the_map(context)
    rows = []
    for rival in graded(context):
        rows.append({
            "name": rival["name"], "label": WORDS[rival["label"]], "key": rival["label"],
            **{f: _SAYS[f].get(rival[f], "Not judged") for f in CHOICES},
            "access": _access_words(rival, unit), "reason": rival["reason"],
            **({"kind": True} if rival.get("kind") else {}),
            "said": rival["quote"] or "", "said_on": rival["quote_url"] or "",
            "said_by": {"page": "a page read", "search": "a search result",
                        "founder": "the founder's answers"}.get(rival["quote_in"], ""),
        })
    order = {key: n for n, key in enumerate(LABELS)}
    return sorted(rows, key=lambda r: order[r["key"]])
