"""Print for the market-research pack, on the six beta runs (tests/treadle/print/fixtures).

The fixtures are saved runs with the composition, verdict and map data merged in
(scripts/treadle_print_fixtures.py says from where). Their prose is still second person, so
these tests print with that one rule off; test_second_person_is_still_refused shows it is on
by default and will fail, as it should, once the writers write in third person.

Snapshots: tests/treadle/print/snapshots.json holds each fixture's HTML hash. A layout change
updates them in the same commit: TREADLE_PRINT_UPDATE=1 .venv/bin/python -m pytest test_treadle_print_pack.py
"""
from __future__ import annotations

import dataclasses
import gzip
import hashlib
import json
import os
import socket
import unittest
from pathlib import Path

from treadle.print import Refused
from treadle.run import Report

from packs.market_research_next.print import RULES, art, print_html, to_print
from packs.market_research_next.print.adapter import VERDICTS

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "tests" / "treadle" / "print" / "fixtures"
SNAPSHOTS = HERE / "tests" / "treadle" / "print" / "snapshots.json"
LOOSE = dataclasses.replace(RULES, second_person=False)


def load(slug: str, **changes) -> tuple[Report, str]:
    raw = json.loads(gzip.open(FIXTURES / f"{slug}.json.gz", "rt", encoding="utf-8").read())
    fixture = raw.pop("fixture")
    for key in ("stale", "disclosures", "open_inputs"):
        raw[key] = tuple(raw.get(key) or ())
    comp = changes.pop("composition", None)
    if comp is not None:
        raw["result"]["composition"]["data"].update(comp)
    return Report(**raw), fixture["date"]


def _gbp(kind: str, amount: float, said: str, field: str, **more) -> dict:
    return {"kind": kind, "amount": amount, "currency": "GBP", "said": said, "field": field, **more}


#: The bike repair fixture's figures as the survey's reader types them, quoting its answers
#: verbatim. The fixture was stored before typed records were kept with a run, and figures
#: are read only from them (one reader per figure, 2026-12-11).
BIKE_READ = [
    _gbp("price", 45, "Basic tune £45", "business_model", per="job", label="basic tune"),
    _gbp("price", 85, "full service £85", "business_model", per="job", label="full service"),
    _gbp("price", 95, "e-bike service £95", "business_model", per="job", label="e-bike service"),
    _gbp("price", 25, "puncture call-out £25", "business_model", per="job", label="puncture call-out"),
    _gbp("price", 75, "Average job comes out around £75", "unit_economics", per="job"),
    _gbp("unit_cost", 16, "Parts average about £16 a job", "unit_economics", per="job"),
    _gbp("unit_cost", 4, "fuel maybe £4 a job", "unit_economics", per="job"),
    {"kind": "unit_cost", "share": 0.0175, "said": "card fees 1.75%", "field": "unit_economics"},
    {"kind": "count", "amount": 2, "of": "van lease", "said": "Two van leases", "field": "fixed_costs"},
    _gbp("fixed_cost", 420, "Two van leases at £420 each", "fixed_costs", label="van leases"),
    _gbp("fixed_cost", 2250, "mechanic's wages £2,250", "fixed_costs", label="mechanic's wages"),
    _gbp("fixed_cost", 140, "insurance £140", "fixed_costs", label="insurance"),
    _gbp("fixed_cost", 35, "booking app £35", "fixed_costs", label="booking app"),
    _gbp("fixed_cost", 25, "phone £25", "fixed_costs", label="phone"),
    _gbp("fixed_cost", 180, "lock-up for parts £180", "fixed_costs", label="lock-up"),
    _gbp("fixed_cost", 3500, "About £3,500 a month once both vans are going", "monthly_cost_estimate", period="month"),
    {"kind": "capacity", "amount": 5, "of": "job", "period": "day", "days_a_week": 5, "weeks_a_year": 48,
     "said": "Each van can do 5 jobs a day, 5 days a week, 48 working weeks a year", "field": "service_capacity"},
    _gbp("goal_sales", 110000, "£110k turnover in year two", "success_target", period="year"),
]


