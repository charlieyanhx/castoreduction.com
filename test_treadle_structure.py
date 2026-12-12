"""What the strategy sections may print about a market's structure (2026-12-11, step 9).

A model rated Porter's sub-factors and forces High, Medium or Low and picked a generic
strategy with nothing measured behind either. analysis/structure.py works out the drivers
a run holds, from the founder's figures, the rival grades, the counts and the prices
found, and says of every other driver that it is not measured, and why. Every business,
place and figure below is made up.
"""
from __future__ import annotations

import re

import pytest

from packs.market_research_next.analysis import structure

SHOP = [{"moves": "customer", "where": "point", "names": ["Marlow Cross"], "source": "ticked"}]
COFFEE = {"pricing": "£4 per coffee",
          "unit_economics": "Each coffee costs £1.20 in beans and milk.",
          "fixed_costs": "Pitch fee £300 a month, insurance £60 a month"}


def _gbp(kind, amount, said, **more):
    return {"kind": kind, "amount": amount, "currency": "GBP", "said": said, **more}


#: What the survey's reader types for each answer below that states a figure, quoting the
#: founder's words verbatim. The figures are read only from these records (one reader per
#: figure, 2026-12-11): words alone give none.
READ = {
    "£4 per coffee": [_gbp("price", 4, "£4 per coffee", per="coffee")],
    "$4 per coffee": [{"kind": "price", "amount": 4, "currency": "USD", "said": "$4 per coffee", "per": "coffee"}],
    "Each coffee costs £1.20 in beans and milk.": [_gbp("unit_cost", 1.2, "Each coffee costs £1.20", per="coffee")],
    "Pitch fee £300 a month, insurance £60 a month": [
        _gbp("fixed_cost", 300, "Pitch fee £300 a month", period="month", label="pitch fee"),
        _gbp("fixed_cost", 60, "insurance £60 a month", period="month", label="insurance")],
    "Starter £29 a month, Team £79 a month": [
        _gbp("price", 29, "Starter £29 a month", period="month", label="Starter"),
        _gbp("price", 79, "Team £79 a month", period="month", label="Team")],
    "£29 a month": [_gbp("price", 29, "£29 a month", period="month")],
}


def _read(facts):
    """The reader's records for the survey's answers, each naming the answer it came from."""
    return [{**record, "field": name} for name, text in facts.items() for record in READ.get(text, [])]


def judged(name, need="same", offer="same", buyers="same", channel="in_person"):
    return {"name": name, "url": f"https://{name.split()[0].lower()}.example", "channel": channel,
            "need": need, "offer": offer, "buyers": buyers, "why": "It sells coffee to passers-by.",
            "quote": "coffee to take away", "quote_in": "page",
            "quote_url": f"https://{name.split()[0].lower()}.example"}


def tier(price, *, billing="per_unit", unit="per coffee", currency="GBP", name="Flat white",
         kind="plan"):
    monthly = price if billing == "monthly" else price / 12 if billing == "annual" else None
    return {"name": name, "price": price, "currency": currency, "billing_model": billing,
            "unit": unit, "features": [], "monthly_price": monthly, "kind": kind}


def priced(name, *tiers, verified=True):
    return {"competitor": name, "verified": verified, "tiers": list(tiers)}


def context(facts=COFFEE, listed=(), competitors=None, share=None, ways=SHOP, country="GB",
            currency="GBP", pricing=None):
    reach = {"ways": ways, "currency": currency, "country": country} if ways else None
    typed = _read(facts)
    intake = {"facts": dict(facts), **({"reach": reach} if reach else {}), **({"quantities": typed} if typed else {})}
    ctx = {"prep": {"venture": {"customer_inputs": {"intake": intake}}},
           "competitive_landscape": {"metrics": {"competitors": list(listed)}}}
    if competitors is not None or pricing is not None:
        ctx["pricing"] = {"status": "completed",
                          "data": {"competitors": list(competitors or []), **(pricing or {})}}
    if share is not None:
        ctx["sizing"] = {"status": "completed", "data": {"share": share}}
    return ctx


