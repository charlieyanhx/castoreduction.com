"""report/workshop_treadle.py: the workshop's analyst for the new (Treadle) reports.

The old analyst (report/workshop.py) reads the old report's fact layer and cites its key
paths. A new report has neither: what the founder reads is the printed document
(packs/market_research_next/print), so that is what the analyst reads too, in plain text,
and an answer points at an exhibit or a section by its name on the page.

Same contract as workshop.answer, so routes/workshop.py spends, records and refunds a turn
the same way: {text, citations, refused, usd, in_tok, out_tok, cache_read, cache_write,
seconds}. An answer with a number the report does not state (or the founder did not hand
over) is refused, and the refusal, never the number, is what the founder sees.
"""
from __future__ import annotations

import re
import time
from typing import Optional

from logger import get
from report.workshop import (CHAT_MODEL, EFFORT, MAX_TOKENS, REFUSAL, build_turns, describe_costs,
                             founder_text)

log = get("workshop")

TREADLE_CHAT_SYSTEM = """You are the senior market research analyst who wrote the report the founder is reading, and this is a working session about it. The report is above, exactly as the founder reads it: every section, table, figure, source line and open question.

RULES, in order of importance:
1. Answer only from the report. Every number you write must appear in the report. The first time you use a number, say where it is in square brackets, by exhibit or section, like [Exhibit 3] or [The numbers]. Never estimate, round to a nicer figure, or recall a figure from memory.
2. No illustrative figures. A number the report does not state is not written. If the report cannot answer the question, say it is not in the report and say what would settle it: which source, which measurement, or which fact only the founder has. The report's Open questions part often names the step already.
3. Length: 2 to 6 sentences, unless the founder asks for more. Plain prose; a short table only where numbers compare. Speak to the founder directly.
4. When the founder asks for a change to the report, say which kind it is and what it would cost, using the costs given below. A REWRITE recomposes the report's verdict, its summary, its recommended next steps and its 90-day plan with the founder's notes; the research and every figure stay as they are. A RE-RUN corrects an input the research depends on (a price, a cost, a location, a capacity, a rival the founder knows of) and runs the research again as a new report. A note costs nothing and rides into the next rewrite.
5. Do not put words in the founder's mouth or in the report's; quote the report where it helps. No em dashes."""

_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _numbers(text: str) -> set[float]:
    found = set()
    for n in _NUMBER.findall(text or ""):
        try:
            found.add(float(n.replace(",", "").rstrip(".")))
        except ValueError:
            pass
    return found


def untraced(answer: str, evidence: str) -> list[float]:
    """Numbers in the answer that the report and the founder's own words do not hold. A
    figure the report shows rounded (76.7% shown as 77%) counts as stated."""
    have = _numbers(evidence)
    rounded = {round(h) for h in have}
    return sorted(n for n in _numbers(answer) if n not in have and not (n == int(n) and n in rounded))


def build_prefix(report_text: str, description: str) -> str:
    """The stable prefix: the founder's description, then the report as they read it. The
    same report gives the same bytes every turn, so the prompt cache holds."""
    return (f"THE FOUNDER'S DESCRIPTION OF THE VENTURE:\n{description or '(none given)'}\n\n"
            f"THE REPORT, as the founder reads it:\n{report_text}")


def system_blocks(prefix: str, costs_block: str) -> list[dict]:
    """Cached prefix and rules, then the volatile costs (see report.workshop.system_blocks)."""
    return [
        {"type": "text", "text": prefix},
        {"type": "text", "text": TREADLE_CHAT_SYSTEM, "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": costs_block},
    ]


def answer(report_text: str, description: str, history: list, notes: list, message: str,
           quote: Optional[str] = None, model: str = CHAT_MODEL, costs: Optional[dict] = None,
           call=None) -> dict:
    """One checked turn over a new report. `call` replaces llm.call_long_text in tests."""
    from llm import call_long_text, cost_usd

    call = call or call_long_text
    prefix = build_prefix(report_text, description)
    costs_block = describe_costs(costs)
    turns = build_turns(history, notes, message, quote)
    t0 = time.time()
    out = call("", "", max_tokens=MAX_TOKENS, model=model, system_blocks=system_blocks(prefix, costs_block),
               messages=turns, effort=EFFORT)
    seconds = round(time.time() - t0, 1)
    text = (out.text or "").strip()
    if not text:
        raise RuntimeError(f"{out.model} returned no text (stop_reason={out.stop_reason or '?'})")
    usd = round(cost_usd(out.model, out.in_tok, out.out_tok, out.cache_read, out.cache_write), 4)
    receipt = {"in_tok": out.in_tok, "out_tok": out.out_tok, "cache_read": out.cache_read,
               "cache_write": out.cache_write, "usd": usd, "seconds": seconds}
    evidence = "\n".join((prefix, founder_text(turns, costs_block)))
    offenders = untraced(text, evidence)
    if offenders:
        log.warning("[workshop] new-report answer refused: %d number(s) not in the report: %s",
                    len(offenders), ", ".join(str(n) for n in offenders[:5]))
        return {"text": REFUSAL, "citations": [], "refused": True, **receipt}
    # The references stay in the text, where the page links "[Exhibit 3]" to the exhibit;
    # the list the old analyst filled with fact paths has nothing to point at here.
    log.info("[workshop] new-report answer in %.1fs, %d->%d tok, cache read %d, $%.4f", seconds,
             out.in_tok, out.out_tok, out.cache_read, usd)
    return {"text": text, "citations": [], "refused": False, **receipt}
