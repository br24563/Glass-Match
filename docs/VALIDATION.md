# How GlassMatch's data is validated

GlassMatch only draws a dispersion curve, reports an index or ranks a glass on
data that has passed the checks below. Each check is reproducible from the
repository: the scripts named here regenerate the numbers, and the tests named
here pin them in CI.

All indices are the manufacturers' **nominal catalog values** at their stated
reference temperature (20-25 °C). A delivered melt differs from them within
the maker's tolerance class (typically ±2-5×10⁻⁴ in n_d for standard grades);
use melt data for final design.

## 1. Every fit reproduces its catalog n_d and V_d

Each `.agf` CD record is evaluated in the dispersion formula its NM record
names (all 13 Zemax formulas; `glassmatch.spectra.zemax_n`). A fit is
accepted only if it reproduces the catalog n_d within 2×10⁻⁴ **and** V_d
within 0.5. Across the shipped catalogs the worst accepted residuals are
3.8×10⁻⁵ and 0.23; everything else is archived and never evaluated. Every
stored n_d / V_d equals the value in its source file, with one documented
exception: where the maker's own data workbook contradicts its `.agf` and the
glass's dispersion fit independently reproduces the workbook value, the
`.agf` value is a typo and the workbook's is stored (with the `.agf` value in
the notes). Three glasses: CDGM H-TK9 (`.agf` 1.587166 / 75.90, workbook and
fit 1.62075 / 60.3), HOYA MC-TAF115 (1.777047 vs 1.77047) and HOYA MC-FAD61
(1.65494 vs 1.65451). Rounding-level V_d differences are never touched.
*Pinned by* `tests/test_formula_audit.py`, `tests/test_property_columns.py`.

## 2. Fits agree with the makers' own datasheets at every printed line

The makers' Excel data workbooks tabulate the catalog index at 15-20 spectral
lines from the i line (365 nm) to 2.3 µm, independently of the `.agf`
coefficients. `glassmatch.datasheet_check` evaluates each verified fit at
every line inside its stated range and compares. The workbooks print 5 or 6
decimals, so agreement to a few 10⁻⁶ is the expected result; the largest
differences sit at the UV end of a fit's range, where fits are least
constrained.

<!-- crosscheck:begin -->

Generated 2026-11-02 by `scripts/validate_against_datasheets.py`.

| Datasheet | Maker | Glasses | Lines per glass | Within 2e-05 | Median max \|Δn\| | Worst \|Δn\| |
|---|---|---|---|---|---|---|
| CDGM-XLSX-2026-09 | CDGM | 336 | 17 | 323 | 1.1e-06 | 4.8e-05 |
| HOYA-XLSX-2026-04-01-MIRROR | HOYA | 238 | 17 | 238 | 4.8e-06 | 7.0e-06 |
| OHARA-L-XLSX-2025-03-12 | OHARA | 17 | 20 | 17 | 4.9e-06 | 5.4e-06 |
| OHARA-SPECIAL-XLSX-2025-03-12 | OHARA | 14 | 20 | 14 | 5.0e-06 | 5.5e-06 |
| OHARA-XLSX-2026-04-02 | OHARA | 130 | 20 | 130 | 4.9e-06 | 6.8e-06 |
| SCHOTT-XLSX-2025-11-13 | SCHOTT | 156 | 18 | 140 | 4.9e-06 | 3.8e-05 |

**891 glass/datasheet pairs, 862 (96.7%) within 2e-05 at every line; worst 4.8e-05.**

<!-- crosscheck:end -->

The per-glass residuals are in
[`docs/validation/datasheet_crosscheck.csv`](validation/datasheet_crosscheck.csv)
(residuals only - no manufacturer values). A fixed sample of the catalog
values themselves, a few glasses per workbook plus each workbook's worst case,
is committed as `data/validation/reference_indices.csv`.
*Regenerate with* `python scripts/validate_against_datasheets.py` (needs the
staged workbooks). *Pinned by* `tests/test_datasheet_validation.py`.

HIKARI's fits come from the HIKARI workbook itself and are checked at import
against the same workbook's index at 21 wavelengths (worst 4.8×10⁻⁶) - a
consistency check, not an independent one. SUMITA publishes no index table,
so SUMITA fits rest on check 1 alone.

## 3. IR materials with no catalog n_d

Zemax writes n_d = 1.0 for materials opaque in the visible (Si, Ge, GaAs,
CdTe, ZnSe, ZnS). Their fits are compared with one room-temperature bulk
measurement per material from refractiveindex.info, named in advance in
`glassmatch/reference_check.py`, at ≤ 0.005 over at least half the fit's
range; all eight agree within 0.0002-0.0044.
*Pinned by* `tests/test_formula_audit.py`.

## 4. dn/dT

dn/dT is computed from the `.agf` TD coefficients with the SCHOTT formula
(`glassmatch.spectra.dn_dt_abs`). Against HIKARI's own catalog figures the
values computed from Nikon's 2019 TD coefficients agree for 139 of 141 glasses
(median difference 0.026×10⁻⁶/K); the other two have a mis-printed D0 in the
source file and are not used.
*Pinned by* `tests/test_thermal_and_catalog_data.py`.

SCHOTT's data workbook also tabulates absolute dn/dT at the e and g lines and
1060 nm (+20/+40 °C). Computed from the same glasses' `.agf` TD coefficients,
all 461 values agree within 0.1×10⁻⁶/K (median 0.03; SCHOTT prints one
decimal).
*Pinned by* `tests/test_property_columns.py`.

