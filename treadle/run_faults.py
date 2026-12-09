"""One run's faults and outside calls, read back from its own folder (run_files.py).

A run keeps three small files as it goes: `tools.jsonl`, one line for each outside call;
`faults.jsonl`, one line for each fault with the layer it sits in; and `research.jsonl`,
what each researcher did with the steps and the leads it had. This module reads them and
says what they hold, so the question "was it a tool or the orchestrator?" is answered by
counting and not by reading a log (scripts/treadle_faults.py).

Standard library only, and nothing here writes: a folder is read as it stands.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from treadle import run_files


#: The most lines read from one file: a run makes tens of calls, and a file far past that
#: is a fault of its own that reading it all would not explain.
MOST_LINES = 20_000


def _number(value: Any) -> float:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and value == value else 0


def _lines(folder: Path, name: str) -> list[dict]:
    path = Path(folder) / name
    if not path.is_file():
        return []
    out = []
    with path.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if isinstance(record, dict):
                out.append(record)
            if len(out) >= MOST_LINES:
                break
    return out


def summary(folder: Path | str) -> dict:
    """What a run's folder says: a tally of calls for each tool, the faults under each
    layer, and each researcher's steps. `kept` is False for a run made before these files
    were kept, which is not the same as a run with no faults."""
    folder = Path(folder)
    calls, faults = _lines(folder, "tools.jsonl"), _lines(folder, "faults.jsonl")
    research, errors = _lines(folder, "research.jsonl"), _lines(folder, "errors.jsonl")
    tools: dict[str, dict[str, Any]] = {}
    for call in calls:
        row = tools.setdefault(str(call.get("tool") or "?"), {
            "via": call.get("via") or "tool", "inside": str(call.get("inside") or ""), "calls": 0, run_files.OK: 0, run_files.EMPTY: 0,
            run_files.FAILED: 0, "ms": 0, "landed": 0, "tasks": []})
        row["calls"] += 1
        outcome = call.get("outcome")
        row[outcome if outcome in (run_files.OK, run_files.EMPTY, run_files.FAILED) else run_files.OK] += 1
        row["ms"] += _number(call.get("ms"))
        row["landed"] += bool(call.get("landed"))
        if isinstance(call.get("task"), str) and call["task"] and call["task"] not in row["tasks"]:
            row["tasks"].append(call["task"])
    layers: dict[str, list[dict]] = {layer: [] for layer in run_files.LAYERS}
    for fault in faults:
        layer = fault.get("layer")
        layers[layer if isinstance(layer, str) and layer in layers else run_files.UNSORTED].append(fault)
    return {"kept": any((folder / name).is_file() for name in ("tools.jsonl", "faults.jsonl", "research.jsonl")),
            # A request a tool made itself is part of that tool's call, and is not a call more.
            "calls": sum(not call.get("inside") for call in calls),
            "tools": dict(sorted(tools.items(), key=lambda kv: -kv[1]["calls"])),
            "faults": {layer: found for layer, found in layers.items() if found},
            "research": research, "errors": len(errors)}


def _fault_said(fault: dict) -> str:
    who = " ".join(t for t in (fault.get("tool"), f"in {fault['task']}" if fault.get("task") else "",
                               f"at {fault['where']}" if fault.get("where") else "") if t)
    effect = f" Effect: {fault['effect']}." if fault.get("effect") else ""
    asked = f" Asked: {fault['asked']}." if fault.get("asked") else ""
    landed = f" Led to: {fault['landed']}." if fault.get("landed") else ""
    return (f"[{fault.get('showed') or run_files.QUIET}] {who + ': ' if who else ''}{fault.get('what')}."
            f"{asked}{landed}{effect}")


def said(found: dict) -> list[str]:
    """The summary as lines for an operator: the faults first, by layer, then the tally."""
    if not found["kept"]:
        return ["This run kept no record of its calls or faults: it was made before they were kept, "
                "or it made no outside call."]
    out = []
    total = sum(len(v) for v in found["faults"].values())
    out.append(f"{total} fault(s) entered, {found['calls']} outside call(s), {found['errors']} error(s) kept in full.")
    for layer in run_files.LAYERS:
        for n, fault in enumerate(found["faults"].get(layer) or []):
            if not n:
                out.append(f"\n{layer.upper()} ({len(found['faults'][layer])})")
            out.append("  " + _fault_said(fault))
    if found["tools"]:
        out.append("\nCALLS BY TOOL (calls: ok / empty / failed, time)")
        for name, row in found["tools"].items():
            moved = f", {row['landed']} led to another page" if row["landed"] else ""
            moved += f" (inside {row['inside']})" if row.get("inside") else ""
            out.append(f"  {name}: {row['calls']}: {row[run_files.OK]} / {row[run_files.EMPTY]} / "
                       f"{row[run_files.FAILED]}, {row['ms'] / 1000:.1f}s{moved}")
    for line in found["research"]:
        if line is found["research"][0]:
            out.append("\nRESEARCHERS")
        called = ", ".join(f"{tool} x{n}" for tool, n in (line.get("called") or {}).items()) or "nothing"
        out.append(f"  {line.get('section')}: {line.get('steps')} of {line.get('max_steps')} steps, stopped: "
                   f"{line.get('stop') or 'no reason given'}; called {called}; handed {line.get('leads')} lead(s), "
                   f"opened {line.get('pages_by_researcher')} page(s) itself and code opened "
                   f"{line.get('pages_by_code')}; folded its notes {line.get('folded')} time(s); "
                   f"{line.get('calls_left')} outside call(s) left.")
    return out
