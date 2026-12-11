"""Step 8 part 4: lifetime value from the founder's typed churn and cost to win a customer
(2026-12-11). Cases from a pre-review of what the old word-pattern reader got wrong in
silence. Every business here is made up."""
from __future__ import annotations

import pytest

from packs.market_research_next.analysis import economics
from packs.market_research_next.quantity import accepted

SAID = "Recipe boxes at £20 a month. Each box costs me £5."
BASE = [
    {"kind": "price", "amount": 20, "currency": "GBP", "per": "box", "period": "month", "said": "£20 a month"},
    {"kind": "unit_cost", "amount": 5, "currency": "GBP", "per": "box", "said": "Each box costs me £5"},
]


def context(said, quantities):
    return {"prep": {"venture": {"customer_inputs": {"description": said, "intake": {
        "facts": {}, "quantities": quantities}}}}}


def figs(more_said, extra):
    ctx = context(SAID + " " + more_said, BASE + extra)
    return {f["key"]: f for f in economics.figures(ctx)["figures"]}


def churn(share, quote, period="month", kind="churn"):
    return {"kind": kind, "share": share, "period": period, "said": quote}


def test_a_monthly_churn_gives_a_lifetime_and_its_margin_undiscounted():
    out = figs("We lose about 5% a month.", [churn(0.05, "We lose about 5% a month")])
    assert out["churn"]["value"] == 0.05
    assert out["lifetime_periods"]["value"] == pytest.approx(20)
    assert out["lifetime_margin"]["value"] == pytest.approx(300)            # £15 a month for 20 months
    assert "undiscounted" in out["lifetime_margin"]["label"] and "Gupta" in out["lifetime_margin"]["formula"]


def test_retention_said_is_turned_into_churn_by_code():
    out = figs("95% renew each month.", [churn(0.95, "95% renew each month", kind="retention")])
    assert out["churn"]["value"] == pytest.approx(0.05) and out["churn"]["formula"] == "1 - the share said to stay"
    assert out["lifetime_margin"]["value"] == pytest.approx(300)


def test_an_annual_churn_beside_a_monthly_price_is_shown_and_no_lifetime_is_worked_out():
    out = figs("Annual churn is around 20% a year.", [churn(0.2, "Annual churn is around 20% a year", period="year")])
    assert out["churn"]["value"] == 0.2 and "year" in out["churn"]["label"]
    assert "lifetime_margin" not in out and "lifetime_periods" not in out


def test_a_churn_with_no_period_in_its_own_words_is_refused_so_it_is_asked():
    kept, _, refused = accepted([churn(0.06, "Churn is about 6%")], "£20 a month. Churn is about 6%.")
    assert not kept and refused[0].startswith("churn with no one period")
    # A period borrowed from the price beside it is not the churn's.
    kept, _, refused = accepted([churn(0.06, "£20 a month and churn is about 6%")], "£20 a month and churn is about 6%.")
    assert not kept and refused[0].startswith("churn with no one period")


def test_a_per_use_price_shows_no_lifetime():
    said = "£20 a class. Each class costs me £5. We lose about 5% a month."
    ctx = context(said, [{"kind": "price", "amount": 20, "currency": "GBP", "per": "class", "said": "£20 a class"},
                         {"kind": "unit_cost", "amount": 5, "currency": "GBP", "per": "class", "said": "Each class costs me £5"},
                         churn(0.05, "We lose about 5% a month")])
    out = {f["key"]: f for f in economics.figures(ctx)["figures"]}
    assert "lifetime_margin" not in out


def test_a_yearly_subscription_uses_the_margin_of_a_year():
    said = "£240 a year. Each subscription costs me £60 a year. We lose 20% a year."
    ctx = context(said, [{"kind": "price", "amount": 240, "currency": "GBP", "per": "subscription", "period": "year", "said": "£240 a year"},
                         {"kind": "unit_cost", "amount": 60, "currency": "GBP", "per": "subscription", "said": "Each subscription costs me £60 a year"},
                         churn(0.2, "We lose 20% a year", period="year")])
    out = {f["key"]: f for f in economics.figures(ctx)["figures"]}
    # The margin is stated by the month (£15); a year of it is £180, over 20% lost a year.
    assert out["unit_margin"]["value"] == 15 and out["lifetime_margin"]["value"] == pytest.approx(900)
    assert out["lifetime_periods"]["value"] == pytest.approx(5) and out["lifetime_periods"]["unit"] == "years"


