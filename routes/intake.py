"""routes/intake.py — the conversational intake, before there is a job to own.

Ten endpoints that walk a founder from a sentence to a brief the pipeline can run on:
start, message, the typed form, geographic disambiguation, the preview, and the
confirmation gate.

WHY THIS MOVES CLEANLY. Intake state lives in intake._sessions keyed by a session id the
client already holds, not in the jobs table, so nothing here reads or writes an owned row
and none of it touches the ownership choke point that stays in api.py. The session id is
the unit of access; a job (and an owner) only exists once /plan is called with the
confirmed brief.
"""
from __future__ import annotations

from urllib.parse import unquote

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from logger import get

log = get("api")

router = APIRouter()

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
class IntakeStartRequest(BaseModel):
    """Optional initial message — if provided, the LLM processes it as the first user turn.

    `sources` are the files the founder attached that someone else wrote: their figures,
    each with the sentence it came from, kept apart from the founder's own words
    (attachments.py). Stored on the session; the run does not read them yet."""
    initial_message: str | None = None
    sources: list[dict] | None = None


class IntakeEffortRequest(BaseModel):
    """W6-3: how much depth this report deserves — quick | standard | deep."""
    effort: str = "standard"


def _owned_session(session_id: str) -> dict:
    """The intake session, if it belongs to whoever is asking. 404 otherwise.

    THE SAME SHAPE AS api._owned_job, AND FOR THE SAME REASON. Eight routes here took a
    session id and did as they were told: read the interview, change an answer, set the
    effort, confirm it. A session id is a uuid4, so this needed a guess — but it is handed
    to its owner in /intake/drafts, it rides in the ?s= of every survey URL, and it
    survives in a browser history or a shared link. Anyone holding one could read a
    founder's venture description, their costs and their site, and could also OVERWRITE
    their answers or spend the draft by confirming it.

    404 rather than 403, matching _owned_job: a distinct "not yours" would confirm which
    session ids exist. A session written before owner_id existed has NULL and belongs to
    nobody, which is the safe direction.
    """
    from api import _current_owner
    from intake import get_session
    s = get_session(session_id)
    if not s or (s.get("owner_id") or None) != _current_owner():
        raise HTTPException(status_code=404, detail="session not found")
    return s


@router.post("/intake/start")
def post_intake_start(req: IntakeStartRequest):
    """Iter 37: open a chat-based intake conversation. Returns the opening question."""
    from api import _client_ip, _current_owner
    from intake import start_session
    import quota
    # A MODEL CALL ANYONE COULD LOOP (audit 2026-11-18). Limited in a short window, as
    # /auth/forgot is, rather than by the run slot: the survey opens this while a report
    # may be running, and that slot would refuse the founder for it. Per account when
    # signed in, so a room of testers on one wifi is not one allowance; per address for
    # a guest, whose cookie is theirs to clear.
    owner = _current_owner()
    key = (f"intake-start:{_client_ip()}" if quota.is_guest(owner)
           else f"intake-start:{owner}")
    try:
        quota.check_login_allowed(key)
    except quota.QuotaExceeded:
        raise HTTPException(status_code=429, detail=(
            "That is a lot of new interviews in a short time. Wait a few minutes and try "
            "again, or carry on with the one you have open."))
    quota.record_login_failure(key)            # counts the start; there is no "success"
    # Bound at creation: this is what makes the draft appear in THEIR notebook and
    # nobody else's.
    return start_session(req.initial_message, owner_id=owner, sources=req.sources)


#: Files one founder may have read in the limiter's window: a folder of twenty, twice.
FILES_PER_WINDOW = 40


@router.post("/intake/read-file")
async def post_intake_read_file(request: Request):
    """Read one attached file (or a zip of them) into passages and figures.

    The body is the file's bytes and X-File-Name its name, so an upload needs no form
    parser. Nothing is kept: the bytes are read and dropped here (attachments.py)."""
    from api import _client_ip, _current_owner
    import attachments
    import file_text
    import quota
    owner = _current_owner()
    key = f"intake-file:{_client_ip() if quota.is_guest(owner) else owner}"
    try:
        quota.check_rate(key, FILES_PER_WINDOW, "That is a lot of files in a short time. "
                         "Wait a few minutes and try again.")
    except quota.QuotaExceeded as exc:
        raise HTTPException(status_code=429, detail=str(exc))
    size = int(request.headers.get("content-length") or 0)
    if size > file_text.MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="That file is larger than 15 MB.")
    data = await request.body()
    if len(data) > file_text.MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="That file is larger than 15 MB.")
    name = unquote(request.headers.get("x-file-name") or "file")[:200]
    quota.record_login_failure(key)            # counts the file, as intake-start does
    return {"files": await run_in_threadpool(attachments.read, name, data)}


