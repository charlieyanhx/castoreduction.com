"""How far a claim about the market can rest on what supports it: an evidence grade, worked
out in code from where each figure came from (step 10 of the spectrum plan, 2026-12-11).

THE FRAMEWORK. The four levels and the reasons for lowering one follow GRADE (Guyatt and
others, "GRADE: an emerging consensus on rating quality of evidence and strength of
recommendations", BMJ 336, 2008; the paper was opened and read for the 2026-12-08 audit).
GRADE rates bodies of clinical studies; it says nothing about a census table or a rival's
price page. So these are this report's own, and the legend printed with the grades says so:

  - where each kind of source starts (START below);
  - what counts as one source only: a figure read where its publisher prints it (an
    official statistics page, a statistical tool, a rival's own price page) is the record
    itself; read anywhere else it is one report of it;
  - the ranking of demand evidence (money paid, then pre-orders, then signed letters of
    intent, then stated intent, then the founder's belief). No study was found that ranks
    these against each other; the order is read from research on stated against revealed
    behaviour (Sheeran and Webb 2016; List and Gallet 2001; Murphy and others 2005; only
    their abstracts were read);
  - that a rival's price shows what rivals charge, not what buyers would pay for a new
    offer (the 2026-12-08 audit's own reading, not a published finding);
  - no grade is ever raised. GRADE's reasons for raising one (a very large effect, a dose
    and response) have no counterpart in a business's sources.

GRADE's fifth reason for lowering, reporting bias, cannot be seen in a stored report and is
never applied; the legend says that too.

A GRADE IS NOT A TIER. treadle/facts.py says who wrote a value, and ranks the founder's
words first so that no model can overwrite them. A grade says how far a claim about the
market can rest on a value, and there the founder's own account of the market is among the
weakest. So the founder's plan figures (price, costs, capacity, goal) are not graded at
all: they are what the plan is, authoritative for that and no evidence about the market.
Origins use the tier words (`facts.TIERS`); they do not use the tiers' order.

WHAT IS GRADED FROM WHAT. Every input is read from a stored report, so a report can be
graded again without a model. A gap in the record is never read as strength:
  - a market figure: research.py keeps one written by the research only when code found
    its value on a page read in the run (and stamps the day, `retrieved_at`) or in a
    statistical tool's own output (and writes the tool's own address); code's own counts
    over the business's area say so (`trade_area`). The stamp proves a page was read only
    from GROUNDED_FROM: before it, the check kept any address in the material, search
    results included, and stamped them all. A figure with none of these marks, or stamped
    before that day, is graded as a search result;
  - a rival's prices: pricing.py confirms a price only from a page read that shows it, from
    2026-11-12 on (before, the writer's citation was taken on trust). A rival's record
    carries no date, so a report stored before then is graded as if its prices had been
    confirmed: an open gap, said in the plan's open items. A price no read page showed may
    be a search result's or the writer's, and is graded as the weaker, a model's;
  - the map's count of rivals;
  - published tables held in code with their source (survival.py).
"""
from __future__ import annotations

import functools
from datetime import date
from dataclasses import dataclass, field
from typing import Any, Mapping

from treadle import facts

from . import base, source_quality

HIGH, MODERATE, LOW, VERY_LOW = "High", "Moderate", "Low", "Very low"
#: Strongest first, GRADE's four levels.
LEVELS = (HIGH, MODERATE, LOW, VERY_LOW)

#: How a value was reached.
TABLE, PAGE, MAP, SNIPPET, PLAN, MARKET_CLAIM, MODEL = (
    "table", "page", "map", "snippet", "plan", "market_claim", "model")

#: Where each kind of source starts. This report's own mapping, not GRADE's.
#: A published table and a page read start high and are lowered by what is seen of them;
#: a map listing is a listing, not a register; a search result's page was never opened;
#: a model's judgement is no observation. The founder's plan is not graded (None); the
#: founder's account of demand starts by its rung (DEMAND_START), and a founder's figure
#: that is a claim about the market with no rung, such as expected sales, at the lowest.
START: dict[str, str | None] = {TABLE: HIGH, PAGE: HIGH, MAP: MODERATE, SNIPPET: LOW,
                                MODEL: VERY_LOW, PLAN: None, MARKET_CLAIM: VERY_LOW}

