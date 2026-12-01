"""A print theme: the brand's colour tokens, its fonts and its lockup.

The layout's CSS reads only CSS variables, so a theme changes the look without touching the
layout. Fonts are embedded in the HTML as data URIs, so the page renders the same on any
machine with no network and no installed fonts.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path

#: Every token layout.css reads. A theme must give each one.
TOKENS = ("ink", "ink-2", "sage", "faint", "paper", "well", "accent", "accent-ink", "accent-soft",
          "line", "ok", "danger", "warn", "warn-bg", "warn-line", "cover-foot", "cover-foot-ink")


@dataclass(frozen=True)
class FontFile:
    family: str
    path: Path
    weight: str = "100 900"
    style: str = "normal"


@dataclass(frozen=True)
class Theme:
    name: str
    tokens: tuple[tuple[str, str], ...]
    fonts: tuple[FontFile, ...]
    #: Font stacks: text and display. The first family should be one of `fonts`.
    family: str
    #: The brand's mark and name as inline markup, for a light ground and a dark one.
    lockup: str
    lockup_dark: str = ""

    def __post_init__(self) -> None:
        given = {k for k, _ in self.tokens}
        missing = [t for t in TOKENS if t not in given]
        if missing:
            raise ValueError(f"theme {self.name!r} is missing tokens: {', '.join(missing)}")
        for f in self.fonts:
            if not f.path.is_file():
                raise FileNotFoundError(f"theme {self.name!r}: font file {f.path} not found")

    def css(self) -> str:
        faces = []
        for f in self.fonts:
            data = base64.b64encode(f.path.read_bytes()).decode()
            fmt = "woff2" if f.path.suffix == ".woff2" else "truetype"
            faces.append(f'@font-face{{font-family:"{f.family}";src:url(data:font/{fmt};base64,{data}) '
                         f'format("{fmt}");font-weight:{f.weight};font-style:{f.style};}}')
        tokens = "".join(f"--{k}:{v};" for k, v in self.tokens)
        return "".join(faces) + f":root{{{tokens}--family:{self.family};}}"
