"""Persist the founder's opening description and the approved optional survey.

The model extracts suggestions from conversation; deterministic question planning
owns the survey. Revised sessions confirm only founder-authored answers and preserve
all original description text for report preparation. SQLite keeps drafts restorable
across workers and restarts.
"""
from __future__ import annotations
import os
import sqlite3
import json
import re
import time
from pathlib import Path
import uuid
from threading import Lock
from typing import Any

from capabilities.effort import STANDARD, resolve_effort
from llm import call_json
from logger import get
from survey_questions import FIELDS as SURVEY_FIELDS, OPENING_QUESTION, SURVEY_VERSION

log = get("intake")


REQUIRED_FIELDS = ("product", "target_customer", "business_model", "geography")
NICE_TO_HAVE_FIELDS = ("pricing", "differentiation", "stage", "key_features")

# Revised question fields plus legacy answers retained for older clients and reports.
# The visible question order comes exclusively from survey_questions.py.
TREE_FIELDS = (
    "status_quo", "monthly_cost_estimate", "customer_evidence", "named_competitors",
    "success_target", "delivery_mode", "service_capacity", "scalability",
    "acquisition_channels", "unit_economics", "fixed_costs", "constraints",
    "capacity", "avg_ticket", "rent_estimate",
    "pricing_unit_scope", "seats_per_account", "sales_motion",
    "avg_order", "unit_cost", "channel",
    "team_size", "rate_basis",
    "take_rate", "side_first", "avg_transaction",
    "payer", "audience_threshold", "hybrid_legs",
    "site", "locations_count", "local_anchor", "real_traction", "regulatory",
    "kind_fork", "expected_volume", "target_basis",
)
ALL_FIELDS = REQUIRED_FIELDS + NICE_TO_HAVE_FIELDS + TREE_FIELDS

# HOW THE REPORT READS is the founder's call, not a fact about the venture. The fact layer
# is the product; the writing is delegated under a citation gate, and the founder picks
# which of three shapes that writing takes: a one-page decision memo, the full analysis
# with every number linked to its source, or an operating plan for the first 90 days.
# The choice rides the intake record as `report_style` rather than `extracted`, because
# a preference in `extracted` would become a "fact", enter the classifier's blob and be
# composed into the brief the pipeline reads. The source of truth for the names is
# report/synthesis.STYLES; this is the intake's local copy, kept here on purpose because
# intake never imports report/. Keep the two tuples identical.
REPORT_STYLES = ("memo", "full", "operating")
DEFAULT_REPORT_STYLE = "full"

# The escape hatch: a founder who answers vaguely forever must not be trapped in the
# interview. After this many user turns, every still-open tree question is marked as an
# assumption and the session goes ready — the report then discloses what was assumed.
MAX_TREE_TURNS = 15


INTAKE_PROMPT = """You are an analyst interviewing a founder to gather just enough information to run a market-research pipeline. Be conversational, warm, and concise — never interrogative.

Your job each turn:
1. Read the conversation so far.
2. Update what you know in `extracted` (8 possible fields below).
3. Decide:
   - If at least the 4 REQUIRED fields are filled with usable answers, set `next_action="ready"` and write a clean `final_description` paragraph.
   - Otherwise, set `next_action="ask"` and write ONE focused next question. Cover multiple gaps in one question if natural.

REQUIRED fields:
  - product: 1-2 sentences on what the product does
  - target_customer: who buys/uses (specific is better than generic)
  - business_model: DTC, B2B SaaS, marketplace, retail, ad-supported, …
  - geography: country/region (default "US" if unstated after asking once)

NICE-TO-HAVE (ask only if there's space; don't over-ask):
  - pricing: any pricing info or stage if not set
  - differentiation: what makes them different from incumbents
  - stage: idea / pre-launch / launched / scaling
  - key_features: 2-4 standout capabilities

Rules:
- NEVER ask more than ONE question per turn.
- Acknowledge what you just learned in 1 short clause before asking the next thing.
- If a user gives a great paragraph dump, fill multiple fields at once.
- After 6 user messages with critical gaps still open, lower the bar — go ready with what you have and note the gaps in the final paragraph.
- The `final_description` (when ready) must be a single coherent paragraph (~80-150 words) suitable as input to a market-research pipeline. Don't pad, don't add fictional detail.

PENDING FIELD: {pending_field}
OTHER FIELDS THIS VENTURE'S INTERVIEW USES (store any answer that fits one, whatever was
asked): {active_fields}
The interviewer's LAST question asked about this specific field. If the user's message
answers it — even partially, even just a number — store the answer under exactly this key in
`extracted`. If the user clearly says they don't know, leave it null (the system records the
"don't know" separately). Any OTHER facts in the message still go to their own fields.

CONVERSATION SO FAR:
{transcript}

CURRENT EXTRACTED STATE (may be empty on first turn):
{extracted}

USER MESSAGE COUNT: {user_msg_count}

Return JSON:
{{
  "extracted": {{
    "product": "..." or null,
    "target_customer": "..." or null,
    "business_model": "..." or null,
    "geography": "..." or null,
    "pricing": "..." or null,
    "differentiation": "..." or null,
    "stage": "..." or null,
    "key_features": ["..."] or null,
    "<the pending field, when one is named above>": "..." or null
  }},
  "next_action": "ask" or "ready",
  "next_question": "your next question (when next_action=ask)" or null,
  "final_description": "single-paragraph description for the pipeline (when next_action=ready)" or null,
  "reasoning": "1 short sentence on why you chose ask vs ready"
}}"""


#: Intake state lives in SQLite, in the same database as everything else.
#:
#: IT USED TO BE A MODULE DICT, and that cost three separate things.
#:
#:   ONE PROCESS ONLY. A second uvicorn worker cannot see another worker's dict, so a
#:   visitor whose next request landed on the other process lost their interview. That one
#:   dict was the only thing standing between this app and running more than one instance;
#:   every other cross-request fact (jobs, quota slots, sessions, guest ids) is already
#:   either in SQLite or in a signed cookie.
#:
#:   A RESTART LOST EVERY IN-FLIGHT SURVEY. Deploys included.
#:
#:   AND get_session RETURNED A SHALLOW COPY, so a caller mutating the session it was
#:   handed persisted NESTED writes (session["extracted"][f] = ...) and silently dropped
#:   TOP-LEVEL ones. Measured: `form_submitted`, `final_description`, `confirmed` — so
#:   POST /intake/{id}/confirm answered correctly and GET .../confirmation then reported
#:   the session unconfirmed — and `founder_fields`, whose whole job is to stop the
#:   extractor overwriting a founder's correction. setdefault on a copy makes a new list
#:   nobody keeps, so that protection had never once survived the request that set it.
#:
#: Writes are explicit now: mutate, then save_session(). A dict that silently persisted
#: some keys and not others is the bug, so nothing here pretends to auto-save.
_SESSION_TTL_S = 7 * 24 * 3600
_lock = Lock()


#: An unasked message longer than this is a description, not a statement of the revenue
#: model, and is not filed into business_model verbatim (2026-11-20).
_VERBATIM_MODEL_WORDS = 40

def _sdb() -> sqlite3.Connection:
    conn = sqlite3.connect(
        os.environ.get("JOBS_DB_PATH") or str(Path(__file__).parent / ".jobs.sqlite"),
        timeout=10, isolation_level=None)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("""CREATE TABLE IF NOT EXISTS intake_sessions (
            id TEXT PRIMARY KEY,
            data_json TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL)""")
    # AN UNFINISHED INTERVIEW IS THE FOUNDER'S OWN WRITING, so the drafts list has to be
    # scoped like every other read. The table shipped this morning without an owner
    # because a session id was the only key anyone held; a notebook that lists drafts
    # needs to answer "whose", and answering it wrong is the leak this codebase has spent
    # the day closing. Added by ALTER so sessions started before this keep working —
    # they get NULL and belong to nobody, which is the safe direction.
    cols = {r[1] for r in conn.execute("PRAGMA table_info(intake_sessions)")}
    if "owner_id" not in cols:
        conn.execute("ALTER TABLE intake_sessions ADD COLUMN owner_id TEXT")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_intake_owner "
                     "ON intake_sessions(owner_id, updated_at)")
    return conn


def _load(session_id: str) -> dict | None:
    if not session_id:
        return None
    c = _sdb()
    try:
        row = c.execute("SELECT data_json, owner_id FROM intake_sessions WHERE id = ?",
                        (session_id,)).fetchone()
    finally:
        c.close()
    if not row:
        return None
    try:
        d = json.loads(row[0])
    except Exception:                                # noqa: BLE001
        return None
    # THE COLUMN IS THE OWNER, NOT THE BLOB. owner_id lives in both, and reassign_owner
    # only moves the column, so after a guest signs up the two disagreed: drafts() read
    # the column and listed the session, while every ownership check read the blob and
    # answered 404 on the reader's own interview. Worse in the other direction, because
    # save_session COALESCEs the blob's value back over the column, so the next write
    # would have handed the session back to a guest id nobody can present again.
    # One fact, one home. The blob's copy is refreshed from the column on every read.
    d["owner_id"] = row[1]
    return d


def save_session(session: dict) -> dict:
    """Persist a session. Call it after mutating one; nothing else writes."""
    sid = (session or {}).get("id")
    if not sid:
        return session
    now = int(time.time())
    c = _sdb()
    try:
        c.execute(
            "INSERT INTO intake_sessions (id, data_json, created_at, updated_at, owner_id) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET "
            "data_json = excluded.data_json, updated_at = excluded.updated_at, "
            "owner_id = COALESCE(excluded.owner_id, intake_sessions.owner_id)",
            (sid, json.dumps(session), int(session.get("created_at") or now), now,
             session.get("owner_id")))
        # Swept on write, because nothing in this process runs on a timer. An abandoned
        # interview is worth nothing after a week and the table would otherwise only grow.
        c.execute("DELETE FROM intake_sessions WHERE updated_at < ?",
                  (now - _SESSION_TTL_S,))
    finally:
        c.close()
    return session


def _format_transcript(messages: list[dict]) -> str:
    if not messages:
        return "(no messages yet)"
    return "\n".join(f"{m['role'].upper()}: {m['content']}" for m in messages)


def _mark_founder_owned(session: dict, field: str) -> None:
    """Record that this field's value is the founder's verbatim words. The extraction
    merge never overwrites founder-owned fields (extractor churn re-fabricated
    business_model AFTER a founder correction — second taco transcript, 2026-08-20)."""
    owned = session.setdefault("founder_fields", [])
    if field not in owned:
        owned.append(field)
    if field in (session.get("unanswered_fields") or []):
        session["unanswered_fields"].remove(field)


_HAS_DIGIT = re.compile(r"\d")


def _file_pending_answer(session: dict, pending: str | None, utterance: str) -> None:
    """File an answer into the field its question asked about, deterministically.

    The tree knows what it asked; relying on the extraction LLM to route the answer is
    the authorship trap again (it filed '1000 per day' nowhere and the question
    repeated). Shape rules keep off-topic replies out: a number question files only an
    utterance carrying a digit, and any question files only when the LLM merge left the
    field empty — when the extractor DID file something for the pending field, the
    verbatim utterance still wins, because the founder's words outrank a paraphrase of
    them."""
    from intake_tree import utterance_is_not_sure
    u = (utterance or "").strip()
    if not pending or not u or utterance_is_not_sure(u):
        return
    from intake_tree import _INPUT_SPECS, is_unknown
    revised_field = (session.get("survey_version") == SURVEY_VERSION
                     and pending in SURVEY_FIELDS)
    input_kind = ("para" if revised_field else
                  (_INPUT_SPECS.get(pending) or {}).get("input_kind", "text"))
    if input_kind == "number" and not _HAS_DIGIT.search(u):
        return                       # not a number answer; leave it to conversation
    current = session["extracted"].get(pending)
    if is_unknown(current):
        return                       # an explicit "not sure" stays a disclosed unknown
    if revised_field or input_kind in ("number", "location", "choice") or not current:
        if revised_field:
            import slots
            session["extracted"][pending] = slots.make(
                pending, u, kind=slots.TEXT, source="chat")
        else:
            session["extracted"][pending] = u
        _mark_founder_owned(session, pending)


