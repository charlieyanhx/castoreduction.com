"""Market sizing in code from sourced figures (methods adapted from market-recon, MIT).

Two ways to the whole market: the published total (top-down), and customers counted times
what each pays a year (bottom-up). No model is asked: every number is arithmetic on figures
the market_size section cited, the founder's own price, or another section's output, and
each carries its formula, inputs, citations and a confidence the citations earn. A method
without its inputs says which input is missing instead of guessing one.

No share of the market is assumed (step 6 of docs/treadle/SPECTRUM_PLAN_2026-12-08.md).
Until 2026-12-08 a "reachable" market was 30% of the whole when no source gave a share, and
a "winnable" one was 2%, 5% or 10% of that by a stage read from the founder's words,
divided by one plus a tenth of the rival count and held between 0.5% and 25%. All of it
came with market-recon's code; no study supports any of the values and no accepted figure
exists for either share. A third method, "value theory", was the bottom-up figure with the
founder's price held between half and double the typical rival's: the same count times a
price bounded by two more numbers nothing supported, and it could never be the figure
shown. All of that is gone. A reachable figure is given only where a source states the
share, and in place of the winnable one the report shows what a share would take
(share.py): customers for each seller, an even split, what the founder's goal asks of
both, capacity, and what one business in the trade takes in.

A sizing stored before the change keeps its figures and is shown as it was (is_stored):
nothing is worked out again from it.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Any

from .. import money as currencies       # this module has a money() of its own
from . import base, lineage, source_quality

KEY = "sizing"
LABEL = "Sizing calculation"
METHODS = ("bottom_up", "top_down")  # also the anchor preference
#: The methods of a sizing stored before 2026-12-08, for showing it as it was.
STORED_METHODS = ("bottom_up", "top_down", "value_theory")
FIGURE_KINDS = frozenset({"market_value", "customer_count", "price", "serviceable_share",
                          "growth_rate", "broader_spend", "seller_count", "seller_takings",
                          "other"})
STORED_TITLE = "Sizing the market (TAM, SAM and SOM)"
NO_SHARE = ("No published source gave the share of this market the business can serve, so "
            "no reachable figure is given.")
SOURCE_TYPES = frozenset({"web", "founder", "section"})
CONFIDENCES = ("high", "medium", "low", None)
_PERIOD = ((12, r"month|\bmo\b|/mo"), (1, r"year|annual|\byr\b|/yr"), (52, r"week"))
_SLOT_PERIOD = {"month": 12, "year": 1, "week": 52}
_SCALE = {"thousand": 1e3, "million": 1e6, "mn": 1e6, "billion": 1e9, "bn": 1e9, "trillion": 1e12}
#: Sizing works in the business's own currency, whatever that is (money.py). It was dollars
#: or pounds until 2026-12-08: a euro business was sized in dollars and its own euro
#: figures were dropped as "another currency".
#: Any currency named in a text: a standard code, or a sign that is not a word.
_CODE = re.compile(r"\b[A-Z]{3}\b")
#: A code in a sentence: beside its amount, "CHF 39" or "39 CHF".
_CODE_SAID = re.compile(r"(?<![A-Za-z])([A-Z]{3})\s?\d|\d\s?([A-Z]{3})(?![A-Za-z])")


def _markers(text: str, prose: bool = False) -> list[str]:
    """The currencies a text names, by code or by sign, in the order it names them. In a
    figure's unit a code counts wherever it stands ("CHF per household"). In a sentence
    (`prose`) it counts only beside a number and only for a currency in use: "ALL", "TRY"
    and "TOP" are codes, and words a founder writes in capitals."""
    from ..quantity import _signs_in

    if prose:
        found = [(m.start(), m.group(1) or m.group(2)) for m in _CODE_SAID.finditer(text)
                 if (m.group(1) or m.group(2)) in currencies.in_use()]
    else:
        found = [(m.start(), m.group(0)) for m in _CODE.finditer(text) if currencies.known(m.group(0))]
    found += [(at, currencies.principal(sign) or sorted(currencies.could_be(sign))[0])
              for sign in _signs_in(text) for at in [text.find(sign)]]
    return [code for _, code in sorted(found)]


def _amounts(currency: str) -> re.Pattern:
    """An amount of this currency written sign or code first: "$39", "CHF 39", "CA$39". A
    bare "$" is this currency when it is a dollar."""
    written = {currencies.sign(currency), currency} | {
        s for s in ("$", "£", "€", "¥", "₹") if currency in currencies.could_be(s)}
    signs = "|".join(sorted((re.escape(w) for w in written if w), key=len, reverse=True))
    return re.compile(rf"(?:{signs})\s?(\d[\d,]*(?:\.\d+)?)", re.I)
#: The billing period written right after a founder's amount: "$29/month", "$29 a month",
#: "$29 per month", "$29 monthly". A period elsewhere in the sentence is not the price's:
#: "$5 per latte, about 300 a week" is a per-item price and a volume, not $260 a year.
_ADJACENT_PERIOD = re.compile(
    r"\s*(?:usd\s*)?(?:/|per\s+|a\s+|an\s+|each\s+)?(month|mo|year|yr|annum|week|wk)\b"
    r"|\s*(?:usd\s*)?(monthly|annually|yearly|weekly)\b", re.I)
_PERIOD_WORD = {"month": 12, "mo": 12, "monthly": 12, "year": 1, "yr": 1, "annum": 1,
                "annually": 1, "yearly": 1, "week": 52, "wk": 52, "weekly": 52}
#: The unit between a founder's amount and its period: "$39 per practitioner per month".
#: Up to three words: "per inspector seat per month" went unread until 2026-12-01, and the
#: report sized its market on a rival's price instead.
_UNIT_THEN_PERIOD = re.compile(
    r"\s*(?:usd\s*)?(?:/|per\s+|a\s+|an\s+|each\s+)(?!(?:month|mo|year|yr|annum|week|wk)\b)"
    r"[a-z]+(?:[\s-](?!(?:per|a|an|each)\b)[a-z]+){0,2}(?=\s*/|\s+(?:per|a|an|each)\s)", re.I)
_PER_WORD = re.compile(r"\b(?:per|a|an|each)\s+([a-z]+)", re.I)
#: The model sometimes returns digits as text. "50,883" is that number; "about 5k" is not.
_PLAIN_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
#: What a count or a price counts. Figures in different families are never averaged: the
#: median of 2,448 households and 4,108 residents counts nothing.
_UNIT_FAMILIES = (
    ("seats", r"practitioner|seat|licen[cs]e|clinician|therapist|employee|staff"),
    ("businesses", r"establishment|business|compan|clinic|practice|firm|store|shop|"
                   r"restaurant|venue"),
    ("households", r"household|famil|home|consumer unit"),
    ("people", r"resident|people|person|adult|population|individual|consumer|user|parent|"
               r"member"),
)
_FAMILY_ORDER = ("businesses", "households", "people", "seats")
_FAMILY_NOUN = {"businesses": "business", "households": "household", "people": "person",
                "seats": "seat"}
#: A count of these holds several of the other, so one each is the least it can be.
_HOLDS = {("businesses", "seats"), ("households", "people")}
#: A money-per-customer-per-year figure the writer left as "other".
_SPEND_NAME = re.compile(r"spend|expenditure", re.I)
_SPEND_UNIT = re.compile(r"per\s+(household|person|capita|consumer|resident)", re.I)
_MONEY_UNIT = re.compile(r"usd|cad|eur|gbp|dollar|[$€£]", re.I)
#: A figure named as an average is a ratio, never a count of anything.
_AVERAGE = re.compile(r"\b(?:average|mean|median|typical)\b", re.I)
_FORECAST = re.compile(r"project|forecast|expected|estimated to reach", re.I)
_RIVALS = re.compile(r"compet|rival", re.I)
#: Money a business takes in. A figure for it is the seller's side of a sale, never what
#: one customer pays: receipts per establishment made 228 amusement businesses a $294.5M
#: "bottom-up" market for one golf studio (2026-11-11).
#: Figures that size a market, and the sources that may never supply one.
_MARKET_KINDS = frozenset({"market_value", "growth_rate", "serviceable_share"})
_CANNOT_SIZE = frozenset({source_quality.Tier.CONTENT_MILL, source_quality.Tier.PADDING,
                          source_quality.Tier.COMMUNITY})
#: Takings said for one seller: "receipts per establishment", "turnover per firm".
_PER_SELLER = re.compile(r"\bper[\s-]+(?:establishment|business|firm|company|store|shop|outlet|"
                         r"site|practice|employer|enterprise|location)\b", re.I)
_TAKINGS = re.compile(r"\breceipts?\b|\brevenues?\b|\bturnover\b|\bpayroll\b|\btakings\b|"
                      r"\bsales\b(?!\s+price)", re.I)
#: "per clinic", "/ household": one customer's spend, where "per year" alone is a whole market's.
_PER_CUSTOMER = re.compile(r"(?:\bper[\s-]+|/\s*)(?!(?:year|yr|annum|month|mo|quarter|week|day)\b)\w",
                           re.I)
_WHOLE_MARKET = re.compile(r"\bmarket\b", re.I)
#: Totals further apart than this are sources drawing the market differently.
_SPREAD = 2
TOP_DOWN_WARNING = ("This is an analyst's figure for a whole category, so the share of it shown "
                    "here is not a revenue forecast.")


# --------------------------------------------------------------------------- pure methods
def share_text(som_share: dict) -> str:
    """The winnable share of a sizing stored before 2026-12-08, for the reader. No new
    report has one. The rationale is the formula, kept in the stored data; printed, it
    read "pre launch base 2% x 1/(1 + 1/10) ..." (2026-11-20)."""
    return (f"Winnable share is set at about {som_share['value']:.1%}. That is this report's "
            "working assumption for a business at this stage, reduced for each rival counted: "
            "no published rate stands behind it, so read the winnable figure as an "
            "illustration and not as a forecast.")

def _annual(text: str) -> int | None:
    return next((mult for mult, pattern in _PERIOD if re.search(pattern, text, re.I)), None)


# --------------------------------------------------------------------------- citations
def _parse_day(value: Any) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.strip().replace("Z", "+00:00")).date()
    except ValueError:
        return None


def judge(value: float | None, citations: list[dict], now: datetime) -> tuple[str | None, bool]:
    """Confidence and verified. High needs two independent web domains; the founder's
    word is no domain, so alone it is low; anything else cited is medium.

    It once also needed every page "read within 180 days". A page is stamped with the day of
    the run when it is read, so that was true of every figure and said nothing of the year
    the figure describes. The year is shown beside the source instead (render_data)."""
    if not citations:
        return ("low" if value is not None else None), False
    web = [c for c in citations if c["source_type"] == "web"]
    domains = {base.registered_domain(c["url"]) for c in web} - {""}
    # An analyst house is one path to a figure, never independent proof: two of them
    # often restate one estimate, so they do not make it high.
    independent = {base.registered_domain(c["url"]) for c in web
                   if source_quality.classify(c["url"]) is not source_quality.Tier.RESEARCH} - {""}
    if len(independent) >= 2:
        return "high", True
    if all(c["source_type"] == "founder" for c in citations):
        return "low", False
    return "medium", bool(domains)


def number(value: float | None, formula: str, inputs: dict, citations: list[dict],
           now: datetime, note: str | None = None) -> dict:
    confidence, verified = judge(value, citations, now)
    return {"value": None if value is None else round(value, 2), "formula": formula,
            "inputs": inputs, "citations": citations, "confidence": confidence,
            "verified": verified, "note": note}


def _missing(formula: str, names: list[str]) -> dict:
    note = f"No published source gave {_either(names)}, so this method could not be used."
    return {"value": None, "formula": formula, "inputs": {}, "citations": [],
            "confidence": None, "verified": False, "note": note}


#: What each missing input is, in the reader's words (the gap notes used the input names).
NEED_WORDS = {"market_value": "a total yearly spend in this market",
              "customer_count": "a count of potential customers",
              "annual price per customer": "a yearly spend per customer in this category"}


def _either(names: list[str]) -> str:
    words = [NEED_WORDS.get(n, n) for n in names]
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " or " + words[-1]


# --------------------------------------------------------------------------- inputs
def read_figure(raw: Any, currency: str = "USD") -> tuple[dict | None, str | None]:
    """A usable figure with its value in the venture's currency (prices per year), or the
    reason it is skipped. Money is never converted: a figure in another currency is left out.

    What one seller takes in a year ("receipts per establishment") is marked `takings`,
    with a year of it, whatever kind the writer filed it under: it is never a customer's
    spend (ceiling), and where the buyers are the public it is the trade's own (share.py)."""
    # The writer sometimes copies the contract's description along with the kind.
    kind = str(raw.get("kind") or "").split(" ")[0] if isinstance(raw, dict) else ""
    if kind not in FIGURE_KINDS:
        return None, "a figure without a known kind was skipped"
    unit = str(raw.get("unit") or "")
    name = str(raw.get("name") or kind)
    value, url = _numeric(raw.get("value")), raw.get("source_url")
    if kind == "other":
        kind = _relabelled(name, unit)
    if (kind == "broader_spend" and _WHOLE_MARKET.search(name)
            and not _PER_CUSTOMER.search(f"{unit} {name}")):
        kind = "market_value"
    if kind in _MARKET_KINDS and source_quality.classify(url) in _CANNOT_SIZE:
        return None, (f'figure "{name}" comes from a market-research storefront or a site that '
                      "does not size markets, and was not used")
    if kind == "price" and _TAKINGS.search(f"{name} {unit}"):
        return None, (f'figure "{name}" is what businesses take in, not what a customer pays, '
                      "and was skipped")
    if kind == "customer_count" and _RIVALS.search(name):
        kind = "other"
    if value is None or value <= 0:
        return None, f'figure "{name}" has no positive number and was skipped'
    if not isinstance(url, str) or not url.startswith(("http://", "https://")) \
            or not base.registered_domain(url):
        return None, f'figure "{name}" has no source URL and was skipped'
    if kind == "market_value" and _is_forecast(name, raw.get("year")):
        return None, f'figure "{name}" is a forecast, not the market today, and was left out'
    if kind in ("market_value", "price", "broader_spend", "seller_takings") \
            and _currency_of(unit) != currency:
        return None, f'figure "{name}" is not in {currency} and was not converted'
    scale = next((m for w, m in _SCALE.items() if re.search(rf"\b{w}s?\b", unit, re.I)), 1.0)
    if kind in ("market_value", "customer_count", "seller_count"):
        value *= scale
    elif kind == "seller_takings":
        # Published takings are a year's unless the unit says otherwise.
        value *= scale * (_annual(unit) or 1)
    elif kind in ("price", "broader_spend"):
        mult = _annual(unit)
        if mult is None:
            return None, f'price figure "{name}" has no billing period and was not annualized'
        value *= mult
    elif kind == "serviceable_share":
        # The metrics contract asks for fractions; a value above 1 can only be a percent.
        value = value / 100 if value > 1 else value
        if not 0 < value <= 0.9:
            return None, f'serviceable share "{name}" is outside (0, 0.9] and was skipped'
    said = f"{name} {unit}"
    takings = kind == "seller_takings" or (
        kind in ("other", "broader_spend") and bool(_TAKINGS.search(said))
        and bool(_PER_SELLER.search(said)) and bool(_MONEY_UNIT.search(unit)))
    yearly = (value if kind in ("seller_takings", "broader_spend")
              else value * scale * (_annual(unit) or 1)) if takings else None
    citation = {"url": url, "title": str(raw.get("source_title") or url),
                "retrieved_at": raw.get("retrieved_at") if _parse_day(raw.get("retrieved_at")) else None,
                "source_type": "web", "year": _numeric(raw.get("year"))}
    return {"kind": kind, "name": name, "value": value, "unit": unit,
            "geography": str(raw.get("geography") or ""), "citation": citation,
            "year": _numeric(raw.get("year")), "trade_area": raw.get("trade_area") is True,
            # What a count made in code was made over, and the areas it covered
            # (trade_area.py). Only code says so: research.py strips both from a writer's.
            "over": raw.get("over") if raw.get("trade_area") is True
            and raw.get("over") in ("reach", "districts") else None,
            "areas": raw.get("areas") if isinstance(raw.get("areas"), list) else None,
            "takings": takings, "yearly": yearly}, None


