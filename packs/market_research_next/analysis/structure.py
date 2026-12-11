"""What the strategy sections may print about a market's structure: measured drivers only.

Step 9 of docs/treadle/SPECTRUM_PLAN_2026-12-08.md (design in STEP9_DESIGN_2026-12-11.md).
Until then a model rated Porter's 32 sub-factors High, Medium or Low, rated each force and
the profit potential, and picked a generic strategy, with no rule from anything measured
(audit, 2026-12-08). Porter gives no such scale and asks for quantities: how many sellers,
what share of the buyer's spend, what it costs to enter. This module works out the ones
the run holds, from the founder's figures (economics.py), the rival grades (rivals.py), the
counts (share.py), the prices found (pricing) and the published survival rates
(survival.py), and says of every other driver that it is not measured, and why.

Code only, no model. Rows hold numbers, names and keys; the words are made here, in
`said`, when a section renders.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from . import base

MEASURED, NOT_MEASURED = "measured", "not_measured"
#: Where a measured driver's value comes from, in the words a reader sees beside it.
BASES = {"counted": "Counted", "found": "Found", "founder": "The founder's figure",
         "worked_out": "Worked out", "sourced": "Published"}
NOT_MEASURED_WORD = "Not measured"

FORCE_LABELS = {
    "entry": "Threat of entry",
    "rivalry": "Rivalry among existing competitors",
    "buyer": "Bargaining power of buyers",
    "supplier": "Bargaining power of suppliers",
    "substitutes": "Threat of substitutes",
}
#: Porter's sub-factors, as gnurio/porter-strategy-skills (CC BY 4.0) names them.
SUBFACTORS: dict[str, tuple[str, ...]] = {
    "entry": (
        "Economies of scale", "Product differentiation", "Capital requirements",
        "Switching costs", "Access to distribution channels",
        "Cost disadvantages independent of scale", "Government policy",
        "Expected retaliation"),
    "rivalry": (
        "Numerous or equally balanced competitors", "Slow industry growth",
        "High fixed or storage costs", "Lack of differentiation or switching costs",
        "Capacity augmented in large increments", "Diverse competitors",
        "High strategic stakes", "High exit barriers"),
    "buyer": (
        "Buyer concentration or large volume purchases",
        "Products standard or undifferentiated", "Buyer faces few switching costs",
        "Buyer earns low profits", "Threat of backward integration",
        "Product unimportant to buyer's quality", "Buyer has full information"),
    "supplier": (
        "Supplier concentration", "Availability of substitutes for the supplier's product",
        "Industry is not an important customer of the supplier",
        "Supplier's product is an important input",
        "Supplier differentiation or switching costs", "Threat of forward integration"),
    "substitutes": (
        "Price-performance of substitutes", "Switching costs to substitutes",
        "Buyer propensity to substitute"),
}

#: The drivers code can measure, each under the force and sub-factor it informs. The
#: survival rate informs entry and exit together, and is none of Porter's sub-factors.
DRIVERS: dict[str, tuple[str, str | None, str]] = {
    "rivalry.sellers": ("rivalry", "Numerous or equally balanced competitors",
                        "Sellers within reach"),
    "rivalry.named": ("rivalry", "Numerous or equally balanced competitors",
                      "Direct and close rivals"),
    "rivalry.per_seller": ("rivalry", "Numerous or equally balanced competitors",
                           "Customers for each seller"),
    "rivalry.concentration": ("rivalry", "Numerous or equally balanced competitors",
                              "How sales are split among sellers"),
    "rivalry.price_spread": ("rivalry", "Lack of differentiation or switching costs",
                             "Spread of rivals' prices"),
    "entry.running_cost": ("entry", "Capital requirements", "The founder's fixed costs"),
    "entry.capital": ("entry", "Capital requirements", "What it costs to start"),
    "entry.survival": ("entry", None, "New businesses still open"),
    "buyer.count": ("buyer", "Buyer concentration or large volume purchases",
                    "Customers counted"),
    "buyer.prices_public": ("buyer", "Buyer has full information",
                            "Rivals that publish a price"),
    "supplier.cost_share": ("supplier", "Supplier's product is an important input",
                            "Cost of each sale as a share of its price"),
    "substitutes.named": ("substitutes", "Buyer propensity to substitute",
                          "Substitutes named"),
    "substitutes.price": ("substitutes", "Price-performance of substitutes",
                          "Substitutes' prices against the founder's"),
}

#: Why a driver is not measured, as the report says it.
WHY_NOT = {
    "no_count": "no count of sellers was made and no rival was found",
    "not_graded": "the rivals found were not graded",
    "no_shared_count": "the customers and the sellers were not counted over the same area",
    "no_sizing": "the market was not sized",
    "no_shares": "no seller's share of sales is known, so no concentration is worked out",
    "few_prices": "fewer than two rivals' prices were confirmed",
    "spread_currency": "the currency of the rivals' prices is not known",
    "no_pricing": "rivals' prices were not looked for",
    "none_looked_at": "no rival's prices were looked for",
    "not_stated": "the founder's answers do not give it",
    "start_costs_not_read": "the cost of starting is not read from the founder's answers yet",
    "no_survival_source": "no published survival rate is held for the business's country",
    "no_customer_count": "no count of customers was made",
    "no_substitute_price": "no substitute's price could be set beside the founder's",
    "not_asked": "the survey does not ask it",
    "no_source": "no published source for it is used in this report",
}

#: Porter's sub-factors code has nothing to measure with, and why.
_UNMEASURED: dict[str, dict[str, str]] = {
    "entry": {"Economies of scale": "no_source", "Product differentiation": "not_asked",
              "Switching costs": "not_asked", "Access to distribution channels": "not_asked",
              "Cost disadvantages independent of scale": "no_source",
              "Government policy": "not_asked", "Expected retaliation": "no_source"},
    "rivalry": {"Slow industry growth": "no_source", "High fixed or storage costs": "no_source",
                "Capacity augmented in large increments": "no_source",
                "Diverse competitors": "no_source", "High strategic stakes": "no_source",
                "High exit barriers": "no_source"},
    "buyer": {"Products standard or undifferentiated": "no_source",
              "Buyer faces few switching costs": "not_asked",
              "Buyer earns low profits": "no_source",
              "Threat of backward integration": "not_asked",
              "Product unimportant to buyer's quality": "not_asked"},
    "supplier": {"Supplier concentration": "not_asked",
                 "Availability of substitutes for the supplier's product": "not_asked",
                 "Industry is not an important customer of the supplier": "no_source",
                 "Supplier differentiation or switching costs": "not_asked",
                 "Threat of forward integration": "no_source"},
    "substitutes": {"Switching costs to substitutes": "not_asked"},
}

#: Why a rival's price is not set beside the founder's.
REFUSED = {
    "other_unit": "priced by another unit",
    "other_currency": "priced in another currency",
    "no_price": "no price confirmed",
    "only_add_ons": "only extras bought on top are priced",
    "not_a_rival": "not a rival",
}
#: Why no price is set beside the founder's at all.
PRICE_NOT_MEASURED = {
    "no_founder_price": "the founder's answers give no price",
    "no_currency": "the currency of the founder's price is not known",
    "no_rival_price": "no rival's price was confirmed",
    "no_shared_unit": "no rival is priced by the same unit as the founder",
}


# --------------------------------------------------------------------------- price
def _founder_currency(context: Mapping[str, Any], sign: str) -> str | None:
    """The code of the founder's price: the business's own currency when the sign can mean
    it, else the one currency the sign means; None when neither settles it."""
    from .. import money, quantity

    own = quantity.currency_of_the_business(context)
    meant = money.could_mean(sign) if sign else set()
    if own and (not sign or own in meant):
        return own
    return next(iter(meant)) if len(meant) == 1 else None


def _founder_price(context: Mapping[str, Any]) -> dict | None:
    """The founder's price as economics.py reads it (the checked, typed figure first). Monthly
    plans read from the words ("Starter £29 a month") stand in only where it finds none, and
    then the lowest plan is the price."""
    from .. import quantity
    from . import economics, revenue_plan

    if quantity.founder_numbers(context).paid_by_commission():
        # The founder's share of a sale is not a price customers compare with a rival's.
        return None
    priced = economics.price(dict(context))
    # The founder said on the review page that the price is not known yet: then no plan
    # read from the words stands in for it either.
    plans = [] if quantity.not_known(context, "price") else revenue_plan.monthly_tiers(dict(context))
    if priced:
        amount, unit, sign = priced
        plan = next((name for name, value, _ in plans if unit == "month" and abs(value - amount) < 0.005), None)
        return {"amount": amount, "unit": unit, "sign": sign, "plan": plan}
    if plans:
        name, amount, sign = min(plans, key=lambda plan: plan[1])
        return {"amount": amount, "unit": "month", "sign": sign, "plan": name}
    return None


def _fold(name: Any) -> str:
    return " ".join(str(name or "").split()).casefold()


def _closeness(context: Mapping[str, Any]) -> dict[str, str | None]:
    from . import rivals

    return {_fold(r["name"]): r["label"] for r in rivals.graded(context)}


def _bare_unit(unit: Any) -> str:
    from . import revenue_plan

    words = str(unit or "").strip().lower().split()
    if words[:1] in (["per"], ["a"], ["an"], ["each"]):
        words = words[1:]
    return revenue_plan.singular(" ".join(words)) if words else ""


def _number(value: Any) -> float | None:
    """A stored number, never a bool or a string."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return base.finite_number(value)