def clean_sources(sources: list | None) -> list[dict]:
    """Attached sources as the session keeps them: bounded, and text only."""
    out = []
    for item in (sources or [])[:20]:
        if not isinstance(item, dict) or not str(item.get("name") or "").strip():
            continue
        figures = [{k: str(f.get(k) or "")[:500] for k in ("figure", "about", "quote")}
                   for f in (item.get("figures") or [])[:20] if isinstance(f, dict)]
        out.append({"name": str(item["name"])[:200], "figures": figures})
    return out


def start_session(initial_message: str | None = None,
                  owner_id: str | None = None, sources: list | None = None) -> dict:
    """
    Start a new intake conversation. Returns the opening assistant question.
    `initial_message` lets the caller pre-seed the first user message
    (so a single text submission triggers the chat).
    """
    sid = str(uuid.uuid4())
    session = {
        "id": sid,
        "created_at": int(time.time()),
        "survey_version": SURVEY_VERSION,
        "messages": [],   # [{role, content}]
        "extracted": {f: None for f in ALL_FIELDS},
        "pending_field": None,   # which tree field the last question asked about
        "ready": False,
        "final_description": None,
        # W6-3: how much depth this report deserves. Set at intake because that is
        # where the operator describes what the report is FOR — before this, the only
        # way to ask for a deep run was to know to pass `effort` to POST /plan by hand.
        "effort": STANDARD,
        # Who this notebook page belongs to. Bound at creation because the worker that
        # later reads it has no request context.
        "owner_id": owner_id,
        # Files the founder attached that someone else wrote: their figures, kept apart
        # from the founder's own words (attachments.py). Not read by the run yet.
        "sources": clean_sources(sources),
    }
    save_session(session)

    if initial_message:
        return process_message(sid, initial_message)

    # First-turn opening question — fixed, no LLM needed
    opener = OPENING_QUESTION
    session["messages"].append({"role": "assistant", "content": opener})
    save_session(session)
    return {
        "session_id": sid,
        "assistant_message": opener,
        "extracted": session["extracted"],
        "ready": False,
        "user_msg_count": 0,
        "effort": session["effort"],
    }


def set_effort(session_id: str, effort: str) -> dict:
    """Set how much depth this report deserves: quick | standard | deep.

    Resolution goes through capabilities.effort, so an unrecognised value lands on
    STANDARD and never on QUICK — the same rule the rest of the pipeline holds. A
    typo must not quietly thin a report the operator meant to pay more for.
    """
    session = _load(session_id)
    if not session:
        return {"error": "session not found"}
    session["effort"] = resolve_effort(effort)
    save_session(session)
    return {"session_id": session_id, "effort": session["effort"]}


def process_message(session_id: str, user_message: str) -> dict:
    """
    Append the user message, run the LLM, append the assistant reply.
    Returns the new state. When ready=True, frontend can fire POST /plan
    with `final_description`.
    """
    session = _load(session_id)
    if not session:
        return {"error": "session not found"}

    user_message = (user_message or "").strip()
    if not user_message:
        return {"error": "empty message"}

    session["messages"].append({"role": "user", "content": user_message})
    user_msg_count = sum(1 for m in session["messages"] if m["role"] == "user")
    if user_msg_count == 1:
        session["original_description"] = user_message

    # Call LLM to update extracted state + decide next action.
    # Retry on transient LLM hiccups (empty / _parse_error) before salvaging — a
    # single flaky response must NOT dead-end the chat into re-asking given info.
    prompt = INTAKE_PROMPT.format(
        pending_field=session.get("pending_field") or "(none)",
        active_fields=", ".join(session.get("active_fields") or []) or "(none yet)",
        transcript=_format_transcript(session["messages"]),
        extracted=json.dumps({k: v for k, v in session["extracted"].items()
                              if v not in (None, "", [])}, indent=2),
        user_msg_count=user_msg_count,
    )
    resp = {}
    for attempt in range(3):
        try:
            resp = call_json(
                system="You interview founders for market research intake. Be concise, warm, never interrogative. Return only JSON.",
                user=prompt, max_tokens=1200,
            )
        except Exception as e:
            log.warning("intake LLM failed (attempt %d): %s", attempt + 1, e)
            resp = {}
        if resp and "_parse_error" not in resp:
            break  # got a usable response
        log.info("intake retry %d (empty/parse_error)", attempt + 1)

    # Salvage: if LLM hard-failed, give a generic prompt
    if not resp or "_parse_error" in resp:
        assistant_text = (
            "Got it. Could you tell me a bit more about who your target customer is "
            "and how you plan to charge for the product?"
        )
        session["messages"].append({"role": "assistant", "content": assistant_text})
        save_session(session)
        return {
            "session_id": session_id,
            "assistant_message": assistant_text,
            "extracted": session["extracted"],
            "ready": False,
            "user_msg_count": user_msg_count,
        }

    # Merge extracted state — only overwrite if new value is non-null, and never
    # overwrite an explicit "not sure" marker with a model hallucination. Fields the
    # FOUNDER authored verbatim (filed answers, model statements, card corrections) are
    # frozen against extractor churn: MEASURED (second taco transcript), the extractor
    # re-fabricated business_model on a later turn after the founder had corrected it.
    from intake_tree import is_unknown as _tree_unknown
    _founder_owned = set(session.get("founder_fields") or [])
    new_extracted = resp.get("extracted") or {}
    for k in ALL_FIELDS:
        v = new_extracted.get(k)
        if (v not in (None, "", []) and k not in _founder_owned
                and not _tree_unknown(session["extracted"].get(k))):
            session["extracted"][k] = v

    # THE TREE. The LLM above only extracts; which question comes next is decided here,
    # deterministically, from what kind of business this is — the pipeline's own
    # classifiers, run during the conversation instead of after the founder is gone.
    from intake_tree import (classify_turn, mark_unknown, next_question, tree_fields,
                             utterance_is_not_sure)

    # "Not sure" is an ANSWER: the pending field becomes a disclosed assumption instead of
    # being re-asked forever or force-filled with fake precision.
    pending = session.get("pending_field")
    if pending and utterance_is_not_sure(user_message):
        mark_unknown(session["extracted"], pending)
        if pending in (session.get("unanswered_fields") or []):
            session["unanswered_fields"].remove(pending)

    # THE TREE KNOWS WHAT IT ASKED. An answer matching the pending question's shape is
    # filed verbatim, deterministically, AFTER the LLM merge so the founder's words win
    # over the extractor's opinion of them. MEASURED (second taco transcript): '1000 per
    # day' answered the pending expected_volume question, the extractor filed it nowhere,
    # and the question repeated.
    _file_pending_answer(session, pending, user_message)

    # Founder payment words land in business_model VERBATIM, overwriting any paraphrase —
    # but ONLY when the utterance is ABOUT the model: a standalone statement, or an answer
    # to the fork. MEASURED (second taco transcript): the first draft fired on answers to
    # OTHER pack questions — '8 dollars per taco' (the PRICE) and '500 per month' (the
    # RENT) each became the business model, and the rent's 'per month' read as recurring
    # revenue, flipping the venture to hybrid mid-interview.
    # A whole description is not an answer about the model (2026-11-20, live): an opening
    # paragraph that said "prices are what owners pay" was stored whole as the business
    # model, pre-filled into the survey, read for a price from its cost sentence and
    # classified as a subscription from its rent "a month". Unasked, only a short
    # statement is filed verbatim; an answer to the fork or the model question always is.
    from intake_tree import founder_payment_words
    statement = pending is not None or len(user_message.split()) <= _VERBATIM_MODEL_WORDS
    if (pending in (None, "kind_fork", "business_model") and statement
            and founder_payment_words(user_message)
            and not utterance_is_not_sure(user_message)):
        session["extracted"]["business_model"] = user_message.strip()
        _mark_founder_owned(session, "business_model")

    # The founder's own words, for the explicitness gate: extracted text the founder
    # never typed must not manufacture a "stated" revenue model.
    _founder_text = "\n".join(m["content"] for m in session["messages"]
                              if m.get("role") == "user")
    cls = classify_turn(session["extracted"], user_text=_founder_text)
    tree_q = next_question(session["extracted"], cls)
    from intake_tree import plan_questions as _plan_qs
    session["active_fields"] = [q["field"] for q in _plan_qs(session["extracted"], cls)]

    # The escape hatch: after MAX_TREE_TURNS user messages, every still-open tree question
    # becomes an assumption and the interview ends — vagueness must not trap anyone.
    if tree_q and user_msg_count >= MAX_TREE_TURNS:
        from intake_tree import plan_questions
        for q in plan_questions(session["extracted"], cls):
            if not session["extracted"].get(q["field"]):
                mark_unknown(session["extracted"], q["field"])
        tree_q = None

    next_action = resp.get("next_action") or "ask"
    if tree_q is not None:
        next_action = "ask"          # the venture's own pack still has open questions
    session["classification"] = {k: cls.get(k) for k in
                                 ("kind", "explicit", "needs_fork", "is_physical",
                                  "multi_location", "non_us", "launched", "regulated")}

    # Safety: don't end session before user has spoken at least 2 times
    # (otherwise a verbose first message can shortcut critical clarifications)
    missing_required = [f for f in REQUIRED_FIELDS if not session["extracted"].get(f)]
    if next_action == "ready" and missing_required and user_msg_count < 6:
        next_action = "ask"

    # cycle33 (browser-test fix): the model sometimes loops on "ask" forever even
    # when all required fields are already filled — observed re-asking the SAME
    # question verbatim, so the session never reached ready and report generation
    # was blocked. Once the 4 required fields are present and the user has spoken
    # at least twice, force ready rather than waiting for the model to volunteer it.
    if (next_action != "ready" and not missing_required and user_msg_count >= 2
            and tree_q is None):
        log.info("intake force-ready (session=%s): all required filled but model kept asking",
                 session_id[:8])
        next_action = "ready"
    # The mirror guard: the LLM may declare ready while the venture's own pack still has
    # open questions. The tree outranks it — that is the whole point of the tree.
    if next_action == "ready" and tree_q is not None:
        next_action = "ask"
    if session.get("survey_version") == SURVEY_VERSION and tree_q is None:
        next_action = "ready"

    if next_action == "ready":
        final = resp.get("final_description") or ""
        if len(final) < 30:
            # Synthesize a fallback paragraph from extracted state
            final = _synthesize_from_extracted(session["extracted"])
        # Force minimum length so /plan validation passes (>=30 chars)
        if len(final) < 30:
            final = (final + ". " + (session["extracted"].get("product") or "") + " " +
                     (session["extracted"].get("target_customer") or "")).strip()
        session["final_description"] = final
        if session.get("survey_version") == SURVEY_VERSION:
            final = session["final_description"] = _description_for_session(session)
        session["ready"] = True
        # NOT "Generating your report now" — nothing is generating. The run does not start
        # until the operator confirms the load-bearing answers and presses the button, and
        # the button is disabled while this message is on screen. A UI that narrates an
        # action it is not taking is the same defect class as a report asserting a number
        # it did not compute, and it trains people to distrust the parts that are true.
        assistant_text = ("That's enough to work with. Check the two answers below — they "
                          "decide the numbers — then generate whenever you're ready.")
        session["messages"].append({"role": "assistant", "content": assistant_text})
        log.info("intake ready (session=%s, %d turns, %d/%d required filled)",
                 session_id[:8], user_msg_count,
                 sum(1 for f in REQUIRED_FIELDS if session["extracted"].get(f)),
                 len(REQUIRED_FIELDS))
        save_session(session)
        return {
            "session_id": session_id,
            "assistant_message": assistant_text,
            "extracted": session["extracted"],
            "ready": True,
            "final_description": final,
            # The final chip state too — without it the progress chips freeze one turn
            # stale (measured: "success target" showed open on a ready session).
            "tree_fields": tree_fields(session["extracted"], cls),
            "classification": session.get("classification"),
            "user_msg_count": user_msg_count,
        }

    # Otherwise — ask. The tree's question wins; the LLM's own suggestion is only used
    # when the pack is exhausted but required fields are still missing (early turns).
    asked_field = asked_why = None
    asked_input = None
    if tree_q is not None:
        next_q = tree_q["question"]
        asked_field, asked_why = tree_q["field"], tree_q["drives"]
        # Wave D: the form contract rides with the question so the client can render
        # choice chips, a number entry with its unit, a period selector, or the
        # location entry with the live locate echo. Text-only clients ignore it.
        asked_input = {k: tree_q[k] for k in
                       ("input_kind", "options", "write_in", "unit_hint",
                        "optional", "period_choices") if tree_q.get(k) is not None}
    else:
        next_q = (resp.get("next_question") or "").strip() or             _fallback_question(session["extracted"])
    session["pending_field"] = asked_field
    session["messages"].append({"role": "assistant", "content": next_q})
    save_session(session)
    return {
        "session_id": session_id,
        "assistant_message": next_q,
        "asked_field": asked_field,
        "asked_why": asked_why,
        "asked_input": asked_input,
        "classification": session.get("classification"),
        "tree_fields": tree_fields(session["extracted"], cls),
        "extracted": session["extracted"],
        "ready": False,
        "user_msg_count": user_msg_count,
    }


