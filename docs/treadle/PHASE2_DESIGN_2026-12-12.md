# Phase 2 design: one author, on by default (2026-12-12)

Phase 2 of "close the gaps, then one author": "the author writes the whole body; the 16
sections become its notes; tables and charts stay code-made; the check sends text back for
one rewrite before it deletes; the reviewer runs on a different model from the writers or is
dropped in favour of the audit; then delete section prose prompts, restatement rules,
sentence merging. Done when free replay on stored runs passes print and audit and blind
readers prefer it on fresh reports."

Written by a read-only planning agent on Fable, from the code and the stored test runs.
What was built, and what the replay and the readers found, is at the end ("As built").

## What the stored runs say (read only, `out/spectrum-1208/e2e-fix/jobs.sqlite`)

- 24 jobs, 20 complete. None holds an author record in `execution`. One run folder holds a
  real author answer, accepted on attempt 1; that report failed print on "archive lookup
  failed", the fault `compose._refused_in_print` now sends back.
- 16 results carry an audit record. The audit removed 28 to 52 sentences a report from the
  sections' text. No struck sentence left in place sits in the verdict in any of the 16.
  `verdict_sentences_removed` is 0 in the 4 runs that record it.
- The model reviewer raised an issue in 2 of 20 complete runs, both about the revenue
  writer's own arithmetic. Each opened a round that ran revenue, summary and the paid
  composing pass again. The other correction rounds in the set came from the frame's own
  `section_failed` issues, not the reviewer.
- The reviewer's input (the result without the map) is about 45,000 to 56,000 tokens a
  report, against about 28,000 for the author.

## Step 2: the author on by default

`TREADLE_AUTHOR` stays the one switch. Unset or anything else means on. `0`, `off`,
`false`, `no` mean off (the words `treadle/model/tiering.py` takes for `LLM_TIERING`).

- `author.chosen()` returns `compose._model()` unless the variable is an off word.
- Injected models: `authoring.chosen()` is only called inside `if prep_model is None:` in
  `customer_pipeline.run_customer_pipeline`. A test that injects `prep_model` gets no author
  unless it injects `author_model`, so no fixture changes.
- A run on a free composing model (`TREADLE_COMPOSE_MODEL` naming a Gemini model) gets a
  free author.
- Cost per paid report: about $0.33 for the author (measured once), plus one reading of its
  text against the same brief (about 28,000 tokens in), plus, when that reading strikes
  anything, one rewrite and one more reading. `_costed` keeps this under
  `execution["author"]`.

## Step 3: one rewrite before deletion

The loop lives in `author.added`. The audit stays a reader that only names sentences; the
author does the writing.

Audit:
1. `read_against(section, brief, model) -> (findings, failed)`: the reading out of
   `held_to_brief`, which becomes read then cut. The record keeps each quote cut to 240
   characters; the rewrite needs whole quotes.
2. `struck_in(text, findings) -> list[str]` over `_marked`, so each struck sentence is placed
   in its part.

The flow in `author.added`:
1. `produce` as now.
2. Reading 1 of the author's text against its brief. No findings, or a failed reading: as
   today.
3. For each part, its struck sentences. Parts with none are not sent.
4. One call to the author's model: the same brief, `parts_to_write` cut to the parts that
   hold a struck sentence, the text as written, and `struck`: part, sentence, kind and why.
   The kind is shown back in the check's own words. The rule: for each struck sentence,
   drop the claim, say only what the data carries, or say it is not known; leave other
   sentences as they are; add no new claim.
5. Gate: `author.parse` on the subset, strict: numbers given, a rival's published prices, no
   second person, the print house rules, the verdict, the word limit. A part whose rewrite
   fails the gate keeps its first text. There is no second ask.
6. Reading 2, once, of the whole candidate against the same brief.
7. Deleted after: what reading 2 strikes, plus reading 1's strikes in parts not rewritten. A
   rewritten part struck more in reading 2 than its first text was in reading 1 goes back to
   its first text with reading 1's cuts: a rewrite never leaves a part worse than deletion.
