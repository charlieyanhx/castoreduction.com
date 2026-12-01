"""A report page with a FAKE analyst, for working on the workshop sidebar.

Runs the real app on a throwaway database with one finished report seeded from the
synthesis fixture (a real fact layer with the real Opus report on it), and patches the
Anthropic client at the constructor the long-text path builds, exactly as the tests do,
so a chat turn or a rewrite costs nothing and reaches nothing. Every route, credit and
gate is the real one; only the model is a stand-in that answers after a short pause with
a cited sentence, or refuses, or fails, depending on what the founder types:

    "invent"   an answer with a number the evidence does not hold (the D62 refusal)
    "fail"     the backend raises (the credit comes back, the sidebar says so)
    "slow"     a twelve-second answer, to see the clock

Start it, open the URL it prints, and the browser's guest cookie owns the report (the
first request to /dev/claim hands it over). Never run this on a public port.

    .venv/bin/python scripts/dev_workshop_server.py [port]

With CASTOR_DEV_FAST_RUNS=1 a new report or a re-run does not run the research either:
plan.run_plan hands back the same fixture after two seconds, so the survey, the progress
page and the handoff to the report can be driven end to end in seconds (the browser test
test_the_founder_path_in_a_real_browser.py starts this server that way).
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import Request     # module level: the route's annotation must resolve

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8767
FIXTURE = ROOT / "tests" / "fixtures" / "synthesis" / "diag01_result.json"
REPORT = ROOT / "tests" / "fixtures" / "synthesis" / "diag01_opus.md"
BRIEF = ("An independent specialty coffee shop with a small roastery, opening on a corner "
         "site in the Mission District of San Francisco, twelve hundred square feet, "
         "espresso around $5.50.")

# .env FIRST, THEN THE OVERRIDES. api loads .env without overriding what is set, so a
# switch popped here and loaded there came straight back; loading it ourselves first
# makes every line below the final word.
try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:
    raise SystemExit("python-dotenv is not installed here; start this with "
                     ".venv/bin/python so .env and the app's packages are available")
os.environ["JOBS_DB_PATH"] = os.path.join(tempfile.mkdtemp(prefix="castor-dev-"), "dev.sqlite")
os.environ["CASTOR_DAILY_RUNS"] = "50"
os.environ["ANTHROPIC_API_KEY"] = "sk-test-fake"
os.environ["LLM_ALLOW_PAID"] = "1"
os.environ["CASTOR_ALLOW_UNPAID_CREDITS"] = "1"       # the Buy button grants, no Stripe
for k in ("CASTOR_REQUIRE_LOGIN", "CASTOR_STUB_REPORT"):
    os.environ.pop(k, None)
# NO STRIPE, EVER, FROM HERE. api loads .env without overriding what is already set, so
# an empty key here beats the real one in .env and the Buy button takes the operator
# override instead of opening a checkout.
for k in ("STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET", "STRIPE_PRICE_WORKSHOP",
          "STRIPE_PRICE_REPORT", "RESEND_API_KEY"):
    os.environ[k] = ""


def _message(text: str):
    return SimpleNamespace(
        content=[SimpleNamespace(type="thinking", thinking=""),
                 SimpleNamespace(type="text", text=text)],
        stop_reason="end_turn",
        usage=SimpleNamespace(input_tokens=2000, output_tokens=200,
                              cache_read_input_tokens=44000, cache_creation_input_tokens=0))


class _Stream:
    def __init__(self, msg, delay):
        self.msg, self.delay = msg, delay

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get_final_message(self):
        time.sleep(self.delay)
        return self.msg


ANSWER = ("The obtainable revenue is about $645,289 a year [market_sizing.som.mid]. Validate it "
          "first by counting foot traffic on the corner at the peak hours for a week; the "
          "report's anchor is a county-wide average, not this block.\n\n"
          "- The least certain input is rent, which the brief did not state.\n"
          "- The verdict would change if the average ticket fell below the low case "
          "[market_sizing.som.low].")
# A new (Treadle) report: the analyst reads the printed report, so it cites exhibits.
TREADLE_ANSWER = ("The verdict rests on whether demand at the stated price fills the seats; the "
                  "break-even point is in [Exhibit 2] and the rival prices in [Exhibit 9].\n\n"
                  "- The least certain input is the number of customers a day, which the "
                  "founder estimated and nobody has counted.\n"
                  "- Counting the queue at the two nearest rivals for a week would settle it.")
INVENTED = "Rent on that block runs about $9,400 a month, which the model did not include."


class _FakeAnthropic:
    """anthropic.Anthropic, as the long-text path builds it: messages.stream(**kw)."""

    def __init__(self, **kw):
        assert "sk-" in (kw.get("api_key") or "")
        self.messages = self

    def stream(self, **kw):
        if kw.get("max_tokens", 0) > 4000:
            # a rewrite: hand the same report back with one visible change
            text = REPORT.read_text(encoding="utf-8").replace("# ", "# (rewritten) ", 1)
            return _Stream(_message(text), 6)
        last = ""
        for m in reversed(kw.get("messages") or []):
            if m.get("role") == "user":
                last = str(m.get("content") or "").lower()
                break
        system = " ".join(str(b.get("text") or "") for b in kw.get("system") or []
                          if isinstance(b, dict))
        if "fail" in last:
            raise RuntimeError("the fake backend was asked to fail")
        if "invent" in last:
            return _Stream(_message(INVENTED), 2)
        text = TREADLE_ANSWER if "THE REPORT, as the founder reads it" in system else ANSWER
        return _Stream(_message(text), 12 if "slow" in last else 2.5)


#: A saved new-report run that prints under every house rule (a run from 2026-11-23).
NEW_RUN = Path(os.environ.get("CASTOR_DEV_TREADLE_RUN")
               or ROOT / "out" / "treadle-scorecard" / "8fc3b22ea06034364e3882d6bd425548")


def _seed_new_report(jobs, iteration):
    """A finished new report from NEW_RUN, owned by nobody until /dev/claim?kind=new."""
    from packs.market_research_next.customer_pipeline import serialize_customer_report
    from treadle.run import Report

    if not (NEW_RUN / "report.json").is_file():
        print(f"  no new-report run at {NEW_RUN}; /dev/claim?kind=new is off", flush=True)
        return None
    raw = json.loads((NEW_RUN / "report.json").read_text(encoding="utf-8"))
    for key in ("stale", "disclosures", "open_inputs"):
        raw[key] = tuple(raw.get(key) or ())
    brief = json.loads((NEW_RUN / "brief.json").read_text(encoding="utf-8"))
    jid = jobs.create("plan", {"description": brief["description"], "pipeline": "treadle",
                               "intake": brief.get("intake")})
    jobs.update(jid, state="complete", result=serialize_customer_report(Report(**raw)))
    iteration.endow(jid, paid=True)
    return jid


def _fake_composer(system: str, user: str) -> dict:
    """The composing pass, as a stand-in: the stored composition, with a new headline that
    shows the founder's notes were read."""
    body = json.loads(user)
    time.sleep(3)
    notes = body.get("founder_notes") or ""
    return {"verdict": "Test before committing",
            "headline": "Rewritten with the founder's notes: the verdict rests on a measured count of daily customers.",
            "rationale": "The rewrite read the notes." + (" It was asked about the lease." if "lease" in notes else ""),
            "deciding_question": "How many customers a day does the site draw?",
            "figures_to_check": [], "market_estimate": None,
            "short_answer": "The plan should be tested before committing. The deciding unknown is the number of customers a day, which nobody has counted.",
            "how_to_find_out": [], "first_90_days": None}