def row(rows, driver):
    (found,) = [r for r in rows if r["id"] == driver]
    return found


# --------------------------------------------------------------------------- price
def test_the_founders_price_is_set_beside_each_rival_on_the_same_unit():
    ctx = context(listed=[judged("Brindle Beans"), judged("Copper Kettle")],
                  competitors=[priced("Brindle Beans", tier(3.6), tier(4.2, name="Mocha")),
                               priced("Copper Kettle", tier(4.5))])
    position = structure.price_position(ctx)
    assert position["basis"] == "per_unit" and position["not_measured"] is None
    assert position["founder"] == {"amount": 4.0, "unit": "coffee", "sign": "£", "plan": None,
                                   "currency": "GBP"}
    by_name = {r["name"]: r for r in position["rivals"]}
    # The rival's lowest price on the founder's unit, and the gap is founder less rival.
    assert by_name["Brindle Beans"]["price"] == 3.6 and by_name["Brindle Beans"]["gap"] == 0.4
    assert by_name["Copper Kettle"]["gap"] == -0.5
    assert by_name["Brindle Beans"]["closeness"] == "direct"
    assert (position["below"], position["above"], position["same"]) == (1, 1, 0)


def test_the_same_price_is_the_same_only_to_the_penny():
    ctx = context(competitors=[priced("Brindle Beans", tier(4.0)), priced("Copper Kettle", tier(4.01))])
    position = structure.price_position(ctx)
    assert (position["below"], position["above"], position["same"]) == (1, 0, 1)


def test_a_rival_priced_by_another_unit_is_refused_with_both_units():
    ctx = context(competitors=[priced("Brindle Beans", tier(12.0, unit="per bag", name="Beans 1kg"))])
    position = structure.price_position(ctx)
    assert position["rivals"] == [] and position["not_measured"] == "no_shared_unit"
    (refused,) = position["refused"]
    assert refused["why"] == "other_unit"
    assert refused["founder_unit"] == "coffee" and refused["rival_units"] == ["bag"]


def test_a_rival_priced_in_another_currency_is_refused_never_converted():
    ctx = context(competitors=[priced("Brindle Beans", tier(4.5, currency="EUR"))])
    position = structure.price_position(ctx)
    assert position["rivals"] == []
    assert position["refused"][0]["why"] == "other_currency"


def test_an_add_on_and_an_unconfirmed_price_are_never_compared():
    ctx = context(competitors=[priced("Brindle Beans", tier(0.5, name="Extra shot", kind="add_on"), tier(3.8)),
                               priced("Copper Kettle", tier(2.0), verified=False)])
    position = structure.price_position(ctx)
    assert [(r["name"], r["price"]) for r in position["rivals"]] == [("Brindle Beans", 3.8)]
    assert position["refused"][0] == {"name": "Copper Kettle", "why": "no_price", "founder_unit": "coffee",
                                      "rival_units": ["coffee"]}


def test_a_seller_that_is_not_a_rival_is_not_compared():
    ctx = context(listed=[judged("Grove Bakery", buyers="different")],
                  competitors=[priced("Grove Bakery", tier(2.5))])
    position = structure.price_position(ctx)
    assert position["rivals"] == []
    assert position["refused"] == [{"name": "Grove Bakery", "why": "not_a_rival"}]


def test_monthly_plans_are_set_beside_monthly_plans():
    facts = {"business_model": "Starter £29 a month, Team £79 a month"}
    ctx = context(facts=facts, competitors=[
        priced("Ledgerly", tier(35.0, billing="monthly", unit=None, name="Solo"),
               tier(300.0, billing="annual", unit=None, name="Solo yearly"))])
    position = structure.price_position(ctx)
    assert position["founder"]["plan"] == "Starter" and position["basis"] == "monthly"
    (rival,) = position["rivals"]
    assert rival["tier"] == "Solo" and rival["gap"] == -6.0


