"""
Multi-backend LLM wrapper. Supports Anthropic, Groq, and Gemini.
Picks backend via LLM_BACKEND env var (default: auto-detect from available keys).

Call interface is identical regardless of backend: call_json() and call_text()
return the same types. Usage tracking works for all backends.

Supported backends + free tier:
  groq    → Llama 3.3 70B, 30 RPM free, set GROQ_API_KEY
  gemini  → Gemini 3.5 Flash, set GEMINI_API_KEY
  anthropic → Claude Haiku, paid, set ANTHROPIC_API_KEY
"""
from __future__ import annotations
import json
import re
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

from treadle.logger import get
from treadle.execution_limits import (
    BudgetExceeded, bounded_execution_active, charge_model_call, check_budget,
    refund_model_call,
    provider_fatal, remaining_seconds,
)

log = get("llm")


def _bounded_client_options() -> dict:
    """Disable invisible SDK retries only for an explicitly bounded execution."""
    if not bounded_execution_active():
        return {}
    check_budget()
    return {"max_retries": 0, "timeout": remaining_seconds()}


def _bounded_timeout() -> dict:
    """Refresh the request timeout after pacing or another provider attempt."""
    check_budget()
    remaining = remaining_seconds()
    return {} if remaining is None else {"timeout": remaining}


def _budget_sleep(seconds: float) -> None:
    """Keep existing backoff, but never sleep beyond the active task deadline."""
    check_budget()
    remaining = remaining_seconds()
    time.sleep(seconds if remaining is None else min(seconds, remaining))
    check_budget()


# ---------------------------------------------------------------------------
# Pricing ($ per 1M tokens). Free-tier backends are priced at $0.
# ---------------------------------------------------------------------------
PRICING = {
    # Anthropic
    "claude-haiku-4-5": {"input": 1.00, "output": 5.00},
    "claude-sonnet-4-5": {"input": 3.00, "output": 15.00},
    "claude-opus-4-6": {"input": 15.00, "output": 75.00},
    # The synthesis writer (report/synthesis.py) and its measured runner-up. Priced so the
    # run's cost ledger can show the analyst report under its own model: MEASURED
    # 2026-09-12, one Opus pass over a 141 KB fact layer was $0.50.
    "claude-opus-5": {"input": 5.00, "output": 25.00},
    "claude-sonnet-5": {"input": 2.00, "output": 10.00},
    # Treadle's PREP model (TREADLE_PREP_MODEL). Unlisted, it priced at zero and every
    # live run's receipt read $0.00. Its cache reads list at $0.20, half what
    # CACHE_READ_FACTOR derives, so a cached call here is slightly overstated.
    "claude-opus-5-5": {"input": 4.00, "output": 20.00},
    # The current Sonnet and Haiku (list prices, 2026-11-17). Unlisted, a run on either
    # priced at zero, as Opus 5.5 once did.
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00},
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50},
    # Groq free tier
    "llama-3.3-70b-versatile": {"input": 0.0, "output": 0.0},
    "llama-3.1-8b-instant": {"input": 0.0, "output": 0.0},
    "mixtral-8x7b-32768": {"input": 0.0, "output": 0.0},
    # Gemini free tier
    "gemini-2.0-flash": {"input": 0.0, "output": 0.0},
    "gemini-1.5-flash": {"input": 0.0, "output": 0.0},
}
DEFAULT_PRICING = {"input": 0.0, "output": 0.0}


#: Prompt caching, priced the way the API bills it: a cache read is a tenth of a fresh
#: input token and a cache write is a quarter more. The workshop chat is built on this,
#: since its stable prefix (the fact layer plus the analyst report, about 45k tokens) is
#: read from the cache on every turn after the first, which is what makes a turn cost
#: cents rather than a quarter.
CACHE_READ_FACTOR = 0.10
CACHE_WRITE_FACTOR = 1.25


def cost_usd(model: str, in_tok: int, out_tok: int, cache_read: int = 0,
             cache_write: int = 0) -> float:
    """Dollars for one call, priced per model. An unrecognised model prices at zero so a
    new model id counts its tokens without being able to break the accounting.

    `in_tok` is what the API calls input_tokens: the uncached part. Cache reads and
    writes are separate counts on the usage object and are priced at their own rates.
    """
    price = PRICING.get(model, DEFAULT_PRICING)
    per_in = price["input"] / 1_000_000
    return (in_tok * per_in + (out_tok / 1_000_000) * price["output"]
            + cache_read * per_in * CACHE_READ_FACTOR
            + cache_write * per_in * CACHE_WRITE_FACTOR)


# ---------------------------------------------------------------------------
# Usage tracker (unchanged — works for all backends)
# ---------------------------------------------------------------------------
@dataclass
class Usage:
    """Running LLM spend for this process: calls, tokens and dollars, split by model."""
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    usd: float = 0.0
    by_model: dict = field(default_factory=dict)
    #: Answers replayed from the cache: no call was made, so they are counted apart.
    cache_hits: int = 0

    def add(self, model: str, in_tok: int, out_tok: int, cache_read: int = 0,
            cache_write: int = 0) -> None:
        """Record one call. Cost is priced per model, falling back to DEFAULT_PRICING so an
        unrecognised model still counts rather than silently costing nothing. Cache
        tokens are priced at their own rates and shown on the slot only when a call
        actually used the cache, so the tally of a run that never did is unchanged."""
        cost = cost_usd(model, in_tok, out_tok, cache_read, cache_write)
        self.calls += 1
        self.input_tokens += in_tok
        self.output_tokens += out_tok
        self.usd += cost
        slot = self.by_model.setdefault(
            model, {"calls": 0, "in": 0, "out": 0, "usd": 0.0}
        )
        slot["calls"] += 1
        slot["in"] += in_tok
        slot["out"] += out_tok
        slot["usd"] += cost
        if cache_read:
            slot["cache_read"] = slot.get("cache_read", 0) + cache_read
        if cache_write:
            slot["cache_write"] = slot.get("cache_write", 0) + cache_write

    def summary(self) -> dict:
        """A JSON-able snapshot. Dollars rounded to 4dp, which is a cent on a hundred calls."""
        return {
            "calls": self.calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "usd": round(self.usd, 4),
            "by_model": {
                m: {**v, "usd": round(v["usd"], 4)} for m, v in self.by_model.items()
            },
            **({"cache_hits": self.cache_hits} if self.cache_hits else {}),
        }

    def log_summary(self) -> None:
        """Write one usage line to the log, for the end of a run."""
        s = self.summary()
        log.info(
            "usage: %d calls, %d in + %d out tokens, $%.4f",
            s["calls"], s["input_tokens"], s["output_tokens"], s["usd"],
        )


usage = Usage()
def reset_usage() -> None:
    global usage
    usage = Usage()
def get_usage() -> Usage:
    return usage


