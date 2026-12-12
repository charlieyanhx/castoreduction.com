"""How a business reaches its customers, as one typed record.

Until 2026-12-08 this was guessed from two free-text answers by word lists, in two modules
with different lists. A founder who wrote that an online shop had no physical premises was
read as selling in person, because "physical" was on a list of in-person words: the shop
was given a map search round a sentence and a count of the shops near nowhere. (The words
quoted in these modules and their tests are made up to the same shape; no founder's own
are kept in this repository.) Sixteen made-up businesses run
through that code got one fully right.

A business is not one of two kinds. It reaches customers in one or more ways, and each way
is a point on the same lines: what moves to make the sale (the customer, the business,
goods, or only information), where the customers are (a place, a region, a country, the
world), how far, whether it sells that way now or plans to, who buys, and who is there to
buy (people who live nearby, or visitors). A stall, a web shop and a wholesale round are
three ways of one business, each with rivals of its own.

The record is asked for, not guessed: ticked in the survey, or read once from answers
already given, where each way must quote the founder's own words (reach_reader.py). Code
checks it here, and every tool that needs to know where the customers are reads this
record and nothing else. What does not fit is asked about, never forced into the nearest
box (questions).

The method a way is given follows where its customers are, and nothing else:
  a place     -> a catchment round it
  a region    -> the region's own boundary
  a country or the world -> the market as a whole
(docs/treadle/SPECTRUM_PLAN_2026-12-08.md, step 2.)
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Mapping

#: What moves to make the sale.
MOVES = ("customer", "business", "goods", "information")
#: Where the customers are.
WHERE = ("point", "region", "country", "world")
WHEN = ("now", "planned")
BUYERS = ("public", "business", "both")
#: Who is there to buy: people who live nearby, or people passing through.
PRESENT = ("residents", "visitors", "both")
SOURCES = ("ticked", "read")
#: The key a question about the record is asked and answered under.
ASKED = "reach"

_METHOD = {"point": "catchment", "region": "regional", "country": "market", "world": "market"}
#: What a sale is centred on. Where the customer travels it is the business; where the
#: business or its goods travel it is the customers; information has no centre. Regulators
#: draw markets the same way: round suppliers when customers travel, round customers when
#: suppliers deliver.
_CENTRE = {"customer": "business", "business": "customers", "goods": "customers", "information": None}
_IN_PERSON = frozenset({"customer", "business"})


@dataclass(frozen=True)
class Way:
    """One way the business reaches customers."""
    moves: str
    where: str
    names: tuple[str, ...] = ()
    #: The wider area the named places sit in (a county, a state, a country), when the
    #: founder gives one. It says which Ludlow; it is not a place to search round.
    within: str = ""
    km: float | None = None
    minutes: float | None = None
    #: The unit the founder gave the distance in, for saying it back: "mi" or "km".
    unit: str = "km"
    when: str = "now"
    buyers: str = "public"
    present: str = "residents"
    source: str = "ticked"
    said: str = ""
    field: str = ""
    #: The other answers that named this way: one way said in two answers is one way, and
    #: both answers are known to have given it.
    also: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"moves": self.moves, "where": self.where, "names": list(self.names),
                               "when": self.when, "buyers": self.buyers, "present": self.present,
                               "source": self.source}
        out.update({k: v for k, v in (("km", self.km), ("minutes", self.minutes),
                                      ("unit", self.unit if self.km and self.unit != "km" else None),
                                      ("within", self.within),
                                      ("said", self.said),
                                      ("field", self.field), ("also", list(self.also)))
                    if v not in (None, "", [])})
        return out


@dataclass(frozen=True)
class Route:
    """The method a way is researched by, and what that method still needs."""
    way: Way
    method: str
    centre: str | None
    base: str
    #: Where its rivals are looked for: "map", "web", or "map and web".
    rivals: str = "web"
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Reach:
    ways: tuple[Way, ...] = ()
    refused: tuple[str, ...] = ()
    #: Ways the founder named without saying where their customers are: kept, asked about,
    #: and not researched until placed. "Wholesale to gift shops" was dropped in silence.
    unplaced: tuple[Way, ...] = ()
    #: What the business sells, as someone would search for it.
    sells: str | None = None
    currency: str | None = None
    country: str | None = None
    #: Where the survey found each named place on the map, by name: (latitude, longitude).
    #: Looked up once, when the founder reviews their answers, and used by the run.
    spots: dict = field(default_factory=dict)
    #: The map's own bounds of each named region, by name: (south, west, north, east).
    #: Kept by the survey with the points, so that every count is made over the same ones.
    boxes: dict = field(default_factory=dict)
    extra: dict = field(default_factory=dict, compare=False)

    def now(self) -> tuple[Way, ...]:
        return tuple(w for w in self.ways if w.when == "now")

    def planned(self) -> tuple[Way, ...]:
        """The ways put off for later, placed or not: listed, never researched or asked about."""
        return tuple(w for w in self.ways + self.unplaced if w.when != "now")

    def known(self) -> bool:
        """Whether the record says anything about how the business sells today."""
        return bool(self.now())

    def routes(self) -> tuple[Route, ...]:
        """A method for every way the business sells today. A way planned for later is kept
        on the record and not researched: it is not yet a market the business is in."""
        return tuple(_route(w) for w in self.now())

    def places(self) -> tuple[Way, ...]:
        """The ways that have a place or a region: where a map, a count of people nearby
        and a count of sellers nearby mean something."""
        return tuple(w for w in self.now() if w.where in ("point", "region"))

    def has_place(self) -> bool:
        return bool(self.places())

    def near(self) -> tuple[Way, ...]:
        """The ways whose rivals have to be near their customers."""
        return tuple(r.way for r in self.routes() if r.rivals != "web")

    def near_rivals(self) -> bool:
        """Whether any way has rivals that must be near its customers: the only case in
        which a count of the sellers on the map means anything."""
        return any(r.rivals != "web" for r in self.routes())

    def channel(self) -> str | None:
        """in_person, online or both, in the words the rival research already uses: a sale
        made face to face, or one that reaches the customer without either travelling."""
        kinds = {w.moves in _IN_PERSON for w in self.now() + self.unplaced if w.when == "now"}
        if not kinds:
            return None
        return "both" if len(kinds) == 2 else "in_person" if kinds == {True} else "online"

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"ways": [w.as_dict() for w in self.ways]}
        out.update({k: v for k, v in (("unplaced", [w.as_dict() for w in self.unplaced]),
                                      ("sells", self.sells), ("currency", self.currency),
                                      ("country", self.country),
                                      ("spots", {n: list(p) for n, p in self.spots.items()}),
                                      ("boxes", {n: list(b) for n, b in self.boxes.items()})) if v})
        return out


def _route(way: Way) -> Route:
    notes = []
    if way.where in ("country", "world") and way.moves in _IN_PERSON:
        # A retreat people cross the country for, a consultant who flies: the market is
        # wide, and distance still costs somebody a journey.
        notes.append("distance still costs a journey: a travel limit is asked")
    if way.present != "residents":
        notes.append("the people there are not only those who live nearby: households do not "
                     "count them")
    base = "firms" if way.buyers == "business" else "people present" if way.present != "residents" \
        else "households"
    return Route(way, _METHOD[way.where], _CENTRE[way.moves], base, _rivals(way), tuple(notes))


def _rivals(way: Way) -> str:
    """Where a way's rivals are: decided by what moves, not by where the customers are.
    Where somebody travels, a rival has to be within reach of the same customers, so it is
    on the map. Where goods are sent to one place, both the local round and whoever posts
    there compete. Where only information moves, or the customers are a whole country, a
    rival can be anywhere it can be found."""
    if way.where in ("country", "world") or way.moves == "information":
        return "web"
    if way.moves in _IN_PERSON:
        return "map"
    # Goods: round a place there is a local round to compete with as well as whoever posts
    # there. Across a region only the second: "mainland delivery" is a region to one reader
    # and a country to the next, and neither has its sellers on a map.
    return "map and web" if way.where == "point" else "web"


def place_text(ways: tuple[Way, ...]) -> str | None:
    """The places of some ways as one phrase, "Stroud and Cirencester": the form the place
    and area tools already take, made from the record's names and not from a sentence."""
    names = list(dict.fromkeys(n for w in ways for n in w.names))
    if not names:
        return None
    said = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    within = wider(ways)
    return f"{said}, {within}" if within else said