def test_no_founder_price_is_said():
    position = structure.price_position(context(facts={}, competitors=[priced("Brindle Beans", tier(3.6))]))
    assert position["not_measured"] == "no_founder_price" and position["rivals"] == []


def test_no_rival_price_is_said():
    assert structure.price_position(context())["not_measured"] == "no_rival_price"


def test_a_sign_no_currency_settles_is_not_guessed():
    ctx = context(facts={"pricing": "$4 per coffee"}, ways=None,
                  competitors=[priced("Brindle Beans", tier(3.6, currency="USD"))])
    position = structure.price_position(ctx)
    assert position["not_measured"] == "no_currency" and position["rivals"] == []


# --------------------------------------------------------------------------- drivers
SHARE = {"customers": {"value": 4200.0, "unit": "households", "geography": "Marlow Cross",
                       "within_reach": True, "over": "reach", "citations": []},
         "sellers": {"count": 5, "on_map": 4, "elsewhere": 1, "basis": "counted", "at_least": True,
                     "where": "Marlow Cross"},
         "per_seller": 700.0, "even": {"one_in": 6, "share": 1 / 6, "at_most": True}}


def test_every_driver_is_measured_from_what_the_run_holds():
    ctx = context(listed=[judged("Brindle Beans"), judged("Copper Kettle", buyers="some"),
                          judged("Home brewing", offer="none"), judged("Tin Can Drinks", offer="different")],
                  competitors=[priced("Brindle Beans", tier(3.6)), priced("Copper Kettle", tier(4.5)),
                               priced("Tin Can Drinks", tier(1.5)), priced("Kettle and Co")],
                  share=SHARE,
                  pricing={"category_range_monthly": None, "currency": "GBP",
                           "category_median_per_unit": {"unit": "per coffee", "median": 3.6,
                                                        "range": [1.5, 4.5], "currency": "GBP"}})
    rows = structure.drivers(ctx)
    assert [r["force"] for r in rows] == sorted((r["force"] for r in rows),
                                                key=list(structure.FORCE_LABELS).index)
    sellers = row(rows, "rivalry.sellers")
    assert sellers["basis"] == "counted" and sellers["values"]["count"] == 5 and sellers["values"]["at_least"]
    named = row(rows, "rivalry.named")["values"]
    assert named["direct"] == ["Brindle Beans"] and named["close"] == ["Copper Kettle"]
    per = row(rows, "rivalry.per_seller")["values"]
    assert per["per_seller"] == 700.0 and per["one_in"] == 6 and per["at_most"]
    spread = row(rows, "rivalry.price_spread")["values"]
    assert (spread["low"], spread["high"], spread["unit"], spread["median"]) == (1.5, 4.5, "coffee", 3.6)
    running = row(rows, "entry.running_cost")
    assert running["values"]["value"] == 360.0 and running["basis"] == "worked_out"
    survival = row(rows, "entry.survival")
    assert survival["basis"] == "sourced" and survival["source"]["url"]
    count = row(rows, "buyer.count")
    assert count["values"]["value"] == 4200.0 and count["basis"] == "counted"
    public = row(rows, "buyer.prices_public")["values"]
    assert public == {"published": 2, "looked_at": 3}          # the substitute is not a rival
    cost = row(rows, "supplier.cost_share")["values"]
    assert cost["share"] == pytest.approx(0.3)
    subs = row(rows, "substitutes.named")["values"]
    assert subs == {"substitutes": ["Tin Can Drinks"], "status_quo": ["Home brewing"]}
    sub_price = row(rows, "substitutes.price")["values"]["rivals"]
    assert [(r["name"], r["gap"]) for r in sub_price] == [("Tin Can Drinks", 2.5)]


