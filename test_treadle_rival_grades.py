"""How close a rival is, worked out in code (2026-12-08, step 5).

The landscape gave each rival one word, "direct" or "indirect", that nothing defined: not
the output contract, the writer's instructions or the planner's. On the stored reports the
same rival got both words from two runs of the same answers 8 times in 23, a row of local
sellers of one service was "indirect" in one report and "direct" in the next, and every
reader ranked on the word.

Now the writer answers three questions about each rival, with words copied from what the
research read; code measures how the rival is reached; and the label follows from the
four. Every business, place and figure below is made up.
"""
from __future__ import annotations

import pytest

from packs.market_research_next.analysis import rivals

SHOP = [{"moves": "customer", "where": "point", "names": ["Marlow Cross"], "source": "ticked"}]
POSTED = [{"moves": "goods", "where": "country", "names": ["UK"], "source": "ticked"}]

PAGE = "https://haldenrefills.example/about"
PAGES = {PAGE: "Halden Refills sells washing-up liquid and laundry liquid by weight to households "
               "who bring their own bottles."}


def judged(name="Halden Refills", need="same", offer="same", buyers="same", channel="in_person",
           quote="sells washing-up liquid and laundry liquid by weight", url=PAGE, **more):
    return {"name": name, "url": "https://haldenrefills.example", "channel": channel, "need": need,
            "offer": offer, "buyers": buyers, "why": "It sells refills by weight to households.",
            "quote": quote, "quote_url": url, **more}


def context(listed, ways=SHOP, places=None, facts=None):
    intake = {"facts": facts or {}, **({"reach": {"ways": ways}} if ways else {})}
    ctx = {"prep": {"venture": {"customer_inputs": {"intake": intake}}},
           "competitive_landscape": {"metrics": {"competitors": listed}}}
    if places is not None:
        ctx["competitor_count"] = {"data": {"available": True, **places}}
    return ctx


def kept(entry, pages=PAGES, words=None, other=""):
    return rivals.grounded(entry, pages=pages, words=words or {}, other=other)


def one(ctx):
    (rival,) = rivals.graded(ctx)
    return rival


# --------------------------------------------------------------------------- the label
@pytest.mark.parametrize("need,offer,buyers,access,label", [
    ("same", "same", "same", "same", "direct"),
    ("same", "similar", "same", "same", "direct"),
    ("same", "same", "same", "unknown", "direct"),          # access demotes only when measured
    ("same", "same", "same", "different", "close"),         # the same refills, by post
    ("same", "same", "some", "same", "close"),
    ("partly", "similar", "same", "same", "close"),
    ("same", "different", "same", "same", "substitute"),    # bottled cleaner off a shelf
    ("partly", "different", "some", "different", "substitute"),
    ("same", "none", "same", "same", "status_quo"),         # doing it themselves
    ("different", "same", "same", "same", "not_a_competitor"),
    ("same", "same", "different", "same", "not_a_competitor"),
    ("same", "none", "different", "same", "status_quo"),
])
def test_the_label_follows_from_the_four_answers(need, offer, buyers, access, label):
    assert rivals.label(need, offer, buyers, access) == label


@pytest.mark.parametrize("missing", ["need", "offer", "buyers"])
def test_a_rival_with_an_answer_missing_is_not_graded(missing):
    answers = {"need": "same", "offer": "same", "buyers": "same", missing: None}
    assert rivals.label(answers["need"], answers["offer"], answers["buyers"], "same") == "ungraded"


def test_every_label_has_words_a_founder_reads():
    assert set(rivals.WORDS) == set(rivals.LABELS)
    assert all("_" not in words for words in rivals.WORDS.values())


