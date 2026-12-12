# Every business on a line, every number with a basis (2026-12-08)

## Why

A partner ran an online-only business through the report and was given physical rivals.
The cause was a word list: the founder wrote that the business had no physical premises,
"physical" was on the list of in-person words, and a map search ran around a sentence.
Looking for more of the same turned into two audits of the whole research engine, done in
session with no paid calls.

## What was found

**The engine sorts where it should measure.** About 110 places decide something by a
property of the business as a yes or no, a fixed list, a threshold, a default or a word
list. A business near the edge of a box, or in two boxes, gets the wrong tools.

**Most of what it decides has no stated basis.** Of 181 numbers, formulas, scales and
rules that shape what a founder is told:

| What it rests on | Count |
|---|---|
| Arbitrary: no stated source | 93 |
| Our own measurement or a recorded incident | 28 |
| A model's judgement with no rubric | 25 |
| Cited (mostly to other tools' code, not to evidence) | 21 |
| The founder's answer | 9 |
| Outside data at run time | 5 |

The literature was then read for what should stand in their place. Where it gives no
accepted number, that is the finding: there is none for a reachable or winnable share, a
growth multiple for a new firm, time to break-even, or a cut-off for "stuck in the middle".

## The rule

Every business, and every rival, is a point on the same lines; no part of the engine may
assume one end of a line. Every number is one of four things: what the founder said,
measured data, a cited method, or a stated assumption shown with a range. A default is
never presented as a norm.

The lines:

- **Where the customers are:** reach (same street to the whole world); residents or
  visitors; country; money; language.
- **How the sale happens:** what moves (the customer, the business, goods, or only
  information; a mix is allowed); through whom (direct, or through others).
- **Who buys:** one person to a large organisation; how narrow the group; who decides,
  pays and uses.
- **What is sold:** form; how it is charged; how often it is bought; rules.
- **The business itself:** stage; scale and what caps output; rhythm through the year;
  what the founder wants.
- **The field:** how close each rival is; how crowded.
- **The evidence:** how public the market is; how sure each fact is.

## The steps

1. **Stop saying what we cannot support.** Done, see below.
2. **The reach record and routing.** Asked as ticks (what moves, where, how far, when, who
   buys, who is there, currency, country), read once into one typed record; the word lists
   go; every reader takes the record; each way of reaching customers goes to a catchment,
   regional or market-wide method.
3. **Money and country.** Any currency through every calculator and printed figure; said
   plainly where no area data or tax rule exists for a country.
4. **Rival search per route.** A map search only where there is a place, looking wider
   than the business's reach; a web search scoped to the country otherwise; the "no rival
   found on this route" check for every route.
5. **Rival grading.** Need, offer and buyers judged with a quoted reason; access measured;
   closeness and the label worked out in code; the founder asked where customers would go
   otherwise.
6. **Market size and share.** The stage shares, the default 30%, the rival formula and the
   clamp deleted. Shown instead: households or firms per seller, the share the founder's
   goal needs, the equal-terms share, capacity, and the outside view.
7. **Forecast and time.** A range in place of fixed multiples; trading days and seasons
   asked; survival rates beside the forecast.
8. **Unit economics.** Lifetime value by the standard form; break-even with and without the
   owner's pay; start-up costs shown; commission, hourly and quoted work as ways to charge.
9. **Strategy frameworks.** Measured drivers for the five forces; no forced generic
   strategy; positioning from real prices; personas as hypotheses. Done 2026-12-11, see
   below (personas by their heading only: their prompts are prose, phase 2).
10. **Evidence grades and verdict.** Four graded levels for each claim; the verdict derived
    from them; "not enough evidence to judge" allowed.
11. **Sources and language.** Sources chosen by who buys and where; unused research tools
    used or removed; a non-English business told plainly what cannot be done.

A prototype of the catchment model was tested on a stored test report with census
households before any of this was planned. It showed that such a model shares custom out
among known sellers but cannot say how far custom comes from, so reach is asked and never
worked out; that the result barely moves across the plausible range of its one assumption;
and that what moves it is which businesses are counted as rivals.

## Step 1, done

| Was | Now |
|---|---|
| "What a business at this stage usually wins" | Called this report's working assumption, with no published rate behind it |
| A saturation term in the share formula | Removed: no section ever supplied it |
| Reachable and winnable figures at the whole market's confidence | Each no surer than the share it rests on; the table says whose confidence it shows |
| "Fresh within 180 days", by the day the page was read | Removed; the year a figure describes is shown beside its source |
| "High" for a count from one source times a price from another | High needs two independent sources for the same figure |
| Official statistics outside the US called "a web page" | Called government statistics, in any country |
| Company databases listed as primary sources | Listed as what they are |
| A rule on which sources may size a market, never called | Removed; the module says what is applied |
| "Likely stuck in the middle" at three of six flags | The count, said to be a count and not a test |
| Five-forces ratings shown bare | Said to be judgement, not measured |

Measured on the 23 stored reports through the new code: official figures shown as "a web
page" fell from 12 to none; the 11 sizings that all read medium, medium, medium now read
medium, low, low (9) or medium, medium, low where the share has a source (2); no
confidence rose; every report that printed before still prints.

## Step 2, done

How a business reaches its customers is one typed record (`reach.py`): each way it sells
is what moves, where, how far, when, who buys and who is there. It is read once from
answers already given (`reach_reader.py`, each way quoting the founder), shown back on the
review page, corrected by ticking, and asked about when a way has no place, the answers
disagree, nothing could be read, or a place cannot be found on the map. A report does not
start while that question is open.

Every tool reads the record and nothing else. The lists of in-person and online words, the
list for a business buyer, the "local unless it sounds like software" guess and the rule
that took the first clause of the area answer as the place are deleted. With no record a
tool says the survey does not say and does nothing local.

What the work showed, each settled in code and not left to the reader:

- **Every label had an edge that was a matter of degree.** A place or a region: a stated
  distance makes it a catchment. A region or a country, for goods: either way the rivals
  are whoever posts there, so they are looked for on the web. Now or planned: later than
  the business's other ways, so a business that has not opened is researched as it plans
  to open.
- **Where the customers are and where the rivals are differ.** Software sold to the firms
  of one city has customers in a place and rivals anywhere. The method follows where the
  customers are; where rivals are looked for follows what moves.
- **The map answers anything.** Asked for a made-up name it returned a shopping plaza, and
  for "the old town" of an English town a music hall in California, both near the server.
  A place now counts only when the map's answer is in the business's country, lies in the
  wider area the founder named, is an area where the business travels to its customers,
  and, when it is a venue, has a wider area behind it. A name with nothing to hold the
  answer to is asked about and never looked up. Where a place is found is kept in the
  record, and the run uses it instead of asking again.

Measured on the free model: the word lists got 1 of 16 made-up businesses right; the
record got 15 or 16 in each of about ten runs, and the ten real sets of answers behind the
stored reports read with nothing refused.

Still open, for step 4: nothing checks that the name the map returns is the name asked
for, so a made-up name given with a real county can still match a venue there; distance
is as the crow flies, not travel time; each place has one search, not one per way.


## Step 3, done

Money is an amount in the business's own currency, and the business is in a country. Both
are said once, in the reach record, and nothing else decides them.

A currency is known by its standard three-letter code, and everything about how it is
written comes from the Unicode locale tables that Babel carries (`money.py`): which
currencies exist, which one each country uses, how each is written. No list of currencies
is kept in the engine. The report writes each currency in the one form that says whose it
is, "CA$" and not "$" for a Canadian business.

Measured before: the same made-up cafe priced sixteen ways gave a full answer only for US
dollars and pounds. Nine gave no price and no break-even, Canadian and Australian dollars
were worked out as US dollars, and euros were sized in US dollars. After: all sixteen give
the price, the break-even and a market sized in the business's own currency.

What the work showed, each settled in code:

- **A sign is shared.** "$" is the dollar of some twenty countries and "kr" the crown of
  three. The reader has to give every amount a currency, so it picks America's. A figure
  is in the business's own currency unless the founder's words name another: "45", "$45"
  and "45 dollars" are Canadian for a Canadian business; "£45" and "USD 45" stay as said.
- **A bare number has no currency to read.** A founder who wrote "45 a service" was shown
  "£45", the reader's guess. The same rule covers it, and where the survey knows neither
  the country nor the currency the founder is asked to choose them, from two lists, before
  a report starts.
- **Thirty-six places print a sign straight before an amount.** A sign is whatever goes
  directly before the amount, so one made of letters brings its space ("CHF 1,500") and
  none of those places has to know which currency it has.
- **Country was never known.** Any place outside the UK was looked up in the United States
  census, the research was offered United States tables whatever the business, the UK's VAT
  rules went to anyone who wrote a pound sign, and the page was Letter for any "$". Each now
  follows the country on the record (`coverage.py`), and what is held for which country is
  one table. Where nothing is held the report says so in its disclosures and gives no
  figure in its place.

Checked on what is stored: seven stored reports give the same figures, plans, signs and
tax checks before and after, and the ten real sets of answers run with their records with
nothing refused.

Still open: the older readers that find an amount in the founder's sentence when no typed
figure exists still know only "$", "£" and "€" (typed figures are read first, and the
survey now requires them); area data and tax rules exist for two countries and one, so
most countries get the plain statement and nothing more; the review page's country comes
from the reader or the founder's choice, never from where the map found the place.


## Step 4, done

A rival of a way of selling is a seller that way's customers could buy from instead. So
rivals are looked for where each way's customers are, by how the thing reaches them, and
every way the business sells by is checked for one.

Measured before, on sixteen made-up businesses and the records of ten real sets of
answers. Nineteen got a map search, and none of the nineteen was sent with a position: it
was one sentence, "<trade> in <place> and <place>", which the map's own documentation
says it does not understand, and its centre was taken to be the middle of the first five
places that came back. On the stored reports that centre was 23 km from one business, a
region was cut to a 1.6 km circle that threw away 27 of the 31 places found, and a business
with three sites counted none. Twelve of the twenty-six sold by a way where nobody travels,
and none of the twelve got a search, a word to the researcher or a check. An online
business whose landscape listed only shops went through in silence, and the planner was
told to look for "the local or in-person ways customers get the same thing".

After: sixteen of the nineteen map searches go out, every one held to a rectangle round
the business's own places with its country set. The other three had no country on their
record, so nothing is searched round a bare name: the survey asks for the country before
a report starts (step 3). All twenty-six get a web search, which names the country
wherever the record has one and the business does not sell to the world, and all
twenty-six are checked for a rival on each way they sell.

What changed, each in one place:

- **The map is searched round the business, not round a sentence.** Each way has its own
  area (`service_area.areas`): the distance the founder gave, round the middle of the
  places it was given for and used as they said it; a circle round each place where no
  distance was given, marked as not stated and said so in the report; for a region, the
  bounds the map itself gives. The trade alone is searched for, inside that rectangle.
  The 800 m and 40 km limits on a stated distance, which had no reason, are gone.
- **It looks as far again beyond the reach.** Two sellers who each reach the same distance
  share customers until they are twice that far apart. Sellers inside the area are counted;
  those in the farther half are listed apart with how far each is. Where the wider area
  holds more than the sixty places the map will give, the business's own area is searched
  by itself, so what lies beyond does not crowd out what lies inside. Every rival carries
  its distance, which step 5 grades on.
- **A named rival is looked up by its name alone**, leaning towards the business's area.
  The name used to go out with the whole place phrase after it.
- **Every business gets the web search, and it names the country** from the record. "UK"
  used to be added when a pound sign appeared, and no other country ever was.
- **Every way of selling is checked for a rival** (`channels.missing`). A business nobody
  travels for must list a seller that reaches its customers the same way, or the report
  says none was found. The older rule stays: a business met in person is also asked for
  those who sell the same thing online. The reverse is not asked. The planner and the
  researcher are both told where each way's rivals are.
- **The founder sees where the map found each place they named**, on the review page. No
  rule can tell whether a name came back as the right place; they can.

Checked on the real map with five made-up businesses, about twenty-two lookups: it accepts
the rectangle, gives a region's bounds, and finds a named rival by name. Checked on what
is stored: twenty-three stored reports show the same rival section, printed text and
landscape check before and after, and the ten real records give the same check as before.
A review of the change found six faults, each fixed with a test.

Still open: which map results are the same trade is still decided by the map's type words
(step 5, with the rest of who counts as a rival); distance is a straight line, not a
journey time; a region's rectangle takes in the edges of its neighbours; a place with no
stated distance still gets a circle of a size nobody stated, 1.5 km for one place and 3 km
each for several, which the report now says and step 6 replaces by asking; the count of
customers (the trade area) still draws one circle for all ways together and moves to these
areas in step 6; a way that goods travel across a region for has no map search, only the
web one; the web search is scoped by a country's name in the words searched, not by a
setting of the search itself.

## Step 5, done (2026-12-08): how close a rival is, worked out in code

**The rule.** How close a rival is is how much of the business's custom it could take.
Four things decide that, each with its own evidence: whether it meets the same need, with
the same kind of thing, for the same buyers (three questions the writer answers for each
rival, copying the words it answered from), and whether those buyers can get it the way
they get the business's own (measured: the way it sells against the ways the business
sells, and where the map puts it). The label follows from the four and nobody chooses it
(`analysis/rivals.py`):

