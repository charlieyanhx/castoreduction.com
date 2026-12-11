"""What kind of source a market figure comes from, and what it may be used for.

Copied from the product's source_tiers.py (2026-11-12), which only declared tiers and was
never applied to Treadle reports; the pack keeps its own copy so it stays independent of
product code. cognitivemarketresearch.com was added as a content mill: it supplied a
$9.65B productivity-app figure on 2026-11-04.

  PRIMARY       a filing, a regulator, a statistics agency, an issuer's own IR page.
  RESEARCH      a named research house or a company database. One path to a figure, never
                independent proof.
  PRESS         reported journalism. Corroborates events; does not size markets.
  CONTENT_MILL  a long-tail market-research storefront. Resolves, but proves nothing.
  PADDING       vendor and framework documentation. Never evidence about a market.
  COMMUNITY     forums, review sites, social. Customer voice, not market structure.
  UNKNOWN       unrecognised. Stays unknown.

What the report does with a tier: sizing drops market figures from content mills, vendor
pages and forums, does not count a research house as independent proof, and the reader is
told each source's kind. A news report or an unrecognised page can still supply a figure.
(A function here once declared that only a primary source or a research house could; it
was never called, and was removed on 2026-12-08 so the module claims only what is done.)
"""
from __future__ import annotations

import re
from enum import Enum
from typing import Optional
from urllib.parse import urlsplit


class Tier(Enum):
    PRIMARY = "primary"
    RESEARCH = "research"
    PRESS = "press"
    CONTENT_MILL = "content_mill"
    PADDING = "padding"
    COMMUNITY = "community"
    UNKNOWN = "unknown"


# Registrable domains, harvested from the competitor corpus census + our own fetchers.
# Matched by exact host or proper suffix — never by substring (see
# test_a_substring_is_not_an_identity for why that distinction is load-bearing).
_PRIMARY = {
    "sec.gov", "osm.org", "openstreetmap.org",
    # Official statistics served from a host outside a government's own namespace: Nomis
    # is the Office for National Statistics' service for the census and labour market.
    "nomisweb.co.uk", "europa.eu",
}
#: A government's own namespace under a country's domain: gov.uk, gov.au, gc.ca, gouv.fr,
#: govt.nz, gob.mx, go.jp. The label sits directly before the country code (or is the
#: whole top-level domain, as .gov is), so "gov.uk.example.com" is not one.
_GOVERNMENT_LABELS = frozenset({"gov", "gouv", "govt", "gob", "go"})
_RESEARCH = {
    # Company databases: what a firm told them or they estimated, not a filing.
    "crunchbase.com", "pitchbook.com", "tracxn.com",
    "grandviewresearch.com", "mordorintelligence.com", "statista.com",
    "researchandmarkets.com", "marketsandmarkets.com", "gartner.com",
    "forrester.com", "idc.com", "nielsen.com", "mckinsey.com", "ibisworld.com",
    "euromonitor.com", "cbinsights.com", "pwc.com", "deloitte.com",
}
_PRESS = {
    "techcrunch.com", "cnbc.com", "reuters.com", "bloomberg.com", "forbes.com",
    "fortune.com", "wsj.com", "ft.com", "axios.com", "venturebeat.com",
    "businessinsider.com", "fastcompany.com", "theinformation.com", "finextra.com",
    "siliconangle.com", "inc.com",
}
# The measured failure surface: these supplied the headline TAM in most competitor
# reports. They resolve, so a citation-frequency audit scores them a hit.
_CONTENT_MILL = {
    "deepmarketinsights.com", "dataintelo.com", "emergenresearch.com",
    "verifiedmarketresearch.com", "wantstats.com", "mmrstatistics.com",
    "growthmarketreports.com", "imarcgroup.com", "precedenceresearch.com",
    "coherentmarketinsights.com", "htfmarketinsights.com", "htfmarketintelligence.com",
    "6wresearch.com", "apnaresearchplus.com", "market.us", "futuremarketinsights.com",
    "thebusinessresearchcompany.com", "fortunebusinessinsights.com",
    "marketdataforecast.com", "marketresearch.com", "globenewswire.com",
    "cognitivemarketresearch.com",
    "prnewswire.com", "businesswire.com",
}
# 32.4% of one competitor's 4,087 citations. figma.com appeared in 17 of 17 reports.
_PADDING = {
    "figma.com", "aws.amazon.com", "amazon.com", "stripe.com", "sentry.io",
    "datadoghq.com", "launchdarkly.com", "amplitude.com", "nextjs.org",
    "reactnative.dev", "react.dev", "postgresql.org", "docker.com", "nodejs.org",
    "redis.io", "tailwindcss.com", "mapbox.com", "twilio.com", "typescriptlang.org",
    "opentelemetry.io", "terraform.io", "kotlinlang.org", "go.dev", "vercel.com",
    "supabase.com", "mongodb.com", "postgis.net",
}
_COMMUNITY = {
    "reddit.com", "ycombinator.com", "indiehackers.com", "trustpilot.com",
    "x.com", "twitter.com", "facebook.com", "youtube.com", "quora.com",
    "producthunt.com", "g2.com", "capterra.com", "github.com", "medium.com",
    "stackoverflow.com", "glassdoor.com", "linkedin.com", "instagram.com",
}

