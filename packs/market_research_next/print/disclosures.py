"""The disclosures every printed Castor report carries, naming only the sources it used."""
from __future__ import annotations

#: Shown on a report made from a test brief (the beta), never on a founder's own report.
TEST_BRIEF = ("The venture in this report is a test brief", (
    "The venture in this report is a test brief written to exercise the report engine. The founder and "
    "their answers (prices, costs, traction, targets) are test inputs, not a real business. Competitor "
    "names, ratings, published prices and statistics were gathered from live public sources during the "
    "run and are reproduced as found."))


def sources_used(result: dict, has_map: bool) -> list[str]:
    """The data sources this report actually drew on, in a stable order."""
    found = []
    if ((result.get("competitor_count") or {}).get("data") or {}).get("available"):
        found.append("Google Places")
    if has_map:
        found.append("OpenStreetMap (map data © OpenStreetMap contributors, ODbL)")
    for raw in ((result.get("market_size") or {}).get("metrics") or {}).get("figures") or []:
        title = str(((raw or {}).get("citation") or {}).get("title") or "").split(",")[0].strip()
        if title and title not in found:
            found.append(title)
    if ((result.get("community_discovery") or {}).get("data") or {}).get("communities"):
        found.append("Reddit's open archives")
    if ((result.get("pricing") or {}).get("data") or {}).get("competitors"):
        found.append("competitors' own websites")
    return found


#: Shown when every section finished and the final cross-check did not (customer_pipeline).
UNCHECKED = ("The final cross-check", (
    "Every section of this report finished. The last step of a run, an automated read-through that "
    "compares the sections with each other, did not finish in time on this run, so figures that appear "
    "in more than one section were not compared by that step."))


#: The heading for what the delivery check found (delivery_check.py).
UNREAD = "What this report could not read or check"


def sections(result: dict, *, has_map: bool, test_brief: bool,
             unchecked: bool = False, unread: tuple[str, ...] = ()) -> tuple[tuple[str, str], ...]:
    used = sources_used(result, has_map)
    named = ", ".join(used[:-1]) + (" and " + used[-1] if len(used) > 1 else used[0] if used else "")
    items = [
        ("What this document is", (
            "This document is venture research prepared by Castor Research from the answers a founder gave and "
            "from public sources read at the time of the run. It is general in nature and is not financial, "
            "legal, tax or accounting advice. It does not recommend that anyone start, fund, buy or close a "
            "business. Before acting on it, a reader should check the figures that matter to their decision and "
            "take advice from a qualified professional.")),
        ("How to read the labels", (
            "Every figure carries one of four labels. Founder: given in the founder's answers and not checked "
            "by Castor. Worked out: calculated from the founder's figures, with the formula shown. Sourced: "
            "taken from a published source, named beside it. Estimate: an assumption of Castor's where no "
            "source exists, stated with the reason and with the evidence that would replace it.")),
    ]
    if test_brief:
        items.append(TEST_BRIEF)
    if unchecked:
        items.append(UNCHECKED)
    if unread:
        items.append((UNREAD, " ".join(unread)))
    from .. import coverage
    limits = coverage.limits(result)
    if limits:
        items.append((coverage.TITLE, " ".join(limits)))
    items += [
        ("Sources, method and errors", (
            (f"Data were obtained from {named}. " if named else "")
            + "These sources are believed to be reliable, but Castor Research does not represent that they are "
              "accurate or complete. Competitor prices are those published on the competitor's own pages when "
              "the run read them, and may have changed since. Counts of nearby businesses come from map "
              "listings and miss businesses that are not listed. Calculations and exhibits may contain errors.")),
        ("Conflicts of interest", (
            "Castor Research has no commercial relationship with any business, platform or data provider named in "
            "this document and received no payment from any of them. Naming a business as a competitor describes "
            "the market the founder described; it is not an endorsement or a criticism of that business.")),
        ("Projections and forward-looking statements", (
            "Revenue for later years, market estimates and capacity figures are scenarios built on stated "
            "assumptions, not forecasts. They show what follows if the assumption holds and will be wrong if it "
            "does not. Castor Research undertakes no obligation to update this document.")),
        ("Third-party names", (
            "Business names, product names and trademarks belong to their owners. Ratings and review counts are "
            "reproduced from public map listings as they stood at the time of the run.")),
        ("No warranty; limitation of liability", (
            "This document is provided as is, without warranty of any kind, including any warranty of accuracy, "
            "completeness or fitness for a particular purpose. To the fullest extent permitted by law, Castor "
            "Research shall not be liable for any loss arising from the use of, or reliance on, this document.")),
        ("Distribution", (
            "This document may be shared provided it is reproduced in full, unaltered, and with these disclosures "
            "attached.")),
    ]
    return tuple(items)