def typed(report: Report, quantities: list[dict]) -> Report:
    """The stored report with its survey's typed records."""
    report.result["prep"]["venture"]["customer_inputs"]["intake"]["quantities"] = list(quantities)
    return report


def slugs() -> list[str]:
    return sorted(p.name.removesuffix(".json.gz") for p in FIXTURES.glob("*.json.gz"))


def html_of(slug: str) -> str:
    report, date = load(slug)
    return print_html(report, date=date, test_brief=True, rules=LOOSE)[0]


class SixReports(unittest.TestCase):
    def test_there_are_six_fixtures(self):
        self.assertEqual(len(slugs()), 6)

    def test_every_fixture_prints_with_every_part(self):
        for slug in slugs():
            with self.subTest(slug):
                html = html_of(slug)
                for title in ("Executive summary", "The business on paper", "Open questions", "Disclosures"):
                    self.assertIn(title.replace("'", "&#x27;"), html)
                self.assertGreater(html.count('class="ex-n"'), 12)

    def test_printing_twice_gives_the_same_html(self):
        for slug in slugs():
            with self.subTest(slug):
                self.assertEqual(html_of(slug), html_of(slug))

    def test_printing_makes_no_network_or_model_call(self):
        def refuse(*args, **kwargs):
            raise AssertionError("print opened a network connection")

        real = socket.socket.connect
        socket.socket.connect = refuse
        try:
            for slug in slugs():
                html_of(slug)
        finally:
            socket.socket.connect = real

    def test_snapshots(self):
        hashes = {slug: hashlib.sha256(html_of(slug).encode("utf-8")).hexdigest() for slug in slugs()}
        if os.environ.get("TREADLE_PRINT_UPDATE") or not SNAPSHOTS.exists():
            SNAPSHOTS.write_text(json.dumps(hashes, indent=1, sort_keys=True) + "\n")
        self.assertEqual(hashes, json.loads(SNAPSHOTS.read_text()),
                         "the printed HTML changed: check it, then rerun with TREADLE_PRINT_UPDATE=1")


