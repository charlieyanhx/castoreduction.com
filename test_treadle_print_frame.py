"""treadle.print, the frame half: the document model's guards, the house rules, layout and PDF.

Print makes no judgement: these tests build documents by hand and check that the frame
refuses the ones that break a rule, lays out the rest the same way every time, and never
lets a value through unescaped.
"""
from __future__ import annotations

import unittest

from treadle.print import (Card, Chart, Chip, Cover, Doc, Exhibit, Items, Lead, Meta, Para, Part, Rating, Refused,
                           Rules, Section, Table, Theme, Tiles, check, print_doc, text, to_html)
from treadle.print.theme import TOKENS

THEME = Theme(name="test", tokens=tuple((t, "#123456") for t in TOKENS), fonts=(), family="sans-serif",
              lockup="<span>Brand</span>")
SCALE = ("Go", "Wait", "Stop")


def doc(*blocks, lead=(), rating=None, cover_headline="A headline.", disclosures=(("Nature", "General."),)) -> Doc:
    rating = rating or Rating(label="Verdict", value="Wait", scale=SCALE, headline="Sales of 120 a day.", body="Plain.")
    return Doc(meta=Meta(title="Research report", running="Brand | Test", page_size="A4", footer_note="Test."),
               cover=Cover(kicker="Kicker", title="Title", subtitle="Place", headline=cover_headline, art_svg="<svg></svg>",
                           footer_left="Left", footer_right="Right", badge=("Verdict", "Wait")),
               lead=Lead(eyebrow="At a glance", blocks=(rating, *lead)),
               parts=(Part(id="p1", title="Part one", icon_svg="", intro=(),
                           sections=(Section(title="Section", blocks=(Para(text("120 a day were sold.")), *blocks)),)),),
               legend=(("accent", "Founder", "from the founder"),), disclosures=disclosures)


def table(*rows, head=("Name", "Value")) -> Exhibit:
    return Exhibit(title="Figures", body=Table(head=head, rows=tuple(rows)), source="Test data")


class ModelGuards(unittest.TestCase):
    def test_an_exhibit_cannot_exist_without_a_source(self):
        with self.assertRaises(ValueError):
            Exhibit(title="Prices", body=Table(head=("A",), rows=()), source=" ")

    def test_a_rating_must_be_on_its_scale(self):
        with self.assertRaises(ValueError):
            Rating(label="Verdict", value="Maybe", scale=SCALE, headline="", body="")

    def test_a_document_cannot_drop_its_disclosures(self):
        with self.assertRaises(ValueError):
            doc(disclosures=())

    def test_a_theme_must_give_every_token(self):
        with self.assertRaises(ValueError):
            Theme(name="thin", tokens=(("ink", "#000"),), fonts=(), family="serif", lockup="")


class HouseRules(unittest.TestCase):
    def errors(self, d: Doc, rules: Rules = Rules()) -> list[str]:
        return check(d, rules).errors

    def test_a_clean_document_passes(self):
        self.assertEqual(self.errors(doc(table(("Price", "$6")))), [])

    def test_a_placeholder_is_refused_as_a_cell_and_in_text(self):
        self.assertTrue(self.errors(doc(table(("Price", "n/a")))))
        self.assertTrue(self.errors(doc(table(("Price", "None")))))
        self.assertTrue(self.errors(doc(Para(text("The margin is N/A for now.")))))

    def test_none_as_an_english_word_is_not_a_placeholder(self):
        self.assertEqual(self.errors(doc(Para(text("None of the four rivals publishes a price.")))), [])

    def test_second_person_is_refused_outside_quotes(self):
        self.assertTrue(self.errors(doc(Para(text("Your price is high.")))))
        self.assertEqual(self.errors(doc(Para(text('The founder said "you get it in an hour".')))), [])
        self.assertEqual(self.errors(doc(Para(text("Your price is high."))), Rules(second_person=False)), [])

    def test_an_em_dash_is_refused(self):
        self.assertTrue(self.errors(doc(Para(text("Demand — thin.")))))

    def test_a_pack_phrase_is_refused(self):
        rules = Rules(forbidden=("pre launch base",))
        self.assertTrue(self.errors(doc(Para(text("Winnable share: pre launch base 2%."))), rules))

    def test_a_chart_may_draw_only_numbers_it_was_given(self):
        good = Exhibit(title="Bars", body=Chart(svg="<svg/>", label="bars", drawn=(1.0, 2.0), source=(1.0, 2.0, 3.0)),
                       source="Test data")
        bad = Exhibit(title="Bars", body=Chart(svg="<svg/>", label="bars", drawn=(1.0, 9.0), source=(1.0, 2.0)),
                      source="Test data")
        self.assertEqual(self.errors(doc(good)), [])
        self.assertTrue(any("draws" in e for e in self.errors(doc(bad))))

    def test_the_rating_may_state_only_numbers_found_elsewhere(self):
        loose = Rating(label="Verdict", value="Go", scale=SCALE, headline="Sales of 500 a day.", body="Plain.")
        self.assertTrue(any("rating states" in e for e in self.errors(doc(rating=loose))))

    def test_a_list_that_repeats_a_table_is_refused(self):
        rows = [("Rival A", "Pro", "$10"), ("Rival B", "Team", "$20"), ("Rival C", "Max", "$30")]
        repeat = Card(kind="found", title="What the research found",
                      items=tuple(text(f"{a}: {b} at {c} a month.") for a, b, c in rows))
        head = ("Rival", "Plan", "Price")
        self.assertTrue(any("repeats a table" in e for e in self.errors(doc(table(*rows, head=head), repeat))))
        summary = Card(kind="found", title="What the research found",
                       items=tuple(text(f"{a} publishes one plan, from {c}.") for a, _, c in rows))
        self.assertEqual(self.errors(doc(table(*rows, head=head), summary)), [])

    def test_a_table_may_quote_a_name_in_the_second_person(self):
        titled = Exhibit(title="Communities", body=Table(head=("Community", "Title", "Members"),
                                                         rows=(("r/bikes", "Get your bike fixed here", "12,000"),)),
                         source="Reddit")
        self.assertEqual(self.errors(doc(titled)), [])

    def test_a_summary_of_a_rivals_prices_is_not_a_restatement(self):
        rows = [("Jane App", "Balance", "USD 59", "medium"), ("Jane App", "Practice", "USD 79", "medium"),
                ("Jane App", "Thrive", "USD 99", "medium"), ("Cliniko", "Solo", "USD 45", "low"),
                ("Cliniko", "Team", "USD 95", "low"), ("Juvonno", "Launch", "USD 49", "low")]
        head = ("Competitor", "Tier", "Price", "Confidence")
        said = Card(kind="found", title="What the research found", items=(
            text("Jane App: 3 published prices, from USD 59 to USD 99 (medium confidence)."),
            text("Cliniko: 2 published prices, from USD 45 to USD 95 (low confidence)."),
            text("The founder's price of $39 is $20 cheaper than Jane App's cheapest plan, Balance at $59."),
            text("Juvonno: Launch USD 49 (low confidence).")))
        self.assertEqual(self.errors(doc(table(*rows, head=head), said)), [])

    def test_a_long_table_warns_but_prints(self):
        result = check(doc(table(*[(f"Row {i}", "$1") for i in range(90)])))
        self.assertTrue(result.ok)
        self.assertTrue(result.warnings)