#: GRADE's reasons for lowering a grade, as this report reads them.
STANDING, IMPRECISION, INCONSISTENCY, INDIRECTNESS = (
    "standing", "imprecision", "inconsistency", "indirectness")

#: How many levels a source's standing costs: an official record none; a news report, a
#: research house or an unrecognised site one; a forum, a market-research storefront or a
#: vendor's documentation two.
_STANDING_STEPS = {
    source_quality.Tier.PRIMARY: 0,
    source_quality.Tier.RESEARCH: 1, source_quality.Tier.PRESS: 1, source_quality.Tier.UNKNOWN: 1,
    source_quality.Tier.COMMUNITY: 2, source_quality.Tier.CONTENT_MILL: 2,
    source_quality.Tier.PADDING: 2,
}
_STANDING_WORDS = {
    source_quality.Tier.RESEARCH: "a research company's estimate",
    source_quality.Tier.PRESS: "a news report",
    source_quality.Tier.UNKNOWN: "a website whose standing is not known",
    source_quality.Tier.COMMUNITY: "a forum, review site or social post",
    source_quality.Tier.CONTENT_MILL: "a market-research storefront",
    source_quality.Tier.PADDING: "a vendor's documentation",
}
#: Why a source started below High, said beside its grade.
START_WORDS = {SNIPPET: "a search result, its page not opened",
               MODEL: "not shown on any page read", MAP: "a map's listing",
               MARKET_CLAIM: "the founder's own account"}
#: The first day research.py's stamp on a market figure proves a page read in the run. The
#: check was made strict on 2026-11-13, part way through the day, so a stamp of that day
#: may be from before it; a checkout that took the change later stamped search results for
#: longer, which a stamp cannot show (an open gap, said in the plan's open items).
GROUNDED_FROM = date(2026, 11, 14)
#: Every other sentence a grade can print, kept here so a test reads them all.
ONE_SOURCE = "one source only"
PRICES_DISAGREE = "two different prices found for the same item"
ONE_RIVAL = "one rival's price confirmed"
MAP_STOPPED = "the map stops at a set number, so there may be more"
MAP_MAY_HAVE_STOPPED = "whether the map stopped at a set number was not recorded"
EVERY_TRADE = "counted for every trade in the country"
FROM_KNOWN = "from people the founder knows"
BUYERS_UNSAID = "who bought was not said"
#: Said of every rival price used to judge the founder's price.
RIVALS_NOT_BUYERS = "rivals' prices, not what buyers would pay for this offer"

#: The legend line printed wherever grades are shown.
LEGEND = ("Evidence grades, High, Moderate, Low or Very low, say how far a claim about the "
          "market can rest on its source. The four levels and the reasons for lowering one "
          "(the source's standing, one source only, sources that disagree, evidence about "
          "something other than the claim) follow GRADE (Guyatt and others, BMJ, 2008), "
          "adapted by this report for business sources. No grade is raised, and bias in what "
          "is published cannot be seen in a report, so it lowers none. This report's own "
          "convention: where each kind of source starts, that a figure read where its "
          "publisher prints it is the record itself and anywhere else one source only, the "
          "ranking of evidence of demand "
          "(money paid, then deposits, then signed letters, then people saying they would "
          "buy, then the founder's expectation), and the reading that rivals' prices show "
          "what rivals charge, not what buyers would pay for a new offer. The founder's own "
          "plan figures are not graded: they are the plan, not evidence about the market.")


@dataclass(frozen=True)
class Origin:
    """Where a value came from: who wrote it (a tier word) and how it was reached."""
    tier: str
    how: str
    url: str | None = None
    tool: str | None = None

    def __post_init__(self) -> None:
        if self.tier not in facts.TIERS:
            raise ValueError(f"unknown tier {self.tier!r}")
        if self.how not in START:
            raise ValueError(f"unknown origin {self.how!r}")


