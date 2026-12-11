# Step 9 design: strategy frameworks, measured drivers, no forced labels (2026-12-11)

Step 9 of `SPECTRUM_PLAN_2026-12-08.md`: "Measured drivers for the five forces; no forced
generic strategy; positioning from real prices; personas as hypotheses." The design was
drawn up by a read-only planning pass on the Fable model and is kept here as it was given,
with the builder's notes at the end (what changed while building, and why).

The rule it serves: every label the report prints is derived in code from stated, measured
drivers, or the label is dropped and the drivers are shown instead; where a driver is not
measured, the report says so.

Sources: `out/spectrum-1208/audit-1208/3_basis_audit.md` (strategy frameworks, 28 items:
model 14, arbitrary 6) and `5_literature_forecast_frameworks_evidence.md` topic 3 (Porter
gives no High, Medium or Low scale and asks for quantification; the literature finds no
support for a forced generic pick or a stuck-in-the-middle cut-off; positioning maps should
rest on real prices).

Paths: `A/` means `packs/market_research_next/analysis/`.

## 0. Decisions

- **Five forces:** drop every High, Medium and Low, the governing forces and the profit
  potential. Code builds a table of measured drivers per force, with "not measured" said
  per driver.
- **Generic strategy:** no pick, no confidence, no requirements or risks tables, no stuck
  test. The section becomes "where the business sits": a price ladder against named
  rivals, the founder's own cost figures, and the founder's stated differences.
- **Positioning:** loses its `strategy` field, credits Moore's template, and gains one
  code-written price sentence.
- **Analog markets:** loses the seven-label profile and the lesson confidence; analogs
  must rest on facts code holds.
- **Go to market:** stops reading a strategy.
- **Section keys do not change**, so registry order, `delivery_check._SECTION_KEY` and
  stored reports keep working.
- **Stored reports:** new data carries `"version": 2`; data without it validates and
  renders through the old code, moved to a legacy module.

## 1. Shared module (code only, no model): `A/structure.py`

It consumes only public functions of the files this step may not edit.

### `price_position(context)`

- Founder price: `economics.price(context)` gives `(amount, unit, sign)`; monthly plans
  from `revenue_plan.monthly_tiers(context)`.
- Rival prices: the pricing section's `data.competitors`, only `verified` rivals, never an
  add-on tier.
- Closeness per rival: `rivals.graded(context)`, matched by folded name. A rival that is
  not a rival, or the status quo, is never compared.
- Comparison unit: `monthly` when the founder's price is a month or monthly plans exist
  (each rival's lowest plan with a monthly price in the founder's currency); `per_unit`
  when the singular of the founder's unit equals the singular of the tier's unit
  (billing per unit, same currency); otherwise the rival is refused with a reason
  (`other_unit` with both units kept, `other_currency`, `no_price`).

```
{"founder": {"amount", "unit", "sign", "currency"}, "basis": "monthly" | "per_unit" | None,
 "rivals": [{"name", "closeness", "tier", "price", "gap"}],     # gap = founder - rival
 "below": n, "above": n, "same": n,                             # same = equal to the cent
 "median": {"value", "unit", "sellers"} | None,                 # pricing's own median
 "refused": [{"name", "why", "founder_unit", "rival_unit"}],
 "not_measured": None | "no_founder_price" | "no_rival_price" | "no_shared_unit"}
```

No word such as premium, budget or "in line" is produced; the report prints the gap.

### `drivers(context)`

Each row: `{"id", "force", "factor", "state": "measured" | "not_measured", "values",
"basis": "counted" | "found" | "founder" | "worked_out" | "sourced", "source", "why_not"}`.
Rows hold numbers, names and keys only; sentences are assembled at render time.

