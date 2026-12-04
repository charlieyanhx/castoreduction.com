"""What moves break-even (analysis/sensitivity.py), added 2026-11-20: the report's own
break-even formula on its own figures, one figure changed at a time."""
from __future__ import annotations

from packs.market_research_next.analysis import sensitivity
from packs.market_research_next.render import render_html
from treadle.run import Report

FIGURES = [{"key": "price", "value": 10.0}, {"key": "unit_cost", "value": 4.0},
           {"key": "fixed_costs_month", "value": 6000.0},
           {"key": "break_even_month", "value": 1000.0, "unit": "boxes"}]


def test_each_row_is_the_break_even_formula_with_one_change():
    rows = {r["label"]: r for r in sensitivity.rows(FIGURES)}
    assert rows["As stated"]["break_even"] == 1000
    assert round(rows["Price 20% lower"]["break_even"]) == 1500        # 6000 / (8 - 4)
    assert rows["Price 10% higher"]["break_even"] == 858               # 6000 / (11 - 4) = 857.1, a whole sale more
    assert round(rows["Cost of one sale 20% higher"]["break_even"]) == 1154
    assert round(rows["Fixed costs 20% higher"]["break_even"]) == 1200
    assert round(rows["Price 20% lower"]["change"], 2) == 0.5


def test_a_change_that_wipes_out_the_margin_never_breaks_even():
    thin = [dict(f, value=4.5) if f["key"] == "price" else f for f in FIGURES]
    rows = {r["label"]: r for r in sensitivity.rows(thin)}
    assert rows["Price 20% lower"]["break_even"] is None


def test_no_table_without_all_three_figures_or_a_margin():
    assert sensitivity.rows(FIGURES[:2]) == []
    losing = [dict(f, value=3.0) if f["key"] == "price" else f for f in FIGURES]
    assert sensitivity.rows(losing) == []


def test_the_table_sits_under_the_numbers():
    result = {"revenue": {"title": "Revenue", "narrative": "", "findings": [],
                          "assumptions": [], "uncertainties": [],
                          "metrics": {"economics": FIGURES}}}
    html = render_html(Report(type="example", result=result, sections=None))
    assert "What moves break-even (sensitivity)" in html
    assert "<td>Price 20% lower</td><td>1,500 boxes a month</td><td>+50%</td>" in html
    assert html.index("What moves break-even") > html.index('<h2 id="your_business">')
