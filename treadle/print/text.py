"""A print document as plain text, in reading order: what a reader of the page sees, for a
model that answers questions about it (the workshop) or a test that reads it.

Tables become one line per row with their headings; charts become their caption, since what
they draw is in the tables beside them. Exhibits keep their numbers and source lines, so an
answer can point at "Exhibit 4" the way the page does.
"""
from __future__ import annotations

from .model import (Card, Chart, Chip, Columns, Doc, Exhibit, Heading, Items, Notice, Panel, Para, Quote, Ranked,
                    Rating, Steps, Table, Tiles, plain)


def _cell(c) -> str:
    return c if isinstance(c, str) else f"{c.label}: {c.text}".strip(": ")


class _Text:
    def __init__(self) -> None:
        self.lines: list[str] = []
        self.n = 0

    def block(self, b) -> None:
        out = self.lines
        if isinstance(b, Para):
            out.append(plain(b.runs))
        elif isinstance(b, Heading):
            out.append(f"\n{b.text}")
        elif isinstance(b, Items):
            out += [f"- {plain(i)}" for i in b.items]
        elif isinstance(b, Card):
            out.append(f"{b.title}:")
            out += [f"- {plain(i)}" for i in b.items]
        elif isinstance(b, (Notice, Quote)):
            out.append(plain(b.runs))
        elif isinstance(b, Tiles):
            out += [f"{v}: {label}" for v, label in b.tiles]
        elif isinstance(b, Rating):
            out.append(f"{b.label}: {b.value} (scale: {', '.join(b.scale)}). {b.headline} {b.body}")
            if b.footnote:
                out.append(f"{b.footnote_title}: {b.footnote}")
        elif isinstance(b, Steps):
            out.append(f"{b.title}:")
            out += [f"- {lead} {t}" for lead, t in b.items]
        elif isinstance(b, Panel):
            if isinstance(b.body, Items):
                out.append(f"{b.title}:")
                out += [f"- {plain(i)}" for i in b.body.items]
        elif isinstance(b, Columns):
            for x in b.blocks:
                self.block(x)
        elif isinstance(b, Exhibit):
            self.n += 1
            out.append(f"Exhibit {self.n}: {b.title}")
            body = b.body
            if isinstance(body, Table):
                groups = dict(body.groups)
                out.append(" | ".join(body.head))
                for i, row in enumerate(body.rows):
                    if i in groups:
                        out.append(f"[{groups[i]}]")
                    out.append(" | ".join(_cell(c) for c in row))
            elif isinstance(body, Ranked):
                out += [f"{i}. {name} ({detail})" for i, (name, detail) in enumerate(body.items, 1)]
            elif isinstance(body, Chart):
                out.append(f"(chart: {body.label})")
            if b.note:
                out.append(f"Note: {b.note}")
            out.append(f"Source: {b.source}")


def as_text(doc: Doc) -> str:
    t = _Text()
    t.lines += [f"{doc.cover.title}, {doc.cover.subtitle}", doc.cover.headline, "", doc.lead.eyebrow.upper()]
    for b in doc.lead.blocks:
        t.block(b)
    for i, part in enumerate(doc.parts, 1):
        t.lines.append(f"\n## Part {i}: {part.title}")
        for b in part.intro:
            t.block(b)
        for s in part.sections:
            t.lines.append(f"\n### {s.title}")
            for b in s.blocks:
                t.block(b)
    return "\n".join(line for line in t.lines if line is not None).strip() + "\n"