def test_the_monthly_spread_needs_two_priced_rivals():
    one = context(competitors=[priced("Ledgerly", tier(35.0, billing="monthly", unit=None))],
                  pricing={"category_range_monthly": [35.0, 35.0], "currency": "GBP"})
    assert row(structure.drivers(one), "rivalry.price_spread")["why_not"] == "few_prices"
    two = context(competitors=[priced("Ledgerly", tier(35.0, billing="monthly", unit=None)),
                               priced("Tallybook", tier(20.0, billing="monthly", unit=None))],
                  pricing={"category_range_monthly": [20.0, 35.0], "category_median_monthly": 27.5,
                           "currency": "GBP"})
    spread = row(structure.drivers(two), "rivalry.price_spread")["values"]
    assert (spread["low"], spread["high"], spread["median"], spread["unit"]) == (20.0, 35.0, 27.5, "month")


@pytest.mark.parametrize("driver,why", [
    ("rivalry.sellers", "no_count"),
    ("rivalry.named", "not_graded"),
    ("rivalry.per_seller", "no_sizing"),
    ("rivalry.concentration", "no_shares"),
    ("rivalry.price_spread", "no_pricing"),
    ("entry.running_cost", "not_stated"),
    ("entry.capital", "start_costs_not_read"),
    ("entry.survival", "no_survival_source"),
    ("buyer.count", "no_sizing"),
    ("buyer.prices_public", "no_pricing"),
    ("supplier.cost_share", "not_stated"),
    ("substitutes.named", "not_graded"),
    ("substitutes.price", "no_substitute_price"),
])
def test_each_driver_says_why_it_is_not_measured(driver, why):
    rows = structure.drivers(context(facts={}, country="FR", currency="EUR"))
    found = row(rows, driver)
    assert found["state"] == structure.NOT_MEASURED and found["why_not"] == why
    assert found["basis"] is None and found["values"] == {}
    assert structure.said(found) == f"Not measured: {structure.WHY_NOT[why]}."


def test_a_share_block_without_a_shared_area_gives_no_figure_per_seller():
    share = {**SHARE, "per_seller": None, "customers": None}
    rows = structure.drivers(context(share=share))
    assert row(rows, "rivalry.per_seller")["why_not"] == "no_shared_count"
    assert row(rows, "buyer.count")["why_not"] == "no_customer_count"


def test_without_sizing_the_sellers_come_from_the_count_itself():
    ctx = context(listed=[judged("Brindle Beans")])
    sellers = row(structure.drivers(ctx), "rivalry.sellers")
    assert sellers["basis"] == "found" and sellers["values"]["count"] == 1 and sellers["values"]["at_least"]


def test_a_list_stored_before_the_grades_names_no_rival_by_closeness():
    old = [{"name": "Brindle Beans", "kind": "direct"}]
    rows = structure.drivers(context(listed=old))
    assert row(rows, "rivalry.named")["why_not"] == "not_graded"
    assert row(rows, "substitutes.named")["why_not"] == "not_graded"


def test_capital_and_concentration_are_never_measured():
    rows = structure.drivers(context(listed=[judged("Brindle Beans")], share=SHARE,
                                     competitors=[priced("Brindle Beans", tier(3.6))]))
    assert row(rows, "entry.capital")["state"] == structure.NOT_MEASURED
    assert row(rows, "rivalry.concentration")["state"] == structure.NOT_MEASURED


def test_every_sub_factor_is_either_a_driver_or_said_not_measured():
    for force, factors in structure.SUBFACTORS.items():
        driven = {f for _, (f_force, f, _) in structure.DRIVERS.items() if f_force == force and f}
        unmeasured = {f for f, _ in structure.unmeasured(force)}
        assert driven | unmeasured == set(factors), force
        assert not driven & unmeasured, force
        assert all(why in structure.WHY_NOT for _, why in structure.unmeasured(force))