## 5. Transmission

Internal transmittance is compared at one sample thickness, converted from
each catalog's listed thickness by Beer-Lambert, and labelled as scaled.
Duplicate samples that disagree are quarantined in
`data/normalized/transmission_conflicts.csv` with both values, never
resolved by picking one.

**Placeholder blocks are not data.** A Zemax catalog with no transmittance for
a glass still writes an IT block whose every sample is exactly 1.0 (14 default
wavelengths 0.334-1.06 um at 25 mm, or 0.29 um upwards at 10 mm in Nikon's
file). Read as measurements they claimed 100 % internal transmittance - for
germanium and silicon at 0.4 um. Such blocks are dropped at import and
reported: 293 glasses (148 HOYA, 61 OHARA, 44 INFRARED mirror, 20 HIKARI,
14 Corning, 3 LightPath, 2 RPO, SCHOTT B270), 48 of them not obsolete, now show
transmission as missing. Blocks that mix 1.0 with other values are measured
data and kept. *Pinned by* `tests/test_agf.py`.

**One basis per question.** Makers list *internal* transmittance; a figure
from tabulated n and k can be internal (exp(−4πkd/λ)) or that of an
*uncoated blank*. Until 0.9.2 the n/k figure included the reflection at both
surfaces and was ranked against makers' internal values: over 3-5 µm at
10 mm, SCHOTT IRG26 read 98.2 % and silicon 48.9 %, though silicon absorbs
nothing there. Every value is now in the basis asked for (internal by
default). The uncoated figure is T = (1−R)²τ / (1−R²τ²), the incoherent sum
of the reflections between the faces: 2n/(n²+1) for a clear blank, which
reproduces the makers' reflection factor (N-BK7, d line: 0.919) and the
familiar 54 % of uncoated silicon and 47 % of germanium. The earlier
(1−R)² gave germanium 41 % - below what it passes, so not the upper bound it
was shown as. For a maker's samples the reflection is applied with the index
from the verified fit at every sample, or not at all.
*Pinned by* `tests/test_refractiveindex.py`,
`tests/test_transmission_precedence.py`.

**A model's k is not a measured absorption.** 14 refractiveindex.info pages
are tables calculated from a published parametric model (the page links its
calculation script): dielectric-function models fitted above the band gap
(Adachi, Rakić, Ozaki) or to the phonon bands (Kaiser). In the transparent
window their k is the fit's tail - 1e-3 for GaAs at 4 µm, some four orders
above bulk GaAs - and turned into transmission it made 10 mm of GaAs and InP
opaque over 3-5 µm. These pages carry `measurement_form = model` and give no
transmission value; n is unaffected. *Pinned by*
`tests/test_refractiveindex.py`.

A glass with no measured transmittance and no tabulated n/k has only the
uncoated Fresnel reflection loss from its dispersion fit. That ignores
absorption, so it is an upper bound, not a transmittance - over 9-10 µm it
gave LiF 99 % and CaF₂ 96 %, both absorbing there - and it is never used as
a transmission value: the glass is missing, with the bound in its basis
(60 glasses over 400-700 nm, 22 over 9-10 µm).
*Pinned by* `tests/test_transmission_modes.py`,
`tests/test_transmission_conflicts.py`.

## 6. Thermal and mechanical properties

Units are taken from the workbooks' own headers or description sheets, and
the importer refuses a workbook whose unit text changes. Where a workbook
gives Young's modulus, shear modulus and Poisson's ratio, E = 2G(1 + ν) is
checked on every row.
*Pinned by* `tests/test_maker_xlsx.py`.

## 7. Derived figures

Columns marked "(calculated)" (`glassmatch/derived.py`) are computed from the
data above, never extrapolated: dispersion figures only inside a fit's stated
range, transmission figures only between listed samples. Checks:

* **UV edge.** The wavelength where internal transmittance reaches 80 % and
  5 % at 10 mm, interpolated from the IT samples, against the makers'
  published *internal* colour codes (HOYA λτ80/λτ5, OHARA λ0.80/λ0.05, HIKARI
  internal CC): 518 glasses, median difference 0.3 nm, 99 % within 5 nm.
  (Most published colour codes - λ80/λ5 - are total transmittance including
  surface reflection, a different quantity, and are stored separately.)
* **Line indices and partial dispersion.** N-BK7: n_e 1.51872, V_e 63.96,
  P_g,F 0.5349, ΔP_g,F −0.0009 - SCHOTT's catalog values.
* **Group-velocity dispersion.** At 800 nm: N-BK7 44.65 fs²/mm, group index
  1.5266; fused silica 36.16 fs²/mm - the standard reference values.
* **Thermo-mechanical figures** (athermal γ = (dn/dT)/(n−1) − α in air with
  relative and in vacuum with absolute dn/dT, thermal-shock
  FOM k(1−ν)/(αE), specific stiffness E/ρ) are arithmetic on stored values;
  their tests check the formulas against hand-computed N-BK7 figures.

*Pinned by* `tests/test_property_columns.py`.

## 8. n(λ, T, p): the dn/dT model against the makers' measured tables

Every maker with a data workbook also tabulates the dn/dT it measured, per
line and per 20 K interval: 116,639 values for 1,031 glasses
(`dn_dt_measured.csv`, `scripts/merge_dndt.py`; SCHOTT, HOYA and HIKARI
relative and absolute, OHARA and CDGM relative). `scripts/validate_dndt.py`
evaluates the SCHOTT dn/dT model from each glass's own TD record over the
same interval - absolute, or relative to air via the Edlén air index - and
compares, for every value inside the model's stated validity (−100 … +140 °C,
365 … 1014 nm). The makers print one decimal, so ±0.05×10⁻⁶/K is agreement
to the printed precision.