def _shown(figure: dict) -> str:
    """A figure as a reader sees it; a rate or any share as a percent, or it prints as 0
    ("25-39 age share: 0" for 36.7%, 2026-11-17)."""
    unit = str(figure.get("unit") or "").strip()
    # "fraction of households" is a fraction too, and "GBP per household" is money: they
    # printed as "0" and a bare "114" (2026-12-01).
    rate = (figure["kind"] in ("growth_rate", "serviceable_share")
            or re.match(r"(?:fraction|share|proportion)\b", unit, re.I))
    if rate:
        return f'{figure["value"]:.1%}'
    if re.match(r"(?:percent|%)", unit, re.I):
        return f'{figure["value"]:g}%'
    code = currencies.code(unit[:3])
    if code:
        return currencies.show(round(figure["value"]), currencies.sign(code))
    return f'{figure["value"]:,.0f}'


def _relabelled(name: str, unit: str) -> str:
    """What a figure the writer left as "other" plainly is, read from its unit."""
    if _SPEND_NAME.search(name) and _SPEND_UNIT.search(unit) and _annual(unit) is not None:
        return "broader_spend"
    if _AVERAGE.search(name) or _PER_CUSTOMER.search(unit):
        # "Average practitioners per clinic: 4.2" is a ratio. Read as a count of customers
        # it sized a country's clinics at four seats (free check, 2026-12-08).
        return "other"
    return "customer_count" if _family(unit) and not _MONEY_UNIT.search(unit) else "other"


