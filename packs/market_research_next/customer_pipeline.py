"""The selectable customer-survey adapter for the bounded Treadle report workflow.

The jobs layer owns persistence and identity. This adapter owns one immutable input
snapshot and one temporary pack registration. Isolated section callbacks write to a
private journal; the calling process delivers checkpoints to the jobs callback.
"""
from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import asdict, replace
from functools import partial
import json
import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

from treadle import register, run_report
from treadle.execution_limits import ExecutionLimits
from treadle.registry import REPORT_TYPES
from treadle.run import Report

from . import audit, delivery_check
from . import author as authoring
from . import FULL_ORDER, REPORT_ORDER, build_report_type
from .models import ExplicitPrepModel
from .render import render_html

PIPELINE = "treadle"
REPORT_TYPE = "market_research_next"
_STEPS = ("prep",) + REPORT_ORDER
#: Every step of the report with its analysis sections, which is what customers run.
_FULL_STEPS = ("prep",) + FULL_ORDER
#: A section that does not apply to this venture (a local count for an online business)
#: is finished, not missing.
_DONE = ("ok", "not_applicable")
#: 25 minutes: one clean pass of the full report takes about 8.5, and a correction round
#: or a PREP retry must still fit (measured 2026-10-28; 15 minutes ran out mid-repair).
_DEFAULT_LIMITS = ExecutionLimits(run_timeout_s=1500, task_timeout_s=480, review_timeout_s=90)
log = logging.getLogger(__name__)


class CustomerPipelineIncomplete(RuntimeError):
    """A bounded run ended with usable partial results or an unrecovered failure."""

    def __init__(self, result: dict) -> None:
        self.result = result
        # The founder reads this on the progress page, so it is in their words.
        told = ("Some sections could not be finished. The partial report is ready to read, "
                "with what is missing marked in it."
                if result.get("_treadle_status") == "incomplete" else
                "The run stopped before it could write a report.")
        super().__init__(told)


def validate_customer_pipeline_config() -> None:
    """Check the live PREP selection before the API spends a credit or creates a job."""
    from treadle.llm import backend_configured, paid_backend_allowed

    model = os.environ.get("TREADLE_PREP_MODEL", "").strip()
    if not model:
        raise ValueError("Set TREADLE_PREP_MODEL before selecting the Treadle pipeline")
    # The same split ExplicitPrepModel makes: a Gemini PREP model runs on the Gemini key.
    if model.startswith("gemini"):
        if not backend_configured("gemini"):
            raise ValueError("The Treadle pipeline's Gemini PREP model needs GEMINI_API_KEY")
        return
    if not backend_configured("anthropic") or not paid_backend_allowed("anthropic"):
        raise ValueError("The Treadle pipeline requires configured Anthropic access and paid-backend opt-in")


def _json_copy(value):
    """Validate and detach JSON data before any background task can use it."""
    return json.loads(json.dumps(value, ensure_ascii=False, allow_nan=False))


def _append_progress(path: str, verdict) -> None:
    """Called in an isolated process: no jobs callback or in-memory state here."""
    with Path(path).open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(verdict.as_dict(), ensure_ascii=False, allow_nan=False) + "\n")


def _checkpoint(progress: Callable | None, payload: dict) -> None:
    if progress is None:
        return
    try:
        progress(deepcopy(payload))
    except Exception:
        # Persistence failures must be visible to the operator without discarding an
        # expensive section. The jobs layer separately guards its final publication.
        log.exception("Could not persist Treadle customer-pipeline progress")


def _progress_result(verdicts: dict[str, dict], *, status: str = "running",
                     steps: tuple[str, ...] = _FULL_STEPS) -> dict:
    return {
        "_pipeline": PIPELINE,
        "profile": {"name": "Venture research report"},
        "_treadle_status": status,
        "_steps_completed": [key for key in steps
                             if verdicts.get(key, {}).get("status") in _DONE],
        "_treadle_progress": {"sections": list(verdicts.values()), "total": len(steps)},
    }


def _read_progress(path: Path, offset: int, verdicts: dict[str, dict],
                   steps: tuple[str, ...] = _FULL_STEPS) -> tuple[int, bool]:
    """Consume only complete JSONL rows; a concurrent writer may hold the last row."""
    changed = False
    with path.open("rb") as stream:
        stream.seek(offset)
        for line in stream:
            if not line.endswith(b"\n"):
                break
            value = json.loads(line)
            if isinstance(value, dict) and value.get("key") in steps:
                verdicts[value["key"]] = value
                changed = True
            offset = stream.tell()
    return offset, changed


#: Stops that only mean the final cross-check did not finish: every section had already.
_REVIEW_ONLY = frozenset({"review_deadline", "review_failed"})