| Source | basis | glasses | values | within 0.05 | within 0.2 | median | p95 | max |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| SCHOTT 2025-11-13 | absolute | 154 | 921 | 99.2 % | 99.8 % | 0.025 | 0.048 | 1.47 |
| SCHOTT 2025-11-13 | relative | 154 | 921 | 99.2 % | 100 % | 0.026 | 0.048 | 0.06 |
| OHARA 2026-04-02 (S) | relative | 130 | 14,300 | 74.2 % | 100 % | 0.029 | 0.080 | 0.16 |
| OHARA 2025-03-12 (L) | relative | 17 | 1,870 | 74.7 % | 100 % | 0.030 | 0.080 | 0.12 |
| OHARA 2025-03-12 (special) | relative | 14 | 588 | 81.5 % | 100 % | 0.027 | 0.075 | 0.16 |
| HOYA 2026-04-01 | absolute | 236 | 14,436 | 91.2 % | 95.3 % | 0.027 | 0.182 | 2.97 |
| HOYA 2026-04-01 | relative | 236 | 14,436 | 87.7 % | 95.3 % | 0.027 | 0.173 | 3.05 |
| CDGM 2026-09 | relative | 318 | 17,112 | 39.0 % | 90.6 % | 0.067 | 0.264 | 3.90 |

(differences in 10⁻⁶/K.) That SCHOTT's own tables are reproduced to the
printed digit, in both bases, checks the implementation of the model and of
the air index together. HIKARI's measured glasses have no TD record in the
current workbook, so there is nothing to compare; HIKARI tabulates both bases,
and converting one into the other with the air model reproduces it
(`tests/test_thermal.py`).

The large differences are real disagreements between a maker's TD
coefficients and its own table, concentrated in a few glasses (CDGM ZF50,
ZF10 and F13 below −20 °C; HOYA NBFD13 at the h line above 80 °C). GlassMatch
does not choose between them silently: n(λ, T) uses the model inside its
validity and adds a note whenever the maker's table over the same span
differs by more than 0.5×10⁻⁶/K.