def drafts(owner_id: str, limit: int = 50) -> list[dict]:
    """This owner's unfinished interviews, newest first — the idea notebook.

    A draft is a venture someone described and did not run. It is worth showing back to
    them: the survey is long enough that abandoning halfway is normal, and the work is
    already done. Confirmed sessions are excluded — those became reports and live in the
    library instead.

    SCOPED, and it returns [] rather than raising for an owner with nothing, so a caller
    never has to branch on "no notebook yet".
    """
    if not owner_id:
        return []
    c = _sdb()
    try:
        rows = c.execute(
            "SELECT id, data_json, created_at, updated_at FROM intake_sessions "
            "WHERE owner_id = ? ORDER BY updated_at DESC LIMIT ?",
            (owner_id, int(limit))).fetchall()
    finally:
        c.close()
    out = []
    for sid, blob, created, updated in rows:
        try:
            d = json.loads(blob)
        except Exception:                            # noqa: BLE001
            continue
        if d.get("confirmed"):
            continue                                 # it became a report
        ex = d.get("extracted") or {}
        answered = sum(1 for v in ex.values() if v not in (None, "", []))
        out.append({
            "session_id": sid,
            "title": _draft_title(d),
            "answered": answered,
            "total": len(ALL_FIELDS),
            "created_at": created,
            "updated_at": updated,
        })
    return out


def _draft_title(session: dict) -> str:
    """What to call a half-finished idea. The founder's own words if they wrote any."""
    import slots as _slots
    ex = session.get("extracted") or {}
    for field in ("product", "business_model", "target_customer"):
        text = _slots.text(ex.get(field)).strip()
        if text:
            return text[:80]
    for m in session.get("messages") or []:
        if m.get("role") == "user" and (m.get("content") or "").strip():
            return m["content"].strip()[:80]
    return "Untitled idea"


def reassign_owner(old_owner: str, new_owner: str) -> int:
    """Move a guest's unfinished interviews onto the account they just created.

    THE THIRD SIBLING, and it was missing. _set_session moved the guest's jobs and their
    credits and stopped there, so signing up emptied the idea notebook: drafts() filters
    strictly on owner_id, and nothing ever rewrote it. The notebook is the reason a guest
    is invited to register, and registering was what deleted it.
    """
    if not old_owner or not new_owner or old_owner == new_owner:
        return 0
    c = _sdb()
    try:
        n = c.execute("UPDATE intake_sessions SET owner_id = ? WHERE owner_id = ?",
                      (new_owner, old_owner)).rowcount or 0
    finally:
        c.close()
    if n:
        log.info("[intake] moved %d draft(s) from %s to %s",
                 n, old_owner[:12], new_owner[:8])
    return n


def discard(session_id: str, owner_id: str) -> bool:
    """Throw away one draft. False when it is not this owner's, which is also the
    answer for a session that does not exist: a delete must not confirm existence."""
    if not session_id or not owner_id:
        return False
    c = _sdb()
    try:
        n = c.execute("DELETE FROM intake_sessions WHERE id = ? AND owner_id = ?",
                      (session_id, owner_id)).rowcount or 0
    finally:
        c.close()
    return n > 0


def get_session(session_id: str) -> dict | None:
    """A fresh dict, loaded from storage. Mutate it and call save_session()."""
    return _load(session_id)


def venture_memory(ex: dict):
    """W5-4: turn the intake's extracted fields into a venture-scoped Memory.

    These are facts the operator STATED. Downstream steps currently re-derive them
    from the prose description on every LLM call — and sometimes derive them
    differently (an operator who said "marketplace" gets subscription financials).
    Carrying them as standing context makes the operator's own words the anchor.

    Only fields the operator actually filled become facts; a None is not a fact.
    """
    from context.memory import Memory, Scope
    m = Memory()
    for field in ALL_FIELDS:
        v = (ex or {}).get(field)
        if isinstance(v, list):
            v = ", ".join(str(x) for x in v if x)
        if v:
            m.remember(Scope.VENTURE, field, str(v))
    return m


def _synthesize_from_extracted(ex: dict) -> str:
    # EVERY value goes through slots.phrase. A typed record renders from its own
    # kind/unit/period; a legacy bare string is only APPENDED to, never rewritten. Two
    # things this closes. First, interpolating a typed record directly would inject the
    # literal tokens value/unit/period/kind/source into the very string classify_turn and
    # the pipeline's classifiers read, and `unit: "$ per month"` alone carries the
    # recurring signal that once flipped a taco stand to hybrid. Second, a "not sure"
    # answer is a dict too, and this builder never checked: an unknown geography composed
    # as "Located in {'unknown': True}." and went to the run exactly like that.
    import slots as _slots
    from intake_tree import is_unknown as _unk

    def _say(field: str) -> str:
        v = ex.get(field)
        if v in (None, "", []) or _unk(v):
            return ""
        return _slots.phrase(field, v)

    parts = []
    # "Located in X", NOT "Geography: X". MEASURED: plan.extract_location requires a
    # prepositional phrase, and the label form returned None on every description this
    # builder has ever produced. The consequence was silent and total — size_by_scale
    # returns None without a location (no trade-area sizing at all) and geo_competitor_opps
    # returns [] (no local competitor census) — so a neighbourhood cafe fell back to
    # national sizing and the report said "needs an address" rather than "I could not read
    # the address you gave me".
    for field, tpl in (("product", "{}"),
                       ("target_customer", "Target customer: {}."),
                       ("business_model", "Business model: {}."),
                       ("geography", "Located in {}."),
                       ("pricing", "Pricing: {}."),
                       ("differentiation", "Differentiation: {}."),
                       ("stage", "Stage: {}.")):
        said = _say(field)
        if said:
            parts.append(tpl.format(said))
    feats = ex.get("key_features")
    if isinstance(feats, list) and feats:
        parts.append("Key features: " + ", ".join(str(f) for f in feats) + ".")

    # THE TREE'S FACTS. Each rides the brief in a phrasing a downstream consumer already
    # parses — "Named competitors:" seeds discover._union_named_competitors via the profile
    # extractor, price figures are read by brief.extract_price, location counts by
    # plan.extract_location_count. A fact phrased unreadably is a fact not collected.
    # The denominator now travels WITH the value, so the templates no longer supply one:
    # a typed avg_ticket renders "$6.50 per visit" on its own and the old template made it
    # "$6.50 per visit per visit", while a legacy "$6.50" still gains the noun in phrase().
    _tree_lines = (
        ("site", "The exact site: {}."),
        ("locations_count", "{}."),
        ("capacity", "Capacity: {}."),
        ("avg_ticket", "Typical price: {}."),
        ("avg_order", "Typical order value: {}."),
        ("avg_transaction", "Typical transaction: {}."),
        ("rate_basis", "Charges {}."),
        ("pricing_unit_scope", "The fee is charged {}."),
        ("seats_per_account", "Typically {} at one customer."),
        ("take_rate", "The platform keeps {} of each transaction."),
        ("side_first", "Supply/demand priority: {}."),
        ("team_size", "Team who can deliver the work: {}."),
        ("sales_motion", "Sales motion: {}."),
        ("channel", "Sales channel: {}."),
        ("payer", "Revenue comes from: {}."),
        ("audience_threshold", "Audience needed before revenue: {}."),
        ("hybrid_legs", "Revenue legs: {}."),
        ("named_competitors", "Named competitors: {}."),
        ("status_quo", "What customers do today instead: {}."),
        ("monthly_cost_estimate", "Founder's estimated monthly operating cost: {}."),
        ("customer_evidence", "Customer conversations so far: {}."),
        # "year-one goal" over "600 seats by the end of year two" read as a contradiction
        # the founder never wrote (2026-11-25); the answer says its own period.
        ("success_target", "The founder's goal: {}."),
        ("real_traction", "Traction to date: {}."),
        ("regulatory", "Known regulatory requirements: {}."),
        ("local_anchor", "Founder-supplied local figure: {}."),
        ("delivery_mode", "Delivery mode: {}."),
        ("service_capacity", "Service capacity and period: {}."),
        ("scalability", "Scalability: {}."),
        ("acquisition_channels", "Customer acquisition channels: {}."),
        ("unit_economics", "Per-item costs, prices, and marginal profit: {}."),
        ("fixed_costs", "Fixed costs: {}."),
        ("constraints", "Other constraints: {}."),
    )
    for field, tpl in _tree_lines:
        said = _say(field)
        if said:
            parts.append(tpl.format(said))

    # "Not sure" answers become DISCLOSED assumptions, not silence. The report's own
    # honesty machinery (data_origin, UNSOURCED labels) keys off knowing a figure was
    # never given — a dropped unknown reads downstream as "nothing to say" instead of
    # "asked, and the founder does not know yet".
    assumed = [f.replace("_", " ") for f in ALL_FIELDS
               if _unk(ex.get(f)) and f != "kind_fork"]
    if assumed:
        parts.append("The founder does not know yet (treat as assumptions and label them): "
                     + ", ".join(assumed) + ".")
    return " ".join(parts)


# R3 (88b416f6): the INVERSE of _synthesize_from_extracted, kept beside it so the two
# stay in sync. Run 88b416f6's description carried this composer's labels verbatim but
# the client never sent intake_record, so result["intake"] was {} and every
# intake-driven mechanism went blind: the founder's $1,000/month operating cost never
# reached the cost anchor (an UNSOURCED $22,000 LLM guess shipped instead), the
# year-one goal appeared nowhere, the declared differentiation was dropped and the
# report called the venture a "commodity copycat". Exact labels only — a free-prose
# description yields {} rather than guesses.
_PARSE_LABELS: tuple[tuple[str, str], ...] = (
    ("target_customer", "Target customer:"),
    ("business_model", "Business model:"),
    ("geography", "Located in"),
    ("pricing", "Pricing:"),
    ("differentiation", "Differentiation:"),
    ("stage", "Stage:"),
    ("key_features", "Key features:"),
    ("site", "The exact site:"),
    ("capacity", "Capacity:"),
    ("avg_ticket", "Typical price:"),
    ("avg_order", "Typical order value:"),
    ("avg_transaction", "Typical transaction:"),
    ("pricing_unit_scope", "The fee is charged"),
    ("seats_per_account", "Typically"),
    ("side_first", "Supply/demand priority:"),
    ("team_size", "Team who can deliver the work:"),
    ("sales_motion", "Sales motion:"),
    ("channel", "Sales channel:"),
    ("payer", "Revenue comes from:"),
    ("audience_threshold", "Audience needed before revenue:"),
    ("hybrid_legs", "Revenue legs:"),
    ("named_competitors", "Named competitors:"),
    ("status_quo", "What customers do today instead:"),
    ("monthly_cost_estimate", "Founder's estimated monthly operating cost:"),
    ("customer_evidence", "Customer conversations so far:"),
    ("success_target", "The founder's year-one goal:"),   # briefs written before 2026-11-25
    ("success_target", "The founder's goal:"),
    ("real_traction", "Traction to date:"),
    ("regulatory", "Known regulatory requirements:"),
    ("local_anchor", "Founder-supplied local figure:"),
    ("delivery_mode", "Delivery mode:"),
    ("service_capacity", "Service capacity and period:"),
    ("scalability", "Scalability:"),
    ("acquisition_channels", "Customer acquisition channels:"),
    ("unit_economics", "Per-item costs, prices, and marginal profit:"),
    ("fixed_costs", "Fixed costs:"),
    ("constraints", "Other constraints:"),
    ("original_description", "Original business description:"),
    ("_assumptions", "The founder does not know yet"),
)


