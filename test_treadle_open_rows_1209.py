"""The open rows of the spectrum plan that code alone could close (2026-12-09), each kept as
a test. Every business, place and address here is made up."""
from __future__ import annotations

import re

import pytest

from packs.market_research_next import open_tools, render
from packs.market_research_next.analysis import base, pricing_pages, rivals, service_area, share
from test_treadle_open_tools import _Page, _served
from test_treadle_rival_grades import SHOP, context, judged, kept
from treadle import llm


# ----------------------------------------------------- a rival in person, not on the map
def test_a_rival_met_in_person_that_the_map_never_placed_is_not_said_to_be_within_reach():
    sold = frozenset({"in_person"})
    assert rivals.access("in_person", sold, None) == rivals.UNKNOWN
    assert rivals.access("in_person", sold, "within") == rivals.SAME
    assert rivals.access("in_person", sold, "beyond") == rivals.DIFFERENT
    assert rivals.access("both", frozenset({"in_person", "online"}), None) == rivals.SAME   # the online way is shared
    # It stays a rival on what was read of it, and the report says its reach was not measured.
    (rival,) = rivals.graded(context([kept(judged())], ways=SHOP, places={"competitors": [], "beyond": []}))
    assert rival["label"] == rivals.DIRECT and rival["access"] == rivals.UNKNOWN
    assert rival["reason"].endswith("how it is reached was not measured.")
    (near,) = rivals.graded(context([kept(judged())], ways=SHOP,
                                    places={"competitors": [{"name": "Halden Refills", "km": 1.1}], "beyond": []}))
    assert near["access"] == rivals.SAME and near["reason"].endswith("reached the way the business is.")


# ------------------------------------------------- the words each answer was read from
def test_the_report_prints_the_words_each_rivals_answers_were_read_from():
    words = {"status_quo": "Plenty of people just mix their own from vinegar and soda."}
    listed = [kept(judged()),
              kept(judged(name="Mixing their own", offer="none", url=None,
                          quote="mix their own from vinegar and soda"), pages={}, words=words),
              kept(judged(name="Unread Co", quote="nothing"))]
    from html import unescape

    html = unescape(render._rival_grid(rivals.grid(context(listed))))
    assert "The words each judgement was read from:" in html
    assert ("<strong>Halden Refills</strong>: “sells washing-up liquid and laundry liquid by weight”"
            ' (<a href="https://haldenrefills.example/about" rel="noopener noreferrer">a page read</a>)') in html
    assert "<strong>Mixing their own</strong>: “mix their own from vinegar and soda” (the founder's answers)" in html
    assert "<strong>Unread Co</strong>" not in html                      # nothing was found for it: nothing is shown
    # A rival's own words are a quotation: print does not take them for the report speaking.
    from treadle.print.check import Rules, text_errors
    quoted = render._rival_words([{"name": "Halden Refills", "said": "Bring your own bottles", "said_by": "a page read",
                                   "said_on": "javascript:alert(1)"}])
    assert "javascript" not in quoted and "(a page read)" in quoted       # only a web address becomes a link
    assert not text_errors(re.sub(r"<[^>]+>", " ", quoted), Rules())
    assert render._rival_words([{"name": "x", "said": ""}]) == ""


# ------------------------------------------------------------ the goal's own currency
def _goal(typed, recorded, country):
    sign = {"USD": "$", "GBP": "£"}[typed]
    quantities = [{"kind": "goal_sales", "amount": 90000, "currency": typed, "period": "year",
                   "said": f"{sign}90,000 in sales in the first year"},
                  {"kind": "price", "amount": 9, "currency": typed, "per": "basket", "said": f"{sign}9 per basket"}]
    facts = {"success_target": f"{sign}90,000 in sales in the first year", "business_model": f"We charge about {sign}9 per basket."}
    reach = {"ways": [{"moves": "customer", "where": "point", "names": ["Halden"], "km": 3, "source": "ticked",
                       "buyers": "public"}], "currency": recorded, "country": country}
    return {"prep": {"venture": {"customer_inputs": {"description": "", "intake": {
        "facts": facts, "quantities": quantities, "reach": reach}}}}}


