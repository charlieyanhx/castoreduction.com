"""A section's web HTML (render._section_html, after render.for_reader) as print blocks.

Each analysis module draws its own tables for the web page (render_data). Print reads that
same output instead of drawing the tables a second time, so the web page and the PDF show
the same rows in the same words. The HTML is this pack's own, in a small fixed vocabulary:
h3, h4, p, ul, ol, li, table, blockquote, div.notice, span.badge and links.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from html.parser import HTMLParser

from treadle.print import Card, Chip, Heading, Items, Notice, Para, Quote, Run, Text

#: The legend's labels, and the chip colour each one takes.
CHIP_KINDS = {"You said": "accent", "Founder": "accent", "Worked out": "ink", "Sourced": "ok", "Estimate": "warn"}
_VOID = {"br", "img", "hr", "meta", "link", "input"}
#: A paragraph longer than this reads as a wall: the Clearline IT summary ran to about
#: 2,600 characters with its open questions numbered inline (2026-11-25).
LONG_PARA = 600
SENTENCES_PER_PARA = 3
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9$£€\"(])")


@dataclass
class _Node:
    tag: str
    attrs: dict
    children: list

    def text(self) -> str:
        return "".join(c if isinstance(c, str) else c.text() for c in self.children)

    def cls(self) -> set[str]:
        return set((self.attrs.get("class") or "").split())


class _Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _Node("root", {}, [])
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = _Node(tag, dict(attrs), [])
        self.stack[-1].children.append(node)
        if tag not in _VOID:
            self.stack.append(node)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].children.append(data)


@dataclass(frozen=True)
class RawTable:
    """A table before the adapter gives it an exhibit title and source line."""
    head: tuple[str, ...]
    rows: tuple[tuple, ...]
    after_heading: str = ""
    lead_in: str = ""


def _squash(s: str) -> str:
    return " ".join(s.split())


def runs(node: _Node) -> Text:
    out: list[Run] = []

    def walk(n) -> None:
        if isinstance(n, str):
            out.append(Run(n))
        elif n.tag == "a" and n.attrs.get("href", "").startswith(("http://", "https://")):
            out.append(Run(_squash(n.text()), n.attrs["href"]))
        else:
            for c in n.children:
                walk(c)

    walk(node)
    merged: list[Run] = []
    for r in out:
        if merged and not r.href and not merged[-1].href:
            merged[-1] = Run(merged[-1].text + r.text)
        else:
            merged.append(r)
    result = []
    for r in merged:
        if r.href:
            result.append(r)
            continue
        body = _squash(r.text)
        lead = " " if r.text[:1].isspace() and result else ""
        tail = " " if r.text[-1:].isspace() else ""
        if body or lead:
            result.append(Run(lead + body + (tail if body else "")))
    if result and not result[-1].href:
        result[-1] = Run(result[-1].text.rstrip())
    return tuple(r for r in result if r.text or r.href)


def _cell(td: _Node):
    badge = next((c for c in td.children if isinstance(c, _Node) and "badge" in c.cls()), None)
    if badge is None:
        return _squash(td.text())
    label = _squash(badge.text())
    rest = _squash("".join(c if isinstance(c, str) else c.text() for c in td.children if c is not badge))
    return Chip(label=label, kind=CHIP_KINDS.get(label, "ink"), text=rest)


def _table(node: _Node, after_heading: str, lead_in: str) -> RawTable:
    head = tuple(_squash(th.text()) for th in _find_all(node, "th"))
    body = next((c for c in node.children if isinstance(c, _Node) and c.tag == "tbody"), node)
    rows = tuple(tuple(_cell(td) for td in _children(tr, "td")) for tr in _find_all(body, "tr")
                 if _children(tr, "td"))
    return RawTable(head=head, rows=rows, after_heading=after_heading, lead_in=lead_in)


def _children(node: _Node, tag: str) -> list[_Node]:
    return [c for c in node.children if isinstance(c, _Node) and c.tag == tag]


def _find_all(node: _Node, tag: str) -> list[_Node]:
    found = []
    for c in node.children:
        if isinstance(c, _Node):
            if c.tag == tag:
                found.append(c)
            found.extend(_find_all(c, tag))
    return found


def blocks(html: str) -> list:
    """Print blocks for one section's HTML. The h3 title is left out: the adapter has it."""
    tree = _Tree()
    tree.feed(html)
    tree.close()
    nodes = [c for c in tree.root.children if isinstance(c, _Node)]
    out: list = []
    heading, lead_in, i = "", "", 0
    while i < len(nodes):
        n = nodes[i]
        nxt = nodes[i + 1] if i + 1 < len(nodes) else None
        if n.tag == "h3":
            pass
        elif n.tag == "h4":
            title = _squash(n.text())
            if title in ("What the research found", "Assumptions") and nxt is not None and nxt.tag == "ul":
                out.append(Card(kind="found" if title.startswith("What") else "assumptions", title=title,
                                items=tuple(runs(li) for li in _children(nxt, "li"))))
                i += 2
                continue
            heading = title
            out.append(Heading(title))
        elif n.tag in ("p", "div") and ({"notice"} & n.cls()):
            items = _find_all(n, "li")
            if items:
                lead = _squash("".join(c.text() if isinstance(c, _Node) and c.tag == "strong" else "" for c in n.children))
                out.append(Notice(((Run((lead + ": " if lead else "") + "; ".join(_squash(li.text()) for li in items) + ".")),)))
            else:
                out.append(Notice(runs(n)))
        elif n.tag == "p":
            text = _squash(n.text())
            if text.endswith(":") and len(text) < 90 and nxt is not None and nxt.tag == "table":
                lead_in = text[:-1]
            elif text:
                out.extend(_readable(runs(n)))
        elif n.tag in ("ul", "ol"):
            out.append(Items(items=tuple(runs(li) for li in _children(n, "li")), ordered=n.tag == "ol"))
        elif n.tag == "blockquote":
            out.append(Quote(runs(n)))
        elif n.tag == "table":
            out.append(_table(n, heading, lead_in))
            lead_in = ""
        elif n.tag == "div":
            out.extend(blocks("".join(_html(c) for c in n.children)))
        i += 1
    return out


