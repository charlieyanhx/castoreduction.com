# Print: the report's final step

Plan, 2026-11-20. Status, 2026-11-23: built, uncommitted on treadle/phase-0.

- **Print** (phases 2 to 4, 6, 7): `treadle/print/` (model, theme, layout, checker, pdf) and
  `packs/market_research_next/print/` (adapter, charts, art, html_blocks, theme, disclosures).
  A run of a printing type saves `report.pdf` beside `report.html`, dated by the run's start;
  `GET /runs/{id}/report.pdf` serves it; the CLI writes `<out>.pdf`. A refusal or browser
  failure never fails the run and is recorded in status.json. Same report, same HTML and
  same PDF bytes (Chrome's timestamps are rewritten in place; a new Chrome may change bytes).
  `scripts/treadle_print.py` prints any saved run; `scripts/treadle_print_fixtures.py` builds
  the six fixtures. Tests: test_treadle_print_frame, _pack, _service, _site_map,
  _competitor_site, _competitor_search_area, _open_questions_once.
- **Upstream** (items 1 to 12): all done in code. Item 11 (market size) relies on the
  fallbacks the template work added; item 12 also covers rival and community findings.
- **Measured**: all 240 saved runs print without a crash; the refusals are content those runs
  stored before the fixes. Fresh runs (2026-11-23) return verdicts across the scale, write in
  third person, keep their map data, centre, site, stated radius and named rivals.
- **Product** (2026-11-23): a new report's page is the printed document in a header bar
  (PDF, Reports, Workshop; `templates/treadle_chrome.html`); the download is the print step's
  PDF, cached by page hash under `out/print/`. A report the print refuses (old stored text)
  falls back to the plain renderer in the same frame. The workshop works on these reports:
  the analyst reads the report as text (`print.report_text`, `report/workshop_treadle.py`)
  and links "[Exhibit N]" to the exhibit; Rewrite recomposes the verdict, short answer,
  next steps and 90-day plan with the founder's notes (`report/rewrite_treadle.py`,
  `compose.produce(notes=)`), withheld and refunded if it would break a house rule; Re-run
  starts a new report from the corrected survey answers, paid from the pool, refunded if it
  produces nothing (`routes/jobs.py` `_treadle_rerun`, `routes/research.launch_report`). The
  sidebar wears the report's palette (`templates/treadle_workshop_skin.html`). Tests:
  test_treadle_workshop. `scripts/dev_workshop_server.py` seeds one at `/dev/claim?kind=new`.
- **Open**: static Inter files (Chrome embeds the variable font as Type 3); a cover library
  beyond the five beta places; api.py's checkout change needs a server restart to go live.

## Goal

Treadle's last stage turns a finished `Report` into the PDF a founder receives and may
forward to a lender, landlord or investor. The layout is the one prototyped in
`docs/treadle/beta-edition/premium/`: Castor's mark and Inter, a cover with a drawing of
the place, a one-page verdict summary, the template's nine parts, numbered exhibits with
source lines, charts, a map of rivals, and the disclosures.

The rule this step follows, after exhibitkit: **print makes no judgement.** The same
`Report` always produces the same HTML, and the PDF differs only in the creation date
Chrome stamps on it. Every word and number on the page was already in the `Report`; print
chooses layout, never content. A house-rule checker runs before printing and refuses a
report that breaks the rules, the way `exhibitkit check` refuses a document.

## Where the prototype stands

| Prototype step | Deterministic? | Where it goes |
|---|---|---|
| `extract.py`: scrapes the finished HTML page | yes, but reads the wrong thing | replaced: print reads `document.build(report)` and the section data directly |
| `verdict.py`: Opus writes the verdict | no | moves upstream into the composing pass (`compose.py`) |
| `voice.py`: Gemini rewrites into third person | no | moves upstream into the writers' prompts; print only checks |
| `art.py`, `charts.py`, `render.py`, `report.css` | yes | become the print module, reading structured data |
| `build.sh`: headless Chrome | yes | Playwright's Chromium, already in the production image |

## Before print: changes upstream in the engine

These change what the engine writes, so they belong in the engine and the pack, not in
print. Each lands and is checked on fresh runs before print relies on it.

1. **Verdict in the composing pass.** `compose.py` returns `verdict` (one of Proceed /
   Proceed with conditions / Test before committing / Rework the plan), `headline`,
   `rationale`, `deciding_question` and `figures_to_check`. `parse()` rejects anything
   outside the four, and the number guard covers the new fields. The prompt and checks in
   `premium/verdict.py` are the reference. (Proposed as its own session.)
   *Checked 2026-11-20, after all six beta verdicts came back "Test before committing":*
   the prompt does discriminate. Three made-up cases gave Rework for a plan below
   break-even and Proceed with conditions for a conditional one, but a business selling
   three times break-even also got Proceed with conditions, because an unrelated open
   question (insurance) blocked Proceed. The six were honest: each brief's paid demand sits
   below its break-even (bike about 23 jobs a month against 65, candle about 204 against
   372 at its mix, clinic and office plants none paid, coffee 120 a weekend day against
   176, junk "a few jobs"). Two changes when this moves into `compose.py`: an open question
   blocks Proceed only when it could move the figure the verdict rests on; and the eval
   corpus gains two fresh briefs, one that should Proceed and one that should Rework, so
   the verdict's range is tested, not only its middle.
