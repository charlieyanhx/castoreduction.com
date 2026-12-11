"""The report's charts as inline SVG in Castor's palette, set in Inter by the page's CSS.

Every chart is given figures the report already states (adapter.py reads them from the
section data) and draws them. None computes a new claim: the only arithmetic here is the
geometry of drawing (positions, ticks, a map projection, a scale bar)."""
from __future__ import annotations

import math
from html import escape

INK = "#2B3C2B"
SAGE = "#5A6E5A"
FAINT = "#8A9A8A"
LINE = "#E2DED6"
BRONZE = "#B07840"
TAN = "#D4A870"
GREEN = "#3F6B47"
PLUM = "#8C5A7A"
PAPER = "#F7F5F0"
LABEL_COLOURS = {"You said": BRONZE, "Founder": BRONZE, "Worked out": INK, "Sourced": GREEN, "Estimate": TAN}
MIN_SCATTER = 5  # fewer rivals than this tell more as a list than as a plot
LEVEL_COLOURS = {"High": "#8C3626", "Medium": BRONZE, "Low": "#B9C2B5"}


def fmt_money(v: float, sym: str) -> str:
    if v >= 1e6:
        return f"{sym}{v / 1e6:,.1f}M"
    if v >= 1e4:
        return f"{sym}{v / 1e3:,.0f}k"
    return f"{sym}{v:,.0f}" if v >= 100 or v == int(v) else f"{sym}{v:,.2f}"


def t(x: float, y: float, text: str, size: float = 9, anchor: str = "start", weight: int = 400,
      fill: str = INK, extra: str = "") -> str:
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" '
            f'fill="{fill}" {extra}>{escape(str(text))}</text>')


class Labels:
    """Greedy label placement: try four spots around a point, skip the label if all collide."""

    def __init__(self, w: float, h: float):
        self.boxes: list[tuple[float, float, float, float]] = []
        self.w, self.h = w, h

    def place(self, x: float, y: float, r: float, text: str, size: float, **kw) -> str:
        tw, th = len(text) * size * 0.56, size * 1.15
        for dx, dy, anchor in ((r + 3, -r - 1, "start"), (r + 3, r + th - 1, "start"),
                               (-r - 3, -r - 1, "end"), (-r - 3, r + th - 1, "end")):
            x0 = x + dx - (tw if anchor == "end" else 0)
            box = (x0 - 1, y + dy - th, x0 + tw + 1, y + dy + 2)
            if box[0] < 0 or box[2] > self.w or box[1] < 0 or box[3] > self.h:
                continue
            if any(not (box[2] < b[0] or box[0] > b[2] or box[3] < b[1] or box[1] > b[3]) for b in self.boxes):
                continue
            self.boxes.append(box)
            return t(x + dx, y + dy, text, size, anchor, kw.get("weight", 600), kw.get("fill", INK),
                     f'paint-order="stroke" stroke="{kw.get("halo", "white")}" stroke-width="3"')
        return ""

    def block(self, x: float, y: float, r: float) -> None:
        self.boxes.append((x - r, y - r, x + r, y + r))


def svg(w: float, h: float, body: str, label: str) -> str:
    return f'<svg class="chart" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(label)}">{body}</svg>'


