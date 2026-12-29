# utility-map — buildout plan

Persistent reference across sessions. **Update the Session Log at the bottom every session.**

Owner: Nathan. Purpose: the location-intelligence layer for the BTM electrification design & economics tool. The map answers "what is possible and what is it worth at *this address*" before the Python app runs a full design.

---

## 0. Guiding decisions

**Separate data from presentation.** Do not inline datasets into the HTML. Data lives in `data/processed/` as normalized CSV; a build script emits a compact JSON payload the map fetches at runtime. The Python app reads the same `data/processed/` files. One source of truth, two consumers.

**EIA utility ID is the universal join key.** Every dataset gets an `eia_id` column. HIFLD's `ID` field is the EIA utility ID, which is what makes the map joinable at all. Anything that can't be keyed to `eia_id` needs an explicit documented reason.

**Every row carries provenance.** `source_url`, `last_verified`, `confidence` on every record in every dataset, same convention as `programs.csv`. Non-negotiable — this data goes stale quarterly and will eventually back customer proposals.

**Screening vs. binding.** The map is a screening tool. Hosting capacity, HIFLD polygons, and program availability are all approximate. Never let map output flow into a customer-facing number without a re-verification step.

### Repo layout

```
utility-map/
  data/
    raw/          # immutable per-source snapshots, dated
    processed/    # normalized, eia_id-keyed, one file per layer
    crosswalk/    # name -> eia_id resolution, incl. manual overrides
  scripts/        # ingest + build + validate
  docs/           # published map + reports (GitHub Pages)
  PLAN.md
```

---

## 1. Data layers — status and priority

| # | Layer | Status | Priority | File |
|---|---|---|---|---|
| A | DR / TOU / BESS programs | **457 rows built**, unverified, PA/NJ/DE thin | Phase 1 | `data/processed/programs.csv` |
| B | EIA ID crosswalk | not started — **blocks everything** | Phase 0 | `data/crosswalk/utility_eia_crosswalk.csv` |
| C | Interconnection rules | not started | Phase 2 | `data/processed/interconnection.csv` |
| D | Full bill structure | not started | Phase 3 | `data/processed/bill_structure.csv` |
| E | Aggregator / CSP coverage | not started | Phase 4 | `data/processed/aggregators.csv` |
| F | EIA-861 utility stats | not started | Phase 5 | `data/processed/eia861_*.csv` |
| G | Hosting capacity | not started | Phase 6 | `data/processed/hosting_capacity.csv` |
| H | Historical nodal LMP | not started | Phase 7 | out-of-repo (too large) |

---

## Phase 0 — Crosswalk + scaffold `[IN PROGRESS]`

**Why first:** `programs.csv` keys on free-text `utility_name`; the map keys on EIA ID. They do not join. Nothing else can be integrated until this exists.

- [x] Repo scaffold, move `programs.csv` and reports in
- [x] Write `norm()` name-normalization, mirrored in Python and JS (parity-tested, passing)
- [x] Hand-write `data/crosswalk/aliases.csv` (97 entries, most still `unconfirmed`)
- [x] `scripts/build_map_payload.py` → `docs/data/programs.json`
- [ ] **Open the map, read the console, confirm the `unconfirmed` aliases** — unmatched utilities are logged via `console.table`
- [ ] Click "Export crosswalk CSV", save to `data/crosswalk/utility_eia_crosswalk.csv`, commit
- [ ] Add `eia_id` column to `programs.csv` from the exported crosswalk

**Approach change (decided session 2).** The sandbox has no outbound network — only `web_fetch`/`WebSearch` reach the internet, and `web_fetch` has a ~200-char URL cap that blocks multi-term ArcGIS queries. Pulling all ~2,931 HIFLD records through the model's context to build the crosswalk offline is expensive and slow. **The browser already loads HIFLD.** So: match client-side with `norm()` + an alias table, and have the map *export* the resolved `eia_id → utility_name` crosswalk. The browser is the network-enabled compute the build environment lacks. Offline crosswalk becomes a committed artifact rather than something we recompute.

**Known gotchas:**
- **HIFLD `STATE` is the utility's home state, not every state it serves.** `STATE='WV'` returns 4 records — no Appalachian Power, no Mon Power, no Potomac Edison. `STATE='NJ'` returns no JCP&L or Rockland. Never filter attributes by state and assume completeness. Geographic coverage is still fine because the polygons cross state lines.
- HIFLD names are municipal-style (`CITY OF LANSING - (MI)`); ~40 needed hand aliases.
- One utility → many EIA IDs and many polygons; several utilities share one HIFLD record across two tariff jurisdictions (APCo VA/WV, Potomac Edison MD/WV, Pepco DC/MD, Delmarva DE/MD). Crosswalk is many-to-one both directions.
- HIFLD `TYPE` is frequently `NOT AVAILABLE`. Our `ownership_type` is better — **we override HIFLD's, done in v0.6.**
- A point often falls inside several overlapping polygons. v0.6 collects all hits and prefers the one with program data; it lists the others.
- ~20 of our 143 entities are state agencies or G&T co-ops with **no retail polygon at all** — they can never match. Handled via the `scope` field (`utility` / `state` / `wholesale` / `rto`), so they don't pollute the match rate.

## Phase 1 — Programs into the map `[MOSTLY DONE — v0.6]`

- [x] `scripts/build_map_payload.py` → `docs/data/programs.json` (314 KB; 111 utility-scope, 16 wholesale, 4 state agencies, 32 market products)
- [x] Replaced heuristic RTO coloring with verified `rto`, falling back to the heuristic
- [x] Override HIFLD `TYPE` with our `ownership_type`
- [x] Detail drawer replaces the cramped Leaflet popup — programs grouped by category, collapsible, with source links and confidence badges
- [x] Color-by: RTO, ownership, program count, storage-eligible count
- [x] Placeholder sections for Interconnection / Bill / Aggregators / Hosting capacity so later phases have a home
- [x] RTO wholesale products shown per territory based on its RTO
- [ ] **Verify in browser** — match rate, alias corrections, drawer rendering
- [ ] Snapshot HIFLD to local GeoJSON so the map stops re-querying ArcGIS on every load