def test_rows_hold_numbers_names_and_keys_not_sentences():
    rows = structure.drivers(context(listed=[judged("Brindle Beans")], share=SHARE,
                                     competitors=[priced("Brindle Beans", tier(3.6))]))

    def strings(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, dict):
            for v in value.values():
                yield from strings(v)
        elif isinstance(value, list):
            for v in value:
                yield from strings(v)
    long = [s for r in rows for key, v in r.items() if key not in ("label", "factor", "source")
            for s in strings(v) if len(s) > 80]
    # The survival rate's label and value are published text, the only long ones; its
    # source is an address.
    survival = row(rows, "entry.survival")["values"]
    assert set(long) <= {survival["label"], survival["value"]}, long


# --------------------------------------------------------------------------- words
def test_the_words_say_each_measured_driver_with_its_figures():
    ctx = context(listed=[judged("Brindle Beans"), judged("Tin Can Drinks", offer="different")],
                  competitors=[priced("Brindle Beans", tier(3.6)), priced("Tin Can Drinks", tier(1.5))],
                  share=SHARE)
    rows = {r["id"]: r for r in structure.drivers(ctx)}
    assert structure.said(rows["rivalry.sellers"]) == (
        "4 other sellers of the same trade counted on the map in Marlow Cross, and 1 more direct "
        "or close rival found by search that reaches the same buyers another way: 5 in all, at least.")
    assert structure.said(rows["rivalry.named"]) == "Direct: Brindle Beans."
    # The sellers are a floor, so the customers for each are a ceiling.
    assert structure.said(rows["rivalry.per_seller"]).startswith(
        "At most 700 households for each seller, this business included. An even split is 1 in 6, at most.")
    assert structure.said(rows["entry.running_cost"]).startswith(
        "£360 per month, before any pay for the founder, the sum of the founder's items.")
    assert structure.said(rows["supplier.cost_share"]) == \
        "The cost of each sale is 30% of its price (£1.20 per coffee of £4 per coffee)."
    assert structure.said(rows["substitutes.price"]) == \
        "Tin Can Drinks at £1.50 per coffee: the founder charges £2.50 more."
    assert structure.basis_word(rows["rivalry.sellers"]) == "Counted"
    assert structure.basis_word(rows["entry.capital"]) == "Not measured"


def test_no_word_is_a_rating_a_second_person_or_a_dash():
    ctx = context(listed=[judged("Brindle Beans"), judged("Tin Can Drinks", offer="different")],
                  competitors=[priced("Brindle Beans", tier(3.6)), priced("Tin Can Drinks", tier(1.5))],
                  share=SHARE)
    text = " ".join(structure.said(r) for r in structure.drivers(ctx)
                    + structure.drivers(context(facts={}, country="FR", currency="EUR")))
    assert not re.search(r"\b(?:High|Medium|Low|you|your|yours|you're)\b", text, re.I)
    assert "\u2014" not in text and "_" not in text


# --------------------------------------------------------------------------- review, part 1
def test_an_add_on_known_only_by_its_name_is_never_a_price():
    extra = tier(0.5, name="Extra shot")
    del extra["kind"]
    position = structure.price_position(context(competitors=[priced("Brindle Beans", extra, tier(3.8))]))
    assert [r["price"] for r in position["rivals"]] == [3.8]


def test_a_yearly_plan_is_compared_a_month_and_says_its_yearly_price():
    facts = {"pricing": "£29 a month"}
    ctx = context(facts=facts, competitors=[
        priced("Ledgerly", tier(300.0, billing="annual", unit=None, name="Solo yearly"))])
    (rival,) = structure.price_position(ctx)["rivals"]
    assert rival["price"] == 25.0 and rival["yearly"] == 300.0
    assert structure.gap_said(rival, "month", "GBP") == \
        "Ledgerly at £25 a month (billed £300 a year): the founder charges £4 more."


def test_a_substitute_is_set_beside_the_price_but_not_counted_among_the_rivals():
    ctx = context(listed=[judged("Brindle Beans"), judged("Tin Can Drinks", offer="different")],
                  competitors=[priced("Brindle Beans", tier(3.6)), priced("Tin Can Drinks", tier(1.5))])
    position = structure.price_position(ctx)
    assert len(position["rivals"]) == 2
    assert (position["below"], position["above"], position["same"]) == (0, 1, 0)


