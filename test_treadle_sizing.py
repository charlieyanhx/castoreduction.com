

def test_a_share_or_money_figure_reads_as_one_in_the_text():
    # 2026-12-01: "fraction of households" printed as 0, "GBP per household" without its sign.
    from packs.market_research_next.analysis.sizing import _shown
    assert _shown({"kind": "other", "value": 0.41, "unit": "fraction of households"}) == "41.0%"
    assert _shown({"kind": "other", "value": 114.4, "unit": "GBP per household per year"}) == "£114"
    assert _shown({"kind": "other", "value": 12.5, "unit": "percent"}) == "12.5%"
    assert _shown({"kind": "customer_count", "value": 4512, "unit": "households"}) == "4,512"


def test_a_price_per_long_seat_unit_is_a_seat_price():
    # 2026-12-01: "per inspector seat" was read as "inspector" and dropped as per item.
    from packs.market_research_next.analysis import sizing
    said = "$45 per team member seat per month, or $450 a year up front."
    ctx = {"prep": {"venture": {"customer_inputs": {"intake": {"facts": {"business_model": said}, "quantities": [
        {"kind": "price", "amount": 45, "currency": "USD", "per": "seat", "period": "month",
         "said": "$45 per team member seat per month", "field": "business_model"},
        {"kind": "price", "amount": 450, "currency": "USD", "per": "seat", "period": "year", "channel": "annual",
         "said": "$450 a year up front", "field": "business_model"}]}}}}}
    assert sizing.priced_per(ctx) == "seat"
    assert not sizing.per_item(sizing.priced_per(ctx))
