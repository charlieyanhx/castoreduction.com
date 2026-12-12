"""The amount a phrase says (packs/market_research_next/said_amount.py): one recogniser for
digits, number words, scale words and money said in pounds and pence, which the check that
a reader's amount is in the founder's own words rests on. Found by the line set on
2026-12-09: "two hundred quid", "one pound fifty", "fifteen hundred pounds" and "4.5 lakh"
were read rightly by the reader and refused by code that knew digits and single words."""
import pytest

from packs.market_research_next import said_amount
from packs.market_research_next.quantity import accepted
from packs.market_research_next.said_amount import numbers_in


def said(text):
    return sorted(numbers_in(text))


@pytest.mark.parametrize("text, want", [
    # as before: digits, a "k", cents, a percentage, one word
    ("goal about £6k", [6000]), ("label 45 cents a jar", [0.45]), ("the card reader takes 2.5%", [0.025]),
    ("five days a week", [5]), ("turnover of £1.2m", [1_200_000]), ("1,200 a month", [1200]),
    ("a dozen friends", [12]), ("half the time", [0.5]), ("a quarter of them", [0.25]), ("65p a cup", [0.65]),
    ("about 9.5 k a year", [9500]), ("3 million people", [3_000_000]), ("a hundred people", [100]),
    ("a thousand a month", [1000]), ("3 per cent", [0.03]), ("80 hires a day", [80]),
    # number words put together as they are said
    ("two hundred quid a month", [200]), ("fifteen hundred pounds a month in sales", [1500]),
    ("twenty-five a head", [25]), ("twenty five hundred a year", [2500]),
    ("one thousand two hundred and fifty", [1250]), ("a hundred and twenty a week", [120]),
    ("forty pounds a month", [40]), ("three million", [3_000_000]), ("two dozen eggs", [24]),
    ("nine hundred and ninety-nine", [999]), ("seventeen", [17]),
    # a scale said after digits
    ("₹4.5 lakh a month in sales", [450_000]), ("3 crore a year", [30_000_000]), ("1.5 lakhs", [150_000]),
    ("2 thousand a month", [2000]), ("150 thousand", [150_000]), ("15 hundred", [1500]), ("2 lacs", [200_000]),
    ("a lakh a month", [100_000]),
    # pence and percentages said in words
    ("sixty five cents a cup", [0.65]), ("fifty pence", [0.5]), ("ten percent", [0.1]),
    # money said in pounds and pence
    ("the jar and label cost about one pound fifty", [1.5]), ("two pounds fifty each", [2.5]),
    ("one pound fifty a jar", [1.5]), ("five dollars and twenty five cents", [5.25]),
    ("three euros twenty", [3.2]), ("a tenner, well ten quid fifty", [10.0, 10.5]), ("a pound fifty a jar", [1.5]),
    ("1 pound 14 p", [1.14]), ("5 pounds 20 per kilo", [5.2]),
    # a fraction with what it is a fraction of
    ("half a million pounds", [500_000]), ("a quarter of a million", [250_000]),
    ("one and a half million", [1_500_000]), ("two and a half thousand", [2500]), ("half a dozen", [6]),
    ("two and a half hours", [2.5]), ("a half", [0.5]),
    # what a machine makes of 2.3 times a hundred thousand is not what was said
    ("2.3 lakh", [230_000]), ("4.1 million", [4_100_000]),
])
def test_what_a_phrase_says(text, want):
    assert said(text) == pytest.approx(want)


@pytest.mark.parametrize("text, want", [
    # two numbers side by side stay two numbers
    ("one two-hour session", [1, 2]), ("five days, six hours", [5, 6]), ("nine to five", [5, 9]),
    ("12 five-litre tubs", [5, 12]), ("ten twenty-pound boxes", [10, 20]),
    ("rent two hundred and insurance forty", [40, 200]),
    # a number that counts the next thing is not the pence of the one before
    ("twelve pounds fifty jars a week", [12, 50]), ("ten pounds and twenty for the van", [10, 20]),
    ("5 pounds 3 ounces", [3, 5]), ("2 pounds 50 grams", [2, 50]),
    # pence unnamed are two figures, as they are said: "ten pounds 5" is not ten pounds and five pence
    ("ten pounds 5", [5, 10]), ("one pound five", [1, 5]),
    # "or" and "to" begin another price, not the pence of this one
    ("10 pounds 20 or 30", [10, 20, 30]), ("10 dollars 20 to 30 a week", [10, 20, 30]),
    ("I charge 8 dollars 50 on average", [8, 50]),
    # an ordinary word that is also some currency's name is not money here
    ("we ship 100 units 20 a day", [20, 100]), ("the 10 won 20", [10, 20]), ("about 5 real 20", [5, 20]),
    ("3 marks 15", [3, 15]),
    # a superscript is a digit to Python and no number: "m²" broke the reading (review, 2026-12-09)
    ("a 50m² shop", [50]), ("x³ and ½ and ٣", []),
    # a word inside a word is not a number, and neither is a scale or "a" on its own
    ("someone often sends money", []), ("hundreds of them, thousands even", []), ("a week", []),
    ("3kg of flour at 5pm", [3, 5]), ("a m of rope", []),
    # "m" is a million only against money
    ("12m of fence", [12]), ("£12m of sales", [12_000_000]),
    # only the amount meant: a pence figure is not also its bare digits
    ("65 cents", [0.65]), ("p. 65 p.a.", [65]),
])
def test_what_a_phrase_does_not_say(text, want):
    assert said(text) == pytest.approx(want)


