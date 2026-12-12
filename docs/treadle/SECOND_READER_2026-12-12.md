# A second reader for the reach labels (plan item 1b, 2026-12-12)

Designed by a Fable subagent (read only); two changes made on building, marked "Built:".

## Purpose

The survey's free reader (Gemini, `reach_reader.read`, prompt `SYSTEM`) reads a founder's typed answers into the reach record. Asked the same answers again, it gives three labels differently: where the customers are (point, region, country, world), who is there (residents, visitors, both), and what moves (customer, business, goods, information). Sets A to E hold eleven such flips (session notes, unseen-sets-1211.md). Each of these labels picks a method: a catchment or a market, households or people present, a map search or a web search. A wrong one in silence sends the whole report to the wrong place.

This design adds a second reader from another provider, Claude Haiku 5.5 (`claude-haiku-5-5`), that reads the same answers with the same prompt. Where the two agree on a label, it stands. Where they differ, the founder is asked on the review page. No code decides which reader is right.

## The rule

A label is used when it can be checked or two independent readers agree. It is asked when they do not. Word lists that decide what something is were wrong both ways, three times. So: structure, two readers, and the founder's confirmation. Never a word list to break a tie, and never an average or a pick between two readings.

## Decisions

**1. Readings are compared as sets of labels, on the accepted records, not way by way.**
Both raw answers go through `reach.accepted` first. That drops any way that does not quote the founder, folds repeated ways (`_add`), and applies the one structural rule already there (a region with a distance is a point). Then, over the ways sold today (`now()` plus unplaced ways marked now):
- moves: the set of `moves` in each record. Different sets are a "moves" disagreement.
- where: for each `moves` value both records hold, the set of `where` under it (an unplaced way counts as "not said"). Different sets are a "where" disagreement for that value.
- present: for each shared `moves` value, the set of `present` under it. Different sets are a "present" disagreement.

Reason: ways cannot be matched one to one without judging whether two quotes mean the same thing, which is the judgement this design refuses to give to code. The two readers often quote different words for the same way, split one delivery round into three ways, or list them in another order. Sets ignore order, count and quote. A way one reader gives and the other does not is a moves disagreement when its `moves` value is absent from the other record (courier papers read as a goods way). When the value is present in both (two shops against one), it is not a label difference and is not asked. Where and present are compared only under shared `moves` values, so one missing way does not raise three questions. This lives in one pure function, `reach.differences(first, second)`, with no text matching in it.

**2. One question for each differing label, beside the existing question, all under the key "reach".**
`reach.questions` is unchanged: it speaks about one record. A new `reach.label_questions(first, second)` returns at most three questions (what moves, where, who is there), each `{"key": "reach", "what", "ask", "label", "covers"}`. `reach_payload` appends them to what `reach.questions` returned. The page already prints every `q.ask`. They sit beside the existing question because they are about different things: the existing one says a way has no place or two answers are at odds, a label question says two readings of the same words differ. The later questions in `reach_payload` (a place not on the map, a doubted place, how far) keep waiting until nothing else is asked, as today, and they still run after the ticks are saved. Each question quotes the `said` of the ways involved, from both records. Both were checked against the founder's words by `accepted`, so every quote is theirs. No question names a model or says "AI".

**3. The founder answers by ticking, and a disputed label arrives unchosen.**
The ticks gain a "Who is there to buy" select: people who live or work nearby, visitors passing through, both. `read()` in `reachRow` always sends `present`, which also ends the silent reset to "residents" on every save. For a disputed label, `reach_payload` marks the ways it covers with `"open": ["where"]` (or "present", "moves"), and the page shows that select at "Choose…", as it already does for a way read with no place. The page cannot be saved, and the report cannot start, until it is chosen. Reason: today pressing "Run the full report" saves the page as it stands, which would turn the free reader's label into the founder's tick without their having chosen it.
`set_reach` changes: while a present question is open, refuse a way that sends no `present` (today a missing one becomes "residents"); on success keep `session["reach_settled"] = {"labels": [...], "at": time}` so the record shows the founder settled them. A way only the second reader found is not added as a row. Its question quotes it and the founder adds it with "Add another way" if it is true.