def _is_forecast(name: str, year: Any) -> bool:
    stated = _numeric(year)
    return bool(_FORECAST.search(name)) or (stated is not None and stated > date.today().year)


def _numeric(value: Any) -> float | None:
    if isinstance(value, str) and _PLAIN_NUMBER.fullmatch(value.strip()):
        value = float(value.strip().replace(",", ""))
    return base.finite_number(value)


def _family(unit: str) -> str | None:
    return next((name for name, pattern in _UNIT_FAMILIES if re.search(pattern, unit, re.I)), None)


def _currency_of(unit: str) -> str:
    """The currency a figure's unit names; one naming none is in US dollars, as every
    figure was read before, so an unmarked figure never counts as pounds."""
    named = _markers(unit)
    return named[0] if named else "USD"


def venture_currency(context: dict) -> str:
    """The currency the business is in: what the survey's record says (reach.py), else
    the currency the founder writes, else pounds when the code's own area spend is in
    pounds, else US dollars when nothing says.

    Only the founder's words and code-owned figures decide, never a writer's figure, so a
    page in another currency the research happened to read cannot change it.
    """
    from ..quantity import currency_of_the_business

    own = currency_of_the_business(context)
    if own:
        return own
    said = " ".join([*base.intake_facts(context).values(),
                     *(str(base.attribute(context, n).get("value") or "")
                       for n in ("pricing", "business_model"))])
    named = _markers(said, prose=True)
    if named:
        return named[0]
    raw = ((base.upstream(context, "market_size") or {}).get("metrics") or {}).get("figures")
    area = [f for f in raw if isinstance(f, dict) and f.get("trade_area") is True
            and f.get("kind") == "broader_spend"] if isinstance(raw, list) else []
    return "GBP" if area and all(_currency_of(str(f.get("unit") or "")) == "GBP"
                                 for f in area) else "USD"