def test_the_cost_to_win_a_customer_and_its_payback():
    acq = {"kind": "acquisition_cost", "amount": 30, "currency": "GBP", "said": "it costs me £30 in ads to get a customer"}
    out = figs("We lose about 5% a month. It costs me £30 in ads to get a customer.",
               [churn(0.05, "We lose about 5% a month"), acq])
    assert out["acquisition_cost"]["value"] == 30 and out["acquisition_payback"]["value"] == 2
    assert out["lifetime_margin_less_acquisition"]["value"] == pytest.approx(270)


def test_a_cost_to_win_in_another_currency_is_shown_and_not_set_against_the_margin():
    acq = {"kind": "acquisition_cost", "amount": 45, "currency": "USD", "said": "CAC $45"}
    out = figs("CAC $45.", [acq])
    assert out["acquisition_cost"]["value"] == 45 and "acquisition_payback" not in out


def test_a_running_ad_spend_and_a_count_are_not_divided_by_code():
    acq = {"kind": "acquisition_cost", "amount": 600, "currency": "GBP",
           "said": "£600 a month on ads for about 20 new customers"}
    kept, _, refused = accepted([acq], "I spend £600 a month on ads for about 20 new customers.")
    assert not kept and refused[0].startswith("acquisition_cost said with a period")


def test_a_refused_churn_is_asked_on_the_review_page():
    from packs.market_research_next import quantity_reader as qr
    from packs.market_research_next.quantity import founder_numbers

    answers = {"business_model": "Recipe boxes at £20 a month.", "constraints": "Churn is about 6%."}
    numbers = founder_numbers(context(SAID, BASE))
    asked = qr.questions(answers, SAID, numbers, refused=["churn with no one period in its own words: 'Churn is about 6%'"])
    assert [q["key"] for q in asked if q["key"] == "churn"] == ["churn"]


def test_nothing_said_of_churn_asks_nothing_and_shows_nothing():
    out = figs("", [])
    assert "churn" not in out and "lifetime_margin" not in out


# --- the review of 2026-12-11
def test_a_price_per_seat_of_a_bigger_customer_shows_no_lifetime():
    said = "£39 per practitioner per month. A typical clinic has 6 practitioners. We lose 2% of clinics a month."
    ctx = context(said, [{"kind": "price", "amount": 39, "currency": "GBP", "per": "practitioner", "period": "month",
                          "said": "£39 per practitioner per month"},
                         {"ratio": True, "amount": 6, "unit": "practitioner", "per": "clinic", "said": "A typical clinic has 6 practitioners"},
                         churn(0.02, "We lose 2% of clinics a month")])
    out = {f["key"]: f for f in economics.figures(ctx)["figures"]}
    assert out["churn"]["value"] == 0.02 and "lifetime_margin" not in out


def test_ordinary_phrasings_of_the_founders_own_churn_are_kept():
    # No word list second-guesses them (two reviews: one refused "on average" and "over a
    # month", and refused the founder's answer in the same words again and again).
    for words in ("On average 4% leave each month", "We lose about 5% of members over a month",
                  "Roughly 5% of subscribers drop off every month"):
        share = float(words.split("%")[0].split()[-1]) / 100
        kept, _, refused = accepted([churn(share, words)], words + ".")
        assert [q.share for q in kept] == [share] and not refused, words


def test_a_share_is_matched_exactly():
    kept, _, _ = accepted([churn(0.01, "We lose 0.5% a month")], "We lose 0.5% a month.")
    assert not kept