# ---------------------------------------------------------------------------
# Backend auto-detection
# ---------------------------------------------------------------------------
#: The Gemini models a call walks through, first to last. Fixed names lead because Google
#: moves the `latest` aliases: on 2026-11-03 gemini-flash-latest moved to a model that took
#: about 60 s for 540 tokens where these took 2 to 10 s, median time per call went from 20 s
#: to 80 s, and all five scorecard briefs ran out of time. The moving alias stays last, so a
#: run reaches it only when every fixed model has refused.
GEMINI_CHAIN = ("gemini-3.5-flash", "gemini-2.5-flash-lite", "gemini-flash-lite-latest",
                "gemini-flash-latest")

BACKEND_DEFAULTS = {
    "groq": {"model": "llama-3.3-70b-versatile", "key_env": "GROQ_API_KEY"},
    # A fixed name, never a `latest` alias: see GEMINI_CHAIN below.
    "gemini": {"model": "gemini-3.5-flash", "key_env": "GEMINI_API_KEY"},
    "anthropic": {"model": "claude-haiku-4-5", "key_env": "ANTHROPIC_API_KEY"},
}


# Which backends cost money. A fallback that silently reaches one of these turns a
# throttle into a bill — see fallback_chain().
PAID_BACKENDS = frozenset({"anthropic"})


def backend_configured(backend: str) -> bool:
    """Does this backend have a real key? A value ending in "..." is a placeholder pasted
    from a template, not a credential, and is treated as absent."""
    key = os.environ.get(BACKEND_DEFAULTS[backend]["key_env"], "").strip()
    return bool(key) and not key.endswith("...")


_configured = backend_configured


def paid_backend_allowed(backend: str = "anthropic") -> bool:
    """Has the operator said this paid backend may spend money on this run?

    ONE RULE, READ IN TWO PLACES. fallback_chain applies it to keep the JSON chain off the
    paid key on a throttle; the synthesis section applies it before writing the analyst
    report, which is a paid Opus call by design. Two copies of "LLM_ALLOW_PAID=1 or
    LLM_BACKEND=anthropic" would drift, and the drift would be a bill.
    """
    allow_paid = (os.environ.get("LLM_ALLOW_PAID", "").strip().lower()
                  in ("1", "true", "yes"))
    explicit = os.environ.get("LLM_BACKEND", "").strip().lower()
    return allow_paid or explicit == backend


def fallback_chain() -> list:
    """The backends _chain_text may try, in order.

    MEASURED PROBLEM: the chain used to be `[primary] + every other backend`. With GROQ,
    GEMINI and ANTHROPIC keys all present that is groq -> gemini -> anthropic, so the
    moment both free tiers throttle — Groq 30 RPM, Gemini 15 RPM, and a full run makes
    LLM calls in bursts (four 4Ps sections in parallel, multi-perspective consumer
    research) — the run quietly continues on the PAID key and bills for it. Spending
    someone's money as a side effect of throttling is a surprise, not a fallback.

    So a paid backend is only in the chain when the operator has said so: explicitly via
    LLM_BACKEND, via LLM_ALLOW_PAID=1, or by configuring no free backend at all (where
    excluding it would turn a working setup into no LLM).

    Backends with no key are dropped: trying one burns an attempt and a whole-chain
    backoff for a call that cannot succeed.
    """
    primary, _ = _backend_and_model()
    chain = [primary]
    for name in BACKEND_DEFAULTS:
        if name == primary or not backend_configured(name):
            continue
        if name in PAID_BACKENDS and not paid_backend_allowed(name):
            continue
        chain.append(name)
    return chain


_EXHAUSTED: dict = {"count": 0, "reason": ""}


def reset_exhaustion() -> None:
    _EXHAUSTED["count"] = 0
    _EXHAUSTED["reason"] = ""


def note_exhaustion(reason: str) -> None:
    """Record that every backend refused one call.

    Callers turn an exhausted chain into a failed step, and a failed step degrades the
    report — a missing market scale, no customer voice. Without this the artifact cannot
    tell "we could not look" from "we looked and found nothing", which is the distinction
    this pipeline keeps having to relearn.
    """
    _EXHAUSTED["count"] += 1
    _EXHAUSTED["reason"] = reason or _EXHAUSTED["reason"]


def exhaustion_summary() -> dict:
    """Why sections are missing, when EVERY backend refused.

    Empty when it did not happen, so a caller can stamp this on the result
    unconditionally. The distinction it carries is the whole point: those sections are
    absent because the pipeline could not look, not because the venture lacks signal, and
    a report that cannot tell a reader which one is misleading them.
    """
    if not _EXHAUSTED["count"]:
        return {}
    return {"count": _EXHAUSTED["count"], "reason": _EXHAUSTED["reason"],
            "note": ("one or more steps failed because every configured LLM backend "
                     "refused the call (free-tier rate limits). Sections derived from "
                     "those steps are absent because they could not be COMPUTED, not "
                     "because the venture lacks signal.")}


# Free-tier pacing. MEASURED on this machine: GROQ_API_KEY is empty, so the chain is
# Gemini ALONE at 15 RPM with no second free provider to absorb a throttle — the interval
# below is the entire rate budget, and the pipeline calls from ~8 ThreadPoolExecutor
# fan-outs (4Ps sections, evidence phase, place, discover, differentiators,
# competitor_pricing, run_labeled). A bare global read by N threads let every one of them
# decide "4s have passed" at the same instant and fire together, which is how a 15 RPM
# tier is exhausted in one breath — and why the LLM-dependent steps (market scale
# classification, customer voice) degraded while deterministic ones came through.
_GEMINI_MIN_INTERVAL = 4.0          # seconds between call STARTS, PER MODEL (15 RPM tier)
_gemini_next_free: dict = {}        # model -> earliest permitted start; guarded by the lock
_gemini_rate_lock = threading.Lock()


def _gemini_reset_rate_state() -> None:
    """Test seam: forget reservations so a case starts from a clean budget."""
    with _gemini_rate_lock:
        _gemini_next_free.clear()


def _gemini_rate_gate(model: str = "") -> None:
    """Block until this thread may START a call to `model`, then claim that slot.

    PER MODEL, deliberately. Google meters these separately — measured on run12, one run
    spread 39 calls across gemini-flash-latest and gemini-flash-lite-latest — and
    _call_gemini already walks a fallback list for exactly that reason. A single global
    interval would serialize models that do not share a quota, throwing away throughput
    the fallback list exists to provide, and with GROQ empty (Gemini is the whole chain)
    that throughput is the difference between a slow run and a broken one.

    RESERVE UNDER THE LOCK, SLEEP OUTSIDE IT. The lock only covers the arithmetic that
    hands out a slot, so two different models proceed concurrently while calls to the SAME
    model stay spaced. Sleeping while holding it would serialize everything again.

    The reservation is what makes it safe under the pipeline's ~8 ThreadPoolExecutor
    fan-outs: each caller claims a distinct future start time instead of N threads reading
    one timestamp, all concluding the interval has passed, and firing together — the burst
    that exhausted a 15 RPM tier and degraded the LLM-dependent steps.
    """
    key = model or "_default"
    with _gemini_rate_lock:
        now = time.time()
        start = max(now, _gemini_next_free.get(key, 0.0))
        _gemini_next_free[key] = start + _GEMINI_MIN_INTERVAL
    wait = start - time.time()
    if wait > 0:
        _budget_sleep(wait)


