"""The strategy sections as they were stored before step 9, checked and shown as they were.

Step 9 (docs/treadle/STEP9_DESIGN_2026-12-11.md) replaced the model's ratings and picks with
measured drivers, and new data says so with "version": 2. A report stored before it still
reaches this code: every render shows its stored data (render.py), and a section re-run
checks the stored sections it rests on (contracts.validate_section_input). Data without the
version comes here, so a delivered report reads as it did when it was delivered, and is
never shown a measured driver it was not made with. Nothing new is written in these shapes.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from . import base
from .structure import FORCE_LABELS, SUBFACTORS

RATINGS = ("High", "Medium", "Low")
#: The headings a section stored before step 9 is shown under: it holds what they say.
STORED_TITLES = {"generic_strategy": "How to compete (Porter's generic strategies)",
                 "positioning": "Positioning (where the business sits against rivals)"}

#: Said under the old tables: Porter gives no High, Medium or Low scale, and each force's
#: overall rating was the writer's separate call (audit, 2026-12-08).
FORCES_JUDGEMENT_NOTE = (
    "These ratings are this report's judgement from the research above, not measured "
    "values. Each force's overall rating is a separate judgement and is not worked "
    "out from the rows under it.")


def is_current(data: Any) -> bool:
    """Whether stored data is in the shape step 9 writes."""
    return isinstance(data, dict) and data.get("version") == 2


# --------------------------------------------------------------------------- five forces
def validate_forces(data: dict) -> None:
    if not isinstance(data, dict) or not isinstance(data.get("forces"), dict):
        raise ValueError("data needs a forces object")
    forces = data["forces"]
    if set(forces) != set(SUBFACTORS):
        raise ValueError("forces must be exactly " + ", ".join(SUBFACTORS))
    for name, expected in SUBFACTORS.items():
        block = forces[name]
        if not isinstance(block, dict) or block.get("rating") not in RATINGS:
            raise ValueError(f"{name} needs a High, Medium or Low rating")
        rows = block.get("subfactors")
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ValueError(f"{name} needs a list of sub-factors")
        names = [r.get("factor") for r in rows]
        missing = [f for f in expected if f not in names]
        extra = len([n for n in names if n not in expected]) + len(names) - len(set(names))
        if missing or extra:
            raise ValueError(f"{name} sub-factors do not match the {len(expected)} named "
                             f"factors (missing: {'; '.join(missing) or 'none'}; "
                             f"{extra} extra or repeated)")
        for row in rows:
            if row.get("rating") not in RATINGS:
                raise ValueError(f"{name}: {row['factor']} needs a High, Medium or Low rating")
            _text(row.get("justification"), f"{name}: {row['factor']} justification")
    governing = data.get("governing_forces")
    if (not isinstance(governing, list) or not 1 <= len(governing) <= 2
            or len(set(governing)) != len(governing)
            or any(g not in SUBFACTORS for g in governing)):
        raise ValueError("governing_forces must name one or two distinct forces")
    if data.get("profit_potential") not in RATINGS:
        raise ValueError("profit_potential must be High, Medium or Low")
    implications = data.get("implications")
    if not isinstance(implications, list) or not 2 <= len(implications) <= 3:
        raise ValueError("implications must hold two or three items")
    for item in implications:
        _text(item, "implication")


def render_forces(data: dict) -> str:
    parts = []
    for name, label in FORCE_LABELS.items():
        block = data["forces"][name]
        parts.append(f"<h4>{base.esc(label)}: {base.esc(block['rating'])}</h4>")
        parts.append(base.render_table(
            ("Sub-factor", "Pressure on profits", "Why"),
            ((r["factor"], r["rating"], r["justification"]) for r in block["subfactors"])))
    governing = ", ".join(FORCE_LABELS[g] for g in data["governing_forces"])
    parts.append(f"<p>Governing forces: {base.esc(governing)}. "
                 f"Profit potential: {base.esc(data['profit_potential'])}.</p>")
    parts.append(f"<p>{base.esc(FORCES_JUDGEMENT_NOTE)}</p>")
    parts.append("<h4>Implications</h4>" + base.render_list(data["implications"]))
    return "".join(parts)


def _text(value: Any, what: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{what} requires nonempty text")


# --------------------------------------------------------------------------- generic strategy
STRATEGIES = ("cost_leadership", "differentiation", "focus")
FOCUS_BASES = {"cost": "cost_leadership", "differentiation": "differentiation"}
#: not_relevant: Porter's list is written for firms of every size; "strong capability in
#: basic research" for a single coffee shop is not a gap (live, 2026-10-30).
FIT_STATUSES = ("met", "partial", "unmet", "not_relevant")
REQUIREMENTS: dict[str, tuple[str, ...]] = {
    "cost_leadership": (
        "sustained capital investment and access to capital", "process engineering skills",
        "intense supervision of labor", "products designed for ease in manufacture",
        "low-cost distribution system", "tight cost control", "frequent detailed control reports",
        "incentives based on strict quantitative targets"),
    "differentiation": (
        "strong marketing abilities", "product engineering", "creative flair",
        "strong capability in basic research",
        "corporate reputation for quality or technological leadership",
        "long tradition in the industry or unique combination of skills",
        "strong cooperation from channels",
        "strong coordination among R&D, product development and marketing",
        "amenities to attract highly skilled labor or creative people",
        "subjective measurement and incentives"),
}
RISKS: dict[str, tuple[str, ...]] = {
    "cost_leadership": (
        "technological change that nullifies past investments or learning",
        "low-cost learning by newcomers or followers through imitation or newer facilities",
        "inability to see required product or marketing change because of attention on cost",
        "cost inflation that narrows the price differential needed to offset rivals' "
        "differentiation"),
    "differentiation": (
        "the cost differential with low-cost rivals grows too large for loyalty to hold",
        "buyers' need for the differentiating factor falls as they grow more sophisticated",
        "imitation narrows perceived differentiation"),
    "focus": (
        "the cost differential with broad-range rivals widens enough to cancel the focus "
        "advantage",
        "differences between the target's needs and the whole market's narrow",
        "competitors find submarkets within the target and outfocus the focuser"),
}
FLAGS = {
    "low_relative_profitability": "Is profitability low relative to the industry?",
    "losing_volume_customers_to_low_cost": "Are high-volume customers lost to low-cost rivals?",
    "losing_margin_customers_to_focused": "Are high-margin customers lost to focused rivals?",
    "blurred_culture": "Is the culture blurred between conflicting strategies?",
    "conflicting_arrangements": "Do organisational arrangements or incentives conflict?",
    "no_clear_commitment": "Is there no clear commitment to one generic strategy?",
}
STUCK_THRESHOLD = 3
NOT_ASSESSABLE = "not assessable before launch"
NO_EVIDENCE = "No evidence for this in the founder's answers yet."


def requirements_for(recommendation: str, focus_basis: str | None) -> tuple[str, ...]:
    """Focus applies its basis strategy's requirements to the narrow target."""
    if recommendation == "focus":
        return REQUIREMENTS.get(FOCUS_BASES.get(focus_basis or ""), ())
    return REQUIREMENTS.get(recommendation, ())


