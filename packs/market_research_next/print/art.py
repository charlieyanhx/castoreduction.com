"""Castor's mark and the report's illustrations, as inline SVG: the beaver mark and lockup from the
marketing site, a flat single-colour cover scene for the report's place, and line icons for the
parts. All drawn here from simple shapes; nothing is traced from photographs or other artwork.

The cover scene is chosen deterministically (cover_scene): a hand-drawn place from the library
when the report's place names one, otherwise a scene generated for the kind of place and
seeded from its name, so the same place always gets the same drawing.
"""
from __future__ import annotations

import hashlib
import random
import re

INK = "#2B3C2B"
SAGE = "#5A6E5A"
FAINT = "#8A9A8A"
BRONZE = "#B07840"
TAN = "#D4A870"
PAPER = "#F7F5F0"

# The mark exactly as web/landing.html draws it in the nav.
MARK = ('<g transform="translate(10,8)"><ellipse cx="40" cy="38" rx="38" ry="35" fill="#B07840"/>'
        '<ellipse cx="40" cy="46" rx="28" ry="24" fill="#D4A870"/><circle cx="28" cy="30" r="5.5" fill="#2B3C2B"/>'
        '<circle cx="29.5" cy="28.5" r="2" fill="white"/><circle cx="52" cy="30" r="5.5" fill="#2B3C2B"/>'
        '<circle cx="53.5" cy="28.5" r="2" fill="white"/><ellipse cx="40" cy="42" rx="6" ry="4.5" fill="#2B3C2B"/>'
        '<path d="M35 48 Q40 54 45 48" stroke="#2B3C2B" stroke-width="2" fill="none" stroke-linecap="round"/>'
        '<line x1="4" y1="38" x2="22" y2="42" stroke="#2B3C2B" stroke-width="1.8" stroke-linecap="round"/>'
        '<line x1="2" y1="46" x2="20" y2="46" stroke="#2B3C2B" stroke-width="1.8" stroke-linecap="round"/>'
        '<line x1="4" y1="54" x2="22" y2="50" stroke="#2B3C2B" stroke-width="1.8" stroke-linecap="round"/>'
        '<line x1="76" y1="38" x2="58" y2="42" stroke="#2B3C2B" stroke-width="1.8" stroke-linecap="round"/>'
        '<line x1="78" y1="46" x2="60" y2="46" stroke="#2B3C2B" stroke-width="1.8" stroke-linecap="round"/>'
        '<line x1="76" y1="54" x2="58" y2="50" stroke="#2B3C2B" stroke-width="1.8" stroke-linecap="round"/>'
        '<ellipse cx="12" cy="12" rx="9" ry="8" fill="#B07840"/><ellipse cx="68" cy="12" rx="9" ry="8" fill="#B07840"/></g>')


def mark(size: float = 32) -> str:
    return f'<svg class="mark" viewBox="0 0 100 100" width="{size}" height="{size}">{MARK}</svg>'


def lockup(size: float = 32, light: bool = False) -> str:
    word = PAPER if light else INK
    sub = TAN if light else SAGE
    return (f'<span class="lockup">{mark(size)}<span class="lockup-word" style="color:{word}">CASTOR</span>'
            f'<span class="lockup-sub" style="color:{sub}">RESEARCH</span></span>')


# ---- skylines -------------------------------------------------------------------------------
W, H, GROUND = 1000, 260, 236


def _rects(items: list[tuple[float, float, float]], fill: str, windows: bool = False) -> str:
    out = []
    for x, w, h in items:
        out.append(f'<rect x="{x}" y="{GROUND - h}" width="{w}" height="{h}" fill="{fill}"/>')
        if windows and w >= 14 and h >= 30:
            for wy in range(int(GROUND - h + 8), GROUND - 10, 9):
                for wx in range(int(x + 4), int(x + w - 4), 7):
                    out.append(f'<rect x="{wx}" y="{wy}" width="2.4" height="3.6" fill="{PAPER}" opacity=".55"/>')
    return "".join(out)


def _ridge(points: list[tuple[float, float]], fill: str, opacity: float = 1) -> str:
    d = f"M0 {GROUND} " + " ".join(f"L{x} {y}" for x, y in points) + f" L{W} {GROUND} Z"
    return f'<path d="{d}" fill="{fill}" opacity="{opacity}"/>'