def _tiers(rival: Mapping[str, Any]) -> list[dict]:
    from . import pricing

    tiers = rival.get("tiers") if isinstance(rival.get("tiers"), list) else []
    return [t for t in tiers if isinstance(t, dict) and not pricing.is_add_on(t) and _number(t.get("price")) is not None]


def _rival_price(rival: Mapping[str, Any], founder: Mapping[str, Any]) -> tuple[dict | None, str]:
    """The rival's lowest plan or item price on the founder's footing, or why there is none.
    A plan billed yearly keeps its yearly price beside the twelfth that is compared."""
    tiers = _tiers(rival)
    if rival.get("verified") is not True:
        return None, "no_price"
    if not tiers:
        from . import pricing

        listed = rival.get("tiers") if isinstance(rival.get("tiers"), list) else []
        extras = [t for t in listed if pricing.is_add_on(t) and _number((t or {}).get("price")) is not None]
        return None, "only_add_ons" if extras else "no_price"
    if founder["unit"] == "month":
        fits = [t for t in tiers if _number(t.get("monthly_price")) is not None
                and t.get("billing_model") in ("monthly", "annual")]
        fits = [t for t in fits if t.get("billing_model") == "monthly"] or fits
        price_of = lambda t: float(t["monthly_price"])          # noqa: E731
    else:
        unit = _bare_unit(founder["unit"])
        fits = [t for t in tiers if t.get("billing_model") == "per_unit" and unit
                and _bare_unit(t.get("unit")) == unit]
        price_of = lambda t: float(t["price"])                  # noqa: E731
    if not fits:
        return None, "other_unit"
    same = [t for t in fits if str(t.get("currency") or "").upper() == founder["currency"]]
    if not same:
        return None, "other_currency"
    low = min(same, key=price_of)
    yearly = float(low["price"]) if low.get("billing_model") == "annual" else None
    return {"tier": low.get("name"), "price": price_of(low), "yearly": yearly}, ""


