"""One report, one process: how several customer reports run at once without sharing state.

WHY A PROCESS AND NOT A THREAD (2026-11-19). Everything that records a run lives in module
globals: persistence/ledger.LEDGER (which the @tool decorator, the provenance shim and
llm.py's cost accounting all write to), the hook BUS the transcript hangs off, and
provenance.reset(), which clears whichever run is in flight. Two runs on two threads of
one process mixed each other's ledgers and transcripts (audit criticals #2/#3), which is
why jobs.py runs one generation at a time. Threading a per-run ledger through every
ThreadPoolExecutor fan-out is a large change that loses events when half done; giving
each run its own interpreter makes every one of those globals per-run by construction.

THE PARENT KEEPS EVERYTHING THAT IS NOT GENERATION. The child runs the report and nothing
else. Checkpoints come back as JSON lines in a private directory and are handed to the
parent's progress callback on the calling thread, the same relay customer_pipeline already
uses for its section subprocesses. The jobs-table writes, billing refunds, quota release
and notifications stay in the parent, exactly where they were, so none of them has to
learn about processes.

A CHILD OUTLIVES NOTHING. Its stdin is a pipe the parent never writes to. When the server
dies, by deploy or by crash, the pipe closes and the child exits, so a restart finds the
row unattended and the boot sweep handles it exactly as it handles a thread that died
with the old process. A child that runs past its wall clock is killed with its process
group.

FAILURES KEEP THEIR NAMES. A child's exception comes back as its class name, message and
any `result` dict it carried; the parent raises a ChildRunFailed subclass with the same
class name, so the job row reads exactly what it read when the run was on a thread.
Callers that branch on a specific type rebuild it (customer_pipeline does, for
CustomerPipelineIncomplete).
"""
from __future__ import annotations

import importlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Callable

from treadle.logger import get

log = get("run_process")

#: The pipeline's own run limit is 25 minutes (customer_pipeline._DEFAULT_LIMITS); the
#: wall clock here is the backstop for a child that stops honouring it, not the limit.
DEFAULT_WALL_CLOCK_S = 1500 + 300
_POLL_S = 0.1
_TERM_GRACE_S = 2.0
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,99}")


class ChildRunFailed(RuntimeError):
    """The run in the child process failed. Subclassed per original exception name, so
    `type(exc).__name__` is the child's, and `result` carries any partial result."""

    def __init__(self, message: str, result: dict | None = None) -> None:
        super().__init__(message)
        self.result = result


_REBUILT: dict[str, type] = {}
_REBUILT_LOCK = threading.Lock()


def _failure(type_name: str, message: str, result: dict | None) -> ChildRunFailed:
    """A ChildRunFailed whose class carries the child's exception name."""
    name = type_name if _NAME.fullmatch(type_name or "") else "ChildRunFailed"
    if name == "ChildRunFailed":
        return ChildRunFailed(message, result)
    with _REBUILT_LOCK:
        cls = _REBUILT.get(name)
        if cls is None:
            cls = _REBUILT[name] = type(name, (ChildRunFailed,), {"__module__": __name__})
    return cls(message, result)


def run_in_child(job_id: str, target: str, kwargs: dict, progress: Callable | None = None,
                 *, wall_clock_s: float = DEFAULT_WALL_CLOCK_S) -> Any:
    """Run `target(**kwargs, progress=...)` in a fresh interpreter and return its result.

    `target` is "module:function", importable from the source root; `kwargs` must be JSON.
    `progress`, if given, receives each checkpoint the child reports, on this thread.
    Raises ChildRunFailed (or a same-named subclass) if the child raised, crashed, or ran
    past `wall_clock_s`.
    """
    with tempfile.TemporaryDirectory(prefix="treadle-run-") as directory:
        path = Path(directory)
        (path / "input.json").write_text(json.dumps(
            {"job_id": job_id, "target": target, "kwargs": kwargs}), encoding="utf-8")
        events = path / "progress.jsonl"
        events.touch()
        env = os.environ.copy()
        # A source checkout can be used from a different current directory too.
        source_root = str(Path(__file__).resolve().parent.parent)
        env["PYTHONPATH"] = os.pathsep.join(filter(None, (source_root, env.get("PYTHONPATH", ""))))
        process = subprocess.Popen(  # pylint: disable=consider-using-with
            [sys.executable, "-m", "treadle.run_process", directory],
            stdin=subprocess.PIPE, start_new_session=os.name == "posix", env=env,
            cwd=source_root)
        log.info("[run_process] job %s runs in pid %s", job_id[:8], process.pid)
        deadline = time.monotonic() + wall_clock_s
        offset = 0
        try:
            while process.poll() is None:
                offset = _relay(events, offset, progress)
                if time.monotonic() >= deadline:
                    _stop(process)
                    raise _failure("TimeoutError",
                                   f"the report ran past {int(wall_clock_s)}s and was stopped",
                                   None)
                time.sleep(_POLL_S)
            _relay(events, offset, progress)
        except BaseException:
            _stop(process)
            raise
        finally:
            if process.stdin:
                process.stdin.close()
        return _outcome(path, process.returncode)