**4. The second reading is kept inside `reach_reading`, stamped with the same digest.**
`read_reach` reads with the free reader as today, then calls the second reader only when all of these hold: the free reading is available and holds a way sold today; nothing is ticked (`reach_ticked` stands over any reading, so paying would buy nothing); and no second reading with this `read_from` is already kept. A second reading that answered is never asked again for the same words, even with `force=True` (force re-reads the free reader only). One that could not be reached is tried again under the existing `_RETRY_AFTER_S` rule, three times at most for one digest. So there is one paid answer per change of the founder's words. Differences are not stored. They are worked out from the two kept records each time the page is built, which costs nothing.

**5. When a reader is not reachable.**
Haiku not reachable (no key, switched off, error, timeout, no JSON): the free reader's labels stand, `second.available` is false, nothing is asked on its account, and the record handed to the run says the second reading was missing. A second reading in which no way survives `accepted` is treated the same way and marked `"usable": false`: a reader that quoted nothing has not read. Free reader not reachable: Haiku is not called. One reading alone gives no agreement, and the page already asks the founder to tick, which needs no reader. Behaviour is as today.

Built: the switch is `TREADLE_SECOND_READER` (on unless set to 0, false or no), not `llm.paid_backend_allowed`. That gate keeps a throttled free chain off the paid key; the survey server need not run with `LLM_ALLOW_PAID`, and gating on it would leave every second reading missing in silence.

**6. The free reader's record is the record. Only labels are compared.**
When the labels agree and other fields differ (names, within, distance, buyers, sells, currency), the free reader's record stands as today. Reason: those fields have their own checks (the map, the founder's own number, the money question). When labels differ, the free reader's record fills the ticks with the disputed selects left unchosen, and the question is asked. Nothing is merged across the two records.

**7. Scoring: questions carry `covers`, and the scorer counts "questioned" apart from the verdict.**
Each label question lists the checks it settles: where covers ways, method, rivals; moves covers ways, rivals; present covers present. In `line_set.judged`, a check is "asked" when some reach question covers it. A question with no `covers` keeps today's meaning (ways, method, rivals), so every existing verdict is unchanged. `seen` takes the second raw from `raws["reach_second"]`. With the key absent it scores one reader, exactly as today. With the key present and null, the second reader was unreachable. Because `judged` returns "right" before it looks at "asked", each scored entry also gains `"questioned": true` when a question covers it. That is the only way to see a right label that was asked anyway.

**8. Measurement: 100 calls, under one dollar.** See the last but one section.

**9. Thinking: the same call path, `_call_anthropic`, with `max_tokens` 6000.**
A seam `haiku_model(system, user)` with the same contract as the free reader's: a parsed dict or None, never raising. It checks `backend_configured("anthropic")` and the switch, calls `_call_anthropic(system, user, 6000, "claude-haiku-5-5")`, keeps the served model for `read_by`, parses with `_parse_payload_ex`, and adds the tokens to `llm.usage` (`_call_anthropic` returns them and does not add them itself). Reason for the shared path: it already sends adaptive thinking with `JSON_EFFORT`, drops the thinking blocks, bounds the timeout, and charges the run budget. For this model `_call_anthropic` raises the limit to 18,000 so thinking has room. The free reader also uses 6000. These labels are judgement calls, so thinking stays on at medium effort.

Built: the seam lives in `reach_reader.py` (`haiku_model`, `second_served_by`), not beside `ask_gemini` in `quantity_reader.py`, which another session owns. `reach_reader.read` takes its `read_by` from whichever seam served.

**10. Tests first.** See Tests.

## Data shapes

Session (`reach_reading`, new parts marked):

```json
{"reach": {"ways": []}, "refused": [], "read_from": "3f0c…", "available": true,
 "read_by": "gemini-3.5-flash", "tried_at": 1797000000.0,
 "second": {"reach": {"ways": []}, "refused": [], "read_from": "3f0c…", "available": true,
            "usable": true, "read_by": "claude-haiku-5-5", "tried_at": 1797000004.2, "tries": 1}}
```