def nice_ticks(top: float, n: int = 4) -> list[float]:
    raw = top / n
    mag = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1
    step = next(s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw)
    return [step * i for i in range(int(top // step) + 2) if step * i <= top * 1.001 + step]


# ---- decision page ----------------------------------------------------------------------------
def evidence_meter(counts: dict[str, int], names: dict[str, str]) -> str:
    """How many of the report's figures carry each label; names maps a label to how it reads."""
    total = sum(counts.values()) or 1
    w, x, body = 640, 0.0, []
    for k in ("You said", "Worked out", "Sourced", "Estimate"):
        n = counts.get(k, 0)
        if not n:
            continue
        seg = w * n / total
        body.append(f'<rect x="{x:.1f}" y="0" width="{seg - 2:.1f}" height="14" rx="2" fill="{LABEL_COLOURS[k]}"/>')
        body.append(t(x, 30, f"{names.get(k, k)}  {n}", 9, weight=600, fill=INK))
        x += seg
    return svg(w, 36, "".join(body), "Where the report's figures come from")


def bullet(plan: float | None, breakeven: float, capacity: float | None, unit: str) -> str:
    """Break-even on one scale with the founder's expected sales and capacity, when stated."""
    top = max(plan or 0, breakeven, capacity or 0) * 1.12
    w = 640

    def X(v: float) -> float:
        return w * v / top

    body = [f'<rect x="0" y="18" width="{w}" height="22" rx="3" fill="#EFEDE6"/>']
    if capacity:
        body.append(f'<rect x="0" y="18" width="{X(capacity):.1f}" height="22" rx="3" fill="#E2DED6"/>')
        body.append(t(X(capacity) - 4, 33, f"capacity {capacity:,.0f}", 8, "end", 500, SAGE))
    if plan:
        col = GREEN if plan >= breakeven else "#8C3626"
        body.append(f'<rect x="0" y="24" width="{X(plan):.1f}" height="10" rx="2" fill="{col}"/>')
        body.append(t(min(X(plan), w - 2), 60, f"expected at first {plan:,.0f} {unit}", 8.5,
                      "end" if X(plan) > 160 else "start", 700, col))
    body.append(f'<line x1="{X(breakeven):.1f}" y1="12" x2="{X(breakeven):.1f}" y2="46" stroke="{INK}" stroke-width="2"/>')
    body.append(t(X(breakeven), 8, f"break-even {breakeven:,.0f} {unit}", 8.5, "middle", 700))
    return svg(w, 66, "".join(body), "Break-even against expected sales and capacity")


def cost_bars(items: list[tuple[str, float]], sym: str) -> str:
    """The founder's fixed costs a month, largest first, each as stated."""
    items = sorted(items, key=lambda kv: -kv[1])
    if len(items) < 2:
        return ""
    w, row = 640, 26
    top = items[0][1]
    body = []
    for i, (name, amount) in enumerate(items):
        y = 4 + i * row
        body.append(t(170, y + 14, name, 9, "end", 600))
        body.append(f'<rect x="180" y="{y + 3}" width="{380 * amount / top:.1f}" height="15" rx="2" '
                    f'fill="{BRONZE}" fill-opacity="{.4 + .6 * amount / top:.2f}"/>')
        body.append(t(186 + 380 * amount / top, y + 14, fmt_money(amount, sym), 9, "start", 700))
    return svg(w, row * len(items) + 10, "".join(body), "Fixed costs a month by item")


# ---- your business -------------------------------------------------------------------------------
def waterfall(price: float, cost: float, margin: float, share: float | None, unit: str, sym: str) -> str:
    """One sale, from price to margin: the three figures as The numbers states them."""
    w, h, base, top = 640, 210, 176, 26
    sc = (base - top) / price
    cols = [("Price", price, 0, INK), ("Cost of one sale", cost, margin, TAN), ("Margin", margin, 0, BRONZE)]
    body = [f'<line x1="40" y1="{base}" x2="{w - 20}" y2="{base}" stroke="{LINE}"/>']
    for i, (name, v, start, col) in enumerate(cols):
        x = 80 + i * 180
        y = base - (start + v) * sc
        body.append(f'<rect x="{x}" y="{y:.1f}" width="110" height="{v * sc:.1f}" rx="2" fill="{col}"/>')
        body.append(t(x + 55, y - 7, fmt_money(v, sym), 11, "middle", 700))
        body.append(t(x + 55, base + 16, name, 9, "middle", 500, SAGE))
        if i < 2:
            yy = base - (margin if i == 1 else price) * sc
            body.append(f'<line x1="{x + 110}" y1="{yy:.1f}" x2="{x + 180}" y2="{yy:.1f}" stroke="{FAINT}" stroke-dasharray="3 3"/>')
    note = f"Per {unit}" + (f", {share:.0%} margin" if share is not None else "")
    body.append(t(w - 20, 14, note, 9, "end", 600, SAGE))
    return svg(w, h, "".join(body), "Price, cost and margin on one sale")


def breakeven_lines(price: float, cost: float, fixed: float, be: float, plan: float | None, unit: str,
                    sym: str) -> str:
    """Revenue and total cost a month against sales, crossing at the report's break-even."""
    w, h, L, R, T, B = 640, 250, 58, 620, 20, 210
    xmax = max(plan or 0, be) * 1.5
    ymax = price * xmax

    def X(v: float) -> float:
        return L + (R - L) * v / xmax

    def Y(v: float) -> float:
        return B - (B - T) * v / ymax

    body = []
    for v in nice_ticks(ymax):
        if v <= ymax:
            body.append(f'<line x1="{L}" y1="{Y(v):.1f}" x2="{R}" y2="{Y(v):.1f}" stroke="{LINE}"/>')
            body.append(t(L - 6, Y(v) + 3, fmt_money(v, sym), 8, "end", 400, SAGE))
    for v in nice_ticks(xmax):
        if v <= xmax:
            body.append(t(X(v), B + 14, f"{v:,.0f}", 8, "middle", 400, SAGE))
    profit = f"M{X(be):.1f} {Y(fixed + cost * be):.1f} L{X(xmax):.1f} {Y(price * xmax):.1f} L{X(xmax):.1f} {Y(fixed + cost * xmax):.1f} Z"
    loss = f"M{X(0):.1f} {Y(0):.1f} L{X(be):.1f} {Y(price * be):.1f} L{X(0):.1f} {Y(fixed):.1f} Z"
    body.append(f'<path d="{profit}" fill="{GREEN}" opacity=".12"/><path d="{loss}" fill="#8C3626" opacity=".08"/>')
    body.append(f'<line x1="{X(0)}" y1="{Y(fixed):.1f}" x2="{X(xmax)}" y2="{Y(fixed + cost * xmax):.1f}" stroke="{TAN}" stroke-width="2.4"/>')
    body.append(f'<line x1="{X(0)}" y1="{Y(0):.1f}" x2="{X(xmax)}" y2="{Y(price * xmax):.1f}" stroke="{INK}" stroke-width="2.4"/>')
    body.append(f'<circle cx="{X(be):.1f}" cy="{Y(price * be):.1f}" r="4.5" fill="{PAPER}" stroke="{INK}" stroke-width="2"/>')
    body.append(t(X(be) + 8, Y(price * be) + 16, f"break-even {be:,.0f}", 9, "start", 700))
    if plan:
        body.append(f'<line x1="{X(plan):.1f}" y1="{T}" x2="{X(plan):.1f}" y2="{B}" stroke="{BRONZE}" stroke-width="1.6" stroke-dasharray="4 3"/>')
        body.append(t(X(plan) + 5, T + 10, f"expected at first {plan:,.0f}", 9, "start", 700, BRONZE))
    body.append(t(R, Y(price * xmax) - 6, "Revenue", 8.5, "end", 600))
    body.append(t(R, Y(fixed + cost * xmax) + 14, "Total costs", 8.5, "end", 600, "#8A5C2E"))
    body.append(t((L + R) / 2, h - 4, f"Sales a month ({unit})", 8.5, "middle", 500, SAGE))
    return svg(w, h, "".join(body), "Revenue and costs against monthly sales")


def years(rows: list[tuple[str, float, bool]], sym: str) -> str:
    w, h, B, T = 640, 200, 170, 26
    top = max(v for _, v, _ in rows) * 1.12
    bw = 120
    body = [f'<defs><pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<rect width="6" height="6" fill="#EFEDE6"/><line x1="0" y1="0" x2="0" y2="6" stroke="{TAN}" stroke-width="2.4"/></pattern></defs>',
            f'<line x1="20" y1="{B}" x2="{w - 20}" y2="{B}" stroke="{LINE}"/>']
    gap = (w - 40 - bw * len(rows)) / (len(rows) + 1)
    for i, (name, v, est) in enumerate(rows):
        x = 20 + gap + i * (bw + gap)
        hh = (B - T) * v / top
        body.append(f'<rect x="{x:.1f}" y="{B - hh:.1f}" width="{bw}" height="{hh:.1f}" rx="2" fill="{"url(#hatch)" if est else INK}"/>')
        body.append(t(x + bw / 2, B - hh - 7, fmt_money(v, sym), 11, "middle", 700))
        body.append(t(x + bw / 2, B + 15, f"{name}", 9, "middle", 600, SAGE))
        body.append(t(x + bw / 2, B + 27, "Estimate" if est else "Worked out", 8, "middle", 400, FAINT))
    return svg(w, h + 6, "".join(body), "Revenue by year")


# ---- competition ---------------------------------------------------------------------------------
#: The map's single-colour palette: land, water, parks and roads in tints of Castor green.
MAP_LAND, MAP_WATER, MAP_GREEN, MAP_ROAD, MAP_MAJOR, MAP_RAIL = "#EAE6DB", "#BFD1C5", "#DCE4D3", "#FFFFFF", "#D3C9B3", "#B9C1B4"
ROAD_WIDTH = {"motorway": 4.2, "trunk": 3.8, "primary": 3.2, "secondary": 2.6, "tertiary": 2.0, "unclassified": 1.2,
              "residential": 1.1, "living_street": 1.0, "pedestrian": 1.0}
MAJOR = {"motorway", "trunk", "primary", "secondary"}


def rival_map(rivals: list[dict], geo: dict | None) -> str:
    """Rivals on an OpenStreetMap basemap, numbered by review count. Without saved map data
    there is no map: a field of dots with no streets says nothing about place."""
    if not geo:
        return ""
    w = h = 440
    lat0, lng0, half = geo["centre"]["lat"], geo["centre"]["lng"], geo["half_km"]
    kx, ky = 111.32 * math.cos(math.radians(lat0)), 110.57
    s = (w / 2) / half

    def xy(lat: float, lng: float) -> tuple[float, float]:
        return w / 2 + (lng - lng0) * kx * s, h / 2 - (lat - lat0) * ky * s

    def path(pts: list[list[float]], close: bool) -> str:
        out, last = [], None
        for lat, lng in pts:
            x, y = xy(lat, lng)
            if last and abs(x - last[0]) < .7 and abs(y - last[1]) < .7:
                continue
            out.append(f"{x:.1f} {y:.1f}")
            last = (x, y)
        if len(out) < 2:
            return ""
        return "M" + " L".join(out) + (" Z" if close else "")

    layers = {"water": [], "green": [], "river": [], "rail": [], "minor": [], "major_case": [], "major": []}
    for f in geo["features"]:
        k, pts = f["kind"], f["pts"]
        closed = len(pts) > 3 and pts[0] == pts[-1]
        if k in ("water", "green") and closed:
            d = path(pts, True)
            if d:
                layers[k].append(f'<path d="{d}"/>')
        elif k == "river":
            d = path(pts, False)
            if d:
                layers["river"].append(f'<path d="{d}"/>')
        elif k == "rail":
            d = path(pts, False)
            if d:
                layers["rail"].append(f'<path d="{d}"/>')
        elif k.startswith("road_"):
            cls = k[5:]
            d = path(pts, False)
            if not d:
                continue
            wd = ROAD_WIDTH.get(cls, 1.0)
            if cls in MAJOR:
                layers["major_case"].append(f'<path d="{d}" stroke-width="{wd + 1.6}"/>')
                layers["major"].append(f'<path d="{d}" stroke-width="{wd}"/>')
            else:
                layers["minor"].append(f'<path d="{d}" stroke-width="{wd}"/>')
    body = [f'<defs><clipPath id="mapclip"><rect width="{w}" height="{h}" rx="6"/></clipPath></defs>',
            f'<g clip-path="url(#mapclip)"><rect width="{w}" height="{h}" fill="{MAP_LAND}"/>',
            f'<g fill="{MAP_GREEN}">{"".join(layers["green"])}</g>',
            f'<g fill="{MAP_WATER}">{"".join(layers["water"])}</g>',
            f'<g fill="none" stroke="{MAP_WATER}" stroke-width="3" stroke-linecap="round">{"".join(layers["river"])}</g>',
            f'<g fill="none" stroke="{MAP_RAIL}" stroke-width="1" stroke-dasharray="4 3">{"".join(layers["rail"])}</g>',
            f'<g fill="none" stroke="{MAP_ROAD}" stroke-linecap="round" stroke-linejoin="round">{"".join(layers["minor"])}</g>',
            f'<g fill="none" stroke="{MAP_MAJOR}" stroke-linecap="round" stroke-linejoin="round">{"".join(layers["major_case"])}</g>',
            f'<g fill="none" stroke="{MAP_ROAD}" stroke-linecap="round" stroke-linejoin="round">{"".join(layers["major"])}</g>']
    pts = [r for r in rivals if r.get("lat") and r.get("lng")]
    mx = max(r.get("reviews") or 1 for r in pts)
    ordered = sorted(pts, key=lambda r: -(r.get("reviews") or 0))
    for i, r in reversed(list(enumerate(ordered, 1))):
        x, y = xy(r["lat"], r["lng"])
        if not (0 <= x <= w and 0 <= y <= h):
            continue
        rad = 6 + 7 * math.sqrt((r.get("reviews") or 1) / mx)
        body.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{rad:.1f}" fill="{INK}" stroke="white" stroke-width="1.6"/>')
        body.append(t(x, y + 3.2, str(i), 8.5 if i < 10 else 7.5, "middle", 800, "white"))
    for ring in geo.get("rings") or ([geo["ring"]] if geo.get("ring") else []):
        rx, ry = xy(ring["lat"], ring["lng"])
        body.append(f'<circle cx="{rx:.1f}" cy="{ry:.1f}" r="{ring["radius_km"] * s:.1f}" fill="{INK}" fill-opacity=".05" '
                    f'stroke="{INK}" stroke-opacity=".45" stroke-width="1.2" stroke-dasharray="5 4"/>')
    site = geo.get("site")
    if site:
        px, py = xy(site["lat"], site["lng"])
        body.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="22" fill="{BRONZE}" fill-opacity=".12"/>'
                    f'<path d="M{px:.1f} {py:.1f} l-7 -12 a8 8 0 1 1 14 0 z" fill="{BRONZE}" stroke="white" stroke-width="1.4"/>'
                    f'<circle cx="{px:.1f}" cy="{py - 15:.1f}" r="2.6" fill="white"/>')
    # In the founder's unit: a founder who gave miles reads a bar in miles (2026-12-10).
    per = 1.609344 if geo.get("unit") == "mi" else 1.0
    bar = next((b for b in (0.1, 0.25, 0.5, 1, 2, 5, 10, 20) if b * per * s >= 60), 20)
    bar_km = bar * per
    body.append(f'<rect x="12" y="{h - 34}" width="{bar_km * s + 16:.1f}" height="24" rx="4" fill="white" fill-opacity=".85"/>'
                f'<line x1="20" y1="{h - 17}" x2="{20 + bar_km * s:.1f}" y2="{h - 17}" stroke="{INK}" stroke-width="2.2"/>')
    unit = "km" if per == 1.0 else ("mile" if bar == 1 else "miles")
    body.append(t(20, h - 22, f"{bar:g} {unit}", 8, "start", 700, INK))
    body.append(f'<path d="M{w - 20} {h - 40} l5 13 l-5 -3 l-5 3 z" fill="{INK}"/>' + t(w - 20, h - 14, "N", 9, "middle", 800, INK))
    body.append(t(w - 8, 14, "© OpenStreetMap contributors", 7, "end", 500, SAGE,
                  'paint-order="stroke" stroke="white" stroke-width="3"'))
    body.append("</g>")
    return svg(w, h, "".join(body), "Map of rivals")


def rival_scatter(rivals: list[dict]) -> str:
    pts = [r for r in rivals if r.get("reviews") and r.get("rating")]
    if len(pts) < MIN_SCATTER or len({r["rating"] for r in pts}) < 2:
        return ""
    w, h, L, R, T, B = 640, 280, 50, 620, 20, 240
    lo_r, hi_r = min(min(r["rating"] for r in pts) - 0.1, 4.2), 5.0
    lmax = math.log10(max(r["reviews"] for r in pts) * 1.6)
    lmin = math.log10(max(min(r["reviews"] for r in pts) / 1.6, 1))

    def X(v: float) -> float:
        return L + (R - L) * (math.log10(v) - lmin) / (lmax - lmin)

    def Y(v: float) -> float:
        return B - (B - T) * (v - lo_r) / (hi_r - lo_r)

    med_rev = sorted(r["reviews"] for r in pts)[len(pts) // 2]
    med_rat = sorted(r["rating"] for r in pts)[len(pts) // 2]
    body = [f'<rect x="{X(med_rev):.1f}" y="{T}" width="{R - X(med_rev):.1f}" height="{Y(med_rat) - T:.1f}" fill="{GREEN}" opacity=".07"/>']
    for v in (10, 30, 100, 300, 1000, 3000):
        if 10 ** lmin <= v <= 10 ** lmax:
            body.append(f'<line x1="{X(v):.1f}" y1="{T}" x2="{X(v):.1f}" y2="{B}" stroke="{LINE}"/>')
            body.append(t(X(v), B + 14, f"{v:,}", 8, "middle", 400, SAGE))
    r_ = lo_r
    while r_ <= hi_r + 1e-9:
        body.append(f'<line x1="{L}" y1="{Y(r_):.1f}" x2="{R}" y2="{Y(r_):.1f}" stroke="{LINE}"/>')
        body.append(t(L - 6, Y(r_) + 3, f"{r_:.1f}", 8, "end", 400, SAGE))
        r_ = round(r_ + 0.2, 2)
    body.append(f'<line x1="{X(med_rev):.1f}" y1="{T}" x2="{X(med_rev):.1f}" y2="{B}" stroke="{FAINT}" stroke-dasharray="3 3"/>')
    body.append(f'<line x1="{L}" y1="{Y(med_rat):.1f}" x2="{R}" y2="{Y(med_rat):.1f}" stroke="{FAINT}" stroke-dasharray="3 3"/>')
    body.append(t(R - 4, T + 12, "Established and well rated", 8.5, "end", 700, GREEN))
    labels = Labels(w, h)
    for r in sorted(pts, key=lambda r: r["reviews"]):
        labels.block(X(r["reviews"]), Y(r["rating"]), 5)
        body.append(f'<circle cx="{X(r["reviews"]):.1f}" cy="{Y(r["rating"]):.1f}" r="5" fill="{BRONZE}" stroke="{PAPER}" stroke-width="1.2"/>')
    for r in sorted(pts, key=lambda r: -r["reviews"])[:9]:
        body.append(labels.place(X(r["reviews"]), Y(r["rating"]), 5, r["name"][:24], 8))
    body.append(t((L + R) / 2, h - 2, "Google reviews (log scale)", 8.5, "middle", 500, SAGE))
    body.append(t(12, T - 6, "Rating", 8.5, "start", 500, SAGE))
    return svg(w, h, "".join(body), "Rivals by rating and reviews")


def price_ladder(points: list[tuple[str, float, str]], founder: list[tuple[float, str]], sym: str, basis: str) -> str:
    names = list(dict.fromkeys(p[0] for p in points))
    if len(points) < 3 or not founder:
        return ""
    row = 34
    w, L, R, T = 640, 150, 620, 34
    h = T + row * len(names) + 30
    top = max([p[1] for p in points] + [f[0] for f in founder]) * 1.08

    def X(v: float) -> float:
        return L + (R - L) * v / top

    body = []
    for v in nice_ticks(top):
        if v <= top:
            body.append(f'<line x1="{X(v):.1f}" y1="{T - 8}" x2="{X(v):.1f}" y2="{h - 26}" stroke="{LINE}"/>')
            body.append(t(X(v), h - 12, fmt_money(v, sym), 8, "middle", 400, SAGE))
    for i, n in enumerate(names):
        y = T + row * i + row / 2
        vals = sorted(p[1] for p in points if p[0] == n)
        body.append(t(L - 10, y + 3, n[:22], 9, "end", 600))
        body.append(f'<line x1="{X(vals[0]):.1f}" y1="{y}" x2="{X(vals[-1]):.1f}" y2="{y}" stroke="{FAINT}" stroke-width="1.4"/>')
        for v in vals:
            body.append(f'<circle cx="{X(v):.1f}" cy="{y}" r="4.6" fill="{INK}"/>')
    for j, (v, name) in enumerate(founder):
        body.append(f'<line x1="{X(v):.1f}" y1="{T - 12}" x2="{X(v):.1f}" y2="{h - 26}" stroke="{BRONZE}" stroke-width="2.2"/>')
        body.append(t(X(v), T - 16 - (j % 2) * 11, f"{name} {fmt_money(v, sym)}", 8.5, "middle", 700, BRONZE))
    body.append(t(R, h, basis, 8, "end", 400, FAINT))
    return svg(w, h + 4, "".join(body), "Published rival prices against the founder's prices")


# ---- market ----------------------------------------------------------------------------------------
def nested_market(layers: list[tuple[str, float]], sym: str) -> str:
    """The market's layers as nested squares, area proportional to value: the whole and the
    reachable, and the winnable of a sizing stored before 2026-12-08."""
    w, h = 640, 230
    big = layers[0][1]
    side0 = 200
    body = []
    for i, (name, v) in enumerate(layers):
        side = side0 * math.sqrt(v / big)
        x, y = 20, 215 - side
        col = [INK, GREEN, BRONZE][i % 3]
        body.append(f'<rect x="{x}" y="{y:.1f}" width="{side:.1f}" height="{side:.1f}" fill="{col}" '
                    f'fill-opacity="{[.12, .3, 1][i % 3]}" stroke="{col}" stroke-width="1.2"/>')
        ly = 40 + i * 58
        body.append(f'<line x1="{x + side:.1f}" y1="{max(y, 10) + 6:.1f}" x2="300" y2="{ly - 4}" stroke="{FAINT}" stroke-width=".8"/>')
        body.append(t(308, ly, fmt_money(v, sym), 17, "start", 800, col if i else INK))
        body.append(t(308, ly + 15, name, 9, "start", 500, SAGE))
    return svg(w, h, "".join(body), "Market layers")


def range_bar(low: float, high: float, ceiling: float | None, sym: str, note: str) -> str:
    w, h, L, R = 640, 90, 20, 620
    top = (ceiling or high) * 1.05
    log = ceiling and ceiling / max(low, 1) > 20

    def X(v: float) -> float:
        if log:
            return L + (R - L) * math.log10(v / (low / 4)) / math.log10(top / (low / 4))
        return L + (R - L) * v / top

    body = [f'<rect x="{L}" y="34" width="{R - L}" height="10" rx="5" fill="#EFEDE6"/>',
            f'<rect x="{X(low):.1f}" y="30" width="{X(high) - X(low):.1f}" height="18" rx="4" fill="{BRONZE}"/>',
            t(X(low), 22, fmt_money(low, sym), 10, "middle", 700), t(X(high), 22, fmt_money(high, sym), 10, "middle", 700),
            t((X(low) + X(high)) / 2, 66, "Estimate of nearby yearly spend", 8.5, "middle", 600, "#8A5C2E")]
    if ceiling:
        body.append(f'<line x1="{X(ceiling):.1f}" y1="26" x2="{X(ceiling):.1f}" y2="52" stroke="{INK}" stroke-width="2"/>')
        body.append(t(X(ceiling), 66, f"upper limit {fmt_money(ceiling, sym)}", 8.5, "end", 600))
    body.append(t(R, 84, note, 8, "end", 400, FAINT))
    return svg(w, h, "".join(body), "Market estimate range")


# ---- strategy ----------------------------------------------------------------------------------------
def forces_matrix(forces: list[tuple[str, str, list[str]]]) -> str:
    w, row = 640, 34
    h = row * len(forces) + 34
    body = []
    for i, (name, overall, levels) in enumerate(forces):
        y = 14 + i * row
        body.append(t(0, y + 12, name, 9.5, "start", 600))
        col = LEVEL_COLOURS.get(overall, FAINT)
        body.append(f'<rect x="250" y="{y}" width="64" height="18" rx="9" fill="{col}" fill-opacity=".14"/>')
        body.append(t(282, y + 12.5, overall, 8.5, "middle", 700, col))
        for j, lv in enumerate(levels):
            body.append(f'<circle cx="{340 + j * 26}" cy="{y + 9}" r="8" fill="{LEVEL_COLOURS.get(lv, FAINT)}"/>')
    y = h - 8
    for k, (lv, col) in enumerate(LEVEL_COLOURS.items()):
        body.append(f'<circle cx="{340 + k * 90}" cy="{y - 3}" r="5" fill="{col}"/>' + t(350 + k * 90, y, f"{lv} pressure", 8, "start", 500, SAGE))
    return svg(w, h, "".join(body), "Pressures in this market")


def gaps_by_part(rows: list[list[str]]) -> str:
    counts: dict[str, int] = {}
    for r in rows:
        if len(r) > 1:
            counts[r[1]] = counts.get(r[1], 0) + 1
    items = sorted(counts.items(), key=lambda kv: -kv[1])
    if not items:
        return ""
    w, row = 640, 24
    h = row * len(items) + 10
    top = items[0][1]
    body = []
    # The label column fits "Points of view (simulated, not evidence)", which ran off the
    # left edge at 170 (2026-11-25).
    for i, (name, n) in enumerate(items):
        y = 4 + i * row
        body.append(t(225, y + 13, name, 9, "end", 600))
        body.append(f'<rect x="235" y="{y + 2}" width="{360 * n / top:.1f}" height="14" rx="2" fill="{INK}" fill-opacity="{.35 + .65 * n / top:.2f}"/>')
        body.append(t(241 + 360 * n / top, y + 13, str(n), 9, "start", 700))
    return svg(w, h, "".join(body), "Open questions by part of the report")