def validate_generic(data: dict) -> None:
    if not isinstance(data, dict) or data.get("recommendation") not in STRATEGIES:
        raise ValueError("recommendation must be cost_leadership, differentiation or focus")
    rec, basis = data["recommendation"], data.get("focus_basis")
    if rec == "focus" and basis not in FOCUS_BASES:
        raise ValueError("a focus strategy needs focus_basis cost or differentiation")
    if rec != "focus" and basis is not None:
        raise ValueError("focus_basis belongs only to a focus strategy")
    if data.get("confidence") not in RATINGS:
        raise ValueError("confidence must be High, Medium or Low")
    fit = _rows(data.get("requirements_fit"), "requirement", requirements_for(rec, basis))
    for row in fit:
        if row.get("status") not in FIT_STATUSES:
            raise ValueError("requirement status must be met, partial or unmet")
        gap = row.get("gap")
        if not isinstance(gap, str) or not gap.strip():
            # "creative flair: met" with nothing behind it read as a grade from nowhere
            # (2026-11-20 beta review): a met requirement states its evidence.
            raise ValueError("a met requirement needs its evidence, and a partial or unmet one its gap")
    for row in _rows(data.get("risks"), "risk", RISKS[rec]):
        if row.get("relevance") not in RATINGS:
            raise ValueError("risk relevance must be High, Medium or Low")
        _text(row.get("note"), "risk note")
    stuck = data.get("stuck_in_the_middle")
    flags = stuck.get("flags") if isinstance(stuck, dict) else None
    if not isinstance(flags, dict) or set(flags) != set(FLAGS):
        raise ValueError("stuck_in_the_middle needs exactly the six named flags")
    for key, flag in flags.items():
        if not isinstance(flag, dict) or not isinstance(flag.get("flag"), bool):
            raise ValueError(f"{key} needs a true or false flag")
        _text(flag.get("reason"), f"{key} reason")
    count = sum(f["flag"] for f in flags.values())
    if stuck.get("flag_count") != count or stuck.get("likely_stuck") != (count >= STUCK_THRESHOLD):
        raise ValueError("flag_count and likely_stuck must follow the flags")