def founder_price(context: dict, currency: str = "USD") -> tuple[float | None, dict | None, str]:
    """The founder's own annual price per customer, when one amount and a period are stated.

    Only customer-stated answers count (an inferred attribute is not the founder's word),
    and unit_economics is never read: it mixes the price with what each sale costs. An
    answer that names another currency anywhere is not read as this one.
    """
    from ..quantity import founder_numbers

    from ..quantity import not_known

    if not_known(context, "price"):
        return None, None, "The founder was asked for the price and said it is not settled yet."
    numbers = founder_numbers(context)
    typed = numbers.price()
    if numbers.paid_by_commission():
        # What the founder keeps of a sale is not what customers spend in the market, and the
        # whole sale in the words is not theirs: no founder price is used for the market size.
        return None, None, "The business is paid a commission, so no price of its own sizes the market."
    if typed is not None and typed.period and (typed.currency or "USD") == currency:
        annual = typed.yearly()
        lineage.read("price", annual, typed, note="a year of the price")
        cite = {"url": "", "title": "Founder's answer (pricing)", "retrieved_at": None, "source_type": "founder"}
        return annual, cite, (f"Founder price {money(typed.amount, currency)} annualized to "
                              f"{money(annual, currency)}.")
    for label, value in _price_sources(context):
        annual, amount = _price_from(value, currency)
        if annual is not None:
            lineage.read("price", annual, pattern=_amounts(currency), field=label, note="a year of the price",
                         text=str(value.get("value") if isinstance(value, dict) else value)[:200])
            # The reader's words: "survey business_model" was printed in the sources list.
            cite = {"url": "", "title": f"Founder's answer ({label.replace('_', ' ')})", "retrieved_at": None,
                    "source_type": "founder"}
            return annual, cite, (f"Founder price {money(amount, currency)} annualized to "
                                  f"{money(annual, currency)}.")
    return None, None, "The founder stated no single recurring price that can be annualized."


def _price_sources(context: dict) -> list[tuple[str, Any]]:
    facts = base.intake_facts(context)
    sources = []
    for name in ("pricing", "business_model"):
        record = base.attribute(context, name)
        if record.get("basis") == "customer_stated":
            sources.append((f"{name} attribute", record.get("value")))
        sources.append((f"survey {name}", facts.get(name)))
    return sources


def priced_per(context: dict, currency: str = "USD") -> str | None:
    """What the founder's price buys one of ("practitioner"), when the wording says."""
    from ..quantity import founder_numbers

    typed = founder_numbers(context).price()
    if typed is not None and typed.period and typed.per:
        return typed.per
    for _, value in _price_sources(context):
        if _price_from(value, currency)[0] is not None:
            text = str((value.get("unit") if isinstance(value, dict) else value) or "")
            # The last word of the unit says what is bought: "per inspector seat" is a seat.
            # Read as "inspector", the price was taken for one item's and dropped from the
            # market size (2026-12-01).
            amount = next(_amounts(currency).finditer(text), None)
            unit = _UNIT_THEN_PERIOD.match(text, amount.end()) if amount else None
            if unit:
                return re.findall(r"[a-z]+", unit.group(0).lower())[-1]
            words = [w.lower() for w in _PER_WORD.findall(text)]
            return next((w for w in words if w not in _PERIOD_WORD), None)
    return None


def _price_from(value: Any, currency: str = "USD") -> tuple[float | None, float | None]:
    if isinstance(value, dict) and value.get("kind") == "price":
        amount, mult = base.finite_number(value.get("value")), _SLOT_PERIOD.get(value.get("period"))
        if amount and mult and value.get("currency") in (None, currency):
            return amount * mult, amount
        return None, None
    if not isinstance(value, str) or any(
            named != currency and not _same_sign(named, currency, value) for named in _markers(value, prose=True)):
        return None, None
    matches = list(_amounts(currency).finditer(value))
    if not matches:
        return None, None
    said = [_annualised(value, m) for m in matches]
    first = said[0]
    if first is None:
        return None, None
    # Several amounts are one price only when each is that price billed another way:
    # "$29 a month, or $290 a year up front". Tiers ("$39 ... $99 a month") are not.
    # An amount with no period of its own is read as a year's ("$390 a seat if they pay for
    # the year"): it is the same price only if it is close to twelve months of the first.
    years = [a[0] if a is not None else float(m.group(1).replace(",", ""))
             for a, m in zip(said[1:], matches[1:])]
    if len({m.group(1) for m in matches}) > 1 and any(
            abs(year - first[0]) > _SAME_PRICE * first[0] for year in years):
        return None, None
    return first


#: Two amounts whose years are this close are one price billed two ways (an up-front year
#: is usually a month or two off twelve months).
_SAME_PRICE = 0.25


def _annualised(value: str, match: re.Match) -> tuple[float, float] | None:
    """(a year of it, the amount) for an amount followed by its period, else None."""
    unit = _UNIT_THEN_PERIOD.match(value, match.end())
    period = _ADJACENT_PERIOD.match(value, unit.end() if unit else match.end())
    if period is None:
        return None
    mult = _PERIOD_WORD[(period.group(1) or period.group(2)).lower()]
    amount = float(match.group(1).replace(",", ""))
    return (amount * mult, amount) if amount > 0 else None


def _latest_per_source(figures: list[dict]) -> list[dict]:
    """One source's estimates of a place over several years are one figure, at the latest."""
    def source(figure: dict) -> tuple[str, str]:
        return base.registered_domain(figure["citation"]["url"]), figure["geography"]

    def year(figure: dict) -> float:
        return figure.get("year") or 0

    latest: dict[tuple[str, str], float] = {}
    for figure in figures:
        if figure["kind"] == "market_value":
            latest[source(figure)] = max(latest.get(source(figure), 0), year(figure))
    return [f for f in figures if f["kind"] != "market_value" or year(f) == latest[source(f)]]


def unknown_sources(figures: list[dict]) -> list[str]:
    """What the reader is told when a figure the market is sized from comes from a page
    whose standing is not known. A storefront, a vendor page or a forum is refused
    (read_figure); a statistics agency, a research house or a news report is taken; a page
    that is none of these is taken too, since no list holds every trade body. Until
    2026-12-09 it was taken silently: a share of households from an unrecognised website
    narrowed a market with nothing said beside the size it gave."""
    said = []
    for figure in figures:
        url = figure["citation"].get("url") or ""
        if figure["kind"] in _MARKET_KINDS and source_quality.classify(url) is source_quality.Tier.UNKNOWN:
            site = base.registered_domain(url)
            said.append(f'The figure "{figure["name"]}" comes from a web page whose standing is not known'
                        + (f" ({site})" if site else "") + ": not official statistics, a named research "
                        "house or a news report. The sizes built on it are only as sound as that page.")
    return list(dict.fromkeys(said))


