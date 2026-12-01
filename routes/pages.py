"""routes/pages.py — the surfaces a person looks at, rather than calls.

The workspace and login shells, the static console pages, the rendered docs tree, and the
two generated dashboards (/architecture and /benchmarks, ~260 lines of HTML between them).
Also /healthz and /usage: not pages, but the same shape of endpoint, a read with no job and
no owner behind it.

WHY THIS GROUP CAN MOVE AND OTHERS CANNOT. Nothing here reads or writes a job, so none of
it touches the ownership choke point that routes/deps.py explains has to stay in api.py.
The single exception is `index`, which asks whether the visitor is signed in; it imports
that answer INSIDE the function, on purpose, so this module does not import api at import
time (which would be a cycle) and so `patch.object(api, "_session_owner", ...)` still
reaches it.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from fastapi.responses import (FileResponse, HTMLResponse, JSONResponse,
                               RedirectResponse)

from logger import get
from llm import get_usage
from routes.deps import (APP_VERSION, DOCS_DIR, TEMPLATES_DIR, WEB_DIR,
                         SafeUndefined, _NO_CACHE)

log = get("api")

router = APIRouter()

def _render_page(name: str, **ctx) -> HTMLResponse:
    """Serve a page from web/ through Jinja, so it can include shared partials.

    THE PAGES WERE STATIC FILES AND THE CHROME WAS COPY-PASTE. Seven of them hand-carried
    the brand mark; two of those carried a battery emoji instead, for months, because there
    was no single definition for them to disagree with. A page that INCLUDES the mark cannot
    drift from it.

    The loader sees web/ first and templates/ second, so a page keeps its own name and a
    partial is addressed as partials/x.html. Nothing else changes: same file, same
    no-cache headers, and every page is plain HTML with no Jinja tokens of its own, so
    rendering one is a no-op until it opts in with an {% include %}.
    """
    from jinja2 import Environment, FileSystemLoader

    f = WEB_DIR / name
    if not f.exists():
        raise HTTPException(status_code=404, detail=f"{name} not built")
    env = Environment(
        loader=FileSystemLoader([str(WEB_DIR), str(TEMPLATES_DIR)]),
        autoescape=True, undefined=SafeUndefined)
    return HTMLResponse(env.get_template(name).render(**ctx), headers=_NO_CACHE)


def _render_docs_index() -> str:
    """List all markdown files in docs/ as a clickable index."""
    if not DOCS_DIR.exists():
        return "<p>No docs directory found.</p>"
    items = []
    for md in sorted(DOCS_DIR.rglob("*.md")):
        rel = md.relative_to(DOCS_DIR).as_posix()
        depth = rel.count("/")
        indent = "  " * depth
        items.append(f'{indent}<li><a href="/docs/{rel}">{rel}</a></li>')
    body = "\n".join(items)
    return f"""<!doctype html>
