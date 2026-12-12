"""What a share of the market would take: arithmetic on what was counted and what the
founder said, in place of an assumed share (step 6 of docs/treadle/SPECTRUM_PLAN_2026-12-08.md).

Until 2026-12-08 the winnable figure was 2%, 5% or 10% by a stage read from the founder's
words, divided by one plus a tenth of the rival count and held between 0.5% and 25%, of a
reachable market set at 30% of the whole. None of those numbers had a source. Of 23 stored
reports, 17 had no market size at all, and five of the six that printed a winnable figure
rested on the default 30%.

Every business and figure here is made up.
"""
import re

import pytest

from packs.market_research_next import contracts, prep, research
from packs.market_research_next.analysis import (analog_markets, five_forces, generic_strategy,
                                                 positioning, revenue_plan, rivals, share, sizing)
from test_treadle_analysis_market import NOW, REACH_AREA, checked, fig, market, places
from test_treadle_analysis_market import context as _venture


def _usd(kind, amount, said, **more):
    return {"kind": kind, "amount": amount, "currency": "USD", "said": said, **more}


def _count(kind, amount, said, of, **more):
    return {"kind": kind, "amount": amount, "said": said, "of": of, **more}


#: What the survey's reader types for each answer below that states a figure, quoting the
#: founder's words verbatim. The figures are read only from these records (one reader per
#: figure, 2026-12-11): words alone give none.
READ = {
    "Subscription: $20 per month.": [_usd("price", 20, "$20 per month", period="month")],
    "We charge $5 per drink.": [_usd("price", 5, "$5 per drink", per="drink")],
    "We charge $5 per coffee.": [_usd("price", 5, "$5 per coffee", per="coffee")],
    "I charge $85 per service.": [_usd("price", 85, "$85 per service", per="service")],
    "We charge $40 per repair.": [_usd("price", 40, "$40 per repair", per="repair")],
    "300 paying customers in the first year": [_count("goal_count", 300, "300 paying customers", "customer")],
    "900,000 paying customers in the first year": [_count("goal_count", 900_000, "900,000 paying customers", "customer")],
    "12,000 paying customers in the first year": [_count("goal_count", 12_000, "12,000 paying customers", "customer")],
    "4,700 paying customers in the first year": [_count("goal_count", 4_700, "4,700 paying customers", "customer")],
    "300 patients in the first year": [_count("goal_count", 300, "300 patients", "patient")],
    "200 drinks a day": [_count("goal_count", 200, "200 drinks a day", "drink", period="day")],
    "200 customers a day": [_count("goal_count", 200, "200 customers a day", "customer", period="day")],
    "20 services a week": [_count("goal_count", 20, "20 services a week", "service", period="week")],
    "20 repairs a week": [_count("goal_count", 20, "20 repairs a week", "repair", period="week")],
    "$120,000 in year one": [_usd("goal_sales", 120_000, "$120,000 in year one", period="year")],
    "$94,000 in year one": [_usd("goal_sales", 94_000, "$94,000 in year one", period="year")],
    "30 repairs a week.": [_count("capacity", 30, "30 repairs a week", "repair", period="week")],
    "5 customers a week.": [_count("capacity", 5, "5 customers a week", "customer", period="week")],
}


def _read(facts):
    """The reader's records for the survey's answers, each naming the answer it came from."""
    return [{**record, "field": name} for name, text in (facts or {}).items()
            if isinstance(text, str) for record in READ.get(text, [])]


def context(attrs=None, facts=None, *args, quantities=None, **upstream):
    """A venture as test_treadle_analysis_market builds it, with its answers' typed records."""
    return _venture(attrs, facts, *args, quantities=_read(facts) if quantities is None else quantities, **upstream)

PAGE = "https://haldenrefills.example/about"
HOUSEHOLDS = fig("customer_count", 9_400, "https://census.example/h", unit="households",
                 name="Households within 3 km", geography="3 km around Marlow Cross", trade_area=True)
SUBSCRIPTION = {"business_model": "Subscription: $20 per month.",
                "success_target": "300 paying customers in the first year"}


def judged(name, need="same", offer="same", buyers="same", channel="in_person"):
    entry = {"name": name, "url": f"https://{name.split()[0].lower()}.example", "channel": channel,
             "need": need, "offer": offer, "buyers": buyers, "why": "It sells refills by weight.",
             "quote": "sells washing-up liquid and laundry liquid by weight", "quote_url": PAGE}
    return rivals.grounded(entry, pages={PAGE: "Halden sells washing-up liquid and laundry liquid by weight."},
                           words={}, other=())