def source_spread(figures: list[dict]) -> str | None:
    """What it means when the sources for one market are far apart."""
    totals = [f["value"] for f in figures if f["kind"] == "market_value"]
    if len(totals) < 2 or max(totals) <= _SPREAD * min(totals):
        return None
    return (f"Sources for this market disagree, from {money(min(totals))} to {money(max(totals))}, "
            "so they likely draw it differently. Treat the total as a rough range.")


def _pooled(figures: list[dict], kind: str) -> tuple[float | None, list[dict]]:
    chosen = [f for f in figures if f["kind"] == kind]
    return base.median(f["value"] for f in chosen), [f["citation"] for f in chosen]


def _first_market(counts: list[dict], where: str | None) -> list[dict]:
    """The counts for the place the founder names first; a later market is not the market."""
    text = (where or "").lower()
    named = {f["geography"]: text.find(f["geography"].lower()) for f in counts
             if f["geography"] and f["geography"].lower() in text}
    return [f for f in counts if f["geography"] == min(named, key=named.get)] if named else counts


def customer_base(figures: list[dict], prefer: str | None, where: str | None = None,
                  buyers: str | None = None) -> tuple[list[dict], str | None]:
    """The customer counts that measure one thing, and a warning when others were left out.

    The founder's first market only. One family of unit: the price's when a count of it
    exists, else businesses, then households, then people. Sources for one place back each
    other; counts for different places are different questions, so the widest is used and
    the choice is stated.
    """
    counts = [f for f in figures if f["kind"] == "customer_count"]
    fixed = [f for f in counts if f["trade_area"]]
    if fixed:
        return fixed, None
    counts = _first_market(counts, where)
    # A venture that sells to people is not bought from by businesses: a count of them is
    # usually its own industry, its competitors.
    sellers = [f for f in counts if buyers in ("people", "households")
               and _family(f["unit"]) == "businesses"]
    counts = [f for f in counts if f not in sellers]
    left_out = (f"A count of businesses ({sellers[0]['name']}) was left out: the customers here "
                f"are {buyers}, not businesses.") if sellers else None
    if not counts:
        return [], left_out
    families: dict[str | None, list[dict]] = {}
    for figure in counts:
        families.setdefault(_family(figure["unit"]), []).append(figure)
    family = next((k for k in (prefer, *_FAMILY_ORDER) if k and k in families), None)
    group = families.get(family, [])
    places = sorted({f["geography"] for f in group if f["geography"]})
    if len(places) < 2:
        return group, left_out
    widest = max(group, key=lambda f: f["value"])
    chosen = (f"Customer counts cover different places ({', '.join(places)}); the widest, "
              f"{widest['geography']}, was used.")
    return [widest], " ".join(w for w in (left_out, chosen) if w)


def unit_warning(count: dict, per: str | None) -> str | None:
    """What it means when the customers counted are not what the price is per."""
    counted, priced = _family(count["unit"]), _family(per or "")
    if not counted or not priced or counted == priced:
        return None
    if (counted, priced) in _HOLDS:
        return (f"The count is {count['unit']} but the price is per {per}, so this assumes one "
                f"{per} in each and is a floor.")
    return (f"The count is {count['unit']} but the price is per {per}, so the two do not "
            "measure the same thing and the total may overstate the market.")


def ceiling(figures: list[dict], customers: list[dict]) -> dict | None:
    """Everything these customers spend on a wider category: an upper limit, never a TAM."""
    # Receipts per establishment filed as a customer's spend made an "upper limit" of
    # customers x one seller's takings (stored reports, 2026-12-08).
    spends = [f for f in figures if f["kind"] == "broader_spend" and not f.get("takings")]
    spends = [f for f in spends if f["trade_area"]] or spends
    if not spends or not customers:
        return None
    spent_by = _family(spends[0]["unit"]) or _family(spends[0]["name"])
    if spent_by != _family(customers[0]["unit"]):
        return None
    count, spend = base.median(f["value"] for f in customers), base.median(f["value"] for f in spends)
    return {"value": round(count * spend, 2), "customers": count, "unit": customers[0]["unit"],
            "spend": spend, "category": spends[0]["name"],
            "geography": customers[0]["geography"],
            "spend_geography": spends[0].get("geography"),
            "citations": [f["citation"] for f in customers + spends]}


#: Words for the customer itself: a price "per client" is a price per customer.
_CUSTOMER_WORD = re.compile(r"client|customer|account|subscriber|patient|student|member|"
                            r"user|tenant|guest", re.I)


def per_item(per: str | None) -> bool:
    """Whether a price is per item (plant, job, candle) rather than per customer."""
    return bool(per) and _family(per) is None and not _CUSTOMER_WORD.search(per)


def estimate_base(context: dict, customers: list[dict], currency: str) -> dict | None:
    """What an estimate can stand on when no method could size the market: a sourced count
    of customers and the founder's price for one item. The fallback ladder's last rung
    (the report's composing pass) supplies how many buy and how often, as labelled
    assumptions; code does the arithmetic. None without both."""
    from . import economics

    priced = economics.price(context)
    low, high, per, sign = ((priced[0], priced[0], priced[1], priced[2]) if priced
                            else stated_price_range(context) or (None, None, None, None))
    if not customers or low is None or str(sign).strip() not in (currencies.sign(currency), *(
            s for s in ("$", "£", "€", "¥", "₹") if currency in currencies.could_be(s))):
        return None
    # A stated range is used at its middle: its two ends on top of two assumed ranges made
    # a 27-fold spread that told the founder nothing (2026-11-20).
    return {"customers": base.median(f["value"] for f in customers),
            "name": customers[0]["name"] if len(customers) == 1 else None,
            "unit": customers[0]["unit"], "geography": customers[0]["geography"],
            "citations": [f["citation"] for f in customers],
            "price": (low + high) / 2, "price_range": [low, high] if high != low else None,
            "per": per, "period": _billed_every(context, per), "currency": currency}


def _billed_every(context: dict, per: str | None) -> str | None:
    """The period the founder bills each item over, when they say one: "£4 per plant per
    month" -> "month"."""
    from . import revenue_plan

    text = revenue_plan.answer_to(context, "business_model") or ""
    match = re.search(rf"\b{re.escape(per or '')}s?\s+(?:per|a|an|each)\s+(month|week|year)\b",
                      text, re.I) if per else None
    return match.group(1).lower() if match else None