def test_a_goal_in_one_currency_is_not_set_against_a_market_in_another():
    takings = [{"kind": "seller_takings", "value": 300000, "yearly": 300000, "name": "takings", "unit": "GBP", "year": 2024}]
    same = share.build(_goal("GBP", "GBP", "GB"), market=2_000_000.0, currency="GBP", figures=takings)
    assert same["goal"]["of_market"] == pytest.approx(0.045) and same["outside"]["goal_against"] == pytest.approx(0.3)
    other = share.build(_goal("USD", "GBP", "GB"), market=2_000_000.0, currency="GBP", figures=takings)
    assert other["goal"]["in"] == "USD" and other["goal"]["of_market"] is None
    assert other["outside"]["goal_against"] is None and other["goal"]["units"] == 10000   # the count of sales stands
    share.validate(other)
    said = " ".join(share.lines(other, "GBP"))
    assert ("The goal is stated in US dollars ($) and the market's figures are in British pounds (£), so the "
            "goal's money is not set against them.") in said
    assert "% of" not in said and "The goal is about" not in said and "$90,000" in said
    # A sign several currencies share is the market's own when it can be.
    shared = share.build(_goal("USD", "CAD", "CA"), market=2_000_000.0, currency="CAD", figures=takings)
    assert "in" not in shared["goal"] and shared["goal"]["of_market"] == pytest.approx(0.045)
    # A goal in money alone, with no price, says the same; and a sign of several
    # currencies, none of them the market's, is not given a name it may not have.
    bare = _goal("USD", "GBP", "GB")
    intake_ = bare["prep"]["venture"]["customer_inputs"]["intake"]
    intake_["quantities"] = intake_["quantities"][:1]
    intake_["facts"]["business_model"] = "Sold by the basket."
    alone = share.build(bare, market=2_000_000.0, currency="GBP", figures=takings)
    said = " ".join(share.lines(alone, "GBP"))
    assert alone["goal"]["units"] is None and alone["goal"]["of_market"] is None
    assert "The goal is stated in US dollars ($) and the market's figures are in British pounds (£)" in said
    assert share._currencies_differ({"in": share.OTHER}, "GBP").startswith("The goal is stated in another currency and")
    # With no currency handed over nothing is checked, as before.
    assert "in" not in share.build(_goal("USD", "GBP", "GB"), market=2_000_000.0, figures=takings)["goal"]


# --------------------------------------------------------- a country, however it is written
GB = [{"longText": "Ludlow", "shortText": "Ludlow", "types": ["postal_town"]},
      {"longText": "Shropshire", "shortText": "Shropshire", "types": ["administrative_area_level_2"]},
      {"longText": "England", "shortText": "England", "types": ["administrative_area_level_1"]},
      {"longText": "United Kingdom", "shortText": "GB", "types": ["country", "political"]}]
US = [{"longText": "Halden", "shortText": "Halden", "types": ["locality"]},
      {"longText": "Ohio", "shortText": "OH", "types": ["administrative_area_level_1"]},
      {"longText": "United States", "shortText": "US", "types": ["country", "political"]}]


def test_a_country_is_known_by_the_names_the_standard_gives_it():
    for within in ("UK", "Shropshire, UK", "Ludlow, Shropshire, United Kingdom", "Shropshire GBR", "England, UK"):
        assert service_area._lies_in(within, GB), within
    for within in ("USA", "Halden, Ohio, USA", "OH, USA", "Ohio, United States"):
        assert service_area._lies_in(within, US), within
    # Another country's name is still another country, and a part that is no area is refused.
    for within, parts in (("Shropshire, USA", GB), ("Ohio, UK", US), ("Shropshire, Europe", GB), ("USA", GB)):
        assert not service_area._lies_in(within, parts), within
    # Only the country's own row gives its other names: a town called by a code is not a country.
    assert not service_area._lies_in("UK", [{"longText": "Halden", "shortText": "GB", "types": ["locality"]}])
    assert service_area._country_names("") == frozenset() and service_area._country_names("zzz") == frozenset()


