# Every answer set on the machine, read once more (2026-12-07)

The figure tree (`scripts/treadle_figures.py`, RUN_RECORD_PLAN.md step 2) made it cheap to
ask of any founder's answers: what did the calculator make of this, and which code made
it. This is the record of asking it of every answer set there was. It cost nothing: the
survey's reader is Gemini, the calculator is code, and the reading of each result was done
in the session.

## What was run

36 distinct sets of founder answers were found on this machine: in the live database, in
the test databases, and in the stored scorecard reports. 25 are in the current survey's
shape; 11 are from the survey before it, whose fields no founder is asked now. Each was
given to the survey's reader once, the reader's answer was kept, and the calculator's
figures, its yearly rows and the review page's questions were laid beside the founder's
own words and read. The answers are customers' and are not in the repository; every test
added uses made-up answers of the same shape.

The reader does not give the same answer twice. A set read on the 6th and again on the
7th came back with costs labelled differently, and the second reading showed faults the
first had not. So one pass finds what one reading shows, and no pass can show there is
nothing left.

## What was wrong, and the rule now

| Found | Where | The rule now |
| --- | --- | --- |
| A range, "£800-£1,000", summed as two costs | `quantity.accepted` | Neither end of a range is taken; the review page asks. |
| The yearly rows said a target needed four times the capacity while the figures beside them said a third | `revenue_plan.item_price` | The rows use the typed price and capacity the figures use. |
| A UK subscription with a customer goal got no yearly rows at all | `revenue_plan`, `economics._price` | The yearly price is asked for in the founder's own currency, not in dollars. |
| A goal "by the end of year two" ramped to month 12: year one doubled | `revenue_plan._from_customers` | A two-year ramp: a quarter of the goal on average in year one, three quarters in year two. |
| "Starter $39, Pro $99, about 70% Starter" priced at $39 | `revenue_plan._from_customers` | The founder's stated mix prices the rows, whichever tier was read first. |
| A subscription shown again as a membership beside itself | `economics._membership` | A fee equal to the price is the price. |
| A month of supplier costs read as one order's: a sale cost over two hundred times its price, and nothing was asked | `quantity_reader.questions` | Costs that add up to the price or more are put to the founder. |
| A planned hire counted in today's fixed costs, and again as the planned hire | `quantity.fixed_cost_lines` | A cost read from the answer about growing is not a cost the founder has. |
| "rent $0" hid the founder's own estimate | `quantity.fixed_cost_lines` | A cost of nothing is not a line. |
| Capacity dropped without a word when counted "per dog" beside a price "per groom" | `revenue_plan.stated_capacity` | Where the wording reader reads the same year as a typed line, the two agree and it stands; otherwise the review page asks. |
| The same for the cost of a sale, which the fix of the 6th had made a question every time | `economics.unit_cost` | The same: two readings that agree stand; two that do not give no figure and a question. |
| "$79 per inspector seat" asked about as seat or inspector | `quantity_reader._one_phrase` | Two words of one phrase in the founder's own quote are one unit. A night and a guest are still two. |
| "boxs" | `economics.many` | "boxes". |

Checked three ways: the tests (each rule has one, and a control beside it), the frozen
answer set (unchanged: 70 right, 1 asked, none wrong), and every stored live report worked
out before and after (none changed, since none has typed figures).

## What is still not right

Not fixed, in the order I would take them.

1. **An unanswered question was not a safe figure.** The review page's questions were
   optional. Left unanswered, the run used the typed reading as if it were settled, and the
   report did not say a figure was in doubt. On these 25 sets, 13 questions are about
   fixed costs, and in about half of them the typed reading is the wrong one. Asking only
   protected a founder who answered.

   **Decided and built the same day: an answer is required.** `POST /intake/{id}/confirm`
   refuses (409) while a check question is open, so no report starts, and the review page
   says which ones before it asks the server. A founder who does not know a figure ticks
   "I don't know this yet": that is an answer, and the calculator then works out nothing
   from that figure, from either reader (`quantity.not_known`). An answer no figure can be
   read from leaves the question open. Nothing is required when the reader could not be
   reached, or of a session from before the survey. This makes item 2 matter more: every
   needless question is now one a founder must answer.
2. **Too many questions.** 46 over 25 founders; one founder in 25 is asked nothing. Most
   come from the two readers disagreeing where one of them is plainly right:
   "Two van leases at £420 each" (typed reads 420), "$900 (3 x $300)" (typed adds the 300),
   "$60 a Saturday so $240" (typed adds both), a yearly bill the wording reads as monthly,
   a cost repeated in another answer. Each is a rule one reader has and the other lacks.
3. **Several prices, one taken.** Twelve of the 25 give more than one price (tiers
   without a mix, a small load and a full truck, a session price and a monthly pass). The
   first is used and nothing says so.
4. **A floor that reads as a figure.** A goal in clients against a price per plant gives
   "15 clients x £48", labelled a floor. The founder said a typical office has 35 plants;
   the figures use that, the yearly rows do not.
5. **"£32 a day per dog"** is kept per dog where the day belongs in the unit, so the
   capacity in dog days cannot be tied and is asked about.
6. **Another currency.** Amounts in Canadian dollars are refused one by one and the founder
   is asked three questions that typing again will not answer.

## What a test costs, and how to pay less

From the receipts of the seven stored live reports:

| Step | Model | A report | Share |
| --- | --- | --- | --- |
| Venture preparation (7 calls, about 140,000 tokens in and 45,000 out, 7 minutes) | Opus | $1.40 to $1.50 | about 90% |
| Composing pass (1 or 2 calls) | Opus | $0.13 to $0.29 | about 10% |
| The 20 sections, the review, the survey's reader | Gemini | $0 | 0 |

So a test report costs about $1.60, and nine tenths of it buys the preparation, which
depends only on the founder's answers and the preparation's own prompt.

1. **Keep the paid answers and give them back** (not built). One place makes every paid
   call (`models.ExplicitPrepModel`). A store on disk keyed by model, prompt and question,
   switched on only for test runs, makes the second run of the same founder free for
   preparation: a change to a section writer, a guard, the calculator or the printer is
   then tested on a whole report for the price of the composing pass, about $0.15, or for
   nothing with the composing answer kept too. It fills as paid runs are made; the 22
   reports already stored kept their preparation's result but not its seven answers, so
   they would each need one more paid preparation to enter it, or a second, simpler way in:
   a run handed a stored report's preparation whole.
2. **Test the free links without a report at all** (built, this pass). The reader and the
   calculator are where most wrong figures have come from, and they cost nothing to run on
   every answer set there is.
3. **When the preparation itself changes, run the preparation alone**, not the report, and
   on two or three founders, not eight. About $1.45 each.
4. **A run that only checks plumbing names a free model.** `TREADLE_PREP_MODEL` accepts
   Gemini; a run that asks "does it finish, are the files written" needs no paid call.
5. **Not worth it yet:** prompt caching would cut only the input side, and two thirds of the
   preparation's cost is output; the batch discount halves a round but returns it hours
   later. Both are real, and neither is the first thing.
