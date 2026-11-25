"""A print document as one self-contained HTML page: fonts embedded, every value escaped,
exhibits numbered in document order, the running header and footer in @page rules.

Deterministic: the same Doc and Theme give the same bytes. Nothing here reads a clock,
a random source, the network or the environment.
"""
from __future__ import annotations

import re
from html import escape
from pathlib import Path

from .model import (Card, Chart, Chip, Columns, Doc, Exhibit, Heading, Items, Notice, Panel, Para, Part,
                    Quote, Rating, Steps, Table, Text, Tiles)
from .theme import Theme

_CSS = (Path(__file__).with_name("layout.css")).read_text(encoding="utf-8")
_NUMERIC = re.compile(r"[\d.,%$£€+\- ]+")


def _e(s: str) -> str:
    return escape(str(s), quote=True)


def _css_string(s: str) -> str:
    """A value for a CSS `content:` string."""
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def runs(t: Text) -> str:
    return "".join(f'<a href="{_e(r.href)}">{_e(r.text)}</a>' if r.href else _e(r.text) for r in t)


class _Layout:
    def __init__(self, doc: Doc, theme: Theme):
        self.doc, self.theme, self.n = doc, theme, 0

    # ---- blocks ----
    def block(self, b) -> str:
        if isinstance(b, Para):
            return f"<p>{runs(b.runs)}</p>"
        if isinstance(b, Heading):
            return f"<h4>{_e(b.text)}</h4>"
        if isinstance(b, Items):
            tag = "ol" if b.ordered else "ul"
            return f"<{tag}>" + "".join(f"<li>{runs(i)}</li>" for i in b.items) + f"</{tag}>"
        if isinstance(b, Card):
            items = "".join(f"<li>{runs(i)}</li>" for i in b.items)
            return f'<aside class="card card-{_e(b.kind)}"><h5>{_e(b.title)}</h5><ul>{items}</ul></aside>'
        if isinstance(b, Notice):
            return f'<div class="notice">{runs(b.runs)}</div>'
        if isinstance(b, Quote):
            return f'<blockquote class="quote">{runs(b.runs)}</blockquote>'
        if isinstance(b, Exhibit):
            return self.exhibit(b)
        if isinstance(b, Tiles):
            return '<div class="tiles">' + "".join(
                f'<div class="tile"><div class="tile-v">{_e(v)}</div><div class="tile-l">{_e(lab)}</div></div>'
                for v, lab in b.tiles) + "</div>"
        if isinstance(b, Rating):
            return self.rating(b)
        if isinstance(b, Steps):
            items = "".join(f"<li><strong>{_e(lead)}</strong> {_e(t)}</li>" for lead, t in b.items)
            return f'<div class="panel"><h5>{_e(b.title)}</h5><ol class="steps">{items}</ol></div>'
        if isinstance(b, Panel):
            inner = b.body.svg if isinstance(b.body, Chart) else self.block(b.body)
            return f'<div class="panel"><h5>{_e(b.title)}</h5>{inner}</div>'
        if isinstance(b, Columns):
            return '<div class="cols">' + "".join(f"<div>{self.block(x)}</div>" for x in b.blocks) + "</div>"
        raise TypeError(f"no layout for {type(b).__name__}")

    def rating(self, r: Rating) -> str:
        scale = "".join(f'<i class="{"on" if s == r.value else ""}">{_e(s)}</i>' for s in r.scale)
        foot = (f'<p class="rfoot"><span>{_e(r.footnote_title)}</span>{_e(r.footnote)}</p>' if r.footnote else "")
        return (f'<div class="rating"><div class="rating-side"><span class="rlabel">{_e(r.label)}</span>'
                f'<span class="rvalue">{_e(r.value)}</span><div class="scale">{scale}</div></div>'
                f'<div class="rating-text"><p class="rhead">{_e(r.headline)}</p><p>{_e(r.body)}</p>{foot}</div></div>')

    def table(self, t: Table) -> str:
        groups = dict(t.groups)
        head = "".join(f"<th>{_e(h)}</th>" for h in t.head)
        rows = []
        for i, row in enumerate(t.rows):
            if i in groups:
                rows.append(f'<tr class="group"><td colspan="{len(t.head)}">{_e(groups[i])}</td></tr>')
            cells = []
            for c in row:
                if isinstance(c, Chip):
                    cells.append(f'<td><span class="chip chip-{_e(c.kind)}">{_e(c.label)}</span> {_e(c.text)}</td>')
                else:
                    num = bool(c) and _NUMERIC.fullmatch(c) is not None
                    cells.append(f'<td class="num">{_e(c)}</td>' if num else f"<td>{_e(c)}</td>")
            rows.append("<tr>" + "".join(cells) + "</tr>")
        wide = " wide" if len(t.head) >= 5 else ""
        return f'<table class="data{wide}"><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table>'

    def exhibit(self, x: Exhibit) -> str:
        self.n += 1
        if isinstance(x.body, Table):
            body, drawn = self.table(x.body), ""
        elif isinstance(x.body, Chart):
            body, drawn = x.body.svg, " drawn"
        else:
            items = "".join(f"<li><span>{i}</span>{_e(name)}<em>{_e(detail)}</em></li>"
                            for i, (name, detail) in enumerate(x.body.items, 1))
            body, drawn = f'<div class="ranked">{x.body.chart.svg}<ol>{items}</ol></div>', " drawn"
        note = f'<p class="ex-note">{_e(x.note)}</p>' if x.note else ""
        return (f'<figure class="exhibit{drawn}" id="exhibit-{self.n}"><figcaption><span class="ex-n">Exhibit {self.n}</span>'
                f'<span class="ex-t">{_e(x.title)}</span></figcaption>{body}{note}'
                f'<p class="ex-src">Source: {_e(x.source)}</p></figure>')

    # ---- pages ----
    def cover(self) -> str:
        c = self.doc.cover
        badge = (f'<div class="badge"><span>{_e(c.badge[0])}</span>{_e(c.badge[1])}</div>' if c.badge else "")
        return (f'<section class="cover"><header class="cover-top">{self.theme.lockup}'
                f'<span class="cover-eyebrow">{_e(self.doc.meta.title)}</span></header>'
                f'<div class="cover-body"><p class="kicker">{_e(c.kicker)}</p>'
                f'<h1><span>{_e(c.title)}</span><span class="h1-second">{_e(c.subtitle)}</span></h1>{badge}'
                f'<p class="cover-headline">{_e(c.headline)}</p></div>'
                f'<div class="cover-art">{c.art_svg}</div>'
                f'<footer class="cover-foot"><span>{_e(c.footer_left)}</span><span>{_e(c.footer_right)}</span></footer></section>')

    def lead(self) -> str:
        lead = self.doc.lead
        return f'<section class="lead" id="summary"><p class="eyebrow">{_e(lead.eyebrow)}</p>{"".join(self.block(b) for b in lead.blocks)}</section>'

    def contents(self) -> str:
        items = []
        for i, p in enumerate(self.doc.parts, 1):
            secs = " · ".join(_e(s.title) for s in p.sections)
            items.append(f'<li><span class="toc-n">{i:02d}</span>{p.icon_svg}<div><strong><a href="#{_e(p.id)}">{_e(p.title)}</a></strong>'
                         f'<span class="toc-s">{secs}</span></div></li>')
        legend = "".join(f'<span class="chip chip-{_e(kind)}">{_e(label)}</span> {_e(desc)}<br>'
                         for kind, label, desc in self.doc.legend)
        legend_html = f'<div class="legend"><h5>How to read the labels</h5><p>{legend}</p></div>' if legend else ""
        return f'<section class="contents"><p class="eyebrow">Contents</p><ol class="toc">{"".join(items)}</ol>{legend_html}</section>'

    def part(self, i: int, p: Part) -> str:
        head = f'<header class="part-head"><span class="part-n">{i:02d}</span>{p.icon_svg}<h2>{_e(p.title)}</h2></header>'
        intro = "".join(self.intro_block(b) for b in p.intro)
        secs = "".join(f'<section class="sec"><p class="sec-eyebrow">{_e(p.title)}</p><h3>{_e(s.title)}</h3>'
                       f'{"".join(self.block(b) for b in s.blocks)}</section>' for s in p.sections)
        return f'<section class="part" id="{_e(p.id)}">{head}{intro}{secs}</section>'

    def intro_block(self, b) -> str:
        if isinstance(b, Rating):  # in the body, a rating reads as one line and its reasons
            return (f'<div class="rating-inline"><span class="rlabel">{_e(b.label)}: {_e(b.value)}</span>'
                    f'<p>{_e(b.headline)} {_e(b.body)}</p></div>')
        return self.block(b)

    def disclosures(self) -> str:
        items = "".join(f"<h4>{n}. {_e(t)}</h4><p>{_e(body)}</p>" for n, (t, body) in enumerate(self.doc.disclosures, 1))
        return f'<section class="disclosures"><p class="eyebrow">Important information</p><h2>Disclosures</h2>{items}</section>'

    def page_css(self) -> str:
        m = self.doc.meta
        box = "font: {w} {s} var(--family); color: {c}; vertical-align: {v}; padding-{p}: 5mm;"
        return (f"@page{{size:{m.page_size};margin:22mm 18mm 20mm 18mm;"
                f"@top-left{{content:{_css_string(m.running)};{box.format(w=500, s='7.5pt', c='var(--faint)', v='bottom', p='bottom')}}}"
                f"@top-right{{content:{_css_string(m.title)};{box.format(w=600, s='7pt', c='var(--accent)', v='bottom', p='bottom')}"
                f"letter-spacing:.14em;text-transform:uppercase;}}"
                f"@bottom-left{{content:{_css_string(m.footer_note)};{box.format(w=400, s='7pt', c='var(--faint)', v='top', p='top')}}}"
                f"@bottom-right{{content:counter(page);{box.format(w=700, s='8pt', c='var(--ink)', v='top', p='top')}}}}}"
                "@page cover{margin:0;@top-left{content:none}@top-right{content:none}"
                "@bottom-left{content:none}@bottom-right{content:none}}")

    def html(self) -> str:
        d = self.doc
        body = ('<main class="doc">' + self.cover() + self.lead() + (self.contents() if d.contents else "")
                + "".join(self.part(i, p) for i, p in enumerate(d.parts, 1)) + self.disclosures() + "</main>")
        return (f'<!doctype html><html lang="{_e(d.meta.lang)}"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width,initial-scale=1">'
                f"<title>{_e(d.cover.title)} | {_e(d.meta.title)}</title>"
                f"<style>{self.theme.css()}{self.page_css()}{_CSS}</style></head><body>{body}</body></html>")


def to_html(doc: Doc, theme: Theme) -> str:
    """The document as one self-contained HTML page."""
    return _Layout(doc, theme).html()
