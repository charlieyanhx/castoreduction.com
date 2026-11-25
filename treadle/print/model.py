"""The print document: what a printed report is made of, as frozen values.

A pack builds one of these from its report; layout.py turns it into HTML and pdf.py into a
PDF. The model holds words, numbers and drawings that already exist. It has no place for a
judgement, so print cannot add one.

One rule is enforced at construction rather than by the checker: an exhibit cannot exist
without a source line (after exhibitkit: "an exhibit never travels without its source line").
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Union


@dataclass(frozen=True)
class Run:
    """A run of text, optionally a link."""
    text: str
    href: str = ""


Text = tuple[Run, ...]


def text(s: str) -> Text:
    """Plain text as a one-run Text."""
    return (Run(str(s)),)


def plain(t: Text) -> str:
    return "".join(r.text for r in t)


# ---- blocks a section is made of --------------------------------------------------------
@dataclass(frozen=True)
class Para:
    runs: Text


@dataclass(frozen=True)
class Heading:
    text: str


@dataclass(frozen=True)
class Items:
    items: tuple[Text, ...]
    ordered: bool = False


@dataclass(frozen=True)
class Card:
    """A boxed list: kind is "found" (what the research found) or "assumptions"."""
    kind: str
    title: str
    items: tuple[Text, ...]


@dataclass(frozen=True)
class Notice:
    runs: Text


@dataclass(frozen=True)
class Quote:
    runs: Text


@dataclass(frozen=True)
class Chip:
    """A labelled cell: a short tag (kind picks its colour) and the text after it."""
    label: str
    kind: str
    text: str = ""


Cell = Union[str, Chip]


@dataclass(frozen=True)
class Table:
    head: tuple[str, ...]
    rows: tuple[tuple[Cell, ...], ...]
    #: Rows that start a group: index -> the group's title (an open-questions list by part).
    groups: tuple[tuple[int, str], ...] = ()


@dataclass(frozen=True)
class Chart:
    """A drawing made by code. `drawn` are the numbers the drawing shows; `source` the numbers
    it was given. The checker refuses a chart that shows a number it was not given."""
    svg: str
    label: str
    drawn: tuple[float, ...] = ()
    source: tuple[float, ...] = ()


@dataclass(frozen=True)
class Ranked:
    """A chart with a numbered list beside it (a map and its key)."""
    chart: Chart
    items: tuple[tuple[str, str], ...]  # (name, detail)


Body = Union[Table, Chart, Ranked]


@dataclass(frozen=True)
class Exhibit:
    title: str
    body: Body
    source: str
    note: str = ""

    def __post_init__(self) -> None:
        if not str(self.source or "").strip():
            raise ValueError(f"exhibit {self.title!r} has no source line")


@dataclass(frozen=True)
class Tiles:
    tiles: tuple[tuple[str, str], ...]  # (value, label)


@dataclass(frozen=True)
class Rating:
    """A rating on a fixed scale with its reasons: the verdict panel of a report."""
    label: str
    value: str
    scale: tuple[str, ...]
    headline: str
    body: str
    footnote_title: str = ""
    footnote: str = ""

    def __post_init__(self) -> None:
        if self.value not in self.scale:
            raise ValueError(f"rating {self.value!r} is not on its scale {self.scale}")


@dataclass(frozen=True)
class Steps:
    title: str
    items: tuple[tuple[str, str], ...]  # (lead, text)


@dataclass(frozen=True)
class Panel:
    """A small titled block on the lead page: a chart or a short list."""
    title: str
    body: Union[Chart, Items]


@dataclass(frozen=True)
class Columns:
    """Blocks side by side, wider first (lead page only)."""
    blocks: tuple


Block = Union[Para, Heading, Items, Card, Notice, Quote, Exhibit, Tiles, Rating, Steps, Panel, Columns]


# ---- structure ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Section:
    title: str
    blocks: tuple[Block, ...]


@dataclass(frozen=True)
class Part:
    id: str
    title: str
    icon_svg: str
    intro: tuple[Block, ...]
    sections: tuple[Section, ...]


@dataclass(frozen=True)
class Cover:
    kicker: str
    title: str
    subtitle: str
    headline: str
    art_svg: str
    footer_left: str
    footer_right: str
    badge: tuple[str, str] = ()  # (label, value)


@dataclass(frozen=True)
class Lead:
    """The page after the cover: what a reader who reads one page needs."""
    eyebrow: str
    blocks: tuple[Block, ...]


@dataclass(frozen=True)
class Meta:
    title: str
    running: str
    page_size: str  # "A4" or "letter"
    footer_note: str
    lang: str = "en"

    def __post_init__(self) -> None:
        if self.page_size not in ("A4", "letter"):
            raise ValueError(f"page size {self.page_size!r}: A4 or letter")


@dataclass(frozen=True)
class Doc:
    meta: Meta
    cover: Cover
    lead: Lead
    parts: tuple[Part, ...]
    #: (chip kind, chip label, what it means), shown with the contents.
    legend: tuple[tuple[str, str, str], ...]
    disclosures: tuple[tuple[str, str], ...]
    contents: bool = True

    def __post_init__(self) -> None:
        if not self.disclosures:
            raise ValueError("a printed report always carries its disclosures")
