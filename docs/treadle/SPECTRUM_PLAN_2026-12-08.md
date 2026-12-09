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
   strategy; positioning from real prices; personas as hypotheses.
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