`session["reach_settled"]`: `{"labels": ["where"], "at": 1797000100.0}`, written by `set_reach`.

A label question in `reach_payload(...)["questions"]`:

```json
{"key": "reach", "label": "where", "what": "where these customers are",
 "covers": ["ways", "method", "rivals"], "ask": "…"}
```

A disputed way in `reach_payload(...)["ways"]` carries `"open": ["where"]`. The survey record handed to a run gains, beside `"reach"`:

```json
{"reach_readers": {"first": "gemini-3.5-flash", "second": "claude-haiku-5-5",
                   "second_missing": false, "differed": ["where"], "settled_by": "founder"}}
```

Line set recordings (`tests/treadle/lines/answers.json`, each case): `"reach_second"` holds the second reader's raw answer (null when unreachable), and `"read_by"` gains `"reach_second"`. `line_set.read` takes a third model, `second_model=None`. With none given it records nothing new.

## Questions as the founder sees them

A made-up business: Brindle Wash, a laundry service in the made-up county of Westfold. The founder wrote "we collect from your door and bring it back folded" and "customers in Harrowmere, Tillby, Oxcombe and Senlow, all over Westfold".

What moves (one reading goods, the other business):
> You said "we collect from your door and bring it back folded". We read this two ways: that it is sent or delivered to the customer, or that you go to the customer and do the work there. Choose which is true under "How customers get it" below.

What moves, a way only one reading found (a made-up visa agency, Larkfield Visas):
> You said "we courier the stamped papers back". One reading took this as a separate way of selling, sent or delivered. If customers can buy that way, add it below. If it is part of the same sale, leave it out.

Where (point against region):
> You said "customers in Harrowmere, Tillby, Oxcombe and Senlow, all over Westfold". We read this two ways: around those named places, or across the whole of Westfold. Choose which is true under "Where those customers are" below. This decides whether the report counts people round each town or across the region.

Who is there (a made-up festival stall, Juniper Ridge Felt):
> You said "families up from the city for the festival week". We read this two ways: that your customers live or are based there, or that they are both locals and visitors. Choose which is true under "Who is there to buy" below. Visitors are not counted from the households nearby.

The label phrases come from one fixed table in `reach.py`, keyed by label value, next to `_SAID` and `REACH_WHERE`. They are fixed wording for the output. They are not lists that read the founder's text.

## Failure modes

| What happens | What the engine does |
|---|---|
| Haiku has no key, is switched off, errors, times out or returns no JSON | Free labels stand. `second.available` false. `second_missing` true on the run's record. Nothing asked for it. |
| Haiku answers but no way quotes the founder | Same as missing, with `usable` false. |
| Free reader unreachable | Haiku not called. The page asks the founder to tick, as today. |
| Both readers agree on a wrong label | It stands, wrong, in silence. Two readers cannot see this. The measurement counts it. |
| Readers differ and the founder leaves the page | The report does not start: the select is unchosen and the start gate sees the question. |
| Founder edits an answer | The digest changes. Both readings are stale, both are read again, one paid call. |
| Founder has already ticked | The second reader is not called. The ticks stand. |
| The review page is loaded many times | No call: both readings are kept under the digest. |
| A label question is open and an old page posts no `present` | `set_reach` refuses, saying which choice is missing. |
| Haiku is slow | The review page waits for both reads in turn, bounded by `_bounded_timeout`. On timeout, as missing. |

## Tests (written first, stubbed models, no network)

Comparison (`reach.differences`, `reach.label_questions`):
1. Same ways in another order: no difference.
2. One reader splits a delivery round into three ways, the other gives one, same labels: no difference.
3. Six towns as point against region: one where question that quotes the founder and covers ways, method, rivals.
4. Residents against both: one present question that covers present only.
5. Goods against business for one sale: one moves question, and no where question for it.
6. An extra goods way in one reading only: one moves question that quotes that way's words.
7. Two shops against one shop, same labels: nothing asked.
8. A region with a distance in one reading and a point in the other: no difference (`accepted` already makes them the same).
9. All three labels differ: three questions, in the order moves, where, present.
10. No question text holds a model name.

