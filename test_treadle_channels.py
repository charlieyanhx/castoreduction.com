"""Rivals in the channel the venture does not use (2026-11-19).

A tester's in-person refill shop was compared only with shops on its street and the
supermarkets: the planner briefed the landscape from the founder's own list, the Places
search is local by design, and nothing asked about sellers that deliver or ship. Every
in-person venture in the audit got only same-street rivals.
"""
from __future__ import annotations

import pytest

from packs.market_research_next import prep, research
from packs.market_research_next.analysis import channels, pricing


#: How each made-up venture reaches customers, as the survey's typed record has it
#: (reach.py). The channel was read from the delivery answer by lists of words until
#: 2026-12-08; the answers are kept in the fixtures to show they are no longer what decides.
SHOP = [{"moves": "customer", "where": "point", "names": ["Canton, Cardiff"], "source": "ticked"}]
POSTED = [{"moves": "goods", "where": "country", "names": ["UK"], "source": "ticked"}]
REACH = {"In person.": SHOP, "Online.": POSTED, "Both.": SHOP + POSTED}


def context(**facts):
    ways = REACH.get(facts.get("delivery_mode"))
    intake = {"facts": facts, **({"reach": {"ways": ways}} if ways else {})}
    return {"prep": {"venture": {"customer_inputs": {"intake": intake}}}}


@pytest.mark.parametrize("ways,channel", [(SHOP, "in_person"), (POSTED, "online"), (SHOP + POSTED, "both")])
def test_the_venture_channel_is_the_surveys_record(ways, channel):
    ctx = {"prep": {"venture": {"customer_inputs": {"intake": {"facts": {}, "reach": {"ways": ways}}}}}}
    assert channels.venture_channel(ctx) == channel


def test_the_delivery_answer_alone_decides_nothing():
    # "at the customer's door" and "we ship nationwide" each matched a list of words.
    for said in ("in person only, at the customer's door", "All online, we ship nationwide", "A mix of both", ""):
        assert channels.venture_channel(context(delivery_mode=said)) is None


def test_an_in_person_venture_with_no_online_rival_is_sent_back():
    rivals = [{"name": "Shop A", "kind": "direct", "channel": "in_person"}]
    told = channels.missing(context(delivery_mode="In person."), rivals)
    assert told and "online" in told
    rivals.append({"name": "Post Co", "kind": "indirect", "channel": "online"})
    assert channels.missing(context(delivery_mode="In person."), rivals) is None


def test_an_online_venture_is_held_to_a_rival_that_sells_its_own_way():
    # Nothing was checked for a venture nobody travels for, so one compared only with the
    # shops near its founder went through (2026-12-08). It is not made to list a shop.
    rivals = [{"name": "Web Co", "kind": "direct", "channel": "online"}]
    assert channels.missing(context(delivery_mode="Online."), rivals) is None
    assert "online" in channels.missing(context(delivery_mode="Online."), [{"channel": "in_person"}])
    assert channels.missing(context(delivery_mode="Both."), rivals).count("no rival listed") == 1
    assert channels.missing(context(delivery_mode="Both."), []).count("no rival listed") == 2


def test_the_landscape_contract_asks_each_rival_for_its_channel():
    row = research.METRICS_CONTRACTS["competitive_landscape"]["competitors"][0]
    assert "channel" in row and "online" in row["channel"]


def test_the_planner_is_told_to_brief_the_other_channel():
    said = prep._system_prompt()
    assert "competitive_landscape" in said and "different channel" in said
    # 2026-12-08: it also told an online venture to look for "the local or in-person ways
    # customers get the same thing", and those came back as its rivals.
    assert "the way the venture sells" in said and "must not make local or in-person sellers" in said


def test_the_section_check_sends_a_local_only_landscape_back_once():
    section = {"narrative": "x", "findings": [], "assumptions": [], "uncertainties": [],
               "metrics": {"competitors": [{"name": "Shop A", "kind": "direct",
                                            "channel": "in_person"}]}}
    problem = research._section_problem("competitive_landscape", section,
                                        context(delivery_mode="In person."))
    assert problem and "online" in problem


def test_pricing_keeps_a_place_for_an_online_rival():
    listed = [{"name": f"Shop {i}", "kind": "direct", "url": None, "channel": "in_person"}
              for i in range(6)] + [{"name": "Post Co", "kind": "indirect", "url": None,
                                     "channel": "online"}]
    picked = pricing._select({"metrics": {"competitors": listed}})
    assert "Post Co" in [c["name"] for c in picked]


class _Search:
    def __init__(self, payload=None, error=None):
        self.payload, self.error, self.queries = payload, error, []

    def __getitem__(self, name):
        assert name == "web_search"
        return self

    def fn(self, query):
        from types import SimpleNamespace
        self.queries.append(query)
        return SimpleNamespace(payload=self.payload, error=self.error)


_HITS = [{"url": f"https://seller{i}.example/", "title": f"Seller {i}", "snippet": ""}
         for i in range(9)]


def _venture(mode, price="£12 a basket"):
    return {"prep": {"venture": {"attributes": {"product": {"value": "refill shop",
                                                            "basis": "customer_stated"}},
                                 "customer_inputs": {"intake": {"reach": {"ways": REACH[mode], "country": "GB"}, "facts": {
                                     "delivery_mode": mode, "business_model": price}}}}}}


def test_an_in_person_venture_gets_online_leads_and_the_country_in_the_search(monkeypatch):
    import treadle.execution_limits as limits
    monkeypatch.setattr(limits, "charge_tool_call", lambda: None)
    search = _Search(payload=_HITS)
    found = channels.leads(_venture("In person."), registry=search)
    assert len(found) == channels.LEADS and found[0]["url"].startswith("https://seller0")
    assert search.queries == ["refill shop online United Kingdom"]


def test_an_online_venture_gets_leads_and_a_failed_search_gives_none(monkeypatch):
    import treadle.execution_limits as limits
    monkeypatch.setattr(limits, "charge_tool_call", lambda: None)
    # An online venture got none: its own rivals were never searched for (2026-12-08).
    assert len(channels.leads(_venture("Online."), registry=_Search(payload=_HITS))) == channels.LEADS
    assert channels.leads(_venture("In person."), registry=_Search(error="blocked")) == []
    assert channels.leads(context(), registry=_Search(payload=_HITS)) == []      # no record: no search


# --- 2026-12-08: with no record, nothing is supposed
def test_a_venture_whose_survey_does_not_say_how_it_sells_is_not_supposed_to_be_local():
    # A place named and nothing "online" about it was called in person, and software with a
    # region named was excepted by a second list of words. Neither is guessed now: the
    # survey asks (reach.questions), and until it is answered the channel is not known.
    for attributes in ({"geography": {"value": "Clifton, Bristol", "basis": "inferred"}},
                       {"geography": {"value": "Ontario", "basis": "inferred"},
                        "product": {"value": "AI dental receptionist", "basis": "inferred"}}):
        assert channels.venture_channel({"prep": {"venture": {"attributes": attributes}}}) is None
    assert channels.venture_channel(context()) is None
