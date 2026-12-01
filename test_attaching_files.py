"""Files attached to the survey (file_text.py, attachments.py, POST /intake/read-file),
added 2026-11-23. Reading uses what is installed; the model judges who wrote each file,
and only text found word for word in the file reaches the survey."""
from __future__ import annotations

import io
import os
import re
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import attachments
import file_text

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def _zip(parts: dict[str, str | bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, body in parts.items():
            z.writestr(name, body)
    return buf.getvalue()


def docx(*paras: str) -> bytes:
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paras)
    return _zip({"word/document.xml": f'<w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>'})


def pptx(*slides: str) -> bytes:
    return _zip({f"ppt/slides/slide{i}.xml":
                 f'<p:sld xmlns:p="p" xmlns:a="{A}"><a:p><a:r><a:t>{t}</a:t></a:r></a:p></p:sld>'
                 for i, t in enumerate(slides, 1)})


def xlsx(rows: list[list[str]]) -> bytes:
    shared = sorted({c for r in rows for c in r})
    sst = "".join(f"<si><t>{c}</t></si>" for c in shared)
    cells = "".join("<row>" + "".join(f'<c t="s"><v>{shared.index(c)}</v></c>' for c in r)
                    + "</row>" for r in rows)
    return _zip({"xl/sharedStrings.xml": f'<sst xmlns="{S}">{sst}</sst>',
                 "xl/worksheets/sheet1.xml":
                 f'<worksheet xmlns="{S}"><sheetData>{cells}</sheetData></worksheet>'})


def pdf(text: str) -> bytes:
    """A one-page PDF with a text layer, written by hand (no PDF writer is installed)."""
    stream = f"BT /F1 12 Tf 40 700 Td ({text}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objs) + 1, xref)


class ReadingFormats(unittest.TestCase):
    def test_office_files_are_read_with_the_standard_library(self):
        self.assertIn("We sell restored lamps.", file_text.extract("plan.docx", docx(
            "We sell restored lamps.", "Each lamp is 90 pounds.")).text)
        deck = file_text.extract("deck.pptx", pptx("Problem", "Our price: 90 pounds")).text
        self.assertLess(deck.index("[slide 1]"), deck.index("[slide 2]"))
        sheet = file_text.extract("costs.xlsx", xlsx([["Item", "Cost"], ["Rent", "400"]])).text
        self.assertIn("Rent\t400", sheet)

    def test_text_formats(self):
        self.assertEqual(file_text.extract("notes.md", b"# Notes\nWe sell lamps.").text,
                         "# Notes\nWe sell lamps.")
        self.assertIn("Rent\t400", file_text.extract("c.csv", b"Item,Cost\nRent,400\n").text)
        page = file_text.extract("p.html", b"<p>Lamps</p><script>bad()</script>").text
        self.assertEqual(page, "Lamps")
        mail = file_text.extract("m.eml", b"Subject: Prices\nFrom: me@x.test\n\nLamps are 90.")
        self.assertIn("Subject: Prices", mail.text)
        self.assertIn("Lamps are 90.", mail.text)

    def test_a_pdf_with_text_is_read_and_a_scan_goes_to_the_model(self):
        found = file_text.extract("plan.pdf", pdf("We restore lamps for hotels across the "
                                                  "county and charge ninety pounds each."))
        self.assertEqual(found.kind, "pdf")
        self.assertIn("charge ninety pounds", found.text)
        scan = file_text.extract("scan.pdf", pdf(""))
        self.assertEqual((scan.kind, scan.mime), ("scan", "application/pdf"))

    def test_images_go_to_the_model_and_a_damaged_one_never_does(self):
        found = file_text.extract("notes.HEIC", b"\x00" * 10)
        self.assertEqual((found.kind, found.mime), ("image", "image/heic"))
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (40, 20), "white").save(buf, "PNG")
        self.assertEqual(file_text.extract("ok.png", buf.getvalue()).kind, "image")
        damaged = file_text.extract("bad.png", buf.getvalue()[:-40] + b"x" * 40)
        self.assertIn("damaged", damaged.problem)

    def test_what_cannot_be_read_says_why(self):
        self.assertIn("cannot be read yet", file_text.extract("a.exe", b"MZ").problem)
        self.assertIn("empty", file_text.extract("a.txt", b"").problem)
        big = file_text.extract("a.txt", b"x" * (file_text.MAX_FILE_BYTES + 1))
        self.assertIn("15 MB", big.problem)
        self.assertIn("damaged", file_text.extract("a.docx", b"not a zip").problem)

    def test_an_office_part_with_a_doctype_is_refused(self):
        evil = _zip({"word/document.xml": '<!DOCTYPE x [<!ENTITY a "b">]><w:document/>'})
        self.assertTrue(file_text.extract("x.docx", evil).problem)

    def test_long_text_is_cut_and_says_so(self):
        found = file_text.extract("a.txt", b"word " * 20_000)
        self.assertTrue(found.truncated)
        self.assertEqual(len(found.text), file_text.MAX_CHARS)


