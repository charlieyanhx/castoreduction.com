"""Money is an amount in the business's own currency, known by its standard code and
written as that currency is written where the business is (packs/market_research_next/money.py).
Until 2026-12-08 the engine knew dollars, pounds and, in places, euros: the same made-up
cafe priced sixteen ways gave no price at all for nine of them."""
from __future__ import annotations

import pytest

from packs.market_research_next import money


def test_a_currency_is_known_by_its_standard_code_and_nothing_else():
    assert all(money.known(code) for code in ("USD", "GBP", "EUR", "CAD", "AUD", "INR", "JPY", "CHF", "SEK", "MXN", "ZAR", "BRL"))
    assert money.known("cad") and money.code("cad") == "CAD"
    assert not money.known("XXQ") and not money.known("") and not money.known(None) and not money.known("DOLLARS")
    assert money.code("XXQ") is None


@pytest.mark.parametrize("code,country,written", [
    ("USD", "US", "$"), ("GBP", "GB", "£"), ("EUR", "IE", "€"), ("EUR", "DE", "€"),
    ("CAD", "CA", "$"), ("AUD", "AU", "$"), ("NZD", "NZ", "$"), ("INR", "IN", "₹"), ("JPY", "JP", "¥"),
    ("CHF", "CH", "CHF"), ("SEK", "SE", "kr"), ("ZAR", "ZA", "R"), ("MXN", "MX", "MX$"), ("BRL", "BR", "R$")])
def test_a_currency_is_written_as_it_is_where_the_business_is(code, country, written):
    assert money.sign(code, country) == written


def test_away_from_home_a_dollar_says_whose_it_is():
    # A Canadian's "$" is Canadian dollars to them and to their customers. Read by anyone
    # else, or with no country known, it has to say so.
    assert money.sign("CAD") == "CA$" and money.sign("AUD") == "A$" and money.sign("USD") == "$"
    assert money.sign("CAD", "US") == "CA$"
    assert money.sign("XXQ") == "" and money.sign(None) == ""


def test_each_country_has_its_currency():
    assert [money.of_country(c) for c in ("US", "GB", "CA", "AU", "IN", "IE", "CH", "JP")] == [
        "USD", "GBP", "CAD", "AUD", "INR", "EUR", "CHF", "JPY"]
    assert money.of_country("ZZ") is None and money.of_country(None) is None and money.of_country("gb") == "GBP"


def test_a_written_sign_may_be_one_of_several_currencies():
    assert {"USD", "CAD", "AUD", "NZD"} <= money.could_be("$")
    assert "GBP" in money.could_be("£") and "USD" not in money.could_be("£")
    assert {"SEK", "NOK", "DKK"} <= money.could_be("kr") and money.could_be("₹") == {"INR"}
    assert money.could_be("%") == set()


@pytest.mark.parametrize("amount,sign,shown", [
    (4, "$", "$4"), (4.5, "£", "£4.5"), (1500, "€", "€1,500"), (1234.5, "CA$", "CA$1,234"),
    (1500, "CHF", "CHF 1,500"), (4, "kr", "kr 4"), (0.65, "$", "$0.65"),
    # The rand's sign is its alone, and English in South Africa writes it against the number.
    (1500, "R", "R1,500"), (1500, "ZAR", "R1,500"), (500, "KES", "Ksh500"), (5200, "NGN", "₦5,200"),
    (2000, "SEK", "SEK 2,000"), (9000, "PLN", "PLN 9,000"), (120, "AED", "AED 120")])
def test_an_amount_is_shown_with_its_sign_and_a_sign_made_of_letters_stands_apart(amount, sign, shown):
    assert money.show(amount, sign) == shown


def test_a_figures_unit_gives_up_its_sign_whatever_its_length():
    # Units are written "£ per coffee". The sign was taken to be one character of "$£€".
    assert money.split("£ per coffee") == ("£", "per coffee")
    assert money.split("CHF per coffee") == ("CHF", "per coffee") and money.split("CA$ per month") == ("CA$", "per month")
    assert money.split("kr per visit") == ("kr", "per visit") and money.split("R per year") == ("R", "per year")
    assert money.split("coffees per month") == ("", "coffees per month") and money.split("fraction") == ("", "fraction")
    assert money.split("") == ("", "")