def _detect_backend() -> str:
    """Auto-detect from available API keys. Priority: groq > gemini > anthropic."""
    explicit = os.environ.get("LLM_BACKEND", "").lower()
    if explicit and explicit in BACKEND_DEFAULTS:
        return explicit
    for name, cfg in BACKEND_DEFAULTS.items():
        key = os.environ.get(cfg["key_env"], "").strip()
        if key and not key.endswith("..."):
            return name
    from treadle.errors import AuthError
    raise AuthError(
        "No LLM API key found. Set one of:\n"
        "  GROQ_API_KEY      (free at https://console.groq.com)\n"
        "  GEMINI_API_KEY    (free at https://aistudio.google.com)\n"
        "  ANTHROPIC_API_KEY (paid at https://console.anthropic.com)"
    )


def _backend_and_model() -> tuple[str, str]:
    backend = _detect_backend()
    model_override = os.environ.get("CLAUDE_MODEL") or os.environ.get("LLM_MODEL")
    model = model_override or BACKEND_DEFAULTS[backend]["model"]
    return backend, model


# ---------------------------------------------------------------------------
# Backend implementations
# ---------------------------------------------------------------------------
def _call_anthropic(system: str, user: str, max_tokens: int, model: str,
                    json_mode: bool = True) -> tuple[str, int, int]:
    import anthropic
    key = os.environ.get("ANTHROPIC_API_KEY", "")
    client = anthropic.Anthropic(api_key=key, **_bounded_client_options())
    kw: dict = dict(model=model, max_tokens=max_tokens, system=system,
                    messages=[{"role": "user", "content": user}])
    if model.startswith(_DEFAULT_SAMPLING_ONLY):
        # These always think, and thinking is billed inside max_tokens: without room a
        # 277-token slot ends at max_tokens with no answer. They reject temperature
        # (2026-11-17), so determinism is left to the cache, which keys on the model.
        kw["max_tokens"] = max(max_tokens, min(max_tokens + THINKING_ROOM, _NON_STREAMING_CAP))
        if model.startswith(_ADAPTIVE_THINKING_MODELS):
            kw["thinking"] = {"type": "adaptive"}
            kw["output_config"] = {"effort": JSON_EFFORT}
    else:
        kw["temperature"] = 0  # F2: deterministic — same input → same number
    charge_model_call()
    msg = client.messages.create(**kw, **_bounded_timeout())
    check_budget()
    _note_served(getattr(msg, "model", None), model)
    stop = str(getattr(msg, "stop_reason", "") or "")
    if stop in ("max_tokens", "refusal"):
        log.warning("[llm] %s stopped on %s; the answer may be empty or cut off", model, stop)
    # A thinking model's first block is its thinking, not the answer.
    text = "".join(block.text for block in msg.content
                   if getattr(block, "type", "text") not in ("thinking", "redacted_thinking")
                   and isinstance(getattr(block, "text", None), str))
    return text, msg.usage.input_tokens, msg.usage.output_tokens


# Models that take adaptive thinking and an effort level. budget_tokens is rejected with a
# 400 on these; older models reject `output_config`. Prefix-matched so a dated snapshot id
# lands on the same side as its family.
_ADAPTIVE_THINKING_MODELS = ("claude-opus-5", "claude-sonnet-5", "claude-haiku-5")
#: Models that accept only the default sampling settings: temperature, top_p or top_k at
#: any other value is a 400 (Claude 4.7 and later). Older models keep temperature 0.
_DEFAULT_SAMPLING_ONLY = _ADAPTIVE_THINKING_MODELS + (
    "claude-opus-4-7", "claude-opus-4-8", "claude-fable", "claude-mythos")
#: Tokens a thinking model may spend on thinking before a short JSON answer.
THINKING_ROOM = 12000
#: The SDK refuses a non-streaming call whose max_tokens implies more than ten minutes.
_NON_STREAMING_CAP = 20000
#: The most room a second asking goes up to (analysis/base.py). Above about 21,000 the SDK
#: refuses a call that has no deadline of its own, and a refused call is charged and retried.
MOST_ROOM = _NON_STREAMING_CAP
#: Effort for the short JSON slots: the level Opus 5.5 runs at when none is sent, stated
#: so the setting does not move when the default does.
JSON_EFFORT = "medium"


@dataclass(frozen=True)
class LongText:
    """One long prose answer and what it cost. `stop_reason` is kept because a report cut
    off at max_tokens is not a report, and only the caller can decide what to do about it.
    The two cache counts are what the API reports for a prompt-cached call; zero on a
    call that set no cache_control, so the writer's receipt is unchanged."""
    text: str
    in_tok: int
    out_tok: int
    stop_reason: str
    model: str
    cache_read: int = 0
    cache_write: int = 0


