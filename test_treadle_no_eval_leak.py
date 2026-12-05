"""The product's prompts and word lists must not carry the eval briefs' own words.

A prompt that names an eval venture as its example ("specialty coffee shop or dog walking
app") tunes the product to the test: found 2026-11-11, removed the same day.
"""
from __future__ import annotations

import pathlib
import re

import pytest

from packs.market_research_next import compose, prep, quantity_reader, research
from packs.market_research_next.analysis import founder_costs, pricing

#: Words that name a venture in either eval set (packs/market_research_next/eval).
EVAL_WORDS = ("coffee", "latte", "espresso", "dog walk", "physio", "productivity", "meal",
              "golf", "litter", "nutrition label", "garage", "rehearsal", "tool lend",
              "bay-hour", "bean", "milk", "drink", "seat-month",
              "bike", "bicycle", "puncture", "office plant", "plant care", "planter",
              "candle", "soy wax", "junk", "box truck", "landfill",
              # Fresh briefs run against plain Claude (2026-12-01).
              "dumpling", "home inspect", "inspection report")

PROMPTS = {"prep": prep._system_prompt(), "pricing": pricing._SYSTEM, "composing": compose._SYSTEM,
           "quantity reader": quantity_reader.SYSTEM,
           "research": research._SYSTEM, "per-sale costs": founder_costs.PER_UNIT_COST.pattern,
           # The survey's example chips were three control briefs until 2026-11-19: a
           # tester who tapped one ran the case the product is tuned hardest against.
           "survey examples": re.search(r"var EXAMPLES = \[(.*?)\];",
                                        (pathlib.Path(__file__).parent / "web" / "survey.js")
                                        .read_text(encoding="utf-8"), re.S).group(1)}


@pytest.mark.parametrize("name", sorted(PROMPTS))
def test_no_prompt_or_word_list_names_an_eval_venture(name):
    found = [w for w in EVAL_WORDS if re.search(w, PROMPTS[name], re.I)]
    assert found == [], f"{name} carries eval words {found}"
