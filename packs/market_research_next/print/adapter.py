"""A market-research report as a print document. The only file that knows where each value
lives in a report: the verdict in the composition, the figures in revenue's economics, tables
in each section's own renderer, chart inputs in section data, the gaps in document.build.

Nothing here writes a sentence about the venture. Words come from the report; the adapter
chooses which block shows them, and labels (titles, captions, source lines) that describe
the page rather than the business.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

from treadle.print import (Card, Chart, Chip, Columns, Cover, Doc, Exhibit, Heading, Items, Lead, Meta, Notice,
                           Panel, Para, Part, Ranked, Rating, Rules, Section, Steps, Table, Tiles, text)

from .. import document, money, render
from ..analysis.competitor_count import distance
from .. import delivery_check
from ..customer_pipeline import review_unfinished
from ..compose import VERDICTS, VERDICTS_BEFORE, rule_of
from ..analysis import evidence as grades
from . import art, charts, disclosures
from .html_blocks import CHIP_KINDS, RawTable, blocks

#: Engine text a reader must never see (PRINT_PLAN house rules); print refuses a report with any.
RULES = Rules(forbidden=("pre launch base", "early customers base", "clamped to [", "Code checks that",
                         "Support review excluded", "archive lookup failed", ".;", "Positioning factor"))
LABEL_NAMES = {"You said": "Founder"}
#: Said under a verdict a model chose, on a report stored before verdicts were chosen in code.
BEFORE_THE_RULE = ("This verdict was written before verdicts were chosen in code from the evidence, "
                   "and is shown as it was written.")
FORCES = (("entry", "Threat of entry"), ("rivalry", "Rivalry among existing competitors"),
          ("buyer", "Bargaining power of buyers"), ("supplier", "Bargaining power of suppliers"),
          ("substitutes", "Threat of substitutes"))
SOURCES = {
    "key-figures": "Castor report. Each row's label states where the figure comes from.",
    "sensitivity": "Castor report, worked out again from the figures in The numbers.",
    "community_discovery": "Reddit's open archives, searched during the run.",
    "competitor_count": "Google Places, searched during the run.",
    "pricing": "Competitors' own websites, as read during the run.",
    "sizing": "Castor report, worked out from the sourced figures in The numbers.",
    "unknowns": "Castor report: open questions gathered from every section, with the recommended next steps.",
}
DEFAULT_SOURCE = "Castor analysis of the founder's answers and the research in this report."
TABLE_TITLES = {
    "key-figures": "The figures this report rests on", "sensitivity": "What moves break-even",
    "competitor_count": "Businesses of this kind nearby", "pricing": "Published competitor prices",
    "sizing": "Market size by method", "positioning": "Positioning statement, field by field",
    "community_discovery": "Communities where customers talk",
}


@dataclass(frozen=True)
class Figures:
    """revenue.metrics.economics by key, with the currency symbol."""
    by_key: dict
    sym: str

    def value(self, key: str) -> float | None:
        f = self.by_key.get(key)
        return float(f["value"]) if f and isinstance(f.get("value"), (int, float)) else None

    def unit(self, key: str) -> str:
        unit = str((self.by_key.get(key) or {}).get("unit") or "")
        sign, rest = money.split(unit)
        return re.sub(r"^per\s+", "", rest).strip() if sign else unit.strip()


#: The countries whose everyday paper is US Letter; everywhere else it is A4. From the
#: Unicode CLDR supplemental data (measurementData, paperSize "US-Letter"), the table
#: operating systems use to pick a default page.
_LETTER = frozenset("BZ CA CL CO CR GT MX NI PA PH PR SV US VE".split())


def paper(country: str | None, currency: str | None = None) -> str:
    """The paper the report is laid out for: the size used where the business is. With no
    country on record, Letter only for US dollars. It was Letter for any "$", so an
    Australian's report was laid out for American paper."""
    if isinstance(country, str) and country.strip():
        return "letter" if country.strip().upper() in _LETTER else "A4"
    return "letter" if currency == "USD" else "A4"