def call_long_text(system: str, user: str, max_tokens: int = 32000,
                   model: str = "claude-opus-5", *, system_blocks: list | None = None,
                   messages: list | None = None, effort: str = "high") -> LongText:
    """One long prose call on the anthropic backend, streamed, with usage recorded.

    A SEPARATE PATH FROM _call_anthropic, ON PURPOSE. That one serves the short JSON
    slots: non-streaming, with temperature 0 on the models that still take it and a fixed
    room to think on those that always think. Neither survives a frontier model writing an
    8,000-word report: a 32k-token answer needs streaming or the request times out, and
    thinking at the caller's effort is what the writing quality was measured with. Keeping the two apart means the JSON path cannot be broken by a
    change the prose path needs.

    THE SAME PATH SERVES A CACHED CONVERSATION. The workshop chat passes `system_blocks`,
    a list of system content blocks with cache_control on the last stable one, and
    `messages`, the conversation so far ending in the founder's turn; `system` and `user`
    are then ignored. The cache counts the API reports ride the receipt and the ledger,
    priced at their own rates, so a turn that read 45k tokens from the cache is costed
    as the cents it was and not the quarter it would have been.

    Errors are logged by kind, most specific first, and re-raised unchanged: the section
    assembler records the exception's own class as the reason, and a wrapper would hide
    it. Nothing here ever logs the key.
    """
    import anthropic
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        from treadle.errors import AuthError
        raise AuthError("ANTHROPIC_API_KEY is not set; the long-text path is anthropic only")
    client = anthropic.Anthropic(api_key=key, **_bounded_client_options())
    kw: dict = dict(model=model, max_tokens=max_tokens,
                    system=system_blocks if system_blocks is not None else system,
                    messages=(messages if messages is not None
                              else [{"role": "user", "content": user}]))
    if model.startswith(_ADAPTIVE_THINKING_MODELS):
        kw["thinking"] = {"type": "adaptive"}
        kw["output_config"] = {"effort": effort}
    t0 = time.time()
    try:
        charge_model_call()
        with client.messages.stream(**kw, **_bounded_timeout()) as stream:
            msg = stream.get_final_message()
        check_budget()
    except anthropic.RateLimitError as e:
        log.warning("[llm] %s rate-limited after %.0fs: %s", model, time.time() - t0, e)
        raise
    except anthropic.APIStatusError as e:
        log.warning("[llm] %s refused the request (HTTP %s): %s", model,
                    getattr(e, "status_code", "?"), e)
        raise
    except anthropic.APIConnectionError as e:
        log.warning("[llm] %s unreachable after %.0fs: %s", model, time.time() - t0, e)
        raise
    text = "".join(getattr(b, "text", "") for b in msg.content
                   if getattr(b, "type", "") == "text")
    in_tok = int(getattr(msg.usage, "input_tokens", 0) or 0)
    out_tok = int(getattr(msg.usage, "output_tokens", 0) or 0)
    cache_read = int(getattr(msg.usage, "cache_read_input_tokens", 0) or 0)
    cache_write = int(getattr(msg.usage, "cache_creation_input_tokens", 0) or 0)
    # Accounted the same way the chain accounts its calls: the process-wide by_model
    # tally, and the run ledger that result["_cogs"] is computed from.
    usage.add(_served_now(msg, model), in_tok, out_tok, cache_read, cache_write)
    try:
        from treadle import provenance as _trace
        _trace.record_llm(model, cached=False, in_tok=in_tok, out_tok=out_tok,
                          cache_read=cache_read, cache_write=cache_write,
                          duration=time.time() - t0)
    except Exception:
        pass
    log.info("call_long_text [%s] %d->%d tok (cache read %d, write %d), %.1fs, stop=%s",
             model, in_tok, out_tok, cache_read, cache_write, time.time() - t0,
             msg.stop_reason)
    check_budget()
    return LongText(text, in_tok, out_tok, str(msg.stop_reason or ""), model,
                    cache_read, cache_write)


def _call_groq(system: str, user: str, max_tokens: int, model: str,
               json_mode: bool = True) -> tuple[str, int, int]:
    from groq import Groq
    key = os.environ.get("GROQ_API_KEY", "")
    client = Groq(api_key=key, **_bounded_client_options())
    charge_model_call()
    resp = client.chat.completions.create(
        model=model, max_tokens=max_tokens,
        temperature=0, seed=42,  # F2: deterministic (Groq supports a seed)
        # Only when the caller wants JSON. call_text shares these backends, so a hardcoded
        # response_format meant the prose path was constrained to emit an object and
        # returned that raw text to be printed.
        **({"response_format": {"type": "json_object"}} if json_mode else {}),
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        **_bounded_timeout(),
    )
    check_budget()
    text = resp.choices[0].message.content or ""
    in_tok = getattr(resp.usage, "prompt_tokens", 0) or 0
    out_tok = getattr(resp.usage, "completion_tokens", 0) or 0
    return text, in_tok, out_tok


# Recent non-transient backend failures, so an exhausted chain can say WHY (see
# _record_backend_failure). Bounded — this is a diagnostic, not a log.
_LAST_CHAIN_ERRORS: list[str] = []
#: The model a provider says answered the last call on this thread. A fixed name can be
#: served by a newer model (gemini-3.5-flash by gemini-3.6-flash, 2026-11-03), and a
#: fallback answers under another name, so the name asked for is not the record.
_SERVED = threading.local()


def _note_served(name: object, asked: str) -> None:
    _SERVED.model = name if isinstance(name, str) and name.strip() else asked


def _served_now(msg: object, asked: str) -> str:
    """The model an Anthropic reply names, else the one asked for."""
    name = getattr(msg, "model", None)
    return name if isinstance(name, str) and name.strip() else asked


def _served(asked: str) -> str:
    """The model that answered the last call on this thread, read once."""
    name = getattr(_SERVED, "model", None)
    _SERVED.model = None
    return name or asked


#: The model behind the last call_json answer on this thread, for a caller to keep with
#: what it wrote: "cache" when the answer was replayed.
_ANSWERED = threading.local()


def answered_by() -> str | None:
    """The model that gave this thread's last call_json answer, read once."""
    name = getattr(_ANSWERED, "model", None)
    _ANSWERED.model = None
    return name


def _is_lite(model: str) -> bool:
    return "lite" in model

def _gemini_client():
    """The genai client. Separated so the request-shaping logic below is testable without
    a live key or a network round trip."""
    from google import genai
    return genai.Client(api_key=os.environ.get("GEMINI_API_KEY", ""),
                        **_gemini_http_options())


#: One Gemini call's ceiling. With the whole remaining task as its timeout, one 139 s call
#: to the slow alias (2026-11-03) was enough to spend most of a section's 480 s deadline.
GEMINI_CALL_TIMEOUT_S = 120.0
#: How often an overloaded model is asked again before the next one is tried.
GEMINI_BUSY_RETRIES = 2
GEMINI_BUSY_WAIT_S = 4.0


def _gemini_http_options() -> dict:
    """Gemini timeouts are milliseconds; attempts includes the original request. A call
    outside a report run has the same ceiling for one call: the survey's readers are asked
    there, and with no limit a connection that hung left the caller waiting without end
    (36 minutes on a re-recording, 2026-12-09). A founder would have watched a spinner."""
    if not bounded_execution_active():
        return {"http_options": {"timeout": int(GEMINI_CALL_TIMEOUT_S * 1000)}}
    check_budget()
    ceiling = min(GEMINI_CALL_TIMEOUT_S, remaining_seconds())
    return {"http_options": {"retry_options": {"attempts": 1},
                             "timeout": max(1, int(ceiling * 1000))}}


# Which models accept `thinking_config`, learned at runtime. Support is SPLIT across the
# models a free key can reach, and the two requirements conflict — measured live:
#   gemini-flash-latest / gemini-flash-lite-latest  -> 400 INVALID_ARGUMENT WITH it
#   gemini-3.5-flash                                -> emits ZERO characters WITHOUT it
# so no single static config works, and this is a per-model fact rather than a global one.
# (Re-measured 2026-11-03: flash-latest and 3.5-flash now answer both ways, flash-lite-latest
# still refuses it. The first attempt stays thinking-off, so nothing depends on the change.)
# Before this, `thinking_config` was sent unconditionally and the primary model rejected
# every request: the whole LLM layer returned _parse_error, reported to the user as
# "the model is busy (rate limit)".
#: flash-lite answers 400 to thinking_config. Known here, because every isolated worker is a
#: new process and each would otherwise pay a charged model call to learn it again.
_GEMINI_THINKING_OK: dict[str, bool] = {"gemini-flash-lite-latest": False}


