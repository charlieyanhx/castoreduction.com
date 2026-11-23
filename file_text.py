"""The text inside a file a founder attaches, read in code, with no model and no new package.

The survey took one .txt or .md file, read in the browser (2026-11-23). A founder's venture
usually lives in a plan, a deck, a price sheet or a photo of their notes. This reads the
common formats with what is already installed: Office files are zip archives of XML (the
standard library reads them), PDF text comes from pypdf, HTML from BeautifulSoup. Images
and PDFs with no text layer (scans) cannot be read here; they are marked for the model,
which reads them in attachments.py.

Nothing here executes what it reads: no macros, no external entities, no nested archives.
"""
from __future__ import annotations

import csv
import email
import email.policy
import io
import re
import zipfile
from dataclasses import dataclass
from xml.etree import ElementTree

#: One file, and everything a zip may unpack to. A zip bomb is refused before it inflates.
MAX_FILE_BYTES = 15 * 1024 * 1024
MAX_UNPACKED_BYTES = 40 * 1024 * 1024
MAX_FILES = 20
#: Text kept per file: enough for a long plan, bounded for the model that reads it.
MAX_CHARS = 60_000
#: Rows read per spreadsheet sheet and CSV: a price list, not a ledger.
MAX_ROWS = 200
#: A PDF with less text than this per page is a scan, and goes to the model as an image.
SCAN_CHARS_PER_PAGE = 40

TEXT = {".txt", ".md", ".markdown", ".text"}
TABLE = {".csv", ".tsv"}
WEB = {".html", ".htm"}
OFFICE = {".docx", ".pptx", ".xlsx", ".odt", ".odp", ".ods"}
IMAGE = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
         ".webp": "image/webp", ".gif": "image/gif", ".heic": "image/heic",
         ".heif": "image/heif"}
#: What the attach control offers, for the survey's accept attribute.
ACCEPTED = sorted(TEXT | TABLE | WEB | OFFICE | set(IMAGE) | {".pdf", ".eml", ".zip"})
_SKIP = re.compile(r"(^|/)(__MACOSX|\.)|\.ds_store$", re.I)


@dataclass(frozen=True)
class Extracted:
    """What a file held: text read in code, or bytes the model must look at."""
    name: str
    kind: str                 # text, table, web, email, pdf, office, image, scan
    text: str = ""
    media: bytes = b""
    mime: str = ""
    truncated: bool = False
    problem: str = ""         # why nothing could be read, in the reader's words


def suffix(name: str) -> str:
    match = re.search(r"\.[A-Za-z0-9]{1,9}$", name or "")
    return match.group(0).lower() if match else ""


def files_in(name: str, data: bytes) -> list[tuple[str, bytes]]:
    """The files to read: the file itself, or what a zip holds, within the limits."""
    if suffix(name) != ".zip":
        return [(name, data)]
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        return [(name, b"")]
    members = [m for m in archive.infolist()
               if not m.is_dir() and not _SKIP.search(m.filename)
               and suffix(m.filename) != ".zip"]
    if sum(m.file_size for m in members) > MAX_UNPACKED_BYTES:
        raise ValueError("That zip unpacks to more than 40 MB. Attach the files you need "
                         "from it instead.")
    return [(m.filename, archive.read(m)) for m in members[:MAX_FILES]]


def extract(name: str, data: bytes) -> Extracted:
    """The text in one file, or the bytes the model must read, or why neither."""
    ext = suffix(name)
    if not data:
        return Extracted(name, "empty", problem="The file is empty or could not be opened.")
    if len(data) > MAX_FILE_BYTES:
        return Extracted(name, "large", problem="The file is larger than 15 MB.")
    try:
        if ext in IMAGE:
            if not _opens(data, ext):
                return Extracted(name, "error", problem="The image could not be opened; it may "
                                                        "be damaged. Try saving it again.")
            return Extracted(name, "image", media=data, mime=IMAGE[ext])
        if ext == ".pdf":
            return _pdf(name, data)
        if ext in OFFICE:
            return _bounded(name, "office", _office(ext, data))
        if ext in TABLE:
            return _bounded(name, "table", _table(data, "\t" if ext == ".tsv" else ","))
        if ext in WEB:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(_decode(data), "html.parser")
            for tag in soup(["script", "style", "noscript"]):
                tag.decompose()
            return _bounded(name, "web", soup.get_text("\n"))
        if ext == ".eml":
            return _bounded(name, "email", _email(data))
        if ext in TEXT or not ext:
            return _bounded(name, "text", _decode(data))
    except (zipfile.BadZipFile, ElementTree.ParseError, ValueError, KeyError):
        return Extracted(name, "error", problem="The file could not be read; it may be "
                                                "damaged or password protected.")
    return Extracted(name, "unsupported",
                     problem=f"{ext or 'This kind of'} file cannot be read yet.")


def _opens(data: bytes, ext: str) -> bool:
    """Whether an image is whole, checked here rather than by the model, which answered a
    damaged PNG with "Unable to process input image" (2026-11-23). Pillow cannot read
    HEIC without a plugin, so those go to the model unchecked."""
    if ext in (".heic", ".heif"):
        return True
    from PIL import Image
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
        return True
    except Exception:                                        # noqa: BLE001
        return False