# --- the founder's figures in any currency (quantity.py)
from packs.market_research_next import quantity                                    # noqa: E402
from packs.market_research_next.analysis import economics                          # noqa: E402


def _cafe(sign_of, code, country, tag=None, reach=True):
    """The same cafe, priced as a founder in `country` writes it."""
    w = sign_of
    facts = {"business_model": f"{w(4)} a coffee.", "unit_economics": f"Beans and milk come to {w(1)} a coffee.",
             "fixed_costs": f"Rent {w(1500)} a month."}
    typed = [{"kind": "price", "amount": 4, "currency": tag or code, "per": "coffee", "said": f"{w(4)} a coffee"},
             {"kind": "unit_cost", "amount": 1, "currency": tag or code, "per": "coffee", "said": f"{w(1)} a coffee"},
             {"kind": "fixed_cost", "amount": 1500, "currency": tag or code, "period": "month", "label": "rent",
              "said": f"Rent {w(1500)} a month"}]
    intake = {"facts": facts, "quantities": typed}
    if reach:
        intake["reach"] = {"ways": [{"moves": "customer", "where": "point", "names": ["a town"], "source": "ticked"}],
                           "currency": code, "country": country}
    return {"prep": {"venture": {"attributes": {}, "customer_inputs": {"description": "A cafe.", "intake": intake}}}}


#: The sign the report shows is the one form that says whose currency it is.
WRITTEN = [("USD", "US", "${}", "$"), ("GBP", "GB", "£{}", "£"), ("EUR", "DE", "{} €", "€"), ("EUR", "FR", "{} euros", "€"),
           ("CAD", "CA", "${}", "CA$"), ("AUD", "AU", "A${}", "A$"), ("INR", "IN", "₹{}", "₹"), ("INR", "IN", "Rs {}", "₹"),
           ("JPY", "JP", "¥{}", "¥"), ("CHF", "CH", "CHF {}", "CHF"), ("SEK", "SE", "{} kr", "SEK"), ("ZAR", "ZA", "R{}", "R"),
           ("MXN", "MX", "${} pesos", "MX$")]


@pytest.mark.parametrize("code,country,written,sign", WRITTEN)
def test_the_same_cafe_has_its_price_and_break_even_in_any_currency(code, country, written, sign):
    context = _cafe(written.format, code, country)
    numbers = quantity.founder_numbers(context)
    assert not numbers.refused and numbers.price().currency == code and numbers.price().sign == money.before(code)
    figures = {f["key"]: f for f in economics.figures(context)["figures"]}
    assert figures["price"]["value"] == 4 and figures["price"]["unit"] == f"{sign} per coffee"
    assert figures["break_even_month"]["value"] == 500                       # 1,500 / (4 - 1)
    assert figures["fixed_costs_month"]["unit"] == f"{sign} per month"


def test_a_bare_dollar_is_the_dollar_of_the_business_and_not_always_americas():
    # The reader tagged a Canadian's "$4" as US dollars. It is the business's own currency
    # that says which dollar: the sign the founder wrote can be either.
    context = _cafe("${}".format, "CAD", "CA", tag="USD")
    price = quantity.founder_numbers(context).price()
    assert (price.currency, price.sign) == ("CAD", "CA$")       # and the report says whose dollar
    # A sign that cannot be the business's currency is left as the founder wrote it.
    pounds = _cafe("£{}".format, "CAD", "CA", tag="GBP")
    assert quantity.founder_numbers(pounds).price().currency == "GBP"


def test_a_figure_tagged_with_a_currency_its_own_words_cannot_mean_is_refused():
    wrong = _cafe("£{}".format, "GBP", "GB", tag="USD")
    refused = quantity.founder_numbers(wrong).refused
    assert len(refused) == 3 and "its quote is in" in refused[0]
    unknown = _cafe("${}".format, "USD", "US", tag="XXQ")
    assert "unknown currency" in quantity.founder_numbers(unknown).refused[0]