def landscape(*listed):
    return {"metrics": {"competitors": list(listed)}}


def counted(*names, floor=False):
    return {"data": {"available": True, "count": len(names), "count_is_floor": floor, "areas": REACH_AREA,
                     "competitors": [{"name": n, "km": 1.0} for n in names],
                     "other_places": [], "beyond": []}}


def size(*figures, facts=None, attrs=None, **upstream):
    ctx = context(attrs or {}, facts if facts is not None else SUBSCRIPTION,
                  place="Marlow Cross", market_size=market(*figures), **upstream)
    return checked(sizing, sizing.produce(ctx, now=NOW))


# --------------------------------------------------------------------------- what is gone
@pytest.mark.parametrize("name", ["STAGE_BASE", "DEFAULT_SHARE", "DEFAULT_SHARE_WARNING",
                                  "estimate_som_share", "stage_of", "STAGE_WORDS", "clamp",
                                  "positioning_factor", "competitor_input"])
def test_the_assumed_shares_and_their_formula_are_gone(name):
    assert not hasattr(sizing, name)


def test_a_new_sizing_holds_no_winnable_figure_and_no_default_share():
    data = size(HOUSEHOLDS, competitor_count=places(4))["data"]
    assert "som_share" not in data
    assert set(data["methods"]) == {"bottom_up", "top_down"}
    assert all("som" not in m for m in data["methods"].values())
    bottom = data["methods"]["bottom_up"]
    # 9,400 households x ($20 x 12): the whole market, and no share of it is assumed.
    assert bottom["tam"]["value"] == 9_400 * 240
    assert bottom["sam"]["value"] is None and "published" in bottom["sam"]["note"]
    assert not any("30%" in text for text in data["warnings"] + bottom["assumptions"])


def test_a_published_share_of_the_market_still_gives_a_reachable_figure():
    served = fig("serviceable_share", 25, "https://share.example/s", unit="%")
    data = size(HOUSEHOLDS, served, competitor_count=places(4))["data"]
    assert data["methods"]["bottom_up"]["sam"]["value"] == 9_400 * 240 * 0.25


def test_nothing_a_new_report_prints_speaks_of_a_winnable_share():
    section = size(HOUSEHOLDS, competitor_count=places(4))
    shown = " ".join([section["narrative"], sizing.render_data(section["data"]),
                      *section["findings"], *section["assumptions"], *section["uncertainties"]])
    assert not re.search(r"winnable|obtainable|\bSOM\b|pre[_ ]launch|stage", shown, re.I)


# --------------------------------------------------------------------------- who shares it
def test_the_sellers_are_the_places_counted_on_the_map_within_reach():
    ctx = context(place="Marlow Cross", competitor_count=counted("A Refills", "B Refills", "C Refills"))
    found = share.sellers(ctx)
    assert (found["count"], found["on_map"], found["elsewhere"]) == (3, 3, 0)
    assert found["basis"] == "counted" and found["at_least"] is False


def test_a_direct_or_close_rival_that_is_not_on_the_map_is_a_seller_too():
    listed = landscape(judged("A Refills"), judged("Posted Refills Co", channel="online"),
                       judged("Shelf Cleaner Ltd", offer="different"))
    ctx = context(place="Marlow Cross", competitive_landscape=listed,
                  competitor_count=counted("A Refills", "B Refills", "C Refills"))
    found = share.sellers(ctx)
    # Three on the map, one of them also in the landscape; one more that posts refills.
    # The substitute is not a seller of the same kind of thing.
    assert (found["count"], found["on_map"], found["elsewhere"]) == (4, 3, 1)
    assert found["at_least"] is True


def test_with_no_map_the_sellers_are_the_direct_and_close_rivals_found():
    listed = landscape(judged("A Refills", channel="online"), judged("B Refills", channel="online"),
                       judged("Shelf Cleaner Ltd", offer="different"))
    found = share.sellers(context(competitive_landscape=listed))
    assert (found["count"], found["basis"], found["at_least"]) == (2, "found", True)


def test_a_count_the_map_cut_short_is_a_floor():
    ctx = context(place="Marlow Cross", competitor_count=counted("A Refills", floor=True))
    assert share.sellers(ctx)["at_least"] is True


def test_nothing_counted_and_nothing_listed_is_no_answer():
    assert share.sellers(context()) is None