def _sun(cx: float, cy: float, r: float) -> str:
    return f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{BRONZE}" opacity=".9"/>'


def _ground(water: bool = False) -> str:
    g = f'<rect x="0" y="{GROUND}" width="{W}" height="{H - GROUND}" fill="{INK}"/>'
    if water:
        g += "".join(f'<line x1="{x}" y1="{GROUND + 9 + (x % 3) * 4}" x2="{x + 38}" y2="{GROUND + 9 + (x % 3) * 4}" '
                     f'stroke="{PAPER}" stroke-width="1.2" opacity=".35"/>' for x in range(40, W, 90))
    return g


def _tree(x: float, h: float, fill: str) -> str:
    return (f'<rect x="{x - 1.2}" y="{GROUND - h * .35}" width="2.4" height="{h * .35}" fill="{fill}"/>'
            f'<ellipse cx="{x}" cy="{GROUND - h * .6}" rx="{h * .28}" ry="{h * .34}" fill="{fill}"/>')


def _house(x: float, w: float, h: float, fill: str) -> str:
    roof = h * .45
    return (f'<path d="M{x} {GROUND} L{x} {GROUND - h} L{x + w / 2} {GROUND - h - roof} L{x + w} {GROUND - h} '
            f'L{x + w} {GROUND} Z" fill="{fill}"/>'
            f'<rect x="{x + w * .38}" y="{GROUND - h * .55}" width="{w * .24}" height="{h * .55}" fill="{PAPER}" opacity=".5"/>')


def _spire(x: float, w: float, h: float, spire: float, fill: str) -> str:
    return (f'<rect x="{x}" y="{GROUND - h}" width="{w}" height="{h}" fill="{fill}"/>'
            f'<path d="M{x - 1} {GROUND - h} L{x + w / 2} {GROUND - h - spire} L{x + w + 1} {GROUND - h} Z" fill="{fill}"/>')


def _svg(body: str, label: str) -> str:
    return (f'<svg class="skyline" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMax meet" role="img" '
            f'aria-label="{label}">{body}</svg>')


def portland() -> str:
    back = _ridge([(120, 236), (360, 120), (395, 92), (430, 120), (640, 236)], INK, .12)
    snow = f'<path d="M372 110 L395 92 L418 110 L405 106 L395 114 L385 106 Z" fill="{PAPER}"/>'
    mid = _rects([(470, 26, 150), (500, 34, 186), (540, 24, 120), (570, 30, 162), (606, 22, 104), (634, 28, 138)], INK, )
    mid = f'<g opacity=".38">{mid}</g>'
    # a quadratic arch is a parabola: control point at 2 * apex - ground puts the apex at y=150
    bridge = (f'<path d="M700 {GROUND} Q790 {2 * 150 - GROUND} 880 {GROUND}" stroke="{INK}" stroke-width="5" fill="none"/>'
              + "".join(f'<line x1="{x}" y1="{GROUND - 6}" x2="{x}" y2="{GROUND - (GROUND - 150) * (1 - ((x - 790) / 90) ** 2)}" '
                        f'stroke="{INK}" stroke-width="1.6"/>' for x in range(718, 870, 16))
              + f'<rect x="690" y="{GROUND - 10}" width="200" height="6" fill="{INK}"/>')
    front = (_rects([(440, 30, 96), (476, 22, 70), (602, 26, 82), (632, 36, 60)], INK, True)
             + "".join(_house(x, 26, 26 + (i % 3) * 6, INK) for i, x in enumerate(range(40, 420, 34)))
             + "".join(_tree(x, 40, INK) for x in (930, 960)))
    return _svg(_sun(820, 70, 30) + back + snow + mid + bridge + front + _ground(True), "Portland skyline with Mount Hood")