def test_nothing_the_grid_says_is_in_the_second_person():
    # The report speaks of the business, never to "you": print refuses a page that does
    # (found by printing a graded report, 2026-12-08).
    import re

    words = {"status_quo": "Plenty of people just mix their own from vinegar and soda."}
    places = {"competitors": [{"name": "Counted Co", "km": 0.9}], "beyond": [{"name": "Far Co", "km": 14.3}]}
    listed = [kept(judged()), kept(judged(name="Posted Refills Co", channel="online")),
              kept(judged(name="Some Co", buyers="some")), kept(judged(name="Part Co", need="partly")),
              kept(judged(name="Far Co")), kept(judged(name="Counted Co", need="different")),
              kept(judged(name="Shelf Cleaner Ltd", offer="different")),
              kept(judged(name="Other Buyers Co", buyers="different")),
              kept(judged(name="Bottle Parts Direct", need="different")),
              kept(judged(name="Unread Co", quote="nothing")),
              kept(judged(name="Mixing their own", offer="none", url=None,
                          quote="mix their own from vinegar and soda"), pages={}, words=words)]
    for ways in (SHOP, POSTED, None):
        ctx = context(listed, ways=ways, places=places, facts={"named_competitors": "Part Co"})
        said = " ".join(str(v) for row in rivals.grid(ctx) for v in row.values())
        assert not re.search(r"\b(you|your|yours)\b", said, re.I), said


# --------------------------------------------------------------------------- access
@pytest.mark.parametrize("channel,sold,reach,access", [
    ("in_person", {"in_person"}, "within", "same"),
    ("in_person", {"in_person"}, None, "same"),             # not on the map: not known to differ
    ("in_person", {"in_person"}, "beyond", "different"),
    ("online", {"in_person"}, None, "different"),
    ("in_person", {"online"}, "within", "different"),       # the partner's online business
    ("online", {"online"}, None, "same"),
    ("both", {"in_person"}, "beyond", "different"),         # too far to visit; it also posts
    ("both", {"online"}, "beyond", "same"),
    ("both", {"in_person", "online"}, "beyond", "same"),
    ("in_person", set(), "within", "unknown"),              # the survey holds no record
    (None, {"in_person"}, "within", "unknown"),
])
def test_access_is_the_way_it_sells_against_the_ways_the_business_sells(channel, sold, reach, access):
    assert rivals.access(channel, frozenset(sold), reach) == access


# --------------------------------------------------------------------------- the quote
def test_answers_stand_when_the_quote_is_on_the_page_named():
    entry = kept(judged())
    assert entry["quote_in"] == "page" and entry["need"] == "same"


def test_the_quote_is_matched_whatever_its_case_spacing_or_curly_marks():
    entry = kept(judged(quote="Sells  washing-up liquid\nand laundry liquid by weight"))
    assert entry["quote_in"] == "page"


def test_a_quote_on_another_page_the_research_read_counts_and_names_that_page():
    other = "https://directory.example/refills"
    entry = kept(judged(url="https://nowhere.example/"), pages={other: PAGES[PAGE]})
    assert entry["quote_in"] == "page" and entry["quote_url"] == other


def test_a_quote_from_a_search_result_counts_as_a_search_result():
    entry = kept(judged(url=None), pages={}, other=["Halden Refills", "Halden Refills sells washing-up "
                 "liquid and laundry liquid by weight in Marlow Cross"])
    assert entry["quote_in"] == "search" and entry["quote_url"] is None


def test_a_quote_from_the_founders_own_answer_counts_as_theirs():
    words = {"status_quo": "Most of them buy bottled cleaner at the supermarket on the way home."}
    entry = kept(judged(name="Supermarket bottled cleaner", offer="different", url=None,
                        quote="buy bottled cleaner at the supermarket"), pages={}, words=words)
    assert entry["quote_in"] == "founder"


@pytest.mark.parametrize("quote", ["sells refills to eco-minded households", "", None, 7])
def test_a_quote_found_nowhere_takes_the_answers_with_it(quote):
    # A paraphrase is the writer's guess at what the rival is; nothing it read says so.
    entry = kept(judged(quote=quote))
    assert entry["quote_in"] is None
    assert entry["need"] is None and entry["offer"] is None and entry["buyers"] is None
    assert entry["name"] == "Halden Refills"                 # it stays listed, ungraded