@dataclass(frozen=True)
class Grade:
    """A grade, where it started and every step that lowered it, with words for the page."""
    level: str | None
    start: str | None
    origin: Origin
    downgrades: tuple[tuple[str, str], ...] = field(default=())
    #: What the page says where there is no grade.
    ungraded: str = "Not graded"

    @property
    def label(self) -> str:
        return self.level or self.ungraded

    def words(self) -> str:
        """The grade as the page prints it: "Low (one source only; a news report)"."""
        if self.level is None:
            return self.ungraded
        start = START_WORDS.get(self.origin.how)
        why = "; ".join(([start] if start else []) + [words for _, words in self.downgrades])
        return f"{self.level} ({why})" if why else self.level

    def as_dict(self) -> dict[str, Any]:
        return {"level": self.level, "start": self.start, "how": self.origin.how,
                "tier": self.origin.tier, "url": self.origin.url, "tool": self.origin.tool,
                "downgrades": [{"reason": r, "words": w} for r, w in self.downgrades],
                "words": self.words()}


def lowered(level: str | None, steps: int) -> str | None:
    """`level` lowered by `steps`, never below Very low; None stays None."""
    if level is None:
        return None
    return LEVELS[min(LEVELS.index(level) + max(steps, 0), len(LEVELS) - 1)]


def _applied(level: str | None, reasons: tuple, kept: tuple = ()) -> tuple[str | None, tuple]:
    """`level` lowered by each (reason, words, steps) in turn, and the reasons that lowered
    it: one that costs nothing, or that finds the grade already at the floor, is not said."""
    out = list(kept)
    for reason, words, steps in reasons:
        after = lowered(level, steps)
        if after != level and words:
            out.append((reason, words))
        level = after
    return level, tuple(out)


def graded(origin: Origin, *reasons: tuple[str, str, int]) -> Grade:
    """The grade of a value from its origin, lowered by each (reason, words, steps) given."""
    start = START[origin.how]
    level, kept = _applied(start, reasons)
    return Grade(level=level, start=start, origin=origin, downgrades=kept)


def weakest(grades: list[Grade]) -> Grade | None:
    """The weakest graded of `grades`, None when none is graded."""
    rated = [g for g in grades if g.level is not None]
    return max(rated, key=lambda g: LEVELS.index(g.level)) if rated else None


def strongest(grades: list[Grade]) -> Grade | None:
    """The strongest graded of `grades`, None when none is graded."""
    rated = [g for g in grades if g.level is not None]
    return min(rated, key=lambda g: LEVELS.index(g.level)) if rated else None


def standing(url: Any, own: str = "") -> tuple[str, str, int]:
    """What a source's standing costs. A subject's own site is the record of its own prices."""
    url = url if isinstance(url, str) else None
    if own and url and base.registered_domain(url) == own:
        return (STANDING, "", 0)
    tier = source_quality.classify(url)
    return (STANDING, _STANDING_WORDS.get(tier, ""), _STANDING_STEPS[tier])


def _section(result: Any, key: str, part: str) -> Mapping[str, Any]:
    """result[key][part] when both are mappings, else an empty mapping: stored reports are
    data, and a malformed one is graded as having nothing, never as a crash."""
    section = result.get(key) if isinstance(result, Mapping) else None
    value = section.get(part) if isinstance(section, Mapping) else None
    return value if isinstance(value, Mapping) else {}


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


# --------------------------------------------------------------------------- market figures
@functools.lru_cache(maxsize=1)
def _tool_addresses() -> dict[str, str]:
    """Each statistical tool and the address research.py writes on a figure it returned."""
    from .. import research

    return {tool: source[0] for tool, source in research.TOOL_SOURCES.items()}