class Content(unittest.TestCase):
    def test_second_person_is_still_refused(self):
        """Fails once the writers write in third person (print plan phase 1): then drop LOOSE."""
        report, date = load("coffee-shop-portland")
        with self.assertRaises(Refused) as caught:
            print_html(report, date=date, test_brief=True)
        self.assertTrue(all("second person" in e for e in caught.exception.result.errors))

    def test_no_paragraph_is_a_wall_of_words(self):
        """2026-11-25: summaries of 2,600 to 4,800 characters, with numbered questions and
        markdown bullets run inline. A long sentence may stand; a wall may not."""
        from treadle.print import Para
        for slug in slugs():
            report, date = load(slug)
            doc = to_print(report, date=date, test_brief=True)
            paras = [b for p in doc.parts for b in (*p.intro, *(x for s in p.sections for x in s.blocks))
                     if isinstance(b, Para)]
            longest = max(len("".join(r.text for r in b.runs)) for b in paras)
            self.assertLess(longest, 1200, slug)
            self.assertFalse([b for b in paras if "**" in "".join(r.text for r in b.runs)], slug)

    def test_a_rival_with_no_rating_is_not_printed_as_none(self):
        # e2e 2026-11-23: "Austin IT Managed Support None | 0" in the rival map's list
        report, date = load("coffee-shop-portland")
        report.result["competitor_count"]["data"]["competitors"][0]["rating"] = None
        html = print_html(report, date=date, test_brief=True, rules=LOOSE)[0]
        self.assertNotIn("None |", html)
        self.assertIn("no rating yet", html)

    def test_a_verdict_off_the_scale_is_not_printed_as_one(self):
        report, date = load("coffee-shop-portland", composition={"verdict": "Looks promising"})
        doc = to_print(report, date=date)
        self.assertEqual(doc.cover.badge, ())
        report, date = load("coffee-shop-portland")
        # Stored before verdicts were chosen in code: the model's label, on the scale it
        # was chosen from, said to be so.
        from packs.market_research_next.compose import VERDICTS_BEFORE
        from packs.market_research_next.print.adapter import BEFORE_THE_RULE
        doc = to_print(report, date=date)
        self.assertIn(doc.cover.badge[1], VERDICTS_BEFORE)
        rating = doc.lead.blocks[0]
        self.assertEqual(rating.scale, VERDICTS_BEFORE)
        self.assertTrue(rating.footnote.endswith(BEFORE_THE_RULE))

    def test_conditions_print_once_in_their_own_panel(self):
        from packs.market_research_next import compose
        report, date = load("bike-repair-leeds")
        typed(report, BIKE_READ)
        demand = {"rung": "letter", "state": "read", "quote": "a signed letter from a cycling club", "buyers": "known",
                  "read_from": "x"}
        decided = compose.rule.of(report.result, demand)
        self.assertEqual(decided["verdict"], "Proceed with conditions")
        report, date = load("bike-repair-leeds", composition={
            **compose.by_code(decided), "rule": compose.kept_rule(decided), "rule_version": decided["rule_version"]})
        typed(report, BIKE_READ)
        doc = to_print(report, date=date)
        panels = [b for b in doc.lead.blocks if getattr(b, "title", "") == "Conditions"]
        self.assertEqual(len(panels), 1)
        first = decided["conditions"][0]["text"]
        self.assertNotIn(first, doc.lead.blocks[0].body)
        html = print_html(report, date=date, test_brief=True, rules=LOOSE)[0]
        # As the page writes it: "founder's" is "founder&#x27;s" in the HTML.
        from html import escape
        self.assertEqual(html.count(escape(first.split(",")[0])), 1)

    def test_a_kept_rule_that_is_not_whole_prints_no_verdict_and_no_table(self):
        from packs.market_research_next import compose
        report, date = load("coffee-shop-portland")
        decided = compose.decide(report.result)
        whole = {**compose.by_code(decided), "rule": compose.kept_rule(decided), "rule_version": decided["rule_version"]}
        for broken in ({"rule": None}, {"rule": {**whole["rule"], "test": "x"}},
                       {"rule": {**whole["rule"], "basis": "x"}}, {"verdict": "Proceed"}):
            report, date = load("coffee-shop-portland", composition={**whole, **broken})
            doc = to_print(report, date=date)
            self.assertEqual(doc.cover.badge, ())
            self.assertNotIn("What the verdict rests on", [getattr(b, "title", "") for b in doc.lead.blocks])

    def test_a_verdict_the_rule_chose_prints_on_its_scale_with_its_reasons_and_grades(self):
        from packs.market_research_next import compose
        report, date = load("coffee-shop-portland")
        decided = compose.decide(report.result)
        report, date = load("coffee-shop-portland", composition={
            **compose.by_code(decided), "rule": compose.kept_rule(decided), "rule_version": decided["rule_version"]})
        doc = to_print(report, date=date)
        self.assertEqual(doc.cover.badge, ("Verdict", decided["verdict"]))
        rating = doc.lead.blocks[0]
        self.assertEqual(rating.scale, VERDICTS)
        self.assertEqual(rating.body, " ".join(decided["basis"]))
        self.assertEqual(rating.footnote, decided["test"]["text"])
        from packs.market_research_next.print.adapter import BEFORE_THE_RULE
        html = print_html(report, date=date, test_brief=True, rules=LOOSE)[0]
        self.assertNotIn("Conditions", [getattr(b, "title", "") for b in doc.lead.blocks])
        self.assertIn("What the verdict rests on, and how sure each part is", html)
        self.assertIn("Evidence grade", html)
        self.assertNotIn(BEFORE_THE_RULE, html)

    def test_prices_are_charted_only_where_pricing_judged_them_comparable(self):
        self.assertIn("Published rival prices against", html_of("clinic-scheduling-us"))
        # a roaster's bags of beans are not a latte: pricing found no comparable median
        self.assertNotIn("Published rival prices against", html_of("coffee-shop-portland"))

    def test_the_map_says_why_there_is_no_ring_and_when_there_is_no_pin(self):
        coffee, junk = html_of("coffee-shop-portland"), html_of("junk-hauling-mesa")
        self.assertIn("Where the rivals are", coffee)
        self.assertIn("Pin: NW 23rd Ave", coffee)
        self.assertIn("No pin: the brief names several areas", junk)
        self.assertIn("search radius is not drawn", coffee)
        self.assertNotIn("Where the rivals are", html_of("clinic-scheduling-us"))

    def test_a_kept_search_centre_draws_the_ring(self):
        report, date = load("coffee-shop-portland")
        report.result["competitor_count"]["data"]["centre"] = {"lat": 45.528, "lng": -122.698}
        html = print_html(report, date=date, test_brief=True, rules=LOOSE)[0]
        self.assertNotIn("search radius is not drawn", html)
        self.assertIn('stroke-dasharray="5 4"', html)

    def test_disclosures_name_only_the_sources_used(self):
        leeds = html_of("bike-repair-leeds")
        self.assertNotIn("US Bureau of Labor Statistics", leeds)
        self.assertIn("OpenStreetMap", html_of("coffee-shop-portland"))
        self.assertNotIn("OpenStreetMap (map data", leeds)


