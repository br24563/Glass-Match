# Changelog

All notable changes to GlassMatch. This project follows
[Semantic Versioning](https://semver.org/spec/v2.0.0.html); data-only releases bump
the patch version, schema/format changes bump the minor version.

## [Unreleased]

## [0.11.0] - 2026-12-25 (data version 2026.12.25)

### Fixed - edited data in a running app
- **Edited data files now show without restarting the app.** It kept the first data it had read: the fingerprint meant to refresh it was passed in an argument Streamlit leaves out of its cache key. The fingerprint is also taken once per page run, so files that change while a page is being built don't leave old results under the new data.

### T_g and supply for SUMITA
- T_g of 124 SUMITA glasses from its November 2026 workbook (none before). It is read from the thermal expansion curve, as the other makers' is; 83 moulded or unlisted entries stay without one.
- SUMITA's production frequency (A, B, C; 43 glasses) counts for *easier supply*, within SUMITA only, and "C" is a supply caution.
- 545 of 2,983 lists of alternatives change order, 18 of them at the top; no material enters or leaves a list.
- What OHARA and SCHOTT publish but the program does not store, and why, is in docs/VALIDATION.md section 19.
- `merge_agf.py --only` can merge a single workbook without touching other rows.

### Optical polymers
- Measured PMMA (two), polystyrene, polycarbonate and Zeonex E48R pages from refractiveindex.info, with dispersion (`scripts/merge_polymers.py`). The mirror's E48R is linked to the measured one.
- No maker's polymer data is added: each maker's terms forbid reuse, are unclear or could not be read; see docs/VALIDATION.md section 18.

### Fixed (code review)
- The absorption of a thin film no longer stands for the bulk crystal's: one ZnSe film made bulk ZnSe's visible transmission "missing" (now 76.3 %) and lowered the NIR one (87.9 to 96.4 %); one silicon film did the same in the SWIR (now 54.7 %). No list of alternatives changes.
- A goal of less than one class (`acid-resistant=0.1`) works for a glass that is already in the best class, by the second digit.
- "Inside the limits do not meet the goals" counts materials, not entries.
- `.seq` files with several commands on one line, and CODE V's mirror `REFL`, no longer give a list names that are not materials; odd JSON makers and a file that is no list are handled or refused with a reason.
- `glassmatch audit` no longer stops at a CSV that is not UTF-8. A lens file cut short, and a `--csv` file `alternatives` cannot write (open in Excel), are said in words.

### Chalcogenide glasses from the makers' own data
- 19 current glasses from their makers' data sheets: Vitron IG2-IG6 and IG9, NHG IRG201-IRG209, Amorphous Materials AMTIR-1 and AMTIR-8, LightPath BD-2 and BD6 (`scripts/merge_chalcogenides.py`). The mirror entries of the same names are unchanged.
- SCHOTT IRG 22-27: dn/dT at 22 °C, T_g, hardness, moduli and CTE with its stated range. IRG 26 and IRG 27 had no index in the program and now have one. CDGM HWS8, 9 and 27 get a CTE.
- A dn/dT stated at one temperature is used inside −30/+70 °C and named as such; one without a basis is told but not used (`dn_dt_points.csv`).
- Glass Detail shows dn/dT at the infrared wavelengths where the maker states it, and where each value comes from.
- The lens thermal model says when a maker's CTE is stated over another range than −30/+70 °C.
- One table entry a maker's own formula contradicts no longer fails the whole fit; the entry is named (SCHOTT IRG 27 at 10 µm).
- `merge_dndt.py` keeps the rows of sources it did not read.

### Crystal properties and dn/dT
- Absorption coefficients measured at one laser line are recorded as points with their sample (CVD ZnSe and CVD ZnS at 10.6 µm, both disputed) and shown in Glass Detail and `info`; they never stand for a band. No new LWIR transmission value: docs/VALIDATION.md section 11 lists what was searched.
- Density and CTE for more cubic crystals: of 230 current crystal entries, density now on 79 (was 45) and CTE on 56 (was 39), with 12 more stated by axis. Sources whose terms forbid reproduction are not used.
- Transcribed dn/dT for BaF2, SrF2, CaF2, Ge, Si, NaCl, KBr, KCl and LiF, each with wavelength, temperature and basis. `thermal.dn_dt` uses it at a stated wavelength or between two of one source.
- Values on which good sources disagree are shown as disputed and never used.
- Anisotropic crystals (sapphire, MgF2) show CTE parallel and perpendicular to c, and MgF2 dn/dT per ray, with the axis stated; an axis value is never used as an isotropic one. Quartz and fused silica are told apart page by page and get density (quartz), CTE and dn/dT (fused silica).
- Ge, ZnSe and Si thin-film pages no longer get bulk crystal values.
- A CTE of 30×10⁻⁶/K or more (halide crystals, polymers) is now read from `.agf` files and no longer flagged by the data quality report; the limit is 100.

### Added
- **Find alternatives to any material** (`glassmatch/alternatives.py`,
  `glassmatch alternatives GLASS`, app: *Find Alternatives* tab):
  - **Obsolete glasses can be the original.** The substitution finder drops
    obsolete glasses before it searches, so 1,199 of 1,202 had no
    suggestion; 1,189 now have at least one current material inside the
    limits. The maker's own successor is included (BK7 -> N-BK7).
  - **IR materials and crystals**, compared on n and V of a band's triad
    (SCHOTT IRG 24 -> CDGM HWS5 in the LWIR). The band is chosen from the
    material and stated, or set with `--band`. One row per crystal; pages of
    one ray, or measured away from room temperature, are not offered.
  - **Transmission, partial dispersion and dn/dT are compared** beside n, V,
    density, CTE and T_g, with supply flags and relative cost. Only n and V
    decide what is listed; the rest is flagged in `differs`, so lead-free
    N-SF6 is shown for SF6 with its density difference. Lower transmission
    counts against a material, higher does not. A property either material
    lacks is named, never scored.
  - A list shorter than five is topped up with the nearest materials outside
    the limits, marked so.
  - A crystal page without k takes its transmission from the material's other
    published measurements, naming them; none when they disagree by more than
    10 points.

- **Search by goal: "like N-SF6 but lighter"** (`glassmatch/goals.py`,
  `glassmatch alternatives N-SF6 --but lighter`, app: *Find Alternatives* ->
  *But it must be*). Lists only alternatives that improve on every goal:
  `lighter`, `cheaper`, `clearer` (transmission in the band), `uv` (edge at
  80 % internal transmittance), `low-cte`, `low-dndt`, `low-tg`; each has a
  least improvement that counts, or set your own (`lighter=0.15`).
  - Each result says what it gains and its **trade-offs**: every other of
    these properties that gets worse by at least that step (a higher T_g is
    not counted as worse).
  - **Best trade-offs** are marked and come first: nothing else listed gains
    as much and stays as close to the original. No weighting is involved.
  - A material with no value for a goal is listed last as `unknown`, never as
    met or failed. Only SCHOTT, OHARA and CDGM publish a relative cost, each
    against its own reference glass; the output says so.

- **Goals for durability and supply**: `acid-resistant`, `alkali-resistant`,
  `climate-resistant`, `stain-resistant` and `easier-supply`, wherever the other
  goals work (one search, a list, what to relax, CSV, command line, app).
  - Resistance classes are compared only within one test. Which maker's property
    comes from which test was established from the makers' own descriptions and
    is one table (`glassmatch/durability.py`, `docs/VALIDATION.md` section 15);
    anything else is `unknown`, with both tests named. HOYA's `.agf` "climate"
    class, for one, is its powder test in water.
  - Gains and trade-offs give the classes and the test: *acid resistance 53.3 to
    2.2 (ISO 8424)*. An attack that cannot be compared is named.
  - Supply compares what makers state and only where it means the same: still made
    or not; CDGM's or HIKARI's melt frequency; SCHOTT's or OHARA's on-request
    glasses. It is not availability.
  - Searches without these goals give the same results as before.

- **What to relax when Find Alternatives finds nothing** (`glassmatch/relax.py`,
  command line and app). When no material is inside the limits and known to
  meet the goals, up to four single changes are suggested, the smallest
  first, each with the value to set and the materials it adds: a wider index
  or V limit (both only when neither is enough), a smaller least improvement,
  one goal fewer, mirror-only or obsolete materials. Searching again with
  that value gives what was promised. The command line prints the option to
  type; the app has an *Apply* button, and a new *Obsolete too* box. If no
  single change helps, that is said. The CSV is unchanged.

- **Alternatives for a whole list of materials** (`glassmatch/material_list.py`,
  `glassmatch alternatives parts.csv --csv answer.csv`, app: *Find
  Alternatives* -> *A list*). Several names, a text or CSV list, or a `.zmx`,
  `.seq` or `.json` lens file. One row per material says its status, the best
  alternative, what differs, what makers state, and what to relax where there
  is none; then the first few alternatives to each. One CSV holds everything,
  with units, settings and data version. Unknown and shared names are
  reported with the choices and do not stop the rest. A damaged UTF-16 file is
  refused with a reason. Each answer is that of
  a single search; 50 materials take about half the time of 50 searches.

- **How well Find Alternatives recovers the makers' stated equivalents**
  (`scripts/evaluate_cross_references.py`, `glassmatch/crossref_eval.py`,
  `docs/VALIDATION.md` section 14). 1,130 pairs, searched both ways: of the
  2,056 searches whose partner can be found, 2,042 are inside the default
  limits and 1,601 have it first among its maker's glasses. The rest of the
  searches name an obsolete glass. Other limits and weights were compared on
  about 70 % of the pairs and checked on the rest, with connected glasses kept
  together; none was clearly better, so the defaults are unchanged. A V limit
  of 2 loses no held-back pair, but would double the glasses with nothing
  inside the limits.
- **OHARA's and CDGM's cross-reference tables** (`scripts/merge_cross_references.py`):
  `equivalents.csv` grows from 365 to 1,130 different pairs. HOYA's index is
  not used: its site's terms require permission.
  - `relation` keeps what each maker states: a similar glass, a row in a
    comparative table, or only a similar glass code; and whether the name is in
    brackets.
  - *Find Alternatives*, *Glass Detail*, the explorer and the command line show
    that statement with its source. **A match of glass codes is not shown as a
    stated equivalent**, and a pair two makers state names both.

### Changed
- Find Alternatives is about 15 % faster, with identical results.
- *Glass Detail* shows these alternatives in place of the computed
  cross-manufacturer candidates. `candidate_pairs` / `candidates_for` and the
  catalog-wide table of pairs are unchanged.

## [0.10.0] - 2026-12-23 (data version 2026.12.23)

### Fixed
- **A material was offered as an alternative to itself** when it is in the
  database from two sources: germanium's first suggestion was the mirror's own
  germanium. 117 originals were affected with mirrors included, 19 without; now
  none. Which entries are one material is one table with the evidence for each
  (`glassmatch/same_material.py`); no link rests on a close index.
- With mirrors included, a material is listed once, by its verified entry: 284
  lists showed one twice. Searches with one row per crystal do the same. Mirror
  figures never pass into a verified entry.
- Crystalline quartz and fused silica are two materials: quartz pages no longer
  borrow fused silica's transmission.
- "N more known only from mirrors" and "obsolete" count materials, not entries,
  and none that is listed anyway.

### Fixed - December 2026 bug audit
Each has a regression test in `tests/test_bug_audit.py`.
- **Substitution candidates had the wrong sign on their differences.**
  924 of the 1,638 candidate pairs showed n_d, V_d, density and CTE
  differences reversed (N-BK7 -> S-BSL7 read +0.00047 for -0.00047). Which
  glasses are candidates, and their confidence, were right and are unchanged.
- `EquivalencyCriteria(max_dnd=..., max_dvd=..., max_ddensity=..., max_dcte=...)`
  were reported but not used; they are now the limits applied.
- **`glassmatch search --where` ignored a filter on a column already shown**
  (`nd`, `vd`, `density`, `cte`, `dn_dt`) and listed glasses outside it. A
  range that is not `LO:HI` is now an error instead of being ignored or
  read as "at least"; no match prints a message instead of failing;
  `replace --use` without `-o` says what is missing.
- App: an empty result list (e.g. no Availability class chosen), an
  unreadable CSV upload, and a lens with no glass no longer crash the page.
  The dispersion plot covers the requirement band - for LWIR it ran from 8 um
  down to 2.5 um - and names the basis of tabulated curves.
- **UTF-16 .agf uploads** (OHARA's format) imported as 0 glasses.
- Glass family labels: LASF, LAFK, BASF and KZFS glasses were labelled "Dense
  flint" or "Fluor crown". **165 labels in `glasses.csv` corrected** (data
  version 2026.12.23); no optical or physical value changed.
- .agf import: three wavelength / transmittance pairs on one `IT` line were
  read as two triples; a third and fourth glass of one name shared an id. The
  shipped catalogs contain neither (re-parsed: identical).
- User CSV import: a blank name became a glass called "nan", a blank maker
  "NAN"; the `source` column was dropped. Skipped rows and values are listed.
- Melt lots: two lots whose names differ only in punctuation ("12-3", "123")
  shared one glass id, now refused; a lot measured away from the d line no
  longer crashes the report; JSON certificates keep the printed digits, so
  1.51680 is judged to 5 decimals; a lot given twice in JSON is an error.
- Lenses: a rewritten .zmx keeps its line endings, and an uploaded one its
  encoding; `STO S3` in a .seq is read; a plane window can have its glass
  replaced; ranking replacements in an afocal design is refused, not NaN.
- A page that publishes n and k as two tables is used with both when
  transmission includes reflection (it said "no measured k").
- Validation flags a missing maker, and no longer calls one wavelength at two
  thicknesses a duplicate.
- The local cache is written atomically, and directories unused for 14 days
  are removed (each data or code change left ~6 MB behind for good).

### Changed - speed
Same results, checked value by value against the previous code.
- An interaction in the app takes about half as long; a substitution lookup
  for one glass ~0.05 s (was ~1.5 s); `glassmatch search` computes bands only
  for glasses it can list.

### Removed
- `glassmatch/sources.py`: an unused second CSV importer, and four unused names.

### Added - melt data (Phase 2)
- **The glass of the lot you bought, from its melt certificate**
  (`glassmatch/melt.py`, `glassmatch melt CERT...`, app: *Lens Glass
  Replacement -> Melt data*). Certificates as CSV (`glass,lot,line,n`
  plus optional `accuracy`, `temperature_c`, `maker`; line `vd` for V_d)
  or JSON. Each lot is the catalog index with an index and dispersion
  offset, `n_cat + a + b (n_cat - n_cat,d)`: least-squares over the measured
  lines, or exact from n_d and V_d. **Refused** when the offset misses a
  measured line by more than 2x its accuracy (never finer than the printed
  digits), when the catalog has no index at a measured wavelength, or when
  a stated measurement temperature cannot be brought to the catalog's with
  the glass's dn/dT. **Given only between the shortest and longest
  wavelength measured** (F...C for an n_d / V_d certificate); a single line
  is an offset, not a glass.
- **A lens with your lots**: `glassmatch melt CERT --lens design.zmx -T 40`
  traces the design with its catalog glasses and with the lots, and lists
  the change in EFL, focus, axial colour, secondary spectrum, Petzval sum
  and thermal focus shift (the g line is left out when a lot does not
  reach it).
- **Lots exported** to Zemax .agf (`--agf`; LD is the measured span) and a
  CODE V private catalog (`--codev`; each lot listed only at its measured
  wavelengths). A lot is registered in memory as `MELT-<glass id>-<lot>`,
  with a Zemax formula 1 fit matching the offset model within 1e-6 over its
  span; CTE, dn/dT and the other glass-type properties are inherited from
  the catalog glass and labelled so. The shipped CSVs are never changed.
- `glassmatch audit DIR` skips a CSV without radius / thickness columns
  (a melt certificate, or its own `--csv` output) instead of reporting
  it as an unreadable lens.
- `docs/examples/melt_certificates_example.csv`: two ILLUSTRATIVE lots
  (generated from the catalog with a chosen offset, not real
  certificates) for the example doublet.

### Changed - check these when upgrading from 0.9.2
- **Searches show one row per crystal.** A crystal is in the database once
  per published measurement; the results now show the best-ranked one with
  a `measurements` count instead of a row each (silicon: 4 room-temperature
  rows -> 1). App: *One row per crystal*; CLI: `--all-pages` lists each.
- **`glassmatch search` judges materials with no catalog n_d on n at a
  reference wavelength**, as the app does: the centre of the first `--band`,
  else the d line; `--n-ref NM` sets it, and the output says which rows it
  applies to. IR glasses and crystals showed `nd` as NaN and lost score for
  a "missing" index (3-5 um: chalcogenides 79.0 -> 100.0).

### Added
- **Crystal bulk properties from cited vendor datasheets**
  (`data/normalized/material_properties.csv`, `glassmatch/material_properties.py`):
  density, CTE and Knoop hardness for CaF2, Ge, Si, ZnSe, KBr, NaCl and
  sapphire density - 17 values, each from a TYDEX datasheet and confirmed
  by Edmund Optics' IR table within 1-5 %, with the vendor's conditions.
  Data type `datasheet (transcribed)`; attached to the 45 bulk,
  room-temperature literature pages of those materials, never replacing a
  parsed value. Crystals can now be filtered on density and CTE, and **a
  lens using one gets a thermal focus shift** (it was refused for "no
  CTE"), noted as using a datasheet point value. The first hand-entered
  values in the database: the rules are in CONTRIBUTING.md and checked by
  `tests/test_material_properties.py`; values the two sources disagree on
  (ZnS density, sapphire hardness) and single-source materials (BaF2, KCl,
  GaAs, MgF2) stay missing (VALIDATION.md section 12).
- **Find a material the way it is asked for** (`glassmatch/lookup.py`,
  `glassmatch find QUERY`): catalog name with or without hyphens (`NBK7`),
  six-digit glass code (`517642`, `517642.251`), or a crystal's formula,
  name or common name (`CaF2`, `calcium fluoride`, `fused silica`) - the
  material names are read from the database, not a hand-kept list. `info`,
  `n`, `dndt` and `export-*` accept the same; a query that means several
  glasses lists them and is never resolved to one.

## [0.9.2] - 2026-11-12 (data version 2026.11.12)

### Changed - check these when upgrading from 0.9.1
- **Transmission has one basis per search, internal by default.** Maker
  rows are internal transmittance; the figure calculated from tabulated n/k
  included the reflection at both uncoated surfaces, and the two were ranked
  together (3-5 um, 10 mm: SCHOTT IRG26 98 % internal above silicon 49 %
  uncoated, which absorbs nothing there). Every value is now in the basis
  asked for: *internal* (bulk only; from k alone for tabulated materials) or
  *external* (an uncoated blank, calculated: the maker's internal figure or
  the n/k figure with the reflection at both surfaces). App: sidebar
  *Transmission basis*; CLI: `glassmatch search --basis internal|external`;
  library: `band_transmission(..., basis=)`. Values for crystals in the
  default search therefore rise (silicon 3-5 um: 48.9 % -> 100.0 %).
- **Uncoated reflection counts the light reflected between the faces**:
  T = (1-R)^2 t / (1 - R^2 t^2), which is 2n/(n^2+1) for a clear blank
  (N-BK7 0.919, silicon 0.54, germanium 0.47). The old (1-R)^2 was too low
  (germanium 0.41), so the "reflection-only upper bound" was not an upper
  bound; the bounds shown rise slightly.
- Labels of calculated figures name the basis, e.g. `calculated from
  tabulated k at 10 mm, internal transmittance; ...`.
- **Searches list a crystal's room-temperature measurements only.** A
  literature page measured at a stated temperature outside 15-30 C (silicon
  at 10 K ... 750 K) is that crystal at that temperature; listed as
  materials, silicon took 15 rows of a 3-5 um search. They are hidden by
  default and counted - app: *Include crystal measurements away from room
  temperature*; CLI: `--all-temperatures` (as `glassmatch band` already
  had). n(T) for a crystal is unchanged.

### Fixed
- **A table computed from a dispersion model is not an absorption
  measurement.** 14 refractiveindex.info pages are tables it calculated from
  a published parametric model (Adachi's and Rakic's GaAs, Adachi's InP,
  GaP, CdTe and ZnSe, Ozaki's GaAs and ZnS, Kaiser's BaF2 / CaF2 / SrF2,
  Synowicki's As2S3, Chernova's spinel, Popova's SiO2). Their k in the
  transparent window is the tail of a fit - GaAs "k = 1e-3" at 4 um - and
  gave **GaAs and InP 0.0 % transmission over 3-5 um**, where both are
  clear. These pages are now marked `measurement_form = model`
  (spectral_nk.csv, 7,705 rows) and give no transmission value, with the
  reason; their index is unchanged.
- **The Spectral Analysis plot follows the transmission basis.** Maker
  curves are drawn as internal transmittance or, on the uncoated basis, with
  the reflection at both surfaces applied (`manufacturer_curve`), so the
  plot shows what the results table summarises; samples with no index for
  the reflection are left off and counted.
- **Equal scores have a meaningful, repeatable order**: higher transmission
  first when a band was asked for, then the catalog's availability class,
  then the id (14 glasses tied at 79.0 in the 3-5 um search, in file order).
- CI: the "no manufacturer workbooks committed" check never ran (its first
  line was joined to the previous `echo`); the app smoke test printed the
  number of exceptions without failing on them; tests now also run on
  Windows.
- **Placeholder transmission is no longer read as data.** Zemax catalogs
  write an IT block of all-1.0 samples when a maker gives no transmittance;
  GlassMatch imported them as 100 % internal transmittance (germanium at
  0.4 um). They are now dropped at import and reported: 293 glasses (148
  HOYA, 61 OHARA, 44 INFRARED mirror, 20 HIKARI, ...; 48 not obsolete,
  among them SCHOTT B270) show transmission as missing.

## [0.9.1] - 2026-11-08 (data version 2026.11.08)

### Added
- **IR temperature behaviour**: CDGM's measured IR dn/dT for the HWS
  chalcogenides (-40...80 C at 4-14 um) gives them n(lambda, T), dn/dT and
  thermal focus shift at IR wavelengths; band-mode athermal pair ranking
  uses it (gamma at the band centre).
- **Lens analysis and glass replacement in any band**: `analyse`,
  thermal focus, element power and replacement ranking trace at a design
  band (e.g. LWIR 8/10/12 um); app *Design band* selector and
  `glassmatch lens / replace / audit --design-band LWIR` (or SHORT:MID:LONG
  nm). IR replacement windows use the band's n and V. Example:
  `docs/examples/lwir_doublet.json`.
- **SCHOTT IRG 22-27 chalcogenide glasses** from SCHOTT's official
  `SCHOTT_IRG_ZEMAX_July_2018.AGF`, with internal transmittance at 10 mm, so
  LWIR transmission searches return them. Their fits are verified against
  SCHOTT's IRG datasheets (IRG 22, 24, 25 within 2e-4; IRG 26 and 27 miss and
  stay archived - IRG 27's datasheet is a newer edition than the .agf);
  `scripts/extract_schott_irg.py` extracts the datasheet tables, and
  `verify_ir_dispersion.py` checks fits against them. The TD constants match
  the datasheets' dn/dT at 22 C.

## [0.9.0] - 2026-11-07 (data version 2026.11.06)

### Added / changed (Phase 5)
- **Cryogenic index from measured temperature series**: crystals measured
  by one author at several temperatures (Si 10-750 K, Ge 100-550 K, CdTe
  20-300 K, BaF2 / CaF2 / SrF2 5-300 K ...) answer n(lambda, T) and dn/dT from
  those measurements, linear in T between them, never beyond them.
- **One Search & Compare tab** replaces Matching Glasses, Database Explorer
  and Comparison: ranked matches or the whole database, with a comparison of
  2-5 glasses from whichever list is shown. The app has 8 tabs.
- **Faster first load** (7.6 s warm, was 10.7 s; ~3 s of it is importing
  Streamlit and pandas): the .agf and CODE V exports are built only when
  their button is clicked (glasses left out are listed in the file), and the
  tabulated n/k index builds 2.4x faster (identical result).

### Fixed (IR and UV, Phase 4)
- **Transmission from tabulated k needs k precise enough to show it**: when
  the printed precision of k could change the transmission over the chosen
  thickness by more than 10 %, no value is given (KCl's Querry page, k
  printed as 0.005, had made a 10 mm KCl blank look opaque at 10 µm).
- The Al₂O₃ "Querry" page (an oxidised aluminium mirror) is a film, not
  bulk sapphire.

### Added (IR and UV, Phase 4)
- **Dispersion for any band** (`glassmatch/band.py`): V and P from a triad,
  presets Visible / NIR / SWIR / MWIR / LWIR or your own. Sidebar
  *Dispersion band* switches the glass map and the pair finder to the band;
  `glassmatch band --preset LWIR`. Thin films, absorption bands and tables
  too coarse to resolve the band are left out (VALIDATION.md §11).
- **CDGM HWS chalcogenide fits verified** against CDGM's own tabulated IR
  indices (11 glasses, within 2e-4), valid 2–14 µm; they were archived for
  lack of a catalog n_d. CDGM's ν10.6 is reproduced within 0.3–1 %.
- **Per-band "must have data"**: sidebar *Bands that must have transmission
  data* (IR bands by default) removes glasses with no value in that band
  instead of listing them as missing; CLI `--require-band-data`.
- **33 IR material pages** from refractiveindex.info (CC0): KBr, KCl, NaCl,
  CsBr, CsI, AgCl, AgBr, diamond (diamond pages only), GaP, InP, As₂S₃
  glass, MgO, Y₂O₃; `fetch_refractiveindex.py --only` and per-book page
  filters.
- Pair finder in band mode: no pairs of two pages of one crystal, no
  birefringent ray pages, room-temperature measurements by default,
  transmission filter on by default.

### Added (replacement tool, Phase 3)
- **Element-power replacement (new default)**: the replaced element keeps
  its own paraxial power - both curvatures scaled for an element in air
  (shape kept), the air-side surface re-solved for a cemented element; an
  element cemented on both sides is left unchanged, with the reason. Modes:
  `element`, `curvatures`, `efl` (`--mode`, app radio).
- Candidates also report the Petzval change, the focus change at F, C and
  g, and the largest change of the paraxial ray height on any surface.
- **Write the modified design back**: the original .zmx (encoding kept) or
  .seq with only the changed surfaces' curvature and glass lines rewritten
  (and a new catalog added to GCAT), or JSON - app download and
  `glassmatch replace FILE GLASS --use NEW -o OUT`.
- **CODE V private catalog export** (`glassmatch/export_codev.py`,
  `glassmatch export-codev`, app button beside the .agf): a PRV block with
  each glass's index at the t, C, d, e, F, g, h lines (or your own),
  calculated inside its stated range; glasses that don't cover them are
  skipped and reported.
- **`glassmatch audit DIR`**: every obsolete glass in a folder of lens files,
  with the best candidates for each (ranked one at a time, the others
  kept), optionally to CSV.
- `docs/examples/triplet.json`: an illustrative Cooke triplet in SK16 / F4,
  both now obsolete.

## [0.8.0] - 2026-11-06 (data version 2026.11.06)

### Changed - check these when upgrading from 0.7.0
- `athermal_gamma` is replaced by `athermal_gamma_air` (relative dn/dT, the
  right one for a lens in air) and `athermal_gamma_vacuum`.
- Searches, the glass map, the explorer and replacement candidates **hide
  glasses known only from third-party mirrors of unknown date** (305:
  Corning, LZOS, RPO, the IR and polymer makers, some legacy CDGM). App:
  *Include unverified mirrors*; CLI: `--include-mirrors`. New `data_tier`
  column (manufacturer / literature / unverified_mirror).
- A transmission band value needs >= 2 samples spanning >= 50 % of the band;
  a reflection-only (Fresnel) estimate is an upper bound, never a value.
- No thermal focus shift outside -30/+70 °C without
  `--allow-cte-extrapolation`.
- Range filters on maker-specific classes need the maker
  (`--where acid_resistance@OHARA=1:2`).
- Crystal names now lead with the material (`Si (Li, 100 K)`).

### Added (release and trust)
- **Supply-risk flags** (`glassmatch/supply.py`): catalog facts that make a
  glass hard to buy - obsolete, unverified mirror, inquiry / special / melt
  status, the maker's lowest production frequency (CDGM, HIKARI "D"),
  relative cost >= 10x the maker's reference glass - as text in the
  results, Glass Detail, Pair Finder, replacement candidates and
  `glassmatch info`. Reasons, never a score.
- [docs/QUICKSTART.md](docs/QUICKSTART.md): five common jobs in the app and on
  the command line. README install uses the real repository URL and
  `python -m streamlit` / `python -m pip`, which work without pip's Scripts
  folder on PATH.

### Not done
- HOYA's own current workbook: hoya-opticalworld.com refused every
  connection again on 2026-11-06, so HOYA's 2026-04-01 workbook still comes
  from the opticalglass mirror (dated, labelled).

### Fixed (principle audit, VALIDATION.md §10)
- **Athermal γ for a lens in air now uses relative dn/dT.** It used absolute
  dn/dT, ~2–3e-6/K off. New columns `athermal_gamma_air` (default) and
  `athermal_gamma_vacuum` replace `athermal_gamma`; `dn_dt_rel_calc` gives
  the relative d-line dn/dT. The pair finder ranks athermal pairs in air by
  default, with a vacuum option.
- **No thermal focus shift outside −30/+70 °C unless asked for**: the catalog
  CTEs are means over that range. `--allow-cte-extrapolation` (and an app
  checkbox) gives an estimate marked EXTRAPOLATED.
- **A band value needs samples that represent the band**: Average and
  Minimum need ≥ 2 samples spanning ≥ 50 % of it (436 glasses in 0.7–1.4 µm
  had been "averaged" from one sample). Tabulated-n/k Entire range no longer
  falls back to the mean when coverage is short.
- **Maker-specific scales** (chemical resistance, abrasion, grindability)
  can only be range-filtered within one maker (`--where COL@MAKER=LO:HI`; the
  app asks whose scale).
- **Crystal names**: material first, then author, o-/e-ray, measurement
  temperature and film, e.g. `Si (Li, 100 K)`; new `optic_axis` column; the
  app explains birefringent rows.
- The derived-data cache is also keyed to the code, so a calculation fix is
  never answered from a table the old code computed.

### Added
- **Several wavelength bands that must all be met** (sidebar "Additional
  wavelength bands", `glassmatch search --band 0.4:0.7 --band 9:10`): each
  band is evaluated as before, the combined transmission is the worst band,
  a band with no data makes the glass missing, and every band's figure is
  shown and exported. New LWIR (8-12 µm) wavelength preset.
- **n(λ, T, p) at any temperature and pressure** (`glassmatch/thermal.py`):
  relative or absolute index from the SCHOTT dn/dT model (TD records) inside
  its stated validity (−100 … +140 °C, 365 … 1014 nm) with the Edlén air
  index, else from the maker's own measured dn/dT table; refuses rather than
  extrapolates (no cryogenic data, no index where no source covers). In the
  app (Glass Detail → "Index at temperature"), `glassmatch n GLASS NM -T 60
  [--pressure PA] [--absolute]` and `glassmatch dndt`.
- **Measured dn/dT tables** (`dn_dt_measured.csv`, 116,639 values, 1,031
  glasses) from the SCHOTT, OHARA, HOYA, CDGM and HIKARI data workbooks
  (`scripts/merge_dndt.py`); the model reproduces SCHOTT's tables to the
  printed digit and is checked against the rest (`scripts/validate_dndt.py`,
  VALIDATION.md §8). Results note where a maker's table and its TD
  coefficients disagree.
- **Lens glass replacement** (`glassmatch/lens.py`): reads JSON, CSV, Zemax
  .zmx and CODE V .seq prescriptions; paraxial y-nu trace for EFL, BFL,
  primary axial colour, secondary spectrum, Petzval sum and thermal focus
  shift with a user mount CTE; ranks available glasses to replace one in the
  design, keeping curvatures or re-solving one to restore the EFL. New
  "Lens Glass Replacement" tab, `glassmatch lens FILE` and `glassmatch
  replace FILE [GLASS]` (default: the design's obsolete glasses). Checked
  against closed forms (VALIDATION.md §9); first-order screening only, and
  labelled so.
- **Faster start**: the database tables, summary, validation report and the
  default-setting results of the heavier pages are cached as Parquet / JSON
  in a per-user cache (`glassmatch/cache.py`; key = package version + data
  version + every CSV's size and mtime, so a stale cache is never read;
  `GLASSMATCH_CACHE=0` disables it, `GLASSMATCH_CACHE_DIR` moves it).
  Read-back is tested equal to the CSV load. `pyarrow` added to the app
  requirements.
- `app.py` split into one module per tab (`glassmatch_app/pages/`).
- **Every stored property is sortable, plus 20 calculated figures.** A shared
  column layer (`glassmatch/columns.py`) feeds the Database explorer (every
  column, click to sort), a new sidebar section "More columns & filters"
  (any column as a results column or range filter; missing values kept
  unless "Require available data" is on), the CSV export and
  `glassmatch search --columns / --where COL=LO:HI / --sort / --desc /
  --wavelength`. `glassmatch columns` lists all 55 with their meaning.
- **Calculated figures** (`glassmatch/derived.py`; labelled, verified fits
  only, never extrapolated): n_e, V_e, P_g,F, P_C,t and ΔP_g,F for every fit;
  n, dn/dλ, group index and GVD at a chosen wavelength (N-BK7 at 800 nm:
  44.65 fs²/mm, group index 1.5266; fused silica 36.16 fs²/mm); the internal
  UV edge (λ at 80 % / 5 %) and internal transmittance at 355/532/1064/1550
  nm at the chosen thickness (99 % within 5 nm of the makers' internal colour
  codes, median 0.3 nm); athermal γ; thermal-shock FOM k(1−ν)/(αE); specific
  stiffness E/ρ.
- **More from the makers' workbooks** (8,370 rows): colour codes λ80/λ70/λ5,
  total and internal (SCHOTT, OHARA, CDGM, HOYA, HIKARI; up to 1,013
  glasses); strain / annealing / softening / yield points for precision
  molding (up to 1,003); abrasion (each maker's method) and SCHOTT's ISO
  grindability class; SCHOTT absolute dn/dT at e / g / 1060 nm (all 461
  values within 0.1e-6/K of those computed from the .agf TD coefficients);
  OHARA relative dn/dT at 1550 nm; HOYA flexural strength; SCHOTT relative
  price where its .agf gives none; CDGM and HIKARI melt / production
  frequency (a new `production_frequency` glass column).
- **Nonlinear refractive index n2**: 161 published measurements for 17
  crystals from refractiveindex.info, in a new `nonlinear_n2.csv` - one row
  per paper with wavelength, pulse duration and method, never averaged. A
  sortable table in the Database explorer and `glassmatch n2`.

### Fixed
- **A reflection-only estimate no longer passes a transmission requirement.**
  The uncoated Fresnel figure, used for glasses with no measured
  transmittance or n/k, counts surface reflection and ignores absorption; it
  rated LiF 99 % and CaF2 96 % over 9-10 um, where both absorb. It is now
  stated as an upper bound in the basis and the glass counts as missing
  (60 glasses over 400-700 nm, 22 over 9-10 um); the spectral plot labels
  those curves as upper bounds.
- **Three .agf typos corrected from two independent sources.** Where a
  maker's workbook contradicts its .agf and the glass's own dispersion fit
  reproduces the workbook, the workbook value is stored and the fit becomes
  usable: CDGM H-TK9 (.agf n_d 1.587166 / V_d 75.90 -> 1.62075 / 60.3), HOYA
  MC-TAF115 (1.777047 -> 1.77047) and MC-FAD61 (1.65494 -> 1.65451).
  Verified fits 2,756 -> 2,759; all three agree with their datasheets.
- `summary_frame` 10 s -> 0.6 s (warm) and app re-runs 2x faster: band
  transmission and the substitution finder are cached instead of recomputed
  on every widget change.
- The command line no longer crashes printing symbols (−, γ, ³) on a legacy
  Windows console.

## [0.7.0] - 2026-10-28 (data version 2026.10.28)

### Added
- **Availability classes.** `status` now keeps each catalog's own class -
  preferred, standard, special, melt (made to order), obsolete - instead of
  collapsing everything but obsolete to "standard" (SCHOTT 124 preferred,
  HOYA 141 and 60 special, CDGM 170 preferred, OHARA 137, SUMITA 33). Where a
  maker's own workbook is newer it wins: SCHOTT's November 2025 workbook
  lists 34 glasses as **inquiry** (orderable on request; 28 of them marked
  obsolete in its June 2025 `.agf`, e.g. N-LAF35, N-SF56, N-LASF46A), and
  OHARA's special-order workbook 14 more. Obsolete glasses drop from 1,244 to
  1,202. The matching sidebar gets an Availability filter (obsolete hidden by
  default), results show the status, and the `.agf` export writes it back as
  the Zemax code.
- **Datasheet validation** (`glassmatch/datasheet_check.py`,
  `scripts/validate_against_datasheets.py`, `docs/VALIDATION.md`). Every
  verified fit is compared with the maker's own tabulated catalog index at
  every printed line from 334 nm to 2.3 um: 888 glass/datasheet pairs from
  SCHOTT, OHARA, HOYA and CDGM, 96.7% within 2e-5 at every line, worst 4.8e-5
  (at the UV end). Per-glass residuals are committed; a fixed sample of
  catalog values (929) lets CI re-check without the workbooks.
- **Installable package and command line.** `pyproject.toml` builds a wheel
  that carries the database (as `glassmatch/data`); the web app is the
  `[app]` extra. `glassmatch version | info | n | search | export-agf |
  check` (also `python -m glassmatch`). The data directory can be set with
  `GLASSMATCH_DATA_DIR`. CI builds the wheel, installs it into a clean
  environment and runs the command line outside the repository.
- **Versioned data.** `data/normalized/MANIFEST.json` gives the database a
  data version (`YYYY.MM.DD` of its last change) and pins every file by
  SHA-256; it changes only when content changes. The app shows it, CSV /
  JSON / `.agf` exports record it, both merge scripts rebuild it, and CI
  fails if the data and manifest disagree.

### Changed
- **Cold start 347 s -> 18 s** (re-run 21 s -> 3.7 s). Four row-by-row scans
  were the cost: the n/k validator grouped all ~135k (glass, wavelength) keys
  to find a few duplicates (38 s -> 1.2 s), the property validator used
  `iterrows` (14 s -> 0.3 s), `n_at` filtered the whole properties table per
  call (~50 s for all materials -> 1.4 s) and `summary_frame` looked up each
  glass's manufacturer with a DataFrame mask (18 s). Outputs are identical.
- Package version 0.7.0.

### Fixed
- The property validator never flagged a missing glass or source id stored
  as NaN (it read as the string "nan").

### Added
- **Thermal, mechanical and chemical data for SCHOTT, OHARA and CDGM** from
  each maker's own Excel data workbook, downloaded 2026-10-28 (new importer
  `glassmatch/importers/maker_xlsx.py`, wired into `scripts/merge_agf.py` as
  `PROPERTY_SOURCES`): T_g, thermal conductivity, Young's and shear modulus,
  Poisson's ratio, stress-optic coefficient, Knoop hardness, specific heat
  and chemical resistance for 664 glasses (SCHOTT 156, OHARA 161, CDGM 347;
  5,786 property rows, five new source_ids, data_type manufacturer).
  Columns are found by header text; units come from the workbooks (SCHOTT's
  Description sheet, CDGM's headers, E = 2G(1 + nu) on every CDGM and OHARA
  row, OHARA's catalog notes for beta). Glasses are matched by name to their
  .agf glass_id (3 SCHOTT rows unmatched: two RealView glasses absent from
  the .agf, and a row labelled "MD"). The .agf's n_d/V_d are never
  overwritten; 10 CDGM disagreements are reported (H-TK9's .agf record gives
  n_d 1.587166 / V_d 75.90 against its own code 621603). A property the .agf
  already gives is not stored again (1,076 such cells, all equal). CDGM's
  RC(S)/RA(S) classes are left out: the workbook does not define them.
- **HOYA thermal and mechanical data, from a mirrored workbook.** HOYA's site
  refused every connection on 2026-10-28, so its 2026-04-01 Excel data
  (`HOYA20260401.xlsx`, unchanged; git blob e9204cd4) was taken from the
  open-source opticalglass package and recorded as
  `HOYA-XLSX-2026-04-01-MIRROR`: 2,063 rows for 238 glasses (T_g,
  conductivity, specific heat, Knoop hardness, moduli, Poisson's ratio,
  photoelastic constant, DW). Units are checked against the workbook's own
  data-sheet page; E = 2G(1 + mu) holds on 223 of 224 rows (LAC13 prints E
  105 GPa against 114 from G and mu - reported, kept as printed). n_d
  disagreements with HOYA's .agf: MC-FAD61 (1.65451 vs 1.65494) and
  MC-TAF115 (1.77047 vs 1.777047). DA and the other chemical codes are left
  out: their column titles do not line up with the codes. To be replaced by
  HOYA's own 2026-06-01 file when the site is reachable.
- **Glass Map tab**: n_d vs V_d Abbe diagram coloured by maker (obsolete
  glasses hidden by default, current match results ringed) and a P_g,F vs
  V_d view with the SCHOTT normal line and dPgF. P_g,F is calculated from
  the verified dispersion fit (n_g, n_F, n_C) for 2,719 glasses, never
  extrapolated past a fit's stated range, and labelled calculated; the
  calculated dPgF reproduces SCHOTT's stored values within 2e-4 for all 362
  glasses that have one (median 2.4e-5; the AF32eco and D263Teco thin
  glasses, whose .agf lists a filler 0, now have no stored dPgF), and each
  maker's own dPgF is shown beside it.
- **Pair Finder tab and `glassmatch/pairs.py`**: thin-lens achromatic
  doublet power split, secondary spectrum (P1−P2)/(V1−V2), apochromat
  candidates (|ΔP_g,F| below a tolerance with large ΔV) and athermal ranking
  from γ = (dn/dT)/(n_d−1) − α against a user-given mount CTE. Non-obsolete
  glasses by default, with maker, material-class, transmission and
  compatibility filters. Vectorised over the pair triangle: 1,676 current
  glasses (677k pairs) rank in about 0.15 s. Results are labelled
  calculated and "not a manufacturer recommendation"; CSV export.
- **Zemax OpticStudio `.agf` export** (`glassmatch/export_agf.py`), with a
  download button on the Matching and Comparison tabs. Writes NM (formula
  number, glass code, n_d, V_d, status), CD (the stored coefficients in Zemax
  order), ED (CTE -30/+70, CTE 20/+300, density, dPgF), TD, OD, LD and IT
  (each sample with its listed thickness) records, UTF-8 with CRLF line
  endings. A `CC` header names GlassMatch, the export date and each glass's
  source catalog with its publication and access dates. Numbers are printed
  with `repr`, so they parse back to the identical float: nothing is
  refitted, rounded or rescaled. Only verified fits are exported; archived
  (non-dispersable) fits never are. refractiveindex.info fits are exported
  only where a Zemax formula is the same expression (formulas 1 and 2 with
  no constant term as Sellmeier-1/-3/-5 - formula 1's resonance wavelengths
  written squared, the value its own evaluation subtracts - and formula 7 as
  Herzberger); the other 29 pages (formula 4, Cauchy, and
  constant-plus-poles forms) are skipped and listed in the app. Crystal pages
  have no catalog n_d, so NM carries n_d/V_d evaluated from the fit inside
  its stated range, labelled as such in the header. Duplicate glass names in
  one selection fall back to the glass_id, since Zemax names must be unique.
  `tests/test_export_agf.py` exports the whole database, re-imports it with
  `parse_agf_text` and asserts bit-identical n(λ) at eight wavelengths plus
  identical n_d, V_d, CTE, dPgF, TD, LD and transmission for all 2,727
  exported materials. A CODE V private-glass file was considered and left
  out: CODE V's PRV format takes indices at chosen wavelengths and refits
  them, which would replace the catalog's own coefficients.
- **Current manufacturer catalogs replace the third-party mirror (2,724 → 2,920
  materials).** Downloaded 2026-10-20 from each maker's own site:
  HOYA `HOYA20260707_include_obsolete.agf` (435 glasses, was 376 from the
  mirror), CDGM `CDGM-ZEMAX202609.AGF` (352, was 162), SUMITA's 2026-08-26
  Zemax file (433, was 192), HIKARI's *All Catalog Data* workbook (catalog
  2025-06-01, 155 current glasses) and Nikon's `NIKON-HIKARI_201911.AGF`.
  SCHOTT's current download is byte-identical to the June 2025 file already
  used; OHARA's May 2026 file is current. Each source row records the download
  page, publication date and access date; the files stay in the gitignored
  `data/staging/official/`. Every stored n_d/V_d matches its source file
  exactly, and all 2,756 verified dispersion fits still reproduce their
  catalog n_d/V_d (worst 3.8e-5 / 0.23). Glasses only the mirror still lists
  (1 HOYA, 23 CDGM - renamed or long-discontinued types) are kept, marked
  obsolete and labelled as mirror data. LZOS, Corning and the IR/polymer
  makers publish no current catalog and stay on the mirror, labelled so.
- **HIKARI importer** (`glassmatch/importers/hikari_xlsx.py`). HIKARI
  publishes no Zemax file; its workbook carries the A0-A8 power series (Zemax
  formula 13), the catalog index at 21 wavelengths - every fit is verified
  against all of them (worst 4.8e-6) - 10 mm transmittance, T_g, yield point,
  thermal conductivity, specific heat, Young's and shear modulus, Poisson's
  ratio, stress-optic coefficient, Knoop hardness, chemical resistance,
  relative and absolute dn/dT, and HIKARI's list of similar OHARA/HOYA/CDGM/
  SCHOTT glasses (362 resolved into `equivalents.csv` as manufacturer
  cross-references). Columns are located by header text, never by position.
- **dn/dT from the .agf TD records** for 1,698 glasses (coefficients stored
  verbatim), with the absolute dn/dT at the d line, +20/+40 C, evaluated by
  the SCHOTT formula (`glassmatch.spectra.dn_dt_abs`) and labelled calculated.
  Checked against the manufacturer: HIKARI's 2025 catalog figures match the
  values computed from Nikon's 2019 TD coefficients for 139 of 141 glasses
  (median difference 0.026e-6/K). The other two - J-BASF2 and Q-LASFH11S -
  have D0 printed without its 1e-6 exponent in Nikon's file; they are stored
  verbatim, flagged, and not used. Total coverage 1,819 materials.
- **|dn/dT| limit** in the matching sidebar for athermal designs: glasses
  above it are removed (and counted), glasses without thermal data kept and
  flagged unless "Require available data" is on. dn/dT is a results column.
- **Relative cost and climate/stain/acid/alkali/phosphate resistance** from
  the .agf OD records ("-1" and "_" stay missing). Class scales are each
  maker's own, so they are shown per glass, not ranked.
- **One sample thickness for transmission.** Catalogs list internal
  transmittance at 25 mm (SCHOTT), 10 mm (most) or 1-5 mm; samples were
  compared as listed, which ranked 25 mm glasses below thinner-listed ones
  (N-BK7 99.2% vs S-BSL7 99.7%; at 10 mm they are 99.68% and 99.70%). Every
  sample is now converted to the sidebar's sample thickness by Beer-Lambert
  (`scale_internal_transmittance`) and labelled as scaled; the spectral plot
  follows. NIKON's Q-FK01AS/Q-FKH1S list 31 samples at 0 mm - a catalog
  defect - which are excluded and disclosed rather than guessed.
- The glass detail page now lists every stored property (dn/dT model, cost,
  resistance classes, mechanical data) with each row's own unit.

### Changed
- **HIKARI glasses are listed once.** The mirror had 331 of them twice, under
  NIKON and under HIKARI. They are now all HIKARI (155 current, 235
  discontinued); NIKON keeps only Nikon's own NIFS/NICF materials. Glass IDs
  `NIKON-J-*`, `NIKON-E-*` etc. become `HIKARI-*`.
- CDGM's HWS series (chalcogenide IR glasses with no visible n_d) is classed
  chalcogenide, so IR-mode matching applies.
- `transmission.csv` is kept sorted by glass, like the other files.
- `glassmatch/importers/catalogs.py` and the per-maker READMEs point at the
  real download pages. HIKARI was described as "Nippon Electric Glass" at a
  dead domain; SUMITA's domain was wrong; LZOS claimed a CC0 mirror that does
  not exist.

### Fixed
- `scripts/merge_refractiveindex.py` re-read `properties.csv` as floats and
  rewrote 2,037 glass codes as "606577.0"; the value column is now kept as
  text, so re-running the merges leaves untouched rows byte-identical.
- **278 dPgF values of 0 were catalog filler, not data (2,711 → 2,433
  stored).** Zemax's ED record has no "not given" marker, so HOYA (111 of its
  152 zeros), OHARA (60 of 69), the IR/polymer files (every glass) and
  others write 0 where they publish no dPgF. The importer stored those as
  measured values, which meant FPL51 and FPL53, two of OHARA's anomalous
  apochromat glasses, showed normal partial dispersion; OHARA's own
  workbook gives +0.0280 and +0.0461. The 0 is now checked against each
  glass's own verified fit: the catalog's normal line
  (P_g,F = a + b·V_d + k·dPgF) is calibrated from its non-zero values, and
  the 0 is kept only if the fit puts the glass within 0.001 of that line
  (`zero_dpgf_verdicts` in `glassmatch/importers/agf.py`). The calibration
  recovers SCHOTT's published line (0.6438 − 0.001682·V_d). Checked against
  the SCHOTT, OHARA and CDGM workbooks, which print dPgF separately, every
  kept 0 is a 0 there too (K7, N-K5, H-K6, S-TIL2 ...), and every dropped 0
  has a non-zero value there or none at all. One kept 0, OHARA LAM55, is
  −0.0001 in the workbook. 74 zeros stay. A 0 that cannot be confirmed
  (no fit, a catalog whose scatter is over 0.001, or a catalog with no
  non-zero dPgF at all) is dropped. That includes SUMITA's 2026 file, whose
  values scatter 0.0019 about any line its fits give, so its F2 and K7 zeros,
  probably real, are dropped with the rest. Each dropped value is noted in
  the glass's description. `scripts/drop_filler_dpgf.py` applied the check
  to the committed tables, one source catalog at a time; that gives the same
  verdict for every one of the 352 zeros as re-importing the staged files.
  The `.agf` export notes "dPgF not given" for a glass whose ED carries the
  0 placeholder.
- **The data-quality report's 1,174 "duplicate record" flags were false.**
  A crystal's n at 0.5876 um and at 10 um share glass, property and source;
  the reference wavelength is now part of the key. The report drops from
  1,239 flags to 65 real ones (out-of-range LD limits, and an RPO mirror
  phosphate-resistance value of 1999). Range rules cover the new properties.
- `scripts/clean_transmission.py` drops ledger entries that current data has
  settled: the CDGM-mirror conflict at H-LAF2 2.4 um no longer exists in
  CDGM's own catalog, so the ledger lists 59 still-excluded keys, not 60.
- Four catalog defects are now caught instead of imported as fits: CDGM
  H-TK9 (coefficients give n_d 1.62075 vs 1.587166), HOYA MC-TAF115 (catalog
  n_d 1.777047 vs fit 1.77047, a transposed digit) and MC-FAD61 (4.3e-4 off)
  are archived; the two NIKON TD exponents above are flagged.

### Added
- **`validate_spectral_nk_frame()`** — `spectral_nk.csv` was the one data file
  with no validator at all: `validate_property_frame`,
  `validate_glass_frame` and `validate_transmission_frame` all existed, but
  `data/normalized/spectral_nk.csv` (135,347 rows) was never checked. It now
  reports non-numeric or out-of-range n/k, extinction coefficients below zero
  (20 rows, both from `RII-AL2O3-QUERRY` variants of Querry 1985), out-of-range
  wavelengths, missing `source_id`, and duplicate/conflicting samples at one
  wavelength. Per the module's rule it flags only: nothing is merged, dropped
  or corrected. Complementary rows — n held in one row, k in another — are
  legitimate for that table and are *not* reported as duplicates.

### Changed
- **README's database table no longer over-counts (1,657 → 1,596).** The
  mirror row named seven makers that total 1,596 in `glasses.csv`, not
  1,657: the 61-glass IR bucket was counted twice (once there, once in its
  own row), so the rows summed to 2,782 while the Total row said 2,721.
  Every other claim in that row was checked and is correct (2,721
  glasses/ids, 18 makers, 220 sources, 710 verified curves, 1,872 archived,
  139 curve-less, 195 crystal pages, 64k transmission rows, 135k n/k
  samples). A guard in `tests/test_repo_layout.py` now pins each row to the
  `manufacturer_id`s it names and the Total row's inline claims to the
  shipped CSVs, so the counts cannot drift again.
- **`ruff` is now a declared dev dependency and the repo carries its config.**
  `ruff>=0.6.0` was added to `requirements-dev.txt`; `ruff.toml` selects the
  rules that catch real defects (`E4`/`E7`/`E9`, Pyflakes `F`, and `BLE`
  blind-except) plus the families the codebase already documents inline with
  `# noqa: ... - reason`, and ignores `E402` in `scripts/` where `sys.path`
  must be bootstrapped before the package can be imported. With that config
  `ruff check .` passes; the fix list was 8 unused imports, 1 unused
  variable, 1 ambiguous name (`l`), one `== False` comparison, the `F821` /
  `F811` defects below, and a now-sorted `__all__` (`curated_equivalents`
  was exported but missing from it). The stylistic families (`I001` import
  order, `RUF059` unused unpacked variables, ...) are deliberately **not**
  enabled: they would rewrite most files without changing behaviour, which
  should be its own reviewable decision rather than a side effect of adding
  a linter.
- **The transmission precedence chain moved out of `app.py` into
  `glassmatch/transmission.py`.** `n_at()`, `transmission_estimate()` and
  `band_transmission()` were module-level functions in the Streamlit script, so
  testing them meant importing `app.py` — which executes the whole UI and loads
  the full database (measured: 202 s) for one assertion. The chain now takes
  `db`, `t_groups`, `nk_groups` and `thickness_mm` as arguments instead of
  reading globals; `app.py` keeps a four-line adapter that binds them to what
  the sidebar is holding, so the UI behaviour is unchanged. The contract was
  characterized *before* the move by extracting the three functions from the
  shipped `app.py` with `ast` (22/22 checks against the real source text, not a
  copy) and is pinned afterwards by `tests/test_transmission_precedence.py`
  (11 tests, 5.8 s). The precedence itself is unchanged: manufacturer rows
  first; manufacturer rows that exist but cannot answer the requested mode
  report *missing* rather than falling through to an estimate; tabulated n/k
  second; uncoated Fresnel last.

### Fixed
- **Dispersion is evaluated in the formula each catalog names (710 → 2,574
  verified curves).** Every `.agf` NM record states its dispersion equation in
  field 2 (1 = Schott, 2 = Sellmeier-1, 13 = Extended 3 ...), but the importer
  ignored it and evaluated every CD row as Sellmeier-1. Coefficients in any
  other form failed the n_d check and were archived as "series/polynomial
  forms" — 1,550 perfectly good fits, so HOYA, CDGM, SUMITA, HIKARI, LZOS,
  ARCHER, ARTON, TOPAS and ZEON had **no** dispersion curve, Fresnel estimate
  or n(λ) at all. `glassmatch.spectra.zemax_n` now implements all 13 Zemax
  formulas; the gate checks n_d (≤ 2×10⁻⁴, was 0.002) **and** V_d (≤ 0.5), and
  every shipped catalog fit passes with worst residuals 3.8×10⁻⁵ / 0.23.
  `sellmeier.csv` gains `zemax_formula`, `rii_formula` and a verbatim
  `coefficients` column. The NIKON J-FK5 test that pinned the old behaviour
  now pins the correct one.
- **Seven IR materials no longer carry n_d = 2.0 as manufacturer data.**
  Zemax writes n_d = 1.0 / V_d = 0 as a placeholder for materials opaque at
  587.6 nm (AgCl, CdTe, Si, ZBLA, ZBLAN, ZnSe, GASIR2). The value-range NM
  parser skipped the 1.0 and took the formula number "2" as n_d. NM records in
  the documented layout are now read by position and a placeholder stays
  missing.
- **refractiveindex.info formulas 1 and 2 keep their constant term.** The
  leading coefficient of `n² − 1 = C1 + Σ …` was read as a "temperature" and
  dropped, so 19 crystal pages with a non-zero C1 — GaAs Skauli and Kachare,
  Ge Icenogle, CaF₂/BaF₂/SrF₂/MgF₂ Li, SiO₂ Ghosh, Te Caldwell/Sherman, CdTe
  and ZnSe Marple, and three Amotchkina films — described the wrong material
  (Ge Icenogle by 1.22, CaF₂ Li by 0.147). 133 stored `n_at_reference` values
  are corrected. The earlier validation used Malitson CaF₂, whose C1 is 0.
- **Formulas 3–9 from refractiveindex.info are evaluated, not skipped.** Four
  crystal pages that carried only such a fit (Si Edwards, SiO₂ Nyakuchena,
  ZnS Debenham, YAG Hrabovsky) are now imported, and seven existing pages
  gain their fit (Si Chandler-Horowitz; CaF₂/BaF₂/SrF₂ Bosomworth far-IR).
- **IR catalog fits with no catalog n_d are verified against a measurement.**
  `glassmatch/reference_check.py` + `scripts/verify_ir_dispersion.py` compare
  each placeholder-n_d catalog fit with one room-temperature bulk
  refractiveindex.info page named in advance for that material (never the
  one that happens to agree), at ≤ 0.005 over ≥ 50% of the stated range. All
  eight checked — Si, Ge ×3, GaAs, CdTe, ZnSe, ZnS — agree to 0.0002–0.0044,
  and the result is written into the row's notes. Run against the
  pre-fix reference pages the same check rejected Ge and GaAs by 1.2 and 0.77.
- **Dispersion is never extrapolated.** The spectral plot and the Fresnel
  fallback evaluated fits from 0.3 to 2.5 µm regardless of the range the
  catalog states; they now stop at the fit's `LD` range and the Fresnel label
  says when it covers only part of the band. The Fresnel fallback also used
  only the first three Sellmeier terms.
- **Deep-UV and IR transmission samples are kept (+56 rows).** IT samples
  were accepted only inside 0.2–5 µm, which dropped NIKON NIFS/NICF and
  OHARA SK-1300 at 157–193 nm and Ge, KBr, KCl and GASIR beyond 5 µm. The
  window is now 0.1–50 µm; transmittances outside 0–1 (HOYA's −999
  placeholders, a 12.0 typo) are still rejected.
- **Catalog status is honoured: 1,156 discontinued glasses are `obsolete`.**
  The NM status field (2 = obsolete) was ignored, so every glass showed as
  standard and the "Hide obsolete glasses" toggle hid nothing.
- **Removed the hand-entered `CDGM-H-ZF52`.** Its n_d 1.80518 / V_d 25.43,
  credited to the CDGM catalog, are SCHOTT SF6's values; CDGM lists ZF52 at
  1.84666 / 23.83. The CDGM `.agf` rows (ZF52, H-ZF52A) remain. Five source
  records nothing referenced (`SCHOTT-BK7-DS`, `SCHOTT-CAT-2024`,
  `SUMITA-CAT`, `RIINFO-PUBLIC-DOMAIN`, `GLASSMATCH-CALC`) are gone, and the
  Data Sources tab no longer claims glass coefficients are refractiveindex.info
  mirrors.
- **Re-merging is reproducible.** `merge_refractiveindex.py` keyed crystal
  properties on an empty wavelength, so `wl_min_um`/`wl_max_um` accumulated
  686 identical duplicate rows; it now replaces a page's rows wholesale and keeps each
  page's original access date. Both merge scripts read floats round-trip and
  keep the CSVs sorted, and `merge_agf.py` runs the transmission
  quarantine and the IR reference check itself. CONTRIBUTING documented
  `merge_agf.py` flags that never existed.

- **Removed unreachable code in `glassmatch/importers/refractiveindex_yaml.py`.**
  Five lines after the importer's final `return` referenced undefined names
  (`coeffs`, `n`, `lam_um`, `first`) — dead, but exactly the kind of leftover
  that becomes a `NameError` the moment someone edits above it. Found by ruff
  (`F821`).
- **Removed a duplicate test definition in `tests/test_repo_layout.py`.**
  `test_the_guard_detects_a_missing_declaration` was defined twice in the
  same module, so only the second ever ran and the first was silently
  discarded, Python keeping the later binding. The two bodies were identical
  in assertions; the duplicate is gone (`F811`).
- **`glassmatch/spectra.py` section headers now describe the code under
  them.** The module's only banner promised "Manufacturer transmission rows"
  directly above `transmission_from_nk()`/`band_stats_nk()` — which read
  `spectral_nk.csv`, not `transmission.csv`. Each of the four sections
  (Sellmeier dispersion, Fresnel estimate, calculated-from-n/k, manufacturer
  rows) now carries a header saying what it actually computes.

- **`GlassDatabase.n_at()` no longer crashes whenever a crystal has no stored
  reference row at the requested wavelength.** The n/k interpolation branch
  built its points list with `list(zip(wavelengths, n_values, None))`; zipping
  with `None` raises `TypeError: 'NoneType' object is not iterable` before any
  interpolation happens, and `_interp` expects `(wavelength, n)` pairs and reads
  column 1. Because `app.py` called `n_at` from inside the candidate-matching
  loop and swallowed the error, an off-grid wavelength silently turned every
  chalcogenide crystal into a `n = unavailable` candidate: in the shipped data
  124 of the 141 tabulated-nk materials raised on *every* off-grid request,
  including the default d-line, and were scored as having no index at all
  rather than an interpolated one. `_interp` now returns the `(wavelength, n)`
  rows it is documented to take, so the value comes back labelled
  `"interpolated"`, and requests outside the tabulated window still return
  `(None, "unavailable")` instead of an invented number. Guarded by
  `tests/test_n_at_interpolation.py`, which pins an in-range value against a
  hand-computed linear interpolation, sweeps every material with tabulated n/k
  through `n_at` and asserts it never raises, and drives the matching table and
  the Glass Detail tab through `AppTest` at 700 nm to prove the UI path really
  consumes the fix. The first draft of the sweep passed against the unfixed
  code, because it only looked at the *label* — which `except TypeError` turns
  into `"unavailable"` — so it now asserts `n is not None` as well.
- **The spectral n/k index no longer drops samples when n and k are stored as
  separate rows at the same wavelength.** `_spectral_nk_index()` built a dict
  keyed on wavelength, so the second row at a wavelength overwrote the first:
  on `RII-SI-GREEN-1995` (a reference page that publishes n and k as two
  tables) 76 of 121 n-samples vanished, and the material looked tabulated only
  from 1.01 µm to 1.45 µm when it actually spans 0.25 µm to 1.45 µm. Both rows
  are now merged into one sample. Where two rows carry *different* values for
  the same quantity at the same wavelength — `RII-AL2O3-QUERRY` has two such
  samples, e.g. n = 5.5394 and 5.5073 at 2.9499 µm — an index can only serve
  one of them, so the first row wins **and the disagreement is reported**
  rather than absorbed: `validate_spectral_nk_frame()` is new in
  `glassmatch.validation`, and the Data quality report now has a
  "Spectral n/k flags" column. Guarded by `tests/test_spectral_nk_index.py`
  (8 tests, all of which fail against the previous index) and by
  `tests/test_validation.py`, which pins the exact set of conflicting samples
  so a re-import cannot quietly add another.

## [0.6.2] - 2026-09-28

### Fixed
- **`PyYAML` is now declared in `requirements.txt`.** It was never in the
  requirements, and it is not only an importer-time dependency:
  `GlassDatabase.n_at()` imports `refractiveindex_yaml` *inside the function* to
  interpolate crystal n, so a fresh clone raised `ModuleNotFoundError: No module
  named 'yaml'` the moment a user opened a crystal glass and asked for its index
  at a wavelength. The gap was invisible in development because the local venv
  had acquired PyYAML as a side effect of the screenshot-capture tooling -
  `pip show pyyaml` reported `Required-by:` (empty), i.e. a stray top-level
  install. CI caught it; a clean `git clone` + `pip install -r requirements.txt`
  reproduces it exactly.

### Added
- **Dependency guard** (`tests/test_repo_layout.py`): AST-walks the repository,
  builds the transitive import graph reachable from `app.py` — including
  function-local imports, which is how PyYAML hid — and asserts every
  third-party module reached is declared in `requirements*.txt`. The analysis
  is itself tested, because the first version of it could not fail: it skipped
  every token containing `=` (discarding all pinned requirements) and matched
  comment prose, since a bare `-` normalises to `""` and `""` is a substring of
  every string.

## [0.6.1] - 2026-09-28

### Added
- **`formula 2` dispersion fits are now evaluated** (16 more materials, 16 more
  crystal pages, 179 -> 195). Like `formula 1` the coefficient list is
  interleaved, but each C is already in um^2 and must **not** be squared.
  Pinned against N-BK7's published spectral-line indices, where squaring
  returns 1.50723 at the d-line instead of 1.51680.
- **`GlassDatabase.n_at()` no longer extrapolates a fit past the range its
  source declares.** A refractiveindex page states its own `wavelength_range`
  and the `.agf` catalogs carry their LD wavelength limits; a request outside
  that window now returns "unavailable". Concretely: Malitson's CaF2 fit
  answers 9.7 um (its stated limit) and declines 10 um, where the formula
  would otherwise have produced a perfectly smooth, entirely invented 1.2996.

### Changed
- `tests/test_refractiveindex.py` gains a module-scoped `db` fixture, matching
  `tests/test_crystals.py`, so the 2,705-material database is loaded once per
  module instead of once per test.

### Fixed
- The `0.6.0` changelog entry listed `formula 2` as unimplemented; it is not.

## [0.6.0] - 2026-09-27

### Added
- **Crystal materials** (179 pages, 17 compounds) via the refractiveindex.info
  database, which is public domain under **CC0 1.0** and therefore - unlike the
  manufacturer `.agf` catalogs - committed to the repository with the
  normalized rows derived from it. Covers the transmissive crystals and
  semiconductors that UV/mid-IR/far-IR systems are actually built from and
  that the glass catalogs omit entirely: CaF2, MgF2, BaF2, SrF2, LiF, LaF3,
  sapphire (Al2O3), fused silica / quartz (SiO2), spinel (MgAl2O4), YAG, ZnSe,
  ZnS, Ge, Si, CdTe, GaAs, Te.
- `data/normalized/spectral_nk.csv` - 135,347 tabulated optical-constant samples
  (wavelength, n, k) stored verbatim with per-row source. The largest table in
  the database.
- `n_at_reference` properties at the standard lines (0.4861 / 0.5876 / 0.6563 /
  1 / 2 / 3 / 4 / 5 / 8 / 10 / 12 um), each labelled `calculated` when it came
  from a dispersion fit and `interpolated` when it came from a table.
- `GlassDatabase.n_at(glass_id, wavelength_nm)` and `spectral_nk_for()`.
  Crystals have no n_d/V_d, so the Glass Detail page now offers a reference
  wavelength control and reports the basis of the number; where no source
  covers the wavelength it says so and extrapolates nothing.
- Spectral tab plots tabulated n(λ) verbatim for crystals, labelled as source
  measurements rather than fits.
- `scripts/fetch_refractiveindex.py` (pinned manifest with SHA-256 per file)
  and `scripts/merge_refractiveindex.py --dry-run`.
- 19 new tests.

### Fixed
- **A merge helper destroyed 19,904 property values.** Filtering with
  `old[~old[list_of_cols].astype(str).isin(keys)]` builds a boolean *DataFrame*,
  and `frame[boolean_frame]` selects **columns**, not rows. The result had no
  columns, so concatenating it left the correct row count with every value
  null. Caught by the existing provenance tests, recovered from git, and now
  covered by `test_upsert_preserves_existing_rows`.
- **Operator-precedence bug in the new `n_at` lookup.** `&` binds tighter than
  `<` in Python, so `a & b & (c - w).abs() < tol` parsed as
  `(a & b & (c - w).abs()) < tol` - comparing a boolean Series against a float -
  and matched 21,264 of 21,272 rows instead of one, returning NaN indices.
  Clauses are now parenthesised explicitly and `test_n_at_returns_exactly_one_
  reference_row` guards it.

### Notes
- The upstream `formula 1` coefficient layout is **`[T, B1, C1, B2, C2, ...]` -
  interleaved, with each C a resonance *wavelength* that must be squared.**
  Reading it as grouped B's then C's returns a smooth, plausible-looking curve
  that is simply not the material (CaF2 came out at 1.258 instead of 1.434).
  Verified against the published Malitson constants: the squared C values are
  0.00252643 / 0.01007833 / 1200.55597 and the fit returns n(587.6 nm) =
  1.43385 against a published 1.43376. Pinned by
  `test_rii_formula_is_interleaved_and_squares_c`.
- `tabulated n2` is **non-linear** index (~1e-20), not n squared; 88 such blocks
  are skipped rather than misread. `formula 4/5/7` (30 blocks) are not
  implemented - the equations are not in the data files, and guessing them
  would be fabrication, so those materials report no index rather than a
  wrong one.
- Every crystal row cites the specific paper it came from (e.g. CaF2
  n_d = 1.43385 <- Malitson, *Appl. Opt.* 2, 1103 (1963), DOI
  10.1364/AO.2.001103), carried through `sources.csv`.

## [0.5.0] - 2026-09-27

### Added
- **N-term Sellmeier support.** `sellmeier.csv` now carries `B1..B5` /
  `C1_um2..C5_um2` and `n_terms`. Previously only the first three (B, C) pairs
  were stored, so a genuine 4-term fit (NIKON NIFS-V) was silently truncated
  into a wrong 3-term curve. 2-, 3-, 4- and 5-term fits are all evaluated now.
- Manufacturer `GC` comments and any coefficients beyond the stored term limit
  are folded into the glass `description` instead of being collected and thrown
  away — **1,037 glasses regained their catalog comment**.
- `tests/test_dispersion_terms.py` (10 tests) covering term storage, the n_d
  gate, negative-C fits, and that surplus coefficients are recorded.

### Changed
- The dispersability gate is now stated in terms of what it measures: a `CD`
  row is dispersable **iff it reproduces the catalog n_d at 587.6 nm to within
  0.002**. Rows that fail are labelled
  `Non-dispersable (...) - archived, never evaluated` with the measured
  discrepancy in the label. 653 of 2,526 glasses are dispersable.
- An intermediate revision of this work added a second gate rejecting any term
  with `B <= 0` or `C <= 0`, on the theory that Sellmeier resonance terms are
  positive. **That was wrong and was reverted**: OHARA ships genuine 3-term
  fits with a negative C (S-BSL7 has `C2 = -1.18e-2 um^2`) that reproduce n_d to
  1e-5. The rule silently stripped dispersion from S-BSL7, S-FPL51/52/55,
  S-LAL14/18, S-PHM52/53 and the entire IR and polymer sets. The sign pattern is
  now recorded as an observation, never used as a verdict.

### Notes
- 1,853 glasses carry `CD` rows in a series/polynomial form rather than a
  Sellmeier fit. They are stored verbatim and never evaluated. Identifying those
  forms would need vendor formula documentation; guessing one would be
  fabrication, so GlassMatch reports them as unavailable instead.
- Seven IR materials (AgCl, CdTe, Silicon, ZbLA, ZbLAN, ZnSe, LightPath
  ECO550-E) have valid Sellmeier coefficients but a placeholder `n_d = 2.0` in
  their catalog, so the gate correctly refuses them. Their curves are available
  in the source catalogs.

## [0.4.0] - 2026-09-27

### Fixed
- **Density was being discarded for ~700 glasses that publish it.** The `.agf`
  `ED` record carries CTE(-30/+70), CTE(20/+300), density and dPgF, and the
  importer gated *density* behind the two CTE fields:

  ```python
  if 0 < nums[0] < 30 and 0 < nums[1] < 30 and 1.5 <= nums[2] <= 9.0:
      # stored cte AND density together
  ```

  A vendor that leaves a CTE slot at `0.0` (meaning "not published") therefore
  lost its density as well. CDGM (`ED 0.000000 8.200000 2.300000 ...`), HIKARI
  and NIKON (`... 0.000000 4.970000 ...`) all lost valid measurements this way,
  while their *other* CTE slot was often populated - which is why density and
  CTE coverage had been suspiciously identical at 989 glasses each. Each field
  is now gated on its own, so a missing CTE is reported missing instead of
  costing an unrelated measurement.
- **Density plausibility is now judged per material class.** A single global
  range was wrong in both directions: it rejected real polymer densities
  (TOPAS 1.02, ZEON 0.95, ARTOn 1.08) as "not glass", while the importer
  allowed up to 9.0 where the validator stopped at 8.0, so a value could be
  imported and then flagged. `DENSITY_RANGES_BY_CLASS` in `validation.py` is
  the single source of truth shared by importer and validator.
- **Removed dead, mislabelled TD parser.** `_td_block` mapped the Zemax `TD`
  record to `cte`/`tg`/`k_thermal`, which is wrong — `TD` is a thermal dn/dT
  polynomial, and both its CTE labels pointed at the *same* `cte` key, so it
  could have written two CTE rows for one glass. It was never called: the live
  dispatch path already records `TD` as "not parsed". Deleted rather than
  repaired, since inventing a mapping for an unverified polynomial is exactly
  what this project must not do.

### Added
- **`cte_20_300` property** (1,174 glasses, 46.5%). CTE(20/+300 C) is a
  distinct quantity from CTE(-30/+70 C) and is now stored separately rather
  than dropped or collapsed into `cte`. Vendors publish one or the other, not
  both, which is why coverage differs.
- **Orphan `glass_id` check** in the Data Quality report. Property rows
  pointing at a glass absent from `glasses.csv` are invisible in the UI — no
  glass page exists to surface them — so they are now counted and listed
  alongside the existing orphan-`source_id` check. Verified 0 today.
- `tests/test_agf_ed_fields.py` (14 tests) locks in the per-field gating: the
  exact CDGM/HIKARI/NIKON record shapes, per-class density acceptance, and that
  a glass never gets two `cte` rows.

### Changed
- **Data coverage after re-importing all 17 catalogs:**

  | property | before | after | coverage |
  |---|---|---|---|
  | density | 989 | **2,261** | 39.2% → 89.5% |
  | cte | 989 | **2,068** | 39.2% → 81.9% |
  | cte_20_300 | — | 1,174 | 46.5% |

- **Equivalency candidates are better founded.** 715 glasses (NIKON, HIKARI,
  CDGM, LZOS) previously had no density or CTE to compare, so pairs qualified on
  n_d/V_d alone. Density is now actually tested for them: 2,287 candidate
  pairs share all four properties, and N-BK7's top matches (OHARA BSL7Y,
  HIKARI J-BK7, NIKON J-BK7, CDGM H-K9L) now carry real Δdensity/ΔCTE
  deltas instead of blanks. Total pairs move 7,232 → 5,828: fewer, but every
  one is supported by more evidence.
- All data-quality checks still report 0 flags, including the new orphan-glass
  check and the widened density rule.

## [0.3.3] - 2026-09-25

### Fixed
- **Displayed transmission carried binary-float noise.** The Glass Detail
  caption rendered `98.49999999999999%`, because a band mean of binary floats
  was interpolated straight into an f-string. Percentages are now rounded to
  one decimal where they are produced, so the results table, the detail caption
  and the CSV/JSON exports can no longer disagree. Covered by
  `tests/test_display_rounding.py`, which first reproduces the noise and then
  asserts the rounded value, checks that provenance labels are unaffected, and
  checks that a mode which cannot be satisfied still reports missing rather
  than a rounded zero.

### Changed
- **Transmission quality report: 114 flags to 0.** All were byte-identical
  duplicate rows (same glass, wavelength, thickness *and* value), so collapsing
  them loses no information. Deduplication now happens in the importer and is
  recorded per source in `data/normalized/transmission_dedup.csv`. The two
  mechanisms stay deliberately separate: dedupe removes rows that say the
  *same* thing twice, while conflict quarantine keeps rows that *disagree* and
  records the disagreement for review.
- Screenshots regenerated against the current UI, including a fifth shot of the
  equivalency finder. `scripts/capture_screenshots.py` gained per-shot scroll
  anchors and a taller viewport, so each frame shows real ranked results rather
  than a section header. Reviewing those frames is what exposed the float-noise
  bug above.

### Added
- `.gitattributes` normalising line endings in the repository (LF) while
  checking out `.bat` launchers as CRLF, so Windows/macOS/Linux checkouts do not
  produce whole-file diffs or disagree about line endings.

## [0.3.2] - 2026-09-25

### Fixed
- **CI was failing on every run** (`Interrupted: 12 errors during collection`,
  exit code 2) while passing on Windows. Two independent causes, both fixed:
  1. `tests/fixtures/demo.agf` was never committed: a blanket `*.agf` rule in
     `.gitignore`, added to keep redistribution-limited manufacturer catalogs
     out of the repo, also excluded the synthetic test fixture the suite
     depends on. The rule is now scoped to `data/manufacturers/**`, and the
     fixture is tracked.
  2. `import glassmatch` only resolved when the invocation directory happened
     to be the repo root. The `pytest` console script does not add the current
     directory to `sys.path` (unlike `python -m pytest`), so on Linux CI every
     test module failed to import. `pytest.ini` now pins rootdir and sets
     `pythonpath = .`, and CI runs `python -m pytest`.
- Smoke-test timeout raised 180 s -> 300 s to match the app's real startup cost
  on a cold runner cache.

### Added
- `tests/test_repo_layout.py`: guards against this class of failure - asserts
  required fixtures and committed data files exist, checks the fixture is a
  small synthetic catalog with documented provenance, and fails if any
  manufacturer catalog is tracked outside `tests/fixtures/`.
- CI step enforcing the redistribution policy: no `.agf` outside
  `tests/fixtures/` may be committed.

## [0.3.1] - 2026-09-25

### Added
- `find_transmission_conflicts()` / `split_transmission_conflicts()` in
  `glassmatch/validation.py`: the single source of truth for detecting samples
  where one (glass, wavelength, thickness) key carries more than one value.
- `data/normalized/transmission_conflicts.csv`: quarantine ledger holding all
  60 conflicting keys with **both** values, the spread, the source id and the
  reason. No value is chosen or discarded.
- `scripts/clean_transmission.py` (with `--dry-run`) migrates the shipped data.
- Data Sources tab: "Quarantined transmission samples" metric and table. The
  report also re-derives conflicts from the live table, so a user import that
  reintroduces one can never hide behind a clean ledger.

### Changed
- The `.agf` importer now quarantines conflicting samples at import instead of
  writing them to the database, and emits an issue per quarantined key.
- `transmission.csv`: 64,033 -> 63,913 rows. Transmission quality flags in the
  UI: 234 -> 114.

### Fixed
- Conflict counting renamed its aggregate before the key merge; it previously
  collided with the value column and raised `KeyError: '_v'`.
- The quarantine mask uses tuple keys instead of a merge/indicator round-trip,
  which broke on frames with a duplicated index.

## [0.3.0] - 2026-09-25

### Added
- `glassmatch/equivalency.py`: cross-manufacturer substitution finder. Computes
  candidate pairs from n_d, V_d, density, CTE and T_g, with a k-d tree over
  gate-scaled (n_d, V_d) coordinates so the search stays local as the catalog
  grows. ~7,200 candidate pairs across the committed 2,526-glass database.
- Database explorer: "Equivalency candidates" section with live tolerance
  sliders (|Δn_d|, |ΔV_d|, |Δdensity|), pair counts, CSV export, and a filter
  for pairs already present in `equivalents.csv`.
- Glass detail: "Cross-manufacturer substitutions" showing curated pairs
  (source-backed) and computed candidates side by side, each individually
  labelled.

### Integrity
- Candidates are **never merged** into the database and are always labelled
  `unverified`. Curated pairs in `equivalents.csv` are tagged `curated` and are
  never overwritten or mutated by the engine. Every candidate row carries the
  deltas and the count of properties actually compared.

### Fixed
- Pair de-duplication now normalizes pair orientation instead of filtering on
  `glass_id_a < glass_id_b`, which silently discarded every pair whose catalog
  order disagreed with alphabetical order (N-BK7 had 20 qualifying candidates
  and showed none).
- The per-glass candidate cap is rank-based rather than slot-count based, so a
  crowded glass can no longer consume every slot and starve quieter glasses of
  their best match.
- 19 new tests covering gating, orientation, delta signs, missing data,
  determinism, cap behaviour and curated/candidate separation.

## [0.2.0] - 2026-09-24

### Added
- GitHub Actions CI: pytest on Python 3.11 + 3.12, plus an app-import smoke test
  (`AppTest`) that boots `app.py` and asserts zero exceptions.
- Issue templates (bug report, data contribution) and a PR template with a data
  integrity checklist.
- `CHANGELOG.md` and a version string in the app header
  (`GlassMatch v0.2.0 | N glasses | N manufacturers | N sources`).
- `CONTRIBUTING.md`: the full add-a-manufacturer / add-a-glass workflow.

### Fixed
- `start.bat`: a half-built `.venv` (corrupted pip, e.g. after a OneDrive sync
  interrupted creation) caused an unrecoverable "dependency install failed". The
  launcher now health-checks pip and recreates the environment automatically.
- `start.bat`: prefer Python 3.12/3.11 over the 3.x fallback (which resolved to
  3.14, not yet supported by Streamlit), and pass `--seed` to `uv venv` so
  uv-created environments actually contain pip.

## [0.1.0] - 2026-09-23

Initial public release.

### Data
- 2,526 glasses across 17 manufacturers, 25 traceable sources.
- SCHOTT `.agf` bulk import (June 2025 catalog) and OHARA (May 2026 catalog)
  from official manufacturer downloads; the remaining catalogs from a
  third-party Zemax mirror, individually labelled as mirror data of
  unverified vintage.
- 64k transmission samples, Sellmeier/Buchdahl coefficient archive, user-import
  template.

### Application
- Streamlit UI: matching, glass detail with provenance, spectral analysis,
  comparison, database explorer, data sources + quality report, import/export.
- Transparent, weight-normalized compatibility scoring with per-property
  sub-scores and explicit missing-data handling.
- Mode-aware transmission (average / minimum / entire range) evaluated against
  manufacturer internal-transmittance rows, with calculated Fresnel fallback.
- IR material mode: Abbe weighting redistributed for materials where V_d is
  not meaningful.
- Non-Sellmeier gating: only verified Sellmeier-1 rows are ever evaluated into
  dispersion curves; polynomial and legacy forms are archived, never guessed.
- Data quality report: range, duplicate, transmission-conflict and
  orphan-source checks surfaced in the UI (flagged, never silently corrected).

### Tooling
- `.agf` importer (UTF-8/UTF-16, multi-line polynomial records, nd-vs-Sellmeier
  cross-check), generic CSV importer, `scripts/merge_agf.py` (idempotent),
  `scripts/capture_screenshots.py`.
- 45 automated tests.