def test_two_different_churns_give_no_lifetime_and_ask_which():
    from packs.market_research_next import quantity_reader as qr
    from packs.market_research_next.quantity import founder_numbers

    extra = [churn(0.05, "We lose 5% a month"), churn(0.12, "In winter we lose 12% a month")]
    out = figs("We lose 5% a month. In winter we lose 12% a month.", extra)
    assert "lifetime_margin" not in out
    said = SAID + " We lose 5% a month. In winter we lose 12% a month."
    numbers = founder_numbers(context(said, BASE + extra))
    assert "churn" in [q["key"] for q in qr.questions({}, said, numbers)]


def test_a_cost_to_win_beside_another_figure_is_asked_and_one_amount_is_shown_back():
    from packs.market_research_next.quantity import founder_numbers, readback

    kept, _, refused = accepted([{"kind": "acquisition_cost", "amount": 600, "currency": "GBP",
                                  "said": "£600 on ads got me 20 customers"}], "£600 on ads got me 20 customers.")
    assert not kept and refused
    acq = {"kind": "acquisition_cost", "amount": 30, "currency": "GBP", "said": "about £30 a lead"}
    ctx = context(SAID + " We pay about £30 a lead.", BASE + [acq])
    lines = {l["what"]: l for l in readback(founder_numbers(ctx))}
    assert lines["Cost to win a customer"]["read"] == "£30 for each new customer won"
    assert lines["Cost to win a customer"]["said"] == "about £30 a lead"      # the founder sees the words


def test_a_third_is_a_share_and_half_a_point_is_not_one_point():
    kept, _, _ = accepted([churn(0.33, "We lose a third each year", period="year")], "We lose a third each year.")
    assert [q.share for q in kept] == [0.33]
    kept, _, _ = accepted([churn(0.01, "We lose 0.5% a month")], "We lose 0.5% a month.")
    assert not kept


def test_no_vat_is_taken_off_where_the_business_charges_none():
    said = "£24 a box a month, what customers pay, all in. Each box costs me £6. We are not VAT registered."
    ctx = context(said + " We lose 5% a month.",
                  [{"kind": "price", "amount": 24, "currency": "GBP", "per": "box", "period": "month", "vat": "included",
                    "said": "£24 a box a month"},
                   {"kind": "unit_cost", "amount": 6, "currency": "GBP", "per": "box", "said": "Each box costs me £6"},
                   churn(0.05, "We lose 5% a month")])
    out = {f["key"]: f for f in economics.figures(ctx)["figures"]}
    assert out["lifetime_margin"]["value"] == pytest.approx(360)


def test_a_price_per_part_of_a_customer_says_why_no_lifetime_is_shown():
    from packs.market_research_next.analysis import founder_costs

    said = "£24 a box a month. 50 boxes make a pallet. We lose 5% a month."
    ctx = context(said, [{"kind": "price", "amount": 24, "currency": "GBP", "per": "box", "period": "month", "said": "£24 a box a month"},
                         {"ratio": True, "amount": 50, "unit": "box", "per": "pallet", "said": "50 boxes make a pallet"},
                         churn(0.05, "We lose 5% a month")])
    assert any("No customer lifetime is worked out" in t for t in founder_costs.checks(ctx))


def test_i_dont_know_yet_stops_the_lifetime():
    from packs.market_research_next.quantity import ANSWER_PREFIX

    ctx = context(SAID + " We lose about 5% a month.", BASE + [churn(0.05, "We lose about 5% a month")])
    ctx["prep"]["venture"]["customer_inputs"]["intake"]["facts"] = {ANSWER_PREFIX + "churn": "I don't know yet"}
    out = {f["key"]: f for f in economics.figures(ctx)["figures"]}
    assert "lifetime_margin" not in out and "churn" not in out


def test_the_review_page_says_both_sides_of_the_share():
    from packs.market_research_next.quantity import founder_numbers, readback

    ctx = context(SAID + " 95% renew each month.", BASE + [churn(0.95, "95% renew each month")])
    lines = {l["what"]: l for l in readback(founder_numbers(ctx))}
    assert lines["Customers lost each month"]["read"] == "95% lost each month, 5% stay"