# --------------------------------------------------------------------------- an even split
@pytest.mark.parametrize("count,one_in,part", [(4, 5, 0.2), (1, 2, 0.5), (9, 10, 0.1)])
def test_an_even_split_is_one_among_the_sellers_and_the_business(count, one_in, part):
    split = share.even({"count": count, "on_map": count, "at_least": False, "basis": "counted"})
    assert split["one_in"] == one_in and split["share"] == pytest.approx(part)
    assert split["at_most"] is False


def test_an_even_split_over_a_count_cut_short_is_an_upper_limit():
    assert share.even({"count": 5, "on_map": 5, "at_least": True, "basis": "counted"})["at_most"] is True


def test_no_split_is_made_over_rivals_a_search_only_found():
    # Which rivals a search finds says nothing of how many sell or how big each is.
    assert share.even({"count": 5, "at_least": True, "basis": "found"}) is None
    assert share.even({"count": 5, "at_least": False}) is None


def test_a_map_that_counted_none_and_rivals_found_elsewhere_give_no_split():
    # The same list of two found, reached through a map count of nought (found in review).
    found = {"count": 2, "on_map": 0, "elsewhere": 2, "basis": "counted", "at_least": True}
    assert share.even(found) is None
    block = {"customers": None, "sellers": found,
             "even": {"one_in": 3, "share": 1 / 3, "at_most": True}}
    said = " ".join(share.lines(block))
    assert "1 in 3" not in said and "not every seller in the market" in said


def test_no_seller_gives_no_split():
    assert share.even({"count": 0, "on_map": 0, "at_least": False, "basis": "counted"}) is None
    assert share.even(None) is None


# --------------------------------------------------------------------------- the goal
def test_a_goal_in_customers_is_set_against_the_customers_counted():
    data = size(HOUSEHOLDS, competitor_count=places(4))["data"]["share"]
    assert data["customers"]["value"] == 9_400 and data["per_seller"] == pytest.approx(1_880)
    assert data["even"]["one_in"] == 5
    goal = data["goal"]
    assert (goal["units"], goal["unit"], goal["revenue"]) == (300, "customer", 300 * 240)
    assert goal["of_customers"] == pytest.approx(300 / 9_400)
    assert goal["per_customer"] is None
    # 3.2% of the households against an even 20%.
    assert goal["against_even"] == pytest.approx((300 / 9_400) / 0.2)
    assert goal["of_market"] == pytest.approx(300 * 240 / (9_400 * 240))


def test_a_goal_in_sales_is_so_many_a_year_for_each_customer_counted():
    facts = {"business_model": "We charge $5 per drink.", "success_target": "200 drinks a day"}
    goal = size(HOUSEHOLDS, facts=facts, competitor_count=places(4))["data"]["share"]["goal"]
    assert goal["units"] == 200 * 365 and goal["unit"] == "drink"
    assert goal["per_customer"] == pytest.approx(200 * 365 / 9_400)
    assert goal["of_customers"] is None and goal["against_even"] is None
    assert goal["revenue"] == 200 * 365 * 5


def test_a_goal_in_money_is_the_customers_it_takes_at_the_founders_price():
    facts = {"business_model": "Subscription: $20 per month.", "success_target": "$120,000 in year one"}
    goal = size(HOUSEHOLDS, facts=facts, competitor_count=places(4))["data"]["share"]["goal"]
    assert goal["units"] == 500 and goal["of_customers"] == pytest.approx(500 / 9_400)


def test_a_goal_larger_than_the_customers_counted_is_shown_as_that():
    facts = {**SUBSCRIPTION, "success_target": "12,000 paying customers in the first year"}
    goal = size(HOUSEHOLDS, facts=facts, competitor_count=places(4))["data"]["share"]["goal"]
    assert goal["of_customers"] == pytest.approx(12_000 / 9_400) and goal["of_customers"] > 1


NATIONAL = fig("customer_count", 1_800_000, "https://census.example/all", unit="households",
               name="Households in the country", geography="the whole country")


def test_customers_counted_somewhere_else_are_not_divided_among_the_sellers_nearby():
    # On stored inputs a national count met the four sellers of one high street: 360,000
    # households for each seller.
    section = size(NATIONAL, competitor_count=places(4))
    block = section["data"]["share"]
    assert block["customers"]["within_reach"] is False and block["per_seller"] is None
    # A shop's goal is not set against a country's households either.
    assert block["goal"]["of_customers"] is None and block["goal"]["against_even"] is None
    assert "The founder's goal is 300 customers." in shown(section)
    text = shown(section)
    assert "for each seller" not in text and "1,800,000 households were counted (the whole country)" in text
    assert "counted on the map within reach of the business" in text


