"""A sentence that names a rival may state only prices that rival publishes.

The number guard lets a writer use any number it was handed, and pages read count, so a
price the pricing section rejected could still be told as fact: "Barista charges $4.50 to
$5.00 for lattes" carried the coffee verdict though no Barista price was confirmed
(2026-11-20). Here a sentence naming a rival keeps a money amount only when it is one of
that rival's published prices, a category figure from the pricing section, or one of the
founder's or code's own figures (over another period too). Without a pricing section
there is nothing to check against, and every sentence passes.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

from . import number_guard

_MONEY = re.compile(r"[$£€]\s?(\d[\d,]*(?:\.\d+)?)|(\d[\d,]*(?:\.\d+)?)\s?(?:usd|gbp|eur|cad|aud)\b",
                    re.I)


def _keys(name: str) -> list[str]:
    """How prose names a rival: in full, by its first two words, or by a first word that
    is plainly a name ("Tyred.io", "1-800-GOT-JUNK"), never by a common first word alone."""
    words = name.split()
    keys = [name, " ".join(words[:2])]
    if words and re.search(r"[^A-Za-z]", words[0]):
        keys.append(words[0])
    return list(dict.fromkeys(k for k in keys if len(k) >= 3))


def _figures(data: Mapping[str, Any]) -> set[float]:
    out: set[float] = set()
    for key in ("category_median_monthly", "category_range_monthly"):
        out |= number_guard.values_in(data.get(key))
    # Code's own comparison ("at your price, 3 cost $117") is the section's to repeat: its
    # money only, not the "5" of "2 to 5 practitioners".
    for sentence in data.get("founder_comparison") or []:
        out |= {float((m.group(1) or m.group(2)).replace(",", ""))
                for m in _MONEY.finditer(str(sentence))}
    per_unit = data.get("category_median_per_unit")
    if isinstance(per_unit, dict):
        out |= number_guard.values_in([per_unit.get("median"), per_unit.get("range")])
    return out


class Check:
    """The rivals' published prices, read from the pricing section in context."""

    def __init__(self, context: Mapping[str, Any], keys: Iterable[float] = ()):
        pricing = (context.get("pricing") or {}) if isinstance(context, Mapping) else {}
        data = pricing.get("data") if isinstance(pricing, dict) else None
        data = data if isinstance(data, dict) else {}
        self._rivals: list[tuple[re.Pattern, set[float]]] = []
        for rival in data.get("competitors") or []:
            if not isinstance(rival, dict) or not isinstance(rival.get("competitor"), str):
                continue
            prices = {float(t["price"]) for t in rival.get("tiers") or []
                      if rival.get("verified") and isinstance(t, dict)
                      and isinstance(t.get("price"), (int, float))}
            names = "|".join(re.escape(k) for k in _keys(rival["competitor"].strip()))
            if names:
                self._rivals.append((re.compile(rf"(?<!\w)(?:{names})(?!\w)"), prices))
        self._figures = _figures(data)
        self._keys = set(keys)

    def wrong(self, text: str) -> list[str]:
        """The sentences that give a named rival a price it does not publish."""
        out = []
        for sentence in number_guard.sentences(text):
            named = [prices for pattern, prices in self._rivals if pattern.search(sentence)]
            if not named:
                continue
            allowed = number_guard.Allowed(set().union(*named) | self._figures, self._keys)
            here = [value for value, _ in number_guard.numbers(sentence)]
            for match in _MONEY.finditer(sentence):
                value = float((match.group(1) or match.group(2)).replace(",", ""))
                slack = max(number_guard.TOLERANCE * value, 0.005)
                # "$6 more than your $39" is one step from two prices in the sentence.
                others = [v for v in here if abs(v - value) > slack]
                # "$6 cheaper than its entry tier": a named rival's price less the founder's.
                gap = any(abs(abs(p - k) - value) <= slack for p in set().union(*named)
                          for k in self._keys)
                if not (allowed.has(value, slack) or gap
                        or number_guard.one_step(value, slack, others)):
                    out.append(sentence.strip())
                    break
        return out

    def section_wrong(self, section: Mapping[str, Any]) -> list[str]:
        return [s for text in number_guard.section_texts(dict(section)) for s in self.wrong(text)]

    def strip(self, section: dict) -> tuple[dict, list[str]]:
        """A copy of the section without those sentences, and what was removed."""
        removed: list[str] = []

        def keep(text: str) -> str:
            bad = set(self.wrong(text))
            removed.extend(bad)
            return " ".join(s for s in number_guard.sentences(text) if s.strip() not in bad).strip()

        out = {**section, "narrative": keep(str(section.get("narrative") or ""))}
        for field in ("findings", "assumptions", "uncertainties"):
            out[field] = [k for k in (keep(str(i)) for i in section.get(field) or []) if k]
        return out, removed
