# Typed quantities: reading the founder's numbers once

Written 2026-12-03. Branch `fix/report-errors-1201` (uncommitted at the time of writing).

## Why

A review of eight reports on 2026-12-02 (`out/review-1202/`) traced most critical errors to
one cause: the calculator reads each founder answer by its wording, with no typed model of
what is sold, per what, how often, and no conversion between units. A phrasing no pattern
knows drops that business silently to a different path:

| Founder's words | What happened |
|---|---|
| "£32 a day per dog" | no price, margin or break-even in the report |
| "one batch is 48 jars ... 3 batches a week" | no capacity; years 2 and 3 at 137% and 206% of it |
| "$39 per therapist seat per month" and "5 seats a clinic", goal "60 clinics" | revenue rows priced one clinic as one seat: five times too low |
| "maybe 200 inspectors before we need to hire" | the 300 goal never compared with it |
| "before I pay myself" | the "before any pay for the founder" label inverted |

The five modules that read answers hold 106 patterns, patched on 29 dates; each fix adds a
phrasing and fresh briefs bring new ones.

## The plan and where each step stands

1. **Delivery check** (`packs/market_research_next/delivery_check.py`): done. Plain code at the
   end of every run: unread answers, revenue rows in another unit than the price, years past
   capacity, figures restated with another value, a founder's amount in another currency, a
   wrong VAT threshold, engine words on the page. Critical findings lead page one's "Figures to
   check"; all founder-facing ones go in a disclosure; all are kept in
   `execution["delivery_check"]`. On 29 stored reports it raised 39 founder-facing findings,
   every one checked real.
2. **The type** (`packs/market_research_next/quantity.py`): done. `Quantity`, `Ratio`, `Units`,
   `accepted()` (the quote check), `founder_numbers(context)`, `SCHEMA`, `readback()`.
3. **Read once, at the survey**: NOT DONE. See below.
4. **Show it back on the review page**: text done (`quantity.readback`); the screen is not built.
5. **Calculator uses typed values first**: done for price, cost of one sale, fixed costs
   (with unpriced items named), capacity (through ratios), goals (sales, pay, customer count),
   VAT basis, subscription price and unit, a second channel's price, and a stated ceiling on
   customers. Every reader falls back to the words when the record has no quantities, so
   nothing changes until step 3 fills them.
6. **Measure for free**: the delivery check is the measure; a frozen set of founder answers
   with their expected quantities is still to write.

## Step 3: what it must do

The survey already calls a model to read the founder's description (intake.py). Extend that
call, or add one after the last survey page, so the survey record gains
`intake["quantities"]`: a list of objects matching `quantity.SCHEMA`.

Rules the extractor must follow (and `accepted()` enforces the first two):

- `said` is copied exactly from the founder's answers, with the number in it. A paraphrase
  or a computed amount is refused. A founder's own worked total ("so like 120 a month") is
  their words and is fine.
- One object per figure the founder states. A cost they name but cannot price ("rates I don't
  know") is a `fixed_cost` with no amount: named, never invented.
- A price per use is `per` the thing used ("dog-day", "session", "groom"); `period` is only
  for a price billed by the calendar ("$39 per seat per month").
- Conversions the founder states are `Ratio`s: "5 seats a clinic", "one batch is 48 jars",
  and "each house is one visit" (amount 1) when the price and a cost or capacity use two
  words for the same sale.
- `capacity` is a rate ("6 a day, 5 days a week": amount 6, period day, days_a_week 5);
  `ceiling` is a most-served count with no period ("maybe 200 inspectors before we hire").
- A goal is `goal_sales` (money coming in), `goal_pay` (money kept: "take home", "clear",
  "pay myself") or `goal_count` (customers, with `by` for "by the end of 2027").
- `vat` on a GBP price: "included" when the founder says the customer pays it all in.

Open design questions for step 3 (deliberately left to the stronger model):

- **Which model and where.** Gemini, as the survey uses today (costs cents, nothing on the
  Claude key), versus a second pass at the review step only.
- **Disagreement.** The existing patterns stay as a second reader. Where the extractor and the
  patterns give different values, or neither reads an answer that holds a number, the survey
  asks the founder rather than choosing. How that question is worded and when it is asked is
  the core of the design.
- **Ambiguity the founder must settle.** "£32 a day per dog": per dog-day. "$790 a year if they
  pay up front": the same price billed yearly (keep the monthly as `price`, the yearly as a
  second `price` with `channel` "annual"), or a second offer?
- **Edits.** When the founder corrects a read-back line, the corrected quantity must still
  quote their words: store the edit as their new words.
- **No eval words.** Instructions and examples must not use the test briefs' businesses
  (`test_treadle_no_eval_leak.py`).

## Files

- `packs/market_research_next/delivery_check.py`, `test_treadle_delivery_check.py`
- `packs/market_research_next/quantity.py`, `test_treadle_quantity.py`
- `test_treadle_quantity_calculator.py` (the calculator's typed path)
- Readers changed to try typed values first: `analysis/economics.py`, `analysis/revenue_plan.py`,
  `analysis/founder_costs.py`, `analysis/vat.py`, `analysis/sizing.py`
- Wiring: `customer_pipeline.py` (runs the check), `print/adapter.py` and
  `print/disclosures.py` (show it)