class Covers(unittest.TestCase):
    def test_a_library_place_gets_its_drawing(self):
        self.assertIn("Mount Hood", art.cover_scene({"name": "NW 23rd Avenue, Portland, Oregon"}))

    def test_any_other_place_gets_the_same_generated_drawing_every_time(self):
        for kind in ("city", "town", "rural", "online"):
            with self.subTest(kind):
                one = art.cover_scene({"name": "Bristol", "kind": kind})
                self.assertEqual(one, art.cover_scene({"name": "Bristol", "kind": kind}))
                self.assertNotEqual(one, art.cover_scene({"name": "Norwich", "kind": kind}))


class Place(unittest.TestCase):
    def test_the_kind_of_place_follows_the_households_nearby(self):
        from packs.market_research_next.print.adapter import _place

        def result(homes):
            figs = [{"name": "Households within 1.5 km", "value": homes}] if homes is not None else []
            return {"competitor_count": {"data": {"available": True, "location": "Somewhere"}},
                    "market_size": {"metrics": {"figures": figs}}}

        self.assertEqual(_place(result(27995))["kind"], "city")
        self.assertEqual(_place(result(10548))["kind"], "town")
        self.assertEqual(_place(result(900))["kind"], "rural")
        self.assertEqual(_place({})["kind"], "online")


class Pdf(unittest.TestCase):
    def test_the_same_report_prints_the_same_bytes(self):
        import datetime
        import time

        from treadle.print import PrintUnavailable, render_pdf
        html = html_of("bike-repair-leeds")
        try:
            first = render_pdf(html, day=datetime.date(2026, 11, 19))
        except PrintUnavailable as exc:
            self.skipTest(str(exc))
        time.sleep(1.1)  # Chrome stamps the second it prints; print replaces the stamp
        self.assertEqual(first, render_pdf(html, day=datetime.date(2026, 11, 19)))
        self.assertIn(b"D:20261119000000", first)

    def test_a_report_prints_to_pdf_with_inter_embedded(self):
        from treadle.print import PrintUnavailable, render_pdf
        try:
            pdf = render_pdf(html_of("coffee-shop-portland"))
        except PrintUnavailable as exc:
            self.skipTest(str(exc))
        import io

        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(pdf))
        self.assertTrue(30 <= len(reader.pages) <= 60, len(reader.pages))
        # Chrome embeds a variable font as Type 3 glyphs: its name is in the font descriptor
        self.assertIn(b"Inter-Regular", pdf)
        self.assertIn("Test before committing", reader.pages[0].extract_text())


if __name__ == "__main__":
    unittest.main()