#: Amounts in the founder's business-model answer, with the words around them.
_SAID_AMOUNT = re.compile(r"([$£])\s?(\d[\d,]*(?:\.\d+)?)\s*(k\b)?", re.I)
_SAID_RATE = re.compile(r"\s*(?:ish\s*)?(?:a|an|per|each|/)\s*(?:day|week|month|year|hour)\b",
                        re.I)


def stated_price_range(context: dict) -> tuple[float, float, str, str] | None:
    """The lowest and highest prices the founder states for one job, when they give a
    range instead of one price ("maybe $150 for a small load, full truck probably $600").

    Read from their business-model answer only, in one currency; an amount in a sentence
    about what they spend, or charged by the hour, day or month, is not a price here."""
    from . import revenue_plan

    text = revenue_plan.answer_to(context, "business_model") or ""
    amounts, signs = [], set()
    for match in _SAID_AMOUNT.finditer(text):
        if revenue_plan._in_a_cost(text, match.start()) or _SAID_RATE.match(text, match.end()):
            continue
        value = float(match.group(2).replace(",", "")) * (1000 if match.group(3) else 1)
        if value > 0:
            amounts.append(value)
            signs.add(match.group(1))
    if len(set(amounts)) < 2 or len(signs) != 1:
        return None
    return min(amounts), max(amounts), "job", signs.pop()


# --------------------------------------------------------------------------- produce
def produce(context: dict, *, model=None, session=None, env=None, now=None) -> dict:
    now = now or datetime.now(timezone.utc)
    warnings: list[str] = []
    market = base.upstream(context, "market_size")
    raw = ((market or {}).get("metrics") or {}).get("figures")
    if market is None:
        warnings.append("The market_size section did not run, so no sourced figure was available.")
    from .. import reach
    from . import share as shares

    currency = venture_currency(context)
    firms = reach.sells_to_firms(reach.of(context))
    figures = []
    for item in raw if isinstance(raw, list) else []:
        figure, why = read_figure(item, currency)
        if figure:
            figures.append(figure)
        else:
            warnings.append(why)
    figures = _latest_per_source(figures)
    warnings += unknown_sources(figures)
    pricing = ((base.upstream(context, "pricing") or {}).get("data") or {})
    monthly = base.finite_number(pricing.get("category_median_monthly"))
    if monthly and monthly > 0 and (pricing.get("currency") or "USD") == currency:
        figures.append({"kind": "price", "name": "pricing section category median",
                        "value": monthly * 12, "geography": "", "citation": {
                            "url": "", "title": "Pricing section category median (monthly x 12)",
                            "retrieved_at": None, "source_type": "section"}})
    geos = {f["geography"] for f in figures if f["kind"] == "market_value" and f["geography"]}
    if len(geos) > 1:
        warnings.append(f"Market-value figures cover different places ({', '.join(sorted(geos))}); "
                        "their median mixes them.")
    inputs = {kind: _pooled(figures, kind) for kind in
              ("market_value", "price", "serviceable_share")}
    per = priced_per(context, currency)
    where = base.stated(context, "geography") or base.intake_facts(context).get("geography")
    buyers = (_family(base.stated(context, "target_customer") or "")
              or _family(base.stated(context, "buyer") or ""))
    customers, place_warning = customer_base(figures, _family(per or ""), where, buyers)
    inputs["customer_count"] = (base.median(f["value"] for f in customers),
                                [f["citation"] for f in customers])
    warnings += [place_warning] if place_warning else []
    price, price_cite, price_note = founder_price(context, currency)
    if price is not None and per_item(per):
        # "£4 per plant per month" is £48 a plant a year, not what one customer spends: as
        # ARPU it sized 3,940 offices at £189K (2026-11-20). The estimate rung reads it.
        price, price_cite = None, None
        price_note = (f"The founder's price is per {per}, not per customer, so it is not a "
                      "yearly spend per customer.")
    methods = {name: _method(name, inputs, (price, price_cite, price_note), now) for name in METHODS}
    anchor = next((m for m in METHODS if methods[m]["tam"]["value"] is not None), None)
    if anchor == "top_down":
        warnings.append(TOP_DOWN_WARNING)
        warnings += [text for text in (source_spread(figures),) if text]
    counted = methods["bottom_up"]["tam"]["value"] is not None
    if counted and price is not None and unit_warning(customers[0], per):
        warnings.append(unit_warning(customers[0], per))
    limit = None if anchor else ceiling(figures, customers)
    block = shares.build(
        context, figures=figures, limit=limit, firms=firms, currency=currency,
        market=methods[anchor]["tam"]["value"] if anchor else None,
        counted_market=anchor == "bottom_up",
        customers={"value": inputs["customer_count"][0], "unit": customers[0]["unit"],
                   "geography": customers[0]["geography"],
                   # Counted by code over the business's own areas or its districts
                   # (trade_area.py); any other count is for whatever place its source chose.
                   "over": customers[0]["over"]
                   if all(f["over"] == customers[0]["over"] for f in customers) else None,
                   "areas": customers[0]["areas"],
                   "citations": inputs["customer_count"][1]} if customers else None)
    everyone = ([f"The count is every {_FAMILY_NOUN.get(_family(customers[0]['unit']), 'customer')} "
                 "in the area, not only likely buyers."] if counted or block["customers"] else [])
    even = (["An even split supposes that no seller is preferred over another: it is a "
             "yardstick, not a forecast."] if block["even"] else [])
    gaps = list(dict.fromkeys(methods[m]["tam"]["note"] for m in METHODS
                              if methods[m]["tam"]["value"] is None))
    missing = list(dict.fromkeys(NEED_WORDS.get(n, n) for m in METHODS
                                 for n in methods[m].get("needs", [])))
    found = [f'{f["name"]}: {_shown(f)} ({f["citation"]["title"]})' for f in figures][:3]
    data = {"methods": methods, "anchor_method": anchor, "share": block,
            "currency": currency,
            "gaps": gaps, "warnings": list(dict.fromkeys(warnings)),
            "found": found, "missing": missing,
            "ceiling": limit,
            "base": None if anchor else estimate_base(context, customers, currency)}
    cited = any(methods[m]["tam"]["value"] is not None and methods[m]["tam"]["citations"]
                for m in METHODS)
    chosen = methods[anchor] if anchor else None
    return base.envelope(
        LABEL, narrative(data), data=data, status="derived" if cited else "partial",
        findings=[f"{m}: TAM {money(methods[m]['tam']['value'], currency)} "
                  f"({methods[m]['tam']['confidence']} confidence)" for m in METHODS
                  if methods[m]["tam"]["value"] is not None] + shares.lines(block, currency)[:4],
        assumptions=list(dict.fromkeys(
            [a for m in METHODS for a in methods[m]["assumptions"]] + everyone + even)),
        uncertainties=gaps + data["warnings"],
        metrics={"anchor_method": anchor, "currency": currency,
                 "ceiling": data["ceiling"]["value"] if data["ceiling"] else None,
                 **{k: chosen[k]["value"] if chosen else None for k in ("tam", "sam")},
                 "customers_per_seller": block["per_seller"],
                 "even_share": block["even"]["share"] if block["even"] else None,
                 "goal_share": _goal_share(block)})


