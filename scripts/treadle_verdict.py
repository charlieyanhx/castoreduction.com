"""Judge stored reports again by the verdict rule (verdict.py), for nothing.

    .venv/bin/python scripts/treadle_verdict.py REPORT [REPORT ...] [--db JOBS.sqlite JOB_ID ...]
        [--read] [--json]

REPORT is a run's report.json, a job's stored result, or a print fixture
(tests/treadle/print/fixtures/*.json.gz). With --db, the arguments after it are job ids in
that jobs database, read only.

For each report: the verdict a model chose when it was made, that label mapped onto the new
scale (for counting agreement only, never printed to a founder), the verdict the rule chooses
from the stored result, the row of the rule, the demand reading and the conditions. No paid
model is called. A stored report has no demand reading unless it was made after step 10;
--read asks the free reader (Gemini) for one, as the run itself would.
"""
from __future__ import annotations

import argparse
import gzip
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

#: The model's labels before step 10, set beside the rule's for counting agreement.
MAPPED = {"Proceed": "Proceed", "Proceed with conditions": "Proceed with conditions",
          "Test before committing": "Not enough evidence to judge", "Rework the plan": "Do not proceed"}


def _result(raw: dict) -> dict:
    for path in (("_treadle", "result"), ("result",)):
        value = raw
        for key in path:
            value = value.get(key) if isinstance(value, dict) else None
        if isinstance(value, dict):
            return value
    return raw


def load_file(path: Path) -> tuple[str, dict]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as fh:
        raw = json.load(fh)
    name = (raw.get("fixture") or {}).get("slug") or path.name.split(".")[0]
    if name in ("report", "result"):
        name = path.parent.name
    return name, _result(raw)


def load_jobs(db: Path, ids: list[str]) -> list[tuple[str, dict]]:
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        out = []
        for job in ids:
            row = conn.execute("select result_json from jobs where id = ?", (job,)).fetchone()
            if row and row[0]:
                out.append((job[:8], _result(json.loads(row[0]))))
            else:
                print(f"{job[:8]}: no stored result", file=sys.stderr)
        return out
    finally:
        conn.close()


def judged(name: str, result: dict, read: bool) -> dict:
    from packs.market_research_next import evidence_reader, verdict

    v = verdict.of(result, evidence_reader.of(result, read_now=read))
    old = str(((result.get("composition") or {}).get("data") or {}).get("verdict") or "")
    return {"report": name, "model_chose": old or None, "mapped": MAPPED.get(old),
            "rule_chooses": v["verdict"], "row": v["row"], "economics": v["economics"]["state"],
            "demand": {k: v["demand"].get(k) for k in ("rung", "state", "quote", "buyers", "grade")},
            "conditions": [c["code"] for c in v["conditions"]], "basis": v["basis"], "test": v["test"]["text"]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("reports", type=Path, nargs="*")
    ap.add_argument("--db", type=Path)
    ap.add_argument("--jobs", nargs="*", default=[])
    ap.add_argument("--read", action="store_true", help="read the demand evidence with the free reader")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    if args.read:
        try:
            from dotenv import load_dotenv
            load_dotenv(ROOT / ".env")           # the free reader's key, as the other Treadle scripts load it
        except ImportError:
            pass
    loaded = [load_file(p) for p in args.reports]
    if args.db:
        loaded += load_jobs(args.db, args.jobs)
    rows = [judged(name, result, args.read) for name, result in loaded]
    if args.json:
        print(json.dumps(rows, indent=1, ensure_ascii=False))
        return 0
    agree = 0
    for r in rows:
        same = r["mapped"] == r["rule_chooses"]
        agree += same
        print(f"{r['report']:<28} model: {str(r['model_chose']):<24} rule: {r['rule_chooses']:<30} "
              f"row {r['row']}  {r['economics']:<16} demand {r['demand']['rung'] or r['demand']['state']}"
              + (f"  conditions: {', '.join(r['conditions'])}" if r["conditions"] else "")
              + ("" if same else "  (differs)"))
    print(f"{agree} of {len(rows)} agree once the old labels are mapped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