8. A gap today: `_cut_text` keeps a text struck whole, so a part struck in every sentence
   shipped as written. Now a part with a struck sentence still in it, or fewer than
   `MIN_WORDS` left, is dropped and reads from its sections.
9. The print guard stays last.

Limits: one rewrite, no loop. A failed rewrite call falls back to reading 1's cuts.

Recorded in `execution["author"]`: `check` (reading 1), `rewrite`, `recheck` (reading 2),
`removed`, `parts_dropped`.

The verdict gets no send-back now: no unresolved strike sits in the verdict in 16 audited
results, its outcome is chosen in code, it already has three attempts and a salvage, and it
is written inside the workflow before the author, which writes back from it. Revisit if
`verdict_sentences_removed` or a verdict sentence in `remaining` shows up in real runs.

## Step 4: the reviewer is dropped from the default

Drop the model reviewer; do not move it to another family.

- Its job is to send section prose back for repair. With the author on, that prose is notes.
  The text a reader sees is the author's, read against its brief by the composing model
  (Anthropic), a different family from the section writers, with "contradiction" and
  "figure" kinds.
- History: nothing raised in 21 of 27 reports; 13 false rounds from the code pairs on
  2026-11-02; in this stored set 2 of 20, both revenue arithmetic, which code now works out
  (the yearly plan), the delivery check names when restated, and the author may only quote.
- Moved to Opus it would read 45,000 to 56,000 tokens up to three times a run, inside a 90
  second limit that already stopped two runs on 2026-11-30, and each round it opens reruns
  the paid composing pass.

Code: the default review is `None` unless `TREADLE_REVIEW=1`, which restores
`consistency_review` as it is. The frame still repairs failed sections on its own. The
reviewer's code stays behind the switch until step 7 passes and two paid runs show no loss.
`number_review` is not made the default: its pairs are a word-overlap check, the kind that
was wrong both ways. Residual risk: a wrong row a research writer puts in `metrics` when
code has no plan is never cut, and nothing now sends it back.

## Step 5: what is deleted, kept, changed