def wider(ways: tuple[Way, ...]) -> str | None:
    """The wider area the ways' places sit in, when they all give the same one."""
    given = {w.within for w in ways if w.names}
    return next(iter(given)) if len(given) == 1 and "" not in given else None


def farthest(ways: tuple[Way, ...]) -> Way | None:
    """The way with the longest stated distance: how far the business reaches."""
    stated = [w for w in ways if w.km]
    return max(stated, key=lambda w: w.km) if stated else None


def unmeasured(found: "Reach") -> tuple[Way, ...]:
    """The ways the business sells by today that have a place and no distance: nothing can
    be counted round a place without knowing how far its customers are, and no distance is
    supplied for the founder (1.5 km stood in for the answer until 2026-12-09)."""
    return tuple(w for w in found.now() if w.where == "point" and not w.km)


_HOW_FAR = {"customer": "About how far do customers come from to get to {place}?",
            "business": "About how far from {place} do you travel to customers?",
            "goods": "About how far from {place} do you deliver?",
            "information": "About how far from {place} are these customers?"}


def how_far(ways: tuple[Way, ...]) -> str:
    """The question for the places with no distance, in the words of what moves."""
    asked = list(dict.fromkeys(_HOW_FAR[w.moves].format(place=place_text((w,))) for w in ways))
    return " ".join(asked) + (" Give your best estimate as a distance, so the report counts the "
                              "customers and the competitors within it.")


