# One author for the report's body (2026-12-08)

## The question

A report written whole by one model reads as one piece. Ours did not, and the owner asked
whether the way it is built was wrong, or missing a step.

## What was measured before building anything

From the 16 stored test reports and 27 run receipts:

| | |
| --- | --- |
| Separate section writers in one report | 16 |
| Words a reader is given | about 6,650 of prose |
| Words written by one author (verdict, headline, rationale) | about 220 |
| Sections that restate the price | 11 to 12 |
| Model that wrote every section | the free one |
| Share of the paid cost spent on planning the research | about 90% |
| Reports in which the reviewer, the same model as the writers, raised nothing | 21 of 27 |

The facts side was not the problem. On 2026-12-01 a plain model writing alone got 9 of 25
founder facts wrong, against 2 for the pipeline: code working the figures out is why, and
it stays. The writing side had no author.

## What was built

`packs/market_research_next/author.py`. The sections keep finding things out, and their
text becomes notes. One pass is given the founder's answers, the figures code worked out,
the yearly plan, the notes with their data, the open questions, the verdict already
reached, and the names of the exhibits each part prints. It writes one text for each of
seven parts of the report, back from the verdict.

It is held to the rule the verdict is held to: every number is one it was given, a
rival's price is one that rival publishes, the founder is never "you". A part that breaks
a rule is sent back once, then its failing sentences are left out, and a part with too
little left is dropped so that part reads from its sections as before. With no usable
answer the whole report reads as before.

`document._by_one_author` sets the text at the head of its part. A part's sections keep
what code made (tables, charts, money cautions) and lose their own prose and lists. The
page and the PDF are one document, so both follow.

It was off unless `TREADLE_AUTHOR=1`: a second paid pass, to be tried on one report first.
Since phase 2 (2026-12-12, `docs/treadle/PHASE2_DESIGN_2026-12-12.md`) it writes every
report unless `TREADLE_AUTHOR=0`, and what the last check strikes goes back to it once.

## The free test

No paid call. For three stored test reports (a mobile service, a subscription, a food
maker with a wholesale channel) the exact message the model would be sent was written to
a file, and a model in the working session answered it as the paid call would. The answer
then went through the pass's own rules and the real layout.

| Report | Number rule, first answer | Prints | Printed words | Price stated |
| --- | --- | --- | --- | --- |
| Mobile service | passed | yes | 13,423 to 10,327 | 34 to 19 times |
| Subscription | passed | yes | 11,049 to 8,246 | 29 to 12 |
| Food maker | passed | yes | 11,657 to 8,703 | 43 to 15 |

Three readers were then each given both versions of one report, not told which was
which, with the founder's answers and the code's figures as the truth to check against.

| Across the three | Sections | One author |
| --- | --- | --- |
| Statements contradicting the founder or the figures | 23 | 16 |
| Internal contradictions | 30 | 19 |
| Paragraphs of filler | about 70 | about 24 |
| Which they would hand the founder | 0 | 3 |

What the readers said the author's version did: opened each part with its conclusion and
closed on the verdict; admitted what was not known; gave a decision rule.

## What the readers found wrong with it

1. **Most remaining errors are in what the author does not write.** The 4 Ps table, the
   positioning and five-forces tables, the appendix and the open-questions list are still
   the sections' own, and both versions share their mistakes ("no stated price was
   available" under a report whose price is stated).
2. **The author can add a claim that is not a number.** In one report it gave a co-founder
   a place of work the founder never named. The number rule does not see that. The last
   check (audit.py) reads the author's text like any other and is the guard for it.
3. **It pointed at a table that was not there**, and twice disagreed with a table printed
   under it without saying so. The instructions now name the exhibits each part prints and
   forbid both.
4. **Detail was lost**: a second price, the lines of the fixed costs, a method caveat. The
   author is asked to be short; some of this belongs in a table code makes.
5. **A heading can be left with one line under it** where a section's table is small.

## A second round, after the readers

The instructions were tightened on three points the readers raised: the author is given
the names of the exhibits each part prints and may point at no other; it may not
contradict an exhibit in silence; and what is in neither the founder's answers nor the
notes stays out. Two of the reports were written again.

Both passed the number rule on the first answer and both print. Every table the author
names is one the report prints. Where an exhibit and the evidence disagree the author now
says so in the text: of one five-forces table, that a rating reads high while the reason
given under it reads low. A share the author was handed as a fraction came out as "1.7647
times capacity" in one answer; shares are now handed over as percents as well.

## The first real run

One report, through the survey on a local server with `TREADLE_AUTHOR=1`, for a business
never used in a test before.

| Step | Calls | Tokens in / out | Cost | Time |
| --- | --- | --- | --- | --- |
| Planning | 7 | 123,178 / 35,797 | $1.21 | 330 s |
| Verdict | 1 | 16,139 / 4,432 | $0.15 | 40 s |
| Author | 1 | 38,279 / 8,895 | $0.33 | 84 s |

$1.69 in the receipts. The last check ran three passes and its cost is recorded nowhere,
so the run cost more than that; about $2.30 if the check costs what it did when measured.

