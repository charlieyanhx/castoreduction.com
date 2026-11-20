# Competitor dimensions: why direct and indirect is not enough

Status: needed, not built. Decided 2026-11-19 to build after the 2026-11-20 beta, on a
side branch, judged against a labelled answer set. Target: `packs/market_research_next`
(the competitive landscape section and what reads it).

## The need

A founder asks "who will my customers choose instead of me, and why?". The report answers
with a list of rivals, each labelled `direct` or `indirect`. That label is the only thing
code, the other sections and the reader get, and it cannot carry the answer.

Competition is not a two-way split. Two things vary independently:

- **What is offered.** The same item, a similar one, a different item that meets the same
  need (a substitute), or nothing at all (doing it yourself, carrying on as now).
- **How the customer gets it: access.** Where it is and how far, in person or online, how
  fast, what it costs, and how much effort it takes (booking, travel, a contract, waiting).

A rival selling the very same refills by post competes for the same households as a
refill shop on the high street, but through different access. A supermarket's ordinary
bottled cleaner competes for the same need with a different item and easier access. A
council's free bulk-waste collection competes with a paid junk-removal van on price and
effort. One word cannot say any of this, so it says something arbitrary.

## The evidence (2026-11-19)

The landscape output's only rule is `"kind": "direct | indirect"`. Neither word is
defined in the output contract (`research.py` `METRICS_CONTRACTS`), the writer's
instructions (`writer_prompt.py`) or the planner's instructions (`prep.py`). The planner's
contract names only the deliverables "Direct competitors" and "Indirect alternatives and
status quo".

Once in-person ventures began meeting rivals that sell online (the channel fix of the same
day), the writer used the label as a stand-in for channel. Across five in-person re-runs
(bike servicing, office plants, junk removal, cafe, golf studio):

| Label, channel | Count | Examples |
|---|---|---|
| direct, in person | 18 | Halfords; "The independent shops on Otley Road in Headingley" |
| indirect, online | 11 of 11 | Trade Coffee (cafe), Beards & Daisies (office plants), Trackman (golf) |
| direct, both | 2 | Coava Coffee Roasters |
| indirect, both | 2 | the City of Chandler bulk trash service, Blue Bottle |

What went wrong:

- Every online rival was "indirect", including sellers of the same item to the same
  buyers. The online threat is understated, and pricing ranks those rivals last.
- Rivals and alternatives are mixed. Doing it yourself, a council service and a
  supermarket shelf sit in the same list as rival businesses.
- A founder's phrase became a rival: "The independent shops on Otley Road in Headingley"
  is a group, not a business, and cannot be priced.
- Off-target leads were kept: online bike-parts shops were listed for a mobile
  bike-servicing van, which they do not compete with.
- The label is the model's choice each run, and this report's experience is that runs
  disagree most where code trusts a model's label.

## What each rival should carry

| Dimension | Question | Decided by |
|---|---|---|
| Need | Does it serve the same job for the customer? same / partly / no | writer, with a one-line reason quoting a page it read |
| Offer | Same item, similar, different (substitute), or none (status quo, do it yourself)? | writer, with a reason |
| Customers | The same buyers: business or consumer, segment, price tier? | writer, checked against the founder's stated buyer |
| Access: channel | In person, online, or both | writer (`channel`, added 2026-11-19) |
| Access: distance | How far from the venture | code, from the Places location |
| Access: price | Cheaper, similar or dearer than the founder | code, from the pricing comparison |
| Access: effort | Booking, travel, contract, waiting | writer |

## The label, worked out in code

Code derives the label from the dimensions instead of asking the writer for it. The
levels follow the textbook levels of competition (product form, category, generic,
budget), with access as its own axis:

- **direct**: same need, same or similar offer, same buyers, comparable access (same
  channel, within reach, similar price);
- **close**: same offer and buyers, different access (another channel, further away,
  another price tier). The refill seller that posts is here;
- **substitute**: a different item for the same need;
- **status quo**: doing nothing or doing it yourself;
- **not a competitor**: a different need. The online parts shops are here.

The report shows a grid (who, what, how they reach your customer, the label) instead of a
list, so a founder can disagree with one dimension rather than a word.

## What reads it

- Pricing compares the founder with direct and close rivals: the same item, whatever the
  access.
- The local count and the obtainable share count direct rivals within reach.
- Five forces reads substitutes and status quo as substitutes, direct and close rivals as
  rivalry.
- Positioning names its primary competitor from the direct rivals.

## How we will know it works

1. **A labelled answer set.** For each brief, a person who knows the trade marks a few
   rivals: ones the report must find (the founder's named rival, as direct), ones it must
   place (a refill seller by post as close, bottled cleaner as a substitute) and ones it
   must leave out (parts shops for a servicing van). This extends the answer keys in
   `packs/market_research_next/eval` and needs fresh briefs, since the current fourteen
   have been seen while fixing.
2. **Stability.** The same brief run twice should agree on each rival's dimensions and
   label. Measure agreement before and after; moving the label into code should raise it.
3. **Rules code enforces.** A business Places found within reach, in the same trade, is
   never "not a competitor". A status quo entry is never priced. A group phrase is not a
   business. Every writer dimension carries a reason from a page the research read.
4. **A person reads it.** Read the grid in 5 to 10 beta reports and record disagreements;
   the testers' reactions are the real test.

## Not before the beta

This changes the landscape output and four sections that read it, so it waits until
after 2026-11-20. Until then the known weakness stands: online rivals are labelled
indirect, and pricing ranks them last except for the one place it keeps for an online
rival.