def main() -> None:
    import uvicorn

    import api
    import iteration
    import jobs

    jobs._reset_for_tests()

    # SAY WHAT THE MODELS ARE, ONCE, HERE. A re-run or a new report from this server runs
    # the real pipeline on the real free chain (.env's Gemini or Groq key); only the
    # analyst is the stand-in. A process with no free key would run every step into
    # "No LLM API key found" ten minutes after the click, so it is refused at the door.
    fast = os.environ.get("CASTOR_DEV_FAST_RUNS", "").strip().lower() in ("1", "true", "yes")
    import llm
    chain = [b for b in llm.fallback_chain() if b != "anthropic"]
    if not chain and not fast:
        raise SystemExit("no free LLM backend is configured (GEMINI_API_KEY or GROQ_API_KEY "
                         "in .env); a re-run or a new report would fail on every step. "
                         "Start this with .venv/bin/python so .env is loaded.")
    print("  pipeline: the fixture, in two seconds (CASTOR_DEV_FAST_RUNS); analyst: stand-in"
          if fast else f"  pipeline models: {', '.join(chain)} (real); analyst: stand-in",
          flush=True)

    result = json.loads(FIXTURE.read_text(encoding="utf-8"))
    result["synthesis"] = {"markdown": REPORT.read_text(encoding="utf-8"),
                           "model": "claude-opus-5", "style": "full",
                           "usd": 0.56, "seconds": 159}
    result["intake"] = {"facts": {"avg_ticket": "$5.50", "square_feet": "1200",
                                  "seats": "28"}, "unknowns": ["rent"]}
    jid = jobs.create("plan", {"description": BRIEF, "intake": result["intake"]})
    jobs.update(jid, state="complete", result=result)
    iteration.endow(jid, paid=True)

    new_jid = _seed_new_report(jobs, iteration)

    @api.app.get("/dev/claim")
    def claim(request: Request, spend: int = 0, kind: str = ""):
        """Hand the seeded report to whoever is asking, then send them to it. `spend`
        drains that many credits first, to see the empty-pool state. `kind=new` is the
        new (Treadle) report."""
        from fastapi.responses import RedirectResponse
        owner = api._current_owner(request)
        target = new_jid if kind == "new" and new_jid else jid
        if spend:
            iteration.spend(target, spend, "dev: drained")
        c = jobs._conn()
        c.execute("UPDATE jobs SET owner_id = ? WHERE id = ?", (owner, target))
        c.commit(); c.close()
        return RedirectResponse(f"/jobs/{target}/report.html")

    def fake_run_plan(description, *a, progress=None, **kw):
        """The research, replaced by the fixture: the same finished report for any brief,
        after a pause long enough for the progress page to be seen working."""
        import copy
        time.sleep(2)
        out = copy.deepcopy(result)
        out.pop("_stub", None)
        return out

    print(f"\n  open  http://127.0.0.1:{PORT}/dev/claim"
          f"\n  new   http://127.0.0.1:{PORT}/dev/claim?kind=new\n", flush=True)
    with patch("anthropic.Anthropic", _FakeAnthropic), \
            patch("packs.market_research_next.compose._model", lambda: _fake_composer):
        if fast:
            with patch("plan.run_plan", fake_run_plan):
                uvicorn.run(api.app, host="127.0.0.1", port=PORT, log_level="warning")
        else:
            uvicorn.run(api.app, host="127.0.0.1", port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