def _break_even_row(result: dict) -> dict:
    """The revenue section's own break-even row (code's, from the founder's costs), or {}."""
    rows = ((result.get("revenue") or {}).get("metrics") or {}).get("break_even") or []
    row = rows[0] if len(rows) == 1 and isinstance(rows[0], dict) else {}
    return row if all(isinstance(row.get(k), (int, float)) for k in ("units", "fixed_cost", "unit_margin")) else {}


def _figures(result: dict) -> Figures:
    revenue = (result.get("revenue") or {}).get("metrics") or {}
    econ = {f.get("key"): f for f in revenue.get("economics") or [] if isinstance(f, dict)}
    row = _break_even_row(result)
    if row and "break_even_month" not in econ and str(row.get("period") or "month") == "month":
        # A per-seat subscription left economics empty while break-even stood, and the
        # report drew none of it: no tiles, no break-even chart (Clearline IT, 2026-11-25).
        unit = re.sub(r"-months?$", "s", str(row.get("unit") or "sales"))
        econ = {**econ,
                # Whole seats, as the writers and the composing pass put it: 139.1 is 140.
                "break_even_month": {"value": math.ceil(row["units"] - 1e-9), "unit": unit},
                "unit_margin": econ.get("unit_margin") or {"value": row["unit_margin"], "unit": unit.rstrip("s")},
                "fixed_costs_month": econ.get("fixed_costs_month") or {"value": row["fixed_cost"]}}
    return Figures(econ, render._currency(result, revenue) or "$")


#: Households within 1.5 km that make a place read as a city, or as a town, on the cover.
CITY_HOUSEHOLDS, TOWN_HOUSEHOLDS = 15_000, 4_000
_NEARBY_KM2 = math.pi * 1.5 ** 2


def _nearby_households(result: dict) -> float | None:
    """The households figure as so many within 1.5 km. A count is made over the distance
    the founder gave or over a region (since 2026-12-09), so it is brought to the ground a
    1.5 km circle covers by how thickly its own areas are settled; where circles overlap
    the ground is counted twice, and the place reads a little less built up than it is."""
    for f in ((result.get("market_size") or {}).get("metrics") or {}).get("figures") or []:
        name = str((f or {}).get("name") or "").lower()
        if not isinstance((f or {}).get("value"), (int, float)):
            continue
        areas = f.get("areas") if f.get("over") == "reach" and name.startswith("households ") else None
        if isinstance(areas, list) and areas:
            try:
                ground = sum(float(a["km2"]) for a in areas)
            except (KeyError, TypeError, ValueError):
                return None
            return float(f["value"]) * _NEARBY_KM2 / ground if ground > 0 else None
        if "households within" in name:           # a count stored before then: 1.5 km as it was
            return float(f["value"])
    return None


def _place(result: dict) -> dict:
    """{"name", "kind"} for the cover drawing, from what the run kept: the place the rival
    search used, and how many households live within 1.5 km of it (city, town or rural). With
    no local search the venture has no single place, and the cover shows none."""
    if isinstance(result.get("place"), dict):
        return result["place"]
    cc = (result.get("competitor_count") or {}).get("data") or {}
    if not (cc.get("available") and cc.get("location")):
        return {"name": "", "kind": "online"}
    homes = _nearby_households(result)
    kind = ("city" if homes is None or homes >= CITY_HOUSEHOLDS else
            "town" if homes >= TOWN_HOUSEHOLDS else "rural")
    return {"name": str(cc["location"]), "kind": kind}


def _title(result: dict) -> str:
    attrs = ((result.get("prep") or {}).get("venture") or {}).get("attributes") or {}
    product = attrs.get("product")
    name = str(product.get("value") if isinstance(product, dict) else product or "").strip()
    return (name[:1].upper() + name[1:]) if name else "Venture research"