def leeds() -> str:
    hills = _ridge([(0, 200), (180, 168), (380, 190), (600, 160), (820, 186), (1000, 170)], INK, .12)
    mid = f'<g opacity=".38">{_rects([(520, 30, 110), (556, 22, 84), (700, 34, 96), (740, 26, 70)], INK)}</g>'
    tower = (f'<path d="M600 {GROUND} L600 {GROUND - 176} L628 {GROUND - 196} L640 {GROUND - 176} L640 {GROUND} Z" fill="{INK}"/>')
    hall = (f'<rect x="380" y="{GROUND - 64}" width="110" height="64" fill="{INK}"/>'
            f'<rect x="420" y="{GROUND - 140}" width="30" height="80" fill="{INK}"/>'
            f'<ellipse cx="435" cy="{GROUND - 140}" rx="18" ry="16" fill="{INK}"/>'
            f'<rect x="433" y="{GROUND - 178}" width="4" height="24" fill="{INK}"/>'
            f'<circle cx="435" cy="{GROUND - 112}" r="7" fill="{PAPER}" opacity=".7"/>'
            + "".join(f'<rect x="{x}" y="{GROUND - 56}" width="6" height="40" fill="{PAPER}" opacity=".45"/>'
                      for x in range(388, 486, 12)))
    terraces = "".join(
        f'<rect x="{x}" y="{GROUND - 30}" width="30" height="30" fill="{INK}"/>'
        f'<rect x="{x + 22}" y="{GROUND - 40}" width="4" height="10" fill="{INK}"/>' for x in range(20, 360, 32))
    front = terraces + hall + tower + _rects([(660, 30, 58), (800, 40, 46), (846, 26, 62)], INK, True)
    front += "".join(_tree(x, 36, INK) for x in (900, 930, 962))
    return _svg(_sun(180, 80, 28) + hills + mid + front + _ground(), "Leeds skyline with town hall clock tower")


def manchester() -> str:
    mid = f'<g opacity=".38">{_rects([(300, 30, 120), (336, 26, 90), (560, 34, 110), (600, 24, 140), (780, 30, 80)], INK)}</g>'
    beetham = (f'<rect x="470" y="{GROUND - 206}" width="26" height="206" fill="{INK}"/>'
               f'<rect x="466" y="{GROUND - 120}" width="34" height="5" fill="{INK}"/>'
               f'<rect x="473" y="{GROUND - 214}" width="20" height="8" fill="{INK}"/>')
    hall = _spire(380, 22, 92, 60, INK) + f'<rect x="350" y="{GROUND - 56}" width="84" height="56" fill="{INK}"/>'
    mills = (f'<rect x="120" y="{GROUND - 62}" width="130" height="62" fill="{INK}"/>'
             + "".join(f'<rect x="{x}" y="{GROUND - 54}" width="8" height="10" fill="{PAPER}" opacity=".45"/>'
                       f'<rect x="{x}" y="{GROUND - 32}" width="8" height="10" fill="{PAPER}" opacity=".45"/>'
                       for x in range(128, 246, 14))
             + f'<path d="M262 {GROUND} L266 {GROUND - 130} L274 {GROUND - 130} L278 {GROUND} Z" fill="{INK}"/>')
    quays = (f'<path d="M680 {GROUND} L680 {GROUND - 70} Q740 {GROUND - 110} 800 {GROUND - 70} L800 {GROUND} Z" fill="{INK}"/>'
             f'<path d="M820 {GROUND} L820 {GROUND - 50} L900 {GROUND - 86} L900 {GROUND} Z" fill="{INK}"/>')
    front = mills + hall + beetham + quays + _rects([(520, 30, 72), (40, 50, 40)], INK, True)
    return _svg(_sun(860, 66, 26) + mid + front + _ground(True), "Manchester and Salford Quays skyline")


def kingston() -> str:
    far = _ridge([(0, 150), (140, 108), (260, 128), (380, 92), (520, 124), (660, 100), (820, 132), (1000, 112)], INK, .12)
    near = _ridge([(0, 196), (220, 176), (460, 194), (700, 172), (1000, 190)], INK, .22)
    church = _spire(470, 24, 70, 70, INK) + f'<rect x="440" y="{GROUND - 40}" width="84" height="40" fill="{INK}"/>'
    houses = "".join(_house(x, 30, 26 + (i % 2) * 8, INK) for i, x in enumerate(list(range(120, 420, 40)) + list(range(560, 720, 40))))
    lighthouse = (f'<rect x="842" y="{GROUND - 46}" width="44" height="46" fill="{INK}"/>'
                  f'<path d="M838 {GROUND - 46} L864 {GROUND - 66} L890 {GROUND - 46} Z" fill="{INK}"/>'
                  f'<rect x="856" y="{GROUND - 86}" width="16" height="22" fill="{INK}"/>'
                  f'<rect x="859" y="{GROUND - 82}" width="10" height="7" fill="{PAPER}" opacity=".7"/>')
    trees = "".join(_tree(x, 34 + (i % 3) * 6, INK) for i, x in enumerate((30, 60, 90, 760, 790)))
    return _svg(_sun(660, 60, 26) + far + near + church + houses + lighthouse + trees + _ground(True),
                "Hudson Valley hills, river and Kingston church spire")