# ------------------------------------------------------------ what a page's links are
def test_a_file_the_page_loads_is_not_one_of_its_links(monkeypatch):
    html = ('<html><link href="/wp-content/cache/menucart-main.min.css"><a href="/prices">p</a>'
            '<a href="/menu.html">m</a><a href="/img/menu.png">i</a><a href="/app.js?v=3">j</a>'
            '<a href="/shop/tea-v2.0">t</a><a href="/feed.xml">f</a><a href="/plans.php?x=1">q</a>'
            '<a href="/pricing.v2">v</a><a href="/team/dr.smith">d</a><a href="/prices.pdf">l</a></html>')
    _served(monkeypatch, _Page(html))
    links = open_tools.read_page("https://halden.example/")
    # An ending the standard table of file kinds does not know is a page; a PDF is a file
    # this reader cannot read.
    assert links.payload["links"] == ["https://halden.example/prices", "https://halden.example/menu.html",
                                      "https://halden.example/shop/tea-v2.0", "https://halden.example/plans.php?x=1",
                                      "https://halden.example/pricing.v2", "https://halden.example/team/dr.smith"]
    assert pricing_pages.price_link(links.payload["links"]).endswith(("/prices", "/pricing.v2"))   # never the stylesheet
    assert "landed" not in links.payload


def test_a_page_says_where_its_address_led_when_that_is_another_page(monkeypatch):
    def served(final):
        page = _Page("<html><p>Tea $5</p><a href='/more'>m</a></html>")
        page.url = final
        _served(monkeypatch, page)
        return open_tools.read_page("https://www.halden.example/products/tea-club?variant=7").payload

    moved = served("https://www.halden.example.us/collections/tea?variant=7")
    assert moved["landed"] == "https://www.halden.example.us/collections/tea?variant=7"
    assert moved["url"] == "https://www.halden.example/products/tea-club?variant=7"
    assert moved["links"] == ["https://www.halden.example.us/more"]          # its links are where it landed
    assert served("https://www.halden.example/")["landed"] == "https://www.halden.example/"   # the product is gone
    for same in ("https://halden.example/products/tea-club/", "https://www.halden.example/products/Tea-Club?x=1",
                 None, "", "about:blank"):
        assert "landed" not in served(same), same


def test_pricing_tells_the_reader_when_a_rivals_address_led_elsewhere():
    import json
    from tools.registry import Evidence

    def tool(payloads):
        def fn(**args):
            return Evidence(source="read_page", category="scrape", count=1, payload=payloads[args["url"]])
        return type("T", (), {"fn": staticmethod(fn)})()

    asked = "https://haldentea.example/products/tea-club"
    pages = {asked: {"url": asked, "content": "Loose tea from $5.99", "links": [],
                     "landed": "https://haldentea.example.us/collections/tea"},
             "https://haldentea.example/pricing": {"url": "x", "content": "No prices here", "links": []}}
    registry = {"read_page": tool(pages), "web_search": tool({})}
    brief = {"venture": {"product": "tea"}, "competitors": [{"name": "Halden Tea", "url": asked}]}
    result = pricing_pages.gather("g", context=json.dumps(brief), registry=registry)
    notes = [s.error for s in result.steps if s.tool == "pricing_lookup"]
    assert any("led to another page (https://haldentea.example.us/collections/tea)" in n for n in notes), notes
    assert any(e.payload.get("competitor") == "Halden Tea" for e in result.evidence)       # what was read is kept


# ------------------------------------------------------- a cut-off answer, asked once
def test_a_caller_that_gives_more_room_itself_is_not_asked_again_at_the_same_room(monkeypatch):
    sent = []

    def chain(system, user, max_tokens, tier):
        sent.append(max_tokens)
        return '{"a": "cut off'

    monkeypatch.setattr(llm, "_chain_text", chain)
    monkeypatch.setenv("LLM_CACHE_BYPASS", "1")
    out = llm.call_json("s", "u", max_tokens=4000, max_retries=0, reask_cut_off=False)
    assert sent == [4000] and out["_parse_error"].startswith("invalid after 1 attempt(s): " + llm.TRUNCATED)
    sent.clear()
    with pytest.raises(base.AnalysisError):
        base.call_model("s", {}, max_tokens=4000)
    assert sent == [4000, 8000]                                         # once at each size, never twice at one