def of_market_figure(raw: Any) -> Grade:
    """A stored market figure (market_size.metrics.figures[]).

    A table: code's own count over the business's area, or a figure a statistical tool
    returned, which carries the tool's own address (a tool's name beside any other address
    is the writer's label, not the tool's). A page read: a figure research.py stamped as
    found on a page read in the run. Anything else is graded as a search result.

    One source only: a figure read where its publisher prints it, an official page, is the
    record itself; read anywhere else it is one report of it. Each stored figure carries
    one citation, so no second source is ever counted for it."""
    raw = raw if isinstance(raw, Mapping) else {}
    url = raw.get("source_url") if isinstance(raw.get("source_url"), str) else None
    tool = raw.get("source_tool") if isinstance(raw.get("source_tool"), str) else None
    if raw.get("trade_area") is True or (tool and url and _tool_addresses().get(tool) == url):
        return graded(Origin(facts.FILED, TABLE, url, tool), standing(url))
    stamped = (_day(raw.get("retrieved_at")) or date.min) >= GROUNDED_FROM
    origin = Origin(facts.OBSERVED, PAGE if stamped else SNIPPET, url, tool)
    return graded(origin, standing(url),
                  (IMPRECISION, ONE_SOURCE, 0 if source_quality.official(url) else 1))


def _day(stamp: Any) -> date | None:
    """The day a stamp names, or None when it names none in the form research.py writes."""
    try:
        return date.fromisoformat(stamp.strip()[:10]) if isinstance(stamp, str) else None
    except ValueError:
        return None


def market_figures(result: Mapping[str, Any]) -> list[tuple[dict, Grade]]:
    """Every stored market figure with its grade, in the order stored."""
    figures = _section(result, "market_size", "metrics").get("figures")
    return [(f, of_market_figure(f)) for f in figures if isinstance(f, dict)] \
        if isinstance(figures, list) else []


def of_market_size(result: Mapping[str, Any]) -> Grade | None:
    """How far the market's size rests on its sources: the weakest graded figure among those
    the sizing's chosen method cited; None where no method sized the market. A figure the
    research found and the sizing did not use says nothing of the size."""
    data = _section(result, "sizing", "data")
    anchor = data.get("anchor_method")
    methods = data.get("methods") if isinstance(data.get("methods"), Mapping) else {}
    method = methods.get(anchor) if isinstance(anchor, str) else None
    tam = method.get("tam") if isinstance(method, Mapping) else None
    cited = tam.get("citations") if isinstance(tam, Mapping) else None
    # Only published sources: the sizing also cites the founder's answers and the pricing
    # section's median, which are no published figure and have no address.
    urls = {c["url"] for c in cited if isinstance(c, Mapping) and c.get("source_type", "web") == "web"
            and isinstance(c.get("url"), str) and c["url"].strip()} if isinstance(cited, list) else set()
    if not urls:
        return None
    stored = market_figures(result)
    used = [g for f, g in stored if f.get("source_url") in urls]
    # A cited address with no stored figure behind it is graded as one with no mark of a read.
    used += [of_market_figure({"source_url": url}) for url in sorted(urls - {f.get("source_url") for f, _ in stored})]
    return weakest(used)


# --------------------------------------------------------------------------- rivals
def _priced(competitor: Mapping[str, Any]) -> bool:
    tiers = competitor.get("tiers")
    return isinstance(tiers, list) and any(
        isinstance(t, Mapping) and _number(t.get("price")) is not None for t in tiers)


def _independent(domains: list[str]) -> set[str]:
    """Registered sites that each count as a source: a research house only restates."""
    return {d for d in domains if source_quality.classify(d) is not source_quality.Tier.RESEARCH}


def of_rival_prices(competitor: Mapping[str, Any]) -> Grade | None:
    """A rival's prices as a fact about that rival; None when no price was found at all.
    Confirmed from a page read (pricing.py), they are a page read: the rival's own page is
    the record of its own prices, any other page one report of them. A price no read page
    showed is graded as a model's word."""
    if not isinstance(competitor, Mapping) or not _priced(competitor):
        return None
    url = competitor.get("url") if isinstance(competitor.get("url"), str) else None
    prices_disagree = (INCONSISTENCY, PRICES_DISAGREE, 1 if competitor.get("conflict") is True else 0)
    if competitor.get("verified") is not True:
        return graded(Origin(facts.INFERRED, MODEL, url), prices_disagree)
    own = base.registered_domain(url) if url else ""
    raw = competitor.get("source_domains")
    domains = [d for d in raw if isinstance(d, str) and d] if isinstance(raw, list) else []
    if own and own in domains:
        steps = [standing("https://" + own, own)]
    else:
        # The best standing among the pages that showed the price.
        steps = [min((standing("https://" + d) for d in domains), key=lambda s: s[2],
                     default=standing(None)),
                 (IMPRECISION, ONE_SOURCE, 0 if len(_independent(domains)) >= 2 else 1)]
    return graded(Origin(facts.OBSERVED, PAGE, url), *steps, prices_disagree)


