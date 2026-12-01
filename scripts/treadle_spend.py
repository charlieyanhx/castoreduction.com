"""What customer reports have cost in model spend, from each report's own receipt.

    .venv/bin/python scripts/treadle_spend.py            # the last 24 hours
    .venv/bin/python scripts/treadle_spend.py --hours 168

Reads the jobs database the server uses (JOBS_DB_PATH, else its default) and sums the
dollars each report's execution receipt records per model. Free models count as $0. Added
2026-11-19 for the beta, when PREP moved to a paid model.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import jobs  # noqa: E402


def spend(hours: float) -> tuple[int, dict[str, float]]:
    since = int(time.time() - hours * 3600)
    conn = sqlite3.connect(jobs._db_path())
    rows = conn.execute("SELECT id FROM jobs WHERE created_at >= ?", (since,)).fetchall()
    conn.close()
    by_model: dict[str, float] = defaultdict(float)
    reports = 0
    for (job_id,) in rows:
        job = jobs.get(job_id) or {}
        receipt = ((job.get("result") or {}).get("_treadle") or {}).get("execution") or {}
        attempts = receipt.get("attempts") or []
        if attempts:
            reports += 1
        for attempt in attempts:
            for model, used in ((attempt.get("llm_usage") or {}).get("by_model") or {}).items():
                by_model[model] += float(used.get("usd") or 0)
    return reports, dict(by_model)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--hours", type=float, default=24)
    args = parser.parse_args()
    reports, by_model = spend(args.hours)
    total = sum(by_model.values())
    print(f"{reports} report(s) in the last {args.hours:g} h: ${total:.2f}"
          + (f" (${total / reports:.2f} each)" if reports else ""))
    for model, usd in sorted(by_model.items(), key=lambda kv: -kv[1]):
        print(f"  {model:28} ${usd:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