def _goal_share(block: dict) -> float | None:
    """The part of the customers counted the founder's goal takes, else of the market."""
    goal = block.get("goal") or {}
    return goal.get("of_customers") if goal.get("of_customers") is not None else goal.get("of_market")


def _method(name: str, inputs: dict, founder: tuple, now: datetime) -> dict:
    (market, market_c), (customers, customers_c) = inputs["market_value"], inputs["customer_count"]
    (comparable, comparable_c), (sourced_share, share_c) = inputs["price"], inputs["serviceable_share"]
    price, price_cite, price_note = founder
    assumptions = []
    if name == "top_down":
        formula = "TAM = market_value"
        need = [] if market is not None else ["market_value"]
        value, ins, cites = market, {"market_value": market}, market_c
    else:
        formula = "TAM = customers x ARPU"
        arpu, arpu_c = (price, [price_cite]) if price is not None else (comparable, comparable_c)
        need = [n for n, v in (("customer_count", customers), ("annual price per customer", arpu))
                if v is None]
        value = customers * arpu if not need else None
        ins, cites = {"customers": customers, "arpu": arpu}, customers_c + arpu_c
        assumptions.append(price_note if price is not None else
                           "ARPU is the median public price per year; the founder's price was not usable.")
    if need:
        return {"tam": _missing(formula, need), "sam": _missing("SAM = TAM x serviceable_share", need),
                "assumptions": [], "needs": need}
    tam = number(value, formula, ins, cites, now)
    if name != "top_down":
        # High means two independent sources gave the same figure. A count times a price has
        # one source for each input, so two domains among its citations corroborate nothing.
        tam = _no_surer(tam, tam["confidence"], "medium")
    if sourced_share is None:
        # No share is assumed: 30% of the whole stood here with no source until 2026-12-08.
        sam = {"value": None, "formula": "SAM = TAM x serviceable_share", "inputs": {},
               "citations": [], "confidence": None, "verified": False, "note": NO_SHARE}
    else:
        sam = number(tam["value"] * sourced_share, "SAM = TAM x serviceable_share",
                     {"tam": tam["value"], "serviceable_share": sourced_share}, cites + share_c, now)
        # A figure is no surer than the least sure thing it was multiplied from.
        sam = _no_surer(sam, tam["confidence"], judge(sourced_share, share_c, now)[0])
    return {"tam": tam, "sam": sam, "assumptions": assumptions}


def _no_surer(figure: dict, *inputs: str | None) -> dict:
    """The figure with the confidence of its least sure input, and verified only when that
    is better than low."""
    order = {"high": 2, "medium": 1, "low": 0, None: 0}
    least = min(inputs, key=lambda c: order[c])
    return {**figure, "confidence": least or "low", "verified": figure["verified"] and order[least] > 0}


# --------------------------------------------------------------------------- text
def money(value: float | None, currency: str = "USD") -> str:
    if value is None:
        return "n/a"
    sign = currencies.before(currency) or "$"
    for floor, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(value) >= floor:
            return f"{sign}{value / floor:.1f}".rstrip("0").rstrip(".") + suffix
    return f"{sign}{value:,.0f}"


def _same_sign(named: str, currency: str, text: str) -> bool:
    """Whether a currency a text seems to name is only the business's own, written with a
    sign several currencies share: "$39" names US dollars to the world and Canadian
    dollars to a Canadian."""
    from ..quantity import _signs_in

    return any({named, currency} <= currencies.could_be(s) for s in _signs_in(text))


def ceiling_text(limit: dict, currency: str = "USD") -> str:
    # Each figure with its own place: a national average spend was labelled with the local
    # area the households were counted in (2026-12-01).
    place = f" ({limit['geography']})" if limit["geography"] else ""
    whose = limit.get("spend_geography")
    average = f", the {whose} average" if whose and whose != limit["geography"] else ""
    return (f"The upper limit is {money(limit['value'], currency)}: {limit['customers']:,.0f} "
            f"{limit['unit']}{place} x {money(limit['spend'], currency)} a year "
            f"({limit['category']}{average}). This market is only part of that.")


def narrative(data: dict) -> str:
    anchor, currency = data["anchor_method"], data.get("currency", "USD")
    if anchor is None:
        # No "n/a" and no empty table (2026-11-20): say plainly that no figure could be
        # sourced, give the outer limit as a labelled estimate when there is one, and leave
        # the missing inputs to the report's list of what is not yet known.
        found = data.get("found") or []
        missing = data.get("missing") or ["a sourced input"]
        text = ("We could not put a sourced figure on the size of this market yet: no "
                f"published source gave {' or '.join(missing)}"
                + (f" (the research did find {'; '.join(found)})" if found else "") + ".")
        if data.get("ceiling"):
            text += (" Estimate, not a market size: " + ceiling_text(data["ceiling"], currency)
                     + " It is the most these customers could spend, not what this venture "
                     "can win.")
        text += (" A count of likely customers in the area and what each spends a year "
                 "on this would size it; both are listed under what we don't know yet.")
        return " ".join([text, *_share_lines(data)])
    m = data["methods"][anchor]
    text = (f"Anchored on the {anchor.replace('_', '-')} method, in {currency}: "
            f"TAM {money(m['tam']['value'], currency)} ({m['tam']['formula']})")
    if m["sam"]["value"] is not None:
        text += (f", SAM {money(m['sam']['value'], currency)} (TAM x a published share of "
                 f"{m['sam']['inputs']['serviceable_share']:.0%})")
    text += ". No share of it is assumed."
    return " ".join([text, *([TOP_DOWN_WARNING] if anchor == "top_down" else []), *_share_lines(data)])


def is_stored(data: Any) -> bool:
    """Whether a sizing was stored before 2026-12-08: it holds a winnable share. It is
    shown as it was and nothing is worked out again from it."""
    return isinstance(data, dict) and isinstance(data.get("som_share"), dict)


def _share_lines(data: dict) -> list[str]:
    from . import share as shares

    return shares.lines(data.get("share"), data.get("currency", "USD"))


