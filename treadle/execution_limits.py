"""Execution limits and process-wide call accounting for isolated report tasks.

These gates are inert in the legacy execution path. Each isolated worker activates one
scope, shared by every thread in that process, before it invokes trusted task code.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import math
import threading
import time
from typing import Callable, Iterator


def _count(name: str, value: int) -> None:
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a non-negative integer")


def _duration(name: str, value: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be finite and positive")
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be finite and positive")


@dataclass(frozen=True)
class ExecutionLimits:
    """Hard wall-clock bounds and attempt budgets; retries consume calls too."""

    run_timeout_s: float = 900
    task_timeout_s: float = 180
    review_timeout_s: float = 90
    max_model_calls: int = 120
    max_tool_calls: int = 100
    task_model_calls: int = 16
    task_tool_calls: int = 20
    review_model_calls: int = 3

    def __post_init__(self) -> None:
        for name in ("run_timeout_s", "task_timeout_s", "review_timeout_s"):
            _duration(name, getattr(self, name))
        for name in ("max_model_calls", "max_tool_calls", "task_model_calls",
                     "task_tool_calls", "review_model_calls"):
            _count(name, getattr(self, name))


@dataclass(frozen=True)
class TaskContract:
    """Optional validators run inside the task deadline and raise on invalid data."""

    input_validator: Callable | None = None
    output_validator: Callable | None = None

    def __post_init__(self) -> None:
        for name in ("input_validator", "output_validator"):
            value = getattr(self, name)
            if value is not None and not callable(value):
                raise TypeError(f"{name} must be callable or None")


class BudgetExceeded(RuntimeError):
    """A sticky call-budget or deadline failure, with a safe diagnostic reason."""


#: Why a provider refused every call, in words the person running the report can act on.
PROVIDER_STOPS = {
    "provider_billing": "The model provider refused the call: the account is out of credits "
                        "or over its billing limit. Add credits, then run this report again.",
    "provider_auth": "The model provider refused the call: the API key was rejected or lacks "
                     "access. Check the key, then run this report again.",
}


class ProviderFatal(BudgetExceeded):
    """A billing or auth refusal: every further call would fail the same way.

    A BudgetExceeded, so it travels the sticky path and no broad handler can lose it.
    The message is ours; provider text can carry request details.
    """

    def __init__(self, code: str) -> None:
        super().__init__(PROVIDER_STOPS[code])
        self.code = code


def _note_exhausted(kind: str, counts: dict, limits: dict) -> None:
    """The run's record says a budget ran out and what had been spent: everything after it
    in the task fails, and until 2026-12-09 nothing said how the calls had gone. Which
    tool spent them is in the run's tally of calls (run_files.tool_call)."""
    try:
        from treadle import run_files
        run_files.fault(run_files.ORCHESTRATOR, f"the task's {kind.replace('_', ' ')} ran out",
                        showed=run_files.LOUD, effect="everything after it in the task fails",
                        counts=counts, limits=limits)
    except Exception:                                        # noqa: BLE001 - a note never costs the run
        pass


class _Budget:
    def __init__(self, model_calls: int, tool_calls: int, deadline: float) -> None:
        self.limits = {"model_calls": model_calls, "tool_calls": tool_calls}
        self.counts = {"model_calls": 0, "tool_calls": 0}
        self.deadline = deadline
        self.failure: str | None = None
        self.fatal: str | None = None
        self.sealed = False
        self.lock = threading.Lock()

    def _check_locked(self) -> None:
        if self.sealed:
            raise BudgetExceeded("execution scope closed")
        if self.failure is None and time.monotonic() >= self.deadline:
            self.failure = "execution deadline exceeded"
        if self.fatal is not None:
            raise ProviderFatal(self.fatal)
        if self.failure is not None:
            raise BudgetExceeded(self.failure)

    def stop_for_provider(self, code: str) -> None:
        with self.lock:
            self.fatal = code

    def check(self) -> None:
        with self.lock:
            self._check_locked()

    def charge(self, kind: str) -> None:
        with self.lock:
            self._check_locked()
            if self.counts[kind] >= self.limits[kind]:
                self.failure = f"{kind} budget exhausted"
                _note_exhausted(kind, dict(self.counts), dict(self.limits))
                raise BudgetExceeded(self.failure)
            self.counts[kind] += 1

    def refund(self, kind: str) -> None:
        """Give back an attempt the provider refused unserved. Deadlines still bound retries."""
        with self.lock:
            self.counts[kind] = max(0, self.counts[kind] - 1)

    def usage(self) -> dict[str, int]:
        """Actual admitted attempts; refused calls do not consume an extra allowance."""
        with self.lock:
            return dict(self.counts)

    def seal(self) -> None:
        """Close admission before a terminal receipt snapshots usage."""
        with self.lock:
            try:
                self._check_locked()
            finally:
                self.sealed = True


_active_budget: _Budget | None = None
_scope_lock = threading.Lock()


@contextmanager
def activate_budget(*, model_calls: int, tool_calls: int,
                    deadline: float) -> Iterator[_Budget]:
    """Activate exactly one process-wide budget, including calls in nested threads."""
    global _active_budget
    _count("model_calls", model_calls)
    _count("tool_calls", tool_calls)
    _duration("deadline", deadline)
    scope = _Budget(model_calls, tool_calls, deadline)
    with _scope_lock:
        if _active_budget is not None:
            raise RuntimeError("an execution budget is already active")
        _active_budget = scope
    try:
        yield scope
    finally:
        with _scope_lock:
            _active_budget = None


def provider_fatal(code: str) -> None:
    """Stop this task, and through its receipt the run, on a billing or auth refusal."""
    scope = _active_budget
    if scope is not None:
        scope.stop_for_provider(code)
    raise ProviderFatal(code)


def bounded_execution_active() -> bool:
    return _active_budget is not None


def charge_model_call() -> None:
    scope = _active_budget
    if scope is not None:
        scope.charge("model_calls")


def refund_model_call() -> None:
    scope = _active_budget
    if scope is not None:
        scope.refund("model_calls")


def charge_tool_call() -> None:
    scope = _active_budget
    if scope is not None:
        scope.charge("tool_calls")


def tool_calls_left() -> int | None:
    """How many outside calls the task may still make; None with no limit in force. For
    work that is worth doing only with room to spare: charging past the limit fails the
    whole task, which optional reading must never do."""
    scope = _active_budget
    if scope is None:
        return None
    with scope.lock:
        return max(0, scope.limits["tool_calls"] - scope.counts["tool_calls"])


def check_budget() -> None:
    scope = _active_budget
    if scope is not None:
        scope.check()


def remaining_seconds() -> float | None:
    """Return the remaining worker deadline, or None for unbounded legacy callers."""
    scope = _active_budget
    if scope is None:
        return None
    scope.check()
    return max(0.0, scope.deadline - time.monotonic())