How n(λ, T, p) is formed and what it refuses is in `glassmatch/thermal.py`:
the catalog index (relative, at the TD record's T0) → absolute via the air
index → the model's Δn, or the maker's table summed over its intervals when
the model is out of range (e.g. OHARA at 1550 nm) → relative to air at T and
p. Nothing is extrapolated: no index below −100 °C (cryogenic data is not
in the database), none at a wavelength neither source covers, and no absolute
n(T) for the 162 measured-only glasses whose catalogs do not state their
reference temperature (their dn/dT, and so their thermal focus shift, is
given).
*Pinned by* `tests/test_thermal.py`, `tests/test_dndt_import.py`.

### Crystals measured at several temperatures (cryogenic use)

Some literature pages are one author's measurement of a crystal at several
stated temperatures: Si (Franta 10-500 K, Li 100-750 K), Ge (Li 100-550 K),
CdTe (DeBell 20-300 K), BaF2 / CaF2 / SrF2 (Bosomworth 5-300 K) and others. For
a page of such a series, n(lambda, T) is the measured index at a measured
temperature and linear in T between the two bracketing measurements - never
beyond the coldest or warmest one, and never from thin-film series. The
index is as the source publishes it (cryostat measurements are normally in
vacuum; the basis is not converted). Checks (`tests/test_cryo.py`): Ge at
10 um gives dn/dT ~4.06e-4/K near room temperature (literature ~3.96e-4/K);
silicon's dn/dT falls on cooling, 1.30e-4/K at -100/-50 C against ~1.6e-4/K at
room temperature. This is the only cryogenic data GlassMatch holds; catalog
glasses still stop at -100 C (the dn/dT model's stated range).

## 9. Paraxial lens engine

`glassmatch/lens.py` traces a y-nu marginal ray. It is checked against closed
forms, not against itself (`tests/test_lens.py`):

* thick singlet: EFL, BFL and Petzval sum equal the lensmaker's equation to
  1e-12 (relative);
* thin cemented achromat designed from the catalog V_d: EFL exactly as
  designed, F−C focus difference below 1e-10 mm, and the d- and g-line
  secondary spectrum equal to the exact thin-lens values (the first-order
  formula −f (P₁−P₂)/(V₁−V₂) agrees to 3×10⁻⁵ mm);
* thin singlet heated 20 → 60 °C: EFL change and focus shift against the
  mount equal f(T) = f₀(1+αΔT)(n−1)/(n−1+Δn);
* the same design read from JSON, Zemax .zmx (UTF-16) and CODE V .seq in
  radius and curvature modes gives identical results.

Replacement (`tests/test_lens_replace.py`):

* element-power mode holds the replaced element's own paraxial power to
  1e-12 (relative); for an element in air its shape factor
  (c₁ + c₂)/(c₁ − c₂) is unchanged to 1e-12, and for a cemented element the
  shared surface is untouched; an element cemented on both sides is left
  as it is and says why;
* on the illustrative triplet, element mode disturbs the downstream ray
  heights no more than keeping the curvatures for >90 % of candidates;
* writing a modified design back into its .zmx (UTF-16) or .seq (radius and
  curvature modes) changes exactly the glass line, the re-solved curvature
  line and, for a new catalog, the GCAT line; reading it back gives the
  same EFL, BFL and colour to 1e-12.

It is a **first-order screen**: no aberrations beyond first order, no
tolerancing. Replacement rankings say so wherever they are shown.

## 11. IR bands: dispersion and the data behind it

**V and P for any band** (`glassmatch/band.py`): for a triad (short, mid,
long), V = (n_mid − 1)/(n_short − n_long) and P = (n_mid − n_long)/(n_short −
n_long), from verified fits or tabulated n inside their stated range. The
visible triad (F, d, C) reproduces catalog V_d to a median 4×10⁻⁷ over 2,683
glasses. In the LWIR (8/10/12 µm): ZnSe 57.8, ZnS 22.9, GaAs 103–106, Ge
785–1007 and Si ~1900, the usual published values. Left out rather than
guessed:

* thin-film pages (their constants are not the bulk material's);
* n ≤ 1 or n not falling across the triad - an absorption band (sapphire's
  reststrahlen band at 8–12 µm gave n = 0.89 and a negative V);
* tabulated n too coarse for the band: the difference n_short − n_long must
  span ≥ 100 steps of the table's printed precision and ≥ 1×10⁻⁴ - a silicon
  page printed to four decimals gave P = 5/12 exactly, and one noisy page
  V = 527,260.

**Chalcogenide fits verified against the maker** (`scripts/verify_ir_dispersion.py`):
CDGM's HWS glasses have no catalog n_d, so their Herzberger fits were archived.
CDGM's data workbook tabulates their n at 2–14 µm (sheet "infrared glass",
four decimals). All 11 fits reproduce every tabulated value within 2×10⁻⁴
(worst 1.6×10⁻⁴) and are now verified, valid over the tabulated span only.
Independently, CDGM's printed ν10.6 = (n10.6 − 1)/(n8 − n12.5) is reproduced
by the band V over the same triad within 0.3–1 % (HWS2 86.65 vs 86.65, HWS6
138.74 vs 138.77) - the spread a 2×10⁻⁴ index tolerance implies over a
denominator of ~0.017.

**SCHOTT IRG glasses** (official `SCHOTT_IRG_ZEMAX_July_2018.AGF`, the file
SCHOTT's IR downloads page links): IRG 22-27 with internal transmittance at
10 mm (178 samples). The .agf gives no catalog n_d, so its fits are checked
against the refractive-index tables of SCHOTT's IRG datasheets (n at 22 C,
0.6-12 um, four decimals; extracted by `scripts/extract_schott_irg.py` to
`data/validation/schott_irg_datasheets.csv`). IRG 22, 24 and 25 reproduce
every tabulated value within 2e-4 (worst 1.9e-4) and are verified. IRG 26
misses by 2.1e-4 and IRG 27 by 3e-3 - the IRG 27 datasheet is the September
2018 edition, newer than the July 2018 .agf - so both stay archived; IRG 23
has no datasheet. Their transmission data are used either way. The .agf's TD
constants reproduce the datasheets' dn/dT at 22 C within 0.07e-6/K (IRG 22:
0.63e-6/K).

**IR temperature behaviour.** CDGM's IR sheet tabulates relative dn/dT of the
HWS glasses as means over -40...80 C (or -20...80 C) at 4/5, 8 and 12/14 um -
29 values, now in `dn_dt_measured.csv` (the importer's sanity cap was raised
from 100 to 1000e-6/K: HWS9 is 181, germanium ~400). They give the HWS glasses
n(lambda, T), dn/dT and thermal focus shift at IR wavelengths, interpolated
linearly between the tabulated lines and never outside the interval. SCHOTT's
IRG datasheets give dn/dT only at 22 C - a point, not an interval - so the IRG
glasses still give no n(T) at IR wavelengths rather than stretch it over a span.
In band mode the pair finder's gamma uses that band-centre dn/dT and the
catalog CTE; materials missing either are left out of the athermal ranking.

**Lens analysis in any band.** The paraxial engine traces at a design band's
wavelengths (e.g. 8 / 10 / 12 um: primary 10 um, axial colour 8-12 um) as well
as at the visible F / d / C / g lines; `tests/test_ir_thermal.py` checks the
band trace equals the explicit-wavelength trace. Replacement candidates in a
band are windowed on that band's n and V (V relative, +-25 % by default) and
leave out cryogenic crystal pages and single rays of birefringent crystals.

**Pairs in a band**: the pair finder in band mode never pairs two pages of
one crystal (other author, temperature or ray), leaves out o-/e-ray pages,
and by default keeps only room-temperature measurements and materials meeting
the sidebar transmission requirement.

**Absorption from literature k needs the precision to show it.** A
transmission figure computed from tabulated k is given only when the table's
printed precision resolves the absorption over the chosen thickness: half a
step of the last printed digit may change the transmission by at most 10 %.
KCl's Querry page prints k = 0.005 at 10 µm - a reflectance measurement's
floor, implying an opaque 10 mm blank of a crystal that transmits to 20 µm;
the rule refuses it (and NaCl / CsI / CsBr from the same report, whose
"k = 0.000" cannot show transparency either). Model-generated k (oscillator
fits, many digits) is not caught by a precision test and stays labelled as
literature; in transparent windows such k is often far too high (BaF₂
"Kaiser" gives 0.2 % at 8–12 µm), so manufacturer transmission curves remain
the data to judge a window by.

**Added 2026-11-06** (refractiveindex.info, CC0): KBr, KCl, NaCl, CsBr, CsI,
AgCl, AgBr, diamond (CVD and natural pages only - the book's graphite,
graphene and nanotube pages are excluded), GaP, InP, As₂S₃ glass (not the
crystalline mineral), MgO, Y₂O₃ - 33 pages, mostly index data. Also fixed: the
Al₂O₃ "Querry" page is an "oxidized Al mirror" (a surface layer), now
classified as a film rather than as bulk sapphire.

**Still missing**: resolvable absorption data at 8–12 µm for the crystals
Ge, ZnSe, ZnS, CdTe and the alkali halides (the chalcogenide glasses now have
manufacturer curves from CDGM and SCHOTT). Their index data are verified, but a transmission
search in the LWIR shows them only from the unverified IR mirror
(*Include unverified mirrors*), so with defaults it returns the CDGM
chalcogenides (manufacturer curves), As₂S₃ glass, Si, GaAs and CVD diamond
(literature k).

## 10. Principle audit (2026-11-06)

Every computed value was swept for hidden extrapolation, mixed bases and
unlabelled calculation. Found and fixed:

| Finding | Effect before | Now |
|---|---|---|
| Athermal γ used **absolute** dn/dT | A lens in air needs relative dn/dT; γ was ~2–3×10⁻⁶/K off, the size of the residuals the pair finder ranks | `athermal_gamma_air` (relative, the default) and `athermal_gamma_vacuum`; pair finder has an air / vacuum choice. Relative d-line dn/dT is converted from the absolute value with the Edlén air index (reproduces HIKARI's own relative figures, e.g. J-BAK1 3.07 vs 3.1) |
| Thermal focus extrapolated the −30/+70 °C catalog CTE linearly | Mount / glass expansion outside the measured range, only noted | Refused by default; `--allow-cte-extrapolation` / app checkbox gives an estimate marked EXTRAPOLATED |
| Band statistics from samples that don't span the band | One sample at 1.06 µm was "the average over 0.7–1.4 µm" (436 glasses; 127 more under 50 % span) | Average and Minimum need ≥ 2 samples spanning ≥ 50 % of the band, else missing with the reason; the label states the span |
| Tabulated-n/k "Entire range" with too little coverage returned the **mean** | A claim about the whole band from partial data | Refused, as the manufacturer branch already did |
| Range filters on maker-specific classes (chemical resistance, abrasion, grindability) across makers | Different tests and scales compared as one number | A filter on these names one maker and keeps only that maker's glasses (`--where acid_resistance@OHARA=1:2`) |
| Crystal pages named by author ("Malitson", "Li-100K") | Material not visible; a 5 K or 186 °C measurement, a thin film, or one ray of a birefringent crystal looked like an ordinary room-temperature material | Material first, then author, o-/e-ray, measurement temperature and film (`Al2O3 (Malitson, o-ray)`, `Si (Li, 100 K)`); `optic_axis` column; birefringent rows are explained in the app |
| Derived-data cache keyed to data and package version only | A calculation fix kept serving tables the old code had computed until the next release | The key includes a content hash of the code |

Conventions, stated so they can be checked:

* **dn/dT tables** are interval means (SCHOTT says so; our model reproduces
  its tables that way). Summing mean × width is exact over whole intervals;
  only a span that starts or ends inside an interval is approximated (the
  interval's mean is used for the part). Between tabulated lines dn/dT is
  interpolated linearly in wavelength; never beyond the outermost lines.
* **Catalog CTEs** are all Zemax .agf ED values, defined as the −30/+70 °C
  mean. IR makers' ED values cannot be checked against a second source.
* **Thermal focus** assumes glass, mount and air at one uniform temperature.
* **Transmission "Average"** is the mean of the samples in the band (sample-
  weighted, not wavelength-weighted); with irregular spacing it leans toward
  the densely sampled part. The label gives the number of samples and span.

Open, not changed here: temperature-specific crystal pages are still separate
materials (their temperature is now in the name); using them in n(λ, T) is
cryogenic work for a later phase.

## 12. Crystal bulk properties transcribed by hand

The 232 literature pages give crystals an index and nothing else, so a
crystal could not be filtered on density or CTE and the lens thermal model
refused any design that used one. `material_properties.csv` holds 34 density,
CTE and Knoop values for 17 materials, and 41 dn/dT values for 9. The rule is
in CONTRIBUTING.md. 17 of the 34 come from TYDEX's material pages confirmed
by Edmund Optics' IR materials table; the other 17 from Korth, NBS Technical
Note 993, NBS Circular 539 and Li's 1976 review of the alkali halides.

| Check | Rule | Result |
|---|---|---|
| Second source | `confirmed_value` within 1 % (density) / 5 % (CTE, Knoop) | 32 rows agree |
| Disputed | the two sources differ | LiF density (2.63905 vs 2.601) and CTE (33.2 vs 37): shown, never used |
| Not independent | one publication rests on the other | NBS drew its expansion table through its own data and handbook values, so a handbook quotation does not confirm it; Korth and the 1976 review print identical Knoop figures |
| Calculated | X-ray density from the lattice constant | confirms a measured density in 7 rows; never the value itself |
| Single source or none | only one permitted source | density and CTE of GaAs, CdTe, spinel, yttria, diamond, GaP, InP and YAG; CTE of MgO, AgBr and CsBr; no new Knoop |
| Rejected by scope | CTE given as a 20-1000 °C mean; family mixes two materials | fused silica / crystal quartz (one `glass_family`) |
| Rejected as anisotropic | CTE differs by axis | sapphire, quartz CTE |

Attached to 72 pages: bulk, not film, measured at 15-30 °C or at an
unstated temperature; a CTE never to a single o- or e-ray page. A
literature page that already has a value from any other source keeps it.
A silicon singlet at 3-5 µm now gets a thermal focus shift (20 → 40 °C,
aluminium mount), with a note that the CTE is a datasheet point value.
*Pinned by* `tests/test_material_properties.py`.

### dn/dT and disputed values

41 rows: BaF2, SrF2, CaF2, NaCl, KBr, KCl and LiF from NBS Technical Note 993
against Li's reviews, Si and Ge from NASA's CHARMS measurements against Li.
21 are disputed. The tolerance (5 % or 0.5e-6/K) takes the absolute floor from
the model-versus-measurement check in `thermal.py`, because dn/dT passes
through zero. TN 993 is recorded as absolute because it states that the
measurement was made in helium at a few mm Hg. Li's Si and Ge tables do not
state air or vacuum, so they confirm only where both readings agree. A second
reading of all 41 against the sources found one wrong confirming value (LiF
at 3.39 µm), corrected.

## 13. Melt data

Model: n_melt(λ) = n_cat(λ) + a + b (n_cat(λ) − n_cat(d)) - an index
offset and a dispersion scale about d that keeps the catalog's relative
partial dispersions.

| Check | Result |
|---|---|
| Recovers a known offset (N-BK7, a = 2.3e-4, b = -3e-3, six lines g...t printed to 8 decimals) | a within 5e-9, b within 1e-6 |
| n_d / V_d certificate | n_d and (n_d-1)/(n_F-n_C) reproduced exactly; no index outside F...C |
| A line 1e-4 off on a six-line certificate (accuracy 1e-5) | refused, residuals listed |
| Accuracy | never finer than half a unit of the last printed digit |
| Certificate at 30 °C, catalog at 20 °C (N-BK7, lot = catalog) | after conversion with the catalog's relative dn/dT, a < 2e-7; unconverted it would read as an offset of ~2.8e-5 |
| Registered lot | Zemax formula 1 refit within 1e-6 of the model at 401 points over the span; .agf re-import gives the same n_d and LD = span |
| Glass with measured dn/dT tables only (CDGM H-ZK1) | the lot uses the catalog glass's tables |

What it does not do: the offset is a model of the lot between the lines it
measured, not a measurement elsewhere; a certificate with one line gives an
offset at that wavelength only. Internal transmittance, CTE and dn/dT are
those of the glass type (inherited and labelled) - a certificate does not
restate them. Real certificate layouts vary by maker; only the CSV / JSON
form above is read. *Pinned by* `tests/test_melt.py`.

## 14. Find Alternatives against the makers' own cross-references

`data/normalized/equivalents.csv` holds 365 pairs that a maker lists as
similar, 362 of them HIKARI's. Each is searched from both glasses with the
default settings: is the stated equivalent listed, how high, and if it is not
inside the limits, why. A maker's "similar glass" is its own opinion, not
proof of the nearest glass, and nearly all of these are one maker's opinion.
The figures compare settings with each other; they are not an accuracy.

- **What is missed.** Every pair that can be found is inside the limits except
  one, J-KZFH10 / NBFD29, 0.018 apart in n_d (limit 0.01). Four more, in one
  direction only, name a glass now obsolete (S-TIM1, S-BSM4, H-ZLAF75B twice),
  which the search hides by default; "findable" leaves those out. This was the
  easy part: 344 of the 365 pairs are within 0.001 in n_d and 0.3 in V_d, so
  the figures say little about materials with no near twin. The rules for
  the causes are in `glassmatch.crossref_eval`, first match first.
- **Rank.** One original often has stated equivalents from four makers, and
  only one can be first overall, so the rank among the partner's own maker is
  the fairer figure. A missed pair counts as ranked last.
- **The two parts.** A pair belongs to the part of the glass that states it
  (`glass_id_a`), by a hash of its id: about 70 % tuning, 30 % held back. No
  stating glass is in both; 13 of the glasses they name are.

<!-- crossref:begin -->

365 stated pairs, each searched both ways with the default settings.

**Rank among all alternatives listed**

| Searches | Pairs | Listed | Inside limits | Top 1 | Top 3 | Top 5 | Top 10 | Median rank |
|---|---|---|---|---|---|---|---|---|
| All, as stated | 365 | 360 (98.6%) | 360 (98.6%) | 73 (20.0%) | 211 (57.8%) | 288 (78.9%) | 345 (94.5%) | 3 |
| All, reverse | 365 | 364 (99.7%) | 364 (99.7%) | 77 (21.1%) | 228 (62.5%) | 294 (80.5%) | 354 (97.0%) | 3 |
| Findable, as stated | 361 | 360 (99.7%) | 360 (99.7%) | 73 (20.2%) | 211 (58.4%) | 288 (79.8%) | 345 (95.6%) | 3 |
| Findable, reverse | 365 | 364 (99.7%) | 364 (99.7%) | 77 (21.1%) | 228 (62.5%) | 294 (80.5%) | 354 (97.0%) | 3 |

**Rank among the listed glasses of the partner's own maker**

| Searches | Pairs | Listed | Inside limits | Top 1 | Top 3 | Top 5 | Top 10 | Median rank |
|---|---|---|---|---|---|---|---|---|
| All, as stated | 365 | 360 (98.6%) | 360 (98.6%) | 283 (77.5%) | 352 (96.4%) | 360 (98.6%) | 360 (98.6%) | 1 |
| All, reverse | 365 | 364 (99.7%) | 364 (99.7%) | 320 (87.7%) | 364 (99.7%) | 364 (99.7%) | 364 (99.7%) | 1 |
| Findable, as stated | 361 | 360 (99.7%) | 360 (99.7%) | 283 (78.4%) | 352 (97.5%) | 360 (99.7%) | 360 (99.7%) | 1 |
| Findable, reverse | 365 | 364 (99.7%) | 364 (99.7%) | 320 (87.7%) | 364 (99.7%) | 364 (99.7%) | 364 (99.7%) | 1 |

At most 353 (97.8%) (as stated) and 339 (92.9%) (reverse) of the findable pairs could be first here: where one glass has several stated equivalents from a maker, only one can be. Of the 121 listed pairs that are not first, 89 are behind only glasses of the same six-digit code as the partner (variants of one glass, such as H-K9L and H-K9LGT).

**By maker of the named glass** (all pairs, rank among the partner's maker)

| Searches | Pairs | Listed | Inside limits | Top 1 | Top 3 | Top 5 | Top 10 | Median rank |
|---|---|---|---|---|---|---|---|---|
| CDGM, as stated | 103 | 101 (98.1%) | 101 (98.1%) | 74 (71.8%) | 97 (94.2%) | 101 (98.1%) | 101 (98.1%) | 1 |
| HOYA, as stated | 99 | 98 (99.0%) | 98 (99.0%) | 79 (79.8%) | 95 (96.0%) | 98 (99.0%) | 98 (99.0%) | 1 |
| OHARA, as stated | 100 | 98 (98.0%) | 98 (98.0%) | 82 (82.0%) | 98 (98.0%) | 98 (98.0%) | 98 (98.0%) | 1 |
| SCHOTT, as stated | 63 | 63 (100.0%) | 63 (100.0%) | 48 (76.2%) | 62 (98.4%) | 63 (100.0%) | 63 (100.0%) | 1 |
| CDGM, reverse | 103 | 103 (100.0%) | 103 (100.0%) | 90 (87.4%) | 103 (100.0%) | 103 (100.0%) | 103 (100.0%) | 1 |
| HOYA, reverse | 99 | 98 (99.0%) | 98 (99.0%) | 86 (86.9%) | 98 (99.0%) | 98 (99.0%) | 98 (99.0%) | 1 |
| OHARA, reverse | 100 | 100 (100.0%) | 100 (100.0%) | 88 (88.0%) | 100 (100.0%) | 100 (100.0%) | 100 (100.0%) | 1 |
| SCHOTT, reverse | 63 | 63 (100.0%) | 63 (100.0%) | 56 (88.9%) | 63 (100.0%) | 63 (100.0%) | 63 (100.0%) | 1 |

**Pairs not inside the limits** (n and V distances in multiples of the limit)

| Why not inside the limits | As stated | Reverse | Listed anyway (top-up) | Median n | Largest n | Median V | Largest V |
|---|---|---|---|---|---|---|---|
| obsolete | 4 | 0 | 0 | 0.00 | 0.00 | 0.05 | 0.06 |
| outside the index limit | 1 | 1 | 0 | 1.83 | 1.83 | 0.44 | 0.44 |

**The two parts** (findable pairs, rank among the partner's maker)

| Searches | Pairs | Listed | Inside limits | Top 1 | Top 3 | Top 5 | Top 10 | Median rank |
|---|---|---|---|---|---|---|---|---|
| tuning, as stated | 256 | 256 (100.0%) | 256 (100.0%) | 196 (76.6%) | 249 (97.3%) | 256 (100.0%) | 256 (100.0%) | 1 |
| tuning, reverse | 259 | 259 (100.0%) | 259 (100.0%) | 219 (84.6%) | 259 (100.0%) | 259 (100.0%) | 259 (100.0%) | 1 |
| held back, as stated | 105 | 104 (99.0%) | 104 (99.0%) | 87 (82.9%) | 103 (98.1%) | 104 (99.0%) | 104 (99.0%) | 1 |
| held back, reverse | 106 | 105 (99.1%) | 105 (99.1%) | 101 (95.3%) | 105 (99.1%) | 105 (99.1%) | 105 (99.1%) | 1 |

<!-- crossref:end -->

### Would other limits or weights do better?

**Decision: the default limits and weights stay.** Settings were compared on
the tuning part, over the pairs that can be found, both directions together.
The best was chosen by a rule fixed beforehand (most partners first among
their maker's glasses, then most in the top 3, then the shorter lists) and
only that one was looked at on the held-back part.

- No setting puts more than 6 of 515 further pairs first among their maker's
  glasses (80.6 % to 81.7 %).
- The best by the rule, leaving transmission out, holds there (89.1 % to
  92.9 % held back) but loses overall rank in both parts (top 3: 58.1 % to
  55.7 % tuning, 66.4 % to 64.5 % held back). It would also stop counting a
  loss of transmission, which matters to a designer whatever HIKARI lists.
- Wider limits find nothing more on the tuning part and make the lists longer:
  18 materials on average becomes 30 at n_d 0.02. An index limit of 0.005
  shortens them to 13 and loses 10 pairs. The held-back miss would need 0.0184.
- A V limit of 2 shortens the lists from 18 to 15 and loses no tuning pair.
  It was not chosen by the rule, so it was not checked on the held-back part;
  worth another look when other makers' pairs are in.

<!-- crossref-settings:begin -->

**Tuning part**

| Setting | Pairs | Inside limits | Top 1 | Top 3 | Top 1 in maker | Top 3 in maker | List: median | mean | longest |
|---|---|---|---|---|---|---|---|---|---|
| default | 515 | 515 (100.0%) | 109 (21.2%) | 299 (58.1%) | 415 (80.6%) | 508 (98.6%) | 14 | 18.1 | 54 |
| index limit 0.005 | 515 | 505 (98.1%) | 111 (21.6%) | 296 (57.5%) | 410 (79.6%) | 500 (97.1%) | 10 | 12.6 | 39 |
| index limit 0.015 | 515 | 515 (100.0%) | 109 (21.2%) | 293 (56.9%) | 416 (80.8%) | 507 (98.4%) | 21 | 23.4 | 60 |
| index limit 0.02 | 515 | 515 (100.0%) | 107 (20.8%) | 290 (56.3%) | 416 (80.8%) | 508 (98.6%) | 26 | 30.2 | 98 |
| V limit 2 | 515 | 515 (100.0%) | 111 (21.6%) | 298 (57.9%) | 420 (81.6%) | 508 (98.6%) | 11 | 14.7 | 52 |
| V limit 4 | 515 | 515 (100.0%) | 108 (21.0%) | 297 (57.7%) | 414 (80.4%) | 508 (98.6%) | 17 | 20.4 | 54 |
| V limit 5 | 515 | 515 (100.0%) | 109 (21.2%) | 296 (57.5%) | 412 (80.0%) | 508 (98.6%) | 18 | 23 | 60 |
| index weight 6 | 515 | 515 (100.0%) | 112 (21.7%) | 301 (58.4%) | 418 (81.2%) | 509 (98.8%) | 14 | 18.1 | 54 |
| V weight 4 | 515 | 515 (100.0%) | 111 (21.6%) | 298 (57.9%) | 421 (81.7%) | 509 (98.8%) | 14 | 18.1 | 54 |
| index and V weights doubled | 515 | 515 (100.0%) | 110 (21.4%) | 302 (58.6%) | 420 (81.6%) | 509 (98.8%) | 14 | 18.1 | 54 |
| partial dispersion weight 3 | 515 | 515 (100.0%) | 112 (21.7%) | 302 (58.6%) | 417 (81.0%) | 508 (98.6%) | 14 | 18.1 | 54 |
| without partial dispersion | 515 | 515 (100.0%) | 104 (20.2%) | 297 (57.7%) | 417 (81.0%) | 508 (98.6%) | 14 | 18.1 | 54 |
| without transmission | 515 | 515 (100.0%) | 101 (19.6%) | 287 (55.7%) | 421 (81.7%) | 511 (99.2%) | 14 | 18.1 | 54 |
| without density | 515 | 515 (100.0%) | 107 (20.8%) | 288 (55.9%) | 410 (79.6%) | 509 (98.8%) | 14 | 18.1 | 54 |
| without CTE | 515 | 515 (100.0%) | 126 (24.5%) | 324 (62.9%) | 417 (81.0%) | 510 (99.0%) | 14 | 18.1 | 54 |
| without dn/dT | 515 | 515 (100.0%) | 112 (21.7%) | 296 (57.5%) | 421 (81.7%) | 511 (99.2%) | 14 | 18.1 | 54 |
| without T_g | 515 | 515 (100.0%) | 109 (21.2%) | 301 (58.4%) | 412 (80.0%) | 509 (98.8%) | 14 | 18.1 | 54 |
| index and V only | 515 | 515 (100.0%) | 73 (14.2%) | 257 (49.9%) | 415 (80.6%) | 505 (98.1%) | 14 | 18.1 | 54 |

Best on the tuning part: without transmission.

**Held-back part**

| Setting | Pairs | Inside limits | Top 1 | Top 3 | Top 1 in maker | Top 3 in maker | List: median | mean | longest |
|---|---|---|---|---|---|---|---|---|---|
| default | 211 | 209 (99.1%) | 41 (19.4%) | 140 (66.4%) | 188 (89.1%) | 208 (98.6%) | 11 | 13.8 | 42 |
| without transmission | 211 | 209 (99.1%) | 37 (17.5%) | 136 (64.5%) | 196 (92.9%) | 209 (99.1%) | 11 | 13.8 | 42 |

<!-- crossref-settings:end -->

Lists count the materials inside the limits. Per pair and direction:
[`docs/validation/crossref_eval.csv`](validation/crossref_eval.csv); the
settings: [`crossref_settings.csv`](validation/crossref_settings.csv).
*Regenerate with* `python scripts/evaluate_cross_references.py --settings`
(repository data only; about a minute, less without `--settings`). Settings
are compared by scoring one wide search again, and the script stops if that
does not reproduce the search at the defaults. The text around the tables is
not regenerated. *Pinned by* `tests/test_crossref_eval.py`.

## Not validated

* LZOS, Corning and the IR / polymer makers come from a third-party mirror
  of unknown date (no current public catalog was found); only check 1
  applies, and the UI labels them.
* refractiveindex.info crystal pages are literature measurements and are
  shown as such, with their citation. Nonlinear-index (n2) measurements are
  shown verbatim, one per paper, never averaged: n2 depends on pulse duration
  and method.
* Crystal density, CTE and hardness (§12) are vendor datasheet figures for
  the material in general - not for the sample a literature page measured,
  and not for a particular vendor's grade or orientation.
* Abrasion, grindability and chemical-resistance classes are each maker's own
  scale; GlassMatch shows them per glass and does not compare them across
  makers.