def render_generic(data: dict) -> str:
    rec = data["recommendation"].replace("_", " ")
    if data.get("focus_basis"):
        rec += f" ({data['focus_basis']} basis)"
    stuck = data["stuck_in_the_middle"]
    flags = stuck["flags"]
    unassessed = sum(f["reason"].lower().rstrip(".") == NOT_ASSESSABLE for f in flags.values())
    assessed = len(flags) - unassessed
    # A flag that cannot be assessed before launch is not a "no": counting it as one printed
    # "0 of 6 flags, not likely stuck" for ventures that had not opened (2026-11-20 beta).
    # A count and no verdict. "3 or more of 6 = likely stuck in the middle" was printed as a
    # finding: the cut-off is not Porter's, nothing credits it, and the studies of generic
    # strategies do not agree on one (audit, 2026-12-08). The count is kept in the data.
    counted = (f"{stuck['flag_count']} of {assessed} that could be assessed"
               + (f" ({unassessed} not assessable before launch)" if unassessed else ""))
    return "".join((
        f"<p>Recommended strategy: {base.esc(rec)}. "
        f"Confidence: {base.esc(data['confidence'])}.</p>",
        "<h4>Requirements fit</h4>",
        base.render_table(("Requirement", "Status", "Evidence or gap"),
                          ((r["requirement"], r["status"], r["gap"])
                           for r in data["requirements_fit"] if r["status"] != "not_relevant")),
        "".join(f"<p>Not relevant to this business: {base.esc(r['requirement'])} "
                f"({base.esc(r['gap'].rstrip(' .'))}).</p>"
                for r in data["requirements_fit"] if r["status"] == "not_relevant"),
        "<h4>Risks</h4>",
        base.render_table(("Risk", "Relevance", "Note"),
                          ((r["risk"], r["relevance"], r["note"]) for r in data["risks"])),
        f"<h4>Warning signs of being stuck in the middle: {base.esc(counted)}</h4>"
        "<p>This is a count, not a test: no study sets how many signs make a business stuck.</p>",
        base.render_table(("Question", "Flag", "Reason"),
                          ((FLAGS[k], "yes" if f["flag"] else "no", f["reason"])
                           for k, f in stuck["flags"].items())),
    ))


def _rows(rows: Any, field: str, expected: tuple[str, ...]) -> list[dict]:
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError(f"{field} rows must be a list of objects")
    names = [r.get(field) for r in rows]
    missing = [name for name in expected if name not in names]
    extra = len([n for n in names if n not in expected]) + len(names) - len(set(names))
    if missing or extra:
        raise ValueError(f"{field} rows do not match the {len(expected)} named items "
                         f"(missing: {'; '.join(missing) or 'none'}; {extra} extra or repeated)")
    return rows



# --------------------------------------------------------------------------- positioning
POSITIONING_FIELDS = ("target_customer", "need", "product", "category", "key_benefit",
                      "primary_competitor", "key_differentiator", "strategy")
POSITIONING_TEMPLATE = ("For {target_customer} who {need}, {product} is {a_category} that "
                        "{key_benefit}. Unlike {primary_competitor}, {product} {key_differentiator}.")
#: Every key a stored positioning field may name.
POSITIONING_SOURCES = frozenset(("target_personas", "competitive_landscape", "customer_voice",
                                 "differentiators", "generic_strategy", "sizing", "pricing", "prep"))