def test_an_average_is_never_a_count_of_customers():
    # A page that said "4.2 practitioners per clinic" gave a country four customers.
    for name, unit in (("Average practitioners per clinic", "practitioners"),
                       ("Practitioners in a clinic", "practitioners per clinic")):
        left = fig("other", 4.2, "https://register.example/w", unit=unit, name=name)
        assert sizing.read_figure(left)[0]["kind"] == "other"
    clinics = fig("other", 38_500, "https://register.example/w", unit="clinics", name="Clinics in the country")
    assert sizing.read_figure(clinics)[0]["kind"] == "customer_count"


def test_a_goal_in_sales_is_set_against_the_split_through_the_market_built_from_the_same_count():
    facts = {"business_model": "I charge $85 per service.", "success_target": "20 services a week"}
    spend = fig("price", 96, "https://survey.example/s", unit="USD per year", name="Spend on servicing a year")
    section = size(HOUSEHOLDS, spend, facts=facts, competitor_count=places(4))
    goal = section["data"]["share"]["goal"]
    # 9,400 households x $96 is the market; 1,040 services x $85 is 9.8% of it, against an even 20%.
    assert goal["of_market"] == pytest.approx(1_040 * 85 / (9_400 * 96))
    assert goal["even_of"] == "market" and goal["against_even"] == pytest.approx(goal["of_market"] / 0.2)
    text = shown(section)
    assert "of the whole market sized above, about 49% of an even split of it." in text
    assert "households counted, about" not in text


def test_a_published_total_for_a_wider_place_is_not_set_against_the_sellers_nearby():
    total = fig("market_value", 4e9, "https://www.census.gov/a")
    facts = {"business_model": "I charge $85 per service.", "success_target": "20 services a week"}
    goal = size(HOUSEHOLDS, total, facts=facts, competitor_count=places(4))["data"]["share"]["goal"]
    assert goal["of_market"] is not None and goal["against_even"] is None


def test_a_count_per_day_is_not_a_stock_of_customers():
    footfall = fig("customer_count", 6_500, "https://market.example/f", unit="visitors per market day",
                   name="Footfall on market day", trade_area=True)
    facts = {"business_model": "We charge $5 per drink.", "success_target": "200 drinks a day"}
    block = size(footfall, facts=facts, competitor_count=places(4))["data"]["share"]
    assert block["per_seller"] == 1_300
    assert block["goal"]["per_customer"] is None and block["goal"]["of_customers"] is None


ONLINE = {"ways": [{"moves": "information", "where": "country", "names": ["the whole country"],
                    "source": "ticked"}]}


def test_a_business_that_sells_to_a_whole_country_is_set_against_the_countrys_count():
    listed = landscape(judged("A Refills", channel="online"), judged("B Refills", channel="online"))
    ctx = context({}, SUBSCRIPTION, reach=ONLINE, market_size=market(NATIONAL), competitive_landscape=listed)
    block = checked(sizing, sizing.produce(ctx, now=NOW))["data"]["share"]
    assert block["customers"]["fits"] is True and block["per_seller"] is None
    assert block["goal"]["of_customers"] == pytest.approx(300 / 1_800_000)


def test_an_online_business_with_two_rivals_found_gets_no_split_of_the_country():
    # The paid test of 2026-12-09: two rivals found gave "at most 1 in 3" of a whole country.
    listed = landscape(judged("A Refills", channel="online"), judged("B Refills", channel="online"))
    for target in ("300 paying customers in the first year",
                   "900,000 paying customers in the first year"):
        facts = {**SUBSCRIPTION, "success_target": target}
        ctx = context({}, facts, reach=ONLINE, market_size=market(NATIONAL), competitive_landscape=listed)
        section = checked(sizing, sizing.produce(ctx, now=NOW))
        block = section["data"]["share"]
        assert block["even"] is None
        assert (block["sellers"]["count"], block["sellers"]["basis"]) == (2, "found")
        assert block["goal"]["against_even"] is None and block["goal"]["even_of"] is None
        text = shown(section)
        assert "even split" not in text and "1 in 3" not in text
        assert "2 direct or close rivals were found" in text
        assert "not every seller in the market" in text