2. **Third person at the source.** The writers' prompts (`writer_prompt.py`, and the
   composing prompt) address "the founder" and "the business". A pack check, the same one
   print runs, flags any section that still uses second person, so it fails at write time,
   not at print.
3. **Template labels.** "You said" becomes "Founder", and the part titles become Executive
   summary, The business on paper, Customers, Competition, Market size, Strategy, Launch
   plan, Open questions, Appendix. This happens once, in `document.py`'s `PARTS` and
   `LEGEND`, so the web page and the PDF agree.
4. **The site and the search centre on the map.** `competitor_count` measures its 1.6 km
   radius from the median position of the first five places Google ranked
   (`competitor_count.py:248`), and does not keep that point; the saved runs cannot rebuild
   it, because rivals and other places are ranked separately. It should store
   `centre: {lat, lng}` so the ring can be drawn where it was measured. It should also store
   the founder's location as Google Places located it (`site`), but only when the brief names
   one place and Google's match contains its first named part. "Mesa and Chandler" or
   "North Leeds: Chapel Allerton, Headingley" name several areas, and any single pin would
   be a guess; the prototype found Google matching a street inside such lists.
   `premium/geo.py` implements this rule.
4a. **Map data captured at run time.** The run fetches OpenStreetMap roads, water, parks and
   rail for the map's area once (Overpass API, with backoff) and saves them with the run, so
   print draws only from saved data and stays deterministic. Small streets are dropped past
   a 2.5 km half-width. Attribution: "© OpenStreetMap contributors (ODbL)". No map is
   drawn with fewer than two points.
5. **Place for the cover.** The pack records `place: {country, city, region, kind}` with
   `kind` one of `city`, `town`, `rural`, `online`, taken from the confirmed location and
   the venture's channel. The cover drawing is chosen from this (below).

### Content defects found in the six beta PDFs (review, 2026-11-20)

All six premium PDFs were read in full. Print would faithfully reproduce these, so they
are fixed upstream, in the order below. Every verdict was "Test before committing"; whether
the verdict step can return anything else is checked after item 7.

6. **Leaked internal text (all six).** Strings meant for us reach the founder:
   - the founder's raw pricing answer, shown twice and joined with ".;": once as
     `The founder states:` (`pricing.py:641`), once as `Founder's stated pricing:`
     (`pricing.py:737`);
   - the winnable-share formula, `pre launch base 2% x 1/(1 + 1/10) ...` (`sizing.py:803`),
     with no share or amount beside it;
   - "Code checks that each analog..." (`analog_markets.py:33`), "Support review excluded N
     records" (`business_object/integration.py:153`) and "A community archive lookup
     failed" (`community_discovery.py:33`), all shown as open questions;
   - the launch plan's "no category median or stated price was available" when the founder
     stated one, and ranges with no currency ("range from 10 to 200.0"), from the prompt
     rule and payload at `go_to_market.py:55`.
   Fix: one pricing line, cleaned; the share as a reader sentence; engine notes kept out of
   the open questions; formatted money in the go-to-market payload. A test renders the six
   saved runs and fails on any of these strings. **Done: 99a0bd2.** Still leaking: the
   sizing assumption "Positioning factor ... clamped to [0.5, 2.0]".