def mesa() -> str:
    mountains = _ridge([(0, 190), (90, 150), (150, 122), (180, 128), (220, 98), (300, 96), (330, 112), (400, 140),
                        (520, 172), (640, 150), (760, 168), (1000, 180)], INK, .16)

    def saguaro(x: float, h: float) -> str:
        return (f'<rect x="{x - 4}" y="{GROUND - h}" width="8" height="{h}" rx="4" fill="{INK}"/>'
                f'<path d="M{x - 4} {GROUND - h * .45} L{x - 14} {GROUND - h * .45} L{x - 14} {GROUND - h * .75}" '
                f'stroke="{INK}" stroke-width="6" fill="none" stroke-linecap="round"/>'
                f'<path d="M{x + 4} {GROUND - h * .55} L{x + 13} {GROUND - h * .55} L{x + 13} {GROUND - h * .82}" '
                f'stroke="{INK}" stroke-width="6" fill="none" stroke-linecap="round"/>')

    def palm(x: float, h: float) -> str:
        fronds = "".join(f'<path d="M{x} {GROUND - h} q{dx} {-10} {dx * 2} {6}" stroke="{INK}" stroke-width="3" fill="none"/>'
                         for dx in (-12, -7, 7, 12))
        return f'<rect x="{x - 1.5}" y="{GROUND - h}" width="3" height="{h}" fill="{INK}"/>' + fronds

    low = _rects([(330, 90, 40), (430, 60, 52), (500, 120, 34), (630, 70, 46), (710, 50, 30)], INK, True)
    return _svg(_sun(760, 76, 34) + mountains + low + saguaro(120, 70) + saguaro(220, 54) + saguaro(880, 64)
                + palm(470, 96) + palm(610, 84) + palm(800, 102) + _ground(), "Mesa and Chandler desert skyline")


def _rng(seed: str) -> random.Random:
    return random.Random(int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16], 16))


def city(seed: str) -> str:
    """A generated skyline: towers behind, a row with lit windows in front."""
    r = _rng(seed)
    back = [(x, r.randint(22, 40), r.randint(80, 190)) for x in range(20, 980, 46)]
    front = [(x, r.randint(26, 44), r.randint(40, 110)) for x in range(10, 990, 52)]
    hills = _ridge([(0, 200), (250, 180 + r.randint(-10, 10)), (520, 196), (800, 176), (1000, 190)], INK, .12)
    sun = _sun(r.choice((160, 420, 760, 860)), r.randint(56, 80), r.randint(24, 32))
    return _svg(sun + hills + f'<g opacity=".38">{_rects(back, INK)}</g>' + _rects(front, INK, True) + _ground(),
                "City skyline")


def town(seed: str) -> str:
    """A generated high street: shopfronts, houses and a spire."""
    r = _rng(seed)
    hills = _ridge([(0, 196), (300, 176), (650, 192), (1000, 172)], INK, .14)
    shops = []
    for x in range(40, 960, 104):
        h = r.choice((48, 56, 64, 72))
        shops.append(f'<rect x="{x}" y="{GROUND - h}" width="92" height="{h}" fill="{INK}"/>'
                     f'<rect x="{x + 8}" y="{GROUND - h + 9}" width="76" height="9" fill="{PAPER}" opacity=".5"/>'
                     f'<rect x="{x + 36}" y="{GROUND - 28}" width="20" height="28" fill="{PAPER}" opacity=".5"/>')
    spire_x = r.choice((180, 480, 760))
    return _svg(_sun(r.choice((140, 640, 880)), 64, 26) + hills + _spire(spire_x, 22, 92, 60, INK) + "".join(shops)
                + _ground(), "A high street")