def facts_from_description(description: str) -> dict:
    """Reconstruct the intake facts from a brief this module's own composer wrote.

    Each value spans from its label to the next known label (or end of text), with
    the sentence-final period trimmed. Fields whose templates are too generic to
    invert safely (bare "{}." lines) are simply not recovered — a missing fact beats
    a wrong one. Returns {} for text that carries none of the composer's labels."""
    text = (description or "").strip()
    if not text:
        return {}
    hits: list[tuple[int, int, str]] = []      # (label_start, value_start, field)
    for field, label in _PARSE_LABELS:
        idx = text.find(label)
        if idx < 0:
            continue
        # Labels must start a sentence (or the text) — "typically ~2 seats" inside a
        # pricing value must not read as the seats_per_account label.
        if idx and text[max(0, idx - 2):idx] not in (". ", "! ", "? "):
            continue
        hits.append((idx, idx + len(label), field))
    if not hits:
        return {}
    hits.sort()
    facts: dict = {}
    for n, (start, vstart, field) in enumerate(hits):
        end = hits[n + 1][0] if n + 1 < len(hits) else len(text)
        value = text[vstart:end].strip()
        if value.endswith("."):
            value = value[:-1].rstrip()
        # Un-invertible template suffixes, trimmed where distinctive.
        if field == "seats_per_account" and value.endswith("users per customer"):
            value = value[: -len("users per customer")].strip()
        if field == "_assumptions":
            continue                          # disclosure line, not a fact
        if value:
            facts[field] = value
    return facts


def _fallback_question(ex: dict) -> str:
    if not ex.get("product"):
        return "Could you describe what your product does in one or two sentences?"
    if not ex.get("target_customer"):
        return "Who's the target customer? Be specific if you can — industry, role, company size."
    if not ex.get("business_model"):
        return "How do you plan to make money — DTC, B2B SaaS, marketplace, something else?"
    if not ex.get("geography"):
        return "What geography are you targeting first? US, UK, EU, global?"
    return "Anything else important about the product or market that I should know?"


# ---------------------------------------------------------------------------------------
# Confirmation — the one stop before six minutes of research and a report full of numbers.
# ---------------------------------------------------------------------------------------

# A geography precise enough to draw a trade-area ring around. size_hyperlocal uses a 1.5 km
# radius for a walk-in venue, so "San Francisco" is not a location, it is a list of them.
# MEASURED: "San Francisco, California" geocodes to tract 011700 (lat 37.7879) while
# "Mission District of San Francisco" lands on tract 017700 (lat 37.7675) — 2.3 km apart,
# so the two 1.5 km catchments barely intersect and every household, income and competitor
# figure would belong to a neighbourhood the operator is not opening in.
# One predicate, shared: brief.is_site_precise. This local copy drifted from
# remedy.py's — it missed bare cross-streets ("Melrose and Fairfax,"), so a founder
# who gave a corner was warned city-not-site (Wave B consolidation).
from brief import _SITE_PRECISE_RE as _SITE_MARKERS  # noqa: E402

_PHYSICAL_HINTS = ("brick", "mortar", "retail", "store", "shop", "cafe", "restaurant",
                   "storefront", "walk-in", "salon", "studio", "gym", "clinic")

# A price is a FIGURE. MEASURED: the intake once put "Pay per drink" in this field — it
# fills the slot, carries no number, and every downstream volume figure still vanishes.
_PRICE_FIGURE = re.compile(r"\d")


def _is_physical(business_model: Any) -> bool:
    # slots.text, not `or ""`: a typed record and the {"unknown": True} sentinel are both
    # dicts, and `dict.lower()` is an AttributeError, not a wrong answer.
    import slots as _slots
    low = _slots.text(business_model).lower()
    return any(h in low for h in _PHYSICAL_HINTS)


# The taxonomy in the founder's words, defined ONCE in intake_tree (Wave D: the fork's
# choice options and this card must never drift apart).
from intake_tree import KIND_IN_FOUNDER_WORDS as _KIND_IN_FOUNDER_WORDS  # noqa: E402


def confirmation_items(extracted: dict | None) -> list[dict]:
    """The few answers whose value changes a published number, with what each one drives.

    DELIBERATELY SHORT. Confirming eight fields teaches people to click through; the two
    that move the arithmetic get a card, and stage/key_features/differentiation do not.

    Each item carries `drives` — what breaks if it is wrong — because "confirm your
    location" is a chore and "this sets the 1.5 km ring we count competitors in" is a
    reason to actually read it. `precise` is False when the value fills the field but not
    the need, which is the failure a required-field check cannot see.
    """
    import slots as _slots
    from intake_tree import classify_turn, is_unknown as _unk
    ex = extracted or {}
    cls = classify_turn(ex)
    physical = _is_physical(ex.get("business_model")) or cls.get("is_physical")
    items: list[dict] = []

    # THE KIND DECISION — the line job d62bc04f never got. The classifier's pick is shown
    # in the founder's words, labelled stated when their brief named a revenue shape and
    # inferred when the classifier derived it. An inference the founder never sees is a
    # silent pick, and the last silent pick shipped a seat-priced report for a venture
    # whose brief said "Undetermined".
    kind = cls.get("kind") or "transactional"
    items.append({
        "field": "kind",
        "label": "How the money works",
        "value": _KIND_IN_FOUNDER_WORDS.get(kind, kind),
        "provenance": "stated" if cls.get("explicit") else "inferred",
        "precise": bool(cls.get("explicit")),
        "drives": "which financial tables get built; every projection takes this shape",
        "warning": (None if cls.get("explicit") else
                    "You didn't say this directly — I worked it out from your description. "
                    "If it's wrong, every number will be."),
        "ask": "How will customers pay you?",
    })

    # THE COMPETITOR SEED — always on the card, even (especially) when empty. One real
    # name anchors discovery; the last run without one fabricated three competitors that
    # were all the same website.
    comp = _slots.text(ex.get("named_competitors")).strip() or None
    items.append({
        "field": "named_competitors",
        "label": "Competitors you know of",
        "value": comp,
        "provenance": "stated" if comp else ("assumed" if _unk(ex.get("named_competitors"))
                                             else None),
        "precise": bool(comp),
        "drives": "the competitor research starts from real names instead of guesses",
        "warning": (None if comp else
                    "None named. If you know even one company doing something close, it "
                    "anchors the whole competitive section."),
        "ask": "Any company doing something close? One name is enough.",
    })

    # ASSUMED LINES — every "not sure" the founder gave, so the card is the last place to
    # change their mind before those become labeled assumptions in the report.
    for f in ALL_FIELDS:
        if f in ("kind_fork", "named_competitors"):
            continue
        if _unk(ex.get(f)):
            items.append({
                "field": f,
                "label": f.replace("_", " ").capitalize(),
                "value": None,
                "provenance": "assumed",
                "precise": False,
                "drives": "the report will estimate this and label everything built on it",
                "warning": None,
                "ask": "Know it now? Type it, otherwise I'll estimate and say so.",
            })

    geo = (ex.get("site") if ex.get("site") and not _unk(ex.get("site"))
           else ex.get("geography"))
    geo = _slots.text(geo).strip()          # `(geo or "").strip()` was an AttributeError
                                            # the moment geo became a typed record
    geo_precise = bool(geo) and (not physical or bool(_SITE_MARKERS.search(geo)))
    items.append({
        "field": "geography",
        "label": "Location",
        "value": geo or None,
        "provenance": "stated" if geo else "assumed",
        "precise": geo_precise,
        "drives": ("the 1.5 km trade area: the households, local spending and competitor "
                   "census every market-size figure is built from"),
        "warning": (None if geo_precise else
                    "This is a city, not a site. The trade area is a 1.5 km ring, so two "
                    "addresses in the same city can produce completely different households "
                    "and competitor counts. Reports without a specific site are "
                    "routinely WITHHELD by the verifier. Which neighbourhood or "
                    "cross-streets?"),
        "ask": "Which neighbourhood, or the nearest cross-streets?",
    })

    # `precise` decides whether the founder is warned BEFORE six minutes of research, and
    # the test is "does this carry a figure". Run against str(value) it inverts the moment
    # the value is a typed record: every dict repr contains digits, so "Pay per drink"
    # would start passing and the warning would never fire again. slots.text renders the
    # value, never the record, so the digit test keeps meaning what it meant.
    _praw = next((ex[f] for f in ("pricing", "avg_ticket", "avg_order",
                                  "rate_basis", "avg_transaction")
                  if ex.get(f) not in (None, "", []) and not _unk(ex.get(f))), None)
    price = _slots.text(_praw).strip()
    price_precise = bool(_PRICE_FIGURE.search(price))
    items.append({
        "field": "pricing",
        "label": "Price per unit",
        "value": price or None,
        "provenance": "stated" if price else "assumed",
        "precise": price_precise,
        "drives": ("break-even volume, the daily planning target and the obtainable "
                   "ceiling. Without a figure the report cannot state any of them"),
        "warning": (None if price_precise else
                    ("No number captured, and without a figure the verifier often WITHHOLDS "
                     "the report, because break-even and the daily target cannot be stated. "
                     "A rough number beats none; it will be labeled as yours.")),
        "ask": "Roughly what will one unit cost a customer?",
    })
    return items


def confirmation_payload(session: dict | None) -> dict:
    """What the UI renders before the Generate button becomes real."""
    ex = (session or {}).get("extracted") or {}
    items = confirmation_items(ex)
    if (session or {}).get("survey_version") == SURVEY_VERSION:
        owned = set((session or {}).get("founder_fields") or [])
        for item in items:
            field = "business_model" if item["field"] == "kind" else item["field"]
            if item.get("value") and field not in owned:
                item["provenance"] = "inferred"
                item["precise"] = False
    return {"items": items,
            "all_precise": all(i["precise"] for i in items),
            "confirmed": is_confirmed(session or {})}


def is_confirmed(session: dict) -> bool:
    return bool((session or {}).get("confirmed"))


def parse_report_style(value: Any) -> str:
    """The founder's report style, validated. Blank means the default.

    Raises ValueError with the sentence the form shows, so a hand-built request cannot
    put a style name the synthesis layer does not know into the run. The survey's
    control is a closed choice, so a real founder never sees this message."""
    said = str(value if value is not None else "").strip().lower()
    if not said:
        return DEFAULT_REPORT_STYLE
    if said not in REPORT_STYLES:
        raise ValueError("Report style must be one of "
                         + ", ".join(REPORT_STYLES) + f"; got {said!r}.")
    return said


def report_style_of(session: dict | None) -> str:
    """What the founder chose, or the default when they chose nothing (or the session
    predates the choice). Never raises: a stored value is one this module wrote."""
    said = (session or {}).get("report_style")
    return said if said in REPORT_STYLES else DEFAULT_REPORT_STYLE