@router.post("/intake/{session_id}/effort")
def post_intake_effort(session_id: str, req: IntakeEffortRequest):
    """Set the effort level for this intake session.

    Deliberately NOT validated by pydantic against an enum: an unrecognised value
    resolves to standard inside capabilities.effort rather than 422-ing a brief the
    operator already typed. It can never resolve DOWN to quick.
    """
    from intake import set_effort
    _owned_session(session_id)          # 404s unless it is theirs
    out = set_effort(session_id, req.effort)
    if out.get("error"):
        raise HTTPException(status_code=404, detail=out["error"])
    return out


@router.get("/intake/drafts")
def get_intake_drafts():
    """The idea notebook: interviews this visitor started and never ran.

    DECLARED BEFORE /intake/{session_id} on purpose. FastAPI matches in declaration
    order, so with the parameterised route first this would arrive as a lookup for a
    session literally named "drafts" and 404.
    """
    from api import _current_owner
    from intake import drafts
    return {"drafts": drafts(_current_owner())}


@router.delete("/intake/{session_id}")
def delete_intake_session(session_id: str):
    """Discard a draft. Scoped: you can only throw away your own."""
    from api import _current_owner
    from intake import discard
    if not discard(session_id, _current_owner()):
        raise HTTPException(status_code=404, detail="session not found")
    return {"ok": True}


@router.get("/intake/{session_id}")
def get_intake(session_id: str):
    """Read intake session state (transcript + extracted fields)."""
    s = _owned_session(session_id)
    return s


@router.post("/intake/{session_id}/locate")
def post_intake_locate(session_id: str, body: dict | None = None):
    """The live echo behind the location entry (Wave D, operator spec Q4): the founder
    types whatever they have (zip, city, street, cross-streets, region) and hears back
    what it resolves to and at which precision level, BEFORE confirming. The level is the
    geocoder's own matched grade (tools.geo), the same signal the run's router uses, so
    what the founder approves here is what the pipeline will do."""
    _owned_session(session_id)
    q = str((body or {}).get("q") or "").strip()
    if not q:
        raise HTTPException(status_code=422, detail="q required")
    from tools import get_tool
    try:
        g = get_tool("geocode_address").fn(q)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"geocoder unavailable: {e}")
    p = g.payload or {}
    level, matched = p.get("level"), p.get("matched_address")
    if not matched:
        return {"level": None, "matched": None,
                "echo": ("I couldn't place that. A neighbourhood, cross-streets, zip, "
                         "or city name all work.")}
    _CONSEQUENCE = {
        "street": "walk-in trade-area analysis around that exact spot",
        "neighbourhood": "walk-in trade-area analysis for that neighbourhood",
        "city": "city-wide report; pick a corner later and rerun for the walk-in analysis",
        "zip": "city-wide report; pick a corner later and rerun for the walk-in analysis",
        "region": "regional report",
    }
    return {"level": level, "matched": matched,
            "echo": (f"That resolves to {matched} ({level or 'unknown'} level): "
                     f"{_CONSEQUENCE.get(level, 'standard analysis')}.")}


