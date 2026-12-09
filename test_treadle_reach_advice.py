"""What is published about how far customers come from, shown under the survey's distance
field (2026-12-09).

The founder gives the distance: nothing is supplied for them (the unstated circles were
deleted as arbitrary). What they are given is the accepted method for drawing the area a
business serves, and the published travel figures for their country, each with its source,
so that an unsure founder chooses an informed figure. Every business here is made up.
"""
from __future__ import annotations

import pathlib
import re

import intake
from packs.market_research_next import reach_advice
from packs.market_research_next.reach_advice import advice
from test_treadle_area_notes import Asked, _placed

SHOP = {"moves": "customer", "where": "point", "names": ["Halden"]}
MOVES = ("customer", "business", "goods")


def text(said):
    return " ".join(line["text"] for line in said["lines"])


def test_the_method_comes_first_and_is_the_same_for_every_country_and_way():
    for move in MOVES:
        for country in ("GB", "US", "FR", "gb", None):
            first = advice(move, country)["lines"][0]
            assert "8 in 10 of your customers" in first["text"] and first["sources"] == ["cma"]


def test_a_business_in_britain_whose_customers_come_to_it_is_given_englands_trip_lengths():
    said = advice("customer", "GB")
    assert "3.4 miles on average to shop" in text(said) and "4.8 miles to a service" in text(said)
    assert "6.4 miles for sport or entertainment" in text(said)
    assert "6.3, 7.0 and 9.0 miles" in text(said)                         # in the countryside
    assert "70% of all trips in England are under 5 miles" in text(said)  # an average runs long
    assert "straight line" in text(said)                                  # how the report measures
    names = " ".join(s["name"] for s in said["sources"])
    assert "National Travel Survey" in names and "NTS0414c" in names and "NTS0308b" in names


def test_one_in_the_united_states_is_given_its_own_survey():
    said = advice("customer", "US")
    assert "5.8 miles to shop" in text(said) and "8.6 miles for personal errands" in text(said)
    assert "17.1 miles in 2022 and 10.4 in 2017" in text(said)            # a figure that moved is shown moving
    assert "England" not in text(said)
    assert any("National Household Travel Survey" in s["name"] for s in said["sources"])


def test_a_business_that_travels_is_given_the_van_figure_where_one_is_published():
    said = advice("business", "GB")
    assert "51% of the vans in Great Britain stay within 15 miles of their base" in text(said)
    # Trip lengths are of people going somewhere: they are not shown for a van or a delivery.
    assert "to shop" not in text(said) and "to shop" not in text(advice("goods", "GB"))


def test_where_nothing_is_published_that_is_what_is_said():
    # Looked for and not found, in the two countries figures are held for.
    for move, what in (("business", "travels to its customers"), ("goods", "delivers")):
        for country in ("US",) if move == "business" else ("GB", "US"):
            said = advice(move, country)
            assert len(said["lines"]) == 2 and f"No published figure was found for how far a business like this {what}" in text(said)
    # Not looked for anywhere else, which is a different thing to say.
    for move in MOVES:
        for country in ("FR", None):
            said = advice(move, country)
            assert len(said["lines"]) == 2 and "No published figure was found" not in text(said)
            assert "held here for the United Kingdom and the United States only" in text(said)


def test_every_way_a_distance_can_be_asked_of_has_advice_and_nothing_else_does():
    both = reach_advice.by_move("GB")
    assert set(both) == set(MOVES) and all(both[m] == advice(m, "GB") for m in MOVES)
    assert advice("information", "GB") is None and advice("", "GB") is None


def test_every_line_has_a_source_and_every_number_is_in_the_table_of_a_source_it_cites():
    for move in MOVES:
        for country in ("GB", "US", "FR", None):
            said = advice(move, country)
            listed = {s["key"] for s in said["sources"]}
            for line in said["lines"]:
                assert line["sources"] and set(line["sources"]) <= listed, line
                assert "—" not in line["text"] and "_" not in line["text"]
                held = {f"{v:g}" for v in reach_advice.figures(*line["sources"])}
                for number in re.findall(r"\d+(?:\.\d+)?", line["text"]):
                    assert f"{float(number):g}" in held, (number, line["text"])
                # A number in words would pass the check above unseen.
                assert not re.search(r"\b(?:half|third|quarter|two|three|four|five|six|seven|eight|nine|ten|"
                                     r"dozen|twice|double)\b", line["text"], re.I), line["text"]
            for source in said["sources"]:
                assert source["url"].startswith("https://") and source["name"] and source["year"]
    # The check would catch a number from another source's table: 15 is the vans', not the survey's.
    assert 15.0 in reach_advice.figures("vans") and 15.0 not in reach_advice.figures("nts_purpose", "nts_length")
    assert reach_advice.figures() >= reach_advice.figures("cma") | reach_advice.figures("nhts")


def test_the_review_page_is_given_the_advice_for_the_country_chosen_whatever_is_ticked():
    session = _placed([SHOP], Asked(), country="GB")
    shown = intake.reach_payload(session)
    assert [q["what"] for q in shown["questions"]] == ["how far the business reaches"]
    assert set(shown["advice"]) == set(MOVES) and "3.4 miles" in text(shown["advice"]["customer"])
    intake.set_reach(session, [{**SHOP, "km": 5}])
    after = intake.reach_payload(session)
    assert not after["questions"] and "3.4 miles" in text(after["advice"]["customer"])   # there to check a figure against
    # The country chosen decides whose figures are shown.
    intake.set_reach_money(session, country="US")
    assert "5.8 miles to shop" in text(intake.reach_payload(session)["advice"]["customer"])
    # A business that ticks no place yet is given it too: the page shows it when they choose one.
    intake.set_reach(session, [{"moves": "goods", "where": "country", "names": ["US"]}])
    assert "No published figure was found" in text(intake.reach_payload(session)["advice"]["goods"])


def test_the_page_shows_it_under_a_distance_round_a_place_as_text_and_supplies_no_figure():
    js = (pathlib.Path(__file__).parent / "web" / "survey.js").read_text()
    assert "reachAdviceBy = reach.advice || {}" in js and "What is a sensible distance?" in js
    block = js[js.index("function reachAdvice("):js.index("function reachRow(")]
    assert "innerHTML" not in block and "far.value" not in block           # text only, and no figure is filled in
    assert 'rel = "noopener noreferrer"' in block
    row = js[js.index("function reachRow("):js.index("var moneyChoices")]
    # Shown where a distance is asked, for what moves on that row, open while none is given,
    # and never written into the field.
    assert 'where.value === "point" && a && a.lines' in row and "reachAdviceBy[moves.value]" in row
    assert "reachAdvice(a, !far.value)" in row and "moves.onchange = advise" in row
    assert "innerHTML" not in row and not re.search(r"far\.value\s*=[^=]", row.replace("far.value = String(Math.round(", ""))