def _costed(report: Report, step: str, run: Callable[[], Report]) -> Report:
    """A step that runs here, after the workflow, with what its paid calls used kept in its
    own record. The workflow's receipt counts only the sections' calls: until 2026-12-08 no
    run said what its last check had cost."""
    from treadle.llm import get_usage

    before = get_usage().summary()
    after = run()
    now = get_usage().summary()
    record = (after.execution or {}).get(step)
    if not isinstance(record, dict) or now["calls"] == before["calls"]:
        return after
    spent = {k: round(now[k] - before[k], 4) for k in ("calls", "input_tokens", "output_tokens", "usd")}
    return replace(after, execution={**after.execution, step: {**record, "spent": spent}})


def review_unfinished(report: Report) -> bool:
    """True when the run's only problem is that its final review did not finish.

    A review that hung past its 90 seconds (2026-11-30, every section done) labelled the
    report partial, "some sections could not be finished", which was untrue, and counted
    the run as failed. The report is complete and says the cross-check did not run."""
    issues = (report.execution or {}).get("issues") or []
    return (bool(issues) and all(isinstance(i, dict) and i.get("code") in _REVIEW_ONLY for i in issues)
            and not (report.result or {}).get("error")
            and not (report.sections or {}).get("failed"))


def serialize_customer_report(report: Report) -> dict:
    """Persist the complete engine receipt, including failed or skipped sections."""
    report = replace(report, type=REPORT_TYPE)
    verdicts = {item["key"]: item for item in (report.sections or {}).get("sections", [])}
    # The steps are the sections this report planned: the eight research sections
    # always, and the analysis sections when the pack ran them.
    steps = ("prep",) + REPORT_ORDER + tuple(k for k in FULL_ORDER
                                             if k not in REPORT_ORDER and k in verdicts)
    # Report.ok does not treat every skipped section as an error on the legacy path;
    # this fixed report requires every planned output and a successful PREP receipt.
    sections_done = (all(verdicts.get(key, {}).get("status") in _DONE for key in steps)
                     and all(isinstance(report.result.get(key), dict) for key in steps
                             if verdicts.get(key, {}).get("status") == "ok"))
    unchecked = review_unfinished(report)
    complete = (report.ok or unchecked) and not report.stale and sections_done
    has_sections = any(isinstance(report.result.get(key), dict) for key in REPORT_ORDER)
    status = "complete" if complete else "incomplete" if has_sections else "failed"
    payload = _progress_result(verdicts, status=status, steps=steps)
    payload["_treadle"] = asdict(report)
    return _json_copy(payload)


def customer_report(result: dict) -> Report:
    """Restore our saved receipt for report/PDF routes without invoking models."""
    if not isinstance(result, dict) or result.get("_pipeline") != PIPELINE:
        raise ValueError("This is not a Treadle customer report")
    value = result.get("_treadle")
    if not isinstance(value, dict) or value.get("type") != REPORT_TYPE:
        raise ValueError("The Treadle report is not available yet")
    copied = _json_copy(value)
    copied["stale"] = tuple(copied.get("stale", ()))
    copied["disclosures"] = tuple(copied.get("disclosures", ()))
    copied["open_inputs"] = tuple(copied.get("open_inputs", ()))
    return Report(**copied)


def render_customer_report(result: dict) -> str:
    report = customer_report(result)
    status = result.get("_treadle_status")
    if status not in ("complete", "incomplete"):
        raise ValueError("No usable Treadle report was produced")
    rendered = render_html(report)
    if status == "incomplete" and report.ok:
        # The legacy Report.ok permits skipped sections and does not include stale
        # reads. Our fixed report still requires a prominent partial-result notice.
        rendered = rendered.replace(
            "<body>", "<body><aside class='notice'><strong>Incomplete report</strong> "
            "Some research is missing or uses superseded inputs. Review each section's "
            "limitations before using the conclusions.</aside>", 1)
    return rendered


#: What the child process runs. A module attribute, so a test can name a stand-in the
#: child can import (a patch in this process would not reach the child).
_CHILD_TARGET = __name__ + ":run_customer_pipeline"


def run_customer_pipeline_in_child(job_id: str, description: str, *,
                                   intake: dict | None = None,
                                   report_style: str | None = "full",
                                   geo: str | None = None,
                                   progress: Callable | None = None) -> dict:
    """run_customer_pipeline in a process of its own, for CASTOR_MAX_RUNS above one.

    Same arguments, same checkpoints, same result, same exceptions as far as the route
    can tell: an incomplete run comes back as CustomerPipelineIncomplete carrying the
    child's result, so the free-run refund rule (routes.research._readable) reads it
    unchanged. Only JSON crosses the boundary; the brief already is JSON. Added
    2026-11-19; see treadle/run_process.py for why a process.
    """
    from treadle.run_process import ChildRunFailed, run_in_child

    kwargs = {"description": description, "intake": intake, "report_style": report_style}
    if geo is not None:
        kwargs["geo"] = geo
    try:
        return run_in_child(job_id, _CHILD_TARGET, _json_copy(kwargs), progress)
    except ChildRunFailed as exc:
        if type(exc).__name__ == CustomerPipelineIncomplete.__name__ and exc.result:
            raise CustomerPipelineIncomplete(exc.result) from exc
        raise