@router.get("/intake/{session_id}/form")
def get_intake_form(session_id: str):
    """FORM MODE: every question this venture should answer, all at once.

    Same deterministic plan the chat walks one turn at a time — each spec carries its
    own input_kind / options / write_in / unit_hint / optional, so the client renders a
    survey rather than a conversation."""
    from intake import form_questions, report_style_of, _original_description, read_quantities, read_reach, reach_payload
    from survey_questions import OPENING_QUESTION, INTRODUCTION, GROUPS, SURVEY_VERSION
    s = _owned_session(session_id)
    qs = form_questions(s)
    # The founder's numbers as the report will use them, once both groups are answered.
    # Free when the answers have not changed since they were last read.
    numbers = None
    if "specific" in (s.get("submitted_groups") or []):
        try:
            numbers = read_quantities(s)
        except Exception:                                    # noqa: BLE001
            numbers = None                                   # the page stands without it
        try:
            read_reach(s)                                    # how customers get it, read once
        except Exception:                                    # noqa: BLE001
            pass
    return {"session_id": session_id, "questions": qs, "numbers": numbers, "reach": _reach_shown(s),
            "survey_version": SURVEY_VERSION,
            "opening_question": OPENING_QUESTION, "introduction": INTRODUCTION,
            "groups": list(GROUPS), "original_description": _original_description(s),
            "report_style": report_style_of(s),
            "submitted_groups": s.get("submitted_groups") or [],
            "answered": sum(1 for q in qs if q.get("value") not in (None, "", [])),
            "total": len(qs)}


@router.post("/intake/{session_id}/form")
def post_intake_form(session_id: str, body: dict | None = None):
    """FORM MODE: submit the whole survey at once.

    Answers are written into `extracted` VERBATIM — no LLM re-reading, no prose
    round-trip. That round-trip is what turned a founder's stated monthly OPERATING
    COST into their stated PRICE (audit 1, R2); typed answers now reach the pipeline
    as typed. Returns the confirmation card so the operator still reviews before the
    run starts."""
    from intake import apply_form_answers, confirmation_payload, read_quantities, read_reach, reach_payload
    from survey_questions import SURVEY_VERSION
    s = _owned_session(session_id)
    version = (body or {}).get("survey_version")
    if version is not None:
        if version != SURVEY_VERSION:
            raise HTTPException(status_code=400, detail="Unsupported survey version.")
        # New UI can reopen a legacy draft. Opting into paragraph preservation
        # does not grant authorship to any old extractor suggestions.
        s["survey_version"] = version
    try:
        apply_form_answers(s, (body or {}).get("answers") or {})
    except ValueError as e:
        # A REFUSAL IS A SENTENCE, NOT A 500. The one answer the form validates is the
        # report style, a closed choice on the survey, so this is only ever reached by
        # a hand-built request; it still deserves the reason rather than a stack trace.
        raise HTTPException(status_code=400, detail=str(e))
    numbers = None
    if "specific" in (s.get("submitted_groups") or []):
        try:
            numbers = read_quantities(s)
        except Exception:                                    # noqa: BLE001
            numbers = None
        try:
            read_reach(s)
        except Exception:                                    # noqa: BLE001
            pass
    try:
        return {**confirmation_payload(s), "numbers": numbers, "reach": _reach_shown(s)}
    except Exception:                                        # noqa: BLE001
        return {"ok": True, "extracted": s.get("extracted"),
                "final_description": s.get("final_description"), "numbers": numbers,
                "reach": _reach_shown(s)}


#: Saves of corrections one founder may make in the limiter's window.
NUMBERS_PER_WINDOW = 30


def _reach_shown(session: dict) -> dict | None:
    """How the business reaches its customers, for the review page; the page stands without it."""
    from intake import place_reach, reach_payload
    try:
        place_reach(session)             # each named place, found on the map once
    except Exception:                                        # noqa: BLE001
        pass
    try:
        return reach_payload(session)
    except Exception:                                        # noqa: BLE001
        return None


@router.get("/intake/choices/money")
def get_money_choices():
    """Every country and currency the review page offers, from the standard table."""
    from packs.market_research_next import money
    return money.choices()