**Backlog carried in:** PA/NJ/DE top-up (17/9/5 rows — the worst gap, and it's the richest BESS region); independent source verification of the 25-row sample (never ran); `peak_offpeak_rates` only 24% populated.

**Backlog carried in:** PA/NJ/DE top-up (17/9/5 rows — the worst gap, and it's the richest BESS region); independent source verification of the 25-row sample (never ran); `peak_offpeak_rates` only 24% populated.

## Phase 1b — "Has program?" presence layer `[BUILT — 160/305 scanned]`

**Reframed goal (session 4):** the layer that matters is *which utilities have programs*, in two
buckets — **habit** (customer responds to a price signal: TOU/RTP/CPP/demand/EV rate) and
**dispatch** (utility or aggregator controls the asset: DLC/BYOT/BYOD/VPP/curtailment) — split
residential / C&I. Completeness means the *absence* color is trustworthy, which requires three
states per cell: `Yes` / `No` (checked, none found) / `Unknown` (not researched). A fourth,
`ViaAggregator`, is reserved for dispatch once Phase 4 exists.

Decisions: separate res / C&I layers; denominator = every territory >10k customers (387 in the
22 states); CSP route renders as a distinct state, not as Yes.

- [x] Denominator pulled from HIFLD: `data/raw/hifld_over10k.csv` — 387 territories, 56.2M customers
- [x] `scripts/build_presence.py` → `data/processed/presence.csv` + `docs/data/presence.json` (keyed by EIA ID — no name matching)
- [x] Derived Yes from `programs.csv` (109 territories); 4 map views + drawer chips
- [x] Presence scan clusters A (MN/ND/SD/WI), B (MI/IA/IL), E (AR/LA/MS/TX) — 160 rows, zero malformed
- [ ] **Clusters C (IN/OH, 52), D (KY/MO, 62), F (PA/NJ/MD/DE/VA/WV/DC, 31) — 145 targets, killed by monthly spend limit before first write.** Target files and schema are on disk; just re-run.
- [ ] Re-scan the 51 rows that came back fully Unknown (mostly WebSearch quota exhaustion mid-run, not absence)
- [ ] Out-of-footprint tagging is in — TVA (20), SPP (9), AECI/Other (9) render gray. Verify Evergy/Empire/Black Hills got tagged when cluster D runs.

**Current state:** 87% of customers have at least one cell resolved. Yes/No/Unknown per cell —
res_habit 107/39/241 · res_dispatch 97/25/265 · ci_habit 47/12/328 · ci_dispatch 99/7/281.
`ci_habit` is structurally the hardest cell: most utilities don't publish C&I TOU design clearly.

**Findings worth keeping:**
- HIFLD "NORTHERN STATES POWER CO" (267k) is NSP-**Wisconsin**; "... - MINNESOTA" (1.5M) is NSP-MN. My alias had them backwards for two sessions — fixed, and the fix un-collided the two entities in the payload (131 → 132).
- `norm()` mangled "CO-OP" (→ "OP") because punctuation stripping ran before word replacement. Fixed in both Python and JS; parity re-tested.
- The 82 already-researched utilities cover **82% of customers**; the 305 scan targets are 18%. The long tail is long but light.
- Central EPA (MS) is TVA, not Cooperative Energy — agent caught and corrected my brief.
- "Carroll Electric Cooperative" exists in both AR and OH; an agent nearly cross-attributed and caught it. Name-only lookups are a trap.

## Phase 2 — Interconnection rules → the address drawer `[BUILT — needs verification]`

- [x] `interconnection_SCHEMA.md` — two files, state rules as the floor, utility rows as deltas
- [x] `data/processed/interconnection_state.csv` — **22 states**, 31 columns
- [x] `data/processed/interconnection_utility.csv` — **97 utility deltas**, 21 columns, **100% join** against `programs.csv`
- [x] Payload + drawer rendering: utility deltas shown first, state default below, "no deviations on file" stated explicitly rather than left blank
- [ ] Verify in browser
- [ ] Backfill `grid_charging_allowed` (see below)

**The headline result is a negative one.** `grid_charging_allowed` — whether a battery may charge from the grid and still export or receive credit, which is the cell that decides whether arbitrage is legal at all — is **`Unclear` for 13 of 22 states**. This is not a research failure; most states simply never wrote a rule for it, because their net-metering statutes predate customer storage. Missouri's and Mississippi's rules contain no mention of batteries whatsoever (confirmed by direct text search).

Practical consequence: in those 13 states the answer is determined by utility practice and interconnection-engineer discretion, not by published rule. **Model it as a per-utility unknown with a risk premium, not as a permission.** Resolving it means calling utility interconnection desks, which is a phone-call project, not a research project.

Where it *is* answered: NJ (BPU actively enabling), MD (PSC approved storage provisions), IL (Level 1–4 forms address grid charging and non-export explicitly). Two states are `Yes-but-not-credited`. That trio plus PA is where storage arbitrage has the clearest legal footing.

### Other Phase 2 findings worth carrying forward

- **Michigan is the only state with a clear rule that adding a battery to a legacy net-metered PV system does not forfeit grandfathering** (R 460.920(5)(m)). IN/OH/KY/VA/WV produced no statutory answer. This single question decides most retrofit deals — treat it as a per-utility question to confirm before quoting a retrofit.
- **Mississippi H.B. 1139 (2016)** bars the MPSC from setting cooperative compensation, so ~57% of MS ratepayers are outside the state rule entirely.
- **Louisiana has no statewide interconnection standard at all** — it is utility-tariff-specific.
- **Pennsylvania's 200% sizing rule** derives from the AEPS Act statutory definition (73 P.S. § 1648.2), not from 52 Pa. Code § 75.13 — the PUC tried to codify it in the regulation in 2016 and IRRC struck it. Cite the statute.
- **Correction to an earlier assumption:** the Maryland PSC storage pilots at BGE/Pepco/Potomac Edison are utility-owned grid assets, not customer BYOD tariffs. Only Delmarva's (Sunverge VPP, 110 homes) matches a BYOD model.
- **Live cap risk:** MD's 3,000 MW aggregate cap is ~51% used but the community-solar pipeline may exhaust it; PSC has asked the legislature to act in 2026. NJ (5.8%) and DE (8%, raised from 5% in 2022) both have subscription-level gaps.
- **Virginia standby charge:** threshold moves 15 → 20 kW AC on 7/1/2026 under HB 1255; Dominion at $2.79/kW distribution + $1.40/kW transmission.
- **West Virginia grandfathering:** AEP/Wheeling Power cutoff is an interconnection application by 2/28/2026, ~12.4¢/kWh after. Mon Power/Potomac Edison is a separate 2024 regime, 25-year grandfathering, cutover 3/27/2024.
- `standby_threshold_kw` is only 64% populated; `export_credit_value` 82%.

### Original scope notes

The highest-value thing in the popup: it determines whether a design is *legal* before whether it's profitable.

Per utility capture: system size caps by customer class; export limits and non-export/limited-export options; standby charges and their kW threshold; UL 1741-SA/SB and IEEE 1547 requirements; external disconnect switch requirement; interconnection application fees and study thresholds; net-metering aggregate cap and current subscription level; expedited/fast-track eligibility; typical timeline; whether storage may charge from grid and still export; AHJ/permitting notes.

Source order: state PUC interconnection rules first (they set the floor for all IOUs in the state — big efficiency win), then per-utility tariff deviations, then co-op/muni which set their own.

**Design note:** state-level rules and utility-level deviations should be two files — `interconnection_state.csv` and `interconnection_utility.csv` — with the utility file holding only deltas. Avoids duplicating one rule 40 times.

## Phase 3 — Full bill structure

`programs.csv` captures rate *design*, not the whole bill. NPV needs the whole bill.

Capture per rate schedule: fixed/customer charge; energy charges by season and period; demand charges incl. ratchets; all riders (fuel/PCA, capacity, transmission, EE surcharge, decoupling); minimum bills; taxes/franchise fees; and the escalation history for the last 5–10 years so the app can fit a real escalation rate rather than assume 2.5%.

**Watch:** fuel/PCA riders can move a residential bill 10–20% and are updated monthly or quarterly. Model them as a time series, not a constant.

## Phase 4 — Aggregator / CSP layer

**The gap in `programs.csv`.** It is utility-program-centric. Most residential BTM assets actually reach DR and ancillary markets through a third-party CSP, not a utility tariff. Without this layer the app will systematically understate revenue in territories with no utility program but active aggregators.

Capture per CSP × territory: which CSPs operate where (Voltus, CPower, Enel X, EnergyHub, Leapfrog, Tesla/Sunrun VPPs, Renew Home); asset types accepted; residential vs C&I; revenue share / $ per kW-yr offered; which RTO product they bid into; contract length and exit terms; whether they stack with the utility program in the same territory.

Sources: CSP websites, PJM/MISO registered-CRA lists, state DR program participant lists.

## Phase 5 — EIA-861

**Blocked from the sandbox** (`eia.gov` is not on the fetch allowlist and the sandbox has no outbound network). Download the zip manually on the host, drop it in `data/raw/`, then parse locally.

Files worth parsing: Utility Data (ownership, RTO membership, service territory), Sales to Ultimate Customers (revenue/sales/customers by class → derived average ¢/kWh, a sanity check on Phase 3), Demand Response (actual enrollment, incentive payments, energy/peak savings by utility — ground truth against our program table), Net Metering (installed DG capacity and customer counts by utility), Reliability (SAIDI/SAIFI → backup value, which is the only quantitative handle on the customer-satisfaction objective).

Also the authoritative full utility roster — the only way to know what the long tail we skipped actually contains.

## Phase 6 — Hosting capacity

**Source found: [DOE U.S. Atlas of Electric Distribution System Hosting Capacity Maps](https://www.energy.gov/cmei/vehicles/us-atlas-electric-distribution-system-hosting-capacity-maps)** — 58 utilities and state agencies across 26 states + DC + PR as of May 2024. Start here rather than hunting utility by utility.

- [ ] Pull the Atlas list, filter to the 21-state footprint (expect ~12–18 utilities)
- [ ] For each, find the underlying ArcGIS REST service URL behind the viewer (this is the actual work)
- [ ] Ingest as GeoJSON; store feeder/line-section geometry + capacity values

**Two caveats that matter:**
1. Nearly all published HCA is **generation** hosting capacity. Our thesis is maximal electrification — a **load** addition problem. Load hosting capacity is rarely published. Expect to model load headroom ourselves from transformer/feeder proxies, or treat it as unknown risk.
2. HCA is non-binding, feeder-resolution, refreshed quarterly-to-annually. Render it as a risk flag, never a constraint.

## Phase 7 — Historical nodal LMP

Deferred by decision. This is the arbitrage signal and the largest dataset by far.

Approach when we get there: don't warehouse it in this repo. Either hit MISO/PJM APIs live, or use GridStatus.io rather than building ingest. Needs a location → pnode mapping, which is its own problem. Store aggregate statistics (TB2/TB4 spread by node by month, hours-at-price-percentile) in the map; keep full time series out-of-repo for the Python app.

---

## NYISO — COMPLETE (session 5, 2026-09-11)

First region onboarded through `plans/PLAYBOOK.md` and the research skill. **12 territories >10k**
(the region file guessed ~25; actual is 12 — NY's municipal tail sits almost entirely below the
threshold). All four phases done:

| Phase | Result |
|---|---|
| Presence | 5 municipals scanned. 4 of 5 are `No` across the board; **Rockville Centre runs a real utility-dispatched smart-thermostat DSM program** (PSC Case 07-E-1303, event called 7/16/2024, 158 customers, 0.3 MW) — res + C&I dispatch both Yes. |
| Programs | **88 rows** across 7 IOU/authority entities + NYSERDA statewide. Con Ed 14, National Grid 9, and 9 each for O&R / NYSEG / RG&E / Central Hudson / LIPA. |
| Interconnection | 2 state rows (PSC-regulated IOUs; LIPA separately) + 7 utility deltas. |
| Wholesale | **32 NYISO-market rows**, 28 Primary. |

**120 NY rows total, 105 Primary / 15 Secondary / 0 Unverified** — the cleanest provenance of any
region so far, because NY publishes tariffs and PSC orders well.

### Findings that corrected the region plan

- **Rockland Electric is EIA 16213, filed under `STATE=NY`.** It is O&R's New Jersey subsidiary and
  a PJM utility. This closes one of the five unmatched utilities outstanding since session 4 —
  added to `EXTRA_IDS`.
- **Massachusetts Electric (1.35M) and Nantucket Electric also file under NY** but are National
  Grid MA / ISO-NE. Added to the denominator with `rto=ISO-NE` and all cells `Unknown`, so they
  render as out-of-footprint gray rather than silently as "<10k". They belong to the ISO-NE phase.
- **LIPA is confirmed not subject to PSL §66-j or the state SIR** (its own Dec 2025 filing says so,
  citing Case 19-E-0079) — but it voluntarily mirrors the state framework closely, diverging in
  real ways: 5,000 kW non-residential NEM cap vs 2,000, no aggregate program cap at all, and an
  annual cash-out of banked credits.
- **The CSRP/DLRP parallel-program lead was right** — but not uniformly. **Central Hudson has no
  DLRP and no Term/Auto-DLM**, only CSRP and Targeted DR. Do not assume IOU parity in New York.
- **NYSEG/RG&E DLRP reportedly pays $0.00/kW-month.** Marked Secondary, sourced to a search index
  of the DPS Case 14-E-0423 annual report rather than a page-by-page read. **Worth one confirmation
  pass**: any model treating "has a DLRP" as revenue will over-credit both utilities.
- **`grid_charging_allowed` = `Yes` for the NY IOUs** — the SIR expressly studies an ESS's Maximum
  Import alongside Maximum Export. That is the first unambiguous `Yes` in the dataset; 17 of 22
  MISO/PJM states were `Unclear`. For LIPA it is `Unclear` (Maximum Import is declared in SGIP
  Appendix J, but no document says how grid-charged export is credited).
- Central Hudson's TDR ($6.82/kW-mo) and CSRP ($1.23–1.54/kW-mo) are **mutually exclusive**.
- LIPA exempts stand-alone storage reaching SGIP Step 3 before 2030-12-31 from Buyback Contract
  Demand Charges for 15 years — a dated economic cliff worth modeling.

### Known gaps carried forward

Standby $/kW rates at all five non-Con-Ed utilities (structure confirmed, numbers live in tariff
leaves not exposed as HTML); PSEG LI System Peak Relief has no published $/kW (set by MCOS study);
LIPA Battery Storage Rewards payment is aggregator-set — the agent correctly declined to write the
"$250/kWh" figure circulating on vendor sites.

## CAISO / California — COMPLETE (session 6, 2026-09-23)

29 territories >10k. Programs 90 rows (PG&E 19, SCE 14, SDG&E 7, CA statewide 12, 9 public
utilities 26, CAISO wholesale 12). Presence 17. Interconnection 1 state row + 12 utility rows.

Findings:
- **6 of 9 large CA public utilities are outside CAISO** (LADWP, Glendale, SMUD, MID, TID, IID →
  `WECC-nonRTO`). Merced ID sits in TID's BA (non-CAISO); Lassen MUD is inside CAISO/PG&E. The map
  treats `WECC-nonRTO` rows *with our data* as researched.
- **Battery retrofit on grandfathered NEM 2.0 does NOT forfeit NEM 2.0** (D.22-12-056; PG&E NEM2
  SC 8.b, SCE NEM-ST SC 8.d) — **except** storage added via SGIP with reservation accepted on/after
  2024-06-04 → moves to Net Billing Tariff (D.24-03-071), with equity/resiliency budget exemptions.
- **grid_charging_allowed = Yes-but-not-credited** under NBT/NEM paired storage: grid charging is
  allowed; only renewable-derived export earns credit (≤10 kW: monthly cap on exports; >10 kW:
  extra metering or power control). LADWP and MID require non-export for storage.
- **DRAM ended 2024-12-31** (D.24-04-006). **DER aggregations (DERP) cannot provide RA or
  Regulation** — only Spin/Non-Spin. Regulation needs the wholesale NGR model. CA has no
  opt-out on third-party aggregation. No WEIM/EDAM path for customer batteries in non-CAISO BAs.
- Unverified carry-forwards in `data/raw/interconnection/ic_CA_gaps.md` and
  `chunk_CA_caiso_wholesale_gaps.md` (SDG&E NEM-ST not read directly; several POU tariff PDFs
  did not render; flexible-RA must-offer window from 2018 BPM).

Bug fixed: `icStates` was keyed by state alone, so a state's second rule set overwrote the first —
NY IOUs were showing LIPA's rules. Now a list per state; drawer picks the rule set whose
`applies_to` names the utility and shows the others collapsed.

## Beyond MISO + PJM

Region buildout plans live in **`plans/`** — see `plans/README.md` for the sequence and cost
estimates. `plans/PLAYBOOK.md` is the generic recipe; `plans/rto_*.md` and `plans/region_*.md`
hold per-region deltas; `plans/prompts/` has the four agent prompt templates.

The research loop itself is packaged as a skill at
`.claude/skills/utility-program-research/` so any agent gets the schema-reading, incremental-write,
source-tier and validation discipline without being re-taught. Its `validate_csv.py` is tested
both ways — it passes all four current datasets and catches planted field-count, missing-URL,
blank-RTO, bad-tier, and missing-target defects.

Recommended order: finish MISO/PJM (clusters C/D/F) → NYISO → ISO-NE → CAISO → Southeast →
ERCOT (blocked on the aggregator layer) → West → SPP. Full national coverage ≈ 10.5M tokens.

## Provenance — source tiers (decided session 4)

High/Medium/Low was the research agent's self-assessment and was dropped. Every row now carries a
derived **source tier**, computed in `scripts/source_tier.py` from the `source_url` domain plus the
researcher's original note, erring toward the lower tier:

- **Primary** — the link *is* the source: utility tariff/program page, regulator order, RTO manual, statute.
- **Secondary** — the link *reports on* the source: news, DSIRE/OpenEI, trade press, a G&T describing a member program.
- **Unverified** — no usable link, or the link doesn't show the claim.

Raw `confidence` columns are retained for audit but not displayed. New research writes the tier
vocabulary directly (schemas updated). Current split — programs 247 / 150 / 28; state rules
20 / 2 / 0; utility deltas 32 / 40 / 25; presence Yes-cells 106 / 69 / 2.

Known limitation: "Primary" is a domain heuristic, not a fetch. A link on the utility's domain
that 404s or points at the wrong page still reads Primary. A link-checker pass (HEAD every
`source_url`, demote dead ones) is cheap and should run before any customer-facing use.

## Ongoing — bug/debt list

- [ ] Link-checker pass over every `source_url`; demote dead/redirected-to-homepage links to Unverified.

- [x] **CARTO basemap tiles return "API KEY REQUIRED"** (observed live 2026-09-09) — switched to OSM standard tiles in `93b78e9`. Move to a keyed provider before real traffic.
- [x] **v0.6 verified live 2026-09-09** at https://nap7645.github.io/utility-map/ — 1,478 territories load; 387 presence + 132 utilities + 22 state rules load; 109/112 researched utilities match; presence views color correctly; drawer renders chips → programs → interconnection (utility delta open, state default collapsed). Not yet verified: crosswalk export click, address lookup, mobile collapse (commit after the verified one).
- [x] Regression caught in verification: adding `TX` to `STATES` loaded ~300 ERCOT territories and recentered the map on Texas. Removed; Entergy Texas and SWEPCO now load by ID via `EXTRA_IDS`.
- [ ] Muscatine P&W is not in HIFLD under any name; Rockland Electric is filed under NY. Both stay unmatched until an EIA ID is added to `EXTRA_IDS`.
- [ ] **Policy question:** a well-researched IOU (DTE, 16 rows) shows `C&I · price signal: Unknown` because `build_presence.py` only derives Yes from `programs.csv`, never No. Options: (a) leave as-is — honest, but looks unresearched; (b) infer No when a utility has ≥N rows and none in the cell. Leaning (a) until the C/D/F scan lands.
- [ ] The browser pane used for verification doesn't tick CSS transitions; drawer `.open` applies but the 0.18s slide never completes there. Real browsers should be fine — confirm once on a phone.

- [ ] RTO assignment in the map is a heuristic; replace with verified data (Phase 1)
- [ ] HIFLD `TYPE` shows `NOT AVAILABLE` for many municipals; override with our `ownership_type`
- [ ] Map re-queries ArcGIS on every load — no caching, slow. Snapshot territories to local GeoJSON.
- [ ] `docs/index.html` and `utility_map_v0.5.html` are duplicates and will drift. Pick one; make the other a build artifact.
- [ ] Nominatim geocoding has no error handling and no usage-policy compliance (needs a User-Agent, rate limiting)
- [ ] No `last_verified` staleness surfacing in the UI — rows should visibly age
- [ ] `programs.csv` confidence ratings are self-reported by the research agents, never independently audited
- [ ] 13 Active rows sourced to news articles rather than tariffs; 20 to third-party aggregators

---

## Working notes for future sessions

- Sessions hit API limits. **Write files early and incrementally**; do not hold work in memory to write at the end. Two research runs were lost that way.
- Research subagents work well for breadth. Give them a schema file to read, a hard "never invent a row" rule, mandatory source URLs, and instructions to write incrementally.
- Long `web_fetch` URLs fail with `cowork_web_fetch_url_too_long`. Keep query strings minimal.
- Large `web_fetch` responses persist to a file instead of returning inline — read them from that path.

## Session log

**2026-08-08 — Session 1.** Built `programs.csv`: 457 rows, 142 utilities, 22 states + DC, 22 columns, every row source-linked. Nine parallel research agents by cluster. Two agents lost to session limits (PA/NJ/DE top-up, and the independent verification pass) — both still outstanding. Wrote `COVERAGE_REPORT.md` and `COVERAGE_GAPS.md`.

**2026-08-09 — Session 2.** Scaffolded repo, moved data in, wrote this plan. Identified the EIA-ID join gap as the blocker. Located the DOE Hosting Capacity Atlas as the Phase 6 source. Discovered HIFLD's `STATE` is home-state-only, which invalidates state-filtered attribute queries. Pivoted the crosswalk to a browser-side join with an exportable crosswalk. Built `norm()` (Python + JS, parity-tested), `aliases.csv` (97 entries), `build_map_payload.py`, and map **v0.6** with a detail drawer, verified RTO/ownership overrides, program-count layers, overlapping-polygon handling, and placeholder sections for Phases 2/3/4/6. `utility_map_v0.5.html` → `docs/legacy_v0.5.html`; `docs/index.html` is now canonical.

**2026-08-09 — Session 3.** Phase 2 built. Five research agents by region → 22 state rule rows + 97 utility delta rows, joining 100% against `programs.csv`. Wired into the payload and the drawer (utility deltas first, state default beneath, explicit "no deviations on file" rather than silent blanks). Key negative finding: `grid_charging_allowed` is unresolved in 13 of 22 states because the rules predate customer storage.

Process note: two of five agents again emitted unquoted-comma CSVs. A dedicated repair agent realigned them semantically rather than re-researching — much cheaper, and the right move since all the content was present, just misplaced. **Next time, put "write with `csv.writer`, then re-read and assert field counts" directly in the research prompt.** Three of five agents did this unprompted; two did not.

**2026-09-09 — Session 4.** Reframed the target as the "has program?" presence layer (Phase 1b). Pulled the 387-territory >10k denominator from HIFLD by state (home-state field; multi-state IOUs are filed under HQ state — OH holds FirstEnergy and AEP subs). Built `build_presence.py`, four map views, drawer chips. Six scan agents launched; three completed (160 rows, zero malformed — the `csv.writer` + assert mandate worked); three died on a **monthly spend limit** before writing anything. Fixed the NSP-MN/WI alias inversion and the `norm()` CO-OP bug. Aliases now 65 confirmed / 47 unconfirmed.

Budget note: the monthly spend limit is a hard wall, unlike the session limits. Each presence-scan agent cost ~270–350k tokens for 37–62 utilities. Remaining 145 targets ≈ 3 agents ≈ ~900k tokens. WebSearch has a 200-call-per-agent cap that two agents hit — a follow-up pass on the 51 all-Unknown rows should be a separate small agent.

**Next session — start here:**
1. Re-run presence scan clusters **C, D, F** (prompts are in this session's transcript; schema + targets on disk). That closes the >10k denominator.
2. Open `docs/index.html`, switch to the four "Has program?" views, sanity-check colors against a few utilities you know. Check `console.table` of unmatched.
3. Export the crosswalk CSV, commit, add `eia_id` to `programs.csv`.
4. Then Phase 4 (aggregators) — it feeds the `ViaAggregator` state and is the last piece of the presence layer — before Phase 3 (bill structure).

### 2026-09-24 — MISO/PJM gap scans + Southeast presence
- Gap scans C/D/F merged (145 rows). KY splits EKPC→PJM / Big Rivers→MISO / TVA; MO co-ops AECI; Frankfort PB = SERC-nonRTO; Citizens (MO) = WVPA/MISO.
- Southeast denominator (248 territories, NC/SC/GA/AL/FL/TN) + presence scans SE1–5 merged. SE1 (NC) and SE2 (GA) and SE4 (FL) hit the 200-WebSearch cap → ~30 small munis all-Unknown; see scan_SE*_gaps.md.
- Follow-ups: CEPCI load-control → ci_dispatch for 19 SC co-ops; PowerSouth members (12 AL) all Unknown; TVA LPC retail TOU (52 unchecked); panhandle FL co-op BA unverified.
- Next: SE programs (≈25 load-bearing utilities) + interconnection (NC/SC/GA, AL/FL/TN).

### 2026-09-25 — SE wave 2 HANDOFF (all 6 agents killed by session limit; files are resumable)
Relaunch each with the SAME spec; the skill's resume step continues partial files. Utility names = join keys (from scan_SE*.csv utility_name).
- Programs, Sonnet → data/raw/program_chunks/chunk_SE_carolinas.csv: Duke Energy Carolinas, LLC (NC+SC); Duke Energy Progress, LLC (NC+SC); Georgia Power Company; Alabama Power Company; Dominion Energy South Carolina; Santee Cooper (South Carolina Public Service Authority); Jackson EMC; Cobb EMC; Sawnee EMC; GreyStone Power Corporation; Walton EMC; EnergyUnited; Berkeley Electric Cooperative. rto SERC-nonRTO. Priorities: PowerPair, NC solar choice/bridge, Power Manager/EnergyWise/BYOT/PowerShare, SC Act 62, GA Power TOU + BYOD pilot, AL capacity reservation charge.
- Programs, Sonnet → chunk_SE_florida.csv: Florida Power & Light Company; Duke Energy Florida, LLC; Tampa Electric Company; JEA; Orlando Utilities Commission; Withlacoochee River Electric Cooperative; Lee County Electric Cooperative (LCEC); SECO Energy; Clay Electric Cooperative, Inc.; Lakeland Electric; City of Tallahassee Utilities; Gainesville Regional Utilities. rto FRCC-nonRTO.
- Programs, Sonnet → chunk_SE_tva.csv: "Tennessee Valley Authority" (wholesale provider rows: Smart Thermostat Rewards, PowerFlex/Peak Rewards, TOU wholesale, Dispersed Power/Green Connect, EV) + LPC retail rows: Nashville Electric Service; Memphis Light, Gas and Water Division; Middle Tennessee Electric; Knoxville Utilities Board; EPB (Electric Power Board of Chattanooga); Huntsville Utilities; Volunteer Energy Cooperative; Cumberland Electric Membership Corporation. rto TVA.
- Interconnection, Opus → data/raw/interconnection/ic_SEa_{state,utility}.csv: NC (done, Secondary — upgrade via NCUC PDF in browser pane), SC, GA + utility deltas for the Carolinas/GA list above.
- Interconnection, Opus → ic_SEb_*: AL, FL (Rule 25-6.065), TN (TVA) + deltas for Alabama Power, the FL list, and NES/MLGW/KUB/EPB/Huntsville.
- Presence fill, Sonnet: edit scan_SE1–4 in place (Unknown cells only), priorities in each scan_SE*_gaps.md; CEPCI ci_dispatch; PowerSouth co-ops; FL panhandle BA. After it finishes, presence_scan.csv must be re-synced from raw by eia_id (merge_region dedups and will NOT pick up in-place edits).
Then: merge_region.py --tag SE (programs/ic), alias fixes, --apply, verify live, commit.

### 2026-09-26 — Southeast COMPLETE
- Programs +98 (chunk_SE_carolinas/florida/tva), interconnection 6 states + 31 utility deltas (ic_SEa/SEb), presence fill pass.
- CEPCI-sourced ci_dispatch=Yes on 19 SC co-ops reset to Unknown (homepage language only; no C&I program documented).
- Drawer top redesigned: "Ways customers here can lower their bill" table (plain language, program names, source links).
- Open: EPB interconnection terms unpublished; grid_charging_allowed "Unclear" on nearly all SE co-op/muni rows; ~103 territories nationally still fully Unknown.
- Next per user order: Texas design decision (retail choice) → ERCOT; then West, SPP, ISO-NE.

### 2026-09-26 — ISO-NE in progress (HANDOFF)
- Done + merged (99d1a6a): denominator (38 + 2 NY-filed National Grid MA), presence scan_NE (40), programs chunk_NE_cs (67, Opus) + chunk_NE_rest (37). Map: STATES += CT/MA/RI/NH/VT/ME, ISO-NE researched. User must re-run snapshot_boundaries.py.
- Partial (session limit), NOT merged — relaunch same prompts, resume step continues:
  - ic_NEa (MA done; RI, CT + 12 utility deltas left) — Opus
  - ic_NEb (NH, VT done; ME + 9 utility deltas left) — Opus
  - chunk_NE_wholesale (8 rows; DRR energy, reserves, DASI, regulation, Order 2222 capacity, BTM/net-metered restrictions left) — Opus
- Then: merge_region.py --tag NEa / NEb / NE, verify, commit. Then West + NW (plans/region_west.md).
- Flags: GMP ESS/BYOD tariffs "available until 2026-09-30 unless otherwise ordered" — recheck Oct. CT munis / BELD do NOT have ConnectedSolutions (aggregator sites misattribute). NH: grid-charging of exporting batteries banned from 2027-01-01 (HB 1718) unless utility-dispatched.

### 2026-09-26 — ISO-NE COMPLETE; West in progress (HANDOFF)
- ISO-NE done (9d7da01): interconnection 6 states + 15 deltas, wholesale 22 rows. Holyoke export row corrected (buy-all DG credit ~6.3¢, not NEM — installer-site error).
- West: denominator merged (140 + El Paso Electric via EXTRA_IDS); presence W1 (WA/ID), W2 (OR/MT/WY), W3 (CO/UT) merged (6d7511f). User must re-run snapshot_boundaries.py (10 new states).
- NEXT (not yet launched — classifier outage):
  - W4 presence (NV/AZ/NM + EPE), Sonnet → scan_W4.csv, targets_W4.csv
  - Programs Opus → chunk_W_ref.csv: Xcel Energy Colorado (Public Service Co of Colorado); Arizona Public Service Co; Salt River Project; Portland General Electric; PacifiCorp (Pacific Power OR / Rocky Mountain Power WY-ID-UT) [per-state rows]
  - Programs Sonnet → chunk_W_pnw.csv: Puget Sound Energy; Idaho Power; Seattle City Light; Avista; NorthWestern Energy; Snohomish County PUD; Clark Public Utilities; Tacoma Power; Eugene Water & Electric Board (EWEB); Flathead Electric Cooperative; Benton PUD; Grant County PUD
  - Programs Sonnet → chunk_W_sw.csv: Colorado Springs Utilities; CORE Electric Cooperative; United Power; Black Hills Energy (Colorado Electric); Fort Collins Utilities; Holy Cross Energy; + W4 big ones (Tucson Electric Power, NV Energy x2, PNM, El Paso Electric, UNS Electric, Trico, SSVEC) — use scan_W4 utility_name strings
  - Interconnection Opus x3: {WA,OR,ID,MT}, {CO,WY,UT}, {AZ,NV,NM}; wholesale Sonnet (WEIM/WEIS, EDAM/Markets+ status, SPP RTO West)

### 2026-09-27 → 10-02 — Rank 0 for all 50 states (spec: plans/SPEC.md)
- Texas (ERCOT + SPP/MISO/WECC parts): 71 territories; TDUs show retail-choice rule (time-based = None found, device control = TDU load-management SOPs); ERCOT statewide rows (ADER, ERS, SB 1699, Backup Power Package). Programs: TDUs (Opus) + Austin/CPS/co-ops/SPS/Entergy TX/EPE.
- SPP: OK/KS/NE 56 territories; programs OG&E, PSO, Evergy KS, OPPD, LES, NPPD, OEC, Edmond, OMPA, Midwest, KC BPU.
- West finished: W4 (NV/AZ/NM) presence; programs reference IOUs (Opus: Xcel CO, APS, SRP, TEP, PGE, PacifiCorp x4 states, NV Energy x2), PNW, Mountain/SW locals.
- AK/HI: 10 territories, 61 program rows; islanded market labels; 48/AK/HI jump buttons; map opens on lower 48.
- Verifier agents (audit/verify_*.md) found + fixed: -999,999 customers; scan notes now shown in drawer; STATE overrides (AEP Texas -> TX, Black Hills CO -> CO, AK Power & Telephone -> AK); SWEPCO = SPP; stale title/status text; matched-count bug; boundary GeoJSON now fetched no-cache (stale snapshot was served).
- Corrections: Southeastern Electric (OK) reset (SD co-op sources); Lubbock = retail choice; Snohomish/Avista pilots closed; Holyoke = buy-all DG credit.
- Fill pass: all-Unknown 158 -> 100 (2.1M customers). fill1 done; fill2 (KY/MO/TX/OK/KS/NE) and fill3 (SE/West/NE) cut off by limit — relaunch with data/raw/presence_scan/fill2_targets.csv / fill3_targets.csv (edit scan files in place; merge_region.py now updates merged presence rows from raw).
- UI: overlap cycling (researched-then-smallest first; repeat click cycles; clickable list). Renamed back to "Utility Map".
- Validator now rejects non-Yes/No/Unknown cell values.
- OPEN: Kiamichi Electric AECI vs WFEC; 5 eastern-MT co-ops fall back to MISO via HIFLD control-area code; AK/HI + overlap-cycling live verification pending.
- NEXT: (1) verify AK/HI + cycling live; (2) relaunch fill2/fill3; (3) audit prep — rubric (audit/RUBRIC.md) + automated audit script; then sampled agent audit (~2.5M).

### 2026-10-02 — Verification, fill2/fill3, audit prep (HANDOFF)
- Verified live (HEAD 96d3b4e) by independent Sonnet agent: AK/HI buttons, drawers, overlap cycling, no-cache geojson all PASS (audit/verify_AKHI_cycling_2026-10-02.md). 3 minor defects fixed in docs/index.html: no-polygon lookup now closes drawer + resets overlap; repeat address search cycles; LG&E/KU 'Non-RTO' now -> 'LG&E/KU (non-RTO)'; coverage text now includes AK, HI; lookup text follows the current territory while cycling. Re-verified locally (audit/verify_UIfixes_*, verify_joinfix_*): PASS. NOT yet re-verified on the live site: needs push.
- Audit script found 2 real defects, fixed + verified: polygons 11788 (Consumers Energy, IA co-op) and 3726 (Clay Electric, IL) took the MI/FL utilities' programs via name join -> JOIN_EXCLUDE in index.html; Eastern Maine Electric Coop (NBSO) had no governing body -> 'Other-nonRTO' label (grey-green).
- Fill pass: fill2 (57 targets) + fill3 (48) run by Sonnet; 4 Yes + 38 No resolved (agent self-tallies were wrong, counted by cell diff; 0 existing Yes/No overwritten). Independent Opus audit (audit/verify_fillpass_2026-10-02.md): Yes 3/4 confirmed (1 inconclusive), No 37/38 confirmed. Corrections applied: Greer CPW (7654) res_habit No->Yes (EV TOU Code 110); Rock Hill (16195) ci_habit Yes->Unknown. All-Unknown territories 100 -> 89 (2.08M -> 1.83M customers). Most remaining Unknowns are unreadable sites (403/JS/robots) - a fill pass will not move them; needs a browser-capable agent or manual lookup.
- Merged with merge_region.py --apply for tags D, SPP, TX, SE, W (scan_F / scan_NE had only gaps.md edits). No boundary changes this round, so snapshot_boundaries.py does NOT need re-running.
- Audit prep: audit/RUBRIC.md; scripts/audit.py (SPEC 6.2 checks A1-A8, report in audit/AUTOMATED_latest.md; verified by mutation testing, audit/verify_auditscript*.md). A6 link check must be run locally: `python3 scripts/audit.py --links`.
- Hardest finding: A1 FAILS on real data by design - 5 Texas denominator rows (Oncor 44372, CenterPoint 8901, TNMP 40051, AEP Texas Central 3278, AEP Texas North 20404) have blank customers (HIFLD -999999). Pepco filled from HIFLD geojson (927,660). Fix = EIA-861 customer counts; until then they are missing from top-10-by-customers draws.
- OPEN judgment calls: Platte-Clay (15138) ci_habit No vs Lexington NC ci_habit Yes (both coincident-peak demand billing; verifier says Platte-Clay is arguably Yes) - decide the schema rule; Columbia MO (4045) res_dispatch=Yes could not be re-found by the verifier; Murray (13137) res_habit No rests on a seasonal-tier reading; A4 lists 17 polygons whose HIFLD STATE differs from the utility state (info, centroids shown) - skim for more JOIN_EXCLUDE cases.
- NEXT: (1) user pushes, then re-checks live: Consumers Energy IA / Clay Electric IL drawers empty, Eastern Maine in legend; (2) user runs audit.py --links; (3) decide sampled agent audit scope (estimate in chat; ~5M at full SPEC 6.2, not the 2.5M in the earlier note).

### 2026-10-02 (later) — Ownership, dead links, Rank 1 plan (HANDOFF)
- Ownership: presence.json now carries `ow` (from scan ownership_type); index.html ownerOf = programs -> presence -> HIFLD TYPE. Target territories with Unknown ownership 56 -> 0 (audit/verify_ownership_2026-10-02.md). 13 PUDs/SRP-type rows reclassified Federal/State -> Municipal (political subdivisions; consistent with the other 40). Not resolved: Modern Electric Water Co (WA, scan=Municipal, HIFLD=Cooperative) and Carroll County (TN, scan=Cooperative, HIFLD=Municipal) - check. Polygon 3726 (Clay Electric IL, <10k) now shows Unknown (was wrongly Cooperative via the FL join).
- Dead links (65 x 404 on the A6 run): 19 URLs swapped, 26 loaded fine via WebFetch (listed in audit/linkcheck_exceptions.txt; A6 counts them OK), 16 unresolved (note added / program rows set Unverified). Opus verification (audit/verify_linkrepair_2026-10-02.md): all swaps hold; corrections applied: Union Power res_habit No->Yes + ci_habit Unknown->Yes; Cuivre River res_dispatch Yes->Unknown; Tallahassee TOU prices; NHEC TER = Closed to new enrollment; Seattle TempWise = Terminated; Duquesne tariff ref; KC BPU, Pepco MD, Berkeley EC, CenterPoint IN South (DR-BYOT) field fixes. Earlier suspicion that AEP Texas/AEP Ohio tariff URLs were invented was wrong: they existed and have newer versions.
- A6 projected after repairs: still ~91% strict (115 URLs return 403 to scripts; ~97% if 403 counted live). SPEC bar is <4xx: decide whether 403 = inconclusive.
- Rank 1 plan: plans/RANK1.md (bill structure, LMP history, hosting capacity, aggregators; order, cost, 5 decisions).
- OPEN: 5 TX denominators blank customers; Platte-Clay vs Lexington ci_habit; Columbia MO res_dispatch; audit in a NEW session (rubric + audit.py ready).

### 2026-10-12 - Audit wave 1 + first fixes (HANDOFF)
- Sampled audit (seed 20261002, top-5 + samples): MISO, West, SE complete; NYISO/AKHI/CAISO partial (weekly limit hit); ERCOT, ISO-NE, PJM, SPP, state IC not run. No region meets the bars yet (see audit/SUMMARY.md, audit/DEFECTS.md, audit/AUDIT_*.md).
- Fixed + verified (audit/verify_auditfixes_2026-10-12.md): 31 top-utility dollar figures (Hawaii rates marked 'adjusts monthly'; Xcel CO PG/S-EV figures withdrawn pending re-pull), 12 C&I/res_dispatch 'No' cells flipped to Yes via data/raw/presence_scan/scan_AUDIT.csv (DTE, Consumers, Ameren MO, I&M MI, LADWP, United Power, Black Hills CO, LG&E, KU, Niagara Mohawk). Pre-existing malformed rows remain in chunk_01_miso_north.csv and chunk_03_miso_ia_il_mo.csv (not mine; validator fails them).
- NEXT: finish NYISO/AKHI/CAISO, then ERCOT, ISO-NE, PJM, SPP, IC; fix remaining DEFECTS.md items (non-top program rows, Yes refutations) and re-verify; re-run audit to confirm bars.

## 2026-10-12 (b) — audit chunk 2 + defect fixes + habit rule
- Audits done (Opus, seed 20261002): IC 74 items, NYISO/AKHI/CAISO resumed to 0 NOT_DONE. Rollup: scripts/audit_rollup.py -> audit/SUMMARY.md, DEFECTS.md.
- Defect pass: 42 applied / 43 already / 15 skipped (audit/fixlog_defects_2026-10-12.json), verified (audit/verify_defectfix_2026-10-12.md).
- Rule change in build_presence.py: derived Yes ignores Terminated, Proposed/pending, Closed-to-new rows; Demand-Charge no longer sets ci_habit; cells backed only by those rows stay Unknown (never inferred No). 15 utilities refilled via scan_AUDIT.csv (audit/fill_rulechange_2026-10-12.md), verified (audit/verify_rulechange_2026-10-12.md). ComEd ci_habit -> Yes (Rate BESH).
- Open: Duke PowerShare Storage DEC vs DEP attribution unproven; Banning/Riverside ci_dispatch left; Black Hills CO res_dispatch Yes->No unverified; Delmarva DE Energy Wise Rewards paused but polygon 5027 still Yes via MD rows; 7 source URLs w/o replacement; A1 Texas customers; A6 refresh.
- NEXT (Rank 0 not done): audit ERCOT, ISO-NE, PJM, SPP (~1.2M); then re-audit failed regions' bars on a fresh sample; then Rank 1.

## 2026-10-12 (c) — end of session
- Done: A1 PASS (EIA-861 2024 delivery customers for 5 ERCOT TDUs, data/crosswalk/customer_overrides.md); A6 policy 403/429=live (96.9%); link repair (audit/linkrepair_2026-10-12.json); merge_region.py re-applies scan_AUDIT.csv last; all 11 regions audited (audit/SUMMARY.md); PJM/ERCOT/ISO-NE/SPP audits + A1 + links verified (audit/verify_audits_*_2026-10-12.md, 54/54 agree); map drawer now shows EIA customers when HIFLD has -999999 (custOf in docs/index.html, headless-tested).
- Open: ~150 defects in audit/DEFECTS.md; SWEPCO LA tariff-book row (programs.csv:85, presence 17698 cd) needs re-research; Duke DEC rows cite a DEP page; PJM big-IOU No cells wrong (PSE&G ci_habit, PECO res_habit+res_dispatch, AEP Ohio ci_habit, Dominion ci_habit -> Yes).
- Decision pending (Nathan): unsourced "No" (245 cells / 154 utilities) -> Unknown (0 tokens) vs re-research big ones (~0.4M).
- NEXT: step 3 fix+verify defects (~0.4-0.45M), narrow re-audit (~0.5M), live-site check (~0.15M). Nathan: spot checks (RUBRIC §3), `audit.py --links`.

## 2026-10-15 — defect fix round 2
- Rule: build_presence.py INFER_NO=False — inferred "No" no longer shown (wrong at PSE&G/PECO/AEP Ohio/Dominion); a No now needs a scan row. 102 No->Unknown.
- Fixes: audit/fixlog_defects_2026-10-15.json (213 field edits, 26 skipped), verified audit/verify_defectfix_2026-10-15.md (210/213 PASS; the 3 FAILs were one broken chunk_07 row, repaired).
- Repaired all pre-existing malformed raw chunk rows (chunks 01,03,06,07,08; 25 rows) by copying the authoritative programs.csv row; all tags merge clean.
- Open: PSE&G AC cycling row (2010 source) keeps res/ci_dispatch Yes; flat rates tagged TOU-Rate (PSO, Edmond, OPPD) -> false habit Yes; source repoints w/o URL (PECO, SWEPCO AR NM, Duke, TVA, Clay); Banning/Riverside ci_dispatch.
- NEXT: narrow re-audit (failed bars, fresh seed) ~0.5M; live-site check ~0.15M; Nathan: spot checks, audit.py --links.

## 2026-10-15 (b) — presence rescan (option A)
- Round-2 re-audit (fresh seed 20261015, audit/results_r2, AUDIT_R2_*.md): pooled Yes 44/49 = 89.8%, No 65/74 = 87.8% -> bars failed; errors clustered in unsourced No and Yes citing G&T/TVA/third-party pages.
- Rescanned 299 flagged cells (audit/rescan/: targets, batch_*.csv, applied_2026-10-15.json) into scan_AUDIT.csv. Net vs before: Yes->Unknown 121 (incl. 100 TVA PowerFlex ci_dispatch: page lists every LPC, names none), No->Unknown 81, No->Yes 13, Yes->No 8. Policies: superseded tariff sheet only -> Unknown; Yes w/o URL -> Unknown.
- Program rows: NES Time-of-Use Rate segment -> C&I only; Clark PUD EV managed charging -> DR-DLC.
- Verified: audit/verify_rescan_2026-10-15.md (32/33 decidable agree; PowerFlex policy rejected -> applied Unknown). Connexus ci_habit/ci_dispatch probably Yes (programs-derived Yes stands for ci_habit).
- NEXT: round-3 re-audit on fresh seed to measure (~0.5M); live-site check; Nathan spot checks + audit.py --links.

## 2026-10-16 — round-3 re-audit
- Fresh seed 20261016 (audit/samples_r3, results_r3, AUDIT_R3_*.md), 120 cells in PJM/ERCOT/SPP/MISO/West/SE (CAISO/NYISO/AKHI pools exhausted). Pooled: see SUMMARY in chat; No bar passes, Yes bar fails (~87%).
- Applied the 10 refutations + 7 more Indiana REMC res_dispatch cells citing the same WVPA schools-only page -> Unknown (audit/fixlog_r3_2026-10-16.json). Penelec ci_dispatch stays Yes (programs-derived FirstEnergy C&I DR row; new 2026-31 PA plan unchecked).
- Remaining Yes errors look random (flat rates, ended pilots), not clustered. Decision for Nathan: accept Yes ~90% or full Yes re-verify (~1,100 cells, ~2.5-3M).
- 2026-10-16 decision (Nathan): presence accuracy "good enough for now". Yes bar set to 90% in audit/RUBRIC.md (round 3: Yes 87.5% on 40 cells, No 92.6%). Full Yes re-verify (~2.5-3M) deferred.
- NEXT: live-site check (~0.15M) closes Rank 0; Nathan: RUBRIC §3 spot checks + `python3 scripts/audit.py --links`. Then Rank 1 (plans/RANK1.md; 5 decisions first).

## 2026-10-16 (b) — Rank 1 started: bill structure Phase A + Phase B pilot
- Defaults taken for the 5 RANK1 decisions (no paid data; res + small C&I default/TOU/EV/demand; LMP blank outside RTOs; hosting capacity links only; aggregators with a program/market route only).
- URDB bulk CSV (Nathan download) at data/usurdb.csv, gitignored (195 MB). eia.gov / openei.org are blocked by the egress proxy in both sandboxes.
- Phase A: scripts/urdb_coverage.py -> data/processed/urdb_coverage.csv. Of 993 territories: current (res schedule started <24 mo) 134 = 63% of customers; stale 736 = 28%; no active res schedule 123 = 8%. Fixing the top 100 / 200 / 400 non-current by customers -> 87% / 91% / 95% customer coverage.
- scripts/urdb_extract.py -> data/processed/tariffs.csv (2,363 schedules, 134 territories) + tariff_periods.csv (12,731 rows); drops superseded and >24-mo-older versions. Not yet filtered to small C&I; not yet verified.
- Schema: plans/TARIFF_SCHEMA.md (added demand_seasonal, note).
- Phase B pilot (data/raw/tariffs/pilot_*): SCE, SMUD, Ameren MO, Pedernales done (17 schedules); Duke Energy Progress failed (all PDFs blocked). ~26k tokens per utility. Verified audit/verify_tariff_pilot_2026-10-16.md: 98/101 fields; Ameren is_default fixed, seasonal demand field added.
- Phase B estimate: top 100 ~3M, top 200 ~6M tokens (incl. verification). Decision for Nathan.

## 2026-10-16 (c) — Phase B batches 1-3
- scripts/tariff_scope.py tags URDB rows scope core/deferred (res + small C&I core: 1,478; deferred large/medium C&I 885).
- Targets: data/raw/tariffs/phaseB_targets.csv (top 100 non-current by customers). Batches b1-b3 (24 utilities): ~14 captured (several partial), ~10 failed (Duke DEP, Duke Ohio, AEP TX Central, TNMP, NorthWestern MT, Evergy KS South, NSP-MN, ...) because tariff PDFs are blocked or WebFetch truncates them. ~16k tokens per utility attempted.
- Verified audit/verify_tariffs_b1-3_2026-10-16.md: 55/56 fields; fixed Potomac Edison R-TOU March peak hours and Dominion SC Rate 8/9 period ids. All schedules pass 12x24 coverage.
- scripts/merge_tariffs.py -> data/processed/tariffs_merged.csv / tariff_periods_merged.csv (agent rows replace URDB per eia_id): 155 territories, 78% of customers with a current tariff (from 63%).
- Blocker: both sandboxes' egress proxy blocks most utility/PUC domains for curl; only WebFetch works and it truncates long PDFs. Opening egress (Admin settings -> Capabilities) would let scripts pull PDFs + pdftotext: cheaper and higher yield. Batches 4-13 (76 utilities) wait on that decision.

## 2026-10-16 (d) — network opened; EIA-861 loaded; Phase B b4/b5/retry
- Nathan enabled network egress: eia.gov, openei.org, PUC and ISO sites now reachable from both shells (duke-energy.com, iid.com, Evergy still block cloud IPs; the Mac shell got 302 from Duke).
- scripts/eia861_load.py -> data/processed/eia861_rates.csv (2024 avg cents/kWh bundled + delivery-only, res + com, and dynamic-pricing flags/enrollment) for 928/993 territories. Inputs in data/raw/eia861/.
- Cross-check vs presence: res_habit No but EIA res dynamic pricing = 10 (Hawaii explained by closed-to-new; Walton EMC, Delta-Montrose, Flint, Central GA, Wayne-White, Orcas, Provo to re-check); Unknown with EIA dynamic pricing: res 52, C&I 200 -> candidate fill (not applied; EIA 2024 enrollment does not prove open now).
- URDB crosswalk data/crosswalk/urdb_eia_map.csv: Duke Energy Progress (3046) rows are filed under eiaid 5416 as "Progress Energy Carolinas" -> now mapped (DEP current). Both urdb scripts read it.
- Phase B with curl+pdftotext: b4 8/8, b5 8/8 (IID partial), retry bR 4/6 (Evergy KS South blocked, NSP-MN only 2024 book). ~25k tokens/utility, much higher yield.
- Verified audit/verify_tariffs_b4-5-R_2026-10-16.md: 62/63 fields; fixed MGE fuel-credit note, TNMP/Duke OH min_bill, IID tier, CORE WPCA note; renumbered period ids in all agent period files so same id = same price (0 conflicts).
- Merged (scripts/merge_tariffs.py): 176 territories, 83% of customers with a current tariff.
- NEXT: batches 6-13 (64 utilities, ~1.6M + verify ~0.2M) -> ~88% customers. Riders/fuel adjustments are mostly in notes, not coded: a bill engine needs a rider pass later.

## 2026-10-16 (e) — Phase B complete for the top 100
- Batches b6-b13 (64 utilities) via curl+pdftotext. Verified: audit/verify_tariffs_b6-8_2026-10-16.md (9/9 schedules PASS), audit/verify_tariffs_b9-13_2026-10-16.md (10/10 PASS); structure checks pass on all batches; Modesto EV-D effective date fixed to 2025-01-01.
- Merged: 230 territories, 86.6% of customers with a current tariff (95 agent-researched + URDB current). Not captured (9): Evergy KS South, NSP-MN (only 2024 book), SLEMCO, Lubbock, Glendale, Farmers EC TX, Sam Houston EC, Baldwin EMC (DEP is covered via URDB crosswalk).
- Known gaps: fuel/PCA/riders mostly in notes, not in energy prices; several TOU options not published as text; Blue Ridge Energy (NC) new rates 2026-11-03 -> re-pull; Unitil supply resets each Feb 1; SMUD 2027 prices published.
- NEXT (Rank 1): rider pass for top utilities (so bills are exact), or move to LMP history (network now open; ISO sites reachable). Drawer card "Bill structure" on the map once data shape is settled.

## 2026-10-19 — riders, LMP history, map drawer cards
- Riders: data/raw/tariffs/riders_1.csv, riders_2.csv (top 50 agent-researched utilities, ~470 rows; `additive` column marks rows not to sum: included/tier-split/peak-only/percentage). Verified audit/verify_riders_2026-10-19.md (12/13 utilities exact). Fixed: Duke KY schedule names, applies_months format, Potomac Edison SOS admin (already in rate), TECO/Lakeland tier-split fuel, O&R SC19 MSC. Stale bases corrected: Oncor res delivery $4.06 + 3.6043c (2026-06-01), CEI RS $6.50 + 4.8397c and GS $10 (2026-03-01), GMP Rate 1 $0.660/day + 22.639c (2026-10-01); GMP Rates 6/8/11 flagged ~1.9% high. Not found: Duke Ohio, WREC, SECO, Clay, Cobb, Walton, Magic Valley, some single riders.
- LMP: scripts/lmp_pull.py, lmp_zone_map.py -> data/processed/lmp_summary.csv (2025 DA hourly, 49 zones/hubs in NYISO, ISO-NE, ERCOT, CAISO, MISO hubs, SPP hubs; PJM needs a Data Miner API key) + lmp_zone_map.csv (383/514 RTO territories mapped). plans/LMP_NOTES.md. Verified audit/verify_lmp_2026-10-19.md (recompute + ISO spot-check PASS; Narragansett -> .Z.RHODEISLAND fixed).
- Map: scripts/build_tariff_payload.py -> docs/data/tariffs.json; drawer sections "Bill structure" (EIA-861 averages, up to 8 schedules, riders) and "Wholesale price shape" (2025 hourly sparkline). Verified headless audit/verify_drawer_tariffs_2026-10-19.md (all checks pass after fixes).
- Open: PJM LMP (free Data Miner API key needed, Nathan to register), MISO/SPP zonal prices, adjacent peak-window merge, peak from tier 0 only.
- Rebuild order after tariff edits: merge_tariffs.py -> build_tariff_payload.py.

## 2026-12-26 — info pane rebuilt around economics (step 1 of 5)
- Direction (Nathan): consolidated US comparison platform, economics first. Filings and ratebooks are LINKED, never reproduced in the pane.
- Pane order: header, res/C&I toggle, Economic snapshot, Ratebook & DG billing, Pricing & public data, Technology programs, More. All in docs/index.html.
- New data: data/processed/dg_structure.csv (export structure hand-read from our own Export-Comp text, NOT re-checked against tariffs), data/processed/hosting_capacity.csv (DOE atlas, table updated Jul 2025), EIA-861 2025 final (sales, dynamic pricing, demand response). scripts/build_pane_payload.py -> docs/data/pane.json.
- Fixed: "IOU only" state rules no longer shown as applying to co-ops/munis; rules use the researched state, not HIFLD HQ state (Ameren Illinois was getting MO, JCP&L OH); EIA variable peak pricing no longer labeled "VPP".
- Known limits: multi-state utilities show one state's rule; peak/off-peak gap is base rate and residential only; state labels in ST (build_pane_payload.py) are hand-read from interconnection_state.csv.
- Rebuild order: build_map_payload.py -> merge_tariffs.py -> build_tariff_payload.py -> build_pane_payload.py.
- NEXT: (2) numeric export credit in cents/kWh, (3) comparison table + side-by-side, (4) 15 missing state rules AK AZ CO HI ID KS MT NE NM NV OK OR UT WA WY, (5) rebates for top 50 utilities.

## 2026-12-26 (b) — export credits in cents/kWh + comparison view (steps 2-3)
- data/processed/export_value.csv: 71 published export rates (LPSC 2026 table, Entergy AR, SWEPCO AR, Indiana EDG 2026, ComEd/Ameren price to compare, DTE Rider 18, CA averages from an installer site, rest from our own rows). DTE is now a filed per-kWh power-supply rate, NOT monthly LMP as interconnection_utility.csv says.
- 1:1 net metering utilities: export value = volumetric retail price = (EIA-861 2025 residential revenue - 12 x fixed charge x customers) / kWh. Median fixed charge used where ours is missing (confidence Low). FirstEnergy PA companies share one EIA ID (66101).
- Compare view (button in panel): sortable table, filters, side by side up to 4, CSV. Solar value = s x retail + (1-s) x export, s adjustable (default 40%). Battery value = max(retail - export, widest standard TOU gap), before losses.
- New map layers: DG billing, Solar value.
- TOU gap: computed per month; same-name/same-date URDB pairs are delivery-only vs bundled, the bundled (wider) one is used.

## 2026-12-26 (c) — 15 missing state rules added (step 4)
- interconnection_state.csv now covers all 50 states + DC (AK AZ CO HI ID KS MT NE NM NV OK OR UT WA WY added). Net metering terms only; interconnection process fields left blank for these 15. AZ, HI, ID, NV, UT, WY rest partly on secondary sources (confidence Medium).
- WA: WSU dashboard shows only Franklin PUD, Kittitas PUD, Orcas P&L and PacifiCorp have left the statutory rule. dg_structure.csv accepts EIA IDs as keys for cases like this.
- After editing interconnection_state.csv: build_map_payload.py -> build_pane_payload.py.

## 2026-12-26 (d) — rebate layer, first pass (step 5)
- data/processed/rebates.csv: 72 rows, 50 utilities (mostly heat pump / HPWH). 39 rows cite the utility, a regulator or the program itself; 33 are third-party ("Secondary"). valid_through drives open/closed in the pane; many rows lapse 2026-12-31 and need a January refresh.
- Source to pursue: ENERGY STAR DIME (energystar.gov/dime), a public national rebate database. robots.txt blocks ClaudeBot from the whole site, so Claude did not collect it. Ask EPA for an export or permission. No rebate dataset on data.energystar.gov.
- NEXT: January rebate refresh; EV charger and thermostat rebates; Consumers Energy outflow credit, CPS/SPS/Avista/PSNH export values; replace Secondary export values (CA averages come from an installer site).

## 2026-12-28 — uncovered regions: TVA, AECI, Texas, HI, AK, SPP, New England

- **Rebates 72 -> 531 rows (50 -> 243 territories).** Most new rows are regional programs repeated per member: TVA EnergyRight (104 territories) and AECI Take Control & Save (33). Each local utility's participation is NOT confirmed. Secondary-tier rows need a utility-page check.
- **TVA:** all distributors now carry a solar structure and export value. DPP standard price 2.854c (Dec 2026) changes monthly: refresh. Huntsville ~6.5c, Nashville keeps its own row.
- **Texas co-ops/munis:** 51 territories from Public Citizen's Feb 2024 survey, confidence Low. Known stale: Bryan (now net billing, set from its website). CPS: sources disagree; stored as monthly netting with surplus at avoided cost.
- **Rule scope fixes:** Missouri (RSMo 386.890) and Kentucky (KRS 278.465-.468) bind co-ops; both were marked IOU only.
- **Matching bug fixed (`stateRule`):** words such as COOP, CITY or a state name in `applies_to` could make an IOU-only rule bind a co-op. A name match now only selects between multiple rows. 39 co-ops/munis in IL, IN, OH, NJ, SC, AL, FL, ID now show no confirmed structure instead of a wrong-basis one. Florida's statute (366.91) may cover co-ops: check.
- **Coverage by customers:** solar structure 90.7% -> 94.6%, export value 77.8% -> 82.9%.
- **Next:** rebates for NJ, PA (FirstEnergy, Duquesne), KY, IN, Appalachian/Mon Power, SDG&E/PG&E/SCE utility programs, TEP, EPE, SPS, PNM, TNMP; solar terms for NC/SC/IN/PA co-ops and CA/FL/UT/MA munis. Many rebate rows expire 2026-12-31.
- ENERGY STAR's rebate finder disallows this crawler in robots.txt. Not used.

## 2026-12-28 (b) — rebates second pass, comparison button in the pane

- **Pane button:** "Add to comparison" / "Open comparison (n)" sits at the top of each utility pane; the map button shows how many are selected. Max 4.
- **Rebates 531 -> 710 rows (243 -> 386 territories).** Almost all new rows are Secondary: read from homeenergybasics.com state guides (checked there mid to late December 2026 for most states, summer or fall 2026 for IN, NC, AL, RI). Confirm on the utility's page before quoting.
- "None offered" rows record a December 2026 check that found nothing. They display as closed.
- **Florida munis/co-ops:** s. 366.91(6) requires a net metering program, credit set locally. **SC co-ops:** SC Code 58-40-10 requires a policy. Both stored as "Set by utility", no export value.
- Roseville CA export 6.91c. Greenville NC RR-3 marked Medium: April sheet, a July 2026 rate book exists.
- **Next:** NC co-op solar riders, KY and AR co-op export values, export values for ERCOT competitive areas (retailer plans), IN and MS co-op terms, January rebate refresh.

## 2026-12-28 (c) — Texas retail choice, Kentucky tariffs, largest export gaps

- **Texas retail-choice areas (Oncor, CenterPoint, AEP Texas x2, TNMP) now have economics.** Retail = EIA-861 2025 average of all Texas power marketers (17.3c all-in, 15.8c per kWh after a 16.8 dollar fixed charge). Export = middle of fixed retailer buyback plans (Oncor 5.65, CenterPoint 4.75, others 5.0 as a midpoint), range stored. Plan terms change monthly: refresh from the Electricity Facts Labels. `pane.json` key `rm` holds the market average.
- **Kentucky read from the PSC tariff library:** all 19 non-TVA co-ops still give 1:1 kWh credits (were labeled net billing, wrong). Export rates updated: LG&E 7.089, KU 7.534, Duke KY 7.481, Kentucky Power 9.746 confirmed.
- **Corrected stale values:** Austin 9.91 -> 12.89 (Oct 2026), Cobb EMC 4.554 -> 5.121 (Feb 2026). CPS conflict resolved: retail within the month, surplus 1.65/2.02c.
- **Conflicts resolved:** MidAmerican Iowa credits at retail; OUC 4.567c; Avista WA net metering; WPS net metering to 20 kW. Eversource NH 20.0c and Consumers 9.9c computed (Consumers yearly average assumes 45% of solar output June-Sept and 30% of that on peak).
- **Arkansas co-ops:** 2.85c from a Dec 2024 sample bill, Low. The real number is AECC's yearly filing in APSC docket 81-071-F.
- **Export value coverage 82.9% -> 91.9% of customers (562 territories).**
- **Next:** SECO, Clay, NOVEC, Connexus, 3CE, Unitil and Liberty NH export values; NC, IN, MS co-op terms; January rebate refresh.

## 2026-12-28 (d) — rate documents, commission filings, average bills, audit

- **Rate document per territory** (`data/processed/rate_document.csv`): 735 of 993, 96% of customers. 636 opened, 90 on sites that block automated checks, 9 found by search only. Where none is found the pane says so. ~258 small co-ops and munis remain.
- **Who sets the rates:** commission 230, filed with a commission 93, local board 565, TVA 104, city 1. Only commission-set and commission-filed utilities show a commission link. 31 go to the utility's own filing; the rest go to the state's tariff page (`commission_links.csv`).
- **Average home bill** (pane, comparison, CSV): 937 territories, 99% of customers, from EIA-861 2025. Fixed charge split for 396 (89% of customers), supply/delivery for 45, itemized energy and riders for 82. Fixed charge sources, in order: current tariff file, `res_charge_read.csv`, dated schedule from 2018 or later (`res_schedule.csv`, built by `scripts/urdb_bill.py` from the local `data/usurdb.csv`).
- **Audit, export credits changed:** Georgia Power 6.7 -> 7.219, TEP 5.13 -> 4.62, Alabama Power 3.0 -> 5.2 (Low: 2023 sheet; $5.41/kW-month Rider RGB charge not modeled), Mississippi Power 6.0 -> 5.73, PacifiCorp UT 4.44 -> 4.36, CoServ 8.5 -> 8.53. Lubbock moved from net metering to retail choice. Confirmed: APS, Idaho Power, Hawaiian Electric x3, Pedernales, Santee Cooper, Wheeling, Mon Power.
- **Audit, not verified:** Entergy MS, Entergy TX, UNS, Walton, GreyStone, Holyoke, Anaheim, Lansing, Holland, Great Lakes Energy, NHEC, KIUC, Berkeley, Gainesville, Longmont, Eugene, Ames, Sulphur Springs, Green Mountain, VEC, Burlington.
- **Audit, schedule prices:** 22 of ~220 stored schedules disagree with 2025 bills (`pane.json` key `sus`, warning in the pane). Too low = delivery only (Ohio x5, TECO, APCo, Penn Power, O&R, UI). Too high = double-counted charges (Mass Electric, Central Hudson, KU, Ohio Edison, Ameren IL, Idaho Power). Retail price, solar value and rankings use EIA revenue, so they are unaffected; the peak gap can be affected.
- **Next:** repair those 22 schedules, find the missing rate documents, January rebate refresh.

## 2026-12-28 (e) — schedule repairs, wrong-state utilities, more rate documents

- **The 22 mismatched schedules are resolved.** `data/processed/schedule_fixes.csv` holds each correction (op, value, source, confidence); `merge_tariffs.py` applies them on every rebuild. 10 no longer mismatch: KU (read from the Sept 2026 PSC tariff), Massachusetts Electric, Central Hudson, Ohio Edison, Ohio Power, Ameren IL and Idaho Power corrected; United Illuminating (delivery-only copy was shown first), Berkeley and Mason 3 (missing daily charge). LG&E also updated from its tariff.
- 12 are real prices that cover only part of the bill. The pane now says which part.
- **Peak gaps changed:** KU 19.2 -> 16.2c, LG&E 9.6 -> 10.0, Ohio Power 19.2 -> 22.1 (June 2026 capacity charge, secondary source), Central Hudson 18.5 -> 16.5 (Medium: inferred by removing a double-counted delivery charge).
- **Daily customer charges:** the URDB extract dropped every $/day charge. `urdb_daily_fixed.csv` restores 315.
- **Wrong state (HQ state in the boundary file):** Cheyenne Light SD -> WY, Kingsport OH -> TN, Nantucket NY -> MA. EIA 57483 is Liberty CalPeco (California) but was joined to Liberty New Hampshire; its NH programs and rebates are removed. All 993 states were checked against EIA-861 sales.
- **States served** row added for utilities with customers in more than one state. Rules shown are still for one state only.
- **Rate documents:** 741 of 993. 252 remain, mostly small co-ops and munis. Web search finds few of them: each needs its own site opened.
- **Next:** state-specific rules for multi-state utilities (SWEPCO, PacifiCorp, Pepco, Appalachian, Otter Tail), Kingsport and CalPeco solar terms, January rebate refresh.

## 2026-12-28 (f) — state-by-state data for multi-state utilities

- **State switch in the pane** for the 64 territories that serve more than one state. It changes solar billing, export credit, retail price, average bill, fixed charge, rate schedules, peak gap, rate document, size cap and commission link. Map colors, rankings and the comparison follow the selected state and start on the state with the most customers.
- Retail price and average bill per state come from EIA-861 2025, which reports each state separately. State-specific terms are in `data/processed/state_terms.csv`. `scripts/tariff_state.py` tags each rate schedule with its state. `pane.json` key `mx` holds one block per utility and state; `setState()` in the page swaps it in.
- **Defaults that changed:** SWEPCO AR -> LA, Pepco DC -> MD, Mountain Electric TN -> NC, Rock Energy WI -> IL.
- **New export credits:** SWEPCO Louisiana 3.656 and Panola-Harrison Louisiana 3.635 (LPSC 2026 list), Potomac Edison WV 9.343 (read from the filed tariff), Appalachian WV 12.41, Rocky Mountain Power Idaho 4.2 average (Idaho PUC), Xcel South Dakota 3.16 (filed June 2025; approval not read). Avista Idaho confirmed 1:1 kWh credits, unused credits expire March 31.
- **Not state-specific yet:** device programs, rebates and demand response totals.
- **No export credit:** SWEPCO TX, I&M MI, MidAmerican IL, OG&E AR, Empire AR, Montana-Dakota SD, Otter Tail SD, Black Hills SD, PacifiCorp CA, NSP Wisconsin MI.
- 43 of 64 have a rate document in every state.
- **Next:** those export credits, state tags on programs and rebates, January rebate refresh.

## 2026-12-28 (g) — programs, rebates and demand response by state

- **Programs** now carry the state they were researched for (`st`, from the `state` column of `programs.csv`, previously dropped in the build). In a multi-state utility the pane lists the picked state's programs and counts the rest ("Also on file: 7 for UT"). Comparison counts follow.
- **Rebates** have a `states` column for multi-state utilities. `*` = every state (TVA programs). Blank = the source does not say; the pane tells the reader. Only MidAmerican's water heater rebate is blank.
- **Demand response** customers, MW and pay, and time-varying rate flags, are per state from EIA-861 2025.
- Duke's Power Manager and EnergyWise Home (AC and thermostat) and Smart Saver are marked for SC as well as NC. SC amounts rose in August 2025 and are not captured.
- **Join audit:** all 251 name joins between programs and territories checked against EIA-861 states. No mismatches left.
- **Gaps this exposes:** nothing on file for PacifiCorp WA and CA, KU Virginia, Idaho Power OR, Avista ID (solar only), Evergy Metro programs, OG&E AR.
- **Next:** export credits for the ten pairs listed in (f), January rebate refresh.

## 2026-12-28 (h) — Evergy programs, more state export credits

- **Evergy Metro (MO and KS) and Evergy Missouri West** now have the thermostat program and Business Demand Response (six rows, also saved as `chunk_W_evergy_mo.csv`). The Missouri West BDR figure (about $60/kW-year) is from PSC staff testimony and is applied to Missouri Metro too. evergy.com shows a CAPTCHA to automated visits, so its program pages were not read.
- **Export credits read from filed tariffs:** I&M Michigan 10.57 (power supply 11.831 less the July-December 2026 fuel factor; 12.02 in the first half), MidAmerican Illinois 4.05 (average of 5.695 summer and 2.705 winter supply charges, Medium), Montana-Dakota SD 3.416, Otter Tail SD 4.571, Black Hills SD 2.48 (February 2026 filing, final approval not read).
- **SWEPCO Texas:** tariff read. Exports are credited at each month's avoided cost, two months in arrears, with a $9.42 monthly solar fee. The rate itself is not posted, so no value is shown.
- **Still no export credit:** OG&E AR and Empire AR (avoided cost, only unsourced ~4-5 cent claims found), PacifiCorp CA, NSP Wisconsin's Michigan area.
- **Next:** January rebate refresh.

## (i) Deep audit, 2026-12-28
Checked: every EIA price, bill and customer count recomputed from the 2025 final release; 741 rate documents opened and read; all 993 territories compared with EIA county lists; 58 city clicks; time-of-use gaps and export credits searched for in their source documents.

Fixed
- Prices: NSTAR (54913) used a price below its own delivery charge; now 36.16 cents (`price_override.csv`).
- Documents: 15 links replaced, 18 cleared (wrong utility, wrong schedule or dead). Captcha pages no longer count as opened. Column `newest_date` flags old PDFs.
- Territories: 21 shapes replaced (`boundary_fixes.geojson`, `apply_boundary_fixes.py`, run after `snapshot_boundaries.py`). Overlaps pick the denser utility with data.
- Missing utilities: 9 added, all over 10,000 customers (Rockland Electric NJ is the largest).
- Peak gaps: Dominion showed its North Carolina schedule (20.7, now 17.7); Eversource CT 15.0 to 9.2 and United Illuminating 24.8 to 12.0 after 2026 changes; SPS and Cleco removed (heating-only and closed schedules).
- Rule: utility-wide peak gap comes from the largest state; heating or heat-pump-only schedules are used only when nothing else exists in that state.

Not confirmed
- Peak gaps: about half could not be matched automatically to the live tariff (blocked, summary page, or superseded PDF). ConEd, PSE&G, Georgia Power, Xcel MN, Evergy Metro, Rappahannock and Dominion were checked by hand.
- Export credits: 25 of 237 have no URL; about 25 co-op values are from a February 2024 survey.
- 101 rate documents sit behind bot checks; about 270 utilities have none.
- 88 utilities have more than 100 net-metered homes but no solar rule on file.

## (j) Sourcing pass and 2027 rebates, 2026-12-28

- Peak gaps (`tou_check.csv`, 113 utilities plus 7 second-state rows): all utilities confirmed. 4 rest only on an independent rate database (DEP NC, Duke Indiana, Evergy Kansas Central, Randolph). Appalachian VA is built from its January 2025 tariff (base plus riders). The pane shows which. Duke Energy Carolinas SC matches only the November 2025 sheet.
- CORE Electric (CO) uses its January 1, 2027 prices; San Miguel (CO) its December 15, 2026 prices.
- Export credits: every row has a link. 12 values changed. 23 Texas values still come from the February 2024 survey.
- `data/raw/pulled/README.md`: 126 blocked documents to save by hand, as `<eia_id>.pdf`.
- Rebates: 2027 terms found for Consumers Energy, Focus on Energy solar (5 Wisconsin utilities, new), Georgia Power (through 2028), Mountain View, SRP (to April 30), Mass Save. The other rebates ending in December 2026 say "2027 not posted yet"; from January 1 the page shows "2026 terms ended; ask about 2027" and stops counting them. Recheck late January: MD (commission decision), VA Dominion and Appalachian, NHSaves, Xcel MN, PSE, Iowa, Efficiency Vermont.
- Solar rules (`dg_structure.csv`, new `source_url` column shown in the pane): 32 more utilities filled, 13 with a published credit. A third pass added or replaced 24 more (Florida, South Carolina, Illinois and others) from utility pages; a fourth pass added 21 more. 53 utilities with over 100 solar homes (about 15,500 homes) still have no specific rule, including those shown as "Set by utility". Navarro, Bandera and Floresville (TX) confirm an avoided-cost credit but publish no number, so their 2024 survey values stay. All now rest on the utility's own page. ED3 (AZ) publishes no credit rate online; Valley Electric (NV) credits 75% of retail per its 2024 page. GVEC (TX) moved from the 2024 survey to retail-equivalent credit after its December 2025 change.
- Florida export credits: where a utility posts no number, the map uses dollars paid divided by kWh exported in the Florida PSC 2025 net metering report. Skip rows for utilities that net at retail (payments are year-end only) and Talquin (24.7 cents, implausible). The report is refreshed each spring.