def _bounded(name: str, kind: str, text: str) -> Extracted:
    # Tabs stay: they separate a table's columns.
    text = re.sub(r" *\t *", "\t", re.sub(r"[ \r\f\v]+", " ", text))
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    if not text:
        return Extracted(name, kind, problem="No text was found in the file.")
    return Extracted(name, kind, text=text[:MAX_CHARS], truncated=len(text) > MAX_CHARS)


def _decode(data: bytes) -> str:
    for codec in ("utf-8-sig", "utf-16"):
        try:
            return data.decode(codec)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def _pdf(name: str, data: bytes) -> Extracted:
    from pypdf import PdfReader
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            return Extracted(name, "error", problem="The PDF is password protected.")
        pages = [page.extract_text() or "" for page in reader.pages]
    except Exception:                                        # noqa: BLE001
        return Extracted(name, "error", problem="The PDF could not be read.")
    text = "\n\n".join(f"[page {i}]\n{p.strip()}" for i, p in enumerate(pages, 1) if p.strip())
    if len("".join(pages)) < SCAN_CHARS_PER_PAGE * max(len(pages), 1):
        return Extracted(name, "scan", media=data, mime="application/pdf")
    return _bounded(name, "pdf", text)


#: Where each Office format keeps its text, in reading order.
_PARTS = {".docx": r"word/(document|footnotes|endnotes)\.xml$",
          ".pptx": r"ppt/slides/slide(\d+)\.xml$",
          ".odt": r"content\.xml$", ".odp": r"content\.xml$"}


def _office(ext: str, data: bytes) -> str:
    archive = zipfile.ZipFile(io.BytesIO(data))
    names = archive.namelist()
    if ext in (".xlsx", ".ods"):
        return _sheets(archive, names) if ext == ".xlsx" else _paragraphs(
            archive.read("content.xml"))
    parts = [n for n in names if re.search(_PARTS[ext], n)]
    if ext == ".pptx":
        parts.sort(key=lambda n: int(re.search(r"(\d+)\.xml$", n).group(1)))
        return "\n\n".join(f"[slide {i}]\n{_paragraphs(archive.read(p))}"
                           for i, p in enumerate(parts, 1))
    return "\n\n".join(_paragraphs(archive.read(p)) for p in parts)


def _xml(raw: bytes) -> ElementTree.Element:
    # ElementTree never fetches external entities, and a DOCTYPE has no place in an
    # Office part: refusing it closes the entity-expansion door as well.
    if b"<!DOCTYPE" in raw[:2000]:
        raise ValueError("an Office part with a DOCTYPE")
    return ElementTree.fromstring(raw)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _paragraphs(raw: bytes) -> str:
    """Paragraph text of a WordprocessingML, DrawingML or OpenDocument part."""
    out = []
    for node in _xml(raw).iter():
        if _local(node.tag) in ("p", "h"):
            words = "".join(node.itertext())
            if words.strip():
                out.append(words.strip())
    return "\n".join(out)


def _sheets(archive: zipfile.ZipFile, names: list[str]) -> str:
    shared = []
    if "xl/sharedStrings.xml" in names:
        for item in _xml(archive.read("xl/sharedStrings.xml")):
            shared.append("".join(t.text or "" for t in item.iter() if _local(t.tag) == "t"))
    sheets = sorted((n for n in names if re.match(r"xl/worksheets/sheet\d+\.xml$", n)),
                    key=lambda n: int(re.search(r"(\d+)\.xml$", n).group(1)))
    out = []
    for i, part in enumerate(sheets, 1):
        rows = []
        for row in _xml(archive.read(part)).iter():
            if _local(row.tag) != "row":
                continue
            cells = []
            for cell in row:
                value = next((v.text for v in cell.iter() if _local(v.tag) in ("v", "t")), "")
                if cell.get("t") == "s" and value and value.isdigit():
                    value = shared[int(value)] if int(value) < len(shared) else ""
                cells.append(value or "")
            if any(c.strip() for c in cells):
                rows.append("\t".join(cells).rstrip())
            if len(rows) >= MAX_ROWS:
                break
        if rows:
            out.append(f"[sheet {i}]\n" + "\n".join(rows))
    return "\n\n".join(out)


def _table(data: bytes, delimiter: str) -> str:
    reader = csv.reader(io.StringIO(_decode(data)), delimiter=delimiter)
    rows = []
    for row in reader:
        if any(cell.strip() for cell in row):
            rows.append("\t".join(cell.strip() for cell in row))
        if len(rows) >= MAX_ROWS:
            break
    return "\n".join(rows)


def _email(data: bytes) -> str:
    message = email.message_from_bytes(data, policy=email.policy.default)
    body = message.get_body(preferencelist=("plain", "html"))
    text = body.get_content() if body else ""
    if body is not None and body.get_content_type() == "text/html":
        from bs4 import BeautifulSoup
        text = BeautifulSoup(text, "html.parser").get_text("\n")
    head = f"Subject: {message.get('subject', '')}\nFrom: {message.get('from', '')}"
    return f"{head}\n\n{text}"
