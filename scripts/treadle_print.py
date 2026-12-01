"""Print saved reports to HTML and PDF with the market-research pack's print step.

    .venv/bin/python scripts/treadle_print.py OUT_DIR REPORT [REPORT ...] [--date "20 November 2026"]
        [--test-brief] [--allow-second-person] [--html-only]

REPORT is a run's report.json or a print fixture (tests/treadle/print/fixtures/*.json.gz).
A report that breaks a house rule is not printed; its errors are listed instead.
"""
from __future__ import annotations

import argparse
import dataclasses
import gzip
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def load(path: Path):
    from treadle.run import Report

    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as fh:
        raw = json.load(fh)
    fixture = raw.pop("fixture", {})
    for key in ("stale", "disclosures", "open_inputs"):
        raw[key] = tuple(raw.get(key) or ())
    name = fixture.get("slug") or path.parent.name
    return name, Report(**raw), fixture


def main() -> int:
    from packs.market_research_next.print import RULES, print_html
    from treadle.print import PrintUnavailable, Refused, render_pdf

    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("reports", type=Path, nargs="+")
    ap.add_argument("--date", default="")
    ap.add_argument("--test-brief", action="store_true")
    ap.add_argument("--allow-second-person", action="store_true")
    ap.add_argument("--html-only", action="store_true")
    args = ap.parse_args()
    rules = dataclasses.replace(RULES, second_person=False) if args.allow_second_person else RULES
    args.out.mkdir(parents=True, exist_ok=True)
    failed = 0
    for path in args.reports:
        name, report, fixture = load(path)
        date = args.date or fixture.get("date") or ""
        try:
            html, result = print_html(report, date=date, test_brief=args.test_brief or bool(fixture), rules=rules)
        except Refused as exc:
            failed += 1
            print(f"{name}: refused")
            for e in exc.result.errors:
                print(f"  - {e}")
            continue
        (args.out / f"{name}.html").write_text(html, encoding="utf-8")
        note = "; ".join(result.warnings[:3])
        if args.html_only:
            print(f"{name}: html{'  (' + note + ')' if note else ''}")
            continue
        try:
            (args.out / f"{name}.pdf").write_bytes(render_pdf(html))
            print(f"{name}: pdf{'  (' + note + ')' if note else ''}")
        except PrintUnavailable as exc:
            print(f"{name}: html only, {exc}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