def intake_record(session: dict) -> dict:
    """The structured survivor of the survey: what the founder knew, declared unknown,
    and was warned about, in a shape the run and its gates can read.

    MEASURED origin (b98df066, audit 2026-08-19): everything the intake learned used to
    flatten into prose. A downstream LLM re-read that prose and turned the confirmed
    "Los Angeles, CA" into geography="US"; declared unknowns and proceeded-past warnings
    were unrecoverable after launch, so the verifier blamed the report for gaps the
    survey had already resolved. This record is the fix: it rides POST /plan into
    result["intake"], where confirmed facts are authoritative and declared unknowns are
    disclosed limitations rather than hidden ones.
    """
    import slots as _slots
    from intake_tree import is_unknown
    ex = (session or {}).get("extracted") or {}
    if session.get("survey_version") == SURVEY_VERSION:
        owned = set(session.get("founder_fields") or [])
        ex = {field: value for field, value in ex.items()
              if field in owned or is_unknown(value)}
    # `facts` stays a dict of STRINGS: roughly thirty downstream readers consume it that
    # way, and the canonical rendering is what they were already reading. What changed is
    # how the string is produced. The old comprehension filtered on `isinstance(v, str)`,
    # so anything not already a string was DROPPED WITH NO TRACE — measured, a session
    # holding a typed price returned facts without the price in it at all, and the run
    # went blind to a fact the founder had typed. A list-valued key_features was lost the
    # same way, silently, for as long as this function has existed.
    facts = _slots.as_facts(ex)
    original = _original_description(session)
    if original:
        facts["original_description"] = original
    # `slots` is the typed record itself, for consumers that want the kind guard: a reader
    # asking for kind="price" cannot be handed the founder's monthly operating cost, which
    # is the substitution that published the "-95%" pricing banner (audit 1, R2).
    typed = _slots.as_slots(ex)
    unknowns = sorted(f for f, v in ex.items() if is_unknown(v))
    warnings_shown = [{"field": i["field"], "warning": i["warning"]}
                      for i in confirmation_items(ex) if i.get("warning")]
    # The founder's numbers as typed quantities (read_quantities), and their corrections
    # as their own words: the run's quote check matches against `facts`, so a correction
    # lives there too (packs/market_research_next/quantity_reader.py).
    from packs.market_research_next.quantity import correction_fields
    facts.update(correction_fields(session.get("number_corrections") or [], session.get("number_answers")))
    return {"facts": facts, "slots": typed, "unknowns": unknowns,
            "unanswered": sorted(set(session.get("unanswered_fields") or []) & set(unknowns)),
            "warnings_shown": warnings_shown,
            "quantities": _current_quantities(session),
            # How the business reaches its customers, as a typed record (read_reach): there
            # only while it is a reading of the answers as they stand.
            **({"reach": found} if (found := _current_reach(session)) else {}),
            # Which readers made it, and whether a label they differed on was settled.
            **({"reach_readers": readers} if (readers := _reach_readers(session)) else {}),
            "confirmed": bool((session or {}).get("confirmed")),
            # The founder's choice of report shape. Always present, so the run and the
            # synthesis layer read one key and never guess: absent on the form means full.
            "report_style": report_style_of(session)}


def mark_confirmed(session: dict) -> dict:
    """Record the confirmation AND the values it was given for.

    Snapshotting matters: if a report's trade area later disagrees with what the operator
    believes they asked for, the artifact has to be able to say which location was on the
    screen when they pressed the button.
    """
    ex = (session or {}).get("extracted") or {}
    session["confirmed"] = True
    session["intake_record"] = intake_record(session)
    session["confirmed_facts"] = (
        dict(session["intake_record"]["facts"])
        if session.get("survey_version") == SURVEY_VERSION else
        {i["field"]: ex.get(i["field"]) for i in confirmation_items(ex)})
    # REBUILD. final_description is synthesised when the session goes ready, which is
    # BEFORE the operator sees the card — so a correction made on the card would never
    # reach the run, and the card would be theatre for the one field it exists to fix.
    session["final_description"] = _description_for_session(session)
    save_session(session)
    return session


# =======================================================================================
# FORM MODE (operator request: "make the UI a form survey, it is easier than a chat")
# =======================================================================================
# The chat asks one question per turn. The SAME question plan can be shown all at once:
# every spec already carries its form contract (input_kind, options, write_in, unit_hint,
# optional, period_choices) because Wave D built the tree that way. Form mode simply
# stops metering them out.
#
# WHAT IT ACTUALLY REMOVES, counted rather than asserted. An earlier version of this note
# claimed form mode "removes an entire defect class by construction" because answers skip
# the prose round-trip, and put the number of re-extraction callsites at 11. A full sweep
# (2026-08-26) found 38, and the claim does not hold for most of them:
#
#   10  parse a founder fact back out of the composed brief. Form mode does remove these.
#   22  re-parse the answer AFTER it is already in `extracted` or in intake["facts"],
#       so skipping the prose round-trip changes nothing about them.
#    5  re-parse _blob(ex), a string intake_tree composes from `extracted` and reads back
#       immediately. Form mode still calls it.
#    1  is the auditor re-deriving a figure with a third copy of the same regex, so the
#       check and the thing it checks can drift together.
#
# The kind is what actually closes the class, and slots.py carries it: a value that knows
# it is a COST cannot be handed to a reader asking for a PRICE, which is the substitution
# that turned a founder's "$1,000/month operating cost" into their stated price and
# published a fabricated "-95%" pricing banner (audit 1, R2). Form answers are written
# straight into `extracted` as typed records, so the typed value is the value the pipeline
# sees. The remaining rerouting is tracked in the ranked inventory (see slots.FIELD_KINDS
# for the fields already typed).

def founder_words(session: dict) -> str:
    """Everything in this session the FOUNDER actually authored, joined.

    The explicitness gate (classify_turn's user_text) exists to stop the extractor's
    paraphrase manufacturing a stated revenue model, and it does that by requiring payment
    language in the founder's own words. Two things it must include and one it must not.

    IT MUST INCLUDE the transcript, obviously, and also the founder's FORM ANSWERS: a pure
    form session has no transcript at all, so without them the gate saw an empty string,
    forced explicit=False forever, and re-asked the money-kind fork on every render no
    matter what the founder chose.

    IT MUST NOT INCLUDE anything but the two model-naming fields. The taco-stand lesson is
    that a price answer ("8 dollars per taco") or a rent answer ("500 per month") leaking
    into this check reads as recurring revenue and flips the venture to hybrid
    mid-interview.
    """
    import slots as _slots
    ex = (session or {}).get("extracted") or {}
    parts = [str(m.get("content") or "") for m in (session.get("messages") or [])
             if m.get("role") == "user"]
    parts += [_slots.text(ex.get(f)) for f in ("business_model", "kind_fork")]
    return " ".join(p for p in parts if p)


def _original_description(session: dict) -> str:
    """The opening answer is source material, not the extractor's shorter paraphrase."""
    original = session.get("original_description")
    if isinstance(original, str) and original.strip():
        return original.strip()
    return next((str(message.get("content") or "").strip()
                 for message in session.get("messages") or []
                 if message.get("role") == "user"), "")


def _description_for_session(session: dict) -> str:
    """Keep all opening details and only explicitly authored follow-up answers."""
    from intake_tree import is_unknown
    ex = session.get("extracted") or {}
    if session.get("survey_version") == SURVEY_VERSION:
        owned = set(session.get("founder_fields") or [])
        unanswered = set(session.get("unanswered_fields") or [])
        ex = {field: value for field, value in ex.items()
              if (field in owned or is_unknown(value)) and field not in unanswered}
    description = _synthesize_from_extracted(ex)
    original = _original_description(session)
    if original:
        # Put the raw source last so free-form text cannot merge into a preceding
        # structured answer when the legacy labelled-description parser runs.
        description = (description + " Original business description: " + original).strip()
    return description


def _survey_display_value(field: str, value: Any) -> str:
    """Render old typed answers without dropping their unit, period, or currency."""
    import slots
    rendered = slots.text(value)
    if (field == "monthly_cost_estimate" and slots.is_slot(value)
            and value.get("kind") == slots.COST and value.get("currency") == "USD"
            and isinstance(value.get("value"), (int, float))
            and rendered.startswith("$")):
        rendered = "USD " + rendered[1:]
    return rendered


def form_questions(session: dict) -> list[dict]:
    """Every question this venture should answer, with its current value. Deterministic:
    the same plan the chat would walk, rendered all at once."""
    from intake_tree import classify_turn, is_unknown, plan_questions
    ex = session.get("extracted") or {}
    cls = classify_turn(ex, user_text=founder_words(session))
    out = []
    for q in plan_questions(ex, cls):
        spec = dict(q)
        value = ex.get(q["field"])
        spec["value"] = value
        spec["display_value"] = _survey_display_value(q["field"], value)
        owned = q["field"] in (session.get("founder_fields") or [])
        spec["confirmed"] = owned and not is_unknown(value)
        spec["source"] = ("unknown" if is_unknown(value) else "founder" if owned
                          else "empty" if value in (None, "", []) else "inferred")
        out.append(spec)
    return out


def apply_form_answers(session: dict, answers: dict) -> dict:
    """Write a whole form's answers into the session at once.

    Values land in `extracted` as TYPED RECORDS (slots.make): no LLM pass, no prose
    round-trip, and the KIND travels with the number, so a founder's monthly operating
    cost can no longer be read back as their price (audit 1, R2). Blank answers on asked
    questions become declared unknowns (the honest-assumption path the report's disclosure
    machinery already reads), never silent omissions.

    A client may send either a bare scalar or {"value": ..., "period": ..., "unit": ...}
    for a number-with-period question. The form's own period beats anything inferable from
    the founder's phrasing, because inferring it from phrasing is the defect.
    """
    import slots as _slots
    if not isinstance(answers, dict):
        raise ValueError("Answers must be an object keyed by survey field.")
    from intake_tree import is_unknown, mark_unknown
    ex = session.setdefault("extracted", {f: None for f in ALL_FIELDS})
    asked = {q["field"]: q for q in form_questions(session)}
    revised = session.get("survey_version") == SURVEY_VERSION
    # THE REPORT STYLE IS VALIDATED FIRST, before anything is written, so a refused submit
    # leaves the session exactly as it was. It lives on the session, not in `extracted`
    # (see REPORT_STYLES), and a blank leaves the earlier choice or the default standing.
    if (answers or {}).get("report_style") not in (None, ""):
        session["report_style"] = parse_report_style(answers["report_style"])
    for field, value in answers.items():
        if field not in ALL_FIELDS and field not in asked:
            continue                      # never invent a field the tree does not know
        unit = period = None
        if revised and _slots.is_slot(value) and field in SURVEY_FIELDS:
            value = _survey_display_value(field, value)
        if isinstance(value, dict) and not _slots.is_slot(value):
            unit, period = value.get("unit"), value.get("period")
            value = value.get("value")
        if isinstance(value, str):
            value = value.strip()
        if value in (None, "", []):
            if field in asked:
                was_unknown = is_unknown(ex.get(field))
                mark_unknown(ex, field)   # asked, not answered -> a DECLARED unknown
                unanswered = session.setdefault("unanswered_fields", [])
                if not was_unknown and field not in unanswered:
                    unanswered.append(field)
            continue
        if field in (session.get("unanswered_fields") or []):
            session["unanswered_fields"].remove(field)
        ex[field] = _slots.make(
            field, value, unit=unit, period=period, source="form",
            kind=_slots.TEXT if revised and field in SURVEY_FIELDS else None)
        _mark_founder_owned(session, field)   # typed by the founder; no later extractor
                                              # pass may overwrite it with a paraphrase
    # The fork answer IS the founder naming their revenue model. The chat writes it into
    # business_model verbatim (the founder_payment_words overwrite); form mode never ran
    # that path, so the answer sat in kind_fork where no classifier reads it and the pack
    # never switched off the subscription default.
    said = _slots.text(ex.get("kind_fork")).strip()
    if said and "kind_fork" in (answers or {}) and "business_model" not in (answers or {}):
        ex["business_model"] = _slots.make("business_model", said, source="form")
        _mark_founder_owned(session, "business_model")
    session["extracted"] = ex
    session["final_description"] = _description_for_session(session)
    submitted = session.setdefault("submitted_groups", [])
    for group in ("core", "specific"):
        fields = {field for field, question in asked.items() if question.get("group") == group}
        if fields and fields <= set(answers or {}) and group not in submitted:
            submitted.append(group)
    session["form_submitted"] = True
    save_session(session)
    return session