def test_a_goal_below_a_split_that_is_only_an_upper_limit_is_not_compared_with_it():
    cut_short = places(2, count_is_floor=True)
    section = size(HOUSEHOLDS, competitor_count=cut_short)
    goal = section["data"]["share"]["goal"]
    # 300 of 9,400 against "at most 1 in 3": the real split may be far smaller.
    assert section["data"]["share"]["even"]["at_most"] is True
    assert goal["against_even"] is None and "of an even split" not in shown(section)
    big = {**SUBSCRIPTION, "success_target": "4,700 paying customers in the first year"}
    section = size(HOUSEHOLDS, facts=big, competitor_count=cut_short)
    assert section["data"]["share"]["goal"]["against_even"] == pytest.approx(0.5 / (1 / 3))
    assert "at least 1.5 times an even split" in shown(section)


# ------------------------------------------------------------- the independent review
CAFE = {"business_model": "We charge $5 per coffee.", "success_target": "200 customers a day"}


def test_customers_a_day_are_visits_not_different_people():
    # Read as people, 200 a day was 73,000 customers: 7.8 times every household counted.
    section = size(HOUSEHOLDS, facts=CAFE, competitor_count=places(4))
    goal = section["data"]["share"]["goal"]
    assert goal["a_year"] is True and goal["of_customers"] is None
    assert goal["per_customer"] == pytest.approx(73_000 / 9_400)
    text = shown(section)
    assert "more than all" not in text and "about 7.8 a year for each household counted" in text


def test_patients_are_not_a_share_of_households():
    facts = {"business_model": "Subscription: $20 per month.", "success_target": "300 patients in the first year"}
    section = size(HOUSEHOLDS, facts=facts, competitor_count=places(4))
    goal = section["data"]["share"]["goal"]
    assert goal["of_customers"] is None and goal["per_customer"] == pytest.approx(300 / 9_400)
    assert "about one for every 31 households counted" in shown(section)
    assert share._counts_customers("customers", "households") and share._counts_customers("clinics", "business sites")
    assert share._counts_customers("members", "adults") and not share._counts_customers("members", "households")


def test_customers_on_the_books_are_not_set_against_an_intake_a_week():
    facts = {**SUBSCRIPTION, "service_capacity": "5 customers a week."}
    section = size(HOUSEHOLDS, facts=facts, competitor_count=places(4))
    cap = section["data"]["share"]["capacity"]
    if cap:                                         # the capacity may be read or not; never compared
        assert cap["goal_uses"] is None and cap["revenue"] is None
        assert "The goal is" not in shown(section).split("Stated capacity")[-1].split("For comparison")[0]


@pytest.mark.parametrize("value, said", [(0.0004, "less than 0.1% of"), (0.0999, "about 10% of"),
                                         (0.99999, "about the same as"), (1.02, "about the same as"),
                                         (0.5, "about 50% of"), (1.5, "about 1.5 times")])
def test_a_ratio_reads_as_a_person_would_say_it(value, said):
    assert share._times(value) == said


@pytest.mark.parametrize("number, unit, said", [(1.25, "customer", "1.2 customers"), (1.0, "customer", "1 customer"),
                                                (0.4, "job", "0.4 jobs"), (3_400, "repair", "3,400 repairs"),
                                                (1.02, "job", "1 job"), (12.4, "job", "12 jobs")])
def test_a_number_of_things_takes_the_noun_of_the_number_shown(number, unit, said):
    assert share._count(number, unit) == said


def test_nearly_one_each_is_not_one_for_every_one():
    assert share._each(0.8, "households") == "about 0.8 a year for each household counted"
    assert share._each(0.1, "households") == "about one a year for every 10 households counted"
    assert share._each(0.1, "households", a_year=False) == "about one for every 10 households counted"


def test_one_customer_and_fewer_customers_than_sellers_still_read():
    one = {"customers": {"value": 1, "unit": "households", "geography": "", "within_reach": True, "citations": []},
           "sellers": {"count": 10, "on_map": 10, "elsewhere": 0, "basis": share.COUNTED, "at_least": False, "where": None},
           "per_seller": 1 / 11, "even": {"one_in": 11, "share": 1 / 11, "at_most": False},
           "goal": None, "capacity": None, "outside": None}
    share.validate(one)
    first = share.lines(one)[0]
    assert first.startswith("1 household was counted within reach")
    assert "fewer than one household for each seller" in first