_SAID = {"customer": "Customers come to you", "business": "You go to the customer",
         "goods": "It is sent or delivered", "information": "It is delivered online"}
_MILE_KM = 1.609344


def far(km: Any, unit: str = "km", *, measured: bool = False) -> str:
    """A distance worked out in kilometres, said in the founder's unit: "15 miles", "2.3 km".

    Every distance a reader or a writer is shown goes through here. A writer handed 3.7
    beside the word "mi" wrote "3.7 miles" (paid test, 2026-12-10, five sentences struck),
    so a distance leaves code only as words in one unit.

    A distance the founder stated comes back as given, to one decimal ("12.5 miles"). One
    measured by code (how far a rival is) is to one decimal below ten and whole above: a
    straight line on a map is not known to a tenth of a mile at 23 miles. With no unit
    stated, kilometres, and the word always says which."""
    if not isinstance(km, (int, float)) or isinstance(km, bool) or not math.isfinite(km) or km < 0:
        return ""
    miles = unit == "mi"
    value = km / _MILE_KM if miles else km
    value = round(value) if measured and value >= 10 else round(value, 1)
    if value == 0 and km > 0:
        return f"under 0.1 {'miles' if miles else 'km'}"
    shown = f"{value:g}"
    if not miles:
        return f"{shown} km"
    return f"{shown} {'mile' if shown == '1' else 'miles'}"


#: Keys whose value is a distance in kilometres, and the key the writer is given instead.
_KM_KEYS = {"km": "distance", "radius_km": "radius"}
#: Kept for code's own arithmetic and checks, and of no use to a writer: an area in square
#: kilometres, a radius in metres, a point.
_INTERNAL_KEYS = frozenset({"km2", "radius_m", "lat", "lng"})


