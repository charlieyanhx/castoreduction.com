# Finding a problem in a report and the code behind it (plan, 2026-12-06)

Status: plan only. Nothing here is built. Second draft: the first was about watching the
service; the owner's point is the content. "Recognizing problem in content and diagnose
which part of the code is causing it so we can fix."

## The idea

Every statement in a report passes through the same seven links, and each link is a piece
of code:

| Link | What it does | The code |
|---|---|---|
| 1. Read | the founder's words become figures | the survey reader and `quantity.py`; or the wording patterns in `revenue_plan.py`, `economics.py`, `founder_costs.py` |
| 2. Find | research finds rivals, prices, counts | the tools and the pages they read |
| 3. Work out | figures are calculated | `economics.figures` and its 55 figure sites, `sizing`, `revenue_plan` |
| 4. Write | a model writes each section from the facts | `research.py`, the section's prompt, the model, up to three attempts |
| 5. Guard | checks reject or let through | the number guard, the rival price check, the review, the audit |
| 6. Compose | verdict, headline, first steps | `compose.py` |
| 7. Print | the page and the PDF | `print/adapter.py`, charts, tiles |

A problem in the content is born at one link. Diagnosing it is finding the first link whose
output is wrong although its input was right. Today that takes a replay of the pipeline,
because a link keeps its output and almost nothing else. Tried on a live report on
2026-12-06: for one sentence the run knows the section, the sections it read, the model
and the seconds. It does not keep what the writer was handed, what it answered, what the
guards rejected, what was replaced, or which pattern read the founder's price.

So the build is one thing done seven times: each link leaves its input, its output, and
the name of the code that did it. Then diagnosis is a walk, and counting is a query.

## What is already there

- An append-only run log with a per-job file, which model calls already report to
  (`treadle/persistence/ledger.py`, `treadle/jobs.py:440-461`, `llm.py:861`). It is off on
  the current pipeline: nothing starts it there (`ledger.py:105-111`).
- Each figure has a key, a formula in words and a basis (`economics._figure`). It does not
  say which function made it or from what.
- Each section's record says which sections it read and who wrote each key
  (`_treadle.facts`).
- `scripts/treadle_number_audit.py` sorts every number on the page into founder,
  arithmetic, data, read from a page, or untraced. It names a class of origin, not code.
- Detectors: the delivery check, the print check, the number guard, the rival price check,
  the audit's strikes.

## Where evidence is lost today

- A section's output is discarded and its error cut to a class name
  (`treadle/isolated.py:86-89`, `treadle/workflow.py:737-742`): "producer raised
  ValueError".
- Composing keeps only its last rejection (`compose.py:496-498`, `:514`).
- Retries leave no trace: the section writer (`research.py:781-813`), `analysis/base.ask`
  (`base.py:226-238`), composing, the chain backoff (`llm.py:838-881`), Gemini moving down
  its model list (`llm.py:628-714`).
- Values are replaced silently: the code's revenue plan by the writer's rows
  (`research.py:753-759`), trade-area figures by an empty list (`:765-771`), the typed
  reading by the wording patterns, and `site_map.py:120`, `analysis/pricing.py:503`,
  `analysis/channels.py:102`.
- No commit, prompt version or model setting is stamped on a report.

## Rules the build must keep

- Provider text may hold secrets, which is why a receipt's error is only a class name
  (`workflow.py:711`, `test_treadle_isolated.py:163-173`). Tracebacks, prompts and answers
  go to an operator-only store on disk, never into the receipt, `attempts[]`, or any text
  a customer can see.
- A receipt's keys are fixed (`isolated.py:138-140`). Everything new travels in side files.
- A worker's temporary directory is deleted as it stops (`isolated.py:102-107`), and a
  killed run leaves its section workers alive in their own sessions. Workers therefore
  write to a per-job directory, never to their temporary one.
- Workers only append lines of JSON. A progress callback gets a fresh interpreter and one
  second (`workflow.py:539-542`): no SQLite and no compression inside a worker.
- `treadle/` is frame and may not import the pack; its count of deferred imports is full.
  The report's verdict is computed in the pack (`customer_pipeline.py:311-316`).
- Prompts hold the founder's answers. The store is deleted with the job or the account,
  and key-shaped strings are removed from tracebacks.

## Steps

### Step 1. Stop losing the error (small, no new store)

Section output to a file per section in a per-job directory, with the stack on a timeout;
the traceback where the producer's exception is caught; every composing rejection with its
reason and the last raw answer; the job id handed to each section process
(`isolated.py:81-89`, `workflow.py:737`, `compose.py:496-514`).