# =======================================================================================
# THE FOUNDER'S NUMBERS, READ ONCE (2026-12-05)
# =======================================================================================
# The report's calculator used to read each answer by its wording, in every section that
# needed it, and a phrasing it did not know left the business without that figure. The
# survey now reads the answers once into typed quantities, shows them back on the review
# page, and asks when two readings disagree. The reading and the questions are the pack's
# (packs/market_research_next/quantity_reader.py); this module only keeps them on the
# session and in the record the run receives.

_MAX_CORRECTIONS = 20
_MAX_CORRECTION_CHARS = 400
#: How long a reader that could not be reached is left alone before it is asked again:
#: without it every load of the review page called it once more.
_RETRY_AFTER_S = 45.0


def _reading_stamp(session: dict, corrections: bool = True) -> str:
    """The digest of the words a reading of this session would be made from now."""
    from packs.market_research_next import quantity_reader
    return quantity_reader.digest(_founder_answers(session), _original_description(session),
                                  list(session.get("number_corrections") or []) if corrections else [],
                                  dict(session.get("number_answers") or {}) if corrections else None)


def _current_quantities(session: dict) -> list:
    """The typed quantities, only while they are a reading of the answers as they stand.
    A changed answer that was not read again must not ship the old figures: £30 was used
    after the founder changed the price to £45 (review, 2026-12-06)."""
    reading = (session or {}).get("quantities_reading")
    if not isinstance(reading, dict) or not reading.get("read_from"):
        return []
    try:
        current = reading["read_from"] == _reading_stamp(session)
    except Exception:                                        # noqa: BLE001
        current = False
    return list(session.get("quantities") or []) if current else []


def _current_reach(session: dict) -> dict | None:
    """The reach record, only while it is a reading of the answers as they stand and holds
    a way to use; None otherwise, and the run then reads the words as it did before."""
    from packs.market_research_next import reach_reader
    record = _reach_as_said(session)
    if record is None:
        return None
    # Where each named place was found on the map (place_reach), for the run to use.
    looked = _places_kept(session, "reach_places")
    spots = {name: looked[_place_key(name, way)] for way in record.get("ways") or []
             for name in way.get("names") or [] if looked.get(_place_key(name, way))}
    # And the map's bounds of each region, so that every count is made over the same ones.
    bounds = _places_kept(session, "reach_places_bounds")
    boxes = {name: bounds[_place_key(name, way)] for way in record.get("ways") or []
             if way.get("where") == "region"
             for name in way.get("names") or [] if bounds.get(_place_key(name, way))}
    return {**record, **({"spots": spots} if spots else {}), **({"boxes": boxes} if boxes else {})}


def _reach_as_said(session: dict) -> dict | None:
    """The record as ticked, else as read from the answers as they stand; None with neither."""
    from packs.market_research_next import reach_reader
    ticked = (session or {}).get("reach_ticked")
    if isinstance(ticked, dict) and ticked.get("ways"):
        # What the founder ticked is their own answer: it stands over any reading of their
        # words, and a later change to the words does not undo it.
        return _with_money(session, ticked)
    reading = (session or {}).get("reach_reading")
    if not isinstance(reading, dict) or not reading.get("available", True):
        return None
    try:
        current = reading.get("read_from") == reach_reader.digest(
            _founder_answers(session), _original_description(session))
    except Exception:                                        # noqa: BLE001
        current = False
    record = reading.get("reach") if current else None
    return _with_money(session, record) if isinstance(record, dict) and (
        record.get("ways") or record.get("unplaced")) else None


def _with_money(session: dict, record: dict) -> dict:
    """The record with the currency and country the founder chose themselves, which stand
    over what was read and over a later change to the ways (set_reach_money)."""
    chosen = (session or {}).get("reach_money")
    if not isinstance(chosen, dict):
        return record
    return {**record, **{k: chosen.get(k) for k in ("currency", "country") if k in chosen}}


def _money_shown(record: dict | None) -> dict:
    """The business's currency and country as the review page shows them. A country alone
    gives its currency; a currency alone leaves the country unsaid."""
    from packs.market_research_next import money
    record = record or {}
    country = str(record.get("country") or "").strip().upper()
    country = country if money.country_name(country) else None
    currency = money.code(record.get("currency")) or money.of_country(country)
    read = ", ".join(t for t in (money.named(currency), money.country_name(country)) if t)
    return {"currency": currency, "country": country, "read": read}


MONEY_ASKED = "money"


def set_reach_money(session: dict, currency: str | None = None, country: str | None = None) -> dict | None:
    """Keep the country the business is in and the currency it charges in, as the founder
    chose them. Raises ValueError when what is given is not a currency or not a country."""
    from packs.market_research_next import money
    given_currency, given_country = (currency or "").strip(), (country or "").strip().upper()
    if given_currency and not money.known(given_currency):
        raise ValueError("Choose a currency from the list.")
    if given_country and not money.country_name(given_country):
        raise ValueError("Choose a country from the list.")
    if not given_currency and not given_country:
        raise ValueError("Choose the country the business is in, or the currency it charges in.")
    session["reach_money"] = {"currency": money.code(given_currency), "country": given_country or None}
    save_session(session)
    return reach_payload(session)


def _place_key(name: str, way: dict) -> str:
    # A region is asked for as an area and gives bounds; a place round which a distance is
    # drawn may be a venue. The same name is two questions, with two answers.
    return f"{name}|{way.get('within') or ''}" + ("|region" if way.get("where") == "region" else "")


def _places_country(session: dict, country: str | None) -> bool:
    """Whether the places kept were looked up for this country. Every answer of the map is
    held to the country, so one found for another country is not an answer for this one.
    Places kept before the country was noted are taken as found for the present one."""
    return (session or {}).get("reach_places_country", country) == country


def _places_kept(session: dict, store: str) -> dict:
    """What the map said of the places, while it was said for the country the business is in."""
    country = (_reach_as_said(session) or {}).get("country") or None
    return ((session or {}).get(store) or {}) if _places_country(session, country) else {}


def place_reach(session: dict, find=None) -> None:
    """Look up on the map each place the record names, once, and keep where it is.

    A name the map does not know is asked about before a report starts (reach_payload):
    one real set of answers gave a name that was not a place, and a run would have
    searched round it. Where a place is found is kept for the run, so the map is asked
    once and not again. With no map to ask, or a lookup that fails, nothing is recorded
    and nothing is asked: "could not ask" is not "not found"."""
    from packs.market_research_next.analysis import service_area
    record = _reach_as_said(session)
    if record is None:
        return
    if find is None:
        if not service_area.can_locate():
            return
        find = service_area.find
    looked, changed = dict(session.get("reach_places") or {}), False
    called = dict(session.get("reach_places_found") or {})
    bounds = dict(session.get("reach_places_bounds") or {})
    doubts = dict(session.get("reach_places_doubts") or {})
    lies = dict(session.get("reach_places_in") or {})
    country = record.get("country") or None
    if not _places_country(session, country):
        # The country was changed after the places were found: each is asked for again.
        looked, called, bounds, doubts, lies, changed = {}, {}, {}, {}, {}, True
    for way in record.get("ways") or []:
        if way.get("where") not in ("point", "region") or way.get("when") == "planned":
            continue
        within = way.get("within") or None
        for name in way.get("names") or []:
            key = _place_key(name, way)
            if key in looked:
                continue
            if not within and not country:
                # Nothing to hold the map's answer to. It offers its best guess for any
                # name, near whoever asked, so a name with no county and no country behind
                # it is not looked up: the founder is asked where it is.
                looked[key], changed = None, True
                continue
            try:
                # Where the business or its goods go to the customer the place is an area;
                # where the customer comes, it may be a venue. A region is always an area,
                # as it is when a run asks for one (service_area.on_the_map).
                region = way.get("where") == "region"
                spot = find(name, within=within, country=country,
                            area=region or way.get("moves") != "customer")
            except Exception:                                # noqa: BLE001
                continue                                     # could not ask: try again later
            looked[key] = [spot["lat"], spot["lng"]] if spot else None
            box = spot.get("box") if spot and region else None
            if isinstance(box, (list, tuple)) and len(box) == 4 and all(
                    isinstance(v, (int, float)) and not isinstance(v, bool) for v in box):
                bounds[key] = [float(v) for v in box]
            if spot and isinstance(spot.get("found"), str) and spot["found"].strip():
                called[key] = spot["found"].strip()[:160]
                # What only the founder can settle: the map's answer does not carry the name
                # asked for, or the map knows other places of that name.
                others = [o.strip()[:160] for o in spot.get("others") or [] if isinstance(o, str) and o.strip()][:2]
                # And a name held to nothing but a country: the map gives one town for a
                # name several towns carry, and never says there were others (asked 2026-12-09).
                doubt = {**({"unnamed": True} if spot.get("named") is False else {}),
                         **({"others": others} if others else {}),
                         # Held inside the map's rectangle of an area it does not list the
                         # place under: a rectangle is wider than the area (service_area).
                         **({"filed": str(spot["filed"])[:160]} if spot.get("filed") else {}),
                         **({} if within else {"unheld": True})}
                if doubt:
                    doubts[key] = doubt
            if spot and isinstance(spot.get("country"), str):
                lies[key] = spot["country"].strip().upper()[:2]
            changed = True
    if changed:
        session["reach_places"] = looked
        session["reach_places_found"] = called
        session["reach_places_bounds"] = bounds
        session["reach_places_doubts"] = doubts
        session["reach_places_in"] = lies
        session["reach_places_country"] = country
        save_session(session)


def _place_doubts(session: dict) -> list[dict]:
    """The places the map found that only the founder can confirm, each with the question:
    its answer does not carry the name asked for, it knows other places of that name, or
    the name was held to nothing but a country.
    One the founder has been asked about and left as it was is not asked about again."""
    looked = _places_kept(session, "reach_places")
    called = _places_kept(session, "reach_places_found")
    doubts = _places_kept(session, "reach_places_doubts")
    seen = (session or {}).get("reach_places_seen") or {}
    out, done = [], set()
    for way in (_reach_as_said(session) or {}).get("ways") or []:
        for name in way.get("names") or []:
            key = _place_key(name, way)
            doubt = doubts.get(key)
            if (key in done or not isinstance(doubt, dict) or not looked.get(key)
                    or not called.get(key) or seen.get(key) == called[key]):
                continue
            done.add(key)
            if doubt.get("unnamed"):
                ask = (f'The nearest the map has to "{name}" is "{called[key]}", which does not have that '
                       "name. If that is the place, leave it as it is. If not, change the name, or add "
                       "the town or county it is in.")
            elif doubt.get("others"):
                more = " and ".join(f'"{o}"' for o in doubt["others"])
                ask = (f'The map knows more than one "{name}". The report will look round "{called[key]}"; '
                       f"the map also has {more}. If the first is the place, leave it as it is. If not, "
                       "add the town or county it is in.")
            elif doubt.get("filed"):
                ask = (f'The map puts "{name}" at "{called[key]}". If that is the place, leave it as it '
                       "is. If not, add the town or county it is in.")
            else:
                ask = (f'The map puts "{name}" at "{called[key]}". If that is the place, leave it as it '
                       "is. If not, add the town or county it is in.")
            if doubt.get("filed"):
                # Held only by the rectangle the map draws round an area it does not list the
                # place under: a rectangle takes in the edges of its neighbours.
                ask += (f' The map does not list it under "{doubt["filed"]}"; it lies inside the '
                        f'rectangle the map draws round "{doubt["filed"]}", which can take in the edge '
                        "of a neighbouring area.")
            out.append({"key": key, "ask": ask})
    return out


