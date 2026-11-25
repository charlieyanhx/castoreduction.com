"""Castor's print theme: the colours of web/brand.css, Inter, and the site's lockup."""
from __future__ import annotations

from pathlib import Path

from treadle.print import FontFile, Theme

from . import art

_ASSETS = Path(__file__).resolve().parent / "assets"

CASTOR = Theme(
    name="castor",
    tokens=(("ink", "#2B3C2B"), ("ink-2", "#3B5140"), ("sage", "#5A6E5A"), ("faint", "#8A9A8A"),
            ("paper", "#F7F5F0"), ("well", "#EFEDE6"), ("accent", "#B07840"), ("accent-ink", "#8A5C2E"),
            ("accent-soft", "#D4A870"), ("line", "#E2DED6"), ("ok", "#3F6B47"), ("danger", "#8C3626"),
            ("warn", "#8A5A12"), ("warn-bg", "#FBF3E4"), ("warn-line", "#E4CFA6"),
            ("cover-foot", "#2B3C2B"), ("cover-foot-ink", "#C9D3C6")),
    fonts=(FontFile("Inter", _ASSETS / "Inter-Variable.woff2"),
           FontFile("Inter", _ASSETS / "Inter-Italic-Variable.woff2", style="italic")),
    family='Inter, "Helvetica Neue", Arial, sans-serif',
    lockup=art.lockup(34),
)