def test_with_no_record_of_the_business_the_readers_currency_stands():
    context = _cafe("${}".format, "CAD", "CA", tag="USD", reach=False)
    assert quantity.founder_numbers(context).price().currency == "USD"        # nothing says which dollar


def test_a_sign_with_nothing_else_to_go_on_is_the_currency_the_world_means_by_it():
    assert [money.principal(s) for s in ("$", "£", "€", "₹", "¥")] == ["USD", "GBP", "EUR", "INR", "JPY"]
    assert money.principal("kr") is None and money.principal("%") is None      # three crowns: none is "the" one


# --- market sizing in the business's own currency (analysis/sizing.py)
from packs.market_research_next.analysis import sizing                              # noqa: E402


@pytest.mark.parametrize("code,country,written", [("CAD", "CA", "${}"), ("EUR", "DE", "{} €"), ("INR", "IN", "₹{}"),
                                                    ("CHF", "CH", "CHF {}"), ("GBP", "GB", "£{}"), ("USD", "US", "${}")])
def test_the_market_is_sized_in_the_currency_the_business_is_in(code, country, written):
    # Anything that was not pounds was sized in US dollars: a euro business was shown a
    # dollar market, and its own euro figures were dropped as "another currency".
    assert sizing.venture_currency(_cafe(written.format, code, country)) == code


def test_with_no_record_the_founders_own_sign_says_the_currency():
    context = _cafe("€{}".format, "EUR", "IE", reach=False)
    assert sizing.venture_currency(context) == "EUR"
    assert sizing.venture_currency(_cafe("{} coffees".format, "USD", "US", reach=False)) == "USD"   # nothing said


@pytest.mark.parametrize("value,code,shown", [(5_200_000, "CAD", "CA$5.2M"), (5_200_000, "INR", "₹5.2M"),
                                               (1_500, "CHF", "CHF 1.5K"), (950, "EUR", "€950"), (2e9, "USD", "$2B"),
                                               (950, "SEK", "SEK 950")])
def test_a_market_figure_is_shown_with_the_sign_of_its_currency(value, code, shown):
    assert sizing.money(value, code) == shown


def test_a_sourced_figure_is_kept_when_it_is_in_the_business_currency_whatever_that_is():
    spend = {"name": "Household spend on coffee", "kind": "broader_spend", "value": 310.0, "unit": "EUR per household per year",
             "geography": "Germany", "year": 2024, "source_url": "https://www.destatis.de/x", "source_title": "Destatis"}
    kept, why = sizing.read_figure(spend, "EUR")
    assert kept and kept["value"] == 310.0 and why is None
    assert sizing.read_figure(spend, "USD")[0] is None                       # no conversion is made
    francs = {**spend, "unit": "CHF per household per year"}
    assert sizing.read_figure(francs, "CHF")[0] and sizing.read_figure(francs, "EUR")[0] is None


def test_a_price_in_the_founders_words_is_read_in_any_currency_written_before_the_amount():
    assert sizing._price_from("CHF 39 a month", "CHF")[1] == 39
    assert sizing._price_from("₹499 per month", "INR")[1] == 499
    assert sizing._price_from("$39 a month", "CAD")[1] == 39                 # a Canadian's dollar
    assert sizing._price_from("£39 a month", "CAD") == (None, None)          # not the business's currency


# --- an amount as the report prints it
from packs.market_research_next import delivery_check, render                      # noqa: E402
from packs.market_research_next.print import adapter, charts                       # noqa: E402
from treadle.run import Report                                                      # noqa: E402


def test_a_sign_goes_straight_before_the_amount_and_one_made_of_letters_brings_its_space():
    # Thirty-six places print f"{sign}{amount}". The sign is whatever goes directly before
    # the amount, so each of them is right without knowing which currency it has.
    assert [money.before(c) for c in ("USD", "CAD", "CHF", "SEK", "INR")] == ["$", "CA$", "CHF ", "SEK ", "₹"]
    assert money.before(None) == "" and money.before("XXQ") == ""
    assert money.show(1500, "CHF ") == money.show(1500, "CHF") == "CHF 1,500"