def test_a_block_the_sentences_cannot_read_is_refused():
    with pytest.raises(ValueError):
        share.validate({"customers": {"value": 5}})
    ctx = context({}, SUBSCRIPTION, competitor_count={"data": {"available": True, "count": -3, "competitors": []}})
    assert share.sellers(ctx) is None


@pytest.mark.parametrize("text, refused", [
    ("The SOM for this venture is £1.2 million.", True),
    ("The serviceable obtainable market cannot be worked out here.", True),
    ("A winnable share would depend on awareness.", True),
    ("Households spend £412 a year on cleaning materials; 1,250 shops sell refills.", False),
    ("Payments in Kyrgyz som are out of scope.", False)])
def test_a_write_up_that_speaks_of_an_obtainable_market_is_asked_again(text, refused):
    assert bool(research._handmade_market_size({"narrative": text, "findings": []})) is refused


def test_no_goal_leaves_the_count_and_the_split_standing():
    data = size(HOUSEHOLDS, facts={"business_model": "Subscription: $20 per month."},
                competitor_count=places(4))["data"]["share"]
    assert data["goal"] is None and data["even"]["one_in"] == 5 and data["per_seller"] == 1_880


def test_without_a_market_the_goal_is_set_against_what_the_customers_spend():
    spend = fig("broader_spend", 400, "https://spend.example/s", unit="USD per household per year",
                name="Household spend on cleaning supplies", trade_area=True)
    facts = {"business_model": "We sell refills by weight.", "success_target": "$94,000 in year one"}
    data = size(HOUSEHOLDS, spend, facts=facts, competitor_count=places(4))["data"]
    assert data["anchor_method"] is None and data["ceiling"]["value"] == 9_400 * 400
    goal = data["share"]["goal"]
    assert goal["of_market"] is None and goal["of_limit"] == pytest.approx(94_000 / (9_400 * 400))


# --------------------------------------------------------------------------- capacity
def test_stated_capacity_is_the_most_the_business_could_hold():
    facts = {"business_model": "We charge $40 per repair.", "success_target": "20 repairs a week",
             "service_capacity": "30 repairs a week."}
    data = size(HOUSEHOLDS, facts=facts, competitor_count=places(4))["data"]["share"]
    cap = data["capacity"]
    assert cap["most"] == 30 * 52 and cap["unit"] == "repair" and cap["a_year"] is True
    assert cap["revenue"] == 30 * 52 * 40
    assert cap["goal_uses"] == pytest.approx(20 / 30)
    assert cap["per_customer"] == pytest.approx(30 * 52 / 9_400)


def test_no_stated_capacity_is_no_cap():
    assert size(HOUSEHOLDS, competitor_count=places(4))["data"]["share"]["capacity"] is None


# --------------------------------------------------------------------------- the outside view
TAKINGS = fig("seller_takings", 310_000, "https://census.example/receipts", unit="USD per year",
              name="Average receipts per establishment, household goods repair")


def test_what_one_business_in_the_trade_takes_in_is_set_beside_the_goal():
    outside = size(HOUSEHOLDS, TAKINGS, competitor_count=places(4))["data"]["share"]["outside"]
    assert outside["takings"]["value"] == 310_000
    assert outside["goal_against"] == pytest.approx(300 * 240 / 310_000)
    assert outside["takings"]["citation"]["url"] == "https://census.example/receipts"


def test_a_published_count_of_sellers_is_shown_and_never_becomes_the_split():
    count = fig("seller_count", 42_000, "https://census.example/firms", unit="establishments",
                name="Household goods repair establishments")
    data = size(HOUSEHOLDS, count, competitor_count=places(4))["data"]["share"]
    assert data["outside"]["sellers"]["value"] == 42_000 and data["even"]["one_in"] == 5


def test_takings_are_never_what_a_customer_spends():
    # A business's receipts filed as a customer's spend made an "upper limit" of a whole
    # industry's revenue: firms counted x receipts per establishment.
    sites = fig("customer_count", 500, "https://census.example/sites", unit="businesses",
                name="Business sites", trade_area=True)
    wrong = fig("broader_spend", 310_000, "https://census.example/receipts", unit="USD per year",
                name="Average annual receipts per establishment")
    figure, _ = sizing.read_figure(wrong)
    assert figure["takings"] is True and figure["yearly"] == 310_000
    data = size(sites, wrong, facts={"business_model": "We sell by the job."})["data"]
    assert data["anchor_method"] is None and data["ceiling"] is None