def rural(seed: str) -> str:
    """Generated countryside: rolling hills, field lines, a farmhouse and trees."""
    r = _rng(seed)
    far = _ridge([(x, 120 + r.randint(-24, 24)) for x in range(0, 1001, 125)], INK, .12)
    near = _ridge([(x, 182 + r.randint(-12, 12)) for x in range(0, 1001, 200)], INK, .24)
    fields = "".join(f'<line x1="{x}" y1="{GROUND - 2}" x2="{x + 260}" y2="{GROUND - 30}" stroke="{PAPER}" '
                     f'stroke-width="1.4" opacity=".35"/>' for x in range(0, 1000, 90))
    farm_x = r.choice((260, 560, 760))
    farm = _house(farm_x, 54, 34, INK) + f'<rect x="{farm_x + 64}" y="{GROUND - 52}" width="22" height="52" rx="11" fill="{INK}"/>'
    trees = "".join(_tree(x, r.randint(30, 46), INK) for x in sorted(r.sample(range(40, 960, 30), 7)))
    return _svg(_sun(r.choice((180, 700, 860)), 70, 28) + far + near + fields + farm + trees + _ground(), "Countryside")


def online(seed: str) -> str:
    """No one place: a quiet network of points over a low horizon."""
    r = _rng(seed)
    nodes = [(r.randint(40, 960), r.randint(40, 190)) for _ in range(14)]
    links = "".join(f'<line x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" stroke="{INK}" stroke-width="1.2" opacity=".28"/>'
                    for i, a in enumerate(nodes) for b in nodes[i + 1:] if abs(a[0] - b[0]) + abs(a[1] - b[1]) < 230)
    dots = "".join(f'<circle cx="{x}" cy="{y}" r="{4 + (i % 3) * 2}" fill="{BRONZE if i % 5 == 0 else INK}"/>'
                   for i, (x, y) in enumerate(nodes))
    hills = _ridge([(0, 214), (330, 204), (700, 216), (1000, 206)], INK, .14)
    return _svg(hills + links + dots + _ground(), "A network of points: a business with no single place")


#: Hand-drawn places, by a word that names them in the report's location.
LIBRARY = {"portland": portland, "leeds": leeds, "manchester": manchester, "salford": manchester,
           "kingston": kingston, "mesa": mesa, "chandler": mesa, "phoenix": mesa}
GENERATED = {"city": city, "town": town, "rural": rural, "online": online}


def cover_scene(place: dict) -> str:
    """The cover drawing for a place: {"name": ..., "kind": "city" | "town" | "rural" | "online"}."""
    name = str(place.get("name") or "")
    words = set(re.findall(r"[a-z]+", name.lower()))
    for word, draw in LIBRARY.items():
        if word in words:
            return draw()
    kind = place.get("kind") if place.get("kind") in GENERATED else ("online" if not name else "city")
    return GENERATED[kind](name or "online")


# ---- part icons (24px line icons) ----------------------------------------------------------
_ICON = {
    "short_answer": '<path d="M5 12l4 4 10-10"/>',
    "your_business": '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M8 15v-3M12 15V9M16 15v-6"/>',
    "customers": '<circle cx="9" cy="8" r="3"/><circle cx="17" cy="9" r="2.4"/><path d="M3 19c0-3.3 2.7-5 6-5s6 1.7 6 5M15 19c0-2 1-3.6 3-3.6s3 1.6 3 3.6"/>',
    "competition": '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
    "size": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5.5"/><circle cx="12" cy="12" r="2"/>',
    "win": '<path d="M12 3l2.6 5.3 5.9.9-4.2 4.1 1 5.8L12 16.4 6.7 19.1l1-5.8L3.5 9.2l5.9-.9z"/>',
    "launch": '<path d="M5 19l4-1 10-10a2.8 2.8 0 0 0-4-4L5 14l-1 4z"/><path d="M13 6l4 4"/>',
    "unknowns": '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .9-1 1.7M12 17h.01"/>',
    "appendix": '<path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4M9 12h7M9 16h7"/>',
}


def icon(part: str, size: int = 22, color: str = BRONZE) -> str:
    body = _ICON.get(part, _ICON["appendix"])
    return (f'<svg class="icon" viewBox="0 0 24 24" width="{size}" height="{size}" fill="none" stroke="{color}" '
            f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')