| id | Porter sub-factor | Read from | Not measured when |
|---|---|---|---|
| `rivalry.sellers` | Numerous or equally balanced competitors | `sizing.data.share.sellers`, else `share.sellers(context)` | none found or counted |
| `rivalry.named` | same | `rivals.groups(context)` when graded | landscape stored before grades |
| `rivalry.per_seller` | same | `sizing.data.share` (`per_seller`, `even`) | no figure |
| `rivalry.price_spread` | Lack of differentiation or switching costs | pricing `category_range_monthly`, `category_median_monthly`, else `category_median_per_unit` | fewer than two sellers priced |
| `rivalry.concentration` | Numerous or equally balanced competitors | none | always: no seller's share of sales is known |
| `entry.running_cost` | Capital requirements | `economics.figures` row `fixed_costs_month` | no row |
| `entry.capital` | Capital requirements | none today | always: the cost of starting is not read |
| `entry.survival` | (entry and exit) | `survival.beside_forecast(country)` | country not held |
| `buyer.choice` | Buyer faces few switching costs | sellers counted plus one | no count |
| `buyer.count` | Buyer concentration or large volume purchases | `sizing.data.share.customers` | no count |
| `buyer.prices_public` | Buyer has full information | pricing competitors | no pricing section |
| `supplier.cost_share` | Supplier's product is an important input | `economics.figures` rows `unit_cost`, `price` | either missing |
| `substitutes.named` | Buyer propensity to substitute | `rivals.groups(context)["substitutes"]` | not graded |
| `substitutes.price` | Price-performance of substitutes | `price_position` rows that are substitutes | none comparable |

