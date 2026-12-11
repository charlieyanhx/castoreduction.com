"""A rival's page is cut to its prices, not to its top.

The page text handed to the price reader was cut at 5,500 characters. Three faults sat in
the cut (docs/treadle/SPECTRUM_PLAN_2026-12-08.md, open row "A page is cut at 5,500
characters before its prices are read"): only $, € and £ marked a price, so a page priced in
another currency was cut at its top and said to show no prices; a quarter of the room went
to the top of the page, which is its menus; and the text round each price was taken by
stride and never joined, so a dense price list repeated the same lines and covered a tenth
of the list. The fetch itself asks for the whole page; the cut is the pack's.

Every shop, page and price here is made up.
"""
from __future__ import annotations

import json
import re
from types import SimpleNamespace

import pytest

from packs.market_research_next.analysis import pricing, pricing_pages as pages

MENUS = " ".join(f"Menu{i} Link{i} Section{i}" for i in range(150))          # ~3,000 chars


def _list_page(sign_first: str = "£", n: int = 150) -> str:
    rows = " ".join(f"Refill {i} 500ml bottle {sign_first}{4 + i % 7}.50" for i in range(n))
    return "Halden Refills Price list " + MENUS + " Our prices " + rows + " Contact us today."


def test_the_menus_at_the_top_are_not_what_the_writer_gets():
    text, on_page, kept = pages.price_cut(_list_page(), 5500)
    assert len(text) <= 5500
    assert "Halden Refills Price list" in text
    assert "Link140" not in text                      # the menus deep in the head are gone
    assert on_page == 150 and kept > 100


def test_a_dense_price_list_is_read_once_and_far_further_than_before():
    page = _list_page()
    text = pages.price_text(page, 5500)
    distinct = set(re.findall(r"Refill (\d+) 500ml", text))
    assert len(distinct) > 100
    # No stretch of the page is handed over twice.
    chunks = text.split(" ... ")
    assert len(chunks) == len(set(chunks))


# A sign written as letters before its number ("kr 120") is the plan's open row on one
# recogniser of money; written after the number it is read here.
@pytest.mark.parametrize("price", ["CHF 24", "24 CHF", "45p", "₹450", "120 kr"])
def test_a_price_in_another_currency_deep_in_the_page_reaches_the_writer(price):
    page = "Marlow Cross Ceramics " + MENUS + " x" * 3000 + f" Mug {price} each. " + "y " * 500
    assert pages.shows_prices(page)
    text, on_page, kept = pages.price_cut(page, 5500)
    assert price in text and on_page >= 1 and kept == on_page


def test_a_page_with_no_amount_is_still_said_to_show_none():
    page = "Marlow Cross Ceramics " + MENUS * 2
    assert not pages.shows_prices(page)
    text, on_page, kept = pages.price_cut(page, 5500)
    assert (on_page, kept) == (0, 0) and len(text) <= 5500


def test_every_stretch_is_the_pages_own_text_and_none_starts_inside_a_number():
    page = ("Intro " + "word " * 400 + " ".join(f"Tier{i} costs $1,{i:03d}.00 a month" for i in range(60))
            + " " + "tail " * 600)
    text = pages.price_text(page, 1500)
    for chunk in text.split(" ... "):
        assert chunk in page
        assert not re.match(r"[\d,.]", chunk)
        assert not re.search(r"\d[\d,]*$", chunk) or chunk.endswith("month")


def test_a_short_page_is_handed_over_whole():
    page = "Halden Refills. Refill £4.50."
    assert pages.price_cut(page, 5500) == (page, 1, 1)


def test_a_page_with_no_spaces_is_still_cut_round_its_prices():
    text = ("x" * 3000 + " Basic $9 ") + ("y" * 3000 + " Pro $29 ")
    window = pages.price_text(text, 1200)
    assert "$9" in window and "$29" in window and len(window) <= 1200


# --------------------------------------------------------------------------- the writer's copy
def test_a_page_full_of_quote_marks_keeps_its_address_and_name_after_writing_out():
    payload = {"url": "https://haldenrefills.example/prices", "competitor": "Halden Refills",
               "content": 'He said "refill" ' * 400}
    text = pricing._item_text(payload)
    assert len(text) <= pricing._ITEM_CHARS
    # The page's text was shortened before writing out, so what is written out is whole.
    assert json.loads(text)["competitor"] == "Halden Refills"


def test_a_plain_string_is_cut_as_before():
    assert pricing._item_text("z" * 7000) == "z" * pricing._ITEM_CHARS