def _call_gemini(system: str, user: str, max_tokens: int, model: str,
                 json_mode: bool = True, same_model_waits: tuple[float, ...] = ()) -> tuple[str, int, int]:
    # `same_model_waits`: seconds to wait before asking the SAME model again when it is
    # throttled, one wait for each further try, before any other model is asked. For a
    # caller whose answers have to be read alike from one call to the next (the survey's
    # readers): two models read one answer two ways (measured 2026-12-09), and a
    # throttle passes within its minute.
    # (rate slots are owned by _gemini_rate_gate, claimed per MODEL inside the loop
    # below rather than once per call here.)
    client = _gemini_client()
    full_prompt = f"{system}\n\n{user}"


    # Try multiple models on 429 — different models have separate quota pools.
    # cycle36: gemini-2.0-flash and gemini-2.5-flash now 404 for this key tier.
    # A full model's call never falls to a lite one: on 2026-11-17 the garage brief's
    # sections came back from gemini-2.5-flash-lite while gemini-3.5-flash was throttled,
    # and the report lost two points the full model had made. _chain_text's backoff asks
    # the full model again instead. Only a call that asked for lite (utility) gets lite.
    queue = [model, *(m for m in GEMINI_CHAIN
                      if m != model and (_is_lite(model) or not _is_lite(m)))]
    busy_retries = GEMINI_BUSY_RETRIES
    waits = list(same_model_waits)

    # Iter 39: kill the 5s+15s retry on 429. Per-minute quota doesn't reset
    # in seconds — falling through to the next model in the chain is always
    # faster. Was burning ~20s × N-calls per plan.
    last_err = None
    while queue:
      m = queue.pop(0)
      # Claim this MODEL's rate slot. Per model because Google meters them separately —
      # which is the reason the fallback list exists at all.
      _gemini_rate_gate(m)
      # Try the thinking-disabled form first unless this model has already rejected it.
      # `thinking_budget: 0` is load-bearing where supported (see cycle36 note below), so
      # it is dropped per model on evidence, never pre-emptively.
      for _use_thinking in ([True, False] if _GEMINI_THINKING_OK.get(m, True) else [False]):
        try:
            charge_model_call()
            response = client.models.generate_content(
                model=m,
                contents=full_prompt,
                # cycle36 CRITICAL FIX: thinking_budget=0 disables internal "thinking".
                # The newer Gemini models (2.5+/3.x) spend the ENTIRE max_output_tokens
                # budget on hidden thinking tokens, leaving nothing for the JSON →
                # truncated/empty output → parse_error. This was the real root cause of
                # TAM $0 and intermittent dropped sections (any tight-budget call —
                # spend/households use max_tokens=60 — got eaten by thinking). Verified:
                # with thinking off, 60 tokens emits clean JSON; with it on, even 512
                # tokens truncates mid-object. Also faster + cheaper.
                config={**({"response_mime_type": "application/json"}
                           if json_mode else {}),
                        "max_output_tokens": max_tokens,
                        "temperature": 0,  # F2: deterministic — same input → same number
                        "seed": 42,
                        **_gemini_http_options(),
                        **({"thinking_config": {"thinking_budget": 0}}
                           if _use_thinking else {})},
            )
            check_budget()
            text = response.text or ""
            usage_meta = getattr(response, "usage_metadata", None)
            in_tok = getattr(usage_meta, "prompt_token_count", 0) or 0
            out_tok = getattr(usage_meta, "candidates_token_count", 0) or 0
            _GEMINI_THINKING_OK[m] = _use_thinking
            _note_served(getattr(response, "model_version", None), m)
            return text, in_tok, out_tok
        except BudgetExceeded:
            raise
        except Exception as e:
            check_budget()
            last_err = e
            err_str = str(e)
            if _use_thinking and ("INVALID_ARGUMENT" in err_str or "400" in err_str):
                # This model does not accept thinking_config. Retry it once WITHOUT, and
                # remember, so the wasted attempt is paid once rather than per call.
                _GEMINI_THINKING_OK[m] = False
                log.info("gemini %s rejects thinking_config — retrying without it", m)
                continue
            if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                refund_model_call()
                if m == model and waits:
                    wait = waits.pop(0)
                    log.info("gemini 429 on %s: asking it again in %.0fs", m, wait)
                    time.sleep(wait)
                    queue.insert(0, m)
                    break
                log.info("gemini %s on %s — falling through to next model", "429", m)
                break
            if "503" in err_str or "UNAVAILABLE" in err_str:
                refund_model_call()
                if m == model and busy_retries:
                    # Overload passes in seconds, and the next model in the chain writes
                    # worse answers: on 2026-11-05 lite fallbacks failed PREP.
                    busy_retries -= 1
                    time.sleep(GEMINI_BUSY_WAIT_S)
                    queue.insert(0, m)
                    log.info("gemini 503 on %s — trying it again", m)
                    break
                log.info("gemini %s on %s — falling through", "503", m)
                break
            if isinstance(e, TimeoutError) or "timed out" in err_str.lower() \
                    or "timeout" in type(e).__name__.lower():
                # A stalled model usually stays stalled; the next has its own capacity.
                log.info("gemini timeout on %s — falling through", m)
                break
            if "404" in err_str or "NOT_FOUND" in err_str:
                log.warning("gemini model %s not available, skipping", m)
                break
            # Real unexpected error: bubble immediately
            raise

    raise last_err or RuntimeError("gemini: all models exhausted")


_BACKENDS = {
    "anthropic": _call_anthropic,
    "groq": _call_groq,
    "gemini": _call_gemini,
}


# ---------------------------------------------------------------------------
# Public API (unchanged interface)
# ---------------------------------------------------------------------------
def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.strip().rstrip("`").strip()
    return text