@router.post("/intake/{session_id}/reach")
def post_intake_reach(session_id: str, body: dict | None = None):
    """The founder ticks how customers get it. Their ticks are the record: nothing is read
    from them, so there is no reader to call and nothing to meter."""
    from intake import set_reach, set_reach_money
    s = _owned_session(session_id)
    body = body or {}
    try:
        if "ways" in body or not (body.get("currency") or body.get("country")):
            set_reach(s, body.get("ways"), body.get("sells"))
        if body.get("currency") or body.get("country"):
            # The country the business is in and the currency it charges in: chosen from a
            # list, so again nothing is read and nothing is metered.
            set_reach_money(s, body.get("currency"), body.get("country"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    # Shown again with each place it names looked up on the map: a name the map does not
    # know is asked about now, on the page the founder is on. And the figures with it, since
    # they are read back in the currency just chosen.
    from intake import numbers_payload
    try:
        numbers = numbers_payload(s)
    except Exception:                                        # noqa: BLE001
        numbers = None
    return {"ok": True, "reach": _reach_shown(s), "numbers": numbers}


@router.post("/intake/{session_id}/numbers")
def post_intake_numbers(session_id: str, body: dict | None = None):
    """The founder corrects how a number was read, in their own words.

    Corrections are kept as the founder's words beside their answers, never as edits to
    a parsed value: the run's quote check only accepts a figure that quotes the founder,
    so a correction has to be something they typed. The numbers are then read again."""
    from api import _client_ip, _current_owner
    from intake import add_number_corrections
    import quota
    s = _owned_session(session_id)
    texts = (body or {}).get("corrections")
    if isinstance(texts, str):
        texts = [texts]
    if not isinstance(texts, list):
        raise HTTPException(status_code=400, detail="corrections must be a list of short sentences")
    # Each save reads the numbers again, which is a call to the reader: counted like files.
    owner = _current_owner()
    key = f"intake-numbers:{_client_ip() if quota.is_guest(owner) else owner}"
    try:
        quota.check_rate(key, NUMBERS_PER_WINDOW, "That is a lot of corrections in a short time. "
                         "Wait a few minutes and try again.")
    except quota.QuotaExceeded as exc:
        raise HTTPException(status_code=429, detail=str(exc))
    quota.record_login_failure(key)
    try:
        numbers = add_number_corrections(s, texts)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:                                        # noqa: BLE001
        # The corrections are kept; the reading is tried again when the page next loads.
        numbers = None
    return {"ok": True, "numbers": numbers}


@router.get("/intake/{session_id}/preview")
def get_intake_preview(session_id: str):
    """THE FREE SCREEN: what we can tell this founder without spending anything.

    Zero model calls and zero network. The question tree is code, the money-kind
    classifier is code, and the break-even is one division, so the entire pre-paywall
    funnel costs nothing per visitor beyond the single extraction pass that read their
    description. That is the same property that makes the pipeline honest, reused: a
    system whose reasoning is code can show its reasoning away for free.

    Returns the venture reading (always correctable), what would decide it, the founder's
    own arithmetic, and the limits of that arithmetic stated out loud. It never says
    whether the idea is good: with a paragraph and no market data, a verdict would be
    fabrication, and that is the defect class this product exists to remove."""
    from intake import form_questions, founder_words
    from intake_tree import classify_turn, plan_questions
    import preview as preview_mod
    s = _owned_session(session_id)
    ex = s.get("extracted") or {}
    # Same plan and same classification the survey uses, so the preview and the questions
    # can never disagree about what this venture is or what it is being asked.
    asked = form_questions(s)
    cls = classify_turn(ex, user_text=founder_words(s))
    card = preview_mod.build(s, plan_questions(ex, cls), cls)
    tier1 = {q["field"] for q in preview_mod.preview_fields(asked, cls)}
    card["questions"] = [q for q in asked if q["field"] in tier1]
    # The rest ride the payload too. They are asked AFTER the founder commits to the run
    # and BEFORE it launches, which is the only window where the answers still reach it:
    # run_plan stamps the intake record before step one and never re-reads the session, so
    # anything answered during the six minute wait would improve nothing and saying it did
    # would be a promise the product cannot keep.
    card["deferred"] = [q for q in asked if q["field"] not in tier1]
    card["deferred_count"] = len(card["deferred"])
    return card


@router.get("/intake/{session_id}/confirmation")
def get_intake_confirmation(session_id: str):
    """The load-bearing answers, and what each one drives, for the confirmation card.

    A separate endpoint rather than a field on the session: the card is rendered at one
    specific moment (after ready, before Generate) and the UI should not have to infer
    which of eight extracted fields actually move a number.
    """
    from intake import confirmation_payload
    s = _owned_session(session_id)
    return confirmation_payload(s)


@router.post("/intake/{session_id}/confirm")
def post_intake_confirm(session_id: str, body: dict | None = None):
    """Record the operator's confirmation, optionally with corrections.

    Corrections arrive as {field: value} and are written back into `extracted` BEFORE the
    snapshot, so what gets confirmed is what the operator actually meant rather than what
    the model first heard. This is the cheapest possible moment to fix a wrong location:
    a sentence here against a whole report afterwards.
    """
    from intake import mark_confirmed
    s = _owned_session(session_id)
    # commit=false ASKS without SPENDING. The survey needs the assembled description and
    # the intake record BEFORE it posts /plan, but flagging the session confirmed is what
    # removes it from the idea notebook — so doing both in one call meant a refusal at the
    # paywall destroyed the interview. Default true, because every other caller (and the
    # confirmation card) means the committing kind.
    _commit = (body or {}).get("commit", True) is not False
    # A check question left open is a figure in doubt, and a run would use one of its two
    # readings as if it were settled. So the report does not start until each is answered,
    # with the figure or with "I don't know yet" (the owner's call, 2026-12-07). Nothing is
    # asked when the reader could not be reached, or of a session from before the survey.
    from intake import numbers_payload
    figures = (numbers_payload(s) or {}).get("questions") or []
    # And the same for how the business reaches its customers: a way with no place, or two
    # answers at odds, is ticked by the founder before anything is researched (2026-12-08).
    if isinstance(s.get("reach_reading"), dict):
        # Read again if an answer changed since the review page last read it: free when
        # nothing did.
        try:
            from intake import read_reach
            read_reach(s)
        except Exception:                                    # noqa: BLE001
            pass
    ways = (_reach_shown(s) or {}).get("questions") or []
    still_open = figures + ways
    if still_open:
        said = []
        if figures:
            said.append("please answer the check on your " + ", ".join(q["what"] for q in figures)
                        + ". If you do not know a figure yet, say so and the report will leave it out.")
        from intake import MONEY_ASKED
        if [q for q in ways if q["key"] != MONEY_ASKED]:
            said.append("please tick " + ways[0]["what"] + ", and where those customers are.")
        if [q for q in ways if q["key"] == MONEY_ASKED]:
            said.append("please choose the country the business is in and the currency it charges in.")
        message = "Before the report can start, " + " And ".join(said)
        raise HTTPException(status_code=409, detail={
            "message": message, "open": [q["key"] for q in still_open], "questions": still_open})
    from intake import ALL_FIELDS, _mark_founder_owned
    from survey_questions import FIELDS, SURVEY_VERSION
    import slots
    for field, value in ((body or {}).get("corrections") or {}).items():
        # Any extracted field is correctable — the old whitelist of two meant a wrong
        # business-model inference on the card could be SEEN but not FIXED, which makes
        # the card a spectator to the exact decision it exists to catch. "kind" maps back
        # to the business_model text the classifier reads.
        if not (isinstance(value, str) and value.strip()):
            continue
        if field == "kind":
            s.setdefault("extracted", {})["business_model"] = value.strip()
            _mark_founder_owned(s, "business_model")
        elif field in ALL_FIELDS:
            s.setdefault("extracted", {})[field] = (
                slots.make(field, value.strip(), kind=slots.TEXT, source="correction")
                if field in FIELDS and s.get("survey_version") == SURVEY_VERSION
                else value.strip())
            _mark_founder_owned(s, field)
    if _commit:
        mark_confirmed(s)
    else:
        # Assemble the same answer without spending the draft. mark_confirmed does both
        # jobs — it builds final_description and intake_record AND sets confirmed — so the
        # read-only path rebuilds them on a copy and leaves the stored session alone.
        import copy as _copy
        peek = _copy.deepcopy(s)
        # save_session returns early when there is no id, so dropping it is what makes
        # mark_confirmed pure here. It builds final_description and intake_record AND
        # writes the session; this path wants the first two and none of the third.
        peek.pop("id", None)
        s = mark_confirmed(peek)
        s["confirmed"] = False
    return {"ok": True, "confirmed_facts": s.get("confirmed_facts"),
            # The rebuilt brief, so the browser sends the run the CORRECTED description
            # rather than one synthesised before the operator saw the card.
            "final_description": s.get("final_description"),
            # Wave A: the structured record the browser must send with POST /plan so
            # confirmed facts survive the prose (they become result["intake"]).
            "intake_record": s.get("intake_record")}