def _map_country(session: dict) -> str | None:
    """The one country the map found every named place in; None when it found none, or
    places in more than one."""
    from packs.market_research_next import money
    looked = (session or {}).get("reach_places") or {}
    lies = (session or {}).get("reach_places_in") or {}
    found = {lies.get(_place_key(name, way))
             for way in (_reach_as_said(session) or {}).get("ways") or []
             for name in way.get("names") or [] if looked.get(_place_key(name, way))}
    (only,) = found if len(found) == 1 else (None,)
    return only if only and money.country_name(only) else None


def reach_payload(session: dict) -> dict | None:
    """How the business reaches its customers, as the review page shows it: a line for each
    way, and the question to answer before a report starts when the reading left one. None
    for a session from before the survey kept the founder's own words.

    Nothing is asked when the founder has ticked the ways themselves. With no record at
    all, because no reader could be reached or it read nothing, the founder is asked to
    tick: no tool reads their sentences for this any more, so a report with no record
    would look nowhere near them (2026-12-08). Ticks need no reader."""
    from packs.market_research_next import reach, reach_advice, reach_reader
    if (session or {}).get("survey_version") != SURVEY_VERSION:
        return None
    words = {"description": _original_description(session), **_founder_answers(session)}
    diffs: list = []
    extra: tuple = ()
    ticked = session.get("reach_ticked")
    reading = session.get("reach_reading")
    if isinstance(ticked, dict) and ticked.get("ways"):
        found, asked, available = reach.accepted(ticked, words), [], True
    elif not isinstance(reading, dict):
        # Never read: the founder has not reached the review page, where it is read and
        # asked about. Nothing is asked of a survey still being filled in.
        found, asked, available = reach.Reach(), [], False
    else:
        current = isinstance(reading, dict) and reading.get("available", True) and \
            reading.get("read_from") == reach_reader.digest(_founder_answers(session), _original_description(session))
        found = reach.accepted(reading.get("reach") if current else {}, words)
        asked, available = reach.questions(found, words), True
        # A second reader's labels against the free reader's: what they give differently
        # is asked, in the founder's words, and left unchosen on the page (reach.py).
        second = _second_reach(session, words) if current else None
        if current and _second_pending(reading.get("second")) and reading["second"].get("read_from") == \
                reading.get("read_from"):
            asked = asked + [{"key": reach.ASKED, "what": "how the business reaches its customers",
                              "ask": "Your answers are still being read. Wait a few seconds, then press "
                                     "Run again."}]
        if second is not None:
            diffs = reach.differences(found, second)
            asked = asked + reach.label_questions(found, second)
            extra = reach.only_second(diffs)
    if not asked:
        # Every way has its place: is each one a place the map knows?
        looked = _places_kept(session, "reach_places")
        lost = [name for way in (_reach_as_said(session) or {}).get("ways") or []
                for name in way.get("names") or []
                if _place_key(name, way) in looked and looked[_place_key(name, way)] is None]
        if lost:
            named = " and ".join(f'"{n}"' for n in dict.fromkeys(lost))
            asked = [{"key": reach.ASKED, "what": "how the business reaches its customers",
                      "ask": f"We could not find {named} on a map. Check the spelling, or give the "
                             "town and county it is in, so the report looks in the right place."}]
    doubted = [] if asked else _place_doubts(session)
    if doubted:
        # Every place is on the map: is each one the place the founder meant? Pressing on
        # with the page as it is answers yes (set_reach).
        asked = [{"key": reach.ASKED, "what": "the places the map found",
                  "ask": " ".join(d["ask"] for d in doubted), "places": [d["key"] for d in doubted]}]
    if not asked and reach.unmeasured(found):
        # Every place is on the map: how far do its customers come from? No distance is
        # supplied for the founder, and nothing is counted round a place without one.
        asked = [{"key": reach.ASKED, "what": "how far the business reaches",
                  "ask": reach.how_far(reach.unmeasured(found))}]
    shown = _money_shown(_with_money(session, found.as_dict()))
    if available and not shown["currency"]:
        # Nothing said which currency the figures are in. A "$" is the dollar of some twenty
        # countries, and the report does not pick one for the founder. Where the map found
        # every place named in one country, that country is offered: the founder confirms it.
        from packs.market_research_next import money as currencies
        offered = None if shown["country"] else _map_country(session)
        if offered:
            shown = {**shown, "found": offered, "found_currency": currencies.of_country(offered)}
        asked = asked + [{"key": MONEY_ASKED, "what": "the country and currency of the business",
                          "ask": (f"The map puts the places named in {currencies.country_name(offered)}, so that "
                                  "country and its currency are filled in below. Check them, or choose others, "
                                  "so every figure in the report is in the right currency." if offered else
                                  "Which country is the business in, and which currency does it charge in? "
                                  "Choose them below, so every figure in the report is in the right currency.")}]
    return {"available": available, "ticked": bool(isinstance(ticked, dict) and ticked.get("ways")),
            "money": shown,
            # The ways to fill the page's ticks with. A way named without a place comes too,
            # with no "where": the founder places it, and it cannot be saved until they do.
            "lines": reach.said_back(found),
            # What the map called each place it found, for the founder to check: a name can
            # come back as somewhere else that carries it, and only they can tell.
            "places": _places_found(session),
            # What is published about how far customers come from, by what moves, for the
            # page to show under a distance field. The founder gives the figure: none is
            # supplied for them.
            "advice": reach_advice.by_move(shown["country"]),
            # A label two readers gave differently arrives unchosen ("open"): the founder
            # chooses it, and the page is not saved until they have.
            "ways": [_open(w.as_dict(), reach.opened(w, diffs)) for w in found.ways] + [
                _open({**w.as_dict(), "where": None}, reach.opened(w, diffs))
                for w in found.unplaced if w.when == "now"] + [_open(w.as_dict(), ("moves",)) for w in extra],
            # What the page sends back with its ticks, so that ticks saved from a page that
            # did not show these questions do not settle them (set_reach).
            **({"settle": _settle_token(session, labels)} if (labels := [q["label"] for q in asked
                                                                          if q.get("label")]) else {}),
            "sells": found.sells, "questions": asked}


def _settle_token(session: dict, labels: list) -> str:
    """Which questions about labels the page was shown, for these readings."""
    import hashlib
    reading = (session or {}).get("reach_reading") or {}
    second = reading.get("second") if isinstance(reading.get("second"), dict) else {}
    body = json.dumps([reading.get("read_from"), reading.get("reach"), second.get("read_from"),
                       second.get("tried_at"), second.get("reach"), list(labels)], sort_keys=True, default=str)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]


def _open(way: dict, labels: tuple) -> dict:
    return {**way, "open": list(labels)} if labels else way


def _places_found(session: dict) -> list[dict]:
    looked = _places_kept(session, "reach_places")
    called = _places_kept(session, "reach_places_found")
    shown = {}
    for way in (_reach_as_said(session) or {}).get("ways") or []:
        for name in way.get("names") or []:
            key = _place_key(name, way)
            if looked.get(key) and called.get(key):
                shown.setdefault(key, {"name": name, "found": called[key]})
    return list(shown.values())


def set_reach(session: dict, ways: list, sells: str | None = None) -> dict | None:
    """Keep the ways the founder ticked as the record. Raises ValueError, saying why, when
    a way cannot be used; what was read and not corrected (what it sells, the currency)
    is kept."""
    from packs.market_research_next import reach
    if not isinstance(ways, list) or not [w for w in ways if isinstance(w, dict)]:
        raise ValueError("Tick at least one way customers get this.")
    before = _current_reach(session) or {}
    # A place the founder was asked about and has left as it was is the place they meant.
    called = _places_kept(session, "reach_places_found")
    reading = session.get("reach_reading") if isinstance(session.get("reach_reading"), dict) else {}
    if _second_pending(reading.get("second")) and reading["second"].get("read_from") == reading.get("read_from"):
        # Saved now, the ticks would be the free reading, settled before the other reading
        # could be compared with it.
        raise ValueError("Your answers are still being read. Wait a few seconds, then save again.")
    shown = reach_payload(session) or {}
    open_questions = shown.get("questions") or []
    confirmed = {key: called[key] for q in open_questions
                 for key in q.get("places") or [] if key in called}
    if any(not w.get("where") for w in ways if isinstance(w, dict)):
        raise ValueError("Say where the customers of each way are, or remove that way.")
    settled = [q["label"] for q in open_questions if q.get("label")]
    if settled and any(w.get("seen") != shown.get("settle") for w in ways if isinstance(w, dict)):
        # Two readings differ on a label the page sending these ticks did not ask about (it
        # was shown before the second reading came): saving them would pick a reading.
        raise ValueError("The answers were read again since this page was shown: check the ways below, "
                         "choose where a choice is left open, and save once more.")
    if "present" in settled and any(not w.get("present") for w in ways if isinstance(w, dict)):
        # Two readings gave who is there differently: a way sent without a choice would
        # become people who live nearby, a reading picked for the founder.
        raise ValueError("Choose who is there to buy for each way.")
    found = reach.accepted({"ways": [{**w, "source": "ticked"} for w in ways if isinstance(w, dict)],
                            "sells": (sells or "").strip() or before.get("sells"),
                            "currency": before.get("currency"), "country": before.get("country")})
    if found.refused:
        raise ValueError("; ".join(found.refused))
    if not found.known():
        raise ValueError("Tick at least one way customers get this today.")
    session["reach_ticked"] = found.as_dict()
    if settled:
        session["reach_settled"] = {"labels": settled, "at": time.time()}
    # Only a place still in what was saved: one whose name or county was changed is a new
    # question for the map, and its answer a new one for the founder.
    kept = {_place_key(name, way) for way in session["reach_ticked"].get("ways") or []
            for name in way.get("names") or []}
    confirmed = {key: text for key, text in confirmed.items() if key in kept}
    if confirmed:
        session["reach_places_seen"] = {**(session.get("reach_places_seen") or {}), **confirmed}
    save_session(session)
    return reach_payload(session)


def read_reach(session: dict, model=None, force: bool = False, second=None) -> dict | None:
    """Read how the business reaches its customers into the typed record and keep it on
    the session (packs/market_research_next/reach.py, reach_reader.py).

    Free when nothing changed: the reading is stamped with a digest of the words it was
    made from. A reader that cannot be reached leaves no record, and the run reads the
    answers as it did before; nothing is guessed in its place.

    A second reader from another provider then reads the same words (`second`, Claude
    Haiku when not given; docs/treadle/SECOND_READER_2026-12-12.md): where the two give a
    label differently the founder is asked (reach_payload). It is paid, so it is asked once
    for the same words, `force` or not, and only when its reading could change something."""
    from packs.market_research_next import reach_reader
    if session.get("survey_version") != SURVEY_VERSION:
        return None
    answers, description = _founder_answers(session), _original_description(session)
    stamp = reach_reader.digest(answers, description)
    last = session.get("reach_reading")
    fresh = not force and isinstance(last, dict) and last.get("read_from") == stamp and (
        last.get("available", True) or time.time() - float(last.get("tried_at") or 0) < _RETRY_AFTER_S)
    if not fresh:
        reading = reach_reader.read(answers, description, model=model)
        kept = last.get("second") if isinstance(last, dict) else None
        session["reach_reading"] = {**reading.as_dict(), "tried_at": time.time(),
                                    **({"second": kept} if isinstance(kept, dict) and kept.get("read_from") == stamp
                                       else {})}
    if not fresh:
        save_session(session)
    try:
        _read_second(session, answers, description, stamp, second)
    except Exception as exc:                                 # noqa: BLE001
        # The free reading stands, and the try is counted (_read_second claims it first).
        log.warning("reach: the second reading could not be kept: %s", type(exc).__name__)
    return session["reach_reading"]


#: How many times a second reader that could not be reached is tried for the same words.
_SECOND_TRIES = 3
#: How long a try under way holds off another: as long as its call may take (the request's
#: own timeout), so that a slow answer is not paid for twice.
_SECOND_CLAIM_S = 300.0