def for_writer(value: Any, unit: str = "km") -> Any:
    """A copy of what a writer is handed, with every distance in kilometres replaced by the
    distance in words in the founder's unit, and the numbers code alone needs left out. An
    area or a way that kept its own unit is said in that one. What is stored is not changed: the
    map, the print and the checks of the same area work in kilometres."""
    if isinstance(value, list):
        return [for_writer(v, unit) for v in value]
    if not isinstance(value, dict):
        return value
    # A way of the reach record or an area kept its own unit; a place takes the one around it.
    # A way keeps no unit when it is kilometres (`Way.as_dict`), so a way with none is in km.
    way = "moves" in value and "km" in value
    own = value.get("unit") if value.get("unit") in ("km", "mi") \
        and ("radius_km" in value or "km" in value) else "km" if way else None
    here = own or (value.get("distance_unit") if value.get("distance_unit") in ("km", "mi") else unit)
    out: dict = {}
    for key, item in value.items():
        if key in _INTERNAL_KEYS:
            continue
        if key in _KM_KEYS:
            said = _KM_KEYS[key]
            if item is not None and said not in value:
                # A distance the founder stated comes back as given; one code measured is
                # rounded as the report's own sentences round it (`far`).
                out[said] = far(item, here, measured=key == "km" and not way)
            continue
        shown = for_writer(item, here)
        if shown == {} and item:
            continue          # nothing but a point or an area in km: nothing for a writer
        out[key] = shown
    return out


def _far(way: Way) -> str:
    """The stated distance as the founder gave it: "8 miles", "24 km", "20 minutes"."""
    if way.km:
        return far(way.km, way.unit or "km")
    return f"{way.minutes:g} minutes" if way.minutes else ""


def _where_said(way: Way) -> str:
    place, far = place_text((way,)), _far(way)
    if way.where == "point":
        said = (f"at {place}" if way.moves == "customer" else f"around {place}")
        if far:
            said += f", from about {far} around" if way.moves == "customer" else f", within about {far}"
    elif way.where == "region":
        said = f"across {place}"
    elif way.where == "country":
        said = f"anywhere in {place}"
    elif way.where == "world":
        said = "to customers anywhere"
    else:
        said = "where those customers are was not said"
    buyers = {"business": ". Sold to businesses", "both": ". Sold to the public and to businesses"}
    return said + buyers.get(way.buyers, "")


def said_back(found: Reach) -> list[dict[str, str]]:
    """The record in plain words, a line for each way, for the founder to check: what moves,
    where, how far and to whom. The ways for now first, then what is put off for later."""
    lines = []
    for way in found.now() + tuple(w for w in found.unplaced if w.when == "now") + found.planned():
        what = _SAID[way.moves]
        if way.when != "now":
            what = "Later, not yet: " + what[0].lower() + what[1:]
        lines.append({"what": what, "read": _where_said(way), **({"said": way.said} if way.said else {})})
    return lines


def sells_to_firms(found: Reach) -> bool:
    """Whether every way the business sells today is to firms: then firms are counted, not
    households. A business that sells to both is counted by its households, as a floor."""
    return found.known() and all(w.buyers == "business" for w in found.now())


# --------------------------------------------------------------------------- checks
def _text(value: Any) -> str:
    return str(value).strip() if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ""


def _distance(value: Any) -> tuple[float | None, bool]:
    """The distance, and whether what was given can be used: none given is usable."""
    if value in (None, ""):
        return None, True
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        return None, False
    return float(value), True