def test_takings_left_as_other_are_the_trades_when_the_buyers_are_the_public():
    left = fig("other", 310_000, "https://census.example/receipts", unit="USD per year",
               name="Average annual receipts per establishment")
    outside = size(HOUSEHOLDS, left, competitor_count=places(4))["data"]["share"]["outside"]
    assert outside["takings"]["value"] == 310_000


def test_takings_left_as_other_are_not_guessed_when_the_buyers_are_firms():
    # Sold to firms, a receipts-per-establishment figure may be the customers' own.
    left = fig("other", 310_000, "https://census.example/receipts", unit="USD per year",
               name="Average annual receipts per establishment")
    firms = {"ways": [{"moves": "business", "where": "point", "names": ["Marlow Cross"],
                       "buyers": "business", "source": "ticked"}]}
    ctx = context({}, SUBSCRIPTION, reach=firms, market_size=market(HOUSEHOLDS, left),
                  competitor_count=places(4))
    data = checked(sizing, sizing.produce(ctx, now=NOW))["data"]
    assert data["share"]["outside"] is None


def test_the_writer_is_asked_for_both_figures_by_name():
    kinds = research.METRICS_CONTRACTS["market_size"]["figures"][0]["kind"]
    assert "seller_takings" in kinds and "seller_count" in kinds
    assert {"seller_takings", "seller_count"} <= sizing.FIGURE_KINDS


# --------------------------------------------------------------------------- what is said
def shown(section):
    return " ".join([section["narrative"], sizing.render_data(section["data"])])


def test_the_report_says_the_count_the_split_and_what_the_goal_takes():
    text = shown(size(HOUSEHOLDS, TAKINGS, competitor_count=places(4)))
    assert "9,400 households" in text and "1,880" in text
    assert "1 in 5" in text and "even split" in text
    assert "300 customers" in text and "1 in every 31" in text
    assert "not a forecast" in text
    assert "$310,000" in text


def test_rivals_only_found_are_said_as_a_list_with_no_split():
    listed = landscape(judged("A Refills", channel="online"), judged("B Refills", channel="online"))
    ctx = context({}, SUBSCRIPTION, market_size=market(HOUSEHOLDS), competitive_landscape=listed)
    text = shown(checked(sizing, sizing.produce(ctx, now=NOW)))
    assert "1 in 3" not in text and "even split" not in text
    assert "A search finds some rivals, not every seller in the market, so no split among sellers is shown" in text


def test_with_no_customers_counted_rivals_found_are_still_said_as_a_list():
    found = {"count": 2, "on_map": None, "elsewhere": 2, "basis": "found", "at_least": True,
             "where": None}
    said = " ".join(share.lines({"customers": None, "sellers": found, "even": None}))
    assert said.startswith("2 direct or close rivals were found.")
    assert "not every seller in the market" in said and "No count of the customers" in said
    one = {**found, "count": 1, "elsewhere": 1}
    said = " ".join(share.lines({"customers": None, "sellers": one, "even": None}))
    assert said.startswith("1 direct or close rival was found. A search finds some rivals,")


def test_a_split_stored_before_over_rivals_only_found_is_not_shown():
    found = {"count": 2, "on_map": None, "elsewhere": 2, "basis": "found", "at_least": True,
             "where": None}
    old = {"customers": None, "sellers": found, "even": {"one_in": 3, "share": 1 / 3, "at_most": True}}
    assert "1 in 3" not in " ".join(share.lines(old))
    for of in ("customers", "market"):
        goal = {"kind": "count", "said": "4,700 paying customers", "units": 4_700, "unit": "customer",
                "price": 240.0, "a_year": False, "revenue": 1_128_000.0, "of_customers": 0.5,
                "per_customer": None, "of_market": 0.5, "of_limit": None,
                "against_even": 1.5, "even_of": of}
        said = " ".join(share.lines({**old, "goal": goal}))
        assert "even split" not in said and "1 in 3" not in said


def test_a_split_over_a_count_the_map_cut_short_still_says_at_most():
    text = shown(size(HOUSEHOLDS, competitor_count=places(2, count_is_floor=True)))
    assert "at most 1 in 3" in text