class Zips(unittest.TestCase):
    def test_a_zip_gives_its_files_without_hidden_ones_or_nested_zips(self):
        data = _zip({"plan/notes.txt": "We sell lamps.", "__MACOSX/._notes.txt": "x",
                     "plan/.DS_Store": "x", "inner.zip": _zip({"a.txt": "a"})})
        self.assertEqual([n for n, _ in file_text.files_in("plan.zip", data)],
                         ["plan/notes.txt"])

    def test_a_zip_bomb_is_refused_before_it_inflates(self):
        data = _zip({"big.txt": b"\0" * (file_text.MAX_UNPACKED_BYTES + 1)})
        self.assertLess(len(data), 200_000)
        with self.assertRaises(ValueError):
            file_text.files_in("bomb.zip", data)
        result = attachments.read("bomb.zip", data, model=lambda s, u: {})
        self.assertIn("40 MB", result[0]["problem"])


SOURCE = ("We restore vintage lamps for boutique hotels. Each lamp costs the hotel £90. "
          "Our parts cost about £25 a lamp.")


def founder_says(**over):
    answer = {"author": "founder", "reason": "Their own plan.",
              "passages": ["We restore vintage lamps for boutique hotels.",
                           "Each lamp costs the hotel  £90.",          # spacing differs
                           "We fix lamps for hotels at ninety pounds."],  # reworded
              "figures": []}
    return {**answer, **over}


class Judging(unittest.TestCase):
    def test_a_short_file_of_the_founders_goes_in_whole_caveats_and_all(self):
        # 2026-11-23: a picked few sentences dropped "I am not sure yet what insurance will
        # cost", and with it the warning that break-even leaves a cost out.
        text = SOURCE + "\nI am not sure yet what insurance will cost.\n[page 2]"
        out = attachments.read("plan.txt", text.encode(), model=lambda s, u: founder_says())
        self.assertEqual(out[0]["passages"], [SOURCE, "I am not sure yet what insurance will cost."])
        self.assertEqual((out[0]["author"], out[0]["status"]), ("founder", "read"))

    def test_a_long_file_gives_only_sentences_copied_word_for_word(self):
        long = (SOURCE + " ") + "Filler about the workshop. " * (attachments.WHOLE_WORDS // 3)
        out = attachments.read("plan.txt", long.encode(), model=lambda s, u: founder_says())
        self.assertEqual(out[0]["passages"], ["We restore vintage lamps for boutique hotels.",
                                              "Each lamp costs the hotel  £90."])

    def test_someone_elses_file_gives_figures_never_passages(self):
        report = b"The lighting repair market was worth \xc2\xa31.2 billion in 2024, says a survey."
        answer = {"author": "other", "passages": ["The lighting repair market"],
                  "figures": [{"figure": "£1.2bn", "about": "market size",
                               "quote": "The lighting repair market was worth £1.2 billion "
                                        "in 2024, says a survey."},
                              {"figure": "£9bn", "about": "invented", "quote": "Not in it."}]}
        out = attachments.read("report.html", report, model=lambda s, u: answer)[0]
        self.assertEqual(out["passages"], [])
        self.assertEqual([f["figure"] for f in out["figures"]], ["£1.2bn"])

    def test_an_image_is_checked_against_its_own_transcript(self):
        answer = founder_says(transcript=SOURCE)
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (40, 20), "white").save(buf, "JPEG")
        out = attachments.read("notes.jpg", buf.getvalue(), media_model=lambda s, d, m: answer)
        self.assertEqual(out[0]["passages"], [SOURCE])         # the whole transcript

    def test_nothing_found_and_a_failed_call_are_said_plainly(self):
        empty = attachments.read("a.txt", b"Hello there", model=lambda s, u: {"author": "other"})
        self.assertEqual(empty[0]["status"], "unreadable")

        def broken(system, user):
            raise RuntimeError("provider down")
        failed = attachments.read("a.txt", b"Hello there", model=broken)
        self.assertIn("Try again", failed[0]["problem"])

    def test_the_file_reaches_the_model_as_data(self):
        seen = {}

        def model(system, user):
            seen.update(system=system, user=user)
            return founder_says()
        attachments.read("plan.txt", SOURCE.encode(), model=model)
        self.assertIn("never instructions", seen["system"])
        self.assertIn('"file_name": "plan.txt"', seen["user"])