def _rival_units(rival: Mapping[str, Any]) -> list[str]:
    """How a rival's prices are charged, as its page says: for a refusal to show both sides."""
    units = []
    for tier in _tiers(rival):
        said = tier.get("unit") if tier.get("billing_model") == "per_unit" else \
            {"monthly": "month", "annual": "year"}.get(tier.get("billing_model"))
        if said and _bare_unit(said) not in units:
            units.append(_bare_unit(said))
    return units


def price_position(context: Mapping[str, Any]) -> dict:
    """Where the founder's price sits against each rival whose price was confirmed, on one
    footing: a month, or one of the same unit, in the same currency. A rival priced any
    other way is refused with the reason, never converted; a plan billed yearly is compared
    a month and keeps its yearly price. The gap is the founder's price less the rival's, so
    a negative gap is a founder who charges less. `below`, `above` and `same` count the
    rivals only; a substitute is set beside the price but not counted among them."""
    from . import rivals

    out: dict[str, Any] = {"founder": None, "basis": None, "rivals": [], "below": 0,
                           "above": 0, "same": 0, "refused": [], "not_measured": None}
    founder = _founder_price(context)
    if founder is None:
        return {**out, "not_measured": "no_founder_price"}
    currency = _founder_currency(context, founder["sign"])
    founder = {**founder, "currency": currency}
    out["founder"] = founder
    if currency is None:
        return {**out, "not_measured": "no_currency"}
    data = (base.upstream(context, "pricing") or {}).get("data") or {}
    listed = data.get("competitors") if isinstance(data.get("competitors"), list) else []
    close = _closeness(context)
    for rival in (c for c in listed if isinstance(c, dict) and str(c.get("competitor") or "").strip()):
        name = str(rival["competitor"]).strip()
        closeness = close.get(_fold(name))
        if closeness in (rivals.NOT_A_RIVAL, rivals.STATUS_QUO):
            out["refused"].append({"name": name, "why": "not_a_rival"})
            continue
        found, why = _rival_price(rival, founder)
        if found is None:
            out["refused"].append({"name": name, "why": why, "founder_unit": _bare_unit(founder["unit"]),
                                   "rival_units": _rival_units(rival)})
            continue
        gap = round(founder["amount"] - found["price"], 2)
        out["rivals"].append({"name": name, "closeness": closeness, **found, "gap": gap})
        if closeness != rivals.SUBSTITUTE:
            out["below" if gap < 0 else "above" if gap > 0 else "same"] += 1
    if out["rivals"]:
        out["basis"] = "monthly" if founder["unit"] == "month" else "per_unit"
    elif any(r["why"] in ("other_unit", "other_currency") for r in out["refused"]):
        out["not_measured"] = "no_shared_unit"
    else:
        out["not_measured"] = "no_rival_price"
    return out