def test_nothing_it_says_is_in_the_second_person_or_in_engine_words():
    facts = {"business_model": "We charge $40 per repair.", "success_target": "20 repairs a week",
             "service_capacity": "30 repairs a week."}
    listed = landscape(judged("A Refills", channel="online"), judged("B Refills", channel="online"))
    only_found = checked(sizing, sizing.produce(context({}, SUBSCRIPTION, reach=ONLINE,
                                                        market_size=market(NATIONAL),
                                                        competitive_landscape=listed), now=NOW))
    for section in (size(HOUSEHOLDS, TAKINGS, competitor_count=places(4)),
                    size(HOUSEHOLDS, facts=facts, competitor_count=places(0)),
                    size(facts=facts), only_found):
        said = re.sub(r"<[^>]+>|https?://\S+", " ", shown(section))
        assert not re.search(r"\byou(r|rs)?\b", said, re.I)
        assert "—" not in said and not re.search(r"\b[a-z]+_[a-z_]+\b", said)


def test_with_nothing_counted_it_says_nothing_about_a_share():
    section = size(facts={"business_model": "Subscription: $20 per month."})
    block = section["data"]["share"]
    assert block["customers"] is None and block["even"] is None and block["goal"] is None
    assert share.lines(block) == []


def test_no_seller_counted_is_said_plainly_and_gives_no_split():
    section = size(HOUSEHOLDS, competitor_count=places(0))
    assert section["data"]["share"]["even"] is None
    assert "No other seller" in shown(section)


def test_the_metrics_carry_the_share_figures_other_sections_may_cite():
    metrics = size(HOUSEHOLDS, competitor_count=places(4))["metrics"]
    assert metrics["customers_per_seller"] == pytest.approx(1_880)
    assert metrics["even_share"] == pytest.approx(0.2)
    assert metrics["goal_share"] == pytest.approx(300 / 9_400)
    assert "som" not in metrics


# --------------------------------------------------------------------------- stored reports
def stored():
    """A sizing as stored before the change: three methods, each with a winnable figure."""
    def figure(value, formula):
        return {"value": value, "formula": formula, "inputs": {"serviceable_share": 0.3},
                "citations": [{"url": "https://census.example/h", "title": "Census households",
                               "retrieved_at": None, "source_type": "web"}],
                "confidence": "medium", "verified": True, "note": None}

    def none(formula):
        return {"value": None, "formula": formula, "inputs": {}, "citations": [],
                "confidence": None, "verified": False, "note": "No published source gave it."}

    full = {"tam": figure(2_256_000, "TAM = customers x ARPU"),
            "sam": figure(676_800, "SAM = TAM x serviceable_share"),
            "som": figure(9_678, "SOM = SAM x obtainable_share"), "assumptions": []}
    empty = {"tam": none("TAM = market_value"), "sam": none("SAM"), "som": none("SOM"),
             "assumptions": [], "needs": ["market_value"]}
    return {"methods": {"bottom_up": full, "top_down": empty, "value_theory": empty},
            "anchor_method": "bottom_up", "currency": "USD",
            "som_share": {"value": 0.0143, "rationale": "pre_launch base 2% x 1/(1 + 4/10)"},
            "gaps": [], "warnings": [], "found": [], "missing": [], "ceiling": None, "base": None}


def test_a_sizing_stored_before_is_still_valid_and_reads_as_it_did():
    data = stored()
    sizing.validate_data(data)
    html = sizing.render_data(data)
    assert "Winnable" in html and "$9.7K" in html
    assert "working assumption" in html and "1.4%" in html
    assert "even split" not in html


def test_a_stored_sizing_is_told_from_a_new_one_by_what_it_holds():
    assert sizing.is_stored(stored())
    assert not sizing.is_stored(size(HOUSEHOLDS, competitor_count=places(4))["data"])


# --------------------------------------------------------------------------- the readers
def test_the_planner_no_longer_asks_for_a_winnable_market():
    spec = prep.REPORT_SECTIONS["market_size"]
    assert not any("SOM" in d for d in spec["required_deliverables"])
    assert any("SOM" in d for earlier in spec["earlier_deliverables"] for d in earlier)


@pytest.mark.parametrize("module", [five_forces, positioning, analog_markets])
def test_the_strategy_sections_are_handed_the_share_figures(module):
    assert "share" in module._DATA_FIELDS["sizing"]


def test_the_price_section_reads_no_sizing():
    # Step 9: the price and difference section sets prices side by side; the sizing is the
    # five forces' business (structure.py reads the share block for them).
    assert "sizing" not in generic_strategy.OPTIONAL


def test_the_plan_says_what_the_goal_is_when_it_is_met():
    ctx = context({}, SUBSCRIPTION)
    met = revenue_plan.plan(ctx)["goal"]
    assert (met["units"], met["unit"], met["price"]) == (300, "customer", 240)
