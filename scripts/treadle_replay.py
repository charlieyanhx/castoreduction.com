"""Replay a stored report through the author and its check without a paid call.

    .venv/bin/python scripts/treadle_replay.py OUT_DIR --db JOBS.sqlite --job ID [--job ID ...]
    .venv/bin/python scripts/treadle_replay.py OUT_DIR --db JOBS.sqlite --job ID --blind
    .venv/bin/python scripts/treadle_replay.py OUT_DIR --db JOBS.sqlite --job ID --tally

Each model call the author and the last check would make is answered from a file. A call
with no answer yet is written out instead, as the exact system text and user message the
paid call would have been sent:

    OUT_DIR/<job>/asks/<key>.system.txt
    OUT_DIR/<job>/asks/<key>.user.json

and the job is reported as waiting. Someone in the working session answers each one as the
paid model would, into OUT_DIR/<job>/answers/<key>.json, and the script is run again. The
key is a hash of the message, so the same message is never asked twice. When nothing is
waiting the job is finished and its folder holds:

    old.txt      the report as it was stored, as a reader sees it (no author)
    new.txt      the report with the author's text, after its check
    record.json  what the author and the check did, and whether each version prints

With --blind, a finished job is set out for two readers who are not told which version is
which: OUT_DIR/<job>/blind/reader<n>/ holds A.txt, B.txt and truth.json (the founder's answers
and the figures code worked out), with A and B set by a coin seeded from the job and the
reader; the key is OUT_DIR/<job>/blind-key.json, which no reader is shown. Each reader
writes answer.json there (READER_FORM). With --tally, every quote a reader gives is looked
for in the version it names, a quote not found is set aside, and the verdicts are counted
by version.

The run folder's own model answers (author.jsonl) are not used: they were written for the
code of their day, and a replay is of today's code. A stored report's exhibits come from the
code of its day too, so a figure that differs between an exhibit and today's figures is an
artefact of the replay, not a finding (docs/treadle/ONE_AUTHOR_2026-12-08.md).
"""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import logging
import sqlite3
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

#: The name the replay's answers are recorded under, so no record says a paid model wrote them.
MODEL_NAME = "replay:in-session"


class FileModel:
    """A model whose answers are files. An unanswered message is written out and noted."""

    model_name = MODEL_NAME

    def __init__(self, folder: Path) -> None:
        self.asks = folder / "asks"
        self.answers = folder / "answers"
        self.waiting: list[str] = []
        self.answered: list[str] = []

    @staticmethod
    def key(system: str, user: str) -> str:
        return hashlib.sha256(f"{system}\0{user}".encode("utf-8")).hexdigest()[:16]

    def __call__(self, *, system: str, user: str, **_: Any) -> dict:
        key = self.key(system, user)
        answer = self.answers / f"{key}.json"
        if answer.exists():
            self.answered.append(key)
            return json.loads(answer.read_text(encoding="utf-8"))
        self.asks.mkdir(parents=True, exist_ok=True)
        (self.asks / f"{key}.system.txt").write_text(system, encoding="utf-8")
        (self.asks / f"{key}.user.json").write_text(user, encoding="utf-8")
        if key not in self.waiting:
            self.waiting.append(key)
        raise LookupError(f"no answer yet for {key}")


def stored(db: Path, job: str) -> dict:
    """The stored customer result of a job, read only."""
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
        row = conn.execute("select result_json from jobs where id = ? or id like ?",
                           (job, f"{job}%")).fetchone()
    if row is None or not row[0]:
        raise SystemExit(f"{job}: no stored result in {db}")
    return json.loads(row[0])


def without_author(report: Any) -> Any:
    """The report as the sections wrote it: any stored author text taken out."""
    from packs.market_research_next import author

    result = {k: v for k, v in (report.result or {}).items() if k != author.KEY}
    execution = {k: v for k, v in (report.execution or {}).items() if k != author.KEY}
    return dataclasses.replace(report, result=result, execution=execution)


def replay(report: Any, writer: FileModel, reader: FileModel) -> Any:
    """The report with the author's text, as the pipeline adds it after the last check."""
    from packs.market_research_next import author

    return author.added(report, writer, reader)


def summary(old: Any, new: Any) -> tuple[dict, str, str]:
    from packs.market_research_next import author
    from packs.market_research_next.print import checked, report_text

    old_text, new_text = report_text(old), report_text(new)
    return {"old": {"prints": checked(old), "words": len(old_text.split())},
            "new": {"prints": checked(new), "words": len(new_text.split()),
                    "parts": sorted(author.parts_of(new.result or {}))},
            "author": (new.execution or {}).get(author.KEY),
            "body": {k: v for k, v in ((new.result or {}).get(author.KEY, {}).get("data") or {}).items()
                     if k != "parts"}}, old_text, new_text


