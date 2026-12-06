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
3. **Read once, at the survey** (`packs/market_research_next/quantity_reader.py`, wired in
   `intake.read_quantities`): done 2026-12-05. When both survey groups are in, Gemini
   (and only Gemini: never the paid chain) transcribes every figure into `quantity.SCHEMA`;
   `quantity.accepted` keeps only items that quote the founder's words with the number in
   the quote; the words are read a second time by the calculator's own patterns; where the
   two readings of a figure differ, or neither reads an answer that holds a number, the
   founder is asked. The reading is stamped with a digest of the words, so a reload or an
   unchanged resubmit costs nothing. It lands in `intake["quantities"]` through
   `intake_record`, which the browser already posts with `/plan`.
4. **Show it back on the review page**: done. "How we read your numbers" lists each figure as
   the calculator will use it, with the founder's words under it, the questions in a
   "Please check" box, and a field for corrections. A correction is kept as the founder's
   own words (`number_corrections`, also in `facts` so the run's quote check accepts a
   quantity quoting it); the numbers are read again, and a corrected figure is not asked
   about again. `POST /intake/{id}/numbers`.
6. **Measure for free**: done, 2026-12-06. The delivery check is the measure on a report;
   the frozen answer set is the measure on the reading (see "The frozen answer set").

## Step 3 as built (the design questions, answered)

- **Model and moment.** Gemini, called directly (`quantity_reader.gemini_model`), when the
  specific group is saved and again on the review page load if the words changed. Not the
  shared `call_json` chain: on a throttle that chain falls through to the paid backend when
  the operator allows it, and a survey step must never spend the report's credit.
- **Disagreement.** `quantity_reader.questions` compares five figures (price, cost of one
  sale, fixed costs a month, capacity a year, goal a year) read from the words alone and
  from the words plus the typed quantities. A difference beyond 0.5% is a question that
  shows both readings; a unit said more fully ("night" against "guest night") is the same
  unit. An answer with a digit that neither reading turned into a figure is a question too.
- **Ambiguity the founder settles.** Through the same questions, in their words: the
  answer is appended as a correction, never as an edited value.
- **Edits.** A correction is the founder's new words; a quantity quoting it passes the quote
  check; a figure with a quantity quoting a correction is settled and not asked again.
- **No eval words.** `quantity_reader.SYSTEM` is in `test_treadle_no_eval_leak.PROMPTS`.
- **Failure.** No key, a throttle, a malformed answer: the record carries no quantities, the
  calculator reads the words as before, and the delivery check says what it could not read.
  A failed reading is not remembered as a reading: the next visit tries again.

## Step 3: what it must do (the brief as written before the build)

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

## What the first live reading taught (2026-12-05)

One walk through the survey with an unseen business (a three-room guesthouse) on the real
Gemini reader found three faults a fake model could not: the founder's overall cost estimate
("about £1,300 a month all told") was listed beside the items it sums, so fixed costs came
out at £2,550; "8 beds, open Friday to Sunday" was read as a capacity rate, and that line hid
the founder's own "400 guest nights a month" (the only one convertible to the unit sold);
and "more than six beds" from a licensing rule was read as a ceiling. Each got a prompt rule,
and the first two a code rule as well (`FounderNumbers.fixed_costs` drops the estimate when
items are present; `capacity()` tries the line already in the unit sold first). The second
walk read six figures with no questions and nothing refused; a posted correction ("£35 a
night per guest from next season") replaced the price, kept everything else, and was not
asked about again. A per-night-per-guest price, which produced no figure at all on
2026-12-02, now gives a price, a margin and a break-even.

## After the review of 2026-12-06

The whole change was reviewed and fixed over five rounds (docs/treadle/REVIEW_2026-12-06.md).
What the survey side and the calculator now agree on:

- `quantity.accepted(raw, words)` takes the founder's words by field. A quote must sit
  whole inside one answer; the amount must be in it as the amount it means; the unit must
  be the founder's own word; a figure from `named_competitors` or `status_quo` is not the
  founder's. `_checked` then sets, from the words, the field, the period (when the
  figure's own clause or a billing clause names one), the days worked, the VAT basis, the
  label, `total` (a total word beside the amount), and for a correction its `context` and
  `order`. A price by the day or the week becomes a price per thing-day or thing-week.
- `FounderNumbers` decides at use: a total stands for the lines it sums only when it is
  their sum (`_sums`); corrections are settled by `_settle`; capacity is the founder's
  correction, else the line for the longest period, else the largest; a daily capacity
  meets a per-day price (`dog` a day, `dog-day`).
- Corrections are kept in two places on the session: `number_corrections` (typed
  unasked, one to a line in `facts`) and `number_answers` (typed into a question's box,
  kept under `number_answer_<key>`). An answer is that figure whole. An unasked
  correction replaces the line it names or adds one; it is the whole figure only when it
  speaks of the figure, names nothing else and does not say it adds. A changed survey
  answer drops what was typed about the figure read from it.
- The review page asks when the two readers differ, when neither read an answer that
  holds a number, when a figure was read in a unit nothing ties to the unit sold, and
  when unasked corrections move a sum by more than a quarter.
- The record a run receives carries quantities only while they are a reading of the
  answers as they stand (`intake._current_quantities`).

## The frozen answer set (step 6, 2026-12-06)

Twelve made-up businesses, none of them a brief the product was tuned on, each with the
figures a careful person reads from the founder's words by hand: price and its unit, cost
of a sale, fixed costs a month, capacity a year, goal. Ten of them go on to a step on the
review page: a correction typed unasked, or an answer to being asked. 71 figures in all.

    tests/treadle/quantities/answer_set.json   the answers and the expected figures
    tests/treadle/quantities/readings.json     the reader's answers as they came (Gemini), one a step
    tests/treadle/quantities/variants.json     the same words read another way, kept by hand
    tests/treadle/quantities/baseline.json     the verdict each figure gets on the kept readings
    packs/market_research_next/quantity_set.py the scorer
    scripts/treadle_quantity_set.py            the command
    test_treadle_quantity_set.py               the suite's run of it

Each figure gets one verdict: `right`; `asked` (not the expected figure, and the review page
asks the founder about it); `missing` (nothing worked out and nothing asked); `wrong`
(another figure reaches the run with no question). `wrong` is never accepted, and no figure
may be worse than its baseline.

    .venv/bin/python scripts/treadle_quantity_set.py            kept readings, as the suite runs it; free
    .venv/bin/python scripts/treadle_quantity_set.py --live     ask the reader again: 22 Gemini calls, no Claude credit
    .venv/bin/python scripts/treadle_quantity_set.py --record   ask again and keep the answers and the baseline
    .venv/bin/python scripts/treadle_quantity_set.py --update   keep the baseline after a change that made a figure better

Run `--live` after changing the reader's prompt, after a Gemini model or alias change
(gemini-alias-drift), and before a release. Run it twice when it matters: the reader does
not give the same reading twice. A live misreading worth keeping goes into `variants.json`
with the figure it must hold.

What it found on its first run, before anything else used it: the reader gave "£35 an hour
per student" as a price per lesson, a word from the capacity answer, and the cost of a
lesson and the lessons a day then fitted a price they were never said of. A price's unit
must now be named in the price's own answer. It also showed a card fee added on top of the
founder's own all-in total; a share said inside a standing total is now part of it.
Kept readings: 70 right, 1 asked. Second live run: 71 right.

The set does not say the reader is right about businesses it has not seen; the four live
walks and the next paid round say that. It says the figures these words gave still come out.
