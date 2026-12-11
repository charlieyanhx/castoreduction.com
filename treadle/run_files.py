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

import contextvars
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
#: What a section process is running, so each line it keeps says which section wrote it.
ENV_TASK = "TREADLE_RUN_TASK"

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


def task_env(label: str) -> dict[str, str]:
    """What tells a process started for this run which piece of it the process is."""
    return {ENV_TASK: _safe(label)} if label and current() is not None else {}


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
        task = os.environ.get(ENV_TASK)
        line = scrub(json.dumps({"at": round(time.time(), 3), **({"task": task} if task else {}), **record},
                                ensure_ascii=False, default=str))
        with (folder / _safe(name)).open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")
        return True
    except Exception:
        return False


def note_exception(where: str, exc: BaseException, *, layer: str | None = None, tool: str = "",
                   effect: str = "") -> bool:
    """Keep an error in full: where it was caught, its class, its message and its stack.
    An error that is caught and not raised again is a fault the run went on past, so it is
    entered among the faults too, under the layer the caller names."""
    kept = append("errors.jsonl", {
        "where": where, "type": type(exc).__name__, "message": str(exc)[:4000],
        "traceback": "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))[-12000:]})
    # With a layer named, the caller caught it and went on: quiet. With none, it is the
    # error a section, a task or a run stopped on: loud, and not yet sorted.
    fault(layer or UNSORTED, f"{type(exc).__name__}: {str(exc)[:300]}", tool=tool,
          showed=QUIET if layer else LOUD, where=where, effect=effect)
    return kept


# ------------------------------------------------------------------- faults, by layer
#: Where a fault sits. A tool is anything that fetches from outside: a search, the page
#: reader, the map, a data table, the model call itself. The orchestrator is whatever
#: decides what is called, how many steps, on what budget, what is handed on and when to
#: stop. A reader is a model's judgement of what it was given, a rule is code working a
#: figure out, and the input is what the founder gave. The fix differs by layer, so a
#: fault is entered with its layer where it is found (docs/treadle/RUN_RECORD_PLAN.md).
#: A writer is a model that writes words a reader is shown, around what code decided: its
#: fault is the words saying something the decision does not (step 10, 2026-12-11).
TOOL, ORCHESTRATOR, READER, RULE, INPUT, WRITER, UNSORTED = (
    "tool", "orchestrator", "reader", "rule", "input", "writer", "unsorted")
LAYERS = (TOOL, ORCHESTRATOR, READER, RULE, INPUT, WRITER, UNSORTED)
#: How it showed: an error; nothing came back and the run went on; or an answer that
#: looked right and was not what was asked for.
LOUD, QUIET, PLAUSIBLE = "loud", "quiet", "plausible"
SHOWED = (LOUD, QUIET, PLAUSIBLE)
#: How one outside call ended.
OK, EMPTY, FAILED = "ok", "empty", "failed"


#: An address as the record keeps it: no name and password before the host, and nothing
#: after a "?" or a "#". A key is carried there as often as in a header ("?key=", "?appid=",
#: "?access_token="), under more names than a list of names can hold.
_ADDRESS = re.compile(r"(https?://)(?:[^/@\s]+@)?([^\s?#]+)(?:[?#]\S*)?")
#: The tool whose call is under way, so a request it makes itself is not counted twice.
_INSIDE: contextvars.ContextVar[str] = contextvars.ContextVar("treadle_tool_under_way", default="")


def plain(value: Any, limit: int = 300) -> str:
    """Text as the record keeps it: every address cut back to its host and path."""
    return _ADDRESS.sub(r"\1\2", str(value if value is not None else ""))[:limit]


def _fields(more: dict) -> dict:
    return {key: plain(value) if isinstance(value, str) else value for key, value in more.items()
            if key not in ("at", "task", "layer", "showed", "outcome")}


def fault(layer: str, what: Any, *, tool: str = "", showed: str = QUIET, where: str = "",
          effect: str = "", **more: Any) -> bool:
    """Enter one fault of the run in hand: its layer, what happened, the tool when one is
    to blame, how it showed and what it did to the report. Never raises."""
    try:
        return append("faults.jsonl", {
            **_fields(more),
            "layer": layer if layer in LAYERS else UNSORTED, "showed": showed if showed in SHOWED else QUIET,
            "tool": plain(tool), "where": plain(where), "what": plain(what, 600), "effect": plain(effect)})
    except Exception:
        return False


class inside:
    """Round a tool's call: what it asks of the outside itself is entered as part of it."""

    def __init__(self, tool: str) -> None:
        self.tool, self._token = tool, None

    def __enter__(self) -> "inside":
        self._token = _INSIDE.set(self.tool)
        return self

    def __exit__(self, *exc: Any) -> None:
        if self._token is not None:
            _INSIDE.reset(self._token)


def tool_call(tool: str, outcome: str, *, via: str = "tool", ms: float | None = None, asked: Any = "",
              why: Any = "", **more: Any) -> bool:
    """Enter one outside call: which tool, how it ended and how long it took. A call that
    failed is a fault of the tool and is entered as one; one that came back empty is
    counted and not called a fault, since nothing here can tell "none" from "none found"."""
    try:
        outer = _INSIDE.get()
        part_of = outer if outer and outer != tool else ""
        timed = isinstance(ms, (int, float)) and not isinstance(ms, bool) and ms == ms and abs(ms) != float("inf")
        kept = append("tools.jsonl", {
            **_fields(more), "tool": plain(tool), "via": via,
            "outcome": outcome if outcome in (OK, EMPTY, FAILED) else OK,
            **({"ms": round(ms)} if timed else {}), "asked": plain(asked),
            **({"why": plain(why)} if why else {}), **({"inside": part_of} if part_of else {})})
        # A request a tool made itself fails with the tool: the tool's own line enters the fault.
        if outcome == FAILED and not part_of:
            fault(TOOL, why or "the call failed", tool=tool, showed=LOUD, asked=asked)
        return kept
    except Exception:
        return False


def remove(run_id: str) -> None:
    """Delete a run's folder, with the job it belongs to."""
    try:
        from treadle.persistence import transcript
        shutil.rmtree(transcript.transcript_dir() / _safe(run_id), ignore_errors=True)
    except Exception:
        pass