def test_money_said_in_words_is_accepted_as_the_readers_amount():
    words = {"unit_economics": "The jar and label cost about one pound fifty.",
             "fixed_costs": "Pitch fees come to about two hundred quid a month. Van insurance is forty pounds a month.",
             "success_target": "Fifteen hundred pounds a month in sales would do me."}
    kept, _, refused = accepted([
        {"kind": "unit_cost", "amount": 1.5, "currency": "GBP", "per": "jar", "said": "The jar and label cost about one pound fifty"},
        {"kind": "fixed_cost", "amount": 200, "currency": "GBP", "period": "month", "said": "Pitch fees come to about two hundred quid a month"},
        {"kind": "fixed_cost", "amount": 40, "currency": "GBP", "period": "month", "said": "Van insurance is forty pounds a month"},
        {"kind": "goal_sales", "amount": 1500, "currency": "GBP", "period": "month", "said": "Fifteen hundred pounds a month in sales"}],
        words)
    assert not refused and sorted(q.amount for q in kept) == [1.5, 40, 200, 1500]


def test_a_figure_in_lakh_is_accepted_and_one_that_is_not_what_was_said_is_still_refused():
    words = {"success_target": "₹4.5 lakh a month in sales."}
    goal = {"kind": "goal_sales", "currency": "INR", "period": "month", "said": "₹4.5 lakh a month in sales"}
    kept, _, refused = accepted([{**goal, "amount": 450_000}], words)
    assert not refused and kept[0].amount == 450_000
    for wrong in (4.5, 4, 45_000, 4_500_000):
        kept, _, refused = accepted([{**goal, "amount": wrong}], words)
        assert not kept and "not in its quote" in refused[0], wrong
    # A reader that takes the pounds and drops the pence is refused, as one that takes "65 cents" for 65 is.
    kept, _, refused = accepted([{"kind": "unit_cost", "amount": 1, "currency": "GBP", "per": "jar", "said": "one pound fifty"}],
                                {"unit_economics": "one pound fifty"})
    assert not kept and "not in its quote" in refused[0]


def test_a_range_said_in_words_is_not_a_figure_and_neither_end_is_taken():
    words = {"business_model": "Two hundred to three hundred pounds a job, depending.",
             "fixed_costs": "Rent is 8 to 10 thousand a year. The van is £300 a month for 2 to 3 years."}
    kept, _, refused = accepted([
        {"kind": "price", "amount": 300, "currency": "GBP", "per": "job", "said": "Two hundred to three hundred pounds a job"},
        {"kind": "price", "amount": 200, "currency": "GBP", "per": "job", "said": "Two hundred to three hundred pounds a job"},
        {"kind": "fixed_cost", "amount": 10_000, "currency": "GBP", "period": "year", "said": "Rent is 8 to 10 thousand a year"},
        # A range of something else beside the amount does not make the amount a range.
        {"kind": "fixed_cost", "amount": 300, "currency": "GBP", "period": "month", "said": "The van is £300 a month for 2 to 3 years"}],
        words)
    assert [q.amount for q in kept] == [300] and kept[0].kind == "fixed_cost"
    assert len(refused) == 3
    assert said_amount.ranges("£800 to £1,000, or 8-10, or ten to about twenty thousand") == [
        (800, 1000, 0, 14), (8, 10, 19, 23), (10, 20_000, 28, 56)]         # a range starts at its mark of money
    assert said_amount.ranges("open 10am-4pm, twenty-five a head, 5 for 2 to three") == [(2, 3, 41, 51)]


def test_whatever_is_typed_it_never_raises():
    for odd in ("", None, "²", "m²", "１２３", "1,,,2", "..5", "a an and - -", "half of a", "and a half", "£", "9" * 400,
                "one hundred and", "twenty -", "a quarter of", "10 pounds and", "\u200b5\u00a0k", "5\u00a0k"):
        assert isinstance(numbers_in(odd), set), odd
    assert numbers_in("5\u00a0k") == {5000}


@pytest.mark.parametrize("said, amount, of", [
    ("₹4.5 lakh a month in sales", 4.5, "lakh"), ("4.5 lakh a month in sales", 4.5, "lakh"),
    ("2 crore by 2030", 2, "crore"), ("15 hundred a month", 15, "hundred")])
def test_a_scale_word_is_never_the_thing_a_count_is_of(said, amount, of):
    # "4.5 lakh a month in sales" was read as a goal of 4 customers (the line set, 2026-12-09).
    # One reader: a typed count of a scale word is refused at the gate, since the words
    # say another amount (the wording reader's check, revenue_plan._customers, is gone).
    kept, _, refused = accepted([{"kind": "goal_count", "amount": amount, "of": of, "said": said,
                                  "field": "success_target"}], {"success_target": said})
    assert kept == [] and len(refused) == 1


def test_a_count_of_a_thing_is_kept_and_scale_words_are_known():
    said = "300 paying instructors by the end of next year"
    kept, _, _ = accepted([{"kind": "goal_count", "amount": 300, "of": "instructor", "said": said,
                            "field": "success_target"}], {"success_target": said})
    assert [(q.amount, q.of) for q in kept] == [(300, "instructor")]
    assert said_amount.SCALE_WORDS >= {"hundred", "thousand", "lakh", "lakhs", "crore", "million", "dozen"}