def test_the_rivals_own_name_is_not_a_quote_and_nor_is_one_more_word():
    # Its name is on every page that lists it, and one word is on every page there is:
    # neither says what it sells or to whom.
    pages = {PAGE: "Halden Refills. Open six days. The shop sells soap."}
    assert kept(judged(quote="Halden Refills"), pages=pages)["quote_in"] is None
    assert kept(judged(quote="halden refills."), pages=pages)["quote_in"] is None
    assert kept(judged(quote="the"), pages=pages)["quote_in"] is None
    assert kept(judged(quote="Halden Refills the"), pages=pages)["quote_in"] is None
    assert kept(judged(quote="sells soap"), pages=pages)["quote_in"] == "page"
    assert kept(judged(quote="..."), pages=pages)["quote_in"] is None


@pytest.mark.parametrize("quote", [
    "sells washing-up liquid and laundry liquid by weight.",          # a full stop the page lacks
    "sells washing-up liquid and laundry liquid by weight...",
    "\"sells washing-up liquid and laundry liquid by weight\"",
    "Halden Refills sells washing-up liquid ... to households who bring their own bottles",
    "sells washing-up liquid \u2026 by weight to households",
])
def test_an_honest_quote_is_found_whatever_marks_the_writer_put_round_it(quote):
    assert kept(judged(quote=quote))["quote_in"] == "page"


def test_the_stretches_of_a_quote_with_a_gap_must_be_on_the_same_page():
    pages = {PAGE: "Halden Refills sells washing-up liquid.", "https://b.example/": "Soap for households everywhere."}
    assert kept(judged(quote="sells washing-up liquid ... for households everywhere"), pages=pages)["quote_in"] is None


@pytest.mark.parametrize("channel", [["online"], {"a": 1}, 7, True, "ONLINE", "shop", None])
def test_a_channel_that_is_not_one_of_the_three_is_no_channel_and_breaks_nothing(channel):
    # A list for a channel made every reader of the grades raise (review, 2026-12-08).
    entry = kept(judged(channel=channel))
    assert entry["channel"] is None
    raw = judged(channel=channel, quote_in="page")
    for ctx in (context([entry]), context([raw])):
        rival = one(ctx)
        assert rival["channel"] is None and rival["access"] == "unknown"
        assert rivals.grid(ctx) and rivals.groups(ctx) and rivals.priceable(ctx)


@pytest.mark.parametrize("field,value", [("need", "exactly"), ("offer", "direct"), ("buyers", ["same"]),
                                         ("need", "Same ")])
def test_an_answer_outside_the_choices_is_no_answer(field, value):
    entry = kept(judged(**{field: value}))
    assert entry[field] == ("same" if value == "Same " else None)


def test_the_writers_own_label_is_dropped():
    # The word the writer chose is what step 5 replaces; it is never carried forward.
    assert "kind" not in kept(judged(kind="indirect"))


# --------------------------------------------------------------------------- graded
def test_a_rival_sold_the_same_way_within_reach_is_direct():
    places = {"competitors": [{"name": "Halden Refills", "km": 1.2}], "beyond": []}
    rival = one(context([kept(judged())], places=places))
    assert (rival["label"], rival["access"], rival["km"]) == ("direct", "same", 1.2)
    assert rival["reach"] == "within"


def test_the_same_seller_by_post_is_close_not_ranked_last():
    rival = one(context([kept(judged(name="Posted Refills Co", channel="online"))]))
    assert rival["label"] == "close"
    assert "online" in rival["reason"]