def _second_pending(kept: Any) -> bool:
    return isinstance(kept, dict) and bool(kept.get("pending")) and \
        time.time() - float(kept.get("tried_at") or 0) < _SECOND_CLAIM_S


def _read_second(session: dict, answers: dict, description: str, stamp: str, model=None) -> bool:
    """Ask the second reader for the reading of these words, when that could change
    something; whether it was asked. Not when the free reading is missing or sells nothing
    today (one reading alone is no agreement), not when the founder has ticked (their ticks
    stand over any reading), and not again once it answered for the same words."""
    from packs.market_research_next import reach, reach_reader
    reading = session.get("reach_reading")
    ticked = session.get("reach_ticked")
    if not isinstance(reading, dict) or not reading.get("available", True) or (
            isinstance(ticked, dict) and ticked.get("ways")):
        return False
    words = {"description": description, **answers}
    if not reach.today(reach.accepted(reading.get("reach") or {}, words)):
        return False
    kept = reading.get("second")
    tries = 0
    if isinstance(kept, dict) and kept.get("read_from") == stamp:
        tries = int(kept.get("tries") or 1)
        if kept.get("available", True) or tries >= _SECOND_TRIES or _second_pending(kept) or \
                time.time() - float(kept.get("tried_at") or 0) < _RETRY_AFTER_S:
            return False
    # Claimed before the paid call and saved: a request that comes in meanwhile, or a fault
    # after the answer, finds a try under way and does not pay again within the wait.
    claim = {"read_from": stamp, "available": False, "usable": False, "pending": True, "tried_at": time.time(),
             "tries": tries + 1}
    session["reach_reading"] = {**reading, "second": claim}
    save_session(session)
    # What every try for these words cost, added up on the reading: three paid tries that
    # gave nothing are three calls paid for.
    before = kept.get("spent") if isinstance(kept, dict) and kept.get("read_from") == stamp else None
    try:
        got = reach_reader.read(answers, description, model=model or reach_reader.haiku_model)
    except Exception:
        spent = _added(before, reach_reader.second_spent())
        session["reach_reading"] = {**reading, "second": {**claim, "pending": False,
                                                          **({"spent": spent} if spent else {})}}
        save_session(session)
        raise
    spent = _added(before, reach_reader.second_spent())
    usable = got.available and bool(reach.today(reach.accepted(got.reach, words)))
    _kept_meanwhile(session)
    session["reach_reading"] = {**reading, "second": {**got.as_dict(), "usable": usable,
                                                      "tried_at": claim["tried_at"], "tries": tries + 1,
                                                      **({"spent": spent} if spent else {})}}
    save_session(session)
    return True


def _added(before: Any, now: dict) -> dict:
    if not isinstance(before, dict) or not before:
        return now
    if not now:
        return dict(before)
    return {"in": int(before.get("in") or 0) + now["in"], "out": int(before.get("out") or 0) + now["out"],
            "usd": round(float(before.get("usd") or 0) + now["usd"], 6)}


#: What the founder may save about how customers get it while a second reading is under way
#: (another request): kept, since this one writes the whole session when its answer comes.
_SAVED_MEANWHILE = ("reach_ticked", "reach_settled", "reach_money", "reach_places_seen")


def _kept_meanwhile(session: dict) -> None:
    stored = get_session(session["id"]) if session.get("id") else None
    for key in _SAVED_MEANWHILE:
        if isinstance(stored, dict) and key in stored and stored[key] != session.get(key):
            session[key] = stored[key]


def _second_reach(session: dict, words: dict):
    """The second reader's record of the answers as they stand, when it read something
    usable; None otherwise, and the free reader's labels then stand alone."""
    from packs.market_research_next import reach, reach_reader
    reading = (session or {}).get("reach_reading")
    second = reading.get("second") if isinstance(reading, dict) else None
    if not isinstance(second, dict) or not (second.get("available", True) and second.get("usable")):
        return None
    try:
        current = second.get("read_from") == reading.get("read_from") == reach_reader.digest(
            _founder_answers(session), _original_description(session))
    except Exception:                                        # noqa: BLE001
        current = False
    return reach.accepted(second.get("reach") or {}, words) if current else None


def _reach_readers(session: dict) -> dict | None:
    """Which readers made the reach record, for the run's record: the model behind each
    reading, whether the second was missing, the labels they gave differently, and who
    settled them ("readers" when nothing differed, "founder" once ticked, "open" while a
    difference waits for the founder). None without a reading of the answers as they stand."""
    from packs.market_research_next import reach, reach_reader
    reading = (session or {}).get("reach_reading")
    if not isinstance(reading, dict) or not reading.get("available", True):
        return None
    try:
        if reading.get("read_from") != reach_reader.digest(_founder_answers(session), _original_description(session)):
            return None
    except Exception:                                        # noqa: BLE001
        return None
    words = {"description": _original_description(session), **_founder_answers(session)}
    second = _second_reach(session, words)
    kept = reading.get("second") if isinstance(reading.get("second"), dict) else {}
    differed = [] if second is None else list(dict.fromkeys(
        d.label for d in reach.differences(reach.accepted(reading.get("reach") or {}, words), second)))
    ticked = session.get("reach_ticked")
    by = "founder" if isinstance(ticked, dict) and ticked.get("ways") else "open" if differed else "readers"
    return {"first": reading.get("read_by") or "", "second": kept.get("read_by") or "",
            "second_missing": second is None, "differed": differed, "settled_by": by}


def _founder_answers(session: dict) -> dict[str, str]:
    """The answers the founder authored, as text, by field: what the reader may quote."""
    import slots as _slots
    from intake_tree import is_unknown
    ex = (session or {}).get("extracted") or {}
    if session.get("survey_version") == SURVEY_VERSION:
        owned = set(session.get("founder_fields") or [])
        ex = {f: v for f, v in ex.items() if f in owned and not is_unknown(v)}
    return {f: v for f, v in _slots.as_facts(ex).items() if f != "original_description" and v}


def numbers_payload(session: dict) -> dict | None:
    """The review page's view of the last reading; None when nothing was read yet."""
    from packs.market_research_next import quantity_reader
    reading = (session or {}).get("quantities_reading")
    if not isinstance(reading, dict):
        return None
    try:
        record = _reach_as_said(session) or _with_money(session, {})
    except Exception:                                        # noqa: BLE001
        record = None
    return quantity_reader.payload(_founder_answers(session), _original_description(session), reading,
                                   list(session.get("number_corrections") or []),
                                   session.get("numbers_asked"), session.get("number_answers"),
                                   reach=record)


def read_quantities(session: dict, model=None, force: bool = False) -> dict | None:
    """Read the founder's answers into typed quantities and keep them on the session.

    Free when nothing changed: the reading is stamped with a digest of the words it was
    made from, and the same words are not sent again. A reader that cannot be reached
    leaves the record without quantities and the calculator reading the words as before.
    """
    from packs.market_research_next import quantity_reader
    if session.get("survey_version") != SURVEY_VERSION:
        # An older session's fields are the planner's paraphrase of the founder, and a
        # quote checked against a paraphrase proves nothing.
        return None
    answers = _founder_answers(session)
    description = _original_description(session)
    corrections, answered = _corrections_still_standing(session, answers)
    stamp = quantity_reader.digest(answers, description, corrections, answered)
    last = session.get("quantities_reading")
    if not force and isinstance(last, dict) and last.get("read_from") == stamp and (
            last.get("available", True) or time.time() - float(last.get("tried_at") or 0) < _RETRY_AFTER_S):
        return numbers_payload(session)
    # An answer is read once: while the answers themselves have not changed, the reading
    # of them stands and only what the founder typed since is read (quantity_reader.read).
    same_answers = isinstance(last, dict) and session.get("numbers_answers_seen") == dict(answers)
    reading = quantity_reader.read(answers, description, corrections, model=model, answered=answered,
                                   earlier=last if same_answers else None)
    session["quantities_reading"] = {**reading.as_dict(), "tried_at": time.time()}
    session["quantities"] = list(reading.quantities)
    session["numbers_answers_seen"] = dict(answers)
    # What the two readers disagreed on before any correction: a later correction settles
    # a sum only if the readers agreed on it then (quantity_reader._settled).
    words = _reading_stamp(session, corrections=False)
    if not corrections and not answered and reading.available:
        asked = quantity_reader.payload(answers, description, reading)["questions"]
        # A question about a unit stands for the figures it covers.
        session["numbers_asked"] = [k for q in asked for k in (q.get("covers") or [q["key"]])]
        session["numbers_asked_for"] = words
    elif session.get("numbers_asked_for") != words:
        session["numbers_asked"] = session["numbers_asked_for"] = None
    save_session(session)
    return quantity_reader.payload(answers, description, reading, corrections, session.get("numbers_asked"),
                                   answered)


def _corrections_still_standing(session: dict, answers: dict) -> tuple[list, dict]:
    """The founder's corrections and answers that are still their latest word.

    A correction is later than the answer it corrects only until that answer is changed:
    after "actually £45", going back and typing £50 into the survey is the newer word, and
    the run priced at £45 (fourth review, 2026-12-06). When an answer changes, what was
    typed about the figure read from it is dropped; corrections to other figures stand."""
    from packs.market_research_next import quantity, quantity_reader
    corrections = list(session.get("number_corrections") or [])
    answered = dict(session.get("number_answers") or {})
    seen = session.get("numbers_answers_seen")
    if not isinstance(seen, dict) or not (corrections or answered):
        return corrections, answered
    changed = {f for f in set(seen) | set(answers) if seen.get(f) != answers.get(f)}
    figures = {key for key, fields in quantity_reader._ANSWERS_FOR.items() if changed & set(fields)}
    # An answer about one cost's days is named by the answer that cost is in: when that
    # answer changes, the line it was about may be another (quantity.day_key).
    lines = {k for k in answered if any(k.startswith(f"{quantity.DAYS_PREFIX}{f}_") for f in changed)}
    if lines:
        answered = {k: v for k, v in answered.items() if k not in lines}
        session["number_answers"] = answered
    if not figures:
        return corrections, answered
    stale = {q.get("context") for q in session.get("quantities") or []
             if isinstance(q, dict) and q.get("field") == quantity.CORRECTIONS_FIELD
             and quantity._ASKED_AS.get(str(q.get("kind"))) in figures}
    corrections = [c for c in corrections if quantity._norm(c) not in stale]
    answered = {k: v for k, v in answered.items() if k not in figures}
    session["number_corrections"], session["number_answers"] = corrections, answered
    return corrections, answered


def add_number_corrections(session: dict, texts: list, model=None) -> dict | None:
    """Keep the founder's corrections, in their words, and read the numbers again.

    Each is a sentence, or {"key", "text"} when it was typed in answer to being asked for
    a figure (quantity.ASKED): that answer is the figure whole, and a later answer to the
    same question takes its place. A full list raises ValueError: dropping the oldest to
    make room would quietly undo a figure the founder had already put right."""
    from packs.market_research_next.quantity import asked_key
    kept = list(session.get("number_corrections") or [])
    answers = dict(session.get("number_answers") or {})
    changed = False
    for item in (texts or [])[:_MAX_CORRECTIONS]:
        key, text = (item.get("key"), item.get("text")) if isinstance(item, dict) else (None, item)
        text = " ".join(text.split())[:_MAX_CORRECTION_CHARS] if isinstance(text, str) else ""
        if not text:
            continue
        if asked_key(key):
            changed = changed or answers.get(key) != text
            answers[key] = text
        elif not kept or kept[-1] != text:
            # Typed again, an earlier correction is the founder's latest word once more.
            kept = [k for k in kept if k != text] + [text]
            changed = True
    if len(kept) > _MAX_CORRECTIONS:
        raise ValueError("That is the most corrections one survey can take. Use Back and change the answer itself.")
    session["number_corrections"], session["number_answers"] = kept, answers
    return read_quantities(session, model=model, force=changed)