The author's answer was accepted at the first attempt. Four things were learned that the
free test could not show:

1. **Print refused the finished report.** The author had carried a note about how the
   research ran ("a community archive lookup failed") into its text, and the printed
   report forbids that phrase. Its text was checked for numbers and not for the page's own
   rules. Fixed: the author and the verdict are held to those rules before their text is
   accepted (`compose._refused_in_print`), so it is sent back, not found at the printer.
   The stored run was then replayed on the fixed code at no cost, from the answer the run
   folder had kept: the gate sends that sentence back, and without it the report prints.
2. **The last check removed 14 of the author's 123 sentences**, 8 of them from the part
   on competition. They were facts about rivals that the notes record and the check found
   no support for. The author trusts the notes; the check does not; and the check can only
   delete. A blind reader found three places in the author's text that read as cut: "The
   business differs on two points", with no points after it. Settled the same day: see
   "The author and the last check were reading different things" below.
3. **The author found a calculator fault.** It wrote that the card fee was missing from the
   cost of a sale, and it was: answering "comes to about £4.70, plus card fees of 2%", the
   founder's total was taken to hold the fee said after it. Fixed in
   `FounderNumbers.unit_costs`: what is said after a total as something more is added to it.
4. **The run folder paid for itself.** `author.jsonl` held the model's own answer, which
   is what made the free replay possible.

The same run with and without the author's text (the sections' own are still stored):
12,737 printed words against 9,683; the price stated 43 times against 23. A reader given
both blind preferred the author's: contradictions of the founder or the figures 5 against
3, all three in the tables and lists both share; paragraphs of filler 12 against 3.

## The author and the last check were reading different things

Finding 2 above was researched on the stored run before anything was changed. Of the 14
sentences the check took from the author:

- **6 were true.** They gave a rival's published prices, a count of places from the map
  search, and the ratings in the report's own five-forces table. All of it was in what the
  run had stored. The check was not shown it: its evidence was one line for each record
  that names a source, and a record's own lines only. A rival's 26 stored prices sit
  inside its record, so the check was told the rival's name and web address and nothing
  else, and wrote "the evidence gives no price" for it. The same gap took 5 true sentences
  out of the sections' notes.
- **6 were copied from the notes**, and the check cut the same claims from the notes for
  the same reason: no stored record carried them. The author had run as a step of the
  workflow, before the check, so it wrote from notes the check had not yet read.
- **2 were the author's own**, and the check was right about them.

So neither "send the text back to be rewritten" nor "check the notes first" was the whole
answer. One rule covers all three: **each text is checked against what it was written
from.**

1. The notes and the verdict are read against what the run kept, and a record with a
   source is shown whole, with the records inside it (`audit.evidence`). Over the 28
   stored reports this adds between 0 and 31 lines to the check's evidence.
2. The author writes after that reading, from the notes as the check left them. It is no
   longer a step of the workflow: `customer_pipeline` runs the check, then `author.added`.
3. The author's text is read once against exactly what the author was given
   (`audit.held_to_brief`): the same rules, with "the notes" where the notes' own reading
   has "the evidence".

Both steps now keep what their paid calls used (`execution["audit"]["spent"]`,
`execution["author"]["spent"]`); until now no run said what its last check had cost.

### Tested on the stored run, at no cost

The stored notes are already as the check left them, so an in-session author writing from
them writes as the author now would, and an in-session check reads a text against its
brief.

| | The real run | The same run, new order |
|---|---|---|
| Sentences the check took from the author | 14 of 123 | 1 of 93 |
| of them true | 6 | 0 |
| of them copied from notes the check then cut | 6 | 0 |
| Places a blind reader said read as cut | 3 clear, 2 minor | 0 clear, 3 minor |
| The report prints | after the gate fix | yes |

The new reading was also given the paid author's original text: it took 8 sentences, none
of the 6 true ones, 3 of the copied claims (the checked notes no longer carry them), 4
that state a cost the calculator has since been corrected on, and 1 fair catch.

The blind reader found three more things, each fixed the same day:

- The author told the founder to approach one supplier where the 90-day plan printed under
  its text said all three. It had been given the verdict's reasons and not its steps or
  plan. It is now given the whole verdict a reader is shown.
- The author reworded a note the engine writes about its own pass, which the layout leaves
  out of what a reader is shown, and the reworded note passed print's rule against it.
  Such notes are no longer handed to the author (`document._engine_note`).
- The sales a take-home goal needs were stored to four decimal places, and four sections
  and the author each wrote the figure that way. They are whole sales now, as break-even
  has been since 2026-12-01, and the revenue and share of capacity follow from the whole
  number.

Not yet tested on a paid run. The stand-in author and check are the same model family as
the paid ones, read from files; what a real run costs with the extra reading is not
measured (one more call of about 28,000 tokens in).

## What this is not yet

- One real run. How often the first answer passes, and what it costs, rest on that one.
- Four reports in all, and the readers are models.
- The workshop's rewrite recomposes the verdict and leaves the author's text as it was.

Cost of the pass, measured once: $0.33.
