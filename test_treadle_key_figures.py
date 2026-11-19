"""The figures a report rests on, shown once each, with where each came from."""
from __future__ import annotations

from packs.market_research_next.render import key_figures, render_html
from treadle.run import Report

ECONOMICS = [
    {"key": "price", "label": "Price", "value": 45, "unit": "$ per hour", "formula": "stated",
     "basis": "founder"},
    {"key": "unit_margin", "label": "Margin on one sale", "value": 39, "unit": "$ per hour",
     "formula": "price - cost of one sale", "basis": "calculated"},
    {"key": "unit_margin_share", "label": "Margin as a share of price", "value": 0.8667,
     "unit": "fraction", "formula": "margin / price", "basis": "calculated"},
    {"key": "break_even_month", "label": "Break-even a month", "value": 743.59, "unit": "hours",
     "formula": "monthly fixed costs / margin on one sale", "basis": "calculated"},
]
FIGURE = {"name": "US amusement establishments", "kind": "customer_count", "value": 228,
          "unit": "establishments", "source_url": "https://www.census.gov/econ",
          "source_title": "US Census Bureau, Economic Census"}
YEARS = [{"year": "1", "units": 10000, "unit": "hour", "price": 45, "revenue": 450000,
          "basis": "Founder's target of $450,000."},
         {"year": "2", "units": 10920, "unit": "hour", "price": 45, "revenue": 491400,
          "basis": "Assumed: a steady climb to the stated capacity."}]


def result():
    return {"prep": {"venture": {"attributes": {}}},
            "revenue": {"title": "Revenue", "narrative": "n", "findings": [], "assumptions": [],
                        "uncertainties": [], "metrics": {"economics": ECONOMICS, "years": YEARS,
                                                         "break_even": []}},
            "market_size": {"title": "Market", "narrative": "m", "findings": [], "assumptions": [],
                            "uncertainties": [], "metrics": {"figures": [FIGURE]}}}


def test_each_economics_figure_says_whether_the_founder_said_it_or_it_was_worked_out():
    html = key_figures(result())
    assert "$45 per hour" in html and "Stated by the founder" in html
    assert "$39 per hour" in html and "price - cost of one sale" in html
    assert "86.7%" in html and "744 hours" in html


def test_a_sourced_figure_shows_its_source_link_and_kind():
    html = key_figures(result())
    assert "228 establishments" in html and "https://www.census.gov/econ" in html
    assert "government statistics" in html


def test_an_assumed_year_is_marked_as_assumed():
    html = key_figures(result())
    assert "$450,000" in html and "$491,400" in html and "Assumed" in html


def test_no_raw_metrics_dump_reaches_the_reader():
    html = render_html(Report("market_research_next", result(), None))
    assert "Calculations and figures" not in html
    assert "743.59" not in html and "0.8667" not in html
    assert html.count("Key figures") == 1


def test_revenue_years_show_the_founders_currency():
    pounds = result()
    pounds["revenue"]["metrics"]["economics"] = [{**ECONOMICS[0], "unit": "£ per hour"}]
    html = key_figures(pounds)
    assert "<td>£450,000 (10,000 hours at £45)</td>" in html and "<td>$450,000" not in html


def test_written_text_never_reaches_the_page_as_markup():
    tricky = result()
    tricky["revenue"]["metrics"]["years"] = [
        {**YEARS[0], "basis": "Source: <a href='x'>click</a> <script>bad()</script>"}]
    html = key_figures(tricky)
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "<a href='x'>" not in html


def test_an_assumed_basis_is_not_marked_twice():
    rows = [{"year": 2, "units": 2, "unit": "sale", "price": 10, "revenue": 20,
             "basis": "Assumed for illustration: twice year 1."}]
    html = key_figures({"revenue": {"metrics": {"years": rows}}})
    assert "Assumed: Assumed" not in html and "2 sales at" in html