# ------------------------------------------------------- what the trade judge is shown
def test_the_trade_judge_sees_every_kind_the_map_gives_a_place_and_its_web_address():
    from packs.market_research_next.analysis import competitor_count as cc

    payload = {"places": [{"displayName": {"text": "Halden Paws"}, "primaryType": "store",
                           "types": ["store", "pet_store", "pet_care", "point_of_interest", "establishment"],
                           "websiteUri": "https://www.haldenpaws.example/grooming?x=1"},
                          {"displayName": {"text": "Marlow Yard"}}]}
    places, _ = cc.parse_places(payload)
    assert places[0]["types"] == ["store", "pet_store", "pet_care", "point_of_interest", "establishment"]
    assert places[1]["types"] == []
    seen = {}

    def model(system, user, **kwargs):
        import json
        seen.update(json.loads(user), system=system)
        return {"places": []}

    cc.in_trade("dog grooming salon", places, model)
    assert seen["places"] == [
        {"n": 1, "name": "Halden Paws", "kinds": ["store", "pet store", "pet care", "point of interest", "establishment"],
         "website": "haldenpaws.example"},
        {"n": 2, "name": "Marlow Yard", "kinds": ["none given"]}]
    assert "the kinds the map gives it and its web address" in seen["system"]
    assert "places.types" in cc.FIELD_MASK


# ------------------------------------------------------- every lead is read, by code
def test_every_seller_the_search_found_is_opened_whatever_the_researcher_chose():
    from packs.market_research_next import research
    from tools.registry import Evidence
    from treadle.execution_limits import BudgetExceeded
    from treadle.harness.agent import AgentResult

    def page(url):
        return Evidence(source="read_page", category="scrape", count=1, payload={"url": url, "content": "Tea by post"})

    read = []

    class Reader:
        @staticmethod
        def fn(url):
            read.append(url)
            if "broken" in url:
                return Evidence.empty("read_page", "scrape", error="page answered 404")
            if "raises" in url:
                raise RuntimeError("boom")
            return page(url)

    leads = [{"title": "One", "url": "https://one.example/"}, {"title": "Two", "url": "https://two.example/shop"},
             {"title": "Broken", "url": "https://broken.example/"}, {"title": "Raises", "url": "https://raises.example/"},
             {"title": "Two again", "url": "https://two.example/shop/"}, {"title": "", "url": None}]
    result = AgentResult(goal="g", answer="a", evidence=[page("https://one.example")])
    research._read_leads(result, leads, {"read_page": Reader})
    assert read == ["https://two.example/shop", "https://broken.example/", "https://raises.example/"]
    assert [e.payload["url"] for e in result.evidence] == ["https://one.example", "https://two.example/shop"]

    # The task's own limit on outside calls ends the reading and is nobody's failure.
    class Spent:
        @staticmethod
        def fn(url):
            raise BudgetExceeded("tool calls")

    later = AgentResult(goal="g", answer="a")
    research._read_leads(later, leads, {"read_page": Spent})
    assert later.evidence == []
    # And the reading never spends the task's last outside calls: a charge past the limit
    # fails everything after it (found in review, 2026-12-09).
    from treadle import execution_limits as limits

    read.clear()
    import time

    with limits.activate_budget(model_calls=5, tool_calls=4, deadline=time.monotonic() + 60):
        some = AgentResult(goal="g", answer="a")
        research._read_leads(some, leads, {"read_page": Reader})
        assert len(read) == 2 and limits.tool_calls_left() == 2
        limits.check_budget()                                          # the task is not failed
    research._read_leads(None, leads, {"read_page": Reader})             # no result: nothing to add to


# ------------------------------------------- the name the map returns, and the wrong town
def _answer(*places):
    from test_treadle_service_area import _place

    return {"places": [_place(*p)["places"][0] for p in places]}