Session (`read_reach`, `reach_payload`, `set_reach`):
11. Two reads of the same words call the second reader once, and `force=True` does not call it again.
12. A changed answer calls both again.
13. Second reader returns None: no label question, `second.available` false, `second_missing` true on the run's record.
14. Free reader returns None: the second reader is not called.
15. A ticked record: the second reader is not called and nothing is asked.
16. A second reading with every quote refused: treated as missing.
17. A disputed label arrives in `ways` with `open`, and the existing question still shows beside it.
18. `set_reach` keeps `present` as sent, refuses a missing `present` while that question is open, and writes `reach_settled`. After it, no label question remains.
19. `read_by` of each reading names the model that served it.
20. An unreachable second reader is tried at most three times for one digest.

Seam (`haiku_model`, with `_call_anthropic` patched): returns None with no key or when switched off; returns None and does not raise on an exception; adds the tokens to `llm.usage`; keeps the served model.

Scoring (`line_set`):
21. With no `reach_second` in the recording, every verdict equals the baseline.
22. A wrong `ways` with a where question scores asked. A wrong `present` scores asked only with a present question.
23. A right label under a question scores right and carries `questioned`.
24. A moves question does not make `method` asked.

Page (`web/survey.js`): the present select shows the record's value, is sent on save, and a way marked open cannot be saved until chosen.

## Measurement plan and cost

Cases: the 52 line set cases (`tests/treadle/lines/cases.json`) and the 48 businesses of unseen sets A to D (`set_a..d.json`), 100 in all. The free reader's side is the recorded answer already held (`answers.json`, `answers_a..d.json`). It is not asked again. Haiku is called once per business, on the reach prompt only. The unseen folder is read only: the second raws are written to a new folder and joined in memory.

Tokens for one call: `SYSTEM` is 4,657 characters, about 1,150 tokens. The answers payload is about 1,000 characters on average and 1,850 at most in the line set, and longer in the unseen sets, some in other scripts, so 300 to 750 tokens. Input is about 1,900 tokens at the high end. Output is a JSON answer of 300 to 600 tokens plus thinking, taken as 2,000 in all.

| | Input | Output | Cost |
|---|---|---|---|
| One call, expected | 1,900 tokens, $0.00019 | 2,000 tokens, $0.0010 | about $0.0012 |
| One call, at the limit | 1,900 tokens | 18,000 tokens, $0.0090 | $0.0092 |
| 100 calls, expected | | | about $0.12 |
| 100 calls, every one at the limit | | | $0.92 |

Even the worst case is under one dollar. The script still stops when its ledger reaches $0.90, and prints calls, tokens and dollars at the end.

What is reported, for the checks ways, method, rivals and present, scored once with one reader and once with two:
- flips caught: wrong with one reader, asked with two;
- cost: right and questioned (a question the founder did not need), and the number of businesses asked at least one label question;
- failures: wrong with both (the readers agreed on a wrong label, or the fault was not in a label);
- by label: how many questions were about where, present and moves;
- reachability: how many calls returned nothing, and the model that served each.

The known flips are listed by name, with what Haiku read for each. The decision to ship follows from these counts: flips caught against needless questions, and no label that was right with one reader may become wrong with two.

## Built after review (three rounds, python-reviewer on Opus)

- A way only the second reading gives (of a kind the first gives none of) arrives on the page as a row whose kind is left to choose, or to remove (`reach.only_second`). Without it, pressing Run settled the question for the free reading.
- Ticks carry back a token for the label questions the page showed (`settle`, sent as `seen` on each way, over both readings and the labels). Ticks from a page that did not show the question are refused ("read again"), and the page fetches itself afresh.
- The free reading is saved before the second is asked. The paid call is claimed first (`pending`, held for `_SECOND_CLAIM_S`, 300 s), so a second request does not pay again; a call that raises leaves a counted try, not a pending one. While a try is under way the start gate holds ("still being read") and ticks are refused. What the founder saves about reach meanwhile (ticks, settled labels, money, confirmed places) is kept when the answer is written.
- A way the free reading left unplaced is asked about by its own question; only what it did place is compared for where.
- Who is there is compared by who it covers: locals on one way and visitors on another is the same reading as one way for both.
- The line set counts `questioned` only for label questions, and only when a second reading was given.