def assemble_positioning(fields: Mapping[str, Mapping[str, Any]]) -> str:
    values = {name: fields[name]["text"] for name in POSITIONING_FIELDS}
    category = values["category"]
    # "an in-person shop", not "a in-person shop": the article follows the first letter.
    article = "an" if category[:1].lower() in "aeiou" else "a"
    if not fields["key_differentiator"].get("proven"):
        values["key_differentiator"] += ", a difference not yet proven"
    return POSITIONING_TEMPLATE.format(a_category=f"{article} {category}", **values)


def validate_positioning(data: dict) -> None:
    if not isinstance(data, dict) or not isinstance(data.get("fields"), dict):
        raise ValueError("data needs a fields object")
    # Without the context, a source is valid when this module could ever have read it.
    _check_positioning(data["fields"], POSITIONING_SOURCES, None)
    if data.get("statement") != assemble_positioning(data["fields"]):
        raise ValueError("statement must be the frame assembled from the fields")
    if data.get("strategy") != data["fields"]["strategy"]["text"]:
        raise ValueError("strategy must match the strategy field")


def render_positioning(data: dict) -> str:
    def text(name):
        field = data["fields"][name]
        unproven = name == "key_differentiator" and not field.get("proven")
        return field["text"] + (" (not yet proven)" if unproven else "")

    rows = ((name.replace("_", " "), text(name), ", ".join(data["fields"][name]["from"]))
            for name in POSITIONING_FIELDS)
    return (f"<blockquote>{base.esc(data['statement'])}</blockquote>"
            f"<p>Strategy: {base.esc(data['strategy'].replace('_', ' '))}.</p>"
            + base.render_table(("Field", "Text", "Rests on"), rows))


def _check_positioning(fields: Any, allowed: set[str] | frozenset[str], recommendation: Any) -> None:
    if not isinstance(fields, dict) or set(fields) != set(POSITIONING_FIELDS):
        raise ValueError("fields must be exactly " + ", ".join(POSITIONING_FIELDS))
    for name in POSITIONING_FIELDS:
        field = fields[name]
        if not isinstance(field, dict):
            raise ValueError(f"{name} must be an object")
        _text(field.get("text"), name)
        sources = field.get("from")
        if not isinstance(sources, list) or not sources or len(set(sources)) != len(sources):
            raise ValueError(f"{name} must name the sections it rests on")
        unknown = sorted(s for s in sources if s not in allowed)
        if unknown:
            raise ValueError(f"{name} names {len(unknown)} section(s) not supplied to it")
    edge = fields["key_differentiator"]
    if "differentiators" in allowed and "differentiators" not in edge["from"]:
        raise ValueError("key_differentiator must rest on the differentiators section")
    if not isinstance(edge.get("proven", False), bool):
        raise ValueError("key_differentiator proven must be true or false")
    strategy = fields["strategy"]["text"]
    if strategy not in STRATEGIES:
        raise ValueError("strategy must be cost_leadership, differentiation or focus")
    if recommendation is not None and strategy != recommendation:
        raise ValueError("strategy must equal the generic strategy recommendation")


# --------------------------------------------------------------------------- analog markets
ANALOG_CHARACTERISTICS: dict[str, tuple[str, ...]] = {
    "adoption_curve_stage": ("early", "mainstream", "commoditized"),
    "disruption_mechanism": ("low_end", "new_market", "platform", "sustaining"),
    "business_model": ("saas", "marketplace", "platform", "hardware_software", "retail",
                       "service", "other"),
    "customer_acquisition": ("plg", "enterprise_sales", "channel", "viral", "local", "other"),
    "network_effects": ("none", "single_sided", "multi_sided", "data"),
    "competitive_structure": ("winner_take_all", "duopoly", "fragmented", "monopoly"),
    "regulatory_environment": ("regulated", "emerging", "unregulated"),
}
ANALOG_MIN, ANALOG_MAX, ANALOG_MIN_SHARED = 3, 5, 3
ANALOG_DISCLOSURE = ("These analogs are model analyses drawn from the model's general knowledge; "
                     "their histories and sources are not independently verified.")
#: Said under a stored report's analogs; still kept out of its open questions (document.py).
ANALOG_UNVERIFIED_SHARING = ("Code checks that each analog names real structural characteristics, "
                             "not that the analog actually has them; that match is the model's claim.")