_BY_TIER: tuple[tuple[frozenset, Tier], ...] = (
    (frozenset(_PRIMARY), Tier.PRIMARY),
    (frozenset(_CONTENT_MILL), Tier.CONTENT_MILL),
    (frozenset(_PADDING), Tier.PADDING),
    (frozenset(_COMMUNITY), Tier.COMMUNITY),
    (frozenset(_RESEARCH), Tier.RESEARCH),
    (frozenset(_PRESS), Tier.PRESS),
)

# `Method.source` is free text ("Gartner Digital Wellness 2024"), so a named house has to
# be recognisable without a URL. Whole-word only: a bare "IDC" is the report author, but
# "idc" inside another word is not.
_NAME_TIERS: tuple[tuple[re.Pattern, Tier], ...] = (
    (re.compile(r"\b(gartner|forrester|idc|nielsen|mckinsey|statista|ibisworld|"
                r"euromonitor|mordor|grand\s+view|cb\s*insights|"
                r"marketsandmarkets|euromonitor)\b"), Tier.RESEARCH),
    (re.compile(r"\b(sec\s+filing|edgar|10-k|10-q|s-1|census|bls|"
                r"bea|qcew|susb|eurostat)\b"), Tier.PRIMARY),
)


def _host(source: str) -> Optional[str]:
    """The lowercased hostname, whether `source` is a full URL or a bare domain."""
    s = (source or "").strip()
    if not s:
        return None
    if "://" not in s:
        # A bare domain has no spaces and at least one dot; anything else is prose.
        if " " in s or "." not in s:
            return None
        s = "//" + s
    try:
        host = (urlsplit(s).hostname or "").lower().strip(".")
    except ValueError:
        return None
    return host or None


def _matches(host: str, domains: frozenset) -> bool:
    """Exact host or a proper subdomain of one — never a substring.

    `notsec.gov.phishing.example` must not read as sec.gov, and `mystripe.com.example`
    must not read as stripe.com.
    """
    return any(host == d or host.endswith("." + d) for d in domains)


def classify(source: Optional[str]) -> Tier:
    """The tier of a source, given a URL, a bare domain, or a free-text citation."""
    text = (source or "").strip()
    if not text:
        return Tier.UNKNOWN

    host = _host(text)
    if host:
        # A government or issuer-relations host is authoritative by construction, and
        # neither list can practically be enumerated.
        if _government(host) or host.startswith("ir."):
            return Tier.PRIMARY
        for domains, tier in _BY_TIER:
            if _matches(host, domains):
                return tier
        return Tier.UNKNOWN

    lowered = text.lower()
    for pattern, tier in _NAME_TIERS:
        if pattern.search(lowered):
            return tier
    return Tier.UNKNOWN


#: Official statistics served from a host outside a government's own namespace.
_STATISTICS_SERVICES = frozenset({"nomisweb.co.uk", "europa.eu"})


def official(source: Optional[str]) -> bool:
    """A government's own site, or an official statistics service: where an official figure
    is published, so a figure read there is the record itself (analysis/evidence.py). Not
    every primary source is: an issuer's relations page is a company's own claim, a filing
    is a company's statement, and the map is edited by its users."""
    host = _host(source.strip()) if isinstance(source, str) else None
    return bool(host) and (_government(host) or _matches(host, _STATISTICS_SERVICES))


def _government(host: str) -> bool:
    """A host in a government's own namespace, in any country. Only ".gov" was recognised:
    the Census of England and Wales and the ONS reached founders as "a web page" twelve
    times in 23 stored reports, beside a US Census called "government statistics"."""
    labels = host.split(".")
    if labels[-1] == "gov":
        return True
    if len(labels) < 3 or len(labels[-1]) != 2:
        return False
    # gc.ca is Canada's alone; the other labels are used under many countries' domains.
    return labels[-2] in _GOVERNMENT_LABELS or labels[-2:] == ["gc", "ca"]