class _BackendRefused(Exception):
    """This backend refused on billing or auth; carries the code, never provider text."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


_BILLING_WORDS = ("credit balance", "insufficient_quota", "billing", "payment required")
_AUTH_WORDS = ("api key not valid", "api_key_invalid", "invalid x-api-key",
               "invalid api key", "authentication_error", "permission_denied")


def fatal_provider_code(exc: BaseException) -> str | None:
    """provider_billing or provider_auth when no retry can help; None otherwise.

    Read before the transient check: that one matches substrings like "500" and "ssl",
    which a request id can hold, so a refusal could pass for a server error.
    """
    status = getattr(exc, "status_code", None)
    text = str(exc).lower()
    if status == 402 or any(word in text for word in _BILLING_WORDS):
        return "provider_billing"
    if status in (401, 403) or any(word in text for word in _AUTH_WORDS):
        return "provider_auth"
    return None


def _try_one_backend(backend: str, system: str, user: str, max_tokens: int,
                     tier: Optional[str] = None) -> tuple[str, int, int, str] | None:
    """Try a single backend. Return (text, in_tok, out_tok, model) on success, None on transient failure."""
    cfg = BACKEND_DEFAULTS.get(backend) or {}
    key = os.environ.get(cfg.get("key_env", ""), "").strip()
    if not key or key.endswith("..."):
        return None
    fn = _BACKENDS.get(backend)
    if not fn:
        return None
    # W5-3: tier routing. model_for() honours CLAUDE_MODEL/LLM_MODEL itself, and
    # resolves anything it doesn't recognise to the default — never downward.
    from treadle.model.tiering import model_for
    model = model_for(tier, backend, cfg.get("model", ""))
    try:
        text, in_tok, out_tok = fn(
            system + "\n\nCRITICAL: Return valid JSON only. No markdown fences, no commentary.",
            user, max_tokens, model, json_mode=True,   # explicit: this chain is the JSON path
        )
        check_budget()
        return text, in_tok, out_tok, model
    except BudgetExceeded:
        raise
    except Exception as e:
        check_budget()
        code = fatal_provider_code(e)
        if code is not None:
            log.warning("[llm] %s refused the call (%s)", backend, code)
            _LAST_CHAIN_ERRORS.append(f"{backend}: {code}")
            del _LAST_CHAIN_ERRORS[:-8]
            raise _BackendRefused(code) from None
        es = str(e).lower()
        # Treat as transient: rate-limit, server error, timeout, AND transient network
        # faults. cycle36: the free Gemini tier frequently drops the TLS connection
        # ("SSL: UNEXPECTED_EOF_WHILE_READING", "server disconnected", "connection reset"),
        # which were NOT matched here → treated as a HARD failure with no retry → with no
        # second provider key set, the whole call returned parse_error (TAM $0, dropped
        # report sections). Classifying them transient lets the outer retry recover them.
        if any(t in es for t in ("429", "503", "500", "502", "504", "timeout", "timed out",
                                  "rate limit", "resource_exhausted", "unavailable",
                                  "overloaded", "unexpected_eof", "ssl", "eof occurred",
                                  "server disconnected", "connection reset",
                                  "connection aborted", "remotedisconnected",
                                  "connection error", "broken pipe", "deadline")):
            log.info("[llm] %s transient failure (%s) — falling through", backend, str(e)[:120])
            return None
        # Non-transient: re-raise so caller can decide
        log.warning("[llm] %s hard failure: %s", backend, e)
        # Keep the reason so the caller's user-facing message can name the real cause.
        # A 400 is OUR malformed request; reporting it as "rate-limited" sends the reader
        # off to wait for a quota that was never the problem — which is exactly how a dead
        # LLM layer stayed hidden behind "the model is busy".
        _LAST_CHAIN_ERRORS.append(f"{backend}: {e}")
        del _LAST_CHAIN_ERRORS[:-8]
        return None


def _chain_text(system: str, user: str, max_tokens: int,
                tier: Optional[str] = None) -> Optional[str]:
    """Run the cross-provider chain (primary → others) with whole-chain backoff.
    Returns raw text, or None when every backend is exhausted.

    cycle31: cross-provider fallback on transient failures (429s, timeouts, 5xxs);
    each provider has its own keys so saturating one doesn't block the call.
    cycle36: retry the WHOLE chain with backoff. With a single provider configured,
    one transient SSL/network/429 used to return parse_error immediately → TAM $0,
    dropped 4Ps sections, thin signals. A few backoff'd attempts recover the vast
    majority of these transient free-tier failures.
    """
    primary, _ = _backend_and_model()
    chain = fallback_chain()
    refused: dict[str, str] = {}

    _CHAIN_BACKOFF = (0.0, 3.0, 8.0, 15.0)  # backoff before attempts 1-4; free Gemini tier
    # can be unreachable for ~10s stretches, so a 4th attempt past that window matters
    for attempt, delay in enumerate(_CHAIN_BACKOFF):
        check_budget()
        if delay:
            _budget_sleep(delay)
        for backend in chain:
            if backend in refused:
                continue
            t0 = time.time()
            try:
                out = _try_one_backend(backend, system, user, max_tokens, tier)
            except _BackendRefused as exc:
                refused[backend] = exc.code
                continue
            check_budget()
            if out is None:
                continue
            text, in_tok, out_tok, model_used = out
            model_used = _served(model_used)
            _ANSWERED.model = model_used
            usage.add(model_used, in_tok, out_tok)
            try:
                from treadle import provenance as _trace
                _trace.record_llm(model_used, cached=False, in_tok=in_tok, out_tok=out_tok,
                                  duration=time.time() - t0)
            except Exception:
                pass
            log.debug("call_json [%s/%s] %d→%d tok, %.1fs",
                      backend, model_used, in_tok, out_tok, time.time() - t0)
            if backend != primary:
                log.info("[llm] cross-provider fallback succeeded on %s (primary %s exhausted)",
                         backend, primary)
            check_budget()
            return text
        usable = [backend for backend in chain if backend_configured(backend)]
        if usable and all(backend in refused for backend in usable):
            # Backing off cannot help. Legacy callers read None; a bounded run stops.
            if bounded_execution_active():
                provider_fatal(refused[usable[0]])
            return None
        if attempt < len(_CHAIN_BACKOFF) - 1:
            log.info("[llm] chain exhausted (attempt %d/%d) — backing off %.0fs and retrying",
                     attempt + 1, len(_CHAIN_BACKOFF), _CHAIN_BACKOFF[attempt + 1])
    log.warning("[llm] ALL backends exhausted after %d attempts (chain: %s)",
                len(_CHAIN_BACKOFF), ", ".join(chain))
    check_budget()
    return None


def _cache_key(system: str, user: str, response_model: Optional[type] = None,
               tier: Optional[str] = None) -> str:
    """Cache key over the full prompt — and the schema fingerprint when validating,
    so a schema change never serves a stale shape from cache.

    W5-3: the tier is part of the key. The same prompt at two tiers is answered by two
    different models, so a shared slot would let a UTILITY-model answer be served as a
    REASONING one (or vice versa) depending only on which ran first.
    """
    import hashlib
    schema_part = ""
    if response_model is not None:
        schema_part = response_model.__name__ + json.dumps(
            response_model.model_json_schema(), sort_keys=True)
    from treadle.model.tiering import model_for, resolve_tier
    # The backend and model are part of the key: one model's answer must never be
    # replayed as another's, as a free model's was for a paid run before 2026-11-12.
    try:
        backend, model = _backend_and_model()
        model = model_for(tier, backend, model)
    except Exception:  # no backend configured: the call itself will say so
        backend = model = "none"
    parts = (system, user, schema_part, resolve_tier(tier), backend, model)
    digest = hashlib.sha256("|||".join(parts).encode()).hexdigest()[:16]
    return f"llm_json:{digest}"


def _json_tail_expectation(text: str) -> str | None:
    """Walk the JSON and report what it is still waiting for at the end.

    Returns "string" (inside an unterminated string), "value" (a value is required and absent),
    "colon" (a key was written with no separator), "key", "comma", or None when the text is
    structurally complete at the top level.

    WHY A SCANNER RATHER THAN MORE PATTERNS. _truncated_value below used to work purely by
    enumerating the shapes a cut VALUE can take, and a cut landing at a value POSITION was not
    in the list -- so `{"id": 2, "source":` was declared clean and json_repair fabricated
    `{"id": 2, "source": ""}`, dropping every field after the cut. That cost three consecutive
    unpublishable reports. Enumerating known-bad endings will keep having holes; asking the
    structure what it expects cannot.
    """
    in_str = esc = False
    stack: list[dict] = []          # {"kind": "{"|"[", "expect": key|colon|value|comma}
    for ch in text:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
                if stack:
                    top = stack[-1]
                    if top["kind"] == "{" and top["expect"] == "key":
                        top["expect"] = "colon"      # a key just closed; ':' must follow
                    elif top["expect"] == "value":
                        top["expect"] = "comma"      # a string value satisfied the slot
            continue
        if ch == '"':
            in_str = True
            continue
        if ch.isspace():
            continue
        if ch in "{[":
            if stack and stack[-1]["expect"] == "value":
                stack[-1]["expect"] = "comma"        # this container IS the awaited value
            stack.append({"kind": ch, "expect": "key" if ch == "{" else "value"})
            continue
        if ch in "}]":
            if stack:
                stack.pop()
            if stack and stack[-1]["expect"] == "value":
                stack[-1]["expect"] = "comma"
            continue
        if ch == ":":
            if stack and stack[-1]["kind"] == "{":
                stack[-1]["expect"] = "value"
            continue
        if ch == ",":
            if stack:
                stack[-1]["expect"] = "key" if stack[-1]["kind"] == "{" else "value"
            continue
        # Any other character belongs to a number or a bare keyword, which fills a value slot.
        if stack and stack[-1]["expect"] == "value":
            stack[-1]["expect"] = "comma"
    if in_str:
        return "string"
    return stack[-1]["expect"] if stack else None


def _truncated_value(text: str) -> str | None:
    """Name the in-progress value this text ends inside, or None if it ends cleanly.

    json_repair happily completes a value that was cut off mid-write, and the result is
    valid JSON carrying a number the model never wrote. Measured on the installed version:

        '{"households": 8872, "radius_m": 30'  -> radius_m = 30      (was writing 3000)
        '{"tam_usd": 1234567, "sam_usd": 98'   -> sam_usd  = 98      (was writing 98000000)
        '{"price": 12.'                        -> price    = 12.0
        '{"tam": 2.5e'                         -> tam      = 2.5

    Each returns with error=None and flows into the report as a figure. A 30 m radius in
    place of 3,000 m is the 372x county-scale class of error by another route.

    A bare trailing number CANNOT be recovered: '{"tam_usd": 1234567' is indistinguishable
    from a complete value that lost its brace and a truncated 12345670. The text does not
    carry the information needed to tell them apart, so the only honest move is to decline
    and let call_json's existing retry re-ask. One extra call is a trivial price.

    Structural damage AFTER a provably complete value — a missing brace following a closed
    string, `true`/`false`/`null`, or a closed bracket, plus trailing commas — stays
    salvageable, because nothing there is ambiguous."""
    t = text.rstrip()
    if not t:
        return None
    # An odd number of unescaped quotes means a string is still open.
    unescaped = len(re.findall(r'(?<!\\)"', t))
    if unescaped % 2:
        return "an unterminated string"
    # These must be NUMBER-aware, not character-aware. A bare trailing `e` is the last
    # letter of `true`, and a bare trailing `.` is the end of an English sentence — treating
    # either as a cut number reports prose and booleans as truncated.
    if re.search(r'\d$', t):
        # A digit at the very end: either a finished number missing its delimiter, or a
        # number cut mid-write. Indistinguishable, therefore untrusted.
        return "a number with no closing delimiter"
    if re.search(r'\d\.$', t):
        return "a number cut after its decimal point"
    if re.search(r'\d(?:\.\d*)?[eE][-+]?$', t):
        return "a number cut inside its exponent"
    if re.search(r'[:\[,]\s*[-+]$', t):
        return "a number that is only a sign"
    if re.search(r'[:\[,]\s*(?:tru|fals|nul)$', t):
        return "a truncated keyword"
    # A cut at a value POSITION: the key exists and its value does not. MEASURED — this is the
    # hole that let run4's product payload through. It ended at `{"id": 2, "source":`, the guard
    # said clean, and json_repair invented `"source": ""` while silently dropping `narrative`
    # and everything after the cut. Two of the four citations the model was writing survived,
    # orphaning two superscript markers in the prose, and THAT was the dangling_citations BLOCK
    # on run5, run6 and run7. A trailing comma is deliberately NOT included: a comma means
    # another pair was coming and none was written, so dropping it fabricates nothing, whereas
    # a colon leaves a pair that exists missing its value.
    expectation = _json_tail_expectation(t)
    if expectation == "value":
        return "a key with no value"
    if expectation == "colon":
        return "a key with no value separator"
    return None


#: How the problem with an answer begins when the answer was cut off for room. A caller
#: that can give more room looks for this (analysis/base.call_model).
TRUNCATED = "response truncated"


def _parse_payload_ex(text: str) -> tuple[Optional[object], Optional[str], bool]:
    """Fences → json.loads → json_repair salvage. Returns (obj, error, repaired).

    `repaired` is True when the object only exists because json_repair patched the text. Callers
    must NOT persist a repaired result: MEASURED, call_json cached one and cache.py's 7-day TTL
    replayed it into three consecutive runs, turning a single truncated response into three
    unpublishable reports whose product section was byte-identical.
    """
    text = _strip_fences(text)
    try:
        return json.loads(text), None, False
    except json.JSONDecodeError as e:
        cut = _truncated_value(text)
        if cut:
            # Refuse rather than commit a fabricated value. The caller retries.
            log.warning("call_json: output ends in %s — refusing the json_repair salvage "
                        "rather than publish a value the model did not write (likely a "
                        "max_tokens cutoff)", cut)
            return None, f"{TRUNCATED}: ends in {cut} ({e})", False
        try:
            import json_repair
            result = json_repair.loads(text)
            if result and isinstance(result, (dict, list)):
                log.warning("call_json: json_repair repaired structure after a complete "
                            "final value — usable for this call, NOT cached")
                return result, None, True
        except ImportError:
            log.debug("json_repair not installed, parse error will propagate")
        except Exception:
            pass
        return None, str(e), False


def _parse_payload(text: str) -> tuple[Optional[object], Optional[str]]:
    """Two-tuple shim over _parse_payload_ex, kept for existing callers and tests."""
    obj, error, _repaired = _parse_payload_ex(text)
    return obj, error


def call_json(system: str, user: str, max_tokens: int = 2000,
              response_model: Optional[type] = None, max_retries: int = 2,
              tier: Optional[str] = None, memory=None, reask_cut_off: bool = True) -> dict:
    """
    Call the configured LLM backend with JSON mode, through the cross-provider chain.

    W1 (H-plan D2-3): structured output with auto re-ask. With `response_model` (a
    Pydantic BaseModel class), the schema is shown to the model, the response is
    validated, and a malformed/invalid response triggers a corrective RE-ASK carrying
    the exact validation error — up to `max_retries` times — before the last-resort
    `_parse_error` dict. Schemaless calls keep their old shape but also get one
    corrective re-ask on unparseable output instead of failing immediately.
    Validated results are returned as plain dicts (model_dump), so callers keep the
    dict interface, and `.get("_parse_error")` checks continue to work.
    """
    import os
    check_budget()
    from treadle.cache import get as cache_get, put as cache_put
    # cycle31-r3: LLM_CACHE_BYPASS=1 disables read+write of cache, used for
    # statistical sampling so each --samples N run gets fresh LLM responses
    # and we measure real variance instead of cache hits.
    bypass = os.environ.get("LLM_CACHE_BYPASS", "").strip() in ("1", "true", "yes")
    # W5-4: standing context goes in FRONT of the system prompt, and therefore into
    # the cache key — two runs with different established facts are different calls.
    # Passed explicitly rather than read from a global: the pipeline runs several
    # ventures concurrently in one process, and a shared global would leak one
    # venture's established facts into another's prompts.
    if memory is not None:
        system = memory.apply(system)
    cache_key = _cache_key(system, user, response_model, tier)
    if not bypass:
        cached = cache_get(cache_key)
        if cached is not None:
            log.debug("call_json cache HIT %s", cache_key)
            usage.cache_hits += 1
            _ANSWERED.model = "cache"
            try:
                from treadle import provenance as _trace
                _trace.record_llm("cache", cached=True)
            except Exception:
                pass
            check_budget()
            return cached

    system_full = system
    if response_model is not None:
        system_full = (
            system + "\n\nYour JSON response MUST match exactly this JSON Schema:\n"
            + json.dumps(response_model.model_json_schema(), sort_keys=True)
        )

    # Preserve legacy schemaless re-asks; bounded callers can explicitly disable them.
    retries = max_retries if response_model is not None else 1
    if bounded_execution_active():
        retries = max(0, max_retries if response_model is not None else min(max_retries, 1))
    attempts = 1 + retries
    error: Optional[str] = None
    text: str = ""
    for attempt in range(attempts):
        check_budget()
        if attempt == 0:
            user_msg = user
        else:
            log.info("[llm] corrective re-ask %d/%d: %s", attempt, attempts - 1,
                     (error or "")[:160])
            user_msg = (
                f"{user}\n\nYour previous response was invalid — {error}\n"
                f"Previous response:\n{text[:1500]}\n\n"
                "Return ONLY the corrected JSON. No prose, no fences."
            )
        raw = _chain_text(system_full, user_msg, max_tokens, tier)
        check_budget()
        if raw is None:
            _why = ("invalid request rejected by every backend (a 400 — this is a bug in "
                    "the request, not throttling; see the llm log)"
                    if any("INVALID_ARGUMENT" in str(x) or "400" in str(x)
                           for x in _LAST_CHAIN_ERRORS)
                    else "rate-limited or unavailable")
            note_exhaustion(_why)
            return {"_parse_error": f"all backends exhausted ({_why})",
                    "_raw": "", "_chain_tried": fallback_chain()}
        text = raw
        obj, error, repaired = _parse_payload_ex(text)
        if obj is None:
            if not reask_cut_off and (error or "").startswith(TRUNCATED):
                # The caller gives a cut-off answer more room itself (analysis/base.py):
                # asked again here with the same room it ends the same way.
                attempts = attempt + 1
                break
            continue
        if response_model is not None:
            try:
                result: dict = response_model.model_validate(obj).model_dump()
            except BudgetExceeded:
                raise
            except Exception as e:
                check_budget()
                error = str(e)
                continue
        else:
            result = obj
        # A REPAIRED PARSE IS USABLE ONCE, NEVER PERSISTED. Caching one is how a single
        # truncated run4 response became the dangling_citations BLOCK on run5, run6 AND run7 —
        # the salvaged dict (missing `narrative`, carrying a json_repair-invented empty
        # citation source) sat in .cache.sqlite under a 7-day TTL and every later run replayed
        # it. Returning it to THIS caller is fine; freezing it for a week is not.
        if not bypass and not repaired:
            cache_put(cache_key, result)
        elif repaired:
            log.warning("call_json: not caching a json_repair-salvaged result — a repaired "
                        "parse must not be replayed by later runs")
        check_budget()
        return result

    log.warning("call_json: invalid after %d attempt(s): %s", attempts, (error or "")[:200])
    check_budget()
    return {"_parse_error": f"invalid after {attempts} attempt(s): {error}",
            "_raw": _strip_fences(text)[:2000]}


def call_text(system: str, user: str, max_tokens: int = 2000,
              tier: Optional[str] = None, memory=None) -> str:
    """One LLM call that returns PROSE rather than JSON.

    Separate from call_json because json_mode is not a formatting preference: Groq and
    Gemini both hardcode structured output when it is on, so asking for prose through the
    JSON path returns a quoted string or a refusal.
    """
    check_budget()
    if memory is not None:
        system = memory.apply(system)
    backend, model = _backend_and_model()
    from treadle.model.tiering import model_for
    model = model_for(tier, backend, model)
    fn = _BACKENDS[backend]
    # json_mode=False: this is the prose path. Groq and Gemini both hardcoded structured
    # output, so every call_text caller -- agents/synthesis.py's research_brief, which the
    # report renders verbatim -- was asking a model constrained to emit a JSON object for a
    # paragraph. Invisible on Anthropic, which never set a response format, which is how it
    # went unnoticed.
    text, in_tok, out_tok = fn(system, user, max_tokens, model, json_mode=False)
    check_budget()
    usage.add(_served(model), in_tok, out_tok)
    return text