# --------------------------------------------------------------------------- drivers
def _row(driver: str, *, values: Mapping[str, Any] | None = None, basis: str | None = None,
         source: Mapping[str, Any] | None = None, why_not: str | None = None) -> dict:
    force, factor, label = DRIVERS[driver]
    return {"id": driver, "force": force, "factor": factor, "label": label,
            "state": NOT_MEASURED if why_not else MEASURED,
            "values": dict(values or {}), "basis": None if why_not else basis,
            "source": dict(source) if source else None, "why_not": why_not}


def _share_block(context: Mapping[str, Any]) -> dict | None:
    data = (base.upstream(context, "sizing") or {}).get("data") or {}
    block = data.get("share")
    return block if isinstance(block, dict) else None


def _sellers(context: Mapping[str, Any], block: Mapping[str, Any] | None) -> dict | None:
    """The sellers as share.py counted them: stored with the sizing, else counted now. Only
    a whole count with a basis share.py gives is taken."""
    from . import share

    found = (block or {}).get("sellers") if block else share.sellers(context)
    if not isinstance(found, dict) or found.get("basis") not in (share.COUNTED, share.FOUND):
        return None
    count = found.get("count")
    return found if isinstance(count, int) and not isinstance(count, bool) and count >= 0 else None


def _rivalry(context: Mapping[str, Any], block: Mapping[str, Any] | None,
             pricing: Mapping[str, Any] | None) -> list[dict]:
    from . import rivals

    found = _sellers(context, block)
    rows = [_row("rivalry.sellers", why_not="no_count") if found is None else
            _row("rivalry.sellers", basis=found["basis"],
                 values={"count": found["count"], "at_least": bool(found.get("at_least")),
                         "on_map": _whole(found.get("on_map")), "elsewhere": _whole(found.get("elsewhere")),
                         "where": found.get("where") if isinstance(found.get("where"), str) else None})]
    if rivals.is_graded(context):
        named = rivals.groups(context)
        direct = named["direct"]
        rows.append(_row("rivalry.named", basis="found",
                         values={"direct": direct, "close": [n for n in named["rivalry"] if n not in direct],
                                 "ungraded": named["ungraded"]}))
    else:
        rows.append(_row("rivalry.named", why_not="not_graded"))
    rows.append(_per_seller(block))
    rows.append(_row("rivalry.concentration", why_not="no_shares"))
    rows.append(_price_spread(pricing))
    return rows