@pytest.mark.parametrize("value,unit,shown", [
    (4, "$ per coffee", "$4 per coffee"), (4, "CA$ per coffee", "CA$4 per coffee"), (1500, "CHF per month", "CHF 1,500 per month"),
    (4.5, "₹ per coffee", "₹4.5 per coffee"), (534, "coffees", "534 coffees"), (0.25, "fraction", "25.0%"),
    (2000, "SEK per month", "SEK 2,000 per month"), (12.5, "per week", "12.5 per week"),
    (480, "R per medical", "R480 per medical"), (500, "Ksh per month", "Ksh500 per month")])
def test_a_figure_is_shown_with_its_sign_whatever_the_sign_is(value, unit, shown):
    assert render._amount(value, unit) == shown


@pytest.mark.parametrize("code,country,written,sign", WRITTEN)
def test_the_report_and_its_charts_use_the_sign_on_the_founders_price(code, country, written, sign):
    context = _cafe(written.format, code, country)
    revenue = {"economics": economics.figures(context)["figures"]}
    cur = render._currency(context, revenue)
    assert cur == money.before(code)
    assert charts.fmt_money(1500, cur) == money.show(1500, sign)
    figures = adapter.Figures({f["key"]: f for f in revenue["economics"]}, cur)
    assert figures.unit("price") == "coffee" and figures.unit("fixed_costs_month") == "month"


@pytest.mark.parametrize("country,code,size", [("US", "USD", "letter"), ("CA", "CAD", "letter"), ("MX", "MXN", "letter"),
                                                ("GB", "GBP", "A4"), ("DE", "EUR", "A4"), ("AU", "AUD", "A4"), ("IN", "INR", "A4"),
                                                (None, "USD", "letter"), (None, "GBP", "A4"), (None, None, "A4")])
def test_the_paper_is_the_size_used_where_the_business_is(country, code, size):
    # It was Letter for any "$": an Australian's report was laid out for American paper.
    assert adapter.paper(country, code) == size


def _checked(code, unit, said, text):
    figures = [{"key": "price", "label": "price", "value": 24.0, "unit": unit, "formula": "", "basis": "founder"}]
    result = {"prep": {"venture": {"customer_inputs": {"intake": {"facts": {"business_model": said}}}}},
              "revenue": {"title": "Revenue", "narrative": "", "metrics": {"economics": figures, "years": []}}}
    return [f["code"] for f in delivery_check.check(Report(type="t", result=result, sections=None), text=text)]


def test_the_founders_amount_under_another_currencys_sign_is_flagged_in_any_currency():
    assert "wrong_currency" in _checked("CAD", "CA$ per cut", "$24 a cut", "Hold the £24 price on the board.")
    assert "wrong_currency" in _checked("CHF", "CHF per cut", "CHF 24 a cut", "Hold the $24 price on the board.")
    assert "wrong_currency" in _checked("INR", "₹ per cut", "₹24 a cut", "Hold the $24 price on the board.")


def test_a_shared_sign_or_the_business_own_sign_is_not_another_currency():
    assert "wrong_currency" not in _checked("CAD", "CA$ per cut", "$24 a cut", "Hold the $24 price on the board.")
    assert "wrong_currency" not in _checked("CAD", "CA$ per cut", "$24 a cut", "Hold the CA$24 price on the board.")
    assert "wrong_currency" not in _checked("CHF", "CHF per cut", "CHF 24 a cut", "Hold the CHF 24 price on the board.")
    assert "wrong_currency" not in _checked("INR", "₹ per cut", "₹24 a cut", "Hold the ₹24 price on the board.")


# --- a currency the founder's words do not name is not the reader's to pick
def _priced(said, tag, own, country=None):
    facts = {"business_model": said}
    typed = [{"kind": "price", "amount": 45, "currency": tag, "per": "service", "said": said}]
    intake = {"facts": facts, "quantities": typed}
    if own:
        intake["reach"] = {"ways": [{"moves": "business", "where": "region", "names": ["a valley"], "source": "ticked"}],
                           "currency": own, "country": country}
    context = {"prep": {"venture": {"attributes": {}, "customer_inputs": {"description": "Bike repair.", "intake": intake}}}}
    return quantity.founder_numbers(context).price().currency