def test_a_local_shop_is_not_the_direct_rival_of_a_business_nobody_travels_for():
    # The failure a partner found: an online business set against shops near its founder.
    places = {"competitors": [{"name": "Halden Refills", "km": 0.4}], "beyond": []}
    rival = one(context([kept(judged())], ways=POSTED, places=places))
    assert rival["label"] == "close" and rival["access"] == "different"


def test_a_shop_the_map_puts_beyond_the_reach_is_close_and_says_how_far():
    places = {"competitors": [], "beyond": [{"name": "Halden Refills", "km": 14.3}], "distance_unit": "km"}
    rival = one(context([kept(judged())], places=places))
    assert rival["label"] == "close" and rival["reach"] == "beyond"
    assert "14" in rival["reason"]


def test_a_different_thing_for_the_same_need_is_a_substitute():
    rival = one(context([kept(judged(name="Shelf Cleaner Ltd", offer="different"))]))
    assert rival["label"] == "substitute"


def test_doing_it_themselves_is_what_customers_do_now():
    words = {"status_quo": "Plenty of people just mix their own from vinegar and soda."}
    entry = kept(judged(name="Mixing their own", offer="none", channel=None, url=None,
                        quote="mix their own from vinegar and soda"), pages={}, words=words)
    assert one(context([entry]))["label"] == "status_quo"


def test_a_seller_for_another_need_is_not_a_rival():
    rival = one(context([kept(judged(name="Bottle Parts Direct", need="different"))]))
    assert rival["label"] == "not_a_competitor"


def test_a_rival_whose_quote_was_found_nowhere_is_shown_as_not_graded():
    rival = one(context([kept(judged(quote="made-up words"))]))
    assert rival["label"] == "ungraded"
    assert rival["reason"]


def test_a_business_the_map_counts_in_the_trade_within_reach_is_never_not_a_rival():
    # The map's listing is evidence too: one judgement does not remove a counted business.
    places = {"competitors": [{"name": "Halden Refills", "km": 0.9}], "beyond": []}
    rival = one(context([kept(judged(need="different"))], places=places))
    assert rival["label"] == "close"
    assert "map" in rival["reason"]


def test_a_rival_the_founder_named_is_never_not_a_rival_and_needs_no_quote():
    facts = {"named_competitors": "Halden Refills, two streets away"}
    rival = one(context([kept(judged(quote="nothing like this is written anywhere"))], facts=facts))
    assert rival["named"] is True
    assert rival["label"] == "direct"                         # the founder called it the closest
    assert one(context([kept(judged(need="different"))], facts=facts))["label"] == "close"


def test_the_map_name_is_matched_when_one_name_carries_the_other():
    places = {"competitors": [{"name": "Halden Refills - Marlow Cross", "km": 2.0}], "beyond": []}
    assert one(context([kept(judged())], places=places))["km"] == 2.0


def test_letters_that_only_start_alike_are_not_the_same_name():
    # "A" took the distance of "A1 Cycles", and with it the floor a counted place gives.
    places = {"competitors": [{"name": "A1 Cycles", "km": 3.0}], "beyond": []}
    rival = one(context([kept(judged(name="A", need="different"))], places=places))
    assert rival["km"] is None and rival["label"] == "not_a_competitor"


def test_two_map_places_that_could_each_be_the_rival_settle_nothing():
    places = {"competitors": [{"name": "Halden Refills Marlow Cross", "km": 1.0}],
              "beyond": [{"name": "Halden Refills Easton", "km": 15.0}]}
    rival = one(context([kept(judged())], places=places))
    assert rival["km"] is None and rival["reach"] is None
    places["beyond"] = []
    assert one(context([kept(judged())], places=places))["km"] == 1.0


def test_a_map_place_with_no_name_matches_nobody():
    places = {"competitors": [{"name": "  ", "km": 1.0}, {"name": "Ltd", "km": 2.0}], "beyond": []}
    assert one(context([kept(judged())], places=places))["km"] is None