def test_what_customers_do_now_and_an_ungraded_seller_are_handled():
    ctx = context(listed=[judged("Home brewing", offer="none"), {"name": "Kettle and Co", "kind": "direct"}],
                  competitors=[priced("Home brewing", tier(0.4)), priced("Kettle and Co", tier(4.2))])
    position = structure.price_position(ctx)
    assert position["refused"] == [{"name": "Home brewing", "why": "not_a_rival"}]
    assert [(r["name"], r["closeness"]) for r in position["rivals"]] == [("Kettle and Co", None)]


def test_odd_stored_tiers_are_never_compared_and_never_crash():
    ctx = context(competitors=[{"competitor": "Brindle Beans", "verified": "false", "tiers": [tier(3.6)]},
                               {"competitor": "Copper Kettle", "verified": True, "tiers": 5},
                               {"competitor": "", "verified": True, "tiers": [tier(3.0)]},
                               {"competitor": "Grove Cart", "verified": True,
                                "tiers": [{**tier(3.0), "price": True}, "a string"]}])
    position = structure.price_position(ctx)
    assert position["rivals"] == []
    assert [r["name"] for r in position["refused"]] == ["Brindle Beans", "Copper Kettle", "Grove Cart"]


def test_a_count_of_none_is_said_not_to_show_there_is_none():
    ctx = context(listed=[judged("Tin Can Drinks", offer="different")])
    sellers = row(structure.drivers(ctx), "rivalry.sellers")
    assert sellers["values"]["count"] == 0
    assert structure.said(sellers) == ("No direct or close rival was found by search. That none was "
                                       "found does not show there is none.")
    counted = {**SHARE, "sellers": {"count": 0, "on_map": 0, "elsewhere": 0, "basis": "counted",
                                    "at_least": False, "where": "Marlow Cross"}}
    said = structure.said(row(structure.drivers(context(share=counted)), "rivalry.sellers"))
    assert said.startswith("No other seller of the same trade was counted on the map in Marlow Cross.")


def test_sellers_found_by_search_are_said_to_be_found_not_counted():
    ctx = context(listed=[judged("Brindle Beans"), judged("Copper Kettle", buyers="some")])
    assert structure.said(row(structure.drivers(ctx), "rivalry.sellers")) == \
        "2 direct or close rivals found by search; there may be others."


@pytest.mark.parametrize("stored", [{"count": True, "basis": "counted"}, {"count": 3, "basis": "guessed"},
                                    {"count": -1, "basis": "found"}, {"count": "3", "basis": "found"}])
def test_a_stored_count_that_is_not_a_count_is_not_measured(stored):
    rows = structure.drivers(context(share={**SHARE, "sellers": stored}))
    assert row(rows, "rivalry.sellers")["why_not"] == "no_count"


def test_a_spread_from_one_sellers_plans_is_not_a_spread():
    # One seller's two plans give a range and no median: the pricing section gives a median
    # only from two sellers.
    ctx = context(competitors=[priced("Ledgerly", tier(20.0, billing="monthly", unit=None),
                                      tier(35.0, billing="monthly", unit=None)),
                               priced("Tallybook", tier(2.0))],
                  pricing={"category_range_monthly": [20.0, 35.0], "category_median_monthly": None})
    assert row(structure.drivers(ctx), "rivalry.price_spread")["why_not"] == "few_prices"


@pytest.mark.parametrize("per_unit", [{"unit": "per coffee", "median": 3.0, "range": [None, None]},
                                      {"unit": "per coffee", "median": 3.0, "range": ["1", "2"]},
                                      {"unit": "per coffee", "median": 3.0, "range": [True, 5]},
                                      {"unit": "per coffee", "median": 3.0, "range": [3.0, 3.0]},
                                      {"unit": "per coffee", "median": None, "range": [1.0, 3.0]}])