def run(out: Path, db: Path, job: str) -> bool:
    """Replay one job; True when nothing is waiting for an answer."""
    from packs.market_research_next.customer_pipeline import customer_report

    folder = out / job
    folder.mkdir(parents=True, exist_ok=True)
    old = without_author(customer_report(stored(db, job)))
    writer, reader = FileModel(folder / "author"), FileModel(folder / "check")
    new = replay(old, writer, reader)
    waiting = writer.waiting + reader.waiting
    if waiting:
        print(f"{job}: waiting on {len(writer.waiting)} author and {len(reader.waiting)} check answer(s): "
              + ", ".join(waiting))
        return False
    record, old_text, new_text = summary(old, new)
    (folder / "old.txt").write_text(old_text, encoding="utf-8")
    (folder / "new.txt").write_text(new_text, encoding="utf-8")
    (folder / "record.json").write_text(json.dumps(record, indent=2, ensure_ascii=False, default=str),
                                        encoding="utf-8")
    check = (record["author"] or {}).get("check") or {}
    print(f"{job}: done; author parts {record['new']['parts']}; old prints {record['old']['prints']['ok']}, "
          f"new prints {record['new']['prints']['ok']}; words {record['old']['words']} to "
          f"{record['new']['words']}; struck {len(check.get('struck') or [])}")
    return True


READERS = 2
#: What a reader returns, as the reader is told it.
READER_FORM = {"prefer": "A, B or none: which you would hand the founder",
               "why": "two or three sentences",
               "contradicts_founder_or_figures": [{"version": "A or B", "quote": "exact words"}],
               "internal_contradictions": [{"version": "A or B", "quote": "exact words"}],
               "unsupported_claims": [{"version": "A or B", "quote": "exact words"}],
               "filler_paragraphs": {"A": 0, "B": 0},
               "only_one_has": [{"version": "A or B", "what": "something a founder needs"}]}


def blind(out: Path, db: Path, job: str) -> None:
    """Set a finished job out for readers who are not told which version is which."""
    import random

    from packs.market_research_next import author
    from packs.market_research_next.customer_pipeline import customer_report

    folder = out / job
    old, new = (folder / "old.txt").read_text(encoding="utf-8"), (folder / "new.txt").read_text(encoding="utf-8")
    report = without_author(customer_report(stored(db, job)))
    brief = author.payload({k: v for k, v in report.result.items() if k != author.KEY})
    truth = {"founder_answers": brief["founder_answers"], "worked_out_figures": brief["worked_out_figures"]}
    key = {}
    for n in range(1, READERS + 1):
        flip = random.Random(f"{job}:{n}").random() < 0.5
        key[f"reader{n}"] = {"A": "new" if flip else "old", "B": "old" if flip else "new"}
        here = folder / "blind" / f"reader{n}"
        here.mkdir(parents=True, exist_ok=True)
        (here / "A.txt").write_text(new if flip else old, encoding="utf-8")
        (here / "B.txt").write_text(old if flip else new, encoding="utf-8")
        (here / "truth.json").write_text(json.dumps(truth, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    (folder / "blind-key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    print(f"{job}: set out for {READERS} readers")


def tally(out: Path, job: str) -> dict:
    """The readers' verdicts by version, every quote checked against the version it names."""
    import re

    folder = out / job
    key = json.loads((folder / "blind-key.json").read_text(encoding="utf-8"))
    norm = lambda t: re.sub(r"\s+", " ", str(t)).strip().casefold()                    # noqa: E731
    counts: dict = {"old": {}, "new": {}, "prefer": {"old": 0, "new": 0, "none": 0}, "quotes_set_aside": 0}
    for reader, sides in key.items():
        here = folder / "blind" / reader
        answer = json.loads((here / "answer.json").read_text(encoding="utf-8"))
        texts = {v: norm((here / f"{v}.txt").read_text(encoding="utf-8")) for v in ("A", "B")}
        said = str(answer.get("prefer") or "none").strip().upper()
        counts["prefer"][sides.get(said, "none")] += 1
        for field in ("contradicts_founder_or_figures", "internal_contradictions", "unsupported_claims"):
            for item in answer.get(field) or []:
                version = str(item.get("version") or "").strip().upper()
                if version not in texts or norm(item.get("quote"))[:80] not in texts[version]:
                    counts["quotes_set_aside"] += 1
                    continue
                side = counts[sides[version]]
                side[field] = side.get(field, 0) + 1
        for version, n in (answer.get("filler_paragraphs") or {}).items():
            if str(version).upper() in sides and isinstance(n, int):
                side = counts[sides[str(version).upper()]]
                side["filler_paragraphs"] = side.get("filler_paragraphs", 0) + n
    (folder / "tally.json").write_text(json.dumps(counts, indent=1), encoding="utf-8")
    print(f"{job}: {json.dumps(counts)}")
    return counts


def main() -> int:
    logging.basicConfig(level=logging.ERROR)
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--job", action="append", required=True)
    ap.add_argument("--blind", action="store_true")
    ap.add_argument("--tally", action="store_true")
    args = ap.parse_args()
    if args.blind or args.tally:
        for job in args.job:
            blind(args.out, args.db, job) if args.blind else tally(args.out, job)
        return 0
    done = [run(args.out, args.db, job) for job in args.job]
    return 0 if all(done) else 3


if __name__ == "__main__":
    raise SystemExit(main())