def test_a_named_rival_keeps_the_answers_that_were_given():
    facts = {"named_competitors": "Halden Refills"}
    rival = one(context([kept(judged(offer="different", buyers="everyone"))], facts=facts))
    assert (rival["need"], rival["offer"], rival["buyers"]) == ("same", "different", "same")
    assert rival["label"] == "substitute"


def test_with_no_survey_record_access_is_unknown_and_does_not_demote():
    rival = one(context([kept(judged())], ways=None))
    assert rival["access"] == "unknown" and rival["label"] == "direct"


def test_a_list_stored_before_the_grades_keeps_its_old_word_and_is_not_regraded():
    old = [{"name": "Shop A", "url": None, "kind": "direct", "channel": "in_person"},
           {"name": "Post Co", "url": None, "kind": "indirect", "channel": "online"}]
    got = rivals.graded(context(old))
    assert [r["label"] for r in got] == [None, None]
    assert [r["legacy"] for r in got] == ["direct", "indirect"]
    assert rivals.is_graded(context(old)) is False
    assert rivals.is_graded(context([{"name": "X", "kind": "other"}, {"name": "Y"}])) is False
    assert rivals.is_graded(context([kept(judged())])) is True


@pytest.mark.parametrize("listed", [None, "none", [None, 3, {"name": ""}, {"name": 5}]])
def test_a_broken_list_grades_to_nothing(listed):
    assert rivals.graded(context(listed)) == []


def test_one_rival_listed_twice_is_graded_once():
    got = rivals.graded(context([kept(judged()), kept(judged(name="halden refills "))]))
    assert len(got) == 1


# --------------------------------------------------------------------------- who reads it
def test_rivalry_is_the_direct_and_close_rivals_and_substitutes_the_rest():
    words = {"status_quo": "Plenty of people just mix their own from vinegar and soda."}
    listed = [kept(judged()), kept(judged(name="Posted Refills Co", channel="online")),
              kept(judged(name="Shelf Cleaner Ltd", offer="different")),
              kept(judged(name="Mixing their own", offer="none", url=None,
                          quote="mix their own from vinegar and soda"), pages={}, words=words),
              kept(judged(name="Bottle Parts Direct", need="different"))]
    groups = rivals.groups(context(listed))
    assert groups["rivalry"] == ["Halden Refills", "Posted Refills Co"]
    assert groups["substitutes"] == ["Shelf Cleaner Ltd", "Mixing their own"]
    assert groups["direct"] == ["Halden Refills"]
    assert groups["left_out"] == ["Bottle Parts Direct"]


def test_the_rivals_to_price_are_the_ones_selling_the_same_kind_of_thing():
    words = {"status_quo": "Plenty of people just mix their own from vinegar and soda."}
    listed = [kept(judged(name="Mixing their own", offer="none", url=None,
                          quote="mix their own from vinegar and soda"), pages={}, words=words),
              kept(judged(name="Bottle Parts Direct", need="different")),
              kept(judged(name="Shelf Cleaner Ltd", offer="different")),
              kept(judged(name="Unread Co", quote="nothing")),
              kept(judged(name="Posted Refills Co", channel="online")),
              kept(judged())]
    order = [r["name"] for r in rivals.priceable(context(listed))]
    # Direct first, then close, then the ungraded, then substitutes; a habit has no price
    # and a seller for another need is not compared.
    assert order == ["Halden Refills", "Posted Refills Co", "Unread Co", "Shelf Cleaner Ltd"]


def test_the_grid_has_a_row_a_founder_can_disagree_with_one_column_at_a_time():
    places = {"competitors": [{"name": "Halden Refills", "km": 1.2}], "beyond": [], "distance_unit": "mi"}
    (row,) = rivals.grid(context([kept(judged())], places=places))
    assert row["name"] == "Halden Refills" and row["label"] == "Direct rival"
    assert row["need"] == "The same need" and row["offer"] == "The same thing"
    assert row["buyers"] == "The same buyers"
    assert "in person" in row["access"].lower() and "0.7 mi" in row["access"]
    assert row["said"] == "sells washing-up liquid and laundry liquid by weight"
    assert row["said_on"] == PAGE