SHIRE = ("Shropshire", "Shropshire", ["administrative_area_level_2"])
TOWN = ["locality", "political"]


def _find(monkeypatch, answer, place, **kwargs):
    sent = []
    monkeypatch.setattr(service_area.base, "http_json",
                        lambda method, url, *, json_body, **_: sent.append(json_body) or answer)
    return service_area.find(place, env={"GOOGLE_MAPS_API_KEY": "k"}, **kwargs), sent


def test_the_map_says_when_its_answer_does_not_carry_the_name_asked_for(monkeypatch):
    ludlow = ("Ludlow", "Ludlow, UK", 52.37, -2.72, "GB", TOWN, SHIRE)
    found, sent = _find(monkeypatch, _answer(ludlow), "Ludlow", country="GB")
    assert "named" not in found and "others" not in found and sent[0]["pageSize"] == 3
    # A made-up name given with a real county is matched to something in the county.
    market = ("Castle Square Market", "Castle Sq, Ludlow SY8 1AX, UK", 52.37, -2.72, "GB", ["market"], SHIRE)
    made_up, _ = _find(monkeypatch, _answer(market), "Halden Green", within="Shropshire", country="GB")
    assert made_up["named"] is False and made_up["found"] == "Castle Sq, Ludlow SY8 1AX, UK"
    # The name may be in the area the answer lies in, or written with other marks or case.
    for asked in ("ludlow", "Castle Square, Ludlow", "Castle Sq. Market"):
        assert "named" not in _find(monkeypatch, _answer(market), asked, within="Shropshire")[0], asked


def test_the_map_says_when_it_knows_other_places_of_the_name(monkeypatch):
    first = ("Halden", "Halden, Kent, UK", 51.1, 0.7, "GB", TOWN, ("Kent", "Kent", ["administrative_area_level_2"]))
    second = ("Halden", "Halden, Shropshire, UK", 52.6, -2.7, "GB", TOWN, SHIRE)
    abroad = ("Halden", "Halden, Norway", 59.1, 11.4, "NO", TOWN)
    other_name = ("Marlow", "Marlow, UK", 51.57, -0.77, "GB", TOWN)
    shop = ("Halden Bakery", "1 High St, Halden, Kent, UK", 51.1, 0.7, "GB", ["bakery"])
    found, _ = _find(monkeypatch, _answer(first, second, abroad), "Halden", country="GB")
    assert found["found"] == "Halden, Kent, GB" and found["others"] == ["Halden, Shropshire, GB"]   # the other country's is not one
    # A county settles it; so does a second answer that is another name, or a business where an area is asked for.
    assert "others" not in _find(monkeypatch, _answer(first, second), "Halden", within="Kent", country="GB")[0]
    assert "others" not in _find(monkeypatch, _answer(first, other_name), "Halden", country="GB")[0]
    assert "others" not in _find(monkeypatch, _answer(first, shop), "Halden", country="GB", area=True)[0]
    # The same town listed twice (its centre lies inside it) is one place.
    boxed = _answer(first, ("Halden", "Halden town centre, Kent, UK", 51.11, 0.71, "GB", TOWN))
    boxed["places"][0]["viewport"] = {"low": {"latitude": 51.0, "longitude": 0.6}, "high": {"latitude": 51.2, "longitude": 0.8}}
    assert "others" not in _find(monkeypatch, boxed, "Halden", country="GB")[0]
    # The first answer still decides whether there is a place at all.
    assert _find(monkeypatch, _answer(abroad, first), "Halden", country="GB")[0] is None