class Layout(unittest.TestCase):
    def test_print_refuses_a_document_that_breaks_a_rule(self):
        with self.assertRaises(Refused):
            print_doc(doc(Para(text("Your price."))), THEME)

    def test_every_value_is_escaped(self):
        html = to_html(doc(Para(text("<script>alert(1)</script>")), table(("<b>", "a&b"))), THEME)
        self.assertNotIn("<script>alert", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("a&amp;b", html)

    def test_the_same_document_gives_the_same_html(self):
        d = doc(table(("Price", Chip("Founder", "accent", "stated"))), Card(kind="found", title="Found", items=(text("x"),)))
        self.assertEqual(to_html(d, THEME), to_html(d, THEME))

    def test_exhibits_are_numbered_in_order(self):
        html = to_html(doc(table(("A", "1")), table(("B", "2"))), THEME)
        self.assertLess(html.index("Exhibit 1"), html.index("Exhibit 2"))

    def test_the_running_header_and_page_size_come_from_the_document(self):
        html = to_html(doc(), THEME)
        self.assertIn("size:A4", html)
        self.assertIn('"Brand | Test"', html)
        self.assertIn("counter(page)", html)


class Pdf(unittest.TestCase):
    def test_a_document_prints(self):
        from treadle.print import PrintUnavailable, render_pdf
        try:
            pdf = render_pdf(to_html(doc(Tiles(tiles=(("120", "a day"),))), THEME))
        except PrintUnavailable as exc:
            self.skipTest(str(exc))
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_it_prints_where_an_event_loop_runs(self):
        # Playwright's sync API refuses a thread with a running loop; the print step moves
        # the browser to its own thread (an async route, or a test that left a loop going).
        import threading
        from unittest.mock import patch

        from treadle.print import PrintUnavailable, render_pdf
        from treadle.print import pdf as module

        threads = []
        real = module._render

        def render(*args):
            threads.append(threading.current_thread())
            return real(*args)
        with patch.object(module, "_loop_running", return_value=True), \
                patch.object(module, "_render", render):
            try:
                pdf = render_pdf(to_html(doc(Tiles(tiles=(("120", "a day"),))), THEME))
            except PrintUnavailable as exc:
                self.skipTest(str(exc))
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertIsNot(threads[0], threading.current_thread())


if __name__ == "__main__":
    unittest.main()


class Compounds(unittest.TestCase):
    def test_do_it_yourself_is_not_the_second_person(self):
        self.assertEqual(check(doc(Para(text("Customers weigh do-it-yourself options and pick-your-own farms.")))).errors, [])


def test_thousands_written_with_a_k_are_the_figure_shown_in_full():
    from treadle.print.check import numbers
    assert numbers("about $15k a month, 3 sites, 4.5k visits") == {15000.0, 3.0, 4500.0}