def _way(item: Any, words: Mapping[str, str] | None) -> tuple[Way | None, str | None]:
    if not isinstance(item, Mapping):
        return None, "not a record"
    moves, where = _text(item.get("moves")), _text(item.get("where"))
    if moves not in MOVES:
        return None, f"what moves is not one of {', '.join(MOVES)}: {moves!r}"
    placed = bool(where) or _text(item.get("source")) != "read"
    if placed and where not in WHERE:
        return None, f"where the customers are is not one of {', '.join(WHERE)}: {where!r}"
    raw = item.get("names")
    names = tuple(n for n in (_text(x) for x in (raw if isinstance(raw, (list, tuple)) else [])) if n)
    if placed and where != "world" and not names:
        return None, f"a {where} that names no place"
    km, km_ok = _distance(item.get("km"))
    minutes, minutes_ok = _distance(item.get("minutes"))
    if not (km_ok and minutes_ok):
        return None, "how far is not a distance above nothing"
    if where == "region" and (km or minutes):
        # A distance round a named place is a catchment, whatever the place was called:
        # where a town ends and a region begins is a matter of degree, and one reader
        # called the same answer each in turn.
        where = "point"
    when, buyers = _text(item.get("when")) or "now", _text(item.get("buyers")) or "public"
    present, source = _text(item.get("present")) or "residents", _text(item.get("source")) or "ticked"
    if when not in WHEN:
        return None, f"when is not one of {', '.join(WHEN)}: {when!r}"
    if buyers not in BUYERS:
        return None, f"who buys is not one of {', '.join(BUYERS)}: {buyers!r}"
    if present not in PRESENT:
        return None, f"who is there is not one of {', '.join(PRESENT)}: {present!r}"
    if source not in SOURCES:
        return None, f"the source is not one of {', '.join(SOURCES)}: {source!r}"
    said, answer = _text(item.get("said")), _text(item.get("field"))
    if source == "read":
        # A way a reader found is used only when it quotes the founder: a reader that
        # paraphrases or fills in what it expects is refused, as a figure's reader is.
        found = _quoted(said, words or {}, answer)
        if found is None:
            return None, f"quote not in the founder's answers: {said[:80]!r}"
        answer = found
    also = item.get("also")
    also = tuple(a for a in (_text(x) for x in (also if isinstance(also, (list, tuple)) else [])) if a)
    unit = "mi" if _text(item.get("unit")).lower() in ("mi", "mile", "miles") else "km"
    within = _text(item.get("within"))
    within = "" if within.casefold() in {n.casefold() for n in names} else within
    return Way(moves, where, names, within, km, minutes, unit, when, buyers, present, source, said, answer,
               also), None


def _quoted(said: str, words: Mapping[str, str], named: str) -> str | None:
    """The answer the quote is found in, whole; None when it is in none of them."""
    from .quantity import _find, _norm

    quote = _norm(said)
    if not quote:
        return None
    order = ([named] if named in words else []) + [k for k in words if k != named]
    return next((k for k in order if _find(quote, _norm(str(words[k]))) is not None), None)


def accepted(raw: Any, words: Mapping[str, str] | None = None) -> Reach:
    """The record a run may use, and why each way it could not use was refused. `words` is
    what the founder typed, by answer: a way that was read is checked against it."""
    if not isinstance(raw, Mapping):
        return Reach()
    ways: list[Way] = []
    refused, unplaced = [], []
    items = [i for key in ("ways", "unplaced") for i in (raw.get(key) if isinstance(raw.get(key), (list, tuple)) else [])]
    for item in items:
        made, why = _way(item, words)
        if made is None:
            refused.append(str(why))
        elif not made.where:
            unplaced.append(made)
        else:
            _add(ways, made)
    # A way named in one answer and placed by another is one way, and it has its place.
    kind = lambda w: (w.moves, w.when, w.buyers)                        # noqa: E731
    left = []
    for u in unplaced:
        at = next((n for n, w in enumerate(ways) if kind(w) == kind(u)), None)
        if at is not None:
            ways[at] = _said_in(ways[at], u.field)
        elif kind(u) not in {kind(o) for o in left}:
            left.append(u)
    unplaced = left
    if not any(w.when == "now" for w in ways + unplaced):
        # "Planned" means later than the business's other ways. A business that has not
        # opened sells nothing today, and its plan is what the report is about: with no way
        # for now, the ways it gave are how it means to open.
        from dataclasses import replace
        ways = [replace(w, when="now") for w in ways]
        unplaced = [replace(w, when="now") for w in unplaced]
    return Reach(tuple(ways), tuple(refused), tuple(unplaced), _text(raw.get("sells")) or None,
                 (_text(raw.get("currency")) or None), (_text(raw.get("country")) or None),
                 _spots(raw.get("spots")), _boxes(raw.get("boxes")))


def _boxes(raw: Any) -> dict:
    """The bounds given for named regions, each a rectangle on the globe with its south
    below its north and its west before its east."""
    out = {}
    for name, box in (raw.items() if isinstance(raw, Mapping) else ()):
        if (isinstance(box, (list, tuple)) and len(box) == 4
                and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in box)
                and -90 <= box[0] < box[2] <= 90 and -180 <= box[1] < box[3] <= 180):
            out[str(name)] = tuple(float(v) for v in box)
    return out