def _sentences(text: str) -> list[str]:
    return [x for x in _SENTENCE_END.split(text) if x.strip()]


def _paras(text: str) -> list:
    said = _sentences(text)
    return [Para((Run(" ".join(said[i:i + SENTENCES_PER_PARA])),))
            for i in range(0, len(said), SENTENCES_PER_PARA)]


def _enumerated(text: str) -> tuple[str, list[str], str] | None:
    """The text before an inline "1. ... 2. ..." run, its items and what follows the last
    one, or None. An item number starts the text or follows a sentence or a colon, so
    "Year 1. In Year 2." is not taken for a list."""
    marks, pos = [], 0
    for n in range(1, 21):
        m = re.compile(rf"(?:^|(?<=[.:;]\s)){n}\.\s+(?=[A-Z])").search(text, pos)
        if not m:
            break
        marks.append(m)
        pos = m.end()
    if len(marks) < 2:
        return None
    ends = [m.start() for m in marks[1:]] + [len(text)]
    items = [text[m.end():end].strip() for m, end in zip(marks, ends)]
    last = _sentences(items[-1])
    items[-1], tail = " ".join(last[:2]), " ".join(last[2:])
    return text[:marks[0].start()].strip(), items, tail


def _readable(text_runs: Text) -> list:
    """One paragraph as the reader should meet it: whole when short or linked, otherwise
    in paragraphs of a few sentences with any inline numbered run set out as a list."""
    text = "".join(r.text for r in text_runs)
    if len(text) <= LONG_PARA or any(r.href for r in text_runs):
        return [Para(text_runs)]
    found = _enumerated(text)
    if not found:
        return _paras(text)
    head, items, tail = found
    return ((_paras(head) if head else [])
            + [Items(items=tuple((Run(i),) for i in items), ordered=True)]
            + (_paras(tail) if tail else []))


def _html(n) -> str:
    """A node back to HTML, for a wrapper div whose children are blocks."""
    if isinstance(n, str):
        from html import escape
        return escape(n)
    attrs = "".join(f' {k}="{v}"' for k, v in n.attrs.items() if v is not None)
    return f"<{n.tag}{attrs}>" + "".join(_html(c) for c in n.children) + f"</{n.tag}>"