def _subtitle(place: dict) -> str:
    name = str(place.get("name") or "")
    return re.split(r"[.:;]", name)[0].strip() if name else "No single location"


class _Build:
    def __init__(self, report, date: str, test_brief: bool):
        self.report, self.result, self.date, self.test_brief = report, report.result or {}, date, test_brief
        self.doc = document.build(report)
        self.fig = _figures(self.result)
        self.sym = self.fig.sym
        comp = ((self.result.get("composition") or {}).get("data") or {})
        self.comp = comp if comp.get("available") else {}
        self.map = self._map()
        self.place = _place(self.result)

    def _map(self) -> dict | None:
        """The saved map data, with the rival search's own centre and site when the run kept
        them (competitor_count since 2026-11-23): those outrank anything saved beside the map."""
        saved = ((self.result.get("site_map") or {}).get("data") or {})
        if not saved.get("available") or not saved.get("features"):
            return None
        cc = (self.result.get("competitor_count") or {}).get("data") or {}
        found = dict(saved)
        if isinstance(cc.get("site"), dict):
            found["site"] = cc["site"]
        if isinstance(cc.get("centre"), dict) and cc.get("radius_km"):
            found["ring"] = {**cc["centre"], "radius_km": float(cc["radius_km"])}
        # A count made over several areas (2026-12-08) keeps each: all of them are drawn.
        rings = [{"lat": a["lat"], "lng": a["lng"], "radius_km": float(a["radius_km"])}
                 for a in cc.get("areas") or [] if isinstance(a, dict) and a.get("radius_km")]
        if rings and "ring" not in found:
            found["rings"] = rings
        # The scale bar is drawn in the unit the founder gave the distance in.
        found["unit"] = "mi" if cc.get("distance_unit") == "mi" else "km"
        return found

    # ---- tables from the web renderer ----
    def section_blocks(self, html: str, key: str, title: str) -> list:
        out = []
        for b in blocks(render.for_reader(html)):
            if isinstance(b, RawTable):
                out.append(self.exhibit(b, key, title))
            else:
                out.append(b)
        return out

    def exhibit(self, t: RawTable, key: str, section_title: str) -> Exhibit:
        if t.lead_in:
            title = t.lead_in
        elif t.after_heading and key in ("generic_strategy", "five_forces", "analog_markets"):
            title = re.sub(r":\s*(High|Medium|Low)$", r" (overall: \1)", t.after_heading)
        else:
            title = TABLE_TITLES.get(key, section_title)
        return Exhibit(title=title, body=Table(head=t.head, rows=t.rows), source=SOURCES.get(key, DEFAULT_SOURCE))

    # ---- charts ----
    def business_charts(self) -> list:
        f, out = self.fig, []
        price, cost, margin = f.value("price"), f.value("unit_cost"), f.value("unit_margin")
        unit = f.unit("price") or "sale"
        if price and cost is not None and margin and price > cost:
            share = f.value("unit_margin_share")
            out.append(Exhibit(title="One sale, from price to margin",
                               body=Chart(charts.waterfall(price, cost, margin, share, unit, self.sym), "one sale",
                                          drawn=(price, cost, margin), source=(price, cost, margin)),
                               source="Castor report: the founder's price and cost of one sale; margin worked out."))
        fixed, be = f.value("fixed_costs_month"), f.value("break_even_month")
        plan = f.value("starting_volume_month")
        if price and cost is not None and fixed and be and price > cost:
            given = (price, cost, fixed, be) + ((plan,) if plan else ())
            out.append(Exhibit(title="Revenue and costs a month against sales volume",
                               body=Chart(charts.breakeven_lines(price, cost, fixed, be, plan, unit, self.sym),
                                          "break-even", drawn=given, source=given),
                               source="Castor report, worked out from the founder's figures.",
                               note=("The dashed line is the founder's own expected sales at first." if plan else
                                     "No expected sales at first were stated, so only break-even is marked.")))
        items = [(str(i.get("name")), float(i["amount"])) for i in _break_even_row(self.result).get("fixed_items") or []
                 if isinstance(i, dict) and i.get("name") and isinstance(i.get("amount"), (int, float)) and i["amount"] > 0]
        bars = charts.cost_bars(items, self.sym)
        if bars:
            amounts = tuple(a for _, a in items)
            fixed = _break_even_row(self.result)["fixed_cost"]
            out.append(Exhibit(title="Fixed costs a month, by item", body=Chart(bars, "fixed costs", amounts, amounts),
                               source="The founder's answers.",
                               note=(f"Together {charts.fmt_money(fixed, self.sym)} a month, which break-even must cover."
                                     if abs(sum(amounts) - fixed) < 0.5 else "")))
        years = [y for y in ((self.result.get("revenue") or {}).get("metrics") or {}).get("years") or []
                 if isinstance(y.get("revenue"), (int, float))]
        if len(years) >= 2:
            rows = [(f"Year {y.get('year')}", float(y["revenue"]), str(y.get("basis") or "").lower().startswith("assum"))
                    for y in years]
            vals = tuple(r[1] for r in rows)
            out.append(Exhibit(title="Revenue by year", body=Chart(charts.years(rows, self.sym), "years", vals, vals),
                               source="Castor report.",
                               note="Solid: worked out from the founder's figures. Hatched: an estimate; its assumption is in The numbers."))
        return out

    def rival_charts(self) -> list:
        cc = (self.result.get("competitor_count") or {}).get("data") or {}
        rivals = [r for r in cc.get("competitors") or [] if isinstance(r, dict)]
        out = []
        svg = charts.rival_map(rivals, self.map) if self.map else ""
        if svg:
            ranked = sorted(rivals, key=lambda r: -(r.get("reviews") or 0))
            # A rival with no Google rating printed "None | 0" (e2e 2026-11-23).
            items = tuple((str(r.get("name")),
                           f"{r['rating']} | {r.get('reviews') or 0:,}" if r.get("rating") is not None
                           else "no rating yet") for r in ranked)
            site = self.map.get("site")
            where = (f"Pin: {site.get('formatted')}, the place named in the brief, as Google Places located it; "
                     "it marks the named street or town, not a confirmed address." if site else
                     f"No pin: the brief names several areas ({self.map.get('areas')}), so no single point stands "
                     "for the site; the map is centred on the rivals.")
            ring = ("" if self.map.get("ring") or self.map.get("rings") or not cc.get("radius_km") else
                    f" The {distance(cc.get('radius_km') or 1.6, cc.get('distance_unit', 'km'))} search radius is not drawn: the run did not keep the centre it was measured from.")
            out.append(Exhibit(title="Where the rivals are", body=Ranked(Chart(svg, "map"), items),
                               source="Google Places, searched during the run; streets and water from OpenStreetMap.",
                               note=f"Numbered by Google review count; dot size follows reviews. {where}{ring}"))
        scatter = charts.rival_scatter(rivals)
        if scatter:
            nums = tuple(float(v) for r in rivals for v in (r.get("rating"), r.get("reviews")) if isinstance(v, (int, float)))
            out.append(Exhibit(title="Rivals by rating and number of reviews", body=Chart(scatter, "scatter", source=nums),
                               source=SOURCES["competitor_count"],
                               note="Dashed lines mark the medians. Top right: established and well rated."))
        return out

    def price_chart(self) -> list:
        """Rival prices against the founder's, drawn only where the pricing section judged them
        comparable: a monthly median (plans billed by the month or year) or a per-item median
        in one unit. A bag of coffee beans is not a latte; print does not make that call."""
        data = (self.result.get("pricing") or {}).get("data") or {}
        price = self.fig.value("price")
        per_unit = data.get("category_median_per_unit") if isinstance(data.get("category_median_per_unit"), dict) else None
        monthly = data.get("category_median_monthly") is not None
        if not price or not (monthly or per_unit):
            return []
        cur = str(data.get("currency") or (per_unit or {}).get("currency") or "")
        pts = []
        for rival in data.get("competitors") or []:
            for tier in rival.get("tiers") or []:
                if tier.get("kind") == "add_on" or (cur and tier.get("currency") not in (None, cur)):
                    continue
                if monthly:
                    v = tier.get("monthly_price")
                elif str(tier.get("unit") or "") == per_unit.get("unit"):
                    v = tier.get("price")
                else:
                    continue
                if isinstance(v, (int, float)) and v > 0:
                    pts.append((str(rival.get("competitor")), float(v), str(tier.get("name") or "")))
        basis = "A month, as published" if monthly else f"As published, {per_unit['unit']}"
        svg = charts.price_ladder(pts, [(price, "Founder's price")], self.sym, basis)
        if not svg:
            return []
        given = tuple(p[1] for p in pts) + (price,)
        return [Exhibit(title="Published rival prices against the founder's price", body=Chart(svg, "prices", given, given),
                        source=SOURCES["pricing"],
                        note="Each dot is one published plan; add-ons are left out. The table above says what each covers.")]

    def size_charts(self) -> list:
        data = (self.result.get("sizing") or {}).get("data") or {}
        method = (data.get("methods") or {}).get(data.get("anchor_method") or "") or {}
        # A new sizing holds no winnable figure, and a reachable one only where a source
        # gave the share; one stored before 2026-12-08 holds all three and is drawn as it was.
        layers = [(name, (method.get(k) or {}).get("value")) for name, k in
                  (("Whole market", "tam"), ("Reachable", "sam"), ("Winnable", "som")) if k in method]
        if len(layers) > 1 and all(isinstance(v, (int, float)) and v > 0 for _, v in layers):
            vals = tuple(float(v) for _, v in layers)
            return [Exhibit(title="Market layers", body=Chart(charts.nested_market(layers, self.sym), "layers", vals, vals),
                            source=SOURCES["sizing"], note="Square areas are proportional to each figure.")]
        est = self.doc.get("estimate") or {}
        low, high = est.get("low"), est.get("high")
        if isinstance(low, (int, float)) and isinstance(high, (int, float)) and high > low > 0:
            ceiling = data.get("ceiling") if isinstance(data.get("ceiling"), (int, float)) else None
            given = (low, high) + ((ceiling,) if ceiling else ())
            return [Exhibit(title="Castor's estimate of yearly spend", body=Chart(
                charts.range_bar(low, high, ceiling, self.sym, "Log scale" if ceiling else ""), "estimate", given, given),
                source="Castor report: a sourced count and the founder's price; buyer share and frequency are estimates.",
                note="The range rests on the two assumptions listed with the estimate.")]
        return []

    def forces_chart(self) -> list:
        # A dot for each rating: only a report stored before step 9 has ratings. Since then the
        # forces are measured drivers with no rating (analysis/structure.py), and no chart is drawn.
        forces = ((self.result.get("five_forces") or {}).get("data") or {}).get("forces") or {}
        rows = [(name, str((forces.get(k) or {}).get("rating") or ""),
                 [str(s.get("rating") or "") for s in (forces.get(k) or {}).get("subfactors") or []])
                for k, name in FORCES if forces.get(k)]
        if not rows:
            return []
        return [Exhibit(title="Pressures in this market, sub-factor by sub-factor", body=Chart(charts.forces_matrix(rows), "forces"),
                        source=DEFAULT_SOURCE, note="Each dot is one sub-factor from the tables that follow.")]

    # ---- pages ----
    def rule(self) -> dict:
        """The verdict code chose (verdict.py), as the composition keeps it; empty for a
        report stored before verdicts were chosen in code."""
        return rule_of(self.comp) or {}

    def verdict(self) -> Rating | None:
        v = str(self.comp.get("verdict") or "")
        headline, rationale = str(self.comp.get("headline") or ""), str(self.comp.get("rationale") or "")
        rule = self.rule()
        if rule and v in VERDICTS:
            # The reasons code wrote come first, then the model's words, once each.
            basis = " ".join(str(b) for b in rule.get("basis") or [])
            body = basis if not rationale or rationale == basis else f"{basis} {rationale}"
            step = str((rule.get("test") or {}).get("text") or self.comp.get("deciding_question") or "")
            return Rating(label="Verdict", value=v, scale=VERDICTS, headline=headline, body=body,
                          footnote_title="What would settle it", footnote=step)
        if not self.comp.get("rule_version") and v in VERDICTS_BEFORE:
            # A model chose this verdict, before verdicts were chosen in code: shown on the
            # scale it was chosen from, and said to be so.
            asked = str(self.comp.get("deciding_question") or "")
            return Rating(label="Verdict", value=v, scale=VERDICTS_BEFORE, headline=headline, body=rationale,
                          footnote_title="What decides it",
                          footnote=(asked + " " if asked else "") + BEFORE_THE_RULE)
        return None

    def evidence_table(self) -> Exhibit | None:
        """What the verdict rests on, each with its grade (analysis/evidence.py)."""
        rows = [r for r in self.rule().get("evidence") or [] if isinstance(r, dict)]
        if not rows:
            return None
        return Exhibit(title="What the verdict rests on, and how sure each part is",
                       body=Table(head=("Claim", "Where it comes from", "Evidence grade", "What it does"),
                                  rows=tuple(tuple(str(r.get(k) or "") for k in ("claim", "rests_on", "words", "role"))
                                             for r in rows)),
                       source="Castor report: grades worked out in code from where each figure came from.",
                       note=grades.LEGEND)

    def tiles(self) -> Tiles | None:
        f, tiles = self.fig, []
        be, unit = f.value("break_even_month"), f.unit("break_even_month")
        if be:
            tiles.append((f"{be:,.0f}", f"{unit or 'sales'} a month to break even"))
        margin = f.value("unit_margin")
        if margin is not None:
            tiles.append((charts.fmt_money(margin, self.sym), f"margin on one sale, per {f.unit('unit_margin') or 'sale'}"))
        cc = (self.result.get("competitor_count") or {}).get("data") or {}
        if isinstance(cc.get("count"), int):
            tiles.append((f"{cc['count']}", "businesses Google lists for this " + (
                cc.get("where") or "within " + distance(cc.get("radius_km") or 1.6, cc.get("distance_unit", "km")))))
        target = f.value("target_revenue")
        if target and len(tiles) < 3:
            tiles.append((charts.fmt_money(target, self.sym), "the founder's revenue target a year"))
        return Tiles(tuple(tiles[:3])) if tiles else None

    def lead(self) -> Lead:
        out: list = []
        rating = self.verdict()
        out.append(rating if rating else Para(text(self.doc.get("short_answer") or "")))
        conditions = [str(c.get("text") or "") for c in self.rule().get("conditions") or [] if isinstance(c, dict)]
        if rating and conditions:
            out.append(Panel(title="Conditions", body=Items(tuple(text(c) for c in conditions if c))))
        table = self.evidence_table()
        if table:
            out.append(table)
        tiles = self.tiles()
        if tiles:
            out.append(tiles)
        be = self.fig.value("break_even_month")
        if be:
            plan = self.fig.value("starting_volume_month")
            cap_year = self.fig.value("capacity_year")
            cap = cap_year / 12 if cap_year else None
            unit = self.fig.unit("break_even_month") or "sales"
            # Alone on its scale the bar said nothing (Clearline IT, 2026-11-25): it is drawn
            # only against the founder's expected sales or capacity.
            if plan or cap:
                given = (be,) + ((plan,) if plan else ()) + ((cap,) if cap else ())
                out.append(Panel(title="Break-even a month",
                                 body=Chart(charts.bullet(plan, be, cap, unit), "bullet", given, given)))
        counts = self.label_counts()
        if counts:
            out.append(Panel(title="Where the figures come from",
                             body=Chart(charts.evidence_meter(counts, LABEL_NAMES), "labels", tuple(counts.values()),
                                        tuple(counts.values()))))
        # From the gaps, not the composition: document.gaps leaves engine notes out (a failed
        # archive lookup reached the first steps when read from the composition directly).
        steps = [(g["what"], g["how"]) for g in self.doc.get("gaps") or [] if g.get("how")][:2]
        # What the delivery check found that changes a headline figure comes first: a price
        # the calculator could not read leaves every figure after it unworked (2026-12-02).
        checks = delivery_check.told(self.report, "critical") + [str(c) for c in self.comp.get("figures_to_check") or []]
        left = Steps(title="Recommended first steps",
                     items=tuple((q if q.rstrip().endswith(("?", "!")) else q.rstrip(".") + ".", s)
                                 for q, s in steps)) if steps else None
        right = Panel(title="Figures to check", body=Items(tuple(text(c) for c in checks))) if checks else None
        if left and right:
            out.append(Columns((left, right)))
        elif left or right:
            out.append(left or right)
        return Lead(eyebrow="At a glance", blocks=tuple(out))

    def label_counts(self) -> dict:
        counts: dict[str, int] = {}
        for f in self.fig.by_key.values():
            k = "You said" if f.get("basis") == "founder" else "Worked out"
            counts[k] = counts.get(k, 0) + 1
        for y in ((self.result.get("revenue") or {}).get("metrics") or {}).get("years") or []:
            k = "Estimate" if str(y.get("basis") or "").lower().startswith("assum") else "Worked out"
            counts[k] = counts.get(k, 0) + 1
        sourced = len(((self.result.get("market_size") or {}).get("metrics") or {}).get("figures") or [])
        sourced += sum(len([t for t in r.get("tiers") or [] if t.get("kind") != "add_on"])
                       for r in ((self.result.get("pricing") or {}).get("data") or {}).get("competitors") or [])
        if sourced:
            counts["Sourced"] = sourced
        return counts

    def gaps_part(self, part: dict) -> Part:
        gaps = self.doc.get("gaps") or []
        stepped = [g for g in gaps if g.get("how")]
        rest = [g for g in gaps if not g.get("how")]
        intro: list = [Para(text("Everything this report could not establish, in one place: first the questions "
                                 "with a recommended next step, then the rest by the part of the report they affect."))]
        counts: dict[str, int] = {}
        for g in gaps:
            counts[g["affects"]] = counts.get(g["affects"], 0) + 1
        if counts:
            intro.append(Exhibit(title="Open questions by the part of the report they affect",
                                 body=Chart(charts.gaps_by_part([["", a] for a in [g["affects"] for g in gaps]]), "gaps",
                                            tuple(counts.values()), tuple(counts.values())),
                                 source=SOURCES["unknowns"]))
        if stepped:
            intro.append(Exhibit(title="Priority questions, with a recommended next step",
                                 body=Table(head=("Question", "Affects", "Recommended next step"),
                                            rows=tuple((g["what"], g["affects"], g["how"]) for g in stepped)),
                                 source=SOURCES["unknowns"]))
        if rest:
            groups, rows = [], []
            by_part: dict[str, list] = {}
            for g in rest:
                by_part.setdefault(g["affects"], []).append(g)
            for name, items in sorted(by_part.items(), key=lambda kv: (-len(kv[1]), kv[0])):
                groups.append((len(rows), f"{name} ({len(items)})"))
                kinds = document.GAP_KINDS
                rows += [(g["what"], kinds.get(g["kind"], g["kind"])) for g in items]
            intro.append(Exhibit(title="Further open questions, by the part of the report they affect",
                                 body=Table(head=("Question", "Why it is open"), rows=tuple(rows), groups=tuple(groups)),
                                 source=SOURCES["unknowns"]))
        return Part(id=part["id"], title=part["title"], icon_svg=art.icon(part["id"], 28), intro=tuple(intro), sections=())

    def part(self, part: dict) -> Part | None:
        pid = part["id"]
        if pid == "unknowns":
            return self.gaps_part(part)
        intro: list = []
        sections: list = []
        if pid == "short_answer":
            rating = self.verdict()
            if rating:
                intro.append(rating)
            elif self.doc.get("short_answer"):
                intro.append(Para(text(self.doc["short_answer"])))
        if pid == "your_business":
            figs = self.section_blocks(render.key_figures(self.result), "key-figures", "The numbers")
            sens = self.section_blocks(render.sensitivity_html(self.result), "sensitivity", "What moves break-even")
            body = figs + self.business_charts() + sens
            if body:
                sections.append(Section(title="The numbers", blocks=tuple(body)))
        for s in part["sections"]:
            body = self.section_blocks(render._section_html(s), s["key"], s["title"])
            body += {"competitor_count": self.rival_charts, "pricing": self.price_chart, "sizing": self.size_charts,
                     "five_forces": self.forces_chart}.get(s["key"], lambda: [])()
            if pid == "size" and s["key"] == "sizing" and self.doc.get("estimate"):
                est = self.doc["estimate"]
                lines = [str(x) for x in est.get("lines") or []]
                body.insert(0, Card(kind="assumptions", title="Castor's estimate",
                                    items=tuple(text(x) for x in [str(est.get("headline") or est.get("text") or "")] + lines if x)))
            sections.append(Section(title=s["title"], blocks=tuple(body)))
        if pid == "launch" and self.doc.get("plan"):
            from ..compose import PERIODS
            plan = self.doc["plan"]
            body = []
            for key, title in PERIODS:
                if plan.get(key):
                    body += [Heading(title), Items(tuple(text(str(i)) for i in plan[key]))]
            sections.append(Section(title="The first 90 days", blocks=tuple(body)))
        if not sections and not intro:
            return None
        return Part(id=pid, title=part["title"], icon_svg=art.icon(pid, 28), intro=tuple(intro), sections=tuple(sections))

    def build(self) -> Doc:
        title, sub = _title(self.result), _subtitle(self.place)
        rating = self.verdict()
        headline = (rating.headline if rating else
                    re.split(r"(?<=[.!?])\s", self.doc.get("short_answer") or "")[0])
        from .. import reach
        from ..quantity import currency_of_the_business

        letter = paper(reach.of(self.result).country, currency_of_the_business(self.result)
                       or money.principal(self.sym.strip())) == "letter"
        cover = Cover(kicker="Market and feasibility research" + (" | Test brief" if self.test_brief else ""),
                      title=title, subtitle=sub, headline=headline, art_svg=art.cover_scene(self.place),
                      footer_left=f"Prepared by Castor Research | {self.date}", footer_right="castor-advisory.com",
                      badge=("Verdict", rating.value) if rating else ())
        parts = tuple(p for p in (self.part(p) for p in self.doc["parts"]) if p)
        legend = tuple((CHIP_KINDS.get(name, "ink"), LABEL_NAMES.get(name, name), meaning)
                       for name, meaning in self.doc["legend"])
        meta = Meta(title="Venture research report", running=f"Castor Research  |  {title}, {sub}",
                    page_size="letter" if letter else "A4",
                    footer_note=("Test brief. " if self.test_brief else "") + "See the disclosures at the end of this report.")
        return Doc(meta=meta, cover=cover, lead=self.lead(), parts=parts, legend=legend,
                   disclosures=disclosures.sections(self.result, has_map=bool(self.map), test_brief=self.test_brief,
                                                    unchecked=review_unfinished(self.report),
                                                    unread=tuple(delivery_check.told(self.report))))


def to_print(report, *, date: str, test_brief: bool = False) -> Doc:
    """The report as a print document. `date` is the run's own date, given by the caller, so
    printing the same run twice gives the same document."""
    return _Build(report, date, test_brief).build()