def rivals_priced(result: Mapping[str, Any]) -> list[tuple[dict, Grade]]:
    """Each rival with a price, once by name, with the grade of its prices."""
    competitors = _section(result, "pricing", "data").get("competitors")
    out: list[tuple[dict, Grade]] = []
    seen: dict[str, int] = {}
    for competitor in competitors if isinstance(competitors, list) else []:
        if not isinstance(competitor, dict):
            continue
        name = str(competitor.get("competitor") or competitor.get("url") or "").strip().casefold()
        grade = of_rival_prices(competitor)
        if grade is None:
            continue
        if name not in seen:
            seen[name] = len(out)
            out.append((competitor, grade))
        elif competitor.get("verified") is True and out[seen[name]][0].get("verified") is not True:
            out[seen[name]] = (competitor, grade)      # a confirmed price outranks an unconfirmed one
    return out


def confirmed_rivals(result: Mapping[str, Any]) -> int:
    """How many rivals had a price confirmed from a page read, each counted once."""
    return sum(1 for c, _ in rivals_priced(result) if c.get("verified") is True)


def of_price_claim(result: Mapping[str, Any]) -> Grade | None:
    """How far the founder's price can be set against the market: the best-graded price of
    a rival confirmed from a page read, lowered once as indirect always, and once more when
    only one rival's price was confirmed. None when no rival's price was confirmed."""
    best = strongest([g for c, g in rivals_priced(result) if c.get("verified") is True])
    if best is None:
        return None
    one = (IMPRECISION, ONE_RIVAL, 1 if confirmed_rivals(result) < 2 else 0)
    level, kept = _applied(best.level, ((INDIRECTNESS, RIVALS_NOT_BUYERS, 1), one), best.downgrades)
    return Grade(level=level, start=best.start, origin=best.origin, downgrades=kept)


def of_rival_count(result: Mapping[str, Any]) -> Grade | None:
    """The map's count of rivals. A count the map stopped at may be higher, and a count
    that does not say whether it stopped is taken as one that may have."""
    data = _section(result, "competitor_count", "data")
    count = data.get("count")
    if not isinstance(count, int) or isinstance(count, bool) or count < 0:
        return None
    floor = data.get("count_is_floor")
    reason = ((IMPRECISION, MAP_STOPPED, 1) if floor is True else
              (IMPRECISION, MAP_MAY_HAVE_STOPPED, 1) if floor is not False else (IMPRECISION, "", 0))
    return graded(Origin(facts.OBSERVED, MAP, tool="map"), reason)


# --------------------------------------------------------------------------- published tables
def of_survival(held: Mapping[str, Any] | None) -> Grade | None:
    """A survival rate held in code with its source (survival.py): an official table, for
    every trade in a country, so indirect for one business."""
    if not isinstance(held, Mapping) or not isinstance(held.get("source"), Mapping):
        return None
    url = held["source"].get("url")
    url = url if isinstance(url, str) else None
    return graded(Origin(facts.FILED, TABLE, url, "survival"), standing(url),
                  (INDIRECTNESS, EVERY_TRADE, 1))


# --------------------------------------------------------------------------- the founder
#: Each rung of demand evidence (evidence_reader.RUNGS) and the level it starts at. This
#: report's convention. Every rung is the founder's report of what happened, never seen by
#: the tool, so none starts high. Money paid and money put down are revealed behaviour;
#: a signature is a commitment with no money; what people say they will buy and what the
#: founder expects are words (people often do not act on what they intend: Sheeran and
#: Webb 2016, abstract read).
DEMAND_START = {"paid": MODERATE, "preorder": MODERATE, "letter": LOW, "intent": VERY_LOW,
                "belief": VERY_LOW}