def test_a_town_is_shown_with_the_county_and_country_the_map_puts_it_in():
    # The shape of the map's own answer for a town several towns share the name of: its
    # address is the bare name, and the areas it lies in are what tell it from the others.
    parts = [{"longText": "Halden", "shortText": "Halden", "types": ["locality", "political"]},
             {"longText": "Halden", "shortText": "Halden", "types": ["administrative_area_level_2", "political"]},
             {"longText": "Westland", "shortText": "Westland", "types": ["administrative_area_level_1", "political"]},
             {"longText": "United Kingdom", "shortText": "GB", "types": ["country", "political"]}]
    town = {"displayName": {"text": "Halden"}, "formattedAddress": "Halden"}
    assert service_area._called(town, parts, True) == "Halden, Westland, United Kingdom"
    # A business or a venue keeps the address that places it; with nothing known, the name.
    shop = {"displayName": {"text": "Halden Bakery"}, "formattedAddress": "1 High St, Halden HA1 2BC, UK"}
    assert service_area._called(shop, parts, False) == "1 High St, Halden HA1 2BC, UK"
    assert service_area._called(town, [], True) == "Halden" and service_area._called({}, [], True) == ""


def _survey(read=None):
    import intake
    from test_treadle_survey_reach import READ, Model, _session

    session = _session()
    intake.read_reach(session, model=Model(read or READ))
    return intake, session