def test_the_grid_is_empty_for_a_list_stored_before_the_grades():
    assert rivals.grid(context([{"name": "Shop A", "kind": "direct", "channel": "in_person"}])) == []


# --------------------------------------------------------------------------- in the pipeline
def material(*pages, searched=()):
    evidence = [{"source": "read_page", "payload": {"url": url, "content": text}} for url, text in pages]
    evidence += [{"source": "web_search", "payload": {"results": [{"title": t, "snippet": s}]}}
                 for t, s in searched]
    return {"evidence": evidence}


def test_the_contract_asks_three_questions_and_a_quote_and_never_a_label():
    from packs.market_research_next import research

    (entry,) = research.METRICS_CONTRACTS["competitive_landscape"]["competitors"]
    assert {"need", "offer", "buyers", "why", "quote", "quote_url", "channel", "name", "url"} == set(entry)
    for field, choices in rivals.CHOICES.items():
        assert all(choice in entry[field] for choice in choices)
    assert "direct | indirect" not in " ".join(entry.values())
    assert "kind" not in entry
    assert "direct or indirect" in entry["why"]            # told not to label, here or in prose


def test_the_planner_is_told_not_to_label_and_to_ask_what_customers_do_otherwise():
    from packs.market_research_next import prep

    told = " ".join(prep.REPORT_SECTIONS["competitive_landscape"]["required_deliverables"]).lower()
    assert "direct" not in told and "indirect" not in told


def test_a_plan_stored_with_the_old_deliverables_is_still_a_valid_plan():
    from packs.market_research_next import prep

    old = prep.REPORT_SECTIONS["competitive_landscape"]["earlier_deliverables"]
    assert ["Direct competitors", "Indirect alternatives and status quo", "Comparison criteria"] in old


def test_a_finished_landscape_keeps_answers_whose_quote_was_read_and_drops_the_rest():
    from packs.market_research_next import research

    read = material((PAGE, PAGES[PAGE]), searched=[("Posted Refills Co", "Posted Refills Co posts "
                                                    "refill pouches to homes across the country")])
    listed = [judged(),
              judged(name="Posted Refills Co", channel="online", url=None,
                     quote="posts refill pouches to homes across the country"),
              judged(name="Shelf Cleaner Ltd", offer="different", quote="the market leader in cleaning"),
              judged(name="Mixing their own", offer="none", channel=None, url=None,
                     quote="mix their own from vinegar and soda")]
    ctx = context([], facts={"status_quo": "Plenty of people just mix their own from vinegar and soda."})
    out = research._ground_metrics("competitive_landscape", {"competitors": listed}, read, ctx)
    got = {r["name"]: r for r in out["competitors"]}
    assert [got[n]["quote_in"] for n in ("Halden Refills", "Posted Refills Co", "Shelf Cleaner Ltd",
                                         "Mixing their own")] == ["page", "search", None, "founder"]
    assert got["Shelf Cleaner Ltd"]["offer"] is None and got["Halden Refills"]["offer"] == "same"
    labels = {r["name"]: r["label"] for r in rivals.graded({**ctx, "competitive_landscape": {"metrics": out}})}
    assert labels == {"Halden Refills": "direct", "Posted Refills Co": "close",
                      "Shelf Cleaner Ltd": "ungraded", "Mixing their own": "status_quo"}


def test_a_quote_cannot_be_stitched_from_two_search_results():
    from packs.market_research_next import research

    read = material(searched=[("A", "Halden Refills sells washing-up liquid"),
                              ("B", "and laundry liquid by weight")])
    out = research._ground_metrics("competitive_landscape", {"competitors": [judged(url=None)]}, read, context([]))
    assert out["competitors"][0]["quote_in"] is None