def run_customer_pipeline(description: str, *, intake: dict | None = None,
                          report_style: str | None = "full", geo: str | None = None,
                          progress: Callable | None = None,
                          prep_model: Callable | None = None,
                          business_model: Callable | None = None,
                          compose_model: Callable | None = None,
                          author_model: Callable | None = None,
                          audit_model: Callable | None = None,
                          research: Callable | None = None,
                          review: Callable | None = None,
                          limits: ExecutionLimits = _DEFAULT_LIMITS,
                          analysis: bool = True,
                          analysis_producers: dict | None = None) -> dict:
    """Build the business object, PREP specification and dependency-ordered report.

    Research models may be injected by tests; normal calls use the configured live
    providers. PREP uses TREADLE_PREP_MODEL explicitly. Two correction rounds are a
    global ceiling and source tracing remains disabled by the pack's contract.

    The final checkpoint includes partial artifacts before an incomplete run raises,
    so the existing jobs worker records an error without losing the accepted work.
    """
    if not isinstance(description, str) or not description.strip():
        raise ValueError("A nonempty business description is required")
    if intake is not None and not isinstance(intake, dict):
        raise ValueError("intake must be a survey record object")
    if not isinstance(limits, ExecutionLimits):
        raise ValueError("The customer workflow requires finite execution limits")
    brief = {"description": description}
    if intake is not None:
        # How the business reaches its customers rides in the survey record. A run from the
        # survey's review page has it; any other is read here once (reach_reader.py), since
        # nothing downstream reads the founder's sentences for it any more.
        from .reach_reader import with_record
        brief["intake"] = with_record(intake, description)
    if report_style is not None:
        brief["report_style"] = report_style
    if geo is not None:
        if not isinstance(geo, str) or not geo.strip():
            raise ValueError("geo must be nonempty text when supplied")
        brief["geo"] = geo
    brief = _json_copy(brief)
    if prep_model is None:
        validate_customer_pipeline_config()
        prep_model = ExplicitPrepModel()
        if business_model is None:
            business_model = ExplicitPrepModel(model=prep_model.model_name, max_tokens=12000)
        if compose_model is None:
            # The pack leaves the composing pass out when a prep model is injected without
            # one, which this path always did: no customer report had a verdict, headline,
            # first steps or 90-day plan from 2026-11-20 to 2026-11-25.
            from .compose import _model as composing_model
            compose_model = composing_model()
        if author_model is None:
            # One author for the body (author.py), on the composing model. Off unless
            # asked for: it is a second paid pass, tried on one report before any more.
            author_model = authoring.chosen()
        if audit_model is None:
            # The last check runs for every customer report, on the composing model: left
            # to be injected, it would be skipped as the composing pass once was.
            from .compose import _model as checking_model
            audit_model = checking_model()
    key = "market_research_customer_" + uuid4().hex
    pack = build_report_type(
        key=key, prep_model=prep_model, business_model=business_model,
        compose_model=compose_model, research=research, review=review,
        max_workers=4, max_correction_rounds=2,
        business_max_calls=6, business_max_depth=6, limits=limits,
        analysis=analysis, analysis_producers=analysis_producers,
    )
    register(pack)
    steps = _FULL_STEPS if analysis else _STEPS
    try:
        verdicts: dict[str, dict] = {}
        _checkpoint(progress, _progress_result(verdicts, steps=steps))
        with TemporaryDirectory(prefix="treadle-customer-progress-") as directory:
            path = Path(directory) / "events.jsonl"
            path.touch()
            offset = 0
            # run_report's callbacks are killed/isolation-bounded subprocesses. The
            # actual customer persistence callback runs only on this caller thread.
            with ThreadPoolExecutor(max_workers=1, thread_name_prefix="treadle-report") as executor:
                future = executor.submit(run_report, key, brief,
                                         progress=partial(_append_progress, str(path)))
                while not future.done():
                    offset, changed = _read_progress(path, offset, verdicts, steps)
                    if changed:
                        _checkpoint(progress, _progress_result(verdicts, steps=steps))
                    time.sleep(0.05)
                _read_progress(path, offset, verdicts, steps)
                report = future.result()
        # The last check: sentences the report cannot stand behind are removed (audit.py).
        report = _costed(report, "audit", lambda: audit.cleaned(report, audit_model))
        # Then the body by one author, where one is asked for: written from the notes the
        # check has just read, and read once itself against those notes (author.added).
        report = _costed(report, authoring.KEY, lambda: authoring.added(report, author_model, audit_model))
        # Then the delivery check: what the calculator could not read, and figures the
        # report states two ways, said in the report itself (delivery_check.py).
        report = delivery_check.checked(report)
        result = serialize_customer_report(report)
        # The last step: the printed report, checked against its house rules. The PDF is
        # made from the same report when it is first opened; whether it can be is settled here.
        from .print import checked
        result["_print"] = checked(report)
        _checkpoint(progress, result)
        if result["_treadle_status"] != "complete":
            raise CustomerPipelineIncomplete(result)
        return result
    finally:
        # Each run owns its UUID key, including concurrent runs and failed PREP.
        REPORT_TYPES.pop(key, None)