def test_an_odd_item_spread_is_not_measured(per_unit):
    ctx = context(competitors=[], pricing={"category_median_per_unit": per_unit})
    assert row(structure.drivers(ctx), "rivalry.price_spread")["why_not"] == "few_prices"


def test_the_item_spread_is_said_with_its_unit_and_median():
    ctx = context(competitors=[], pricing={"category_median_per_unit": {
        "unit": "per coffee", "median": 3.6, "range": [1.5, 4.5], "currency": "GBP"}})
    assert structure.said(row(structure.drivers(ctx), "rivalry.price_spread")) == \
        "From £1.50 to £4.50 per coffee, median £3.60, across the sellers whose prices were confirmed."


def test_prices_published_count_only_rivals_and_need_one_looked_at():
    empty = context(competitors=[])
    assert row(structure.drivers(empty), "buyer.prices_public")["why_not"] == "none_looked_at"
    bakery = context(listed=[judged("Grove Bakery", buyers="different")],
                     competitors=[priced("Grove Bakery", tier(2.5))])
    assert row(structure.drivers(bakery), "buyer.prices_public")["why_not"] == "none_looked_at"
    one = context(competitors=[priced("Brindle Beans", tier(3.6))])
    assert structure.said(row(structure.drivers(one), "buyer.prices_public")) == \
        "The one rival whose prices were looked for publishes one."
    two = context(competitors=[priced("Brindle Beans", tier(3.6)), priced("Copper Kettle", verified=False)])
    assert structure.said(row(structure.drivers(two), "buyer.prices_public")) == \
        "1 of the 2 rivals whose prices were looked for publish one."


def test_the_customer_count_says_how_it_was_had():
    published = {**SHARE, "customers": {"value": 52000.0, "unit": "households", "geography": "Halden county",
                                        "citations": ["https://stats.example/households"]}}
    count = row(structure.drivers(context(share=published)), "buyer.count")
    assert count["basis"] == "sourced"
    assert structure.said(count) == "52,000 households in Halden county, as published."
    counted = row(structure.drivers(context(share=SHARE)), "buyer.count")
    assert structure.said(counted) == "4,200 households in Marlow Cross, counted."


def test_fixed_costs_the_founder_states_as_one_total_are_said_to_be_theirs():
    running = structure._row("entry.running_cost", basis="founder",
                             values={"value": 360.0, "unit": "£ per month", "before_pay": False})
    assert structure.said(running) == ("£360 per month, as the founder states them. This business's own "
                                       "costs, not what the trade needs to enter.")


def test_the_remaining_measured_words():
    ctx = context(listed=[judged("Tin Can Drinks", offer="different"), judged("Home brewing", offer="none")],
                  share=SHARE)
    rows = {r["id"]: r for r in structure.drivers(ctx)}
    assert structure.said(rows["substitutes.named"]) == \
        "Substitutes: Tin Can Drinks; what customers do now: Home brewing."
    survival = structure.said(rows["entry.survival"])
    assert survival.endswith("Every trade together, not this one.") and "(" in survival


def test_a_rival_with_only_extras_priced_says_so():
    ctx = context(competitors=[priced("Brindle Beans", tier(0.5, name="Extra shot"))])
    assert structure.price_position(ctx)["refused"][0]["why"] == "only_add_ons"


def test_a_substitute_is_not_counted_among_the_rivals_that_publish_a_price():
    ctx = context(listed=[judged("Tin Can Drinks", offer="different")],
                  competitors=[priced("Tin Can Drinks", tier(1.5))])
    assert row(structure.drivers(ctx), "buyer.prices_public")["why_not"] == "none_looked_at"


def test_a_spread_with_no_currency_is_not_printed_without_its_sign():
    ctx = context(competitors=[], pricing={"category_median_per_unit": {
        "unit": "per coffee", "median": 3.6, "range": [1.5, 4.5], "currency": None}})
    assert row(structure.drivers(ctx), "rivalry.price_spread")["why_not"] == "spread_currency"