def _spots(raw: Any) -> dict:
    """The points given for named places, each a latitude and a longitude on the globe."""
    out = {}
    for name, point in (raw.items() if isinstance(raw, Mapping) else ()):
        if (isinstance(point, (list, tuple)) and len(point) == 2
                and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in point)
                and -90 <= point[0] <= 90 and -180 <= point[1] <= 180):
            out[str(name)] = (float(point[0]), float(point[1]))
    return out


def _said_in(way: Way, answer: str) -> Way:
    from dataclasses import replace

    return way if not answer or answer == way.field or answer in way.also \
        else replace(way, also=way.also + (answer,))


def _add(ways: list[Way], made: Way) -> None:
    """Add a way, or fold it into the one it repeats. Where customers come to the business,
    each place is a way of its own (two shops are two catchments). Where the business or
    its goods go to them, and across a region, a country or the world, the places are one
    area served: the same thing said twice is one way with both names. "Customers are
    across the country" and "we send to every county" were two markets, and a groomer who
    drives to four towns was four businesses."""
    from dataclasses import replace

    same = lambda w: (w.moves, w.where, w.when, w.buyers, w.present) == (    # noqa: E731
        made.moves, made.where, made.when, made.buyers, made.present)
    names = lambda w: tuple(n.casefold() for n in w.names)                   # noqa: E731
    for at, held in enumerate(ways):
        if not same(held):
            continue
        if names(held) == names(made):
            ways[at] = _said_in(held, made.field)
            return
        if made.where != "point" or made.moves != "customer":
            ways[at] = _said_in(replace(held, names=held.names + tuple(
                n for n in made.names if n.casefold() not in names(held))), made.field)
            return
    ways.append(made)


def of(context: Mapping[str, Any]) -> Reach:
    """The record in a run's survey; empty when the survey holds none."""
    from .quantity import founder_words

    inputs = ((context.get("prep") or {}).get("venture") or {}).get("customer_inputs") or {}
    intake = (inputs.get("intake") or {}) if isinstance(inputs, Mapping) else {}
    raw = intake.get("reach") if isinstance(intake, Mapping) else None
    return accepted(raw, founder_words(context)) if raw else Reach()


# --------------------------------------------------------------------------- asking
#: The answer that says how the business is sold. Only it can be at odds with the others.
HOW = "delivery_mode"


def questions(reach: Reach, words: Mapping[str, str] | None = None) -> list[dict[str, str]]:
    """What the founder is asked before a report starts: {"key", "what", "ask"}. One
    question at most, and none when the record was ticked or its answers agree.

    Asked when nothing could be used, and when one answer was read as a way of selling
    that another answer does not give: "Online." beside "classes in the park in Chorlton".
    Two readings of one business are not averaged, and neither is picked."""
    what = "how the business reaches its customers"
    nowhere = [w for w in reach.unplaced if w.when == "now"]
    if nowhere:
        named = " and ".join(f'"{w.said}"' for w in nowhere)
        return [{"key": ASKED, "what": what,
                 "ask": f"You said {named}, but not where those customers are. Tick each way "
                        "customers get this today, and say where the customers of each are."}]
    if not reach.known():
        return [{"key": ASKED, "what": what,
                 "ask": "We could not tell how customers get this from the answers given. "
                        "Tick each way that applies, and say where those customers are."}]
    read = [w for w in reach.now() + reach.unplaced if w.source == "read" and w.field and w.when == "now"]
    # The answer about how it is sold, against the rest. Any two answers were compared at
    # first, and a description that said "remote" beside a how-answer that named both ways
    # was asked about: the reader had quoted one way from each.
    stated = [w for w in read if HOW in (w.field, *w.also)]
    if not stated:
        return []
    kinds = {w.moves in _IN_PERSON for w in stated}
    other = next((w for w in read if w not in stated and (w.moves in _IN_PERSON) not in kinds), None)
    if other is None:
        return []
    return [{"key": ASKED, "what": what,
             "ask": f'One answer says "{stated[0].said}" and another says "{other.said}". '
                    "Tick each way customers get this today, and say where those customers are."}]