_ANALOG_LISTS = ("inflection_points", "winner_traits", "failure_modes")


def validate_analogs(data: dict) -> None:
    if not isinstance(data, dict):
        raise ValueError("data must be an object")
    profile = data.get("target_profile")
    if not isinstance(profile, dict) or set(profile) != set(ANALOG_CHARACTERISTICS):
        raise ValueError("target_profile needs exactly the seven characteristics")
    for key, allowed in ANALOG_CHARACTERISTICS.items():
        if profile[key] not in allowed:
            raise ValueError(f"target_profile {key} must be one of {', '.join(allowed)}")
    analogs = data.get("analogs")
    if not isinstance(analogs, list) or not ANALOG_MIN <= len(analogs) <= ANALOG_MAX:
        raise ValueError(f"analogs must hold {ANALOG_MIN} to {ANALOG_MAX} markets")
    names = []
    for analog in analogs:
        if not isinstance(analog, dict):
            raise ValueError("each analog must be an object")
        for field in ("name", "period", "vertical", "trajectory"):
            _text(analog.get(field), f"analog {field}")
        shared = analog.get("shared_characteristics")
        if (not isinstance(shared, list) or len(set(shared)) != len(shared)
                or any(k not in ANALOG_CHARACTERISTICS for k in shared)):
            raise ValueError("shared_characteristics must be distinct characteristic keys")
        if len(shared) < ANALOG_MIN_SHARED:
            raise ValueError(f"each analog must share at least {ANALOG_MIN_SHARED} characteristics")
        for field in _ANALOG_LISTS:
            _analog_texts(analog.get(field), f"analog {field}", nonempty=True)
        _analog_texts(analog.get("sources"), "analog sources")
        names.append(analog["name"])
    if len(set(names)) != len(names):
        raise ValueError("analog names must be distinct")
    lessons = data.get("lessons")
    if not isinstance(lessons, list):
        raise ValueError("lessons must be a list")
    for lesson in lessons:
        if not isinstance(lesson, dict) or lesson.get("analog") not in names:
            raise ValueError("each lesson must name one of the analogs")
        _text(lesson.get("lesson"), "lesson")
        _text(lesson.get("implication"), "lesson implication")
        if lesson.get("confidence") not in RATINGS:
            raise ValueError("lesson confidence must be High, Medium or Low")
    if {lesson["analog"] for lesson in lessons} != set(names):
        raise ValueError("every analog needs at least one lesson")
    _analog_texts(data.get("non_transferable"), "non_transferable", nonempty=True)


def render_analogs(data: dict) -> str:
    parts = [f"<p>{base.esc(ANALOG_DISCLOSURE)}</p>", "<h4>The venture's structure</h4>",
             base.render_table(("Characteristic", "Value"),
                               ((k.replace("_", " "), v.replace("_", " "))
                                for k, v in data["target_profile"].items()))]
    for analog in data["analogs"]:
        shared = ", ".join(k.replace("_", " ") for k in analog["shared_characteristics"])
        parts.append(f"<h4>{base.esc(analog['name'])} ({base.esc(analog['vertical'])}, "
                     f"{base.esc(analog['period'])})</h4>")
        parts.append(f"<p>Shares: {base.esc(shared)}. {base.esc(analog['trajectory'])}</p>")
        for field in _ANALOG_LISTS:
            parts.append(f"<p>{base.esc(field.replace('_', ' ').capitalize())}:</p>"
                         + base.render_list(analog[field]))
        if analog["sources"]:
            parts.append("<p>Sources (unverified):</p>"
                         + base.render_list(f"{s} (unverified)" for s in analog["sources"]))
    parts.append("<h4>Lessons</h4>")
    parts.append(base.render_table(("Analog", "Lesson", "Implication", "Confidence"),
                                   ((x["analog"], x["lesson"], x["implication"], x["confidence"])
                                    for x in data["lessons"])))
    parts.append("<h4>What does not transfer</h4>" + base.render_list(data["non_transferable"]))
    return "".join(parts)


def _analog_texts(value: Any, what: str, *, nonempty: bool = False) -> None:
    if not isinstance(value, list) or (nonempty and not value):
        raise ValueError(f"{what} requires a list{' with at least one item' if nonempty else ''}")
    for item in value:
        _text(item, what)
