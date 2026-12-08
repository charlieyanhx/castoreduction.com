# Fewer questions, by one principle (2026-12-08)

A check question now has to be answered before a report starts
(READINGS_PASS_2026-12-07.md), so every needless one is a cost to a founder. There were 46
across the 25 answer sets in the current survey's shape, and one founder in 25 was asked
nothing.

## What was picked, and what was not

The first plan was five rules, one for each way a reader had gone wrong: a count with
"each", an amount in brackets, "so" after a rate, a yearly bill, a cost repeated. Each
would have fixed its own wording and none of them the next one.

What the cases have in common is that the founder had usually already said which reading
was right, somewhere else in their answers. So one principle was built in their place:

> **Where the founder gives their own summary of a figure, the reading that agrees with
> it stands, and nothing is asked.**

It is the same sentence for every figure, it can be said to a founder ("this agrees with
your own figure for a month"), and it does not care why a reader went wrong.

| The founder's own summary | Settles | Where |
| --- | --- | --- |
| Their figure for a month of costs, or a ceiling on it ("under £50") | which reading of the fixed costs stands; when both agree with it, the nearer | `founder_costs.stated_total`, `fixed_lines` |
| Their all-in total for one sale, said so or simply the sum of the parts after it | which reading of the cost of a sale stands | `FounderNumbers.own_unit_total`, `economics.unit_cost` |
| What they say a sale comes to on average, when they list several prices | which price is used: twelve founders in 25 list more than one, and the first was taken | `FounderNumbers.price` |

The read-back shows the figure in use and says it agrees with the founder's own; a
correction or an answer from the founder is still their latest word and stands over all of
it.

Three smaller things follow from the same idea, that the founder's words say what a figure
is: a cost read from the answer about how customers find the business is the cost of
winning one, not a cost of each sale; a limit read from the capacity answer ("200 clinics
before we need to hire") is that answer's figure, so nothing more is asked; and a capacity
said "at first" is a starting estimate, not a limit.

## One question about the unit

Half of what was left asked the founder to work a figure out again because it was given
"per lesson" beside a price "per student". All that is in doubt there is whether the two
are the same sale. So those are one question, "Is one student one lesson?", and yes is one
tick. It stands for every figure in that unit, and it is kept as the sentence the founder
agreed to (`quantity.same_unit_sentence`), which code reads back as a ratio of one. Any
other answer falls back to asking for each figure; "I don't know yet" is said of each.

## An answer is read once

Found by walking the survey in a browser. The founder ticked yes to the unit question, the
save read every answer again, the reader this time called the price's unit something
else, and the yes tied nothing. The reader does not give the same answer twice, so
re-reading unchanged words is how a founder who settles one figure finds another changed.
Now what was read from an answer stands until that answer changes, and a save reads only
what was typed since (`quantity_reader.read(earlier=...)`).

## The count

Every answer set was run again on the readings kept from the 7th, which costs nothing, and
the 25 were then read a second time (the reader is free) to see what a different reading
of the same words does.

| | Before | After, reading of the 7th | After, reading of the 8th |
| --- | --- | --- | --- |
| Questions across 25 founders | 46 | 25 | 26 |
| Of those, one tick to answer | 0 | 7 | 9 |
| Founders asked nothing | 1 | 10 | 9 |

Nine founders' figures changed, each to the figure the founder had stated themselves. The
frozen answer set is unchanged (70 right, 1 asked, none wrong).

Between the two readings, 4 figures of 125 came out differently, and each of the four is
asked about in the reading where it differs: none reaches a report unasked. That measures
what the reader's own variation can do. It does not measure a figure both readings get
wrong the same way; those were looked for by reading the first pass against the founders'
words, and the second reading was not read through in the same way.

## What the principle does not cover

- A founder who gives no summary: two readings that disagree are still asked about.
- A founder whose own summary agrees with neither reading: asked, as it should be.
- A summary that includes more than the figure (a month's costs that count stock as well
  as rent) agrees with neither reading, so it settles nothing; it does no harm.
- Several prices and no stated average: the first is still used and nothing says so.