@pytest.mark.parametrize("said,tag,own,kept", [
    ("45 a service", "GBP", "NZD", "NZD"),              # a bare number: the reader guessed pounds
    ("45 pounds a service", "GBP", "NZD", "GBP"),       # the founder named them
    ("£45 a service", "GBP", "NZD", "GBP"),
    ("45 dollars a service", "USD", "CAD", "CAD"),      # "dollars" is the business's own dollars
    ("USD 45 a service", "USD", "CAD", "USD"),          # said by its code: left alone
    ("US$45 a service", "USD", "CAD", "USD"),
    ("45 kr a service", "SEK", "NOK", "NOK"),           # a crown is the business's own crown
    ("45 euros a service", "EUR", "CHF", "EUR"),
    ("Rs 45 a service", "INR", "PKR", "PKR"),           # Pakistan's rupee is written Rs too
    ("45 a service", "GBP", None, "GBP"),               # nothing on record: nothing to put in its place
])
def test_a_figure_is_in_the_business_currency_unless_the_founders_words_name_another(said, tag, own, kept):
    assert _priced(said, tag, own) == kept


def test_the_words_that_name_a_currency_are_its_code_its_signs_and_its_name():
    assert money.written_as("45 a service", "GBP") == []
    assert money.written_as("45 pounds a service", "GBP") == ["pounds"]
    assert set(money.written_as("CA$9 a loaf", "CAD")) == {"CA$", "$"}
    assert money.written_as("9 Kr per loaf", "SEK") == [] and money.written_as("9 kr per loaf", "SEK") == ["kr"]
    assert money.written_as("CHF 9 a loaf", "CHF") == ["CHF"]
    assert "CAD" in money.could_mean("dollars") and "CAD" in money.could_mean("$") and money.could_mean("USD") == {"USD"}
    assert money.written_as("a kruller for the road", "SEK") == []          # "kr" inside a word is not a sign


def test_the_review_page_reads_figures_back_in_the_business_currency():
    from packs.market_research_next import quantity_reader

    answers = {"business_model": "45 a service"}
    reading = {"available": True, "quantities": [{"kind": "price", "amount": 45, "currency": "GBP", "per": "service",
                                                  "said": "45 a service"}]}
    assert quantity_reader.payload(answers, "Bike repair.", reading)["lines"][0]["read"].startswith("£45")
    shown = quantity_reader.payload(answers, "Bike repair.", reading, reach={"currency": "NZD", "country": "NZ"})
    assert shown["lines"][0]["read"].startswith("NZ$45")


# --- a word in capitals is not a currency
def test_a_standard_code_counts_in_a_founders_sentence_only_beside_a_number_and_only_if_in_use():
    # "ALL", "TRY" and "TOP" are the codes of the lek, the lira and the pa'anga.
    said = _cafe("{} a coffee, TRY our ALL day menu".format, "USD", "US", reach=False)
    assert sizing.venture_currency(said) == "USD"
    assert sizing._price_from("ALL welcome. $39 a month", "USD")[1] == 39
    assert sizing._price_from("CHF 39 a month", "CHF")[1] == 39 and sizing._price_from("39 CHF a month", "USD") == (None, None)
    assert sizing._currency_of("CHF per household per year") == "CHF"            # in a unit, anywhere
    assert sizing._markers("DEM 39 a month", prose=True) == []                   # the mark is not in use


def test_a_unit_that_is_a_word_is_not_a_currency_code():
    assert delivery_check._ways("cups per day") == set() and delivery_check._ways("all customers") == set()
    assert "$" in delivery_check._ways("USD") and "$" in delivery_check._ways("usd") and "$" in delivery_check._ways("USD per month")
    assert delivery_check._ways("£ per cut") == {"£"} or "GBP" in delivery_check._ways("£ per cut")


def test_the_sign_for_a_cost_check_falls_back_on_the_one_already_in_use():
    from packs.market_research_next.analysis import founder_costs

    assert founder_costs.symbol("a target with no sign", default="£") == "£"
    assert founder_costs.symbol("about €900 a month", default="£") == "€" and founder_costs.symbol("nothing") == "$"