## Measured (2026-12-11, offline scoring of one Haiku reading per business)

The free side is the free reader's recorded answer (tests/treadle/lines/answers.json, unseen answers_a..d.json); the second side one Claude Haiku 5.5 reading each, kept in out/spectrum-1208/second-reader-1212/. Checks scored: ways, method, rivals, who is there.

| Set | Label checks | Wrong with one reader | Became a question | Still wrong | Right, asked anyway | Right became wrong | Businesses asked |
|---|---|---|---|---|---|---|---|
| Line set (52) | 96 | 0 | 0 | 0 | 1 | 0 | 3 |
| Unseen A (12) | 25 | 0 | 0 | 0 | 2 | 0 | 1 |
| Unseen B (12) | 21 | 3 | 3 | 0 | 2 | 0 | 5 |
| Unseen C (12) | 18 | 2 | 2 | 0 | 2 | 0 | 5 |
| Unseen D (12) | 28 | 5 | 0 | 5 | 0 | 0 | 0 |
| All (100) | 188 | 10 | 5 | 5 | 7 | 0 | 14 |

- Became questions: a list of towns across a county (where), one delivery round split by place (where), two festival or island stays (who is there), papers sent by courier (an extra goods way).
- Still wrong, both readers alike: laundry collected and returned (goods against business), summer-house areas across three municipalities (point against region), "one country only (its cities)" (point against country). One prompt read by two models makes the same mistake: these are the instruction's, not the reader's noise.
- Right labels asked anyway: 4 businesses (what moves twice, where twice). By each case's own point on the line, three further questions about who is there (not scored) caught a wrong free label.
- 101 calls, 190,745 tokens in and 94,082 out, $0.066; none unreachable. About $0.0007 for one founder's survey.

Then the free reader was asked three more times for each business (free; 300 readings, all served by gemini-3.6-flash), and each of the four askings scored against the same Haiku reading: 752 label checks, 37 wrong with the free reader alone, 17 of them became questions, 20 stayed wrong, 27 right checks asked anyway (about 7 an asking, as above). Only two checks flip between askings (a stay read as both or as visitors; papers by courier as an extra goods way): every one of their five wrong askings became a question. The 20 that stayed are three businesses wrong on every asking with both readers: a second reader catches a reader's noise, not a definition both readers follow the same way.

The cost of each Haiku reading is kept on it (`reach_reading["second"]["spent"]`, added up over tries) and on the process's total, where the operator's meter reads every paid call. With one report at a time a report runs in the survey server's process, and its audit and author steps are priced by the change in that total (`customer_pipeline._costed`), so a survey call made during those steps is counted in that step's cost, as the attachment reader's calls already are. That is the step's way of measuring, not this reader's, and is left open.

## What is not done

- No tie is broken by code, a third reader, or a word list. The founder breaks it.
- `buyers`, `when`, names, within and distance are not compared. They can be added to `differences` the same way if the measurement shows flips there.
- The quantity reader has no second reader.
- The two readings are not merged, and Haiku's reading is never used alone.
- A label both readers get wrong is not caught. Only the founder's check of the lines on the review page can catch it.
- No change to the `SYSTEM` prompt. Both readers get the same text, so a difference is a difference of reading and not of instruction.
- A run that did not come through the survey (`reach_reader.with_record`: a script, a stored brief) has no founder to ask and reads with the free reader alone, as before.
- The "what moves" definition for collect and return (laundry, carpets) is still open. This design turns that flip into a question. It does not settle the definition.
- Two ways of one kind with their labels swapped between the readers (a shop at a point and a stall across a region, against the other way round), and two who-is-there mixes that cover the same people, compare equal: the comparison is by sets.
- Whole-session writes: an answer the founder edits during the second reader's call can be written over by the older copy when the call returns, as with the free reader's call; Haiku widens the window. A process that dies during the call leaves the start held for up to five minutes.
- The cost is added to the process's usage total; where the survey and a report share a process, a survey's cents could appear on that report's receipt (not traced).