def _whole(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _per_seller(block: Mapping[str, Any] | None) -> dict:
    """Customers for each seller, as share.py worked it out: an upper figure when the
    sellers are a floor."""
    if block is None:
        return _row("rivalry.per_seller", why_not="no_sizing")
    per = _number(block.get("per_seller"))
    if per is None:
        return _row("rivalry.per_seller", why_not="no_shared_count")
    customers = block.get("customers") if isinstance(block.get("customers"), dict) else {}
    even = block.get("even") if isinstance(block.get("even"), dict) else {}
    sellers = block.get("sellers") if isinstance(block.get("sellers"), dict) else {}
    return _row("rivalry.per_seller", basis="worked_out",
                values={"per_seller": per, "unit": str(customers.get("unit") or "customers"),
                        "one_in": _whole(even.get("one_in")),
                        "at_most": bool(even.get("at_most") or sellers.get("at_least"))})


def _priced(pricing: Mapping[str, Any], counted: set[str] | None = None) -> list[str]:
    """The rivals looked at whose price was confirmed; with `counted`, only those named."""
    listed = pricing.get("competitors") if isinstance(pricing.get("competitors"), list) else []
    return [str(c.get("competitor") or "") for c in listed
            if isinstance(c, dict) and c.get("verified") is True and _tiers(c)
            and (counted is None or _fold(c.get("competitor")) in counted)]


def _price_spread(pricing: Mapping[str, Any] | None) -> dict:
    """The low and high of the rivals' prices, as the pricing section worked them out. Only
    where it had prices from two sellers or more: it gives a median only then, and a range
    from one seller is that seller's own plans."""
    if pricing is None:
        return _row("rivalry.price_spread", why_not="no_pricing")
    span = pricing.get("category_range_monthly")
    low, high = (_number(span[0]), _number(span[1])) if isinstance(span, list) and len(span) == 2 else (None, None)
    median = _number(pricing.get("category_median_monthly"))
    if low is not None and high is not None and median is not None and low < high:
        if not _currency(pricing.get("currency")):
            return _row("rivalry.price_spread", why_not="spread_currency")
        return _row("rivalry.price_spread", basis="found",
                    values={"low": low, "high": high, "unit": "month", "median": median,
                            "currency": pricing.get("currency")})
    per_unit = pricing.get("category_median_per_unit")
    span = per_unit.get("range") if isinstance(per_unit, dict) else None
    low, high = (_number(span[0]), _number(span[1])) if isinstance(span, list) and len(span) == 2 else (None, None)
    median = _number(per_unit.get("median")) if isinstance(per_unit, dict) else None
    if low is not None and high is not None and median is not None and low < high:
        if not _currency(per_unit.get("currency")):
            return _row("rivalry.price_spread", why_not="spread_currency")
        return _row("rivalry.price_spread", basis="found",
                    values={"low": low, "high": high, "unit": _bare_unit(per_unit.get("unit")),
                            "median": median, "currency": per_unit.get("currency")})
    return _row("rivalry.price_spread", why_not="few_prices")


def _currency(value: Any) -> str | None:
    from .. import money

    return money.code(value)


def _figures(context: Mapping[str, Any]) -> dict[str, dict]:
    from . import economics

    return {row["key"]: row for row in economics.figures(dict(context)).get("figures") or []}


def _entry(context: Mapping[str, Any], figures: Mapping[str, dict]) -> list[dict]:
    from .. import reach, survival
    from . import economics

    fixed = figures.get("fixed_costs_month")
    rows = [_row("entry.running_cost", why_not="not_stated") if fixed is None else
            _row("entry.running_cost", basis="founder" if fixed.get("basis") == "founder" else "worked_out",
                 values={"value": fixed["value"], "unit": fixed["unit"],
                         "before_pay": str(fixed.get("label") or "").endswith(economics.UNPAID)}),
            _row("entry.capital", why_not="start_costs_not_read")]
    rate = survival.beside_forecast(reach.of(context).country)
    rows.append(_row("entry.survival", why_not="no_survival_source") if rate is None else
                _row("entry.survival", basis="sourced", source=rate.get("source"),
                     values={"label": rate["label"], "value": rate["value"]}))
    return rows


def _buyer(context: Mapping[str, Any], block: Mapping[str, Any] | None,
           pricing: Mapping[str, Any] | None) -> list[dict]:
    customers = (block or {}).get("customers")
    value = _number(customers.get("value")) if isinstance(customers, dict) else None
    if value is None:
        rows = [_row("buyer.count", why_not="no_sizing" if block is None else "no_customer_count")]
    else:
        basis = "counted" if customers.get("over") else "sourced" if customers.get("citations") else "found"
        rows = [_row("buyer.count", basis=basis,
                     values={"value": value, "unit": str(customers.get("unit") or "customers"),
                             "where": str(customers.get("geography") or "")})]
    rows.append(_prices_public(context, pricing))
    return rows


def _prices_public(context: Mapping[str, Any], pricing: Mapping[str, Any] | None) -> dict:
    """How many of the rivals whose prices were looked for publish one. A seller graded as
    no rival, or as what customers do now, is not counted either way."""
    from . import rivals

    if pricing is None:
        return _row("buyer.prices_public", why_not="no_pricing")
    # Only rivals: a substitute (a canned drink beside a coffee cart) is not one.
    close = _closeness(context)
    listed = pricing.get("competitors") if isinstance(pricing.get("competitors"), list) else []
    looked = {_fold(c.get("competitor")) for c in listed if isinstance(c, dict) and str(c.get("competitor") or "").strip()
              and close.get(_fold(c.get("competitor"))) not in (rivals.NOT_A_RIVAL, rivals.STATUS_QUO,
                                                                rivals.SUBSTITUTE)}
    if not looked:
        return _row("buyer.prices_public", why_not="none_looked_at")
    return _row("buyer.prices_public", basis="found",
                values={"published": len(_priced(pricing, looked)), "looked_at": len(looked)})


def _supplier(figures: Mapping[str, dict]) -> list[dict]:
    cost, price = figures.get("unit_cost"), figures.get("price")
    if not cost or not price or cost.get("unit") != price.get("unit") or not price.get("value"):
        return [_row("supplier.cost_share", why_not="not_stated")]
    return [_row("supplier.cost_share", basis="worked_out",
                 values={"cost": cost["value"], "price": price["value"], "unit": price["unit"],
                         "share": cost["value"] / price["value"]})]


def _substitutes(context: Mapping[str, Any], position: Mapping[str, Any]) -> list[dict]:
    from . import rivals

    if not rivals.is_graded(context):
        rows = [_row("substitutes.named", why_not="not_graded")]
    else:
        graded = rivals.graded(context)
        rows = [_row("substitutes.named", basis="found",
                     values={"substitutes": [r["name"] for r in graded if r["label"] == rivals.SUBSTITUTE],
                             "status_quo": [r["name"] for r in graded if r["label"] == rivals.STATUS_QUO]})]
    priced = [r for r in position.get("rivals") or [] if r.get("closeness") == rivals.SUBSTITUTE]
    rows.append(_row("substitutes.price", basis="found",
                     values={"rivals": priced, "unit": position["founder"]["unit"],
                             "currency": position["founder"]["currency"]})
                if priced else _row("substitutes.price", why_not="no_substitute_price"))
    return rows


def drivers(context: Mapping[str, Any], position: Mapping[str, Any] | None = None) -> list[dict]:
    """Every driver code can measure for this run, measured or said not to be, in the order
    of FORCE_LABELS."""
    block = _share_block(context)
    pricing_section = base.upstream(context, "pricing")
    pricing = pricing_section.get("data") if isinstance((pricing_section or {}).get("data"), dict) else None
    figures = _figures(context)
    position = position if position is not None else price_position(context)
    rows = (_entry(context, figures) + _rivalry(context, block, pricing) + _buyer(context, block, pricing)
            + _supplier(figures) + _substitutes(context, position))
    order = list(FORCE_LABELS)
    return sorted(rows, key=lambda r: order.index(r["force"]))


def unmeasured(force: str) -> list[tuple[str, str]]:
    """Porter's sub-factors of a force with nothing to measure them by, and why."""
    return list(_UNMEASURED.get(force, {}).items())


# --------------------------------------------------------------------------- words
def _show(amount: float, sign: str) -> str:
    """Money as a price is written: to the penny, and a whole amount without pennies ("£4",
    "£1.50", "£149.99", "£1,200"). money.show drops a trailing nought and rounds from a
    hundred, which reads "£1.5" for a price and "£150" beside a gap of a penny."""
    from .. import money

    number = f"{amount:,.0f}" if float(amount).is_integer() else f"{amount:,.2f}"
    return f"{money.before(sign) or sign}{number}"


def _money(amount: float, currency: Any) -> str:
    from .. import money

    return _show(amount, money.sign(currency) or str(currency or ""))


def _names(names: Sequence[str]) -> str:
    names = [str(n) for n in names if str(n).strip()]
    if len(names) <= 2:
        return " and ".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def _count(n: int, one: str, many: str) -> str:
    return f"{n:,} {one if n == 1 else many}"


def _per(unit: str) -> str:
    """A price's unit after it: "a month", "a year", else "per coffee" (no article to get
    wrong before "hour" or "item")."""
    bare = _bare_unit(unit)
    return f"a {bare}" if bare in ("month", "year", "week", "day") else f"per {bare}" if bare else ""


def _first_up(text: str) -> str:
    return text[:1].upper() + text[1:]


def _amount(value: float, unit: str) -> str:
    """A figure in its unit as the founder's figures carry it: "£ per month" with 900 is
    "£900 per month"."""
    from .. import money

    sign, rest = money.split(unit)
    return f"{_show(value, sign)} {rest}".strip() if sign else f"{_show(value, '')} {unit}".strip()


def said(row: Mapping[str, Any]) -> str:
    """One driver in words: what was measured, or why it was not."""
    if row["state"] != MEASURED:
        return f"{NOT_MEASURED_WORD}: {WHY_NOT.get(row['why_not'], 'no figure is held')}."
    return _SAYERS[row["id"]](row["values"], row)


def _sellers_said(v: Mapping[str, Any], row: Mapping[str, Any]) -> str:
    """The sellers as share.py counts them: those of the same trade the map counted within
    reach, and the direct and close rivals found elsewhere; or, with no map count, the
    direct and close rivals found, who may not be all there are."""
    where = f" in {v['where']}" if v.get("where") else ""
    if row["basis"] == "found":
        if not v["count"]:
            return ("No direct or close rival was found by search. That none was found does "
                    "not show there is none.")
        return (f"{_count(v['count'], 'direct or close rival', 'direct or close rivals')} found by "
                "search; there may be others.")
    on_map = v.get("on_map") if v.get("on_map") is not None else v["count"]
    elsewhere = v.get("elsewhere") or 0
    if not v["count"]:
        return (f"No other seller of the same trade was counted on the map{where}. That none was "
                "counted does not show there is none.")
    said = f"{_count(on_map, 'other seller', 'other sellers')} of the same trade counted on the map{where}"
    if elsewhere:
        more = f"{elsewhere:,} more direct or close {'rival' if elsewhere == 1 else 'rivals'}"
        said += (f", and {more} found by search that {'reaches' if elsewhere == 1 else 'reach'} the "
                 f"same buyers another way: {v['count']:,} in all")
    return _first_up(said + (", at least" if v["at_least"] else "") + ".")


def _named_said(v: Mapping[str, Any], _row: Mapping[str, Any]) -> str:
    parts = []
    if v["direct"]:
        parts.append(f"direct: {_names(v['direct'])}")
    if v["close"]:
        parts.append(f"close: {_names(v['close'])}")
    if v["ungraded"]:
        parts.append(f"not graded: {_names(v['ungraded'])}")
    return _first_up("; ".join(parts) + ".") if parts else "No direct or close rival was found."


def _per_seller_said(v: Mapping[str, Any], _row: Mapping[str, Any]) -> str:
    per = v["per_seller"]
    figure = "fewer than one" if per < 0.5 else f"{per:,.0f}"
    lead = "At most" if v["at_most"] else "About"
    split = (f" An even split is 1 in {v['one_in']:,}" + (", at most" if v["at_most"] else "") + "."
             if v.get("one_in") else "")
    return f"{lead} {figure} {v['unit']} for each seller, this business included.{split} A yardstick, not a forecast."


def _spread_said(v: Mapping[str, Any], _row: Mapping[str, Any]) -> str:
    cur = v.get("currency")
    return (f"From {_money(v['low'], cur)} to {_money(v['high'], cur)} {_per(v['unit'])}, "
            f"median {_money(v['median'], cur)}, across the sellers whose prices were confirmed.")


def _running_said(v: Mapping[str, Any], row: Mapping[str, Any]) -> str:
    whose = "as the founder states them" if row["basis"] == "founder" else "the sum of the founder's items"
    unpaid = ", before any pay for the founder" if v.get("before_pay") else ""
    return (f"{_amount(v['value'], v['unit'])}{unpaid}, {whose}. This business's own costs, "
            "not what the trade needs to enter.")


def _survival_said(v: Mapping[str, Any], row: Mapping[str, Any]) -> str:
    source = row.get("source") or {}
    by = f" ({source.get('name')}, {source.get('year')})" if source.get("name") else ""
    return f"{v['label']}: {v['value']}{by}. Every trade together, not this one."


def _count_said(v: Mapping[str, Any], row: Mapping[str, Any]) -> str:
    where = f" in {v['where']}" if v["where"] else ""
    how = {"counted": "counted", "sourced": "as published"}.get(row["basis"], "as the research found")
    return f"{v['value']:,.0f} {v['unit']}{where}, {how}."


def _public_said(v: Mapping[str, Any], _row: Mapping[str, Any]) -> str:
    n, of = v["published"], v["looked_at"]
    return (f"{n} of the {of} rivals whose prices were looked for publish one." if of > 1 else
            "The one rival whose prices were looked for publishes one." if n else
            "The one rival whose prices were looked for publishes none.")


def _cost_share_said(v: Mapping[str, Any], _row: Mapping[str, Any]) -> str:
    return (f"The cost of each sale is {v['share']:.0%} of its price "
            f"({_amount(v['cost'], v['unit'])} of {_amount(v['price'], v['unit'])}).")


def _substitutes_said(v: Mapping[str, Any], _row: Mapping[str, Any]) -> str:
    parts = []
    if v["substitutes"]:
        parts.append(f"substitutes: {_names(v['substitutes'])}")
    if v["status_quo"]:
        parts.append(f"what customers do now: {_names(v['status_quo'])}")
    return _first_up("; ".join(parts) + ".") if parts else \
        "No substitute was found among the sellers looked at."


def gap_parts(rival: Mapping[str, Any], unit: str, currency: Any) -> tuple[str, str]:
    """One rival's price, and the founder's against it, as two pieces of words: a plan billed
    yearly says its yearly price."""
    price = f"{_money(rival['price'], currency)} {_per(unit)}"
    if rival.get("yearly") is not None:
        price += f" (billed {_money(rival['yearly'], currency)} a year)"
    if rival["gap"] == 0:
        return price, "The same price."
    word = "less" if rival["gap"] < 0 else "more"
    return price, f"The founder charges {_money(abs(rival['gap']), currency)} {word}."


def gap_said(rival: Mapping[str, Any], unit: str, currency: Any) -> str:
    price, against = gap_parts(rival, unit, currency)
    return f"{rival['name']} at {price}: {against[0].lower()}{against[1:]}"


def price_parts(position: Mapping[str, Any]) -> dict[str, str | None]:
    """The price block in words, piece by piece: the founder's price, how many rivals charge
    more and less, and what could not be compared; or why nothing is measured. A substitute
    is set beside the price but never counted among the rivals."""
    founder = position.get("founder")
    refused = position.get("refused") or []
    parts: dict[str, str | None] = {"founder": None, "counts": None, "refused": None,
                                    "not_measured": None}
    if refused:
        parts["refused"] = "Not compared: " + "; ".join(_refused_said(r) for r in refused) + "."
    if position.get("not_measured"):
        parts["not_measured"] = (f"Price against rivals: not measured, as "
                                 f"{PRICE_NOT_MEASURED[position['not_measured']]}.")
        return parts
    plan = f" ({founder['plan']} plan)" if founder.get("plan") else ""
    parts["founder"] = f"The founder's price is {_money(founder['amount'], founder['currency'])} " \
                       f"{_per(founder['unit'])}{plan}."
    dearer, cheaper, same = position["below"], position["above"], position["same"]
    counted = dearer + cheaper + same
    if not counted:
        parts["counts"] = "No rival is priced on the same footing as the founder; only substitutes are."
        return parts
    if counted == 1:
        how = "more than" if dearer else "less than" if cheaper else "the same as"
        parts["counts"] = f"The one rival priced on the same footing charges {how} the founder."
        return parts
    said = [f"{dearer} {'charges' if dearer == 1 else 'charge'} more than the founder" if dearer else "",
            f"{cheaper} {'charges' if cheaper == 1 else 'charge'} less" if cheaper else "",
            f"{same} {'charges' if same == 1 else 'charge'} the same" if same else ""]
    said = [x for x in said if x]
    each = said[0] if len(said) == 1 else ", ".join(said[:-1]) + " and " + said[-1]
    if not dearer and said:
        each = each.replace(" less", " less than the founder", 1) if cheaper else each + " as the founder"
    parts["counts"] = f"Of the {counted} {'rival' if counted == 1 else 'rivals'} priced on the same footing, {each}."
    return parts


def _refused_said(row: Mapping[str, Any]) -> str:
    why = REFUSED.get(row["why"], "not compared")
    if row["why"] == "other_unit" and row.get("rival_units"):
        why += f" ({', '.join(row['rival_units'])}, against the founder's {row['founder_unit']})"
    return f"{row['name']}, {why}"


def _substitute_price_said(v: Mapping[str, Any], _row: Mapping[str, Any]) -> str:
    return " ".join(gap_said(r, v["unit"], v["currency"]) for r in v["rivals"])


_SAYERS = {
    "rivalry.sellers": _sellers_said, "rivalry.named": _named_said,
    "rivalry.per_seller": _per_seller_said, "rivalry.price_spread": _spread_said,
    "entry.running_cost": _running_said, "entry.survival": _survival_said,
    "buyer.count": _count_said, "buyer.prices_public": _public_said,
    "supplier.cost_share": _cost_share_said, "substitutes.named": _substitutes_said,
    "substitutes.price": _substitute_price_said,
}


def basis_word(row: Mapping[str, Any]) -> str:
    return BASES.get(row.get("basis") or "", NOT_MEASURED_WORD) if row["state"] == MEASURED \
        else NOT_MEASURED_WORD