| Label | When |
|---|---|
| Direct rival | the same need, the same or a similar thing, the same buyers, reached the way the business is |
| Close rival | the same kind of thing, but through other access, to some of the buyers, or for part of the need |
| Substitute | a different thing that meets the need |
| What customers do now | nothing bought: doing it themselves or going without |
| Not a rival | another need, or other buyers |
| Not graded | nothing the research read says what it sells |

The levels are the textbook levels of competition, a substitute is the same need met
another way, and access is asked the way competition authorities ask it: could these
buyers turn to that seller (`out/spectrum-1208/audit-1208`, literature file 4).

**Before.** The writer gave each rival one word, "direct" or "indirect", that the output
contract, the writer's instructions and the planner's instructions all left undefined. On
the stored reports (205 rivals, 23 reports):

| Measure | Before |
|---|---|
| The same rival named by two runs of the same answers: label agrees / disagrees | 15 / 8 |
| Local sellers of the same service called "indirect" in one report | 13 of 15 |
| Rivals priced although labelled indirect | 24 of 102 |
| Direct rivals never priced | 52 |
| Map places plainly in the trade that the type words set aside | 8 |
| Places plainly not the trade that the type words kept (a gift shop and a park among them) | 4 |

**What changed.**

- **The landscape's contract asks three questions and a quote, never a label.** Need (same,
  partly, different), offer (same, similar, different, none), buyers (same, some,
  different), one sentence of why, and the words answered from with the page they are on.
  Code looks for those words in the pages read, the search results and the founder's own
  answers; answers resting on words found nowhere are dropped and the rival is shown as
  not graded. The writer is asked once more when a quote it gave is written nowhere. It
  is told not to call a seller direct or indirect, in the list or in its prose.
- **Access is measured.** A rival shares access when it sells a way the business sells
  and, where that way is in person only, the map does not put it beyond the business's
  reach. A local shop is therefore never the direct rival of a business nobody travels
  for, and the same goods sold by post are a close rival of a shop, not ranked last.
  Access that could not be measured does not demote a rival.
- **Two floors.** A rival the founder named, and a business the map counts in the trade
  within reach, is never "not a rival" on one judgement: both are evidence too.
- **Every reader reads the grade.** Pricing prices direct rivals first, then close ones,
  then the ungraded and substitutes, and never a habit or a seller for another need. The
  share's fallback count is direct and close rivals. Five forces is handed rivalry and
  substitutes as two lists; positioning takes its main rival from the direct ones.
- **The report shows a grid** in the landscape section, web and print: one row a rival,
  with how close, the three answers, how it is reached and why, so a founder can disagree
  with one answer instead of a word. A report stored before the grades shows no grid and
  reads as it did.
- **The map count asks one question of each place** instead of matching the map's type
  word against the trade's words: from its name and type, is it the trade, a neighbouring
  trade that sells it as well, or somewhere else. The first two are counted and marked;
  the third is listed apart with what it is. With no answer every place is kept and the
  report says so. The three lists of type words are gone.
- **The survey asks where customers would go otherwise**: "If your business was not
  there, where would they go instead, or what would they do?", after asking the founder
  to think of businesses, products and habits. It asked what they "might be already
  using". The suite caught a first wording that did not end on its question.

**Checked, all free.**

| Check | Result |
|---|---|
| Four made-up businesses, 20 rivals with a known right label, real writer prompt on the free model, twice | 38 of 40 labels right; the two are one borderline rival, the same both times |
| Quotes the writer gave that code found in what was read | 37 of 37 |
| The same rival in both passes: label agrees | 16 of 16 (was 15 of 23 on stored reports) |
| Write-ups calling a rival direct or indirect in prose | 3 of 8 before the instruction, 0 of 8 after |
| The trade judge on 138 stored map places, asked twice | same answer for 37 of 39; wrongly set aside 1 (type words: 8) |
| 23 stored reports, web page and printed text, before and after | identical |
| A graded landscape through print | the grid prints; print caught "you" in the grid's wording, now gone, with a test |

A review of the change found five faults and two smaller points, each fixed with a test: a
channel given as a list made every reader of the grades raise; a rival took the distance
of a map place whose name only started alike; a one-word quote counted as found; an honest
quote ending in a full stop or an ellipsis did not; a place on the map was priced as a
direct rival whatever its grade; the share's reason for an empty count was the wrong one;
and the judge's words on a place were printed unchecked.

**Still open.** The answer set of rivals lives in `out/spectrum-1208/grade-set`, not in
the repository: freezing it there, as the quantity set is, would let a prompt change be
re-checked with one command. An in-person rival the map did not find is taken as within
reach. Price position is shown by the pricing section and does not move the label,
because pricing picks whom to price from the label. The grid does not print the words
each rival's answers were read from; they are kept with the report. A group ("the local shops") is asked
for by name in the contract but not caught by code. The trade judge sees only a place's
name and one type; one place with a wrong type on the map was set aside wrongly. No paid
report has run on any of steps 1 to 5.

## Step 6, done (2026-12-09): a share is never assumed

**The rule.** The report says what was counted and does arithmetic on counted and
founder-stated numbers only. It no longer prints a figure for what the business "can win",
because no number that produced one had a source (`analysis/share.py`). In its place:

| Shown | From |
|---|---|
| Customers for each seller | customers counted within reach, divided among the sellers counted there and this business |
| An even split | 1 in (sellers + 1): the neutral baseline of the retail gravity models, a yardstick and said to be one. "At most" when the map count was cut short. Since 2026-12-10 none is made over rivals a search only found |
| What the founder's goal takes | the goal as customers or sales a year, against the customers counted, the even split, and the market or the wider-category upper limit |
| Capacity | the most the founder says the business can serve, and how much of it the goal uses |
| The outside view | a published figure for what one business in the trade takes in a year, and a published count of sellers |

**Before.** The winnable figure was 2%, 5% or 10% by a stage read from the founder's
words, divided by one plus a tenth of the rival count, held between 0.5% and 25%, of a
reachable market that defaulted to 30% of the whole. On the 23 stored reports:

| Measure | Before |
|---|---|
| Reports with no market size at all, so nothing said about a share | 17 |
| Reports printing a winnable figure | 6 |
| Of those, resting on the default 30% | 5 |
| Reports where a writer had already found what one business in the trade takes in, filed under another kind | 5 |
| Reports where a writer had already found a count of sellers, filed as "other" | 9 |

**What changed.**

- **Deleted:** the stage shares and the reading of a stage, the default 30% and its
  warning, the rival formula and its clamp, the positioning factor, and the value-theory
  method (it was the same market multiplied by an assumed share of value). The sizing
  keeps two methods, bottom-up and top-down, and a reachable figure only when a published
  share stands behind it.
- **Sellers are counted once, in one place** (`share.sellers`): the map's count within
  reach, plus direct and close rivals (step 5) that are not among the counted places. With
  no map, the direct and close rivals found, and every number resting on them is "at most".
- **Two counts are divided only when they describe the same market.** Customers counted by
  code round the business's reach are set against sellers counted on the map there. A
  published count for a country is shown, and is set against a goal only when the business
  sells to a country or wider. A count said per day or per week is a flow, not a stock of
  customers. A figure named as an average is never a count.