Every other one of the 32 sub-factors gets one fixed not-measured row with a reason key:
`not_asked` (switching cost, share of the buyer's spend, supplier count, licences) or
`no_source` (growth of the trade, exit barriers, scale economies). Render groups these
into one line per force: "Not measured: a, b, c."

## 2. Per section

### five_forces

| Printed today | Basis today | Fault layer | Decision |
|---|---|---|---|
| 32 sub-factor ratings with a "why" | model | writer (free label), rule (no scale exists) | drop; the driver rows instead |
| Overall rating per force | model, the word checked only | rule | drop |
| Governing forces | model | rule | drop: no stated rule ranks forces without a scale |
| Profit potential | model | rule | drop |
| Implications, forced to 2 or 3 | arbitrary count | rule | keep as labelled judgement, 0 to 3, each naming the measured drivers it rests on |
| Judgement note | step 1 stopgap | | legacy render only |

The model is still asked for implications (each with `rests_on` driver ids) and the prose
envelope. Code drops an implication with no valid measured id; zero is valid; they print
under "What this may mean (the report's judgement)" with the drivers each rests on.

### generic_strategy

| Printed today | Basis | Layer | Decision |
|---|---|---|---|
| Recommended strategy, focus basis | model pick | writer, rule | drop |
| Confidence | no rubric | rule | drop |
| Requirements fit and statuses | fixed list tied to the pick | rule | drop |
| Risks and relevance | the same | rule | drop |
| Six stuck questions, count, threshold | arbitrary | rule | drop |

New content, all from code ("Price and difference"): the price ladder against named
rivals with the refused rows and reasons; the founder's own cost figures and the sentence
that rivals' costs are not published, so whether the business is a low-cost seller is not
measured; the founder's stated difference, quoted, only when the founder stated it, with
the sentence that no customer evidence here tests it; where it sells, from the reach
record. One model call remains for the prose envelope only. `REQUIRED` becomes empty.

### positioning

| Printed today | Layer | Decision |
|---|---|---|
| Statement from the frame | | keep; credit Geoffrey Moore's template (Crossing the Chasm) |
| `strategy` field, "Strategy: x." | orchestrator (overwritten from the generic pick) | remove |
| `proven` flag | writer (the model's say-so) | true only when a `proof_quote` the model gives is found in the differentiators section's text |
| "Rests on" column | | keep |

New: `data["price_position"]` and one code sentence ("Of 4 rivals priced a month, 1
charges less and 3 more."), or the not-measured reason. `REQUIRED` drops
`generic_strategy`, so a failure there no longer takes positioning and go-to-market with
it. A second map axis (breadth of range) is not built: no rival attribute is measured.

### analog_markets

| Printed today | Decision |
|---|---|
| Seven-characteristic profile | drop all seven labels: none can be derived (no count threshold supports "fragmented" or "duopoly"; adoption stage, disruption, network effects and regulation have no measurement). A code-built table "What is known of the business" instead, one id per row |
| "Shares: ..." three or more characteristic keys | replaced by `resembles`: 1 to 3 items `{"fact": id, "how": sentence}`; code checks each id is a fact that holds a value |
| 3 to 5 analogs | 0 to 5; with none, "No earlier market is offered as a guide." |
| Lesson confidence | drop |
| Trajectory, inflection points, traits, failure modes, lessons, what does not carry over | keep as labelled model analysis with the existing disclosures |

### Consumers

- `go_to_market`: reads the positioning statement and price position, never a strategy.
- `registry`: generic strategy requires nothing; positioning no longer requires it.
- `document.py`: titles say what each section now is; personas are titled as hypotheses
  (the only persona change in scope; persona prompts are prose and wait for phase 2).
- `print/adapter.py`: the forces chart (a dot per rating) goes, since its ratings are gone.
- `NOTICE.md`: what is still taken from the adapted sources and what was dropped.

## 3. Data shapes and stored reports

```
five_forces       {"version": 2, "drivers": [row], "implications": [{"text", "rests_on": [id]}]}
generic_strategy  {"version": 2, "price": price_position, "cost": [rows], "differences": {...} | None, "sells": [lines]}
positioning       {"version": 2, "fields": {7 fields}, "statement", "price_position"}
analog_markets    {"version": 2, "facts": [{"id", "label", "value"}], "analogs": [...], "lessons": [...], "non_transferable": [...]}
```

Stored data reaches the code through `render.py` (every render, including a stored job's)
and `contracts.validate_section_input` (a downstream re-run validates its stored
upstream). So `validate_data` and `render_data` send data without `"version": 2` to
`A/strategy_legacy.py`, which holds today's code unchanged.

## 4. Build order (one commit each)

1. `A/structure.py`, no behaviour change, with `test_treadle_structure.py`: each driver,
   each not-measured case, the price comparison's units, currencies and refusals.
2. five_forces version 2, the legacy module, the print chart removed.
3. generic_strategy and positioning version 2, go_to_market, registry, titles.
4. analog_markets version 2, the guard test that no strategy section prints a label code
   did not derive, and the documents.

## 5. Risks and open questions

1. Stored reports keep their old labels (as in steps 5 and 6).
2. Capital to enter is never measured: needs a public reader of one-off costs in
   `quantity.py` (a file this step may not edit).
3. With no count, no prices and no costs, the forces section is mostly "not measured":
   correct by the rule; read the first paid run for how it looks.
4. No second positioning axis.
5. The `proven` flag rests on the differentiators section, model research whose
   "verified" is undefined: step 10.
6. Survival rates cover every trade, not this one: step 11.
7. Prose can still imply a label in words no guard lists: phase 2 replaces the prose.
8. Pricing's competitor names and the graded names are matched by folded equality; a
   mismatch shows "closeness not graded", never a guess.
9. Personas beyond the title are prose prompts: phase 2.
10. Units are matched through `revenue_plan.singular`; a pair it cannot match is refused,
    never forced.

## Builder's notes

Filled in while building; each part's commit says the same.

- **Four parts, as planned**: structure.py (8111d5e); five forces and the legacy module
  (15ca3f2); price and difference, positioning, go-to-market, registry and headings
  (97100e7); analog markets, the guard test and the documents (the fourth commit).
- **Rows of drivers**: `buyer.choice` (sellers plus one) was left out: it repeats the sellers
  row and reads as a claim about switching. Rows hold their basis key and the words are made
  at render time; the review of part 1 made the words follow share.py's two bases (counted on
  the map, or found by search) and say "at most" where the sellers are a floor.
- **Prose check** (`labels.py`, not in the design as a module): the re-ask goes through
  `base.ask(also=...)`, and an answer asked again only for its wording is kept, with a fault
  entered, when the re-ask comes back unusable. Porter's sub-factor names, place names and a
  label that a "not measured" governs are left alone; a sub-factor rated by name is caught.
- **Price section**: no "where it sells" block (the reach record is shown elsewhere). The
  founder's difference is the founder's own sentence, quoted only where an answer describing
  the business holds the extracted words, four words at least, as whole words, with no denial
  before them: the attribute is a model's reading, and a reading is not the founder's words.
- **Positioning**: a field carrying a label is asked again, then fails the section; the
  proof quote must sit inside one statement that does not call the claim unverified.
- **Headings**: a stored strategy section keeps its old heading. Its text that cites the
  section by key now reads the new name: the key replacement in render.py is global.
- **competitor_count** is optional for all four strategy sections, so the rival grades they
  read match the competitor pages'.
- **Personas**: headed "hypotheses not yet tested"; their prompts are prose and wait for
  phase 2.