7. **The verdict's price comparison (bike, clinic, coffee, junk).** `pricing.py:592` always
   compares with the rival's cheapest tier ("lowest plan"), and the writer adds rival
   prices that are in no exhibit (Barista's $4.50 to $5.00, a "$700 to $1,000 franchise
   range"). Fix: compare with the tier that matches the founder's offer, and the number
   guard holds the verdict to figures with an exhibit row. **Done: 4178a28, 9f5935b.** The
   comparison places the price between a rival's plans, add-ons are marked at extraction,
   seat bands are read by headcount, and `document.build` drops any sentence that gives a
   rival a price it does not publish. Fresh coffee and clinic runs confirmed the comparison
   and add-on marks live; the composing pass now re-asks on malformed JSON.
8. **Questions the founder already answered.** The readiness checks
   (`business_object/readiness.py:56`) count an answer only as a fully scoped fact, so
   "basic tune £45" leaves "What numeric unit price ... apply?" tagged NOT IN THE FOUNDER'S
   ANSWERS. Fix: a stated price, rival or area satisfies its question.
9. **Break-even.** `economics.py:51` divides by 30 calendar days while capacity counts
   working days; the founder's own pay is left out silently (bike, candle, clinic, coffee);
   there is no blended-price case (candle: about 963 a month against a plan of 750) and a
   planned hire is not run through it (office plants: 35 becomes 55 clients). Fix: per
   working day, say when founder pay is absent, blend channel prices, cost a planned hire.
   **Done: f13c476, 0b50998.** Also fixed on the way: a cost's parts added to their own
   "all in" total (candle $20, really $10), and a per-item price with per-visit costs now
   meets per client a month (office plants: £110 a client, 34.5 to break even, 54.5 after
   the hire). Not yet seen in a fresh run.
10. **Competitor search area.** `RADIUS_M = 1600` (`competitor_count.py:36`) whatever the
   service area (4 miles for bike, nationwide for candle), and rivals the founder named are
   not added. Fix: radius from the stated area, named rivals always searched.
11. **Market size empty where public data exists** (five of six): use ONS Nomis, County
   Business Patterns and the Census, which the engine already calls.
12. **Padding and filler.** Price tables repeated row for row as findings
   (`pricing.py:620`); the same open question asked 6 to 12 times; "Stuck in the middle:
   0 of 6" counting unassessable flags as no (`generic_strategy.py:138`); "creative flair:
   met" with no evidence.

Print-side items from the same review, for this plan's own code:

- "plan" on the break-even chart only for a founder figure, never a Castor estimate
  (`premium/charts.py:182`, `premium/render.py:177`);
- "Where the figures come from" counts sourced competitor prices, not only Exhibit 1;
- the disclosures name only the data sources the report used (UK reports cite the US
  Census and BLS today, `premium/render.py:387`).

## Shape of the code

The split follows the existing rule that the frame never imports the soul
(`test_the_frame_does_not_import_the_soul.py`).

### Frame: `treadle/print/` (knows nothing about market research)

- `document.py`: the print document model. `PrintDoc(meta, cover, summary, parts,
  disclosures)`; `Part(id, title, icon, sections)`; `Section(title, blocks)`; block types
  `Para`, `List`, `Card(kind=found|assumptions|notice)`, `Quote`, `Table`, `Chart`
  (an SVG string plus the numbers it draws), and `Exhibit(title, body, source, note)`.
  `Exhibit.source` is required: it cannot be built without one.
- `theme.py`: tokens (colours, type scale, page sizes), loaded from a theme file. Castor
  is the first theme; the tokens come from `web/brand.css`.
- `layout.py`: `PrintDoc` to HTML, escaping every value. Exhibit numbering in document
  order, running header and footer, page size by country (Letter for US and Canada, A4
  elsewhere).
- `check.py`: the house rules (below). Returns errors and warnings; print refuses on errors.
- `pdf.py`: HTML to PDF through Playwright's Chromium (`page.pdf`, tagged output, print
  backgrounds). One function, `render_pdf(html) -> bytes`; no other module touches a browser.
- `assets/`: Inter (woff2, OFL licence file alongside) and the Castor mark.

### Pack: `packs/market_research_next/print/` (the market-research layout)

- `adapter.py`: `to_print(report) -> PrintDoc`. Reads `document.build(report)` for parts,
  gaps and composition, `render.key_figures` for the labelled figures, and section `data`
  for the charts. It is the only file that knows where each value lives.
- `charts.py`: the prototype's chart builders, fed structured data instead of table text:

  | Chart | Reads |
  |---|---|
  | one sale, price to margin | revenue rows from `key_figures` (price, cost of one sale) |
  | break-even lines, plan bar | the same rows, plus fixed costs and year 1 volume |
  | revenue by year | year rows, with their Worked out or Estimate label |
  | rival map and ranked list | `competitor_count.data.competitors[].lat/lng/reviews`, `site` |
  | rating against reviews | the same, drawn only with five or more rivals |
  | price ladder | `pricing.data.competitors[].tiers[].monthly_price or price`, founder prices |
  | market layers or estimate range | `sizing.data.methods`, `composition.estimate` |
  | five forces matrix | `five_forces.data.forces.<force>.rating` and `.subfactors[].rating` |
  | open questions by part | `document.gaps[].affects` |
  | where the figures come from | the labels on the `key_figures` rows |

  A chart is drawn only when its inputs exist and pass its own minimum (two years of
  revenue, five rivals for the scatter, three published tiers for the ladder). Otherwise
  the section shows its table alone, and no placeholder is printed.
- `art.py`: the mark, part icons and cover drawings.
- `pages.py`: the cover, the verdict summary, the contents and the open-questions pages,
  built from `PrintDoc` blocks.

### Cover drawings

Five places were hand drawn for the beta; that does not scale. The choice is deterministic,
from `place`:

