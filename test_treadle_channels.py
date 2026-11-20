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


def context(**facts):
    return {"prep": {"venture": {"customer_inputs": {"intake": {"facts": facts}}}}}


@pytest.mark.parametrize("said,channel", [
    ("In person.", "in_person"), ("in person only, at the customer's door", "in_person"),
    ("Online.", "online"), ("All online, we ship nationwide", "online"),
    ("Both. Booking online, pick-up in person.", "both"), ("A mix of both", "both"),
    ("", None)])
def test_the_venture_channel_is_read_from_the_founders_answer(said, channel):
    assert channels.venture_channel(context(delivery_mode=said)) == channel


def test_an_in_person_venture_with_no_online_rival_is_sent_back():
    rivals = [{"name": "Shop A", "kind": "direct", "channel": "in_person"}]
    told = channels.missing(context(delivery_mode="In person."), rivals)
    assert told and "online" in told
    rivals.append({"name": "Post Co", "kind": "indirect", "channel": "online"})
    assert channels.missing(context(delivery_mode="In person."), rivals) is None


def test_an_online_or_mixed_venture_is_not_held_to_it():
    rivals = [{"name": "Web Co", "kind": "direct", "channel": "online"}]
    assert channels.missing(context(delivery_mode="Online."), rivals) is None
    assert channels.missing(context(delivery_mode="Both."), []) is None


def test_the_landscape_contract_asks_each_rival_for_its_channel():
    row = research.METRICS_CONTRACTS["competitive_landscape"]["competitors"][0]
    assert "channel" in row and "online" in row["channel"]


def test_the_planner_is_told_to_brief_the_other_channel():
    said = prep._system_prompt()
    assert "competitive_landscape" in said and "different channel" in said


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
                                 "customer_inputs": {"intake": {"facts": {
                                     "delivery_mode": mode, "business_model": price}}}}}}


def test_an_in_person_venture_gets_online_leads_and_the_country_in_the_search(monkeypatch):
    import treadle.execution_limits as limits
    monkeypatch.setattr(limits, "charge_tool_call", lambda: None)
    search = _Search(payload=_HITS)
    found = channels.leads(_venture("In person."), registry=search)
    assert len(found) == channels.LEADS and found[0]["url"].startswith("https://seller0")
    assert search.queries and search.queries[0].endswith("refill shop online UK")


def test_an_online_venture_and_a_failed_search_give_no_leads(monkeypatch):
    import treadle.execution_limits as limits
    monkeypatch.setattr(limits, "charge_tool_call", lambda: None)
    assert channels.leads(_venture("Online."), registry=_Search(payload=_HITS)) == []
    assert channels.leads(_venture("In person."), registry=_Search(error="blocked")) == []


# --- 2026-11-19 end-to-end check: a skipped channel question and a bracketed location
def test_a_local_venture_that_never_said_how_it_sells_is_in_person():
    ctx = {"prep": {"venture": {"attributes": {"geography": {
        "value": "Clifton, Bristol (hotel pool venue; the catchment area is not defined)",
        "basis": "inferred"}}}}}
    assert channels.venture_channel(ctx) == channels.IN_PERSON


def test_a_venture_with_no_place_and_no_channel_stays_unknown():
    assert channels.venture_channel(context()) is None


def test_the_planners_bracketed_remark_is_not_part_of_the_place():
    from packs.market_research_next.analysis import competitor_count
    ctx = {"prep": {"venture": {"attributes": {"geography": {
        "value": "Clifton, Bristol (hotel pool venue; the catchment area is not defined)",
        "basis": "inferred"}}}}}
    assert competitor_count.location_phrase(ctx) == "Clifton, Bristol"


def test_software_with_a_region_and_no_channel_answer_is_not_called_local():
    ctx = {"prep": {"venture": {"attributes": {
        "geography": {"value": "Ontario", "basis": "inferred"},
        "product": {"value": "AI dental receptionist", "basis": "inferred"}}}}}
    assert channels.venture_channel(ctx) is None
