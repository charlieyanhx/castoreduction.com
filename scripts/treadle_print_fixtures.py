"""Build the print test fixtures: the six beta runs of 2026-11-19 (Opus plans, Gemini writes),
each with what later phases add to a run, so print is built against the shape it will get.

Into each saved report this merges:
  * result.composition: the composing pass's answer for that run (made 2026-11-20), plus the
    verdict fields the premium prototype's verdict pass wrote (verdict, headline, rationale,
    deciding_question, figures_to_check), standing in for print plan phase 1;
  * result.site_map: the site and OpenStreetMap features the prototype's geo.py fetched, standing
    in for phase 4a;
  * result.pricing.findings: replayed through today's pricing.rival_findings on the run's own
    stored rivals, so the fixtures carry one finding per rival, not one per tier (fixed
    2026-11-23; the saved runs predate it);
  * result.competitor_count and result.community_discovery findings: replayed through
    today's summaries, which no longer restate each row of their tables;
  * result.sizing.assumptions: the value-theory sentence sizing.py writes since 2026-11-23, in
    place of the old one that stated the clamp.

The prose is left as the writers wrote it, in second person, so fixture tests run with that
rule off until phase 1 lands. Usage:

    .venv/bin/python scripts/treadle_print_fixtures.py <composed dir> <premium data dir>
"""
from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "tests" / "treadle" / "print" / "fixtures"
#: slug -> (case, saved run id)
RUNS = {
    "coffee-shop-portland": ("local_cafe", "ce814cbafaf26db6eb84076a234ce44e"),
    "clinic-scheduling-us": ("b2b_saas", "fd56f2af245e0a4ab842bf62e7ec5a72"),
    "bike-repair-leeds": ("bike_van_uk", "9262b329f918885b64ba25e76529f1cf"),
    "candle-maker-kingston": ("candle_maker", "0c8d7701b6b0670e0ad3be722505f7c3"),
    "junk-hauling-mesa": ("junk_haul", "e55712933518847646fa3eeb5bda87e1"),
    "office-plants-manchester": ("office_plants_uk", "7a2e57335cf7659825994f44dafc8724"),
}
VERDICT_FIELDS = ("verdict", "headline", "rationale", "deciding_question", "figures_to_check")
#: What sizing.py's value-theory assumption said before 2026-11-23, and says now.
OLD_FACTOR = {
    "Positioning factor is the founder's price over the comparable, clamped to [0.5, 2.0].":
        "The typical rival price is scaled by how the founder's price compares with it, never below half or above double.",
    "Positioning factor is 1.0: no founder price.": "With no founder price, the typical rival price is used as it is.",
}
MAP_FIELDS = ("site", "centre", "half_km", "areas", "attribution", "features")


def main(composed: Path, premium: Path) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for slug, (case, run_id) in RUNS.items():
        raw = json.loads((ROOT / "out" / "treadle-scorecard" / run_id / "report.json").read_text())
        data = json.loads((composed / f"{case}.composition.json").read_text())
        verdict = json.loads((premium / f"{slug}.verdict.json").read_text())
        data.update({k: verdict[k] for k in VERDICT_FIELDS if k in verdict})
        raw["result"]["composition"] = {"title": "Report composition", "narrative": data.get("short_answer", ""),
                                        "findings": [], "data": data}
        geo = premium / "geo" / f"{slug}.json"
        if geo.exists():
            g = json.loads(geo.read_text())
            raw["result"]["site_map"] = {"title": "Map data", "narrative": "", "findings": [], "assumptions": [],
                                         "uncertainties": [], "metrics": {},
                                         "data": {"available": True, **{k: g.get(k) for k in MAP_FIELDS}}}
        pricing_block = raw["result"].get("pricing")
        if isinstance(pricing_block, dict) and isinstance(pricing_block.get("data"), dict):
            from packs.market_research_next.analysis import pricing
            priced = [c for c in pricing_block["data"].get("competitors") or []
                      if c.get("verified") and any(t.get("price") is not None for t in c.get("tiers") or [])]
            kept = [f for f in pricing_block.get("findings") or [] if not f.endswith("source domain(s))")]
            pricing_block["findings"] = kept + pricing.rival_findings(priced)
        # Rival and community findings: replayed through today's summaries, which say once
        # what each list shows instead of restating its rows (2026-11-23).
        from packs.market_research_next.analysis import community_discovery, competitor_count
        cc_block = raw["result"].get("competitor_count")
        if isinstance(cc_block, dict) and (cc_block.get("data") or {}).get("available"):
            cc_block["findings"] = competitor_count._findings(cc_block["data"])
        cd_block = raw["result"].get("community_discovery")
        if isinstance(cd_block, dict) and isinstance(cd_block.get("data"), dict):
            cd_block["findings"] = community_discovery._findings(cd_block["data"].get("subreddits") or [])
        sizing_block = raw["result"].get("sizing")
        if isinstance(sizing_block, dict):
            sizing_block["assumptions"] = [OLD_FACTOR.get(a, a) for a in sizing_block.get("assumptions") or []]
        raw["fixture"] = {"slug": slug, "case": case, "run_id": run_id, "date": "19 November 2026"}
        path = OUT / f"{slug}.json.gz"
        payload = json.dumps(raw, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        # mtime=0 keeps the archive bytes the same on every rebuild
        with open(path, "wb") as raw_fh, gzip.GzipFile(fileobj=raw_fh, mode="wb", compresslevel=9, mtime=0) as fh:
            fh.write(payload)
        print(slug, f"{path.stat().st_size / 1024:.0f} KB", "map" if geo.exists() else "no map")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