1. a **drawn library** of cities, keyed by `country/city` (starting with the beta's
   Portland, Leeds, Manchester, Kingston, Mesa, and growing with demand);
2. otherwise a **generated scene** by `kind`: a skyline for `city`, a high street for
   `town`, hills and fields for `rural`, an abstract grid for `online`. It is seeded from
   the place name, so the same place always gets the same drawing.

No drawing traces photographs or other artwork; every scene is built from simple shapes.

## House rules (`treadle/print/check.py`)

Errors, which stop printing:

- an exhibit without a source line;
- "n/a", "N/A", "None", "null" or "NaN" anywhere a reader sees it;
- second person ("you", "your") in prose, unless quoting the founder;
- an em dash;
- a number in the verdict, headline or rationale that is not in the figures or a section's
  text;
- a chart whose drawn numbers are not exactly the numbers in its source table or data;
- a verdict outside the four;
- engine text a reader should never see: the winnable-share formula, "Code checks",
  "Support review excluded", "archive lookup failed", ".;", a money range with no currency;
- the same table shown again as a list.

Warnings, which print anyway:

- a section with no text;
- a table over 80 rows (it splits, but should be looked at);
- an exhibit never mentioned in the text.

## Determinism and tests

- **Snapshot tests**: the six beta runs (`out/treadle-scorecard/<run>/report.json`) are
  rendered to HTML and compared with checked-in snapshots under `tests/treadle/print/`.
  A layout change updates the snapshots in the same commit, so the diff shows exactly what
  moved.
- **No model call**: a test makes every LLM entry point raise, then prints all six reports.
- **Same twice**: a test renders the same report twice and compares the HTML byte for byte.
- **Checker tests**: one crafted failing case per rule, and the six beta reports passing.
- **PDF smoke**: one report printed through Chromium, asserting the page count is in range,
  Inter is embedded, and the first page's text includes the verdict. Skipped where
  Chromium is missing, as `test_report_pdf.py` does today.
- **Golden baseline**: `scripts/treadle_baseline.py --check` must still pass: the web page
  is unchanged except for the label renames, which update the golden file once.

## Wiring

- `ReportType` (`treadle/spec.py`) gains an optional `print` hook beside its existing
  `render: Optional[Callable[[Any], str]]`; the market-research pack sets it to `to_print`.
- `treadle/service/runs.py` writes `report.pdf` next to `report.html` when the pack prints,
  and `runs.pdf(run_id)` reads it back. The HTTP service adds `GET /runs/{id}/report.pdf`,
  and the CLI gets `--pdf`.
- Printing never fails a run. If the checker refuses or Chromium errors, the run keeps its
  HTML, records why in the run's events, and the PDF link is absent rather than broken.

## Phases

| # | Work | Done when |
|---|---|---|
| 0 | Template work on `beta/report-template` committed (another session owns it) | `document.build` is on a branch print can build on |
| 1 | Upstream: verdict fields, third-person prompts, label renames | fresh runs return a verdict from the four and pass the second-person check |
| 1a | Upstream content fixes 6 to 12, leaked text first | the six saved runs re-render with none of the leaked strings; fresh runs for 7 to 11 |
| 2 | Frame: `treadle/print` model, theme, layout, checker, pdf | the checker tests pass; a hand-built `PrintDoc` prints |
| 3 | Pack: adapter and charts reading structured data | the six beta runs print with every chart the prototype had, from data not text |
| 4 | Cover drawings: library plus generated fallback | every place kind prints a cover; same place, same drawing |
| 5 | Site geocode and place record in the pack | the map shows the site pin on fresh runs |
| 6 | Wiring: `report.pdf`, HTTP route, CLI flag | a service run yields a downloadable PDF |
| 7 | Snapshot, determinism and no-model tests; baseline check | the full suite passes; the summary line is read, not tailed |

Phases 2 to 4 can be built against the six saved runs while 0 and 1 land, because the
adapter reads fields that already exist. The verdict page shows the composing pass's short
answer until phase 1 adds the verdict fields.

## Decisions for review

1. **PDF engine.** Playwright's Chromium (recommended: already in the image, and it handled
   every layout feature the prototype used) or WeasyPrint (pure Python, already used by the
   old Castor PDF, but weaker on grid layouts).
2. **Exhibitkit.** Borrow its rules and document model (recommended) or depend on the
   package. Its LaTeX output cannot do the cover art or the card layouts, so only its ideas
   carry over.
3. **Web page and PDF from one source.** Render the web report from the same `PrintDoc`
   later, so the two never drift (recommended as a follow-up, not part of this plan), or
   keep `render.py` as it is.
4. **Cover drawing library.** Which cities to draw by hand first, beyond the beta five:
   whichever places paying customers name most often in their first month is a reasonable rule.
5. **Paper size.** By country as above, or one size for everyone.