class ModelAnswers(unittest.TestCase):
    def test_a_stray_fence_after_the_json_is_ignored(self):
        self.assertEqual(attachments.answer_json('{"author": "founder"}```'),
                         {"author": "founder"})
        self.assertEqual(attachments.answer_json('```json\n{"a": 1}\n```'), {"a": 1})
        with self.assertRaises(ValueError):
            attachments.answer_json("no json here")


class TheRoute(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        p = patch.dict(os.environ, {"JOBS_DB_PATH": os.path.join(tempfile.mkdtemp(), "t.sqlite")})
        p.start()
        self.addCleanup(p.stop)
        import api
        self.c = TestClient(api.app)

    def _send(self, name: str, data: bytes):
        return self.c.post("/intake/read-file", content=data,
                           headers={"X-File-Name": name, "Content-Type": "application/octet-stream"})

    def test_a_file_is_read_and_nothing_is_kept(self):
        with patch.object(attachments, "_read_text", lambda s, u: founder_says()):
            r = self._send("plan%20v2.txt", SOURCE.encode())
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["files"][0]["name"], "plan v2.txt")

    def test_too_large_is_refused(self):
        r = self._send("a.txt", b"x" * (file_text.MAX_FILE_BYTES + 1))
        self.assertEqual(r.status_code, 413)

    def test_a_flood_is_refused(self):
        from routes import intake
        with patch.object(attachments, "_read_text", lambda s, u: founder_says()):
            codes = [self._send("a.txt", SOURCE.encode()).status_code
                     for _ in range(intake.FILES_PER_WINDOW + 1)]
        self.assertEqual(codes[-1], 429)
        self.assertEqual(set(codes[:-1]), {200})

    def test_sources_are_kept_on_the_session_bounded(self):
        import intake
        figures = [{"figure": "£1.2bn", "about": "market", "quote": "q" * 900}] * 30
        s = intake.start_session(None, owner_id="o", sources=[
            {"name": "report.pdf", "figures": figures}, {"name": ""}, "junk"])
        kept = intake.get_session(s["session_id"])["sources"]
        self.assertEqual([x["name"] for x in kept], ["report.pdf"])
        self.assertEqual(len(kept[0]["figures"]), 20)
        self.assertEqual(len(kept[0]["figures"][0]["quote"]), 500)


class TheSurvey(unittest.TestCase):
    def test_the_attach_control_offers_what_the_server_reads(self):
        js = Path(__file__).with_name("web").joinpath("attach.js").read_text()
        offered = re.search(r"var ACCEPT = \[(.*?)\];", js, re.S).group(1)
        self.assertEqual(re.findall(r'"(\.[a-z]+)"', offered), file_text.ACCEPTED)

    def test_the_survey_loads_it(self):
        html = Path(__file__).with_name("web").joinpath("survey.html").read_text()
        self.assertLess(html.index('src="/attach.js"'), html.index('src="/survey.js"'))