def _relay(events: Path, offset: int, progress: Callable | None) -> int:
    """Hand every complete checkpoint line to `progress`; the last line may be mid-write."""
    with events.open("rb") as stream:
        stream.seek(offset)
        for line in stream:
            if not line.endswith(b"\n"):
                break
            offset = stream.tell()
            if progress is None:
                continue
            try:
                progress(json.loads(line))
            except Exception:                               # noqa: BLE001
                # The same rule as customer_pipeline._checkpoint: a persistence failure
                # is the operator's to see, not a reason to throw away the run.
                log.exception("[run_process] could not deliver a checkpoint")
    return offset


def _outcome(path: Path, returncode: int) -> Any:
    receipt = path / "result.json"
    if not receipt.is_file():
        raise _failure("ChildRunFailed",
                       f"the report process exited (code {returncode}) without a result", None)
    raw = json.loads(receipt.read_text(encoding="utf-8"))
    if raw.get("status") == "ok":
        return raw.get("value")
    result = raw.get("result") if isinstance(raw.get("result"), dict) else None
    raise _failure(str(raw.get("type") or ""), str(raw.get("message") or ""), result)


def _stop(process: subprocess.Popen) -> None:
    """Terminate the child and its process group, then kill whatever is left."""
    if process.poll() is not None:
        return
    for signum, grace in ((signal.SIGTERM, _TERM_GRACE_S), (signal.SIGKILL, _TERM_GRACE_S)):
        try:
            if os.name == "posix":
                os.killpg(process.pid, signum)
            else:
                process.kill()
        except (ProcessLookupError, PermissionError):
            pass
        try:
            process.wait(timeout=grace)
            return
        except subprocess.TimeoutExpired:
            continue


# ---------------------------------------------------------------------------- the child

def _lifeline() -> None:
    """Exit as soon as the parent's end of stdin closes: the server is gone."""
    try:
        while sys.stdin.buffer.read(4096):
            pass
    except Exception:                                       # noqa: BLE001
        pass
    os._exit(3)


def _child(directory: str) -> None:
    path = Path(directory)
    spec = json.loads((path / "input.json").read_text(encoding="utf-8"))
    threading.Thread(target=_lifeline, daemon=True, name="lifeline").start()
    lock = threading.Lock()
    events = path / "progress.jsonl"

    def progress(payload: dict) -> None:
        line = json.dumps(payload, ensure_ascii=False, default=str) + "\n"
        with lock, events.open("a", encoding="utf-8") as stream:
            stream.write(line)

    # This process is the run, so its own ledger is the run's ledger: the transcript is
    # attached here, against this interpreter's LEDGER, under the job's id.
    from treadle import jobs, run_files
    handle = jobs._attach_transcript(spec["job_id"])
    try:
        module_name, _, attr = spec["target"].partition(":")
        fn = getattr(importlib.import_module(module_name), attr)
        value = fn(**spec["kwargs"], progress=progress)
        receipt = {"status": "ok", "value": value}
    except BaseException as exc:                            # noqa: BLE001
        log.exception("[run_process] job %s failed", spec["job_id"][:8])
        run_files.note_exception("run", exc)
        result = getattr(exc, "result", None)
        receipt = {"status": "error", "type": type(exc).__name__, "message": str(exc),
                   "result": result if isinstance(result, dict) else None}
    finally:
        jobs._detach_transcript(handle)
    try:
        encoded = json.dumps(receipt, ensure_ascii=False, default=str)
    except (TypeError, ValueError) as exc:
        encoded = json.dumps({"status": "error", "type": "ValueError",
                              "message": f"the result could not be saved: {exc}"})
    (path / "result.tmp").write_text(encoded, encoding="utf-8")
    (path / "result.tmp").replace(path / "result.json")


def _main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(2)
    try:
        _child(sys.argv[1])
    except BaseException:                                   # noqa: BLE001
        os._exit(1)
    # Threads the run left behind must not keep a finished child alive.
    os._exit(0)


if __name__ == "__main__":
    _main()