# --------------------------------------------------------------------------- two readers
# Plan item 1b (docs/treadle/SECOND_READER_2026-12-12.md). The free reader gave the same
# answers three labels differently from one asking to the next. A second reader from another
# provider reads them with the same instructions: a label both give stands, a label they give
# differently is asked of the founder. Nothing here reads the founder's words: the readings
# are compared as sets of labels, and the questions quote what the readers quoted.

#: The labels, in the order they are asked: what moves first, since where and who is there
#: are compared only under what moves in both readings.
LABELS = ("moves", "where", "present")
#: The checks a question about each label settles (line_set.py scores by them).
COVERS = {"moves": ("ways", "rivals"), "where": ("ways", "method", "rivals"), "present": ("present",)}
_WHAT = {"moves": "how customers get it", "where": "where these customers are",
         "present": "who is there to buy"}
#: The field on the review page each label is chosen in (web/survey.js reachRow).
_FIELD = {"moves": "How customers get it", "where": "Where those customers are",
          "present": "Who is there to buy"}
_MOVES_READ = {"customer": "that customers come to you", "business": "that you go to the customer and do the work there",
               "goods": "that it is sent or delivered to the customer",
               "information": "that it is all delivered online, with nothing physical moving"}
_PRESENT_READ = {"residents": "that your customers live or work nearby", "visitors": "that they are visitors passing through",
                 "both": "that they are both people who live nearby and visitors"}
_WHY = {"moves": "",
        "where": " This decides whether the report counts people round a place or across a wider area.",
        "present": " Visitors are not counted from the households nearby."}


@dataclass(frozen=True)
class Difference:
    """One label two readings give differently. For "where" and "present", `moves` names
    the way it is about; for "moves" it is empty. `first` and `second` are the values each
    reading gave, and `ways` the ways of both readings the question is about."""
    label: str
    moves: str
    first: tuple[str, ...]
    second: tuple[str, ...]
    ways: tuple[tuple[Way, ...], tuple[Way, ...]]


def today(found: Reach) -> tuple[Way, ...]:
    """The ways sold today, placed or not: what two readings are compared on."""
    return tuple(w for w in found.ways + found.unplaced if w.when == "now")


#: Who is there, by who it covers: a way for locals beside a way for visitors is the same
#: reading as one way for both, split differently.
_COVERS_PRESENT = {"residents": ("residents",), "visitors": ("visitors",), "both": ("residents", "visitors")}


def _values(ways: tuple[Way, ...], label: str) -> tuple[str, ...]:
    if label == "present":
        covered = {c for w in ways for c in _COVERS_PRESENT.get(w.present, (w.present,))}
        return ("both",) if covered == {"residents", "visitors"} else tuple(sorted(covered))
    return tuple(sorted({getattr(w, label) or "" for w in ways}))


def differences(first: Reach, second: Reach) -> list[Difference]:
    """The labels two readings of the same answers give differently: the set of what
    moves; and, under each value of it both give, the set of where and of who is there.
    Ways are not matched one to one: that would need code to judge whether two quotes mean
    the same, which is the judgement this leaves to the founder. Nothing when either
    reading sells nothing today: one reading alone is no agreement and no disagreement."""
    one, two = today(first), today(second)
    if not one or not two:
        return []
    out: list[Difference] = []
    moves_one, moves_two = _values(one, "moves"), _values(two, "moves")
    if moves_one != moves_two:
        odd = set(moves_one) ^ set(moves_two)
        out.append(Difference("moves", "", moves_one, moves_two,
                              (tuple(w for w in one if w.moves in odd), tuple(w for w in two if w.moves in odd))))
    for label in ("where", "present"):
        for moves in sorted(set(moves_one) & set(moves_two)):
            here = (tuple(w for w in one if w.moves == moves), tuple(w for w in two if w.moves == moves))
            a, b = _values(here[0], label), _values(here[1], label)
            if label == "where" and "" in a:
                # A way the free reading left unplaced is asked about by its own question;
                # what it did place is still compared.
                a, b = tuple(v for v in a if v), tuple(v for v in b if v)
                if not a:
                    continue
            if a != b:
                out.append(Difference(label, moves, a, b, here))
    return out