def test_the_writer_is_asked_once_more_for_a_quote_that_is_written_nowhere():
    from packs.market_research_next import research

    read = material((PAGE, PAGES[PAGE]))
    section = {"metrics": {"competitors": [judged(), judged(name="Shelf Cleaner Ltd", quote="leads the market"),
                                           judged(name="No Words Co", quote=None, need=None, offer=None, buyers=None)]}}
    told = research._unquoted(section, context([]), read)
    assert "Shelf Cleaner Ltd" in told and "Halden Refills" not in told
    assert "No Words Co" not in told                      # it gave no quote: nothing to copy again
    assert research._unquoted({"metrics": {"competitors": [judged()]}}, context([]), read) is None
    assert research._unquoted(section, context([]), None) is None    # no material, nothing to hold it to


def test_the_report_says_which_rivals_could_not_be_graded():
    from packs.market_research_next import research

    section = {"metrics": {"competitors": [kept(judged()), kept(judged(name="Unread Co", quote="nothing"))]}}
    (said,) = research._ungraded(section, context([]))
    assert "Unread Co" in said and "Halden Refills" not in said and "1 rival listed" in said
    assert research._ungraded({"metrics": {"competitors": [kept(judged())]}}, context([])) == []


def test_pricing_prices_the_closest_and_never_a_habit_or_a_seller_for_another_need():
    from packs.market_research_next.analysis import pricing

    words = {"status_quo": "Plenty of people just mix their own from vinegar and soda."}
    listed = [kept(judged(name="Mixing their own", offer="none", url=None,
                          quote="mix their own from vinegar and soda"), pages={}, words=words),
              kept(judged(name="Bottle Parts Direct", need="different")),
              kept({**judged(name="Shelf Cleaner Ltd", offer="different"), "url": "https://shelfcleaner.example"}),
              kept(judged(name="Posted Refills Co", channel="online")),
              kept(judged())]
    picked = pricing._selected(context(listed))
    assert [c["name"] for c in picked] == ["Halden Refills", "Posted Refills Co", "Shelf Cleaner Ltd"]
    assert [c["kind"] for c in picked] == ["direct", "close", "substitute"]


def test_a_place_on_the_map_is_priced_by_its_grade_not_by_being_on_the_map():
    from packs.market_research_next.analysis import pricing

    # The map counts two of the graded rivals, each with a website. The one graded a
    # substitute is priced as a substitute, not as the direct rival the map's list made it.
    places = {"competitors": [
        {"name": "Halden Refills", "website": "https://haldenrefills.example", "km": 1.0},
        {"name": "Shelf Cleaner Ltd", "website": "https://shelfcleaner.example", "km": 1.5},
        {"name": "Unlisted Soap Shop", "website": "https://unlisted.example", "km": 2.5}],
        "other_places": [{"name": "Other Buyers Co", "website": "https://otherbuyers.example", "km": 2.0}],
        "beyond": []}
    listed = [kept(judged()), kept(judged(name="Shelf Cleaner Ltd", offer="different")),
              kept(judged(name="Other Buyers Co", buyers="different"))]
    ctx = context(listed, places=places)
    assert {r["name"]: r["label"] for r in rivals.graded(ctx)}["Other Buyers Co"] == "not_a_competitor"
    picked = {c["name"]: c["kind"] for c in pricing._selected(ctx)}
    assert picked == {"Unlisted Soap Shop": "direct", "Halden Refills": "direct",
                      "Shelf Cleaner Ltd": "substitute"}


def test_a_substitute_with_no_website_is_not_sent_for_a_price():
    from packs.market_research_next.analysis import pricing

    listed = [kept(judged()), kept({**judged(name="Shelf Cleaner Ltd", offer="different"), "url": None})]
    assert [c["name"] for c in pricing._selected(context(listed))] == ["Halden Refills"]