Done when: a section made to raise leaves its message and traceback, and a composing
answer made to fail one check leaves all three reasons.

**Built 2026-12-06.** A run has a folder of its own beside its transcript,
`.transcripts/<job id>/` (or under `CASTOR_TRANSCRIPT_DIR`), opened when the job's
transcript is and served by no route (`treadle/run_files.py`). It holds:

| File | What is in it |
| --- | --- |
| `r<round>-<section>.<time>.log` | Everything the section's process printed, warnings included. A process stopped at its deadline writes every thread's stack first, so a hung section says where it hung. |
| `errors.jsonl` | Each error caught where the record keeps only its class: where, class, message, stack. Sections, detectors, contracts, the composing call, the revenue plan, the run itself. Key-shaped strings are taken out. `treadle/core/section.py` is not touched: it is standard library only by rule, and it already keeps the message. |
| `compose.jsonl` | Each composing attempt: accepted, rejected or salvaged, the reason, and the answer the model gave. |
| `figures.jsonl` | The figures the run was written from, each with its lineage (step 2). |

The report itself now keeps every composing rejection in order (`composition.data.rejections`),
not only the last; it never keeps a rejected answer. The receipt a section returns is
unchanged, and outside a run nothing is written. Section logs are not filtered for keys, so
the folder is to be treated as the keys file is. Not built: removing a folder after 30 days
(`run_files.remove` exists and nothing calls it yet).

### Step 2. Every figure says which code made it and from what (links 1 and 3)

1. `_figure` records its caller on its own: function, file and line. No change at the 55
   call sites.
2. A figure records what it was made from: the keys of the figures it used, or the
   founder's quote with its answer field.
3. The reading path is recorded: typed quantity (with its quote), or the wording path with
   the NAME of the pattern that matched (`_PER_UNIT`, `_CHARGE`, `_OWN_TOTAL`, ...). When a
   price is read wrongly from the wording, the trace names the pattern to fix.
4. The same for `sizing`, `revenue_plan` rows and `founder_costs` lines.

Done when: for any figure in a stored brief, one call prints the tree: this figure, made by
this function, from these figures, read from these words by this pattern.

**Built 2026-12-06** (`packs/market_research_next/analysis/lineage.py`). Asked for only by
a diagnosis: with tracing off the calculator's results are the same objects as before, and
nothing is ever added to a figure a writer or the page sees.

- The caller of `_figure` is recorded on its own: function, file, line.
- Item 1 said "no change at the call sites". That was wrong: the function that makes a
  figure does not know what it was worked out from (`_break_even` is handed a number already
  divided). So each of the 54 calls now says `uses=` (the keys of the figures it used) or
  `read=` (how the founder's words under it were read), and a test reads the source so a
  figure added later cannot leave both out.
- A reading is noted by the reader that made it: the typed figure with its quote and its
  answer, or the match of a wording pattern with the pattern's NAME found from the module
  that holds it (`revenue_plan._CHARGE`, `founder_costs._LINE`, `economics._AVERAGE`).
  Covered: price, the cost of one sale, each fixed-cost line, capacity, the starting
  estimate, the goal, and every figure read in place (wholesale price, planned hire, churn,
  membership, discount, up-front cost).
- The revenue plan's yearly rows name the function that decided them (`_from_money`,
  `_from_customers`, `_from_rate`), not the helpers that shape a row.
- `scripts/treadle_figures.py JOB [figure]` prints it for a stored report, or `--case` for
  a case of the frozen answer set. A run made from now on keeps its own tree, so the command
  says first where today's code gives another value than the report was written from.

Not built: the market-size numbers. `sizing.number` already stores each one's formula,
inputs and citations in the report; the function that made it is not recorded, and since
sizing asks a model it cannot be worked out again for free. It goes with step 3.

What it showed on its first run against stored live reports, before any fix:
one has no figure at all, because no pattern reads a price said in the cost answer in
the form "£120 per walk is the price"; another shows fixed costs of twice what the founder
wrote, an opening total followed by its three parts. `founder_costs._LINE` read four
lines there: the total counted beside its own parts, each amount named by the words
before it. Both reports predate the typed reader. (The figures quoted in this section are
made up to the same shape; the founders' own are not kept in this repository.)

**Fixed the same day**, after running both answer sets through today's survey reader (the
answers themselves are customers' and are not in the repository; the tests use made-up
answers of the same shape). The reader found more than the wording had:

| What the report got wrong | Where | The rule now |
| --- | --- | --- |
| No price from "£120 per walk is the price" | `revenue_plan._PRICE_SAID` | An amount the founder calls the price is the price in any answer (`_CALLED_PRICE`, `_PRICE_IS`), and is not then one of the costs. |
| One cost, said in three answers, added three times: cost of a sale equal to the price, no margin | `quantity.FounderNumbers.unit_costs` | The same amount in the same unit in another answer is the same cost (`_said_once`); the cost answer's own is kept. Two equal amounts in one answer are two costs. |
| Fixed costs of twice the founder's own total | `quantity.fixed_cost_lines`, `founder_costs.fixed_lines` | An amount that names nothing and that at least two lines beside it add up to is their total (`_unnamed_total`, `_without_their_total`). A named cost that equals the rest stays a cost. |
| Cost of a sale under half the founder's own sums: the typed costs were in two units the price was not per, and the first amount the wording found after "costs about" stood in | `economics.unit_cost` | Typed costs that cannot be put in the unit sold give no figure, and the review page says so and asks. |
| A margin, "I keep about £6 a sale", read as a goal of £6 a year | `quantity._checked` | A goal is an amount for a period: one per sale is refused. |

Every stored report was worked out before and after: only these two changed. The frozen
answer set is unchanged (70 right, 1 asked, none wrong).

### Built out of order, 2026-12-09: each fault with its layer, and a tally of outside calls

Asked for by the owner: when a tool fails or the orchestrator fails, say which, so faults
can be sorted and counted. It is a first piece of steps 5 and 7 for the two layers a report
depends on before any sentence is written.

A fault is entered where it is found, with five things:

- **Layer.** `tool`: anything that fetches from outside (a search, the page reader, the
  map, a data table, the model call). `orchestrator`: whatever decides what is called, how
  many steps, on what budget, what is handed on and when to stop. `reader`: a model's
  judgement of what it was given. `rule`: code working a figure out. `input`: what the
  founder gave. `unsorted`: caught where nothing says which.
- **How it showed.** `loud` (an error), `quiet` (nothing came back and the run went on),
  `plausible` (an answer that looked right and was not what was asked for).
- **The tool**, when one is to blame, **where** it was caught, and **the effect** on the
  report.

What a run now keeps in its folder, beside `errors.jsonl` and `figures.jsonl`:

| File | One line for | Written by |
|---|---|---|
| `tools.jsonl` | each outside call: tool, outcome (ok, empty, failed), time, what was asked | `open_tools.recorded`, round every tool `research_tools` hands out; `analysis/base.http_json` and `uk_area._get`, by host and never by address |
| `faults.jsonl` | each fault, with its layer | `run_files.fault`; a failed call enters one itself; `run_files.note_exception` enters one for an error that is caught and passed over |
| `research.jsonl` | each researcher: steps taken of those it had, why it stopped, tools called, leads handed, pages opened by it and by code, notes folded, calls left | `research._keep_research` |

Every line carries the section that wrote it (`TREADLE_RUN_TASK`, set for a section's
process). An address is kept as its host and path, never with what follows a "?" or with a
name and password before the host, since a key travels there under more names than a list
can hold. A request a tool makes itself is marked `inside` that tool: it is part of the
tool's call, it is not counted as a call more, and when it fails the fault is the tool's.
An error caught and passed over is entered as quiet under the layer its catcher names; the
error a section, a task or a run stopped on is entered as loud and unsorted. An empty answer is counted and not called a fault: nothing here can tell "none"
from "none found", and the tally is where that shows.

Read back with `scripts/treadle_faults.py <start of the run's id>`: the faults under each
layer, the calls for each tool as ok / empty / failed with the time spent, and a line for
each researcher (`treadle/run_faults.py`).

Entered so far: a failed or raising tool call; a page whose address led elsewhere; a failed
direct request; a model answer cut off and asked again; a budget that ran out, with what
had been spent; a researcher that stopped before it finished; leads left unopened for want
of calls; a lead search that broke; a rival pricing could not price, under the layer to
blame.

Not yet: model calls are not in the tally (the ledger counts them); a tool of the host's
that makes several requests of its own is one call; nothing enters a `reader`, `rule` or
`input` fault yet, since the delivery check, the guards and the audit keep their findings
elsewhere (step 5 joins them); a run made before this date kept none of it, and the script
says so and does not report "no faults".

### Step 3. The writer, the guards and the composer leave their evidence (links 4 to 6)

1. Switch the run log on in each section process, with the job id and the section.
2. For every model call: its purpose ("revenue.writer"), the prompt's version, the facts
   handed over and the answer, for every attempt. Stored once per shared block and
   compressed; about 1 to 3 MB a report.
