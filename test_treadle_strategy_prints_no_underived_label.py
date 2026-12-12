"""No strategy section prints a label code did not derive (2026-12-11, step 9, the guard).

The rule of step 9: every label the strategy sections print is worked out in code from a
stated driver, or it is not printed and the drivers are shown instead. Here a model answers
every section with the old frame's labels in every field it may fill (force ratings, profit
potential, a generic strategy, stuck in the middle, a fragmented market) and the old keys
beside them, twice running, so the re-ask does not save it. What a founder would read must
carry none of them, and every driver row must say where its value comes from. Every
business and figure is made up.
"""
from __future__ import annotations

import copy
import json
import re

import pytest

from packs.market_research_next.analysis import (analog_markets, base, five_forces, generic_strategy,
                                                 go_to_market, positioning, structure)
from test_treadle_analysis_strategy import (_analog_context, _analogs_answer, _gtm_answer,
                                            _positioning_answer)

LABELLED = ("Rivalry is high. Buyer power is strong. The market is fragmented and attractive. "
            "Profit potential is low, and the governing forces are rivalry and buyers. "
            "Cost leadership fits, and a focus strategy would avoid being stuck in the middle. "
            "Two rivals publish a price.")
OLD_KEYS = {"forces": {"rivalry": {"rating": "High", "subfactors": []}}, "governing_forces": ["rivalry"],
            "profit_potential": "Low", "recommendation": "cost_leadership", "focus_basis": None,
            "confidence": "High", "requirements_fit": [], "risks": [],
            "stuck_in_the_middle": {"flag_count": 4, "likely_stuck": True},
            "target_profile": {"competitive_structure": "fragmented"}}
PROSE = {"narrative": LABELLED, "findings": [LABELLED], "assumptions": [LABELLED],
         "uncertainties": [LABELLED]}
#: What may not be printed: a rating word, a framework's verdict, a picked strategy.
FORBIDDEN = re.compile(
    r"\b(?:High|Medium|Low|strong|weak|intense)\b|cost leadership|focus strategy|differentiation strategy|"
    r"stuck in the middle|profit potential|governing force|fragmented|duopol|monopol|commoditi|"
    r"saturated|crowded|consolidated|concentrated|"
    r"winner.take.all|attractive|confidence|recommended strategy|likely stuck", re.I)
_NAMES = re.compile("|".join(re.escape(base.esc(f)) for fs in structure.SUBFACTORS.values() for f in fs))


class Poisoned:
    """A model that answers each section with the old labels everywhere it may write."""

    def __init__(self, answer):
        self.answer, self.calls = answer, 0

    def __call__(self, system, user, **kwargs):
        self.calls += 1
        return copy.deepcopy(self.answer)


def _poison(value, keep=()):
    """Every string a model writes, with the labels added; `keep` names keys left as they
    are (ids, names a check matches on, and figures a check holds to the data)."""
    if isinstance(value, str):
        return f"{value.rstrip('.')}. {LABELLED}" if value.strip() else value
    if isinstance(value, list):
        return [_poison(v, keep) for v in value]
    if isinstance(value, dict):
        return {k: v if k in keep else _poison(v, keep) for k, v in value.items()}
    return value


def _answers() -> dict:
    # The vertical and period are left clean here so the analogs survive and their other
    # fields are tested; a label in them drops the analog (test_treadle_analysis_strategy).
    labelled_analogs = _poison(_analogs_answer(), keep=("name", "analog", "fact", "period", "vertical"))
    for analog in labelled_analogs["analogs"]:
        analog["resembles"].append({"fact": "price", "how": "Both are fragmented markets."})
    gtm = _gtm_answer()
    for p in ("product", "place", "promotion"):
        gtm[p] = _poison(gtm[p], keep=("rests_on",))
    gtm["price"]["actions"] = _poison(gtm["price"]["actions"])
    return {
        five_forces: {**PROSE, **OLD_KEYS, "implications": [
            {"text": "Rivalry is high.", "rests_on": ["buyer.prices_public"]},
            {"text": "Buyers can compare prices before choosing.", "rests_on": ["entry.survival"]}]},
        positioning: {**_positioning_answer(), **PROSE, **OLD_KEYS},
        analog_markets: {**labelled_analogs, **PROSE, **OLD_KEYS},
        go_to_market: {**gtm, **PROSE, "positioning_link": "A cost leadership strategy runs through it."},
    }


def _printed(section: dict, module) -> str:
    """Everything a founder reads of a section: its prose and its tables."""
    prose = [section["narrative"], *section["findings"], *section["assumptions"], *section["uncertainties"]]
    return " ".join(prose) + " " + module.render_data(section["data"])


@pytest.fixture(scope="module")
def produced():
    context, out = _analog_context(), {}
    for module, answer in _answers().items():
        fake = Poisoned(answer)
        section = module.produce(context, model=fake)
        assert fake.calls == 2, module.KEY                   # asked again for its wording, once
        context[module.KEY] = section
        out[module] = section
        if module is five_forces:
            # No model writes the price and difference section since phase 2: code's words.
            context[generic_strategy.KEY] = out[generic_strategy] = generic_strategy.produce(context)
    return out


@pytest.mark.parametrize("module", [five_forces, generic_strategy, positioning, analog_markets, go_to_market],
                         ids=lambda m: m.KEY)
def test_no_section_prints_a_label_code_did_not_derive(produced, module):
    # Porter's sub-factor names are names, and the intro is code's sentence saying no force
    # is rated: neither is a label.
    printed = _NAMES.sub("", _printed(produced[module], module)).replace(base.esc(five_forces.INTRO), "")
    assert not FORBIDDEN.findall(printed), FORBIDDEN.findall(printed)
    # A measured sentence written beside the labels survives the cut (the price section has
    # no model's sentences to cut since phase 2).
    assert module is generic_strategy or "Two rivals publish a price." in printed


@pytest.mark.parametrize("module", [five_forces, generic_strategy, positioning, analog_markets],
                         ids=lambda m: m.KEY)
def test_no_old_key_reaches_the_data(produced, module):
    stored = json.dumps(produced[module]["data"])
    for key in OLD_KEYS:
        assert f'"{key}"' not in stored, key


def test_every_driver_row_says_where_its_value_comes_from(produced):
    rows = produced[five_forces]["data"]["drivers"]
    assert {r["id"] for r in rows} == set(structure.DRIVERS)
    html = five_forces.render_data(produced[five_forces]["data"])
    for row in rows:
        word = structure.basis_word(row)
        assert word in ("Counted", "Found", "The founder's figure", "Worked out", "Published", "Not measured")
        assert f"<td>{base.esc(word)}</td>" in html
        if row["state"] == structure.NOT_MEASURED:
            assert structure.said(row).startswith("Not measured: ")


def test_an_implication_resting_on_a_measured_driver_is_kept_and_a_rated_one_is_not(produced):
    implications = produced[five_forces]["data"]["implications"]
    assert implications == [{"text": "Buyers can compare prices before choosing.", "rests_on": ["entry.survival"]}]


def test_an_analog_whose_likeness_is_a_label_keeps_only_its_real_likeness(produced):
    for analog in produced[analog_markets]["data"]["analogs"]:
        assert [r["fact"] for r in analog["resembles"]] == ["how_sold"]


def test_every_analog_survives_with_its_labels_taken_out(produced):
    analogs = produced[analog_markets]["data"]["analogs"]
    assert len(analogs) == 3
    assert all(a["trajectory"] == "grew. Two rivals publish a price." for a in analogs)
    assert all(a["winner_traits"] == ["focus. Two rivals publish a price."] for a in analogs)