def opened(way: Way, diffs: list[Difference]) -> tuple[str, ...]:
    """The labels of one way of the first reading that the founder has to choose: what
    moves, when the other reading gives none of its kind; where or who is there, when the
    readings differ on them for its kind."""
    out = []
    for d in diffs:
        if d.label == "moves":
            hit = way.moves not in d.second
        else:
            hit = way.moves == d.moves
        if hit and d.label not in out:
            out.append(d.label)
    return tuple(out)


def only_second(diffs: list[Difference]) -> tuple[Way, ...]:
    """The ways only the second reading gives, of a kind the first gives none of: shown on
    the page as rows whose kind the founder chooses, or which they remove. Left out, the
    founder pressing on would settle the question for the first reading."""
    return tuple(w for d in diffs if d.label == "moves" for w in d.ways[1] if w.moves not in d.first)


def _quoted_ways(ways: tuple[Way, ...]) -> str:
    said = list(dict.fromkeys(w.said for w in ways if w.said))
    return " and ".join(f'"{s}"' for s in said)


def _where_read(ways: tuple[Way, ...], where: str) -> str:
    placed = tuple(w for w in ways if w.where == where)
    place = place_text(placed) if where in ("point", "region", "country") else None
    if where == "point":
        return f"around {place}" if place else "around a place you named"
    if where == "region":
        return f"across the whole of {place}" if place else "across a whole region"
    if where == "country":
        return f"anywhere in {place}" if place else "anywhere in a country"
    if where == "world":
        return "anywhere in the world"
    return "with no place said"


def _reading(d: Difference, side: int) -> str:
    values, ways = (d.first, d.second)[side], d.ways[side]
    if d.label == "moves":
        said = [_MOVES_READ[v] for v in values if v in _MOVES_READ and v not in (d.second, d.first)[side]]
    elif d.label == "where":
        said = [_where_read(ways, v) for v in values]
    else:
        said = [_PRESENT_READ.get(v, v) for v in values]
    return " and ".join(said)


def _label_ask(label: str, diffs: list[Difference]) -> str:
    quoted = _quoted_ways(tuple(w for d in diffs for side in d.ways for w in side))
    you_said = f"You said {quoted}. " if quoted else ""
    if label == "moves":
        d = diffs[0]
        # The reading that has every kind the other has, and more: a way only it found.
        wider = [s for s in (0, 1) if not set((d.second, d.first)[s]) - set((d.first, d.second)[s])]
        if wider:
            extra = wider[0]
            kinds = " and ".join(_MOVES_READ[v][len("that "):] for v in (d.first, d.second)[extra]
                                 if v not in (d.second, d.first)[extra])
            return (f"{you_said}One reading took this as a separate way of selling: {kinds}. It is among "
                    "the ways below, with how customers get it left for you to choose: choose it if customers "
                    "can buy that way, or remove that way if it is part of the same sale.")
    readings = []
    for d in diffs:
        readings.append(f"{_reading(d, 0)}, or {_reading(d, 1)}")
    return (f"{you_said}We read this two ways: " + "; ".join(readings) + ". "
            f'Choose which is true under "{_FIELD[label]}" below.' + _WHY[label])


def label_questions(first: Reach, second: Reach) -> list[dict[str, Any]]:
    """One question for each label two readings give differently, quoting what the founder
    wrote, in the order of LABELS: {"key", "label", "what", "covers", "ask"}. Empty when
    they agree. The founder answers by choosing on the review page; no reading is picked."""
    diffs = differences(first, second)
    out = []
    for label in LABELS:
        mine = [d for d in diffs if d.label == label]
        if mine:
            out.append({"key": ASKED, "label": label, "what": _WHAT[label], "covers": list(COVERS[label]),
                        "ask": _label_ask(label, mine)})
    return out
