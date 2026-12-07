"""A run's own folder: what a diagnosis needs, and nothing a customer may see.

A section runs in a process of its own. Until 2026-12-06 that process's output went
nowhere, and when its producer raised, the message was dropped and the record read
"producer raised ValueError". The record is right to say so little: it becomes the
customer's report, and a provider's error text can hold a key. But the message was not
kept anywhere else either, so a report that came out wrong had to be run again to learn
why (docs/treadle/RUN_RECORD_PLAN.md).

So a run has a folder beside its transcript, on the operator's disk and served by no
route. It holds each section process's own output, the stack of one that was stopped at
its deadline, and the full text of errors whose class name is all the record keeps. Key-
shaped strings are taken out of what this module writes; a section's raw output is not
filtered, so the folder is to be treated as the keys file is.

Nothing here changes what a run does. With no run in hand every call is a no-op, and no
call raises: a diagnosis that cannot be kept must never cost the report.

One run at a time in a process, as the ledger assumes (jobs.py, "One generation at a time,
per process"): the run in hand is opened and closed where the job's transcript is, and a
section process is told its run through its environment.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
import traceback
from pathlib import Path
from typing import Any

#: How a section process learns its run: the folder to write in, and the run's id.
ENV_DIR, ENV_ID = "TREADLE_RUN_DIR", "TREADLE_RUN_ID"

_CURRENT: dict[str, str] = {}
_LOCK = threading.Lock()
_SEQUENCE = [0]
_KEYS = re.compile(r"sk-ant-[A-Za-z0-9_\-]{8,}|sk-[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_\-]{16,}")
_NAMED = re.compile(r"(?i)\b(bearer|api[_-]?key|x-api-key|token|secret|authorization|password)(\"?\s*[:=]?\s*\"?)"
                    r"(?!bearer\b)[A-Za-z0-9._\-+/]{8,}")


def _safe(name: str) -> str:
    return "".join(c for c in str(name) if c.isalnum() or c in "-_.") or "run"


def directory_for(run_id: str) -> Path | None:
    """The folder of a run, made on demand; None when it cannot be."""
    try:
        from treadle.persistence import transcript
        folder = transcript.transcript_dir() / _safe(run_id)
        folder.mkdir(parents=True, exist_ok=True)
        return folder
    except Exception:
        return None


def begin(run_id: str) -> Path | None:
    """Open the folder of the run this process is now running."""
    folder = directory_for(run_id) if run_id else None
    with _LOCK:
        _CURRENT.clear()
        if folder is not None:
            _CURRENT.update(id=str(run_id), dir=str(folder))
    return folder


def end() -> None:
    """The run is over: what follows in this process is not its doing."""
    with _LOCK:
        _CURRENT.clear()


def current() -> Path | None:
    """The folder of the run in hand: this process's own, or the one a section process
    was started with. None outside a run."""
    raw = _CURRENT.get("dir") or os.environ.get(ENV_DIR)
    return Path(raw) if raw and os.path.isdir(raw) else None


def run_id() -> str:
    return _CURRENT.get("id") or os.environ.get(ENV_ID, "")


def worker_env() -> dict[str, str]:
    """What to add to the environment of a process started for this run."""
    folder = current()
    return {ENV_DIR: str(folder), ENV_ID: run_id()} if folder is not None else {}


def log_path(label: str) -> Path | None:
    """A new file for one process's output, named for what it runs."""
    folder = current()
    if folder is None or not label:
        return None
    with _LOCK:
        _SEQUENCE[0] += 1
        return folder / f"{_safe(label)}.{int(time.time())}-{_SEQUENCE[0]}.log"


def scrub(text: Any) -> str:
    """`text` with anything shaped like a key taken out."""
    return _NAMED.sub(lambda m: f"{m.group(1)}{m.group(2)}[removed]", _KEYS.sub("[removed]", str(text)))


def append(name: str, record: dict) -> bool:
    """Add one line to a file of the run in hand; False when there is no run or no room."""
    folder = current()
    if folder is None:
        return False
    try:
        line = scrub(json.dumps({"at": round(time.time(), 3), **record}, ensure_ascii=False, default=str))
        with (folder / _safe(name)).open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")
        return True
    except Exception:
        return False


def note_exception(where: str, exc: BaseException) -> bool:
    """Keep an error in full: where it was caught, its class, its message and its stack."""
    return append("errors.jsonl", {
        "where": where, "type": type(exc).__name__, "message": str(exc)[:4000],
        "traceback": "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))[-12000:]})


def remove(run_id: str) -> None:
    """Delete a run's folder, with the job it belongs to."""
    try:
        from treadle.persistence import transcript
        shutil.rmtree(transcript.transcript_dir() / _safe(run_id), ignore_errors=True)
    except Exception:
        pass