def test_the_share_counts_sellers_of_the_same_kind_of_thing_only():
    from packs.market_research_next.analysis import sizing

    listed = [kept(judged()), kept(judged(name="Posted Refills Co", channel="online")),
              kept(judged(name="Shelf Cleaner Ltd", offer="different")),
              kept(judged(name="Bottle Parts Direct", need="different"))]
    count, source, why = sizing.competitor_input(context(listed))
    assert count == 2 and "direct and close" in source and why is None
    # With none of them a rival, there is no count: assuming none would give the largest share.
    count, _, why = sizing.competitor_input(context([kept(judged(name="Shelf Cleaner Ltd", offer="different"))]))
    assert count is None and "same kind of thing" in why and "No competitor count" not in why
    # A list stored before the grades is counted as it was.
    assert sizing.competitor_input(context([{"name": "A", "kind": "direct"}, {"name": "B", "kind": "indirect"}]))[0] == 2


@pytest.mark.parametrize("module", ["five_forces", "positioning"])
def test_the_strategy_sections_are_handed_the_part_each_rival_plays(module):
    import importlib

    section = importlib.import_module(f"packs.market_research_next.analysis.{module}")
    listed = [kept(judged()), kept(judged(name="Shelf Cleaner Ltd", offer="different")),
              kept(judged(name="Bottle Parts Direct", need="different"))]
    ctx = context(listed)
    ctx["competitive_landscape"].update({"narrative": "n", "findings": []})
    for key in section.REQUIRED:
        ctx.setdefault(key, {"narrative": "n", "findings": [], "data": {}})
    payload = section._payload(ctx)
    assert payload["rivals"]["direct"] == ["Halden Refills"]
    assert payload["rivals"]["substitutes"] == ["Shelf Cleaner Ltd"]
    assert payload["rivals"]["left_out"] == ["Bottle Parts Direct"]
    assert "rivals." in section._SYSTEM
    ctx["competitive_landscape"]["metrics"] = {"competitors": [{"name": "A", "kind": "direct"}]}
    assert "rivals" not in section._payload(ctx)          # stored before the grades: as it was


def test_the_report_shows_the_grid_in_the_landscape_section():
    from packs.market_research_next import document, render
    from treadle.run import Report

    places = {"competitors": [{"name": "Halden Refills", "km": 1.2}], "beyond": [], "distance_unit": "km"}
    ctx = context([kept(judged()), kept(judged(name="Posted Refills Co", channel="online"))], places=places)
    result = {**ctx, "competitive_landscape": {**ctx["competitive_landscape"], "narrative": "Two sellers.",
                                               "findings": []}}
    doc = document.build(Report(type="market_research_next", result=result,
                                sections={"sections": [{"key": "competitive_landscape"}]}))
    shown = {s["key"]: s for p in doc["parts"] for s in p["sections"]}["competitive_landscape"]
    assert [r["name"] for r in shown["rivals"]] == ["Halden Refills", "Posted Refills Co"]
    html = render._section_html(shown)
    assert "<table" in html and "Direct rival" in html and "Close rival" in html
    assert "1.2 km away" in html and "The same need" in html
    assert "_" not in "".join(r["label"] for r in shown["rivals"])


def test_a_report_stored_before_the_grades_shows_no_grid_and_reads_as_it_did():
    from packs.market_research_next import document, render
    from treadle.run import Report

    result = {"competitive_landscape": {"narrative": "Two sellers.", "findings": [], "metrics": {
        "competitors": [{"name": "Shop A", "kind": "direct", "channel": "in_person"}]}}}
    doc = document.build(Report(type="market_research_next", result=result,
                                sections={"sections": [{"key": "competitive_landscape"}]}))
    shown = {s["key"]: s for p in doc["parts"] for s in p["sections"]}["competitive_landscape"]
    assert not shown.get("rivals")
    assert "<table" not in render._section_html(shown)