3. Every guard decision with its reason: the number guard says why it let each number
   through (in the facts, in the founder's answers, or the product of which two) or why it
   refused; the rival price check; the audit's strikes and whether each was removed.
4. Every retry with what was wrong with the attempt before; every replaced value with what
   replaced it and why, through one helper.
5. The model that answered, not only the one asked for (`models.py:105`).
6. The report stamped with the commit, a hash of each prompt, and the model settings.

Done when: any sentence in a delivered report can be set beside what its writer was given
and what it answered, and any number beside the reason a guard let it through.

### Step 4. The printer says where each thing on the page came from (link 7)

Each block the print adapter builds (tile, chart, table cell, paragraph) carries the path
in the result it was built from and the adapter function that built it.

Done when: a wrong label or figure on the page is placed as "right in the result, changed
by this adapter function" or "already wrong in the result".

### Step 5. Recognise: one list of problems for each report, each with its exact place

1. Every detector writes to one list, each finding with section, field and sentence: the
   delivery check, the print check, guard rejections that a retry got past, the audit's
   strikes (removed or left in), numbers the audit could not trace.
2. A claim ledger for numbers, which replaces pattern-by-pattern checks: every number on
   the page is resolved to a named figure, a founder's quote or a research record; one
   that resolves to none, or to a figure with another value, is a finding. Two sections
   giving two values for one named figure is a finding.
3. Across reports: the same sentence in reports for different businesses (template text);
   two runs of one brief that differ in a label the code branches on, or in a figure.
4. Problems a person finds (the owner reading, a founder's feedback) go into the same list
   with the sentence quoted.
5. A verdict for the report, good, degraded or failed, is the summary of its list,
   recomputed after a workshop rewrite.

Done when: the eight reports refereed on 2026-12-02 are run through it and the share of
the referee's 232 findings that the list already holds is known. That share is the measure
of how much the product recognises on its own.

### Step 6. Diagnose: "why does the report say this?"

`scripts/treadle_why.py JOB "text"` walks the links backwards from the page:

1. Finds the place on the page and, through step 4, the place in the result.
2. Shows the call that wrote it and every earlier attempt.
3. Sets the claim against what the writer was handed, and names the link at fault:
   - handed to the writer with this value: the fault is upstream; follow the figure's tree
     (step 2) to the function or the pattern that produced it;
   - handed over with another value: the writer changed it; names the prompt and the guard
     that let it through, with the guard's reason;
   - not handed over but the product or sum of things that were: the writer worked it out;
     names the prompt and the guard's allowance;
   - in the research records: names the tool and the page;
   - nowhere: the writer made it up; names the prompt, and says the audit did not strike it;
   - right in the result and wrong on the page: names the adapter function.
4. Ends with file and line, the prompt or pattern by name, and the commit.

Done when: each of the root causes from the 2026-12-02 review, reproduced on a fresh run,
is placed at its link by the command without a person reading code.

### Step 7. Count by code, fix, and prove the fix without paying

1. A ledger of problems keyed by link, file and function (or prompt, or pattern). The
   table that matters: which code produces the most problems, this week and over time.
2. Replay of any code-only link on stored runs with the code as it now is: the readers and
   the calculator, the guards, composing's checks, the delivery check, the printer. A fix
   to code is shown before and after on every stored report, for nothing.
3. A fixed problem leaves its stored input behind as a regression case, as the frozen
   answer set does for the reading.
4. A fix to a prompt cannot be replayed free. It is judged by the count for that prompt
   over the next real runs.

## Order

1 and 2 first: small, pure code, and useful the day they land (which pattern read this
price; why did this section fail). Then 3, the largest, on which 6 depends. 4 and 5 can go
beside 3. Then 6 and 7.

## Later, not part of this plan

Watching the service: a checker for keys, stuck jobs and spend with alerts; a spend record
for every call on the keys; a daily scored report; an operator page. Worth building, and
it reads the same records, but it does not find problems in content.

## Decisions for the owner

1. How long what the writer was given and answered is kept (it holds founders' answers):
   30 days suggested, deleted with the job.
2. Which branch: on top of `fix/report-errors-1201` suggested.
3. Whether a person's finding is filed from the report page (a product file) or from a
   command for now: a command suggested.

## What would break

`test_treadle_isolated.py:163-173` (no secret in a receipt) and `:175-187` (a hung task
stopped within two seconds); the frame test; `test_treadle_render_plain.py:16` if a
failure reason's text changes; tests that assert the shape of a figure or of the
composition envelope.