# --------------------------------------------------------------------------- data
def _check_number(item: Any, where: str) -> None:
    if not isinstance(item, dict) or not isinstance(item.get("formula"), str):
        raise ValueError(f"{where} needs a formula")
    value = item.get("value")
    if value is not None and (base.finite_number(value) is None or value < 0):
        raise ValueError(f"{where} value must be a non-negative number or null")
    if item.get("confidence") not in CONFIDENCES or not isinstance(item.get("verified"), bool):
        raise ValueError(f"{where} needs a confidence and a verified flag")
    if not isinstance(item.get("inputs"), dict) or not isinstance(item.get("citations"), list):
        raise ValueError(f"{where} needs inputs and citations")
    if any(not isinstance(c, dict) or c.get("source_type") not in SOURCE_TYPES
           for c in item["citations"]):
        raise ValueError(f"{where} has a citation without a known source type")
    if value is None and not isinstance(item.get("note"), str):
        raise ValueError(f"{where} must say why it was not computed")


def validate_data(data: dict) -> None:
    stored = is_stored(data)
    names, parts = (STORED_METHODS, ("tam", "sam", "som")) if stored else (METHODS, ("tam", "sam"))
    if not isinstance(data, dict) or not isinstance(data.get("methods"), dict) \
            or set(data["methods"]) != set(names):
        raise ValueError("sizing data needs its methods")
    for name, method in data["methods"].items():
        if not isinstance(method, dict) or not isinstance(method.get("assumptions"), list):
            raise ValueError(f"{name} needs its assumptions")
        for part in parts:
            _check_number(method.get(part), f"{name}.{part}")
    if data.get("anchor_method") not in (*names, None):
        raise ValueError("anchor_method must name a method")
    if stored:
        share = data["som_share"]
        if not isinstance(share.get("rationale"), str) or (
                share.get("value") is not None and base.finite_number(share["value"]) is None):
            raise ValueError("som_share needs a value or a reason it has none")
    else:
        from . import share as shares

        shares.validate(data.get("share"))
    limit = data.get("ceiling")
    if limit is not None and (not isinstance(limit, dict)
                              or base.finite_number(limit.get("value")) is None):
        raise ValueError("ceiling needs a value")
    for field in ("gaps", "warnings", *[f for f in ("found", "missing") if f in data]):
        if not isinstance(data.get(field), list) or not all(isinstance(x, str) for x in data[field]):
            raise ValueError(f"{field} must be a list of text")


#: How each method works, as the reader reads it. The stored formula ("TAM = comparable_price
#: x positioning_factor x customers") is the engine's record; printed, it was the last engine
#: text in the beta reports (2026-11-20 review).
HOW = {"top_down": "The published total for this market",
       "bottom_up": "Customers counted, times what each pays a year",
       "value_theory": "Customers counted, times the typical rival price a year, scaled by how "
                       "the founder's price compares (between half and double)"}


#: Under a stored sizing's table: the one confidence shown is the whole market's.
SHARES_NOTE = ("The reachable and winnable figures are the whole market multiplied by assumed "
               "shares, so they are less sure than it: read both as low confidence unless a "
               "source for the share is listed.")


def _of_year(citation: dict) -> str:
    """The year a source's figure describes, said beside it; nothing when it gave none."""
    year = citation.get("year")
    return f" (figure for {year:g})" if isinstance(year, (int, float)) and year else ""


def _stored_html(data: dict) -> str:
    """A sizing stored before 2026-12-08, shown as it was: its three methods, its reachable
    and winnable figures, and the sentence that calls the winnable share an assumption."""
    rows, currency = [], data.get("currency", "USD")
    for name in STORED_METHODS:
        m = data["methods"][name]
        if m["tam"]["value"] is None:
            continue
        rows.append((name.replace("_", "-"),
                     *(money(m[part]["value"], currency) if m[part]["value"] is not None
                       else "not yet sourced" for part in ("tam", "sam", "som")),
                     m["tam"]["confidence"] or "", HOW.get(name, "")))
    html = (base.render_table(("Method", "Whole market", "Reachable", "Winnable",
                               "Confidence in the whole market", "How it was worked out"), rows)
            if rows else "")
    if rows:
        html += f"<p>{base.esc(SHARES_NOTE)}</p>"
    if data["som_share"]["value"] is not None:
        html += f"<p>{base.esc(share_text(data['som_share']))}</p>"
    return html


REACHABLE_NOTE = ("Reachable is the whole market times a published share of it the business "
                  "can serve; the share's source is listed below.")
SHARE_HEADING = "What a share of it would take"


def render_data(data: dict) -> str:
    """Only the methods that produced a figure: an uncomputed one is a gap, listed with the
    report's other unknowns, never a row of "n/a" (2026-11-20). A reachable column only
    where a source gave the share."""
    currency = data.get("currency", "USD")
    cited = [c for m in data["methods"].values() for c in m["tam"]["citations"]]
    if is_stored(data):
        html = _stored_html(data)
    else:
        sized = [(name, data["methods"][name]) for name in METHODS
                 if data["methods"][name]["tam"]["value"] is not None]
        reachable = any(m["sam"]["value"] is not None for _, m in sized)
        rows = [(name.replace("_", "-"), money(m["tam"]["value"], currency),
                 *((money(m["sam"]["value"], currency) if m["sam"]["value"] is not None
                    else "no published share",) if reachable else ()),
                 m["tam"]["confidence"] or "", HOW.get(name, "")) for name, m in sized]
        html = base.render_table(("Method", "Whole market", *(("Reachable",) if reachable else ()),
                                  "Confidence in the whole market", "How it was worked out"),
                                 rows) if rows else ""
        if reachable:
            html += f"<p>{base.esc(REACHABLE_NOTE)}</p>"
            cited += [c for _, m in sized for c in m["sam"]["citations"]]
        said = _share_lines(data)
        if said:
            html += f"<h4>{base.esc(SHARE_HEADING)}</h4>" + base.render_list(said)
        block = data.get("share") or {}
        cited += (block.get("customers") or {}).get("citations") or []
        cited += [f["citation"] for f in ((block.get("outside") or {}).get(k) for k in ("takings", "sellers"))
                  if f and isinstance(f.get("citation"), dict)]
    if data.get("ceiling"):
        html += f"<p>{base.esc(ceiling_text(data['ceiling'], currency))}</p>"
    sources = {c["title"]: c for c in cited}
    if sources:
        html += "<h4>Sources</h4>" + base.render_list(
            f"{c['title']} {c['url']}".strip() + _of_year(c) for c in sources.values())
    if data["warnings"]:
        html += "<h4>Warnings</h4>" + base.render_list(data["warnings"])
    return html
