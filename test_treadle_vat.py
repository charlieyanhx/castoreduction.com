"""Whether a founder's prices carry VAT, told to the revenue writer as a founder check.

Found 2026-11-18 on unseen briefs: a price quoted "plus VAT" was counted with the VAT in
it, so margin and break-even were overstated; and an all-in price on a target above the
registration threshold was never said to lose a sixth to VAT.
"""
from __future__ import annotations

from packs.market_research_next import quantity_reader as qr
from packs.market_research_next.analysis import vat


def context(quantities=None, **facts):
    """The answers, and the typed records a reader gives for them: the price and the goal
    the threshold is set against are read from these alone (plan item "one reader per figure")."""
    return qr._context(facts, "", quantities)


def price(amount, per, said, **more):
    return {"kind": "price", "amount": amount, "currency": "GBP", "per": per, "said": said,
            "field": "business_model", **more}


def goal(amount, said, period="year"):
    return {"kind": "goal_sales", "amount": amount, "currency": "GBP", "period": period, "said": said,
            "field": "success_target"}


def test_a_price_before_vat_is_named_and_the_vat_is_not_income():
    for said in ("£30 per visit plus VAT.", "£30 a visit + VAT.", "£30 per visit ex VAT.",
                 "£30 per visit, excluding VAT."):
        assert vat.basis(context(business_model=said)) == "excluded", said
        told = vat.checks(context(business_model=said))
        assert len(told) == 1 and "before VAT" in told[0] and "not income" in told[0]


def test_an_all_in_price_above_the_threshold_loses_a_sixth_to_vat():
    facts = context([price(60, "visit", "The average visit is about £60", vat="included"),
                     goal(120000, "£120k turnover in year two")],
                    business_model="The average visit is about £60. Those are the prices people pay, all in.",
                    success_target="£120k turnover in year two.",
                    constraints="I'm not VAT registered yet.")
    assert vat.basis(facts) == "included"
    told = " ".join(vat.checks(facts))
    assert "£90,000" in told and "£120,000" in told
    assert "£100,000" in told and "£20,000" in told
    assert "£50.00" in told


def test_below_the_threshold_nothing_is_said():
    facts = context(business_model="£60 a visit, all in.", success_target="£40,000 in year one.")
    assert vat.checks(facts) == []


def test_a_registered_business_with_vat_in_its_prices_is_told_the_net():
    facts = context([price(48, "class", "£48 per class including VAT", vat="included")],
                    business_model="£48 per class including VAT.",
                    constraints="We are VAT registered.")
    told = " ".join(vat.checks(facts))
    assert "a sixth" in told and "£40.00" in told


def test_vat_is_a_uk_rule_and_dollar_prices_are_left_alone():
    facts = context(business_model="$60 a visit, all in.", success_target="$500,000 a year.")
    assert vat.checks(facts) == []


def test_all_in_one_is_not_a_price_basis():
    assert vat.basis(context(business_model="An all-in-one app for £5 a month.")) is None


# --- review 2026-11-18
def test_a_negated_registration_is_not_registered():
    for said in ("We aren't VAT registered yet.", "I haven't registered for VAT.",
                 "Not VAT registered."):
        assert vat.registered(context(constraints=said)) is False, said


def test_other_ways_of_saying_before_vat():
    for said in ("£50 not including VAT.", "Prices exclude VAT.", "£50, VAT-exclusive."):
        assert vat.basis(context(business_model=said)) == "excluded", said


def test_all_in_as_an_idiom_is_not_a_price_basis():
    assert vat.basis(context(business_model="£20 a box. We go all in on quality.")) is None


def test_a_price_followed_by_all_in_is_included():
    assert vat.basis(context(business_model="£60 a visit, all in.")) == "included"


# --- 2026-11-18 re-run: the writer kept the price with VAT in its yearly rows
def test_a_yearly_price_with_vat_added_is_found():
    facts = context(business_model="£4 per item per month plus VAT. A typical client takes about 35.")
    assert vat.inflated(168, facts)            # (4 x 35) x 1.2
    assert not vat.inflated(140, facts)
    assert not vat.inflated(168, context(business_model="£4 per item, all in. About 35 each."))


def test_a_gross_amount_the_founder_also_states_is_still_found():
    facts = context(business_model="£4 per item per month plus VAT. A typical client takes about 35.",
                    unit_economics="Average client pays £168 a month.")
    assert vat.inflated(168, facts) and not vat.inflated(140, facts)


# --- 2026-11-18 second re-run: £168 stated by the founder, then used as £2,016 a year
_GROSS = context(business_model="£4 per item per month plus VAT. A typical client takes about 35.",
                 unit_economics="Average client pays £168 a month.")


def test_an_amount_the_founder_gives_with_vat_in_it_is_named_with_its_net():
    told = " ".join(vat.checks(_GROSS))
    assert "£168" in told and "£140" in told


def test_a_yearly_figure_with_vat_in_it_is_found_too():
    assert vat.inflated(2016, _GROSS) and not vat.inflated(1680, _GROSS)


# --- 2026-11-19 journey check: a refill shop's £178,850 a year said nothing of VAT
def test_a_uk_venture_above_the_threshold_with_no_price_basis_is_told():
    facts = context([price(14, "basket", "The average basket is about £14"),
                     goal(130000, "maybe £130k in the first year")],
                    business_model="Pay per item. The average basket is about £14.",
                    unit_economics="Stock costs about half, so a £14 basket costs about £7.",
                    success_target="About 35 sales a day, so maybe £130k in the first year.")
    told = " ".join(vat.checks(facts))
    assert "£90,000" in told and "If the prices are what customers pay" in told


def test_below_the_threshold_with_no_basis_nothing_is_said():
    facts = context(business_model="Pay per item, about £14.", success_target="£40k in year one.")
    assert vat.checks(facts) == []


# --- shapes found against fresh briefs (2026-12-01)
def test_a_stale_threshold_the_founder_gives_is_corrected():
    facts = context(business_model="£40 a session, VAT included.",
                    constraints="Not VAT registered yet, the VAT limit is £85k I think.")
    told = vat.checks(facts)
    assert any("£85,000" in t and "£90,000" in t for t in told)
    assert not any("£85,000" in t for t in vat.checks(context(
        constraints="Not VAT registered; the threshold is £90,000.")))


def test_a_monthly_sales_target_is_set_against_the_yearly_threshold():
    # "£9k a month" was dropped as a target, so the threshold went unmentioned.
    facts = context([price(40, "session", "£40 a session, VAT included", vat="included"),
                     goal(9000, "£9k a month coming in by year two", period="month")],
                    business_model="£40 a session, VAT included.",
                    success_target="£9k a month coming in by year two.")
    assert any("£108,000" in t and "£90,000" in t for t in vat.checks(facts))


def test_a_price_said_to_be_what_the_customer_pays_includes_vat():
    assert vat.basis(context(business_model="£18 a wash, that's the price on the sign and what the customer pays.")) == "included"
    assert vat.basis(context(business_model="£18 a wash.")) is None