Less can go than the plan's wording suggests:
- Every section must carry a non-empty narrative (`contracts.py`, `research.py`,
  `analysis/base.py`, which is not this session's to edit).
- The verdict is composed before the author from each narrative's first 1,200 characters.
- Section text still reaches a reader with the author on: uncertainties go to the open
  questions, cautions stay, the appendix shows the simulated views whole, and table cells
  are model text. So the house voice rules (third person, no engine words, no dash, no
  verdict) stay.

| Item | Decision |
| --- | --- |
| Research writer's `"narrative": "nonempty section prose"` | Change: notes for the report's author, up to 120 words, what was found with its figures and sources, what was not found. |
| "state them in the narrative" (revenue, twice) | Delete. The rows are in metrics. |
| "Set the founder's price against a rival's only as the pricing section does ..." | Delete: a restatement rule; the author has its rule 5 and the pricing data. |
| "State a rival's price only when its own page shows it." | Keep: a facts guard, backed by `rival_prices.Check`. |
| "Other sections take market size numbers from the sizing section ..." | Delete. `_cut_untraced` still cuts an invented number. |
| "When an upstream section states a fact ... use it ... do not contradict it." | Delete. The author is told the notes disagree and to say so. |
| "use their figures as computed, cite the section, and do not recompute" | Keep, less "cite the section". |
| `generic_strategy` model call | Delete the call: it returns only prose about three blocks code built. One call fewer a report. |
| `"narrative": "nonempty prose"` in the five forces, positioning, 4 Ps and analog prompts | Delete the field and its parse check; the narrative becomes the code sentence each already falls back to. Findings, assumptions, uncertainties and data stay. |
| `render._restates_statement` | Keep: not a prompt rule; stored reports with a model narrative are still served. |
| "no sums, products or restated capacities" (composing prompt) | Keep: a number rule on the verdict, which a reader sees. |
| `document.merge_similar`, `document._texts` | Keep: they dedupe the open questions, which the author does not write. |
| "Sentence merging" | No code merges prose sentences. The nearest are `merge_similar` (questions) and `print/html_blocks.py` joining text runs for layout. Nothing to delete. |
| Label check on strategy prose (`analysis/labels.py`) | Move with the prose: the author's `win` part is held to it. |

When the author gives no usable answer a reader sees the sections' notes as the layout shows
them today, with every table and chart: the narrative must exist anyway, the same path
serves a part the author drops, and the author's first answer was accepted in every test so
far. Parts the author does not write are unchanged (open questions, appendix).

Flagged, not in this phase: the `summary` section is prose no reader sees when the author
writes, yet its failure made one stored run incomplete. Making it optional is its own step.

## Step 6: free replay

`scripts/treadle_replay.py`: for a stored job, `customer_report(result)` with any stored
author text taken out, then `author.added` with a writer and a reader whose answers are
files. A call with no answer is written out as the exact system and user message, an
in-session subagent answers it, and the script is run again: the real code path, order and
gates, with no paid call. Then print's check.

Pass: every run prints and none is withheld; the number rule accepts the first or second
answer; reading 1 strikes at most 3 sentences a report; after the rewrite at most 1 is
removed and no part is dropped. Limit: stored notes were written under the old prompts, so
the replay does not test step 5's prompt changes; unit tests with stub models do, and the
first paid run after.

## Step 7: blind readers

Five runs, one per business kind. Old is the stored report as printed text; new is the
replay. Two fresh readers a run; A and B set by a coin seeded from the job and reader, the
key kept where readers never see it. Each is given A, B, the founder's answers and the
code's figures as the truth, and returns which they would hand the founder, every statement
that contradicts the founder or the figures, every internal contradiction, every unsupported
claim about the outside world (each quoted), a count of filler paragraphs, and anything only
one version has. Code checks every quote exists in the version named. Pass: new preferred in
at least 8 of 10 readings and by at least one reader in every run; contradicting plus
unsupported statements in new no higher than old in any run and lower in total.

## Order of commits

1. Step 2, the switch.
2. Step 3, the rewrite before deletion.
3. Step 4, the default review off.
4. Step 5, notes not prose: the strategy call, the data prompts' narrative, the writer's
   prompt, the label check on the author.
5. Steps 6 and 7: replay and readers, results in this doc.

## Risks

- Shorter notes thin the verdict's evidence; the replay cannot show this; watch the first
  paid run.
- Reading 2 can strike what reading 1 passed. The per-part guard bounds it for rewritten
  parts.
- Dropping the reviewer removes the only repair for a wrong writer-made metrics row.

## As built (2026-12-12)

What changed from the design, each from an independent review (python-reviewer on Opus)
before its commit:

- **Step 3.** A rewrite stands only where it is no worse than its first text, judged by
  how each would actually be cut: if only one of the two survives its cuts, that one; else
  the one with no more sentences struck. Every sentence either reading struck is cut
  wherever it stands, so a struck sentence kept word for word in a rewrite still goes. A
  rewrite under 50 characters (which the check cannot read) or cut short of the part it
  replaces is refused. A part written short keeps what was not struck; only a part struck
  whole, or cut under 40 words where it was written longer, is dropped. A check that breaks
  leaves the author's text out (the parts read from their sections), never the report. The
  rewrite is shown the other parts for context. The per-reading records no longer count cuts;
  `removed` is the one count.
- **Step 5, the tier rule.** "Set the founder's price against a rival's tier with the same
  name, or else give the range: a cheapest tier is not the equivalent of the founder's
  offer" is a facts guard, not a restatement rule. It stays in the notes' prompt and is now
  in the author's rule 5; it had reached neither the author nor its part.
- **Step 5, the strategy labels.** The step 9 pattern (analysis/labels.py) was first put on
  the author's text as a gate. Under review it rejected sound sentences ("The main threat
  is low footfall in January"), and a rejection cost every part a retry. It is now neither
  a gate nor a deletion: a sentence it finds in "win" or "launch" goes back to the author
  in the one rewrite, with the rule shown, like the check's own strikes; only a sentence
  still labelled after the rewrite is cut. The author is also told the rule (its rule 9).
  No strategy section asks for a narrative any more, so the pattern no longer reads one.
- **Step 5, fallback layout.** A part read from its sections printed the price section's
  findings twice (they are the table's own words now), and the narratives that fall back to
  a code sentence the table also prints. `document._section_block` leaves out a narrative or
  finding the section's own table already prints.

### Free replay (step 6)

Five stored test runs from `out/spectrum-1208/e2e-fix/jobs.sqlite`, one of each business
kind (a mobile groomer, a dog day care, inspection software, frozen food sold at a market
and to shops, a subscription box). `scripts/treadle_replay.py` ran `author.added` on
today's code with every model call answered from a file by an in-session Opus stand-in
that read only the exact system and user message; no paid call. The answers and requests
are kept under `out/spectrum-1208/phase2-replay/` in the main checkout.

| Run | Printed words, sections to author | First answer | Struck by the check | Rewritten | Cut | Prints |
| --- | --- | --- | --- | --- | --- | --- |
| Groomer | 13,558 to 10,660 | sent back (a number) | 1 | 1 | 0 | yes |
| Day care | 12,444 to 9,512 | sent back (a number) | 1 | 1 | 0 | yes |
| Software | 11,214 to 8,573 | sent back (a number) | 0 | 0 | 0 | yes |
| Food | 11,800 to 9,068 | sent back (a number) | 2 | 2 | 0 | yes |
| Subscription | 11,624 to 8,879 | accepted | 2 | 2 | 0 | yes |

Every report prints; none was withheld; no part was dropped; no salvage. The second
reading struck nothing in any rewrite. Against the first real run (14 of 123 sentences
cut), no sentence was cut at all: each struck one was put right by the author instead.

Four of five first answers were sent back by the author's own number rule, three for a
day count the author made up for its plan ("days 31 to 60"), one for a total it worked out
itself; each second answer passed. Each send-back is one more call on the composing model.

Two things the replay showed that are not faults of the new code:

- A stand-in once read another run's files and wrote about the wrong business. The number
  rule refused it, the salvage then kept its 85 sentences with no number in them, and the
  check struck 53. Kept as found: salvage passes prose the number rule cannot see, and the
  check is the only guard for it. That answer was set aside and asked again.
- A replay sets stored exhibits (the code of their day) beside today's figures; in one run
  the author, given no break-even by today's code, wrote that none was worked out under a
  stored key figure that gives one. An artefact of the replay.

### Blind readers (step 7)

Two fresh Opus readers a run, ten in all, each given the two versions as A and B (a coin
seeded from the run and the reader), the founder's answers and the code's figures as the
truth, and nothing else. Every quote a reader gave was found word for word in the version
it named; none was set aside.

| Across the five runs | Sections (old) | One author (new) |
| --- | --- | --- |
| Readers who would hand it to the founder | 0 | 10 |
| Statements contradicting the founder or the figures | 48 | 43 |
| Internal contradictions | 55 | 51 |
| Unsupported claims about the outside world | 181 | 93 |
| Filler paragraphs | 161 | 69 |

Contradicting plus unsupported statements were lower in every run (58 to 30, 32 to 18, 33
to 18, 53 to 35, 53 to 35). Internal contradictions were down in three runs, level in one,
and up in one (10 to 12). As in December, most remaining errors sit in what both versions
share: the tables, the 4 Ps, the open questions. The readers are models of the author's
family, and the runs are stored test runs, not fresh reports: the plan's "fresh reports"
needs the paid runs it already provides for.

### Left open

- The verdict gets no send-back (as designed); `verdict_sentences_removed` is recorded.
- A narrative a strategy model sends unasked can still cost one free re-ask through the
  reader checks in `analysis/base.py`, which this session does not own.
- The deleted "say the market size is not established when sizing computed none" was
  partly a facts guard for a fallback summary.
- `compose` reads six findings a section; the price section can give exactly six.
- Notes capped at 120 words may leave positioning's proof quote unfound more often.
- What the author, its rewrite and the two readings cost on a paid run is not measured.
