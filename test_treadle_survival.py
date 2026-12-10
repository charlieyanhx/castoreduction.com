"""The published record of new businesses staying open, shown beside the forecast (step 7).

No figure of the forecast is changed by it; every number shown is in the module's tables;
and a country with nothing held is told so.
"""
import re

from packs.market_research_next import coverage, render, revenue_rows, survival


def _context(country):
    return {"prep": {"venture": {"customer_inputs": {"description": "A shop.", "intake": {
        "facts": {}, "reach": {"country": country}}}}}}


def _section(years):
    return {"narrative": "", "findings": [], "assumptions": [], "uncertainties": [], "metrics": {"years": years}}


YEARS = [{"year": "1", "units": 100, "unit": "sale", "price": 10.0, "revenue": 1000.0, "basis": "From the founder's target."}]


def test_every_number_shown_is_in_the_tables():
    for country in survival.HELD:
        row = survival.beside_forecast(country)
        held = {f"{v:g}" for v in survival.figures(row["source"]["key"])}
        shown = set(re.findall(r"\d+(?:\.\d+)?", row["value"] + " " + row["note"]))
        assert shown and shown <= held, (country, shown - held)
        assert row["source"]["url"].startswith("https://") and row["source"]["name"]


def test_nothing_is_said_for_a_country_with_nothing_held():
    assert survival.beside_forecast("KE") is None and survival.beside_forecast(None) is None


def test_the_sentences_do_not_address_the_reader_or_use_a_long_dash():
    for country in survival.HELD:
        row = survival.beside_forecast(country)
        text = " ".join((row["label"], row["value"], row["note"]))
        assert not re.search(r"\byou(r)?\b", text, re.I) and "—" not in text and "_" not in text


def test_the_record_is_kept_with_a_forecast_and_changes_none_of_its_rows():
    section, no_years = revenue_rows.finish(_section(YEARS), founder_checks=[], economics=[], planned=None,
                                            context=_context("US"))
    assert not no_years and section["metrics"]["years"] == YEARS
    assert section["metrics"]["survival"] == survival.beside_forecast("US")
    # No forecast, no record beside it.
    section, no_years = revenue_rows.finish(_section([]), founder_checks=[], economics=[], planned=None,
                                            context=_context("US"))
    assert no_years and "survival" not in section["metrics"]
    # A country with nothing held, or no country on record: none.
    for country in ("KE", None):
        section, _ = revenue_rows.finish(_section(YEARS), founder_checks=[], economics=[], planned=None,
                                         context=_context(country))
        assert "survival" not in section["metrics"]


def test_the_numbers_table_shows_it_under_the_years_with_its_source():
    held = survival.beside_forecast("GB")
    html = render.key_figures({"revenue": {"metrics": {"years": YEARS, "survival": held}}})
    assert html.index("Year 1 revenue") < html.index("New businesses still trading")
    assert "37.6% after five years" in html and held["source"]["url"] in html and "Sourced" in html
    # A report made before the record was kept shows the table as it was.
    assert "still trading" not in render.key_figures({"revenue": {"metrics": {"years": YEARS}}})


def test_a_country_with_no_record_is_told_so():
    said = " ".join(coverage.limits(_context("KE")))
    assert "No published rate of how many new businesses are still trading" in said and "Kenya" in said
    assert "forecast" not in said           # said whether or not the report has a forecast
    assert not any("still trading" in line for line in coverage.limits(_context("US")))


def test_a_later_year_shows_the_most_it_could_be_beside_its_own_figure():
    later = {"year": "2", "units": 100, "unit": "sale", "price": 10.0, "revenue": 1000.0,
             "basis": "Assumed: sales hold at year 1, since nothing says how they change after the first year.",
             "up_to": {"units": 250, "unit": "sale", "revenue": 2500.0, "limit": "the stated capacity of 5 sales a week"}}
    html = render.key_figures({"revenue": {"metrics": {"years": [*YEARS, later]}}})
    assert "1,000 (100 sales at" in html and "and at most" in html and "(250 sales)" in html
    assert "Estimate" in html      # held at year 1 is an assumption, and is labelled as one
    assert "and at most" not in render.key_figures({"revenue": {"metrics": {"years": YEARS}}})


def test_the_number_check_reads_a_forecast_that_carries_the_record():
    # The summary of a paid run crashed three times out of three (2026-12-10): the record's
    # citation is an object, and the guard compared every "source" with a set of tool names.
    from packs.market_research_next import research
    from packs.market_research_next.analysis import number_guard

    held = survival.beside_forecast("US")
    revenue = {"metrics": {"years": YEARS, "survival": held}}
    found = number_guard.values_in({"revenue": revenue})
    assert {78.2, 65.8, 57.8, 1000.0} <= found
    # A search payload is still left unread, and the writer's check is built whole.
    assert number_guard.values_in({"source": "web_search", "payload": {"x": 123456.0}}) == set()
    allowed = research._number_check({"context": {"prep": {}}, "sections": {"revenue": revenue}})
    assert allowed is not None