#: The rungs that are a commitment, as against words. The one line a verdict draws in
#: demand evidence: stated against revealed behaviour, not a number.
COMMITTED = frozenset({"paid", "preorder", "letter"})
#: Said where demand evidence was not settled.
NOT_ESTABLISHED = "Not established"
#: Said of a figure of the founder's plan.
PLAN_FIGURE = "The founder's plan figure, not checked"
PLAN_FIGURES = "The founder's own figures, not checked"
#: Founder's figures that are a claim about the market, not a figure of the plan.
_MARKET_CLAIMS = frozenset({"starting_volume_month"})


def of_demand(reading: Mapping[str, Any] | None) -> Grade:
    """The grade of the founder's account of demand so far, from its rung. Evidence from
    people the founder knows is lowered once as indirect: they are not the market. So is
    evidence that does not say who the people were: a gap is never read as strangers."""
    reading = reading if isinstance(reading, Mapping) else {}
    rung = reading.get("rung")
    origin = Origin(facts.STATED, MARKET_CLAIM)
    if not isinstance(rung, str) or rung not in DEMAND_START:
        return Grade(level=None, start=None, origin=origin, ungraded=NOT_ESTABLISHED)
    buyers = reading.get("buyers")
    known = ((INDIRECTNESS, "", 0) if buyers == "strangers" else
             (INDIRECTNESS, FROM_KNOWN, 1) if buyers == "known" else (INDIRECTNESS, BUYERS_UNSAID, 1))
    level, kept = _applied(DEMAND_START[rung], (known,))
    return Grade(level=level, start=DEMAND_START[rung], origin=origin, downgrades=kept)


def of_founder_figure(figure: Mapping[str, Any]) -> Grade:
    """A figure the founder gave: a figure of the plan is not graded and is said not to be
    checked; the founder's expected sales are a claim about the market, at the lowest."""
    if isinstance(figure, Mapping) and isinstance(figure.get("key"), str) and figure["key"] in _MARKET_CLAIMS:
        return graded(Origin(facts.STATED, MARKET_CLAIM))
    return Grade(level=None, start=None, origin=Origin(facts.STATED, PLAN), ungraded=PLAN_FIGURE)


# --------------------------------------------------------------------------- the claims
#: Where no grade could be given, by claim.
_NO_RIVAL_PRICE = "No rival's price confirmed"
_NO_MARKET_FIGURE = "No published figure sized the market"
_NO_COUNT = "No count made"


#: What each claim does to the verdict, as the evidence table says it.
DECIDES, ADDS_A_CONDITION, CONTEXT = "Decides the verdict", "Can add a condition", "Shown for context"


def _row(claim: str, rests_on: str, grade: Grade | None, role: str, none: str) -> dict:
    return {"claim": claim, "rests_on": rests_on, "grade": grade.level if grade else None,
            "words": grade.words() if grade else none, "role": role}


def claims(result: Mapping[str, Any], demand: Mapping[str, Any] | None) -> list[dict]:
    """What a verdict rests on and what is shown beside it, each with its grade: the rows of
    the evidence table. Rows that do not move the verdict are shown for context."""
    sized = of_market_size(result)
    return [
        _row("Demand", "the founder's account of demand so far", of_demand(demand), DECIDES, NOT_ESTABLISHED),
        _row("Break-even against capacity", "the founder's price, costs and capacity, worked out in code",
             None, DECIDES, PLAN_FIGURES),
        _row("The founder's price against rivals", "rivals' published prices", of_price_claim(result),
             ADDS_A_CONDITION, _NO_RIVAL_PRICE),
        _row("Rivals nearby", "the map's count", of_rival_count(result), CONTEXT, _NO_COUNT),
        _row("Size of the market", "the published figures the sizing used", sized, CONTEXT, _NO_MARKET_FIGURE),
    ]