def test_the_founder_is_asked_about_a_place_the_map_is_not_sure_of_and_leaving_it_is_the_answer(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBS_DB_PATH", str(tmp_path / "survey.sqlite"))
    intake, session = _survey()
    answers = {"Ludlow": {"lat": 52.37, "lng": -2.72, "found": "Ludlow Road, Halden, UK", "named": True,
                          "others": ["Ludlow, Shropshire, UK", "Ludlow, Kent, UK", "Ludlow, Fife, UK"]},
               "Halden Green": {"lat": 52.4, "lng": -2.7, "found": "Castle Sq, Ludlow SY8 1AX, UK", "named": False}}
    calls = []

    def find(place, **kwargs):
        calls.append(place)
        return {"name": place, **answers[place]}

    intake.place_reach(session, find=find)
    (asked,) = intake.reach_payload(session)["questions"]
    assert asked["key"] == "reach" and asked["places"] == ["Ludlow|"]
    assert ('The map knows more than one "Ludlow". The report will look round "Ludlow Road, Halden, UK"; the map also '
            'has "Ludlow, Shropshire, UK" and "Ludlow, Kent, UK". If the first is the place, leave it as it is.') in asked["ask"]
    # Saved as it stands, it is the place the founder meant: not asked again, and not looked up again.
    ways = intake.reach_payload(session)["ways"]
    shown = intake.set_reach(session, [w for w in ways if w.get("where")])
    intake.place_reach(session, find=find)
    assert not [q for q in shown["questions"] if q.get("places")] and calls == ["Ludlow"]
    assert not [q for q in intake.reach_payload(session)["questions"] if q.get("places")]
    # A name changed to one the map matches to something else is asked about in its turn.
    place = {"moves": "customer", "where": "point", "names": ["Halden Green"], "within": "Shropshire", "km": 5}
    intake.set_reach(session, [place])
    intake.place_reach(session, find=find)
    (asked,) = intake.reach_payload(session)["questions"]
    assert asked["places"] == ["Halden Green|Shropshire"]
    assert ('The nearest the map has to "Halden Green" is "Castle Sq, Ludlow SY8 1AX, UK", which does not have that '
            "name.") in asked["ask"]
    # A name held to nothing but a country is asked about once, with where the map puts it:
    # the map gives one town for a name several towns carry.
    town = {"moves": "customer", "where": "point", "names": ["Marlow"], "km": 5}
    answers["Marlow"] = {"lat": 51.57, "lng": -0.77, "found": "Marlow, Westshire, England, United Kingdom"}
    intake.set_reach(session, [town])
    intake.place_reach(session, find=find)
    (asked,) = intake.reach_payload(session)["questions"]
    assert asked["ask"] == ('The map puts "Marlow" at "Marlow, Westshire, England, United Kingdom". If that is the '
                            "place, leave it as it is. If not, add the town or county it is in.")
    assert not intake.set_reach(session, [town])["questions"]
    # With the county given and the place found inside it, there is nothing to ask.
    answers["Marlow"] = {**answers["Marlow"], "found": "Marlow, Eastshire, England, United Kingdom"}
    intake.set_reach(session, [{**town, "within": "Eastshire"}])
    intake.place_reach(session, find=find)
    assert not intake.reach_payload(session)["questions"]
    # A save made before the question was shown is not an answer to it.
    fresh_intake, fresh = _survey()
    fresh_intake.set_reach(fresh, [place])
    fresh_intake.place_reach(fresh, find=find)
    assert [q.get("places") for q in fresh_intake.reach_payload(fresh)["questions"]] == [["Halden Green|Shropshire"]]
    assert "—" not in asked["ask"]


def test_the_country_the_map_found_the_places_in_is_offered_and_the_founder_confirms_it(tmp_path, monkeypatch):
    from test_treadle_survey_reach import READ

    monkeypatch.setenv("JOBS_DB_PATH", str(tmp_path / "survey.sqlite"))
    way = {**READ["ways"][0], "within": "Shropshire"}
    intake, session = _survey({**READ, "ways": [way], "currency": None, "country": None})
    intake.place_reach(session, find=lambda place, **kw: {"name": place, "lat": 52.37, "lng": -2.72,
                                                          "found": "Ludlow, UK", "country": "GB"})
    shown = intake.reach_payload(session)
    (asked,) = shown["questions"]
    assert asked["key"] == "money" and "The map puts the places named in United Kingdom" in asked["ask"]
    assert shown["money"] == {"currency": None, "country": None, "read": "", "found": "GB", "found_currency": "GBP"}
    assert "country" not in intake.intake_record(session)["reach"] or not intake.intake_record(session)["reach"]["country"]
    # It is the record only once the founder saves it.
    after = intake.set_reach_money(session, country="GB", currency="GBP")
    assert not after["questions"] and "found" not in after["money"]
    assert intake.intake_record(session)["reach"]["country"] == "GB"
    # Places in two countries, or none found, offer nothing.
    intake, two = _survey({**READ, "ways": [{**way, "names": ["Ludlow", "Halden"]}], "currency": None, "country": None})
    intake.place_reach(two, find=lambda place, **kw: {"name": place, "lat": 1.0, "lng": 1.0, "found": place,
                                                      "country": "GB" if place == "Ludlow" else "IE"})
    assert "found" not in intake.reach_payload(two)["money"]
    assert "Which country is the business in" in intake.reach_payload(two)["questions"][-1]["ask"]
    # The page fills the lists in from it.
    script = open("web/survey.js").read()
    assert "money.country || money.found" in script and "money.found_currency" in script


# ----------------------------------------------- a figure from a page of unknown standing
def test_a_market_figure_from_a_page_of_unknown_standing_is_used_and_said_to_be_so():
    from packs.market_research_next.analysis import sizing

    def figure(kind, name, url):
        return {"kind": kind, "name": name, "value": 0.4, "citation": {"url": url}}

    said = sizing.unknown_sources([
        figure("serviceable_share", "Share of households with a dog", "https://www.haldenpetnews.example/stats"),
        figure("serviceable_share", "Share of households with a dog", "https://www.haldenpetnews.example/stats"),
        figure("market_value", "Pet care market", "https://www.ons.gov.uk/x"),          # official: nothing to say
        figure("market_value", "Pet care market", "https://www.statista.com/x"),        # a research house
        figure("customer_count", "Households nearby", "https://www.haldenpetnews.example/y"),   # not what the market is sized from
        figure("growth_rate", "Growth", "")])
    assert said == [
        'The figure "Share of households with a dog" comes from a web page whose standing is not known '
        "(haldenpetnews.example): not official statistics, a named research house or a news report. The sizes "
        "built on it are only as sound as that page.",
        'The figure "Growth" comes from a web page whose standing is not known: not official statistics, a named '
        "research house or a news report. The sizes built on it are only as sound as that page."]
    # A storefront is still refused outright, as before.
    refused, why = sizing.read_figure({"kind": "market_value", "name": "Tea market", "value": 5e9, "unit": "USD per year",
                                       "year": 2025, "geography": "UK", "source_title": "t",
                                       "source_url": "https://www.grandviewresearch.example.marketdataforecast.com/x",
                                       "retrieved_at": "2026-12-01"}, "GBP")
    assert refused is None and "storefront" in why
