"""What kind of source a figure comes from, as the reader is told it
(packs/market_research_next/analysis/source_quality.py)."""
from __future__ import annotations

import pytest

from packs.market_research_next.analysis import source_quality as sq
from packs.market_research_next.analysis.source_quality import Tier


# --- 2026-12-08, the evidence audit: in 23 stored reports the Census of England and Wales
# and the ONS were shown to founders as "a web page", twelve times, while the US Census was
# "government statistics or a filing". Only hosts ending .gov were recognised.
@pytest.mark.parametrize("url", [
    "https://www.ons.gov.uk/peoplepopulationandcommunity/x", "https://www.nomisweb.co.uk/datasets/c2021ts041",
    "https://www.gov.uk/government/statistics/x", "https://www150.statcan.gc.ca/n1/x", "https://www.abs.gov.au/x",
    "https://ec.europa.eu/eurostat/x", "https://www.insee.gouv.fr/x", "https://data.census.gov/", "https://www.bls.gov/x"])
def test_a_government_or_its_statistics_office_is_a_primary_source_in_any_country(url):
    assert sq.classify(url) is Tier.PRIMARY


@pytest.mark.parametrize("url", ["https://gov.uk.example.com/x", "https://notons.gov.uk.phish.io/x",
                                 "https://mygov.co/x", "https://governmentjobs.com/x"])
def test_a_host_that_only_looks_like_a_government_is_not_one(url):
    assert sq.classify(url) is Tier.UNKNOWN


def test_a_company_database_is_not_a_filing_or_an_agency():
    # Listed as primary, against the module's own definition: shown to a reader, a page on
    # one of them would have been called "government statistics or a filing".
    for host in ("crunchbase.com", "pitchbook.com", "tracxn.com"):
        assert sq.classify(f"https://www.{host}/organization/x") is Tier.RESEARCH
    assert sq.classify("https://markets.businessinsider.com/news/x") is Tier.PRESS


def test_no_rule_is_declared_that_the_report_does_not_apply():
    # can_anchor_sizing said only a filing, an agency or a research house may size a market.
    # Nothing called it: a news report or an unknown page could, and still can (sizing drops
    # storefronts, vendor pages and forums). The module now says what is done.
    assert not hasattr(sq, "can_anchor_sizing")
    assert "may size a market" not in (sq.__doc__ or "")