- **A goal below a split that is only an upper limit is not compared with it:** the real
  split may be smaller still. A goal above it is "at least" so many times it.
- **Only customers held at once are a share of customers.** "200 customers a day" is
  visits: so many a year for each customer counted. Patients are not a share of
  households. A goal on the books is not set against an intake a week.
- **The writer is asked for two more figures by name:** what one business in the venture's
  own trade takes in a year (never its customers' takings) and how many such businesses
  there are. It is told not to state or assume a share, and a write-up that speaks of an
  obtainable market is asked again.
- **A sizing stored before the change is shown exactly as it was,** heading included.
  Nothing is recomputed from it.
- **Readers:** five forces, positioning, generic strategy and analog markets are handed
  the share figures in place of the old share; the planner's deliverables no longer name
  a winnable market; the plan of revenue carries the goal it read.

**Checked, all free.**

| Check | Result |
|---|---|
| 23 stored reports, web page and printed text, before and after | identical |
| The sizing worked out again on the 23 reports' own inputs | 23 say something about a share (6 printed a winnable figure before); 22 an even split, 15 of them "at most"; 21 goals read, 17 set against customers or a market; 11 capacities; 12 with customers for each seller |
| Those recomputed sizings through the web page and print | share figures in both for all that print; the two refusals are older faults in other sections |
| Four made-up businesses with known figures, real writer prompt on the free model, twice | takings of one seller filed right 8 of 8; count of sellers 8 of 8 (5 of 8 before the contract said what a count of sellers is); a customer's takings taken for the trade's 0; a share to win stated 0 |

Looking at the recomputed sizings before any review found three faults the tests had not:
a country's count of customers divided among the sellers on one street, a count per market
day used as a customer base, and a goal compared from below with a split that was only an
upper limit. The live check found one more: "4.2 practitioners per clinic" read as a count
of customers. An independent review then found eight, each fixed with a test: customers a
day read as different people; a goal on the books set against a weekly intake; "about less
than 0.1%"; a noun that followed the unrounded number; "one for every 1"; one customer
"were" counted; a block the sentences could not read passing its check; a negative count
from the map.

**Still open.** Two things step 4 left for this step were not done in it: the customers
and the sellers were counted over different areas, and a place with no stated distance got
a circle nobody stated. Both are closed in the next section. A serviceable market built up
from narrower buyer groups was also in this step's first outline and is not built.

Survival rates belong beside the forecast and go with step 7. National
turnover tables by trade are not wired in: the outside view shows a figure only when the
research found one. A published count of sellers is shown and never used for the split,
because it is for a country and the split is for the business's reach. There is no chart
for the share figures. The landing page still says "TAM, SAM and SOM"; it is the
product's file. A goal's money is not checked to be in the market's currency. The answer
set for this step lives in `out/spectrum-1208/size-set`, not in the repository. No paid
report has run on any of steps 1 to 6.

## Step 6, the two leftovers closed (2026-12-09): one area for both counts, and no distance nobody gave

**The rule.** Where a business's customers are is one list of areas, made in one place
(`service_area.areas`) from the survey's record: each way's own distance round its own
places, and a region's own bounds from the map. The count of customers
(`analysis/trade_area.py`) and the count of sellers (`analysis/competitor_count.py`) are
both made over that list, each keeps the list it covered, and customers are divided among
sellers only when the two lists are the same (`service_area.same`). A place with no
distance has no area: nothing is counted round it, and the review page asks how far.

**Before.** Measured on 26 records (16 made up, 10 from stored reports), 22 with a place:

| Measure | Before | After |
|---|---|---|
| Customers and sellers counted over the same areas | 12 | every count that is divided |
| Counted over different areas, and divided all the same | 7 | 0 |
| A place given a circle nobody stated (1.5 km, or 3 km each for several) | 10 | 0: the founder is asked how far |
| A region counted as a small circle at its middle | 7 | 0: counted over its bounds, or not at all |

The causes, each now gone: a region's customers were those of a circle at its middle while
its sellers were those of the whole of it; firms were counted by district and divided among
sellers counted in a circle; ways with different distances shared one circle of the longest;
a stated distance outside 0.5 to 50 km was dropped by one count and kept by the other; one
count looked the address up again and the other used the map's point; an area the census
did not answer for was left out of a total in silence.

**What changed.**

- **Deleted:** the 1.5 km and 3 km circles and every reader of a distance or a list of
  places out of a sentence that the customer count still had (`trade_area.address`,
  `_served`, `_stated_radius_m`; `service_area.locate`, `circles`, `describe`,
  `named_places`, `radius_said`; `uk_area.figures`). A stated distance is used as said,
  with no bounds.
- **A region is counted over its own bounds**: the census tracts its rectangle touches in
  the United States, the census areas inside it in England and Wales. A reach too wide for
  the twelve outside calls one count may make (about ten counties, or some 2,800 census
  areas) is not a local market and is not counted: the same task still has the market to
  research with what is left of its twenty.
- **One distance for several places goes round the middle of them only when that circle
  holds the places.** Two towns an hour apart, "within 5 miles", are a circle round each.
- **The cover's city, town or rural** is read from how thickly the counted area is
  settled, now that a count is no longer always within 1.5 km.
- **Each figure says what it covers.** The households figure carries `over: "reach"` and
  its areas; the business-sites figure carries `over: "districts"`, because firms are
  published by district and county. The share divides only a count over the business's
  reach whose areas match the sellers'. A districts count is shown and set against the
  goal, never divided. Where the areas differ, each count is shown with its own place.
- **Only code can say so.** A figure a writer found has `trade_area`, `over` and `areas`
  taken off it before the sizing reads it.
- **Any part unanswered is no count**, for a circle, a region or a county: a part given as
  the whole would understate the market without saying so.
- **The review page asks how far** for every way the business sells by today that has a
  place and no distance, in the words of what moves ("how far do customers come from",
  "how far do you travel", "how far do you deliver"). A report does not start until it is
  answered. A report made with no survey record of a distance says that no count was made
  and why.

**Checked, all free.**

| Check | Result |
|---|---|
| 23 stored reports, web page and printed text, before and after | identical |
| The 26 records through the new code | 8 divided, all over the same areas; 8 wait for the distance; 1 firms by district, shown and not divided; 1 customers counted with sellers on the web; 4 regions sold to firms, no customer count in code; 4 with no place |
| The stored reports' sizing worked out again | none divided: figures stored before the change carry no areas, so nothing is claimed for them |
| The two new census lookups, asked for a neutral public rectangle | both answer in the shape the code reads (tracts across two counties; census areas and their households) |
| The distance question through the survey's own routes | refused with the question until a distance is saved, then accepted |

An independent review found no case where customers are divided among sellers counted
somewhere else. It found five faults, each fixed with a test: a region's census call
charged to the task twice, so that five regions would have stopped the report; one
distance for towns far apart drawn as a circle over the ground between them; the cover's
rule still assuming 1.5 km; a writer's figure able to keep code's marks when code had
counted nothing; and the wording of an empty list of areas. It also asked whether the
census can cut a wide circle's answer short: it gives up to 100,000 rows to one question,
more than the tracts there are.

**Still open.** Four of the items first listed here were closed the same day (next
section): a place left out with no sentence, a region's bounds looked up twice a run, a
report started without the survey getting no reason, and the review page not walked in a
browser. What remains is in "Open items, every step" at the end of this document.

## Step 6, four small items closed (2026-12-09): a count says what it left out, and why it was not made

**The rule.** A count names the places it covered. A place it did not cover, and a count
that was not made at all, are said in a sentence with the reason, never left to be read as
counted.

**What changed.**

- **The survey keeps a region's bounds** with the points it already kept, so the count of
  customers and the count of sellers are made over the same rectangle and the map is not
  asked again at the run. Before, each count asked for itself, twice a run, and one answer
  failing left the two apart. A region is asked for as an area whoever travels. What was
  found for one country is dropped and asked again when the country is changed.
- **What a count left out is said, each name once, by its reason**
  (`service_area.covered`, `left_out_said`): the map could not be asked; the map has no
  such place; the survey gives no distance for it; or it is past the six areas one count
  may search. The count of sellers says so in its own sentences, the count of customers
  among the market size's open points.
- **A count of customers that was not made says why** (`trade_area.count`): no distance on
  the survey; not on the map; a reach too wide to be a local market; a census that did not
  answer for all of it; firms sold to across a region. It said nothing before, where the
  count of sellers said why.
- **The review page was walked in a browser** on a local test server with a made-up shop:
  the question appears with the founder's ticks already filled in, a distance saved clears
  it and unlocks the report, and a region saved comes back from the real map with its
  bounds kept.

**Checked, all free.** 23 stored reports identical on the web page and in print before and
after. The new sentences put into three stored reports show on the page and in print, and
print does not refuse them. An independent review found one serious fault and four lesser,
each fixed with a test: bounds kept from a lookup that was not a region's, or for a
country since changed; a name said twice with two reasons; "could not be placed on the
map" said of a place the map was never asked about; only one reason named when no count
was made; and "the first six places" where the limit is on areas.

## Two paid test reports, and advice on the distance (2026-12-09)

The first paid reports on steps 1 to 6, both on made-up businesses, run on a local server
set up as live is (the planner on the paid model, the free model writing). Recorded spend
for the two: $2.96. The audit pass is not recorded and is roughly $0.60 a report.

| | Local: a shop customers travel to, one town, a stated distance | Online: goods posted across one country |
|---|---|---|
| Time | 14.3 minutes | 11.4 minutes |
| Result | Partial: pricing failed on a cut-off answer (since fixed) | Complete: 19 sections, the count of local sellers not applicable by design |
| Customers | Households inside the stated distance, from the census | No count: nothing local to count |
| Sellers | Counted on the map over the same area, and the even split called a yardstick | Two named rivals found; no count |
| Verdict | Present | Present |

What the runs showed is in the list below under "Paid run": five faults fixed the same day,
six left open with what is recommended.

**The distance stays the founder's to give.** Asked whether a founder may answer "I don't
know", the user's decision was that the distance stays required and the survey advises on
a sensible one. `reach_advice.py` holds what is shown under the distance field of each way round a place,
open while no distance is given, following the row as the founder changes it:

- the accepted method first: the distance that takes in about 8 in 10 of the business's
  customers (how the UK competition authority usually draws a shop's catchment);
- the published figures for the founder's country and for who travels: average trip
  lengths by purpose from the English and US national travel surveys for a business its
  customers come to, and the share of vans that stay within 15 miles of base for a British
  business that travels;
- that these are averages by road and the report measures a straight line; and
- where nothing is published, that nothing is, and the method alone.

Every figure sits in one table in that file with its source, table and year, and a test
refuses a number in a sentence that the table does not hold. Nothing fills the distance
in: the founder reads and types their own. No model labels the business: the founder reads
off the line that fits (shopping, a service, a night out; town or country).

## The line set (2026-12-09): each line from end to end, and where it gives out

Asked for: how the engine handles the whole range of businesses, shown and not claimed.
The other frozen sets ask whether one reader is right on businesses near the middle of the
lines. This one walks each line from one end to the other.

**What it is.** 26 made-up businesses (`tests/treadle/lines/cases.json`), each with the
survey answers a founder would type and its point on each of the 19 lines a survey can
show. Every point of every line has at least one business. Three more lines (crowding, how
public the market is, how sure each fact is) are seen only once the research is done; they
are listed in the module and no case here can test them. Each business carries what a
right reading holds, one entry for each thing that can be checked, tagged with the line it
tests: 186 checks in all.

**What is run.** The survey's two readers with the free model, twice; the code that turns
their answers into the reach record, the method for each way, the five figures and the
currency; and, live only, the map for each named place and the count of people or firms in
reach. Nothing here spends the report's credit. The readers' answers are kept
(`answers.json`), so the suite scores them offline; what the map and the census answer is
printed and never kept.

    .venv/bin/python scripts/treadle_line_set.py            the kept answers
    .venv/bin/python scripts/treadle_line_set.py --tools    with the map and the counts
    .venv/bin/python scripts/treadle_line_set.py --record   ask the readers again and keep

**What it does not cover.** No research, no writing and no report: the set stops where the
run would start. A business that is read rightly here can still be researched or written
up wrongly.

**The result.** Of 186 checks: 169 right, 6 settled by a question the survey asks, 11
failed (2 the reader's, 7 a rule's, 2 a tool's). Between the two passes of the readers, 1 verdict of 165 differed. Each failure
with its layer, and after them three that a question or a sentence settled:

| Line | What happened | Layer |
|---|---|---|
| How charged, a quote | "From about £800 to £6,000" was read as a price of £800 a job; the same for a second business | Reader |
| Money, said in words | "One pound fifty", "two hundred quid" and "fifteen hundred pounds a month" were read by the reader and refused by code, which looks for the digits in the quote: three of five figures lost, nothing asked | Rule |
| Money, another currency | "₹4.5 lakh a month in sales" was read as 450,000, refused for the same reason, and an older sentence reader then made it a goal of 4 customers | Rule |
| Money | "Two riders ₹18,000 a month each" was counted once: the reader gave the cost and the two, and nothing multiplied them | Rule |
| Language | Days of the week in Spanish and in German are not read, so capacity is worked out for 365 days | Rule |
| Language | "2.500 €" (two thousand five hundred, as written in German) is refused; the survey asks | Rule, settled by a question |
| Rhythm, a season | "Open 1 May to 30 September, closed the rest of the year" gave a capacity for 365 days | Rule (step 7) |
| Country | A wider area written in its own language ("Deutschland") is refused by the check on the map's answer, so the town is not found | Tool |
| Reach | A beach named within "a town, a county" is not found | Tool |
| Reach | "North West" (of England) cannot be placed, so no count is made; the report says so | Tool, said |
| Reach | "Most within a mile" is not taken as a distance; the survey asks | Reader, settled by a question |

The fault record of the tools pass also entered one loud tool fault of its own: no
household-spend series could be found for the service of one business in the United States.

**Fixed the same day.** The three figures in words and the figure in lakh are now read,
and then the five readings still wrong: the two quotes given as a range, the two
capacities for 365 days, and the cost counted once. On the answers as first recorded the
set stood at 160 right of 165 with none wrong.

**Asked again.** The reader of figures gained one line of instruction, so every business
was read again. The five stayed right. The reader of where a business works, whose
instructions had not changed, read two on-site services differently the second time, and
the set as now recorded stands at 158 right, 4 asked and 3 wrong, all three the reader's.
The same words read two ways on two askings is the finding: a label the code trusts.

**Two labels defined more sharply.** What moves (the business going to the customer
against goods being sent) and where (a town against a region) were each read two ways.
Each got a definition tested first on both models that serve the reader, twice each, over
ten businesses: all four answers right on ten of ten, against eight and nine of ten
before. Recorded again under them, the set stands at 161 right, 4 asked and none wrong,
every reading served by one model.

**Lines the record holds nothing for.** Ten of the nineteen: language, through whom,
how narrow the buyers are, who decides and pays and uses, form, how often bought, rules,
stage, rhythm, and whether rivals are named. A business at either end of these lines is
read today as if it were in the middle. The consequences seen above (a season, a trade
price, a commission) are where that showed; where it did not show here, it is because the
set stops before the research.

**What held.** Every way of reaching customers was read rightly on both passes (24 of
24), including three ways in one business; the method and where rivals are looked for
followed in every case, and so did the country (11 of 11), who buys (9 of 9) and who is
there (4 of 4). The currency was right for all twelve businesses checked, including a
dollar sign in Canada and "kr" in Sweden. A commission, a free product and a goal not
given produced no figure, as they should. Counts were made for six businesses in two
countries, and the four businesses in countries with no area data were told so in a
sentence.

## Why holes remain, by count (2026-12-09)

Asked why faults keep turning up after each round of fixes, the answer was taken from
counts and not from impressions. Three sources.

**1. Finite lists meet open-ended wording.** The pack holds 258 hand-written patterns and
289 word lists in 72 files. Each knows a finite number of ways to say a thing, and a
founder knows more. Every fault of the line set was one of these. A made-up business finds
only what its writer thought of, so a rule was built that does not depend on the writer:
the rewording set (`reworded.py`, `scripts/treadle_reworded_set.py`). Each business is
said another way by rule ("a month" as "per month", "£250" as "250 pounds", "GBP 250" or
words, the days in Spanish and German) in its answers and in every quote the readers took,
and must give the same figures. Free, offline, repeatable. First run: 47 of 345 rewordings
changed something, among them "GBP 800" undoing the range rule written an hour before and
"38 weeks every year" giving a term-time club 52 weeks. After four fixes by cause: 293
made, none changes a figure, none leaves a figure with no question, 22 change only which
questions are asked (the older wording reader disagreeing with the typed one).

**2. The reader is not the model the code names.** Asked for one model, the provider
serves a newer one under that name; throttled, the call falls through to another name,
served by a third. Two of them read the same on-site service two ways, and one of them
read one business two ways on two askings with the same settings. No reading said which
model had made it. Five askings of 26 businesses: 7 of 165 checks did not keep one verdict.
Asking twice and comparing would not have caught the worst of it (three askings agreed on
the wrong reading), so it was not built. What was: every reading keeps the model that
served it, and the label the models split on was given a definition they do not split on
(what moves: who travels and where the work is done), tested on both models before use.

**3. Not every cause has been seen.** The line set's first run found 8 causes in 26
businesses, 7 of them in one business each. By the estimate for unseen kinds (causes seen
once over businesses seen), about one new business in four meets a cause not yet seen.

**Why a small rate still matters.** A report rests on many figures. At 1.8% of checks
wrong in silence, a business with six checks is clean 9 times in 10; a report resting on
forty figures would be clean about half the time. For 19 reports in 20 to be clean at
forty figures the rate has to be near 0.13% a figure, which no list of patches reaches.

**What follows from the counts.** Grow the rewording set before the list of patches (each
new rewording tests every business at once); keep every label the code trusts either
checked against the founder's words or defined so that two models agree on it; and add
made-up businesses until new ones stop meeting new causes.

## Two unseen sets (2026-12-10): checked against the founder's words, or asked

The count above ("about one new business in four meets a cause not seen before") came from
businesses written by the same hand as the code. It was measured again with businesses
written by a writer who had read the first cases and the list of lines and nothing else:
not the readers, not the code, not the tests. The free reader recorded its answers once and
every score below is offline.

| Set | Businesses | Checks | Right | Asked | Missing | Wrong in silence | Businesses with a failing check |
|---|---|---|---|---|---|---|---|
| Second, as first read | 14 | 131 | 102 | 6 | 0 | 23 | 11 |
| Second, after the fixes | 14 | 131 | 120 | 10 | 0 | 1 | 1 |
| Third, written after those fixes, as first read | 12 | 113 | 91 | 16 | 1 | 5 | 4 |
| Third, after its own fixes | 12 | 113 | 94 | 17 | 1 | 1 | 2 |

So the earlier figure was far too kind: a stranger's wording met a fault in eight
businesses of ten. After one rule the next stranger's set met one in three, and a cause not
seen before in one of four. The rate of checks wrong in silence went from 17.6% to 4.4%.
It has not reached nought, and the stopping rule stands: add businesses written by someone
who has not seen the code until a set arrives with none.

**The rule.** A figure is used when code can check it against the founder's own words, and
asked of the founder when it cannot. Before this, a figure the gate refused was dropped
with no question and the older wording reader's figure stood in its place, so the wrong
figures were silent. What was built, each a piece of that one rule:

- **One plain wording** (`plain.py`). The figure answers are put in one form before any
  pattern reads them: numbers in words to digits, money words to a sign, every way of
  saying a period to "a month", the days of other languages to English. Both readers now
  read the same text; the founder is still shown their own words. This closes the class
  "said in words": the delivery check, weeks and days in words, and the rewordings that
  changed which questions were asked.
- **Refused is asked.** A figure the gate refused, or one only the older reader gives, is a
  question on the review page. A refused cost is not asked where the founder's own total
  already agrees, and a second, mistaken record of words already read asks nothing.
- **For each of several.** A figure given for each of a thing is multiplied by the one count
  of them in the same answer or sentence, capacity included, and the read-back shows how
  the total was made. A cost with no such count is asked, not taken once.
- **For several periods.** "Every two months", "a fortnight", "a quarter": a year of that.
  A cost "every season" or "a term" is no number of months, and is asked.
- **The usual price.** Among several prices, the one the founder's own words call the
  average or usual one; or the one they sum up themselves, where the sum can be checked
  (another price of the answer times a number the answer says).
- **The money in a quote.** Where a quote marks an amount as money, another number in it
  that is not said as a rate is not money ("a 5 kW system is around Rs. 8.5 lac").
- **The capacity answer first.** A rate read from the answer about what has been sold does
  not hide the answer about how much can be served, unless that one is a rate by the day
  with no days said.
- **More ways an amount is written.** Thousands set apart by a space, "grand", a tenner,
  cents as "30c", a letter sign before "3m", "p/w" and "p/m"; a currency English writes as
  its code is shown with its own sign where that sign is its alone ("R480", "Ksh500").
- **A throttled reader call** asks the same model again after 5, 15 and 40 seconds before
  another model is tried.

All 26 businesses are in the line set, which is now 52 businesses and 409 checks
(375 right, 31 asked, 1 missing, 2 wrong). The rewording set makes 627 rewordings of them and all 627 hold: no figure moves and no question changes.

**Two reviews.** Each batch was attacked with phrases by a reviewer that had not written
it, before it was committed. The first found nine faults in rules written that day (a goal
"a quarter" counted three times over, "quarter pound" read as a quarter of a year,
"martial" matching a day name, a multiplied capacity not shown back); eight were fixed.
The second found five in the smaller batch (the reader's count of days let through
unchecked, "comes to" marking a delivery fee as the price, a right figure refused where a
quote held two); all five were fixed. A rule written and tested by one hand is not yet a
checked rule.

## Step 7 (2026-12-10): the forecast and time

Three arbitrary things sat in the forecast: years 2 and 3 were "twice" and "three times"
year 1 (or a climb to capacity "by year 3"); a rate by the day with no days said ran for
365 days; and nothing was said about how many new businesses are still open in the years
the rows cover.

**Later years.** Nothing the founder says and nothing the research finds tells how sales
change after the first year, so no figure is made up for it. Years 2 and 3 now show the
two things that are known: sales held where year 1 leaves them (labelled an assumption,
and it is one), and beside it the most the business itself could do, where the founder
gave a capacity or a limit. No point between the two is picked. The customers counted in
the market still cap the rows and are never shown as "the most": a first version did, and
a review caught "at most" a whole country's clinics as a year's revenue. A goal said for
the end of year two keeps its straight ramp, which is the founder's own goal and is
labelled as assumed.

**Days.** A capacity by the day with no days a week, no days open in the year, no weeks
and no word that it is every day is a question on the review page. Said to be every day,
it is every day, and that is then the founder's figure. "Daily" is a rate and settles
nothing.

**Survival.** `survival.py` holds what is published, in the pattern of the distance
advice: a table, its source and year, and sentences formatted from the table. It is
recorded on the run beside the forecast and shown under the years in the numbers table.
No rate is multiplied into revenue: a rate for every new business in a country is not a
rate for this one.

| Country | What is counted | Rates | Source |
|---|---|---|---|
| United States | Private sector establishments opened in the year to March 2023, every trade and size | 78.2% open after one year, 65.8% after two, 57.8% after three | Bureau of Labor Statistics, Business Employment Dynamics, table 7 |
| United Kingdom | Businesses born in 2020 and registered for VAT or PAYE, every trade (the only birth year with five years recorded) | 92.9% active after one year, 71.3% after two, 53.0% after three, 44.0% after four, 37.6% after five | Office for National Statistics, Business demography, UK: 2025, reference tables, table 4.1, UK total (read 2026-12-11) |
| Anywhere else | Nothing is held, and the report says so | | |

**Review.** An independent review of the three parts found six faults before anything was
committed: two tests of what is not held for a country no longer matched; a later year
held at the founder's limit said it was held at year 1; the whole market shown as "the
most"; "daily" taken as every day; the days question claiming the founder had not said
the days when they had, in a form code does not count; and stale wording in the module.
All six are fixed.

What step 7 leaves open is in the list below, under 7.

## Step 10 (2026-12-11): evidence grades, and a verdict chosen from them

The verdict was a model's pick from four labels, with no rule tying it to the evidence;
source tiers were declared and moved nothing. Design: `docs/treadle/STEP10_DESIGN_2026-12-11.md`
(and its "As built" section).

**Grades.** `analysis/evidence.py` grades every sourced figure High, Moderate, Low or Very low
by GRADE's levels and reasons for lowering one (Guyatt and others, BMJ 2008), adapted, from
where it came from: a statistical table or code's own count, a page read in the run, the
map's listing, a search result, a model's word. A figure read where its publisher prints it
is the record itself, anywhere else one source only. The founder's plan figures are not
graded. What is this report's own (where each source starts, the ranking of demand
evidence, that rivals' prices are not what buyers would pay) is said in the legend. Grades
show beside each sourced figure in the numbers table and in a table under the verdict.

**Demand.** `evidence_reader.py`: the free reader reads the answer to the survey's demand
question into a rung (money paid, deposits, a signed letter, people saying they would buy,
the founder's expectation), twice, with quotes checked against the founder's words; the
weaker reading and the most cautious "who bought" stand.

**The verdict.** `verdict.py` chooses Proceed, Proceed with conditions, Do not proceed or Not
enough evidence to judge from two things only: whether break-even fits within the founder's
stated capacity, and whether demand is a commitment or words. Every test is a boundary of
logic or an absence. Conditions each come with a step that would settle them. The model
writes the words around the verdict and may not name another (`compose.py`); without a
usable answer the verdict stands with code's words.

**Seen on stored runs, free.** With no demand reading, the 24 stored test runs all read row 1
(break-even not worked out) or row 4 (evidence not read). The four December test runs,
read by the free reader: a tea subscription and a dog groomer from "Test before
committing" and "Rework the plan" to Proceed with conditions (sales to friends and
neighbours, fewer than break-even needs, the owner unpaid, no rival price confirmed); a
barber kept Proceed with conditions (sales uncounted, buyers not said, rival prices thin);
a swimming teacher from "Test before committing" to Not enough evidence to judge ("nobody
has paid for a group yet"). The tea subscription's replayed report prints.

## Step 9 (2026-12-11): strategy, measured drivers and no forced labels

Design: `STEP9_DESIGN_2026-12-11.md`. The audit counted 28 numbers and labels in the
strategy sections: 14 a model's free call, 6 arbitrary. Porter gives no High, Medium or Low
scale and asks for quantities; the studies of generic strategies find cost and
differentiation useful as dimensions, not a type to pick, and none supports a cut-off for
"stuck in the middle". So nothing is rated or picked any more, and what is printed is worked
out in code.

**The drivers (`analysis/structure.py`).** For each of the five forces, what the run holds:
the sellers within reach and how they were had (counted on the map, or found by search, "at
least"), the direct and close rivals, customers for each seller (a yardstick), the spread of
rivals' prices, the founder's fixed costs (their own, not what the trade needs to enter), the
published survival rate (every trade), the customers counted, how many rivals publish a
price, the cost of each sale as a share of its price, the substitutes and what customers do
now, and the substitutes' prices beside the founder's. Each row says where its value comes
from. Every other sub-factor is named as not measured, with why (the survey does not ask it,
or no published source for it is used). Concentration and the capital to start are never
measured.

**The price (`structure.price_position`).** The founder's price beside each rival's
confirmed price, on one footing: a month (a plan billed yearly is a twelfth and says its
yearly price) or the same unit, in the same currency. A rival priced any other way is listed
as not compared, with the reason; nothing is converted. An add-on is never a price. A
substitute is set beside the price and not counted among the rivals.

**The sections.** Five forces: the drivers force by force, no rating, no governing force, no
profit potential; the model gives at most three implications, each resting on measured
drivers, labelled the report's judgement. Price and difference (the old generic strategy
section): the price ladder, the founder's cost figures and that rivals' costs are not known,
and the founder's own sentence on what sets the business apart, quoted only where an answer
describing the business holds the stated difference word for word. Positioning: no strategy
field, Moore credited, code's price sentence, and a differentiator proven only by a quote
from one statement of the differentiators section that does not call it unverified.
Go-to-market: handed the statement and the price, never a strategy. Analog markets: no
seven-characteristic profile and no lesson confidence; each analog names the facts the
report holds that it resembles (how the business sells today, who buys only where the survey
says so, the sellers or rivals found, its price, the rivals named), an analog resting on
none or left with no lesson is dropped, and none at all is a valid answer. Personas are
headed as hypotheses not yet tested.

**Prose.** The prose is still a model's until one author writes it. `labels.py` finds a
rating next to a force or a framework's verdict by name, in the prose and in every text a
section prints (implications, analogs' histories and lessons, each of the four Ps); such an
answer is asked again once, and a sentence still carrying one is taken out (a go-to-market
action is replaced by a note that it was, where the P would fall short of its actions, and a
fault is entered). A guard test
(`test_treadle_strategy_prints_no_underived_label.py`) answers every section twice with the
old labels added to every string the model writes, except ids, names, an analog's vertical
and period (a label there drops the analog, tested apart) and the price P's summary (it holds
the quoted figures), and checks the page carries none of them.

**Stored reports.** Data from before (no "version": 2) is checked and shown as it was
(`strategy_legacy.py`), under its old heading.

**Checked.** Each of the four parts was reviewed by an independent reviewer, and again after
its fixes for parts 1 to 3. Every critical, high and medium finding was fixed and tested;
what is left is in the list below, under 9. Part 4's fixes were written as failing tests
first.

## One reader per figure (plan item 1a, 2026-12-11)

**The rule.** Every figure the calculators use is the typed reading of the founder's words,
checked against those words by the gate (quantity.py), with one recogniser of an amount
(said_amount.py). Nothing reads the words a second time, to stand in for a figure the
typed reading lacks or to be compared with it. With no typed reading there is no figure,
and the review page asks.

**What changed.**

- **The older wording reader is deleted as a source of figures**: the price, cost, fixed
  cost, capacity and goal patterns in economics.py, founder_costs.py and revenue_plan.py,
  the price readers in sizing.py, and the copy of the "average" pattern inside quantity.py.
  The calculators read `FounderNumbers` only. The words "5 days a week", "Tuesday to
  Saturday" and "48 weeks a year" are now read only to check the reader's count of days and
  weeks (day_names.py): a count they do not bear out is left unset and asked, never filled in.
- **The review page asks from the one reading**, never from a second one: a figure the gate
  refused; two figures for one thing (now across all the survey's own answers, so a price
  in the description or someone else's goal is a rival, whichever the reader listed first);
  a unit nothing ties to the price's; a rate by the day with no days; the founder's total
  that the items beside it do not add up to; an amount in a cost answer that no reading
  quotes (a line the reader left out, or the "two" of "two van leases at £420 each"); a
  correction that moves a sum more than a quarter from the first reading, also while the
  sum is still asked; and an answer with a number and no figure read from it. "We read your
  figure two ways" and "from the wording" are gone. A goal read as sales or as pay is shown
  back spelled out for the founder to confirm.
- **Figures with no typed kind are no longer made**: the starting estimate ("maybe 40 a
  week at first"), a membership beside a per-use price, the mix of sales between two
  channels and the blended margin, the marketplace's cut read from the channel's sentence,
  a price per client built from "a typical client has 20 tanks", a mix of tiers, a range of
  prices for a market estimate, and "at 50 clients" on a planned hire. The second channel's
  price and the planned hire itself come from typed records.

**Measured, all free.** Before and after on the kept sets: line set 375 right, 33 asked,
1 wrong became 377 right, 31 asked, 1 wrong (the same one); quantity set 71 right became 70
right and 1 asked; 627 of 627 rewordings hold before and after; rivals and sizing unchanged
(the sizing cases now carry the typed reading a survey run holds). Three figures the wording
alone had read are now asked (a cost "a guest" beside a price per guest night, a cost "a
head" beside a price per cut, a goal "a season"); four prices asked only because the two
readers wrote "$" and "CA$" are no longer asked. An independent reviewer listed the
phrasings where the second reading was the only guard; each is now asked from the one
reading, with a test (test_treadle_one_reader.py).

## Open items, every step (as of 2026-12-11)

One list, so that nothing is carried only in a paragraph. "By design" means it is the rule
working and is not planned to change.

| From | Item | State |
|---|---|---|
| 2 | Nothing checks that the name the map returns is the name asked for | Closed 2026-12-09. The map lookup says when its answer does not carry the words asked for, and the review page asks the founder before a report starts; leaving the place as it is answers yes, and it is not asked again |
| 2, 4 | Distance is a straight line, not a journey time | Open: no source of journey times is wired in |
| 2 | Each place has one search, not one per way | Closed in step 4 |
| 3 | The older readers of an amount in a sentence know only $, £ and € | Open, a step of its own, rarely reached: about sixty patterns in eleven files, readers and guards alike. Adding single signs to each would still miss the signs written as letters (kr, zł, CHF, R), so the fix is one recogniser of money built from the standard table that every reader and guard calls. Typed figures are read first and the survey requires them |
| 3 | Area data for two countries, tax rules for one | Open: step 11, sources |
| 3 | The country comes from the reader or the founder's choice, never from where the map found the place | Closed 2026-12-09. With no country chosen and every named place found in one country, the review page fills that country and its currency in and says so; it is the record once the founder saves |
| 4 | Which map results are the same trade was decided by the map's type words | Closed in step 5 |
| 4 | A region's rectangle takes in the edges of its neighbours | Open: the map gives a rectangle, not an outline |
| 4 | A place with no distance got a circle nobody stated | Closed 2026-12-09 |
| 4 | Customers counted in one circle for all ways together | Closed 2026-12-09 |
| 4 | Goods that travel across a region have no map search, only the web one | By design, measured: "mainland delivery" was read as a region in three runs running and an online shop was counted on a map (the test is in test_treadle_reach.py). A founder who delivers round a base ticks goods round a place with a distance, which has both searches |
| 4 | The web search is scoped by a country's name in the words searched | Open: the product's file. The search tool takes no country (tools/scrape.py, scrape/search.py), and Treadle may not edit it |
| 5 | The answer set of rivals is not frozen in the repository | Closed 2026-12-09. tests/treadle/rivals, scripts/treadle_rival_set.py: four made-up businesses for the writer (38 of 40 labels right, 39 of 39 quotes found) and 32 made-up places for the trade judge (64 of 64 over two passes). Replays with no network; `--record` asks the free model again |
| 5 | An in-person rival the map did not find is taken as within reach | Closed 2026-12-09. How it is reached is "not measured", and the grid says so |
| 5 | Price position does not move a rival's label | By design: pricing picks whom to price from the label |
| 5 | The grid does not print the words each rival's answers were read from | Closed 2026-12-09. Printed under the grid, each with where it was read |
| 5 | A group ("the local shops") named as a rival is not caught by code | Closed 2026-12-10 (analysis/rival_names.py). The shape of the founder's words tells a business from a kind, with grammar words only: a word for how many ("every electrician"), a word for which before a plural ("the local shops"), a capital that stops before a lowercase plural in an answer whose names carry capitals ("Marketplace sellers"). A kind is not looked up on the map, priced, or counted as one seller (the count of sellers is then a floor); it stays in the grid as a kind, keeps the founder's floor, and the founder is asked which businesses are meant. Words that may be either ("fresh greens" typed in lowercase, "Supermarkets", "the supermarket") are looked up as before and asked about. A writer's listed name in a lowercase plural is a kind unless the founder gave it |
| 5 | The trade judge sees only a place's name and one type | Closed 2026-12-09. It is shown every kind the map gives the place and the name of its website |
| 6 | Survival rates beside the forecast | Closed 2026-12-10 (step 7) for the United States and the United Kingdom; other countries are told none is held |
| 6 | National turnover tables by trade are not wired in | Open: step 11, sources |
| 6 | A published count of sellers is never used for the split | By design: it is for a country, the split for the business's reach |
| 6 | No chart for the share figures | Open |
| 6 | The landing page says "TAM, SAM and SOM" | Open: the product's file |
| 6 | A goal's money is not checked to be in the market's currency | Closed 2026-12-09. A goal in another currency keeps its count of sales, its money is set against nothing, and the report says why |
| 6 | The answer set for the sizing is not frozen in the repository | Closed 2026-12-09. tests/treadle/sizing, scripts/treadle_size_set.py: four made-up businesses, 32 of 32 checks, the same figures on both passes |
| 6 | A serviceable market built up from narrower buyer groups | Open: after step 7 |
| 6 | A name the map does not find is left out with no sentence | Closed 2026-12-09 |
| 6 | A region's bounds looked up twice a run | Closed 2026-12-09 |
| 6 | A report started without the survey gets no local count and no reason | Closed 2026-12-09: no count, and the reason is said |
| 6 | The review page not walked in a browser | Closed 2026-12-09 |
| 6 | Firms are counted by district, so never divided among sellers; a region sold to firms has no count | Open: step 11, a finer count of firms |
| 6 | A reach wider than the call budget has no count | By design: it is not a local market |
| 6 | A time ("ten minutes' walk") is not turned into a distance | By design: the founder is asked |
| 6 | A sizing worked out again from figures stored before the areas were kept is not divided | By design |
| 6 | A founder who cannot estimate a distance is held at the review page | Closed 2026-12-09, the user's decision: the distance stays required, and the survey shows what is published about a sensible one beside the question (`reach_advice.py`) |
| 6 | A name the map puts in the wrong town is counted round the wrong town | Closed as far as the map allows, 2026-12-09. The map gives one town for a name several towns share and never lists the others (asked 2026-12-09: one answer for a name several towns carry). So a town is now shown with the county and country the map puts it in, and a name held to nothing but a country is asked about once. A list of every town of a name needs a gazetteer: step 11 |
| 6 | The open-points table labels every market size point "No published figure", including one that says the survey gives no distance | Open: the label is older than this work |
| 1a | Figures with no typed kind are not made: the starting estimate, a membership beside a per-use price, the mix of sales between channels and the blended margin, a channel's own marketplace cut, a price per client from a typical count, a mix of tiers, a range of prices for a market estimate, a planned hire's "at 50 clients" | Open: each needs a kind or a field in the reader's instructions, tested on both serving models, before it can come back |
| 1a | A reading that could not be made (no Gemini key, a throttle that outlasts the waits, a session from before the survey, a run started without the survey) gives no figures, where the words used to be read | By design, the rule; the review page asks nothing when the reader could not be reached, so a report then has no economics. Open: whether the review page should hold the report until a reading is made |
| 1a | Word lists still deciding something: "every day" (`every_day_said`), "I don't know yet" (`says_not_known`), the founder's total words (`_TOTAL`), a hedged answer, the days and weeks checks (day_names.py) | Open: each is a check or an ask, not a source of a figure; listed so none is mistaken for structure |
| Set F, paid-test preparation | "The tasting evening hall 1,500 every 3 months" was 167 a month: the span and the reader's months a year (4) both divided it | Closed 2026-12-11. Months a year are dropped only where, with the span, they make the whole year (`Quantity.whole_year_by_span`); "every 2 months, March to October" keeps its season and is asked |
| Set F, paid-test preparation | A goal "$60,000 a season" was refused and asked in the same words again, and the founder answered "a season" again | Closed 2026-12-11. A goal said for a season is asked for a whole year, with "I don't know yet" as the way out; a cost said for a season asks for the month's fixed costs in all, so the answer is never one line standing for all |
| Set F, paid-test preparation | The answer to the unit question, "No. One tour carries up to 11 heads", was a capacity with no period, printed "11 heads a None" | Closed 2026-12-11. In the answer to a unit question, a count of one thing per another with no period is that conversion; the read-back never prints a missing period. Open beside it: "up to 11" is a most, not an average, so a cost per tour set against heads through it is understated when tours are not full; it is how the unit question is asked |
| Set F, paid-test preparation | The read-back showed a capacity answer beside the line it replaced, and a worked-out price's words twice | Closed 2026-12-11 |
| Paid author report, 2026-12-12 | Asked what a commission business keeps from one sale, "I keep about 13 shekel from one bottle, 12% of about 110" was read as a cost of each sale of 13 and set against a price of 13.20: a margin of 0.20 and a break-even of 22,295 bottles a month, in silence | Closed 2026-12-12. An answer to being asked for one figure gives that figure only (`quantity._GIVEN_BY`: the price question also its commission and sale value, the capacity question a ceiling, any answer a count); anything else read from it is refused, that question stays open, and it says what the words were read as. Every cost of each sale in use is on the read-back. Left: "Nothing per bottle" is not read as a cost of nothing (no number in it): it is asked |
| 1 to 6 | No paid report has run on any of this | Closed 2026-12-09: two paid test reports, one local and one online (the section above) |
| 1 to 6 | The branch was only on this machine | Closed 2026-12-09: pushed through `26b7534`; later commits are local until a push is asked for |
| Paid run | A pricing answer cut off at its length limit failed the section three times | Closed 2026-12-09: a cut-off answer is asked once more with twice the room, up to 20,000. Not yet seen working on a live run |
| Paid run | A run with no deadline of its own (a command-line run) asks a cut-off answer again at the same room before the larger one | Closed 2026-12-09. Asked once at each size |
| Paid run | "Halden, Ohio, USA" or a postcode after the state is refused as a wider area: every word must be an area the map lists | Closed for the country 2026-12-09: a country is known by every name and code the standard locale data gives it. A postcode after the state is still refused, and the review page asks for the town and county |
| Paid run | A street given with its town and state was refused by the survey | Closed 2026-12-09 |
| Paid run | A total typed with its parts was added to them | Closed 2026-12-09 |
| Paid run | "Including postage" was shown back as "VAT included" | Closed 2026-12-09 |
| Paid run | A goal counted in customers was worded in the singular | Closed 2026-12-09 |
| Paid run | For an online business the even split was made over rivals merely found (two found gave "at most 1 in 3") | Closed 2026-12-10. An even split is made only where sellers were counted over an area. Rivals a search found are said as a list, with the sentence that they are not a count of every seller and so no split is shown; a goal is set against no split over them. A split stored before over rivals only found is not shown (share.even, share.lines) |
| Paid run | Pricing spent three of its five places on kinds of alternative with no website ("supermarket own brands") | Closed 2026-12-10 with the step 5 row: a kind is not priced, whatever its label |
| Paid run | Two named rivals found for a country-wide online market | Closed in code 2026-12-09, not yet seen on a paid run. The search had found six sellers and the researcher, a model with eight steps, opened one. Code now opens every seller the search found and hands the pages to the writer |
| Paid run | A rival's page was said not to show its prices, so no price was confirmed | Closed in code 2026-12-09, not yet seen on a paid run. Two causes found. A stylesheet whose name holds "menu" was taken for one shop's price page: only links to pages are followed now. The other shop's address answered with its shop in another country and a general listing: the page now records where its address led and the report says so |
| Paid run | No count of customers for a country-wide online business | Open: step 11, sources |
| Paid run | A share of households taken from a low-tier website | Closed 2026-12-09. The row was wrong about the cause: a storefront, a vendor page or a forum is already refused. This site was none of these and unrecognised, and was used with nothing said. The report now says, beside the sizes, that the figure comes from a page whose standing is not known. Refusing every unrecognised site would refuse trade bodies too: the user's call |
| Advice | No published figure for how far a US business travels to customers, or for local delivery in either country | Open: step 11, sources. The survey says none was found and gives the method |
| Advice | Published travel figures are held for two countries | Open: step 11, sources. Elsewhere the survey gives the method alone |
| Open rows | "Newport, Shropshire" is refused: the map files that town under its council area, not the county people write | Closed in code 2026-12-10, not yet probed on the live map (a charged search). Each part of the wider area the map does not list for the place (two at most) is asked of the map on its own, near the place and in its country; it counts only as an area of that country whose own name is the words written, and the place must lie inside the map's rectangle of it. The founder is then asked to confirm, since a rectangle takes in the edges of its neighbours; an answer the map lists under the area written comes first. Each area is asked once a run (service_area._area_lookup). Still refused: an area written in another language than the map's ("Bayern") |
| Open rows | A page is cut at 5,500 characters before its prices are read, and a shop's page spends them on its menus | Closed 2026-12-10. The cut is the pack's (the fetch asks for the whole page). Every amount the pack's money table knows marks a price, before or after the number ("CHF 24", "24,90 €", "45p"), once each; the top of the page keeps 300 characters, its name; the text round each amount runs word to word and touching stretches are joined, so a dense list is read once; no stretch ends inside an amount. A rival with no price whose page held more amounts than the part read is told so. Still missed: a sign written as letters before its number ("kr 120", "R480"), the row on one recogniser of money |
| Open rows | The six pages code now opens for the rivals have not been through a paid run | Open: needs a paid run, which needs a yes |
| Open rows | An unrecognised website can still supply the share a market is narrowed by | Open, the user's decision: say so (now), or refuse it |
| Line set | A range of quotes is read as a price at its low end | Closed 2026-12-09. A range that says what each end is for ("from about £400 for a porch to £7,000 for a barn") is a range: neither end is a price and the review page asks. Still read as two prices: a range with no opening word ("£400 for a porch up to £7,000 for a barn"), and one with a number between its ends |
| Line set | Money written in words is read and then refused, and nothing is asked | Closed 2026-12-09. One recogniser of the amount a phrase says (said_amount.py): number words put together as they are said, a scale word after digits or words, and pounds and pence. A range said in words is refused as a range in signs was ("two hundred to three hundred pounds a job"). Still open beside it: an answer in words with no reader to read it gets no figure and no question, since the question is asked only of an answer with a digit in it; the four places that only ask "is there a number here" still know digits and single words; a decimal comma and a grouping point ("2.500 €", "8,50") need the founder's locale |
| Line set | A figure in lakh became a goal of 4 customers | Closed 2026-12-09. Lakh and crore are scale words in the same recogniser, and a scale word is never the thing a count is of |
| Line set | A cost "each" for two of something is counted once | Closed 2026-12-09. A cost is for each of a thing when the founder's words say each, the reader names the thing, it is not the thing sold, and the same answer holds one count of it; the founder's own total is still the sum of its items. Still once: "each" said in another language, and a count given in another answer |
| Line set | Days of the week and numbers written as another language writes them are not read | Days closed 2026-12-09: the names of the days are the published ones for every language, so the reader's count stands. The older wording reader still counts 365, so the review page asks which is right. Numbers ("2.500 €", "8,50") stay open: step 11, language |
| Line set | A season is not read: capacity is for every day of the year | Closed 2026-12-09 where the founder gives the number of days: the reader has a field for it, kept only where the answer says that number as a count of days. Still 365: a season given as months or dates with no number of days; nothing is asked. Step 7 |
| Line set | A wider area in its own language, and a venue within "a town, a county", are refused on the map | Closed in code 2026-12-10. A country is known also by its names in its own languages from the standard locale data ("Deutschland", "Schweiz", "Suisse"); a venue within "a town, a county" is held by the town listed and the county's rectangle, as in the "Newport, Shropshire" row |
| Line set | Ten of the nineteen lines seen in a survey have no place in the record | Two now in the record (rhythm, rivals named) and eight with the reason, 2026-12-10: see "The ten lines with no place" below |
| Line set | The set stops before the research: no business of the 26 has been through a report | Open: a free run of the research alone is not built; a paid run needs a yes |
| Line set | Asked a second time, the reader of where a business works read two on-site services differently: the business going to the customer became goods being sent | Closed 2026-12-09: the definition of what moves was sharpened and tested on both serving models before use (ten of ten) |
| Why holes | A reader's call falls through to another model when throttled, and the two read differently | Reduced 2026-12-10: a throttled call asks the same model again after 5, 15 and 40 seconds before another is tried, and each reading still keeps the model that served it. Not prevented when the throttle outlasts the waits |
| Why holes | One model read one business two ways on two askings with the same settings | Closed for the two labels it showed on (what moves, where), by sharper definitions tested on both models. Open as a class: nothing compares two askings, and three askings can agree on a wrong reading |
| Why holes | A call to the free reader outside a report run had no time limit: one hung for 36 minutes | Closed 2026-12-09: the same ceiling as inside a run |
| Why holes | The check that an answer "could not be read" (delivery check) still tests for digits: a price or a rate said in words gives no finding | Closed 2026-12-10: it reads the plain form of the answers, where an amount or a rate in words is in digits |
| Why holes | Weeks a year, days a week, rates and counts said in words ("forty weeks a year") are not read by the older wording reader | Closed 2026-12-10 by the plain form, which both readers read |
| Why holes | Weeks not worked ("closed 4 weeks of the year") were read as the weeks worked | Closed 2026-12-09: left unread, the year stands whole. Not yet taken off the year |
| Why holes | 22 rewordings change which questions are asked, none a figure | Closed 2026-12-10: 627 of 627 rewordings of 52 businesses hold |
| Why holes | About one new made-up business in four still meets a cause not seen before | Open, and measured properly 2026-12-10 with businesses by a writer who had not seen the code: eight in ten at first, one in three after the rule "checked or asked", two in twelve after that set's own fixes. Add such sets until one arrives with none |
| Unseen sets | Weeks the business is shut ("closed two weeks at Christmas") are not taken off the year | Open: step 7, with trading days and seasons |
| Unseen sets | A rate by the day with no days said is a year of 365 days | Closed 2026-12-10 (step 7): asked on the review page |
| Unseen sets | A yearly stock the reader labels a ceiling with no period ("1,100 trees are ready each year") gives no capacity | Open: the reader's label; by the rule it should be asked, and is not |
| Unseen sets | A period word before its figure ("fortnightly cleaner £60") is read as monthly | Open, found in review |
| Unseen sets | A cost is asked when "a term" or "every season" in its sentence belongs to another figure | By design for now: a needless question, the safe side |
| Unseen sets | "Rs" before an amount is a mark of money for a business in Pakistani or Mauritian rupees and not for one in Indian rupees, whose sign in the standard table is another | Open: the table of signs, not a rule |
| Unseen sets | Day names of other languages that are English words ("china", "mane", "sine") count as days named | Open, found in review |
| Unseen sets | A number word at the start of a sentence before a capital ("Seven Dials rent") is put in digits | Open, found in review |
| Unseen sets | A trader who buys to resell is labelled a buyer of both kinds by the reader | Open: the reader's label, debatable |
| Unseen sets | Decimal commas ("€ 32,50") are left for the founder to confirm | Open: step 11, language |
| 7 | The United Kingdom's rates for one to four years | Closed 2026-12-11: read from the bulletin's workbook (table 4.1, UK total). All five rates are for businesses born in 2020, the only birth year with five recorded, so the row follows one group; 2021's four years (93.4, 70.4, 53.5, 44.6%) are not mixed in, since two groups in one row make the step from year four to five partly a difference between groups. The workbook's counts are kept in survival.py and a test works each rate out again |
| 7 | Survival by trade | Open: both sources publish it; only the all-trades rate is held |
| 7 | Weeks the business is shut are not taken off the year | Open: the days question asks for the weeks a year, and an answer in that form is read; "closed two weeks at Christmas" is still not |
| 7 | A season given as months or dates with no number of days | Open: asked through the days question, not worked out by code |
| 7 | The chart of revenue by year draws three bars of one height where nothing is known past year 1 | Open: true, and says little |
| 10 | Asking the founder for the rung of demand evidence as ticks on the review page | Open: needs web/survey.js and intake.py (another piece of work). The stored reading already takes a tick |
| 10 | Words around the verdict that argue the other way without naming a verdict ("the shop can open as planned" under Not enough evidence) | Open: only the last check could read for it; for phase 2, give the audit the rule's reasons as authoritative |
| 10 | The last check reads every string in the result, the rule's code-written reasons among them, and could cut one | Open: keeping "rule" out of what it reads is a change to the audit's rules, not made in phase 1 |
| 10 | A figure for another place or group (a national spend for a local shop) is not lowered as indirect | Open: only survival, rivals' prices and buyers the founder knows are |
| 10 | A rival's record has no date, so a report stored before 2026-11-12 grades its rival prices as confirmed from a page | Open, a gap in the record |
| 10 | research.py's stamp proves a page read only from 2026-11-14; a checkout that took the change later stamped search results for longer | Open, a gap in the record |
| 10 | A business with fixed costs of nothing gets no break-even from the calculator, so the verdict reads Not enough evidence | Open: economics.py, another piece of work |
| 10 | A capacity said in "classes" is not read by the calculator ("We can run 20 classes a month"); "sessions" is | Open: found while testing; revenue_plan.py, another piece of work |
| 10 | The delivery check runs after the composing pass, so its critical findings do not reach the verdict | Open: verdict.of takes them; the pipeline does not yet pass them |
| 10 | Steps and plan items left out for naming another verdict are not counted | Open, minor |
| 10 | Disagreement between sizing methods is not read as inconsistency | Open: needs a tolerance, a convention to state |
| 10 | No paid run has exercised any of this | Open until one is asked for |
| Unseen sets C and D | A cost by the day with no days said runs over 365 days ("diesel 380 for the day", a boat out 6 days a week for 15 weeks; set F's "two agronomists, each 3 days a week, 15 000 a day") | Closed 2026-12-11, at the third try. Each such line has a question of its own, named by the answer it is in and its amount (`quantity.day_key`), and the answer is that line's alone: it takes that line's place and keeps every other, whether or not it repeats the cost's name, and a whole fixed-costs answer never swallows it. The founder is asked what the cost comes to in a year or a month, for all of them however many there are, since the reader gives days for capacity only; an answer no such figure is read from keeps the question open, and "I don't know yet" closes it with the cost as it was. A cost by the day keeps the days a reader gives it only where its own answer's words bear them out. Only a cost is read from that answer, a refusal in it asks nothing more, a total said in it is that line's and no total of all, and the answer is dropped when the answer it is about is changed. The read-back says "every day of the year" until it is answered |
| Unseen sets C and D | A count multiplied into a figure ("6 shearers x 280 a day", "2 cleaners x £1,800") | Closed 2026-12-11 by structure and read-back, no rule for the sign. A number in the capacity answer, or in a cost answer, that no reading quotes is asked (the "6" when the reader quoted only "280/day"); the capacity's read-back line now says the year it comes to ("280 sheep a day, 120 days a year, so 33,600 a year"), so a count the reader read apart is in front of the founder; a capacity "for each" of several with no one count beside it is asked, as a cost is |
| Unseen sets C and D | Prices quoted on sight, given as examples ("£350 a one-bed flat, £1,200 a house") | Closed 2026-12-11 by read-back: the first stands, as decided, and the price line now says it is "the first of 2 prices you gave (also £1,200 per house); used for every sale". "First" is where the founder said it, never the reader's order of listing (set E: a sachet at 10 listed before the block at 250 made the price 10). The reader is not yet told examples are not prices: a change to its instructions, to be tested on both serving models |
| Unseen sets C and D | Weeks shut said in another language ("4 vko"), and a business paid in one currency that spends in another | Closed 2026-12-11. Weeks: by structure, not by a list of words: a number in the capacity answer that no reading quotes ("4 vko + joulu 1 vko") is asked. Currency: a figure in another currency than the business's ("540 USD a student" beside costs and a goal in dinars) is asked for in the business's money, which is the survey record's currency, else the one the other figures are in; which rate to convert at is the founder's. A price said in two moneys ("£40 a kit, about €46") is not asked for that |
| Unseen sets C and D | A current-sales figure in hours hides the question tying jobs to hours, and share and plan count jobs over 365 days | Open: the business it was seen on is not in sets C to F, and no case was rebuilt. A capacity in hours with a price per job is already asked as a unit (`units_`); a rate by the day with no days is asked. What is left is the share and the plan using a daily capacity over 365 days while its days are asked, which belongs to revenue_rows.py and share.py's use of a figure still in question |

## The ten lines with no place in the record (2026-12-10)

Each of the ten survey lines the record held nothing for, where it stands now. A field is
added only where code can fill it from the founder's own words, or ask, and something reads
it; a field nothing reads, or one a model fills with no quote to check it against, would be
a label the code trusts, which is what the plan removes.

| Line | Now | Why not more here, and what would close it |
|---|---|---|
| rhythm | Held in the record: the days a week, weeks a year and days open in a year a capacity is read with (steps 7 and 8, quantity.py), which the line set's capacity check works through | The line set still lists it as holding nothing: marking it held moves one known failure (a barber's two weeks shut) from the rule layer to the reader's, which changes the line set's recorded baseline (tests/treadle/lines, another session's files), so that is left to its owner. A season given as months or dates with no count of days, and weeks shut, are still asked, not worked out (step 7 rows) |
| rivals named | Read by code: each name the founder gave is a business, a kind of business, not sure which, or none (`analysis/rival_names.py`, `competitor_count.named`), and decides what is looked up, priced and counted | Not a line-set check: that needs expectations in tests/treadle/lines, another session's files. Measured instead over the 52 line businesses (test_treadle_rival_kinds.py): 40 meet the business's point, 4 are asked, 8 name a business and a kind together |
| stage | Not held. The prep's stage is a model's guess when the founder skipped it, and nothing branches on it | Typed from the answer about customer feedback by the survey's reach reader, with a quote checked against the founder's words; its instructions must first be tested on both serving models (the two-model rule of 2026-12-09). Its consumer is the survival note beside the forecast (revenue_rows.py) |
| language | Not held | No quote can check a language label, only the script of the words; its consumers are the map's language and decimal commas, which are step 11 and quantity.py |
| through whom | Not held | Its consumer is a trade price against a retail one in the economics (analysis/economics.py, another session's file); with no consumer a field would be dead |
| how narrow | Not held; the size of the buyer is (`Way.buyers`) | Its consumer is the serviceable market built from narrower buyer groups, the open step 6 row |
| who decides, pays, uses | Not held | No survey question asks it (web/survey.js, another session's file); it belongs with the strategy work of step 9 |
| form | Not held as a label; the founder's words for what is sold are (`Reach.sells`) | A label for goods, service, software or content has no consumer outside the economics, so it would be dead |
| how often bought | Held only for a subscription (its period) | Repeat buying outside a subscription needs a survey question and a consumer in the economics (lifetime value): another session's files |
| rules | The founder's words on rules go to the writers as words | A cap in law is a ceiling on sales, which belongs to the reader of figures (quantity.py, quantity_reader.py, another session's files); its instructions read a number in a rule ("the licence allows 20 at once") as a count, never a capacity, so a legal cap is not a limit on the forecast today |

| 9 | The capital needed to start is never measured | Open: needs a public reader of the one-off costs in quantity.py, a file this step may not edit |
| 9 | Whether the business is the low-cost seller | By design: rivals' costs are not known, and the report says so |
| 9 | A stored report's text that cites the strategy section by its key now reads "(Price and difference)" under the old heading | Open: render.py replaces a key with one name for every report; the stored heading is kept |
| 9 | The survey asks no question on what sets the business apart; a difference is shown only where the founder's answers hold the extracted words | Open: a question in the survey (web/survey.js, another session's file) would ask it |
| 9 | A positioning field that still names a strategy after the re-ask fails the section (its statement cannot be cut) | By design for now; not seen on a run |
| 9 | The label check is a shape check: a rating in other words ("customers have a lot of power") passes | Open until one author writes the prose (phase 2) |
| 9 | Positioning's "proven" rests on the differentiators section, which is model research | Open: step 10, evidence grades |
| 9 | No second positioning axis (breadth of range): nothing about a rival's range is measured | Open |
| 9 | The sections' own OPTIONAL lists lack competitor_count; only the registry, which runs read, holds it | Open, tidy only |
| 9 | A go-to-market price P whose labelled sentence also held its quoted figures fails the section once the sentence is cut | By design for now: the price P must quote them, and it was asked again first |
| 9 | When some analogs are dropped and others kept, the prose may still tell of a dropped one | Open: a fault is entered only when every analog goes; the one author (phase 2) writes the prose from the kept data |
| 9 | Found in passing: one fixed cost on its own ("Pitch fee £300 a month") gave no fixed costs, and a total typed beside its items was added to them (£720 for £360) | Open: the older wording reader (analysis/founder_costs.py, another session's file); typed figures are read first |
