#!/usr/bin/env python
"""A run's faults, by the layer each sits in, and its outside calls by tool.

    .venv/bin/python scripts/treadle_faults.py 1a2b3c4d            a run, by the start of its id
    .venv/bin/python scripts/treadle_faults.py path/to/run-folder  a run's folder
    .venv/bin/python scripts/treadle_faults.py 1a2b3c4d --json

A tool is anything that fetches from outside (a search, the page reader, the map, a data
table, the model call). The orchestrator is whatever decides what is called, how many
steps, on what budget and when to stop. Each fault says which it was, how it showed (loud,
quiet, or an answer that looked right) and what it did to the report. A run made before
2026-12-09 kept none of this. Nothing is asked of a model and nothing is spent.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def folder_of(named: str) -> Path | None:
    """The run's folder: a path as given, else the one folder whose name starts with it."""
    import os

    # Looked for, never made: asking the run record for a folder creates it. A run's id is
    # tried before a path, so a folder of the working directory is not taken for a run.
    home = Path(os.environ.get("CASTOR_TRANSCRIPT_DIR") or ROOT / ".transcripts")
    plain = named and not any(mark in named for mark in ("/", "\\", "*", "?", "["))
    found = sorted(p for p in home.glob(f"{named}*") if p.is_dir()) if plain and home.is_dir() else []
    if len(found) == 1:
        return found[0]
    return Path(named) if named and not found and Path(named).is_dir() else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run", help="the start of a run's id, or its folder")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    from treadle import run_faults

    folder = folder_of(args.run)
    if folder is None:
        print(f"No one run folder is named {args.run!r}.", file=sys.stderr)
        return 2
    found = run_faults.summary(folder)
    print(json.dumps(found, indent=2, ensure_ascii=False) if args.json else "\n".join(run_faults.said(found)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