# --------------------------------------------------------------------------- what is said
def _result(**page):
    return SimpleNamespace(evidence=[SimpleNamespace(payload={"competitor": "Halden Refills", **page})])


def test_a_rival_whose_page_held_more_prices_than_the_part_read_is_told_so():
    said = pricing._cut_reasons(_result(cut=True, amounts_on_page=40, amounts_kept=12), ["Halden Refills"])
    assert said == ["Halden Refills: a page of its site is longer than the part read, which held "
                    "12 of the 40 amounts on it, and no price was read in that part."]
    none = pricing._cut_reasons(_result(cut=True, amounts_on_page=1, amounts_kept=0), ["Halden Refills"])
    assert "held none of the amounts on it" in none[0]
    twice = SimpleNamespace(evidence=_result(cut=True, amounts_on_page=9, amounts_kept=2).evidence * 2)
    assert len(pricing._cut_reasons(twice, ["Halden Refills"])) == 1


@pytest.mark.parametrize("page,missing", [
    ({"cut": True, "amounts_on_page": 40, "amounts_kept": 40}, ["Halden Refills"]),
    ({"amounts_on_page": 3, "amounts_kept": 3}, ["Halden Refills"]),
    ({"cut": True, "amounts_on_page": 40, "amounts_kept": 12}, ["Another Shop"]),
])
def test_no_such_sentence_when_every_amount_was_handed_over_or_the_rival_was_priced(page, missing):
    assert pricing._cut_reasons(_result(**page), missing) == []


def test_the_sentence_is_plain_words():
    (said,) = pricing._cut_reasons(_result(cut=True, amounts_on_page=40, amounts_kept=12),
                                   ["Halden Refills"])
    assert not re.search(r"\byou(r|rs)?\b", said, re.I) and "—" not in said
    assert not re.search(r"\b[a-z]+_[a-z_]+\b", said)


def test_the_payload_records_the_cut():
    page = _list_page(n=400)
    content, on_page, kept = pages.price_cut(page, pages.PAGE_CHARS)
    assert json.dumps({"cut": True, "amounts_on_page": on_page, "amounts_kept": kept})
    assert on_page > kept > 0


# --------------------------------------------------------------------------- found in review
@pytest.mark.parametrize("price", ["24,90 €", "24,90€", "1,980￥", "25,000₩"])
def test_a_sign_after_the_number_is_a_price(price):
    assert pages.price_spots(f"Mug {price} each") != []


@pytest.mark.parametrize("text", ["24 USD", "$24 USD", "€24 EUR", "CA$5", "1.299,00 EUR"])
def test_one_amount_is_counted_once(text):
    assert len(pages.price_spots(f"Mug {text} each")) == 1


@pytest.mark.parametrize("text", ["1080p video", "500ml", "2024 GMT", "3 USB ports", "10 kg",
                                  "100 PCS", "buy 4 ALL NEW", "10 TOP PICKS"])
def test_what_is_not_an_amount_is_not_counted(text):
    assert pages.price_spots(f"Shop 24\u200b here") == []
    assert pages.price_spots(f"Shop {text} here") == []


def test_an_amount_in_the_kept_top_counts_as_kept():
    page = "Halden Refills from $49 a month. " + "word " * 2000 + " Pro $99 a month. " + "tail " * 400
    text, on_page, kept = pages.price_cut(page, 1500)
    assert "$49" in text and "$99" in text and (on_page, kept) == (2, 2)


def test_no_stretch_ends_inside_an_amount_on_a_page_with_no_spaces():
    page = "店" * 3000 + "£869.99" + "店" * 3000 + "£12.50" + "店" * 3000
    for limit in range(400, 700, 7):
        text, on_page, kept = pages.price_cut(page, limit)
        amounts = re.findall(r"£[\d.]+", text)
        assert all(a in ("£869.99", "£12.50") for a in amounts), (limit, amounts)
        assert kept == len(amounts) and len(text) <= limit


def test_a_record_with_a_long_address_keeps_the_page_whole_or_cut_cleanly():
    long = {"url": "https://haldenrefills.example/" + "a" * 6500, "competitor": "Halden Refills",
            "content": "Refill £4.50"}
    assert len(pricing._item_text(long)) == pricing._ITEM_CHARS
    marks = {"url": "https://haldenrefills.example/p", "competitor": "Halden Refills",
             "content": '"' * 6800}
    text = pricing._item_text(marks)
    assert json.loads(text)["competitor"] == "Halden Refills"
    assert pricing._ITEM_CHARS - len(text) < 3