<html><head><meta charset="utf-8"/><title>Castor Research — Docs</title>
<style>
  body {{ font-family: -apple-system, system-ui, sans-serif; max-width: 760px; margin: 40px auto; padding: 0 20px; color: #1f2937; }}
  h1 {{ border-bottom: 1px solid #e5e7eb; padding-bottom: 8px; }}
  a {{ color: #2563eb; text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  ul {{ list-style: none; padding: 0; }}
  li {{ padding: 6px 0; font-size: 11pt; font-family: ui-monospace, monospace; }}
  .nav {{ background: #f3f4f6; padding: 12px 16px; border-radius: 6px; margin: 16px 0; }}
</style>
</head><body>
<h1>Castor Research — Documentation</h1>
<div class="nav">
  Two branches: <strong>method/</strong> (how the system works) · <strong>process/</strong> (how we got here).<br/>
  Start with <a href="/docs/README.md">docs/README.md</a> for the reading order.
</div>
<ul>
{body}
</ul>
</body></html>
"""


#: The beaver mark the landing page carries inline, for every other page: browsers ask for
#: /favicon.ico on their own, and it answered 404 (site review, 2026-11-25).
_FAVICON = "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><g transform='translate(10,8)'><ellipse cx='40' cy='38' rx='38' ry='35' fill='#B07840'/><ellipse cx='40' cy='46' rx='28' ry='24' fill='#D4A870'/><circle cx='28' cy='30' r='5.5' fill='#2B3C2B'/><circle cx='52' cy='30' r='5.5' fill='#2B3C2B'/></g></svg>"


@router.get("/favicon.ico", include_in_schema=False)
def favicon():
    from fastapi.responses import Response

    return Response(_FAVICON, media_type="image/svg+xml",
                    headers={"Cache-Control": "public, max-age=86400"})


@router.get("/")
def index():
    """The front door, and it is the survey.

    IT USED TO BE THE WORKSPACE, and that is the whole bug. The 3-zone agentic console is
    an operator's instrument: it opens on a chat box and a job list and asks the visitor
    to already know what this is. Every screen we built for a stranger — the prose box,
    the question tree, the free break-even, the CTA — sat at /survey, which nothing links
    to from the outside. A first-time visitor typed the domain and got the old product.

    The console did not go anywhere; the library is at /dashboard.html and the account
    page at /home. The root belongs to the person who has never been here before.
    """
    # Imported HERE, not at module scope: api imports this module, so importing api back
    # at the top would be a cycle. Resolving it per call also keeps the test seam, since
    # patch.object(api, "_session_owner", ...) is looked up at the moment it is used.
    from api import _session_owner
    # THE LOGIN WALL IS GONE FROM THE FRONT DOOR. This redirect predates guest mode, when
    # production really did refuse an anonymous visitor and a 401 from the first fetch was
    # a dead end. Guests are a supported tier now: they get their own workspace, their work
    # is claimed on sign-up, and the whole point of the survey is that a stranger can try
    # the product before deciding to register. Leaving this in meant that on the real
    # domain, every first-time visitor met a password box instead of the funnel.
    # CASTOR_REQUIRE_LOGIN still closes the door for an install that is not a public
    # product; that is the flag to use, not the environment name.
    if (os.environ.get("CASTOR_REQUIRE_LOGIN", "").strip().lower() in ("1", "true", "yes")
            and not _session_owner()):
        return RedirectResponse("/login", status_code=303)
    # A RETURNING FOUNDER GETS THEIR ACCOUNT, A NEW ONE GETS THE SURVEY. Landing someone
    # with six reports on a blank "tell us about your venture" is the front door forgetting
    # them. But only when there is something to show: a dashboard of zeros is a worse
    # welcome than the form, so an account with no reports and no drafts still starts here.
    try:
        if _session_owner():
            import intake as _intake
            import jobs as _jobs
            owner = _session_owner()
            if _jobs.list_recent(limit=1, owner_id=owner) or _intake.drafts(owner, limit=1):
                return RedirectResponse("/home", status_code=303)
    except Exception:                                        # noqa: BLE001
        pass                       # routing is not worth a 500; fall through to the survey

    # THE PRODUCT PAGE IS THE FRONT DOOR, with the survey one click away at /start.
    # web/landing.html is castor-advisory.html from the repo root, the page commit 30fd9a3
    # put in place of the old talent site. Its "Generate your report" and "Get started"
    # buttons pointed at ./market-research-prototype/web/index.html, a file deleted earlier
    # today, so every call to action on the marketing page was already broken. They point
    # at /start now, and the survey keeps /survey so nothing that linked there breaks.
    landing = WEB_DIR / "landing.html"
    if landing.exists():
        from api import paywall_off
        if paywall_off():
            return HTMLResponse(free_landing(landing.read_text(encoding="utf-8")),
                                headers=_NO_CACHE)
        return FileResponse(landing, headers=_NO_CACHE)
    # RENDERED, NOT SENT. survey.html carries an {% include %} now, so a FileResponse here
    # would hand the browser the literal Jinja tag. This fallback only runs on an install
    # with no landing page, which is exactly the install nobody would notice it on.
    if (WEB_DIR / "survey.html").exists():
        return _render_page("survey.html")
    return JSONResponse({"ok": True, "hint": "no web/landing.html or survey.html"})


_PRICING_SECTION = re.compile(r'\s*<!-- PRICING -->\s*<section id="pricing".*?</section>', re.S)
_PRICING_LINK = re.compile(r'\s*<a href="#pricing"[^>]*>Pricing</a>')


def free_landing(page: str) -> str:
    """The landing page with no prices, for an instance that is not charging.

    Added 2026-11-18 for the free beta: the page said "Reports from $29" and carried a
    pricing table while CASTOR_PAYWALL_OFF had the server charging nothing."""
    page = _PRICING_LINK.sub("", _PRICING_SECTION.sub("", page))
    # Castor's own price where the page compares it with others; theirs stay.
    # The survey sends a signed-out visitor to sign in under production (web/survey.js
    # boot), so "No account required" would be untrue there.
    account = ("Create a free account to start."
               if os.environ.get("CASTOR_ENV", "").lower() == "production"
               else "No account required.")
    for priced, free in (("Reports from $29. No account required.",
                          f"Free while in beta. {account}"),
                         ("$29 flat, no credit uncertainty", "Free while in beta"),
                         (">Beta Pricing Active<", ">Free Beta<"),
                         ("Beta pricing active. Prices subject to change.", "Free while in beta."),
                         # Credits and "no account" are both untrue while it is free.
                         (" No account required. Credits are tied to the email you use at "
                          "purchase, so if you bought a pack, just enter the same email to run "
                          "your next report.", ""),
                         (">$29 beta<", ">Free in beta<"),
                         ('class="castor-col" style="text-align: center;">$29 flat<',
                          'class="castor-col" style="text-align: center;">Free in beta<')):
        page = page.replace(priced, free)
    return page


@router.get("/login", response_class=HTMLResponse)
def login_page():
    """Sign in / sign up. #94 shipped the endpoints and no screen, which made the product
    usable only by someone holding the route list and a curl command.

    RENDERED, NOT SENT. This was the one chrome page still on FileResponse, and so the one
    page that still hand-carried its own mark: a dot and the word Castor, which is not the
    mark the other seven show. It includes the partial now, and a FileResponse would hand
    the browser the literal Jinja tag. _render_page keeps the 404 for a missing file."""
    return _render_page("login.html")


@router.get("/forgot", response_class=HTMLResponse)
def forgot_page():
    """Ask for a reset link. Linked from the login screen."""
    return _render_page("forgot.html")


@router.get("/reset", response_class=HTMLResponse)
def reset_page():
    """Where the reset EMAIL lands. mailer.send_password_reset builds
    {base}/reset?token=..., so this route existing is what makes the whole recovery flow
    real rather than a set of endpoints nobody can reach."""
    return _render_page("reset.html")


@router.get("/verify")
def verify_page(token: str = ""):
    """Where the confirmation EMAIL lands. It has nothing to ask the reader, so it just
    spends the token and moves them along rather than rendering a page to click through."""
    return RedirectResponse(f"/auth/verify?token={token}", status_code=303)


@router.get("/brand.css")
def brand_css():
    """The shared identity, taken from castor-advisory.com. No-cache like every other
    asset: a palette change has to reach a browser that already loaded the old one."""
    f = WEB_DIR / "brand.css"
    if not f.exists():
        raise HTTPException(status_code=404, detail="brand.css not found")
    return FileResponse(f, media_type="text/css", headers=_NO_CACHE)


@router.get("/account.js")
def account_js():
    """The one sign-in control, shared by every page. No-cache for the same reason
    survey.js and workspace.js are: a deploy must reach a returning browser."""
    f = WEB_DIR / "account.js"
    if not f.exists():
        raise HTTPException(status_code=404, detail="account.js not found")
    return FileResponse(f, media_type="application/javascript", headers=_NO_CACHE)


@router.get("/workshop.css")
def workshop_css():
    """The workshop sidebar's stylesheet. No-cache like every other asset."""
    f = WEB_DIR / "workshop.css"
    if not f.exists():
        raise HTTPException(status_code=404, detail="workshop.css not found")
    return FileResponse(f, media_type="text/css", headers=_NO_CACHE)


@router.get("/workshop.js")
def workshop_js():
    """The workshop sidebar's behaviour; the page hands it its constants in
    window.WORKSHOP. No-cache for the reason account.js is."""
    f = WEB_DIR / "workshop.js"
    if not f.exists():
        raise HTTPException(status_code=404, detail="workshop.js not found")
    return FileResponse(f, media_type="application/javascript", headers=_NO_CACHE)


@router.get("/castor-api.js")
def castor_api_js():
    """The shared transport. Served from its own route, like account.js, so it carries the
    no-cache headers a browser holding half an old bundle would otherwise defeat."""
    f = WEB_DIR / "castor-api.js"
    if not f.exists():
        raise HTTPException(status_code=404, detail="castor-api.js not built")
    return FileResponse(f, media_type="application/javascript", headers=_NO_CACHE)


@router.get("/home", response_class=HTMLResponse)
def home_page():
    """The account page: credits, runs in flight, the idea notebook, recent reports,
    settings. Where a RETURNING founder lands; `/` stays the survey for a first visit."""
    return _render_page("home.html")


@router.get("/library", response_class=HTMLResponse)
def library_page():
    """The shared library: finished reports their owners chose to publish.

    UNAUTHENTICATED ON PURPOSE. It is the strongest sales asset the product has — a
    stranger weighing $29 wants to read real work — so it must render for someone with no
    cookie, no account and no interest in making one yet. /library.json is what it reads,
    and that endpoint carries titles and job ids only: no owner, no email, no draft."""
    return _render_page("library.html")


@router.get("/dashboard.html", response_class=HTMLResponse)
def dashboard_page():
    """The dashboard page, if this install has one built."""
    return _render_page("dashboard.html")


@router.get("/progress.html", response_class=HTMLResponse)
def progress_page():
    """The run-progress page, if this install has one built."""
    return _render_page("progress.html")


@router.get("/start", response_class=HTMLResponse)
def start_page():
    """The product, from the marketing site. Same page as /survey, which keeps working
    because links and tests already point at it."""
    return survey_page()


@router.get("/survey", response_class=HTMLResponse)
def survey_page():
    """FORM MODE's surface: the same deterministic question plan the chat walks one turn
    at a time, rendered all at once as a survey.

    The JS is inlined deliberately. _stamped_html's version-stamping regex is hardcoded to
    workspace.js, so an external survey.js would be served unstamped and a browser holding
    half an old bundle is exactly the failure _asset_version exists to prevent."""
    return _render_page("survey.html")


@router.get("/attach.js")
def attach_js():
    """The survey's file attach control (web/attach.js), no-cache like survey.js."""
    f = WEB_DIR / "attach.js"
    if not f.exists():
        raise HTTPException(status_code=404, detail="attach.js not found")
    return FileResponse(f, media_type="application/javascript", headers=_NO_CACHE)


@router.get("/survey.js")
def survey_js():
    """Served from its own route rather than the /web static mount so it carries
    _NO_CACHE, the same reason workspace.js has one. _stamped_html's version-stamping
    regex is hardcoded to workspace.js and never sees this file, so the no-cache header
    is what stops a browser holding half an old bundle."""
    f = WEB_DIR / "survey.js"
    if not f.exists():
        raise HTTPException(status_code=404, detail="survey.js not found")
    return FileResponse(f, media_type="application/javascript", headers=_NO_CACHE)


@router.get("/healthz")
def healthz():
    """Liveness probe. Answers without touching the DB or any backend, so it stays
    truthful when those are the thing that is broken."""
    return {"ok": True, "version": APP_VERSION}


@router.get("/usage")
def usage():
    """Cumulative LLM token spend for this process, as the cost tracker sees it."""
    return get_usage().summary()


# ---------------------------------------------------------------------------
# Benchmark dashboard — heatmap of all cases × dimensions
# Added cycle31-r3. Reads the most-recent /tmp/bench_*.json files and renders
# a single-page scannable view. No LLM calls; pure HTML.
# ---------------------------------------------------------------------------
@router.get("/architecture", response_class=HTMLResponse)
def architecture_dashboard():
    """cycle32 Phase 6: live dashboard of registered tools, skills, and active config.
    Lets agent/UI/operator see the full architecture at a glance — no code reading required."""
    import tools as tools_mod
    import skills as skills_mod
    import config as config_mod

    tools_by_cat = {}
    for t in tools_mod.list_tools():
        tools_by_cat.setdefault(t.category, []).append(t)

    skills_by_produces = {}
    for s in skills_mod.list_skills():
        skills_by_produces.setdefault(s.produces, []).append(s)

    profile = config_mod.profile_name()
    profiles = config_mod.available_profiles()
    cfg = config_mod.get_all()

    def _esc(s: str) -> str:
        return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    # Render tools by category
    tool_blocks = []
    for cat in sorted(tools_by_cat):
        rows = []
        for t in sorted(tools_by_cat[cat], key=lambda x: x.name):
            rows.append(
                f'<tr><td><code>{_esc(t.name)}</code></td>'
                f'<td><code style="font-size:9pt;color:#6b7280">{_esc(t.signature)}</code></td>'
                f'<td style="font-size:9pt;color:#4b5563">{_esc(t.docstring.split(chr(10))[0])}</td></tr>'
            )
        tool_blocks.append(
            f'<h3>{_esc(cat)} <span style="font-size:9pt;color:#9ca3af">({len(rows)} tools)</span></h3>'
            f'<table style="width:100%;border-collapse:collapse;font-size:10pt;margin-bottom:18px">'
            f'<thead style="background:#f9fafb"><tr><th style="text-align:left;padding:6px 10px;border:1px solid #e5e7eb">Name</th><th style="text-align:left;padding:6px 10px;border:1px solid #e5e7eb">Signature</th><th style="text-align:left;padding:6px 10px;border:1px solid #e5e7eb">Description</th></tr></thead>'
            f'<tbody>' + "".join(f'<tr style="border-bottom:1px solid #e5e7eb">{r[4:-5]}' for r in rows) + '</tbody></table>'
        )

    # Render skills by produces
    skill_blocks = []
    for prod in sorted(skills_by_produces):
        rows = []
        for s in sorted(skills_by_produces[prod], key=lambda x: x.name):
            consumes_str = ", ".join(s.consumes) if s.consumes else "—"
            rows.append(
                f'<tr style="border-bottom:1px solid #e5e7eb">'
                f'<td style="padding:6px 10px"><code>{_esc(s.name)}</code></td>'
                f'<td style="padding:6px 10px;font-size:9pt;color:#6b7280"><code>{_esc(s.signature)}</code></td>'
                f'<td style="padding:6px 10px;font-size:9pt;color:#7c3aed">{_esc(consumes_str)}</td>'
                f'<td style="padding:6px 10px;font-size:9pt;color:#4b5563">{_esc(s.docstring.split(chr(10))[0])}</td>'
                f'</tr>'
            )
        skill_blocks.append(
            f'<h3>produces: <code style="background:#dbeafe;padding:2px 8px;border-radius:3px">{_esc(prod)}</code> '
            f'<span style="font-size:9pt;color:#9ca3af">({len(rows)} skill{"s" if len(rows)!=1 else ""})</span></h3>'
            f'<table style="width:100%;border-collapse:collapse;font-size:10pt;margin-bottom:18px">'
            f'<thead style="background:#f9fafb"><tr>'
            f'<th style="text-align:left;padding:6px 10px;border:1px solid #e5e7eb">Name</th>'
            f'<th style="text-align:left;padding:6px 10px;border:1px solid #e5e7eb">Signature</th>'
            f'<th style="text-align:left;padding:6px 10px;border:1px solid #e5e7eb">Consumes</th>'
            f'<th style="text-align:left;padding:6px 10px;border:1px solid #e5e7eb">Description</th>'
            f'</tr></thead><tbody>' + "".join(rows) + '</tbody></table>'
        )

    # Render config (top-level keys + values)
    cfg_rows = []
    for k in sorted(cfg.keys()):
        v = cfg[k]
        if isinstance(v, dict):
            inner = "<br/>".join(f"<span style='color:#6b7280'>{_esc(kk)}:</span> <code>{_esc(str(vv))}</code>" for kk, vv in v.items())
            cfg_rows.append(f'<tr><td style="padding:6px 10px;font-weight:600;vertical-align:top"><code>{_esc(k)}</code></td><td style="padding:6px 10px;font-size:9pt">{inner}</td></tr>')
        else:
            cfg_rows.append(f'<tr><td style="padding:6px 10px;font-weight:600"><code>{_esc(k)}</code></td><td style="padding:6px 10px"><code>{_esc(str(v))}</code></td></tr>')

    profile_links = " · ".join(
        f'<code style="background:{"#dbeafe" if p == profile else "#f3f4f6"};padding:2px 8px;border-radius:3px">{_esc(p)}</code>'
        for p in profiles
    )

    return HTMLResponse(f"""<!doctype html>
<html><head><meta charset="utf-8"/><title>Castor Architecture — cycle32</title>
<style>
  body {{ font-family: -apple-system, system-ui, sans-serif; max-width: 1200px; margin: 30px auto; padding: 0 24px; color: #1f2937; line-height: 1.5; }}
  h1 {{ border-bottom: 1px solid #e5e7eb; padding-bottom: 8px; }}
  h2 {{ margin-top: 36px; padding-top: 12px; border-top: 1px solid #e5e7eb; }}
  h3 {{ margin-top: 18px; }}
  table {{ border-collapse: collapse; }}
  table th, table td {{ border: 1px solid #e5e7eb; }}
  code {{ font-size: 90%; }}
  .summary-box {{ background: #f9fafb; border: 1px solid #e5e7eb; padding: 14px 18px; border-radius: 6px; margin: 14px 0; }}
  .nav {{ font-size: 9pt; color: #6b7280; margin-bottom: 24px; }}
  a {{ color: #2563eb; text-decoration: none; }}
</style></head><body>
<div class="nav"><a href="/">app home</a> · <a href="/benchmarks">benchmark dashboard</a> · <a href="/docs">docs</a> · <a href="/api/tools">/api/tools (json)</a> · <a href="/api/skills">/api/skills (json)</a></div>

<h1>Architecture (cycle32 — registry pattern)</h1>

<div class="summary-box">
  <strong>{len(tools_mod.TOOL_REGISTRY)} tools</strong> across {len(tools_by_cat)} categories ·
  <strong>{len(skills_mod.SKILL_REGISTRY)} skills</strong> producing {len(skills_by_produces)} report sections ·
  <strong>active profile:</strong> {profile_links}
  <br/>
  <span style="font-size:9pt;color:#6b7280;margin-top:6px;display:inline-block">
    Adding a new tool/skill is now strictly additive — 1 file, no modification of orchestrator code.
  </span>
</div>

<h2>Tools <span style="font-size:11pt;color:#6b7280;font-weight:400">— atomic capability primitives, return Evidence envelopes</span></h2>
{"".join(tool_blocks)}

<h2>Skills <span style="font-size:11pt;color:#6b7280;font-weight:400">— compose tools to produce a report section</span></h2>
{"".join(skill_blocks)}

<h2>Active config <span style="font-size:11pt;color:#6b7280;font-weight:400">— profile: <code>{_esc(profile)}</code></span></h2>
<p style="font-size:10pt;color:#6b7280">Switch profile via <code>PIPELINE_PROFILE=quick</code> env var. Available: {profile_links}</p>
<table style="width:100%;border-collapse:collapse;font-size:10pt">
<thead style="background:#f9fafb"><tr><th style="text-align:left;padding:6px 10px;border:1px solid #e5e7eb">Namespace</th><th style="text-align:left;padding:6px 10px;border:1px solid #e5e7eb">Settings</th></tr></thead>
<tbody>{"".join(cfg_rows)}</tbody>
</table>
</body></html>
""")


@router.get("/benchmarks", response_class=HTMLResponse)
def benchmarks_dashboard():
    """Scan /tmp/bench_*.json files, build a heatmap view of all known cases."""
    import glob
    import json as _json

    # Load every bench dashboard file we know about
    rows_by_case: dict = {}
    for path in sorted(glob.glob("/tmp/bench_*.json")):
        if path.endswith(".samples"):
            continue
        try:
            data = _json.loads(Path(path).read_text())
        except Exception:
            continue
        if not isinstance(data, list):
            continue
        for row in data:
            case = row.get("case")
            if not case:
                continue
            # Extract score
            grade_obj = row.get("grade") or {}
            score = grade_obj.get("final_score") or row.get("mean_score")
            stdev = row.get("stdev_score")
            n = row.get("n_samples", 1)
            dims = grade_obj.get("dimensions") or row.get("dimensions_aggregated") or {}
            # Keep most-recent or highest-sample-count entry
            existing = rows_by_case.get(case)
            if existing and existing.get("n_samples", 1) >= n and not stdev:
                continue
            if score is None:
                continue
            rows_by_case[case] = {
                "case": case, "score": score, "stdev": stdev, "n_samples": n,
                "dims": dims, "source_file": Path(path).name,
            }

    if not rows_by_case:
        return HTMLResponse("<h1>No bench dashboards found in /tmp/bench_*.json</h1>")

    # Tier classification based on filename heuristics
    TIER = {
        "sleep_loop": 0, "devtools_apm": 0, "hr_smb": 0,
        "cyber_soc": 1, "restaurant_pos": 1, "sales_engagement": 1,
        "healthcare_ehr": 1, "construction_tech": 1,
        "fintech_b2b": 2, "edtech_corporate": 2, "insurance_smb": 2,
    }
    for c in rows_by_case:
        if c.startswith("tier3_"):
            TIER[c] = 3

    cases_sorted = sorted(rows_by_case.values(), key=lambda r: (TIER.get(r["case"], 9), r["case"]))
    # All dimension keys
    DIM_KEYS = ["coverage", "tam_accuracy", "cagr_accuracy", "competitor_recall",
                "icp_alignment", "method_depth", "source_breadth", "differentiators",
                "personas", "pricing_psm", "unit_economics", "segment_authenticity",
                "citation_grounding", "validation_honesty", "growth_scenarios", "prose_quality"]

    def cell_color(score) -> str:
        """Background colour for a score cell: green good, red bad, grey unknown."""
        if score is None: return "#f3f4f6"
        if score >= 90: return "#bbf7d0"
        if score >= 75: return "#fde68a"
        if score >= 50: return "#fed7aa"
        return "#fecaca"

    def cell_score_only(d) -> str:
        if not isinstance(d, dict): return "—"
        return str(d.get("score", "—"))

    head_dims = "".join(f'<th style="padding:4px 6px;font-size:9pt;writing-mode:vertical-rl;border:1px solid #e5e7eb">{d[:14]}</th>' for d in DIM_KEYS)
    rows_html = []
    for r in cases_sorted:
        case = r["case"]
        tier = TIER.get(case, "?")
        score = r["score"]
        stdev = r.get("stdev")
        n = r.get("n_samples", 1)
        score_cell = f'<strong>{score:.1f}</strong>' + (f' <span style="font-size:8pt;color:#6b7280">±{stdev}</span>' if stdev else "") + f' <span style="font-size:8pt;color:#9ca3af">({n}×)</span>'
        dim_cells = ""
        for dk in DIM_KEYS:
            d = (r["dims"] or {}).get(dk) or {}
            s = d.get("score") if isinstance(d, dict) else None
            color = cell_color(s)
            dim_cells += f'<td style="background:{color};text-align:center;font-size:9pt;padding:3px 4px;border:1px solid #e5e7eb">{cell_score_only(d)}</td>'
        rows_html.append(
            f'<tr><td style="padding:4px 8px;font-size:9pt;color:#6b7280;border:1px solid #e5e7eb">T{tier}</td>'
            f'<td style="padding:4px 8px;font-size:10pt;font-weight:600;border:1px solid #e5e7eb">{case}</td>'
            f'<td style="padding:4px 8px;font-size:10pt;border:1px solid #e5e7eb;white-space:nowrap">{score_cell}</td>'
            f'{dim_cells}</tr>'
        )
    body = "\n".join(rows_html)

    # Tier averages
    from statistics import mean as _mean
    tier_summaries = []
    for tier in (0, 1, 2, 3):
        rows = [r for r in cases_sorted if TIER.get(r["case"]) == tier]
        if rows:
            tier_summaries.append(f"<strong>Tier {tier}</strong> n={len(rows)} mean={_mean([r['score'] for r in rows]):.1f}")
    summary_line = " · ".join(tier_summaries)

    return HTMLResponse(f"""<!doctype html>
<html><head><meta charset="utf-8"/><title>Castor Bench Dashboard</title>
<style>
  body {{ font-family: -apple-system, system-ui, sans-serif; max-width: 1500px; margin: 24px auto; padding: 0 20px; color: #1f2937; }}
  h1 {{ margin-bottom: 4px; }}
  .summary {{ font-size: 11pt; color: #4b5563; margin-bottom: 18px; }}
  table {{ border-collapse: collapse; }}
  th {{ background: #f9fafb; }}
  .legend {{ font-size: 10pt; color: #6b7280; margin-top: 14px; }}
  .swatch {{ display: inline-block; width: 14px; height: 14px; vertical-align: middle; margin-right: 4px; border: 1px solid #e5e7eb; }}
</style></head><body>
<h1>Castor Pipeline Benchmark — All Cases</h1>
<div class="summary">{summary_line} · <a href="/docs">docs</a> · <a href="/">app home</a></div>

<table>
<thead><tr>
  <th style="padding:4px 8px;font-size:9pt;border:1px solid #e5e7eb">Tier</th>
  <th style="padding:4px 8px;font-size:9pt;border:1px solid #e5e7eb">Case</th>
  <th style="padding:4px 8px;font-size:9pt;border:1px solid #e5e7eb">Score</th>
  {head_dims}
</tr></thead>
<tbody>
{body}
</tbody></table>

<div class="legend">
  <span class="swatch" style="background:#bbf7d0"></span>≥90 (A)
  <span class="swatch" style="background:#fde68a;margin-left:12px"></span>75-89 (B/C)
  <span class="swatch" style="background:#fed7aa;margin-left:12px"></span>50-74 (D)
  <span class="swatch" style="background:#fecaca;margin-left:12px"></span>&lt;50 (F)
  · Numbers = dimension score 0-100. Empty cells = case-source missing that dimension.
</div>
</body></html>
""")


@router.get("/docs", response_class=HTMLResponse)
@router.get("/docs/", response_class=HTMLResponse)
def docs_index():
    """A clickable index of every markdown file under docs/."""
    return HTMLResponse(_render_docs_index())


@router.get("/docs/{path:path}", response_class=HTMLResponse)
def docs_render(path: str):
    """Render a markdown file as HTML."""
    target = (DOCS_DIR / path).resolve()
    # Path traversal guard. is_relative_to, not startswith: a STRING prefix says yes to a
    # sibling whose name merely begins with the same characters, so ../docs_leak/x.md
    # passed a check on ".../docs". Nothing named docs* sits beside it today, which is the
    # only reason that was latent rather than live.
    if not target.is_relative_to(DOCS_DIR.resolve()):
        raise HTTPException(status_code=400, detail="invalid path")
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail=f"docs file not found: {path}")
    if target.suffix != ".md":
        return FileResponse(target)
    import markdown as _md
    md_text = target.read_text(encoding="utf-8")
    html_body = _md.markdown(md_text, extensions=["tables", "fenced_code", "toc"])
    parent = "/".join(path.split("/")[:-1])
    parent_link = f'<a href="/docs/{parent}">../{parent}/</a>' if parent else '<a href="/docs">docs/</a>'
    return HTMLResponse(f"""<!doctype html>
<html><head><meta charset="utf-8"/><title>{path} — Castor Docs</title>
<style>
  body {{ font-family: -apple-system, system-ui, sans-serif; max-width: 860px; margin: 30px auto; padding: 0 24px; color: #1f2937; line-height: 1.55; }}
  h1, h2, h3, h4 {{ color: #111827; }}
  h1 {{ border-bottom: 1px solid #e5e7eb; padding-bottom: 8px; }}
  h2 {{ margin-top: 32px; border-bottom: 1px solid #f3f4f6; padding-bottom: 6px; }}
  pre {{ background: #f3f4f6; padding: 12px 14px; border-radius: 4px; overflow-x: auto; font-size: 10pt; }}
  code {{ background: #f3f4f6; padding: 1px 5px; border-radius: 3px; font-size: 90%; }}
  pre code {{ padding: 0; background: transparent; }}
  table {{ border-collapse: collapse; margin: 14px 0; font-size: 10pt; width: 100%; }}
  table th, table td {{ border: 1px solid #e5e7eb; padding: 6px 10px; text-align: left; }}
  table th {{ background: #f9fafb; font-weight: 700; }}
  a {{ color: #2563eb; text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  blockquote {{ border-left: 3px solid #e5e7eb; padding-left: 14px; color: #6b7280; }}
  .nav {{ font-size: 9pt; color: #6b7280; margin-bottom: 24px; }}
</style>
</head><body>
<div class="nav"><a href="/docs">← all docs</a> · {parent_link} · <a href="/">app home</a></div>
{html_body}
</body></html>
""")


# ---------------------------------------------------------------- the contact form --
# The landing page's form built a mailto: link and said "Message received" before anything
# had been sent: a visitor with no mail app set up lost the message while being told it
# arrived (site review, 2026-11-25). It is sent from the server now, through the same mail
# service as the password and report mails, with the visitor's address as the reply-to.
#: Where the landing page's messages go: the address the page itself names.
CONTACT_EMAIL = "education.castor.llc@gmail.com"
#: Messages one address may send in the limiter's window; a person writes one or two.
CONTACT_PER_WINDOW = 5
CONTACT_TOPICS = {"session": "Session request", "partnership": "Partnership inquiry"}


class ContactRequest(BaseModel):
    topic: str = Field("partnership", pattern="^(session|partnership)$")
    name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    organization: str = Field("", max_length=160)
    message: str = Field(..., min_length=1, max_length=4000)


def _line(text: str) -> str:
    """One line: a name with a newline in it does not get to shape the subject."""
    return " ".join(text.split())


@router.post("/contact")
def post_contact(body: ContactRequest):
    import mailer
    import quota
    from api import _client_ip

    key = f"contact:{_client_ip()}"
    try:
        quota.check_rate(key, CONTACT_PER_WINDOW, "That is several messages in a short time. Try again "
                                          "in 15 minutes, or email us directly.")
    except quota.QuotaExceeded as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from None
    quota.record_login_failure(key)             # counts the message, as the file reader does
    name = _line(body.name)
    subject = f"{CONTACT_TOPICS[body.topic]} from {name}"[:150]
    text = "\n".join((f"From: {name} <{body.email.strip()}>",
                      f"Organization: {_line(body.organization) or 'not given'}",
                      f"About: {CONTACT_TOPICS[body.topic]}", "", body.message.strip()))
    if not mailer.send(CONTACT_EMAIL, subject, text, reply_to=body.email.strip()):
        log.warning("[contact] a %s message was not sent", body.topic)
        raise HTTPException(status_code=503, detail=(
            f"The message could not be sent just now. Please email {CONTACT_EMAIL} instead."))
    return {"ok": True}
