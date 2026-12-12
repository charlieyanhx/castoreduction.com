"""One plain form for a founder's figures: the patterns read it, the founder is quoted as typed."""
import pytest

from packs.market_research_next import day_names, delivery_check, plain, quantity_reader
from packs.market_research_next.analysis import base


@pytest.mark.parametrize("said, read", [
    ("forty weeks a year", "40 weeks a year"),
    ("a hundred and twenty customers by the end of next year", "120 customers by the end of next year"),
    ("twelve hundred a month rent", "1200 a month rent"),
    ("2.5 lakh a month", "250000 a month"),
    ("one pound fifty a pint", "£1.50 a pint"),
    ("three hundred pounds a session", "£300 a session"),
    ("GBP 250 per month", "£250 a month"),
    ("250 pounds monthly", "£250 a month"),
    ("£ 250 each month", "£250 a month"),
    ("£250/month", "£250 a month"),
    ("£900 pcm rent, £400 pw wages, 30k pa", "£900 a month rent, £400 a week wages, 30000 a year"),
    ("£30,000 per annum in sales", "£30,000 a year in sales"),
    ("20 clients weekly", "20 clients a week"),
    ("Dienstag bis Samstag", "Tuesday bis Saturday"),
    ("abierto de lunes a sábado", "abierto de Monday a Saturday"),
])
def test_what_is_said_another_way_is_put_one_way(said, read):
    assert plain.plain(said, "GBP") == read
    assert plain.plain(read, "GBP") == read                   # and a plain text is left as it is


@pytest.mark.parametrize("said", [
    "no one pays yet", "second-hand, one-off jobs",          # "one" alone is not a number
    "We trade at Seven Sisters Road market",                 # a name
    "15% of each booking", "half day £150 full day £260",    # a share, and a part of nothing counted
    "AED 120 per session", "R350 per session",               # money this form has no one sign for
    "65 cents a cup",                                        # cents of a currency not counted in cents
    "open 9am to 5pm, 6 dogs a day", "Rent £900 a month. Monthly insurance £25.",
    "A year ago I paid £5 a month", "£1,200.50 and 12 a day", "$89 a month per home.", "£18ph",
])
def test_what_is_not_the_same_thing_said_another_way_is_left(said):
    assert plain.plain(said, "GBP") == said


def test_cents_are_of_a_currency_counted_in_cents():
    assert plain.plain("65 cents a cup", "USD") == "$0.65 a cup"
    assert plain.plain("65 cents a cup", None) == "65 cents a cup"


def _context(**answers):
    return {"prep": {"venture": {"customer_inputs": {"description": "", "intake": {"facts": answers}}}}}


def test_only_the_answers_read_for_a_figure_are_restated():
    ctx = _context(geography="Seven streets round Forty Hill, within five miles", named_competitors="Two Guys Pizza",
                   business_model="twelve pounds a head", number_answer_price="it is twelve pounds per head")
    read = base.intake_facts(ctx)
    assert read["geography"] == "Seven streets round Forty Hill, within five miles"
    assert read["named_competitors"] == "Two Guys Pizza"
    assert read["business_model"] == "£12 a head" and read["number_answer_price"] == "it is £12 per head"
    # The founder's own words are kept beside it, for the typed reader and for anything quoted.
    assert base.founder_words(ctx)["business_model"] == "twelve pounds a head"


def test_weeks_and_rates_said_in_words_are_read_and_checked():
    # The weeks check moved to day_names; the figures are the typed reading of the words,
    # each quote checked against the founder's own spelling of the numbers.
    assert day_names.weeks_a_year_said(plain.plain("we work forty-six weeks a year")) == 46
    answers = {"business_model": "Twelve pounds a cut.",
               "service_capacity": "Fifteen cuts a day, five days a week, forty-six weeks every year."}
    ctx = quantity_reader._context(answers, "", [
        {"kind": "price", "amount": 12, "currency": "GBP", "per": "cut", "said": "Twelve pounds a cut",
         "field": "business_model"},
        {"kind": "capacity", "amount": 15, "of": "cut", "period": "day", "days_a_week": 5, "weeks_a_year": 46,
         "said": "Fifteen cuts a day, five days a week, forty-six weeks every year", "field": "service_capacity"}])
    figures = quantity_reader._figures(ctx)
    assert figures["price"] == (12.0, "cut", "£")
    assert figures["capacity"] == 15 * 5 * 46


def test_an_answer_wholly_in_words_holds_a_figure_for_the_delivery_check():
    # Each was "no figure in the answer", so no finding said it could not be read (review, 2026-12-09).
    held = delivery_check._HOLDS_A_FIGURE
    assert held["price"].search(plain.plain("I charge three hundred pounds a session"))
    assert held["capacity"].search(plain.plain("we can do twelve clients a day"))
    assert held["goal"].search(plain.plain("a hundred and twenty customers"))
    assert not held["price"].search(plain.plain("A twelve-week coaching programme"))


def test_the_founder_is_shown_their_own_words_when_an_answer_cannot_be_read():
    result = _context(business_model="Eighty pounds for the first hour then it depends")
    result["status"] = "complete"
    findings = delivery_check.coverage(result, {}, [])
    said = [f for f in findings if "price answer" in str(f)]
    assert said and "Eighty pounds for the first hour" in str(said[0]) and "£80" not in str(said[0])
