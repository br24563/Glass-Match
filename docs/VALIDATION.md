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
line and per 20 K interval: 116,719 values for 1,050 glasses
(`dn_dt_measured.csv`, `scripts/merge_dndt.py`; SCHOTT, HOYA and HIKARI
relative and absolute, OHARA, CDGM and NHG relative). `scripts/validate_dndt.py`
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
misses by 2.1e-4 (2.6e-4 at 0.85 um), so its fit stays archived and its index
is read from SCHOTT's table, 3-12 um. IRG 27 gives 17 of the 18 values to 5e-5
and misses the one at 10 um by 3e-3: the sheet prints 2.3842, its own formula
gives 2.3873 there, and 2.3842 breaks the smooth run of its neighbours. That one
entry is not used and named in the fit's notes; the fit is verified. IRG 23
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
Their dn/dT itself is used inside -30...+70 C, named as a value at 22 C (§17).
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

**Still missing**: absorption data at 8–12 µm that can answer for the band,
for the crystals Ge, ZnSe, ZnS, CdTe and the alkali halides (the chalcogenide
glasses have manufacturer curves). Of the 230 current crystal entries, 20 have
their own 8–12 µm transmission value at 10 mm and 91 have one once Find
Alternatives shares it between the pages of one material: Si, diamond and,
among these materials, ZnSe only (Querry's k), plus InP, YAG and fused silica,
which come out opaque. A band value needs at least two samples spanning half of
it (2 µm); a value at one laser line is a point and is never spread over the
band.

Searched on 2026-12-25 and what came of it:

| Searched | Found | Used |
|---|---|---|
| refractiveindex.info (catalog of that day) | no page of measured k at 8–12 µm for these materials beyond those already imported | - |
| Querry's k (imported) | ZnSe 8×10⁻⁷-1.1×10⁻⁶; ZnS and KCl to 0.001; NaCl, CsBr, CsI "0.000" | ZnSe only, as before; the rest cannot resolve the absorption |
| NBS laser-damage proceedings (SP 356, 372, 387, 414, 435, 462, 509, 541, 574, 697), text search | calorimetry at 10.6 and 9.27 µm, sample by sample | CVD ZnSe and CVD ZnS at 10.6 µm, two laboratories each: **disputed** points (0.0030 vs 0.0049 and 0.24 vs 0.35 cm⁻¹), shown in Glass Detail and `info` |
| Same: CVD ZnS at 8, 9 and 10 µm (Klein et al., SP 541, from emittance: 0.043, 0.074, 0.11 cm⁻¹) | one source | **held out** by the two-source rule; it would give ZnS a band value |
| Same: other single values | CVD ZnS at 9.27 µm (Klein); Ge 0.032 cm⁻¹ with no resistivity stated; NaCl single crystal and forged at 9.27 and 10.6 µm (Harshaw stock); CdTe about 0.003 cm⁻¹; KCl given as ranges or as one sample measured by several laboratories | not used |
| Makers | maker figures seen are upper limits at 10.6 µm ("< 0.0005 cm⁻¹"), which are not values; Korth gives plotted curves only; Coherent, Crystran, TYDEX and Corning forbid or are excluded | not used; no curve was read off a plot |
| NASA NTRS | nothing usable in the reports opened | - |
| DTIC | the site was down for maintenance | not searched; water-clear ZnS (AD-B086681) and AD-A031948 are worth a later look |

The spread between samples of a low-loss crystal is real (surface finish,
impurities, growth run): two laboratories' CVD ZnSe differ by 60 %. The
absorption points are pinned by `tests/test_absorption_points.py`.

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
refused any design that used one. `material_properties.csv` holds 40 density,
CTE and Knoop values for 20 materials, 46 dn/dT values for 11 and two
absorption points (section 11). The rule is in CONTRIBUTING.md. 17 of the 40 come from TYDEX's material pages confirmed
by Edmund Optics' IR materials table; the other 23 from Korth, NBS Technical
Note 993, NBS Circular 539, NBS Scientific Paper 524 and Li's 1976 review of
the alkali halides.

| Check | Rule | Result |
|---|---|---|
| Second source | `confirmed_value` within 1 % (density) / 5 % (CTE, Knoop) | 35 rows agree |
| Disputed | the two sources differ | LiF density (2.63905 vs 2.601) and CTE (33.2 vs 37); MgF2 CTE on both axes (NBS 13.7 parallel, 8.48 perpendicular; Korth the other way round); fused silica CTE (0.45 vs 0.51): shown, never used |
| Not independent | one publication rests on the other | NBS drew its expansion table through its own data and handbook values, so a handbook quotation does not confirm it; Korth and the 1976 review print identical Knoop figures; Korth's quartz CTE (7.97, 13.37) appears to be Sosman's, which NBS Circular 539 also quotes |
| Calculated | X-ray density from the lattice constant | confirms a measured density in 9 rows; never the value itself |
| Single source or none | only one permitted source | density and CTE of GaAs, CdTe, spinel, yttria, diamond, GaP, InP and YAG; CTE of MgO, AgBr and CsBr; sapphire CTE parallel to c and dn/dT; quartz CTE and dn/dT; fused silica density; LaF3 density and CTE; tellurium; no new Knoop |
| Rejected by scope | CTE given as a 20-1000 °C mean | not used |

**Axes.** Sapphire, MgF2, quartz, LaF3 and tellurium are anisotropic. Their
CTE is stored parallel or perpendicular to c, their dn/dT for the o or e ray,
and a hardness with the plane or direction the source states; density has no
axis. An axis value is shown with its axis in Glass Detail and `info`, and is
never the plain `cte` that search, filters, scoring and the lens thermal model
read. An o value goes only to an o-ray page, an e value only to an e-ray page.
A source that states an average or no axis is recorded so, and not scored.
*Pinned by* `tests/test_axis_crystals.py`.

**Silica.** One `glass_family` holds both fused silica and crystal quartz. They
are told apart page by page from the page's own reference: AROSA, FRANTA
(no suffix), MALITSON and POPOVA are fused or amorphous silica; GHOSH and
RADHAKRISHNAN are quartz. Films, microspheres and pages that state no form get
nothing. No maker's catalog value in this database is fused silica, and
Corning's terms forbid reproducing its pages.

Usable values reach 79 pages for density, 56 for CTE and 14 for Knoop: bulk,
not film, measured at 15-30 °C or at an unstated temperature. Pages the
reference shows to be thin films are excluded by id; before that rule, Ge,
ZnSe and Si film pages had been given bulk crystal values. A literature page
that already has a value from any other source keeps it. A silicon singlet at
3-5 µm now gets a thermal focus shift (20 → 40 °C, aluminium mount), with a
note that the CTE is a datasheet point value.
*Pinned by* `tests/test_material_properties.py`.

### dn/dT and disputed values

46 rows: BaF2, SrF2, CaF2, NaCl, KBr, KCl and LiF from NBS Technical Note 993
against Li's reviews, Si and Ge from NASA's CHARMS measurements against Li,
MgF2 (o and e) from TN 993 against Li, and fused silica from Waxler and
Cleek (NBS, 1973) against CHARMS. 25 are disputed, all four MgF2 rows among
them: Li gives two measured wavelengths per ray (0.4047 and 0.7065 µm), so the
confirming value is a straight line between them, and it is 0.6-0.9e-6/K above
NBS. The tolerance (5 % or 0.5e-6/K) takes the absolute floor from the
model-versus-measurement check in `thermal.py`, because dn/dT passes through
zero. TN 993 is recorded as absolute because it states that the measurement
was made in helium at a few mm Hg; the fused silica value because the index
change comes from fringes in the plate itself (the paper does not say so;
CHARMS, which does, gives 8.86 against its 8.7). Li's Si and Ge tables do not
state air or vacuum, so they confirm only where both readings agree. A second
reading of the first 41 rows found one wrong confirming value (LiF at
3.39 µm), corrected; a second reading of the 11 rows added for anisotropic
materials and silica found no error in value, unit, axis, wavelength,
temperature or sign.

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

`data/normalized/equivalents.csv` holds what makers publish about each other's
glasses. The makers do not claim the same thing, and `relation` keeps the
difference (`glassmatch/crossref.py`):

| Source | Pairs | In brackets | What the maker states |
|---|---|---|---|
| HIKARI workbook, 2025-06 | 362 | - | "Similar glass type" |
| OHARA Corporation sheet, 2026-01 | 87 | - | A guide "between similar glass types" |
| OHARA web page, read 2026-12-24 | 302 | 53 | Types and codes side by side; basis not stated |
| CDGM data book, 2026-09 | 498 | 19 | A similar glass **code**; composition differs |
| LightPath BD-2 sheet, 2013-05 | 1 | - | "Equivalent Glasses": Schott/Vitron IG5 |
| Maintainer's | 3 | - | Reviewed near-equivalents |

That is 1,131 different pairs: 122 statements repeat a pair another source
gives. No maker says what its brackets mean. HOYA publishes an index too; it is
not used, because its site's terms require written permission.

**Import check** (`scripts/merge_cross_references.py`). Names are matched
exactly. 33 of 920 named glasses are not in the database, nearly all
discontinued types: [`crossref_unmatched.csv`](validation/crossref_unmatched.csv).
A second pass compared 79 pairs with the pages themselves, 27 of them in
brackets: no errors. Of 883 printed glass codes, 875 agree with the matched
glass's n_d to 0.001 and V_d to 0.2; the other eight, as printed, differ by a
little more.

Each pair is searched from both glasses with the default settings: is the
partner listed, how high, and if it is not inside the limits, why. These are
makers' opinions or matching codes, not proof of the nearest glass, so the
figures compare settings with each other; they are not an accuracy.

- **Easy cases.** Most pairs are near twins (within 0.001 in n_d and 0.3 in
  V_d), CDGM's by construction: 462 of its 479 without brackets, 341 of
  HIKARI's 362. High figures there say little. The names in brackets are the
  harder test: 9 of OHARA's 53 are near twins.
- **What is missed.** Most often a glass now obsolete, which the search hides
  by default: 204 searches, 179 of them from CDGM's index, which still lists
  old types. The tables leave those out. Seven pairs are outside the limits,
  six of them in brackets. The furthest are OHARA's S-NBH51 with FF8 and
  N-LAK33A, 10 and 17 apart in V_d, which is how its page prints them. The
  rules for the causes are in `glassmatch.crossref_eval`, first match first.
- **Rank.** One glass often has stated partners from several makers, and only
  one can be first overall, so the rank among the partner's own maker is the
  fairer figure. A missed pair counts as ranked last.
- **The two parts.** Glasses connected through any pair share a part, so no
  glass, and no pair stated twice, is in both: 205 groups, the largest with 29
  statements. The part comes from a hash of an id, about 70 / 30. A group with
  a HIKARI glass that was tuned on when only HIKARI's pairs were here stays in
  the tuning part.

<!-- crossref:begin -->

1253 statements about 1131 different pairs, each searched both ways with the default settings. All tables but the causes count the pairs that can be found; the total counts a pair once however many makers state it.

**Rank among the listed glasses of the partner's own maker**

| Searches | Pairs | Listed | Inside limits | Top 1 | Top 3 | Top 5 | Top 10 | Median rank |
|---|---|---|---|---|---|---|---|---|
| glass code match only (CDGM-PDF-2026-09), as stated | 371 | 371 (100.0%) | 371 (100.0%) | 302 (81.4%) | 363 (97.8%) | 371 (100.0%) | 371 (100.0%) | 1 |
| glass code match only (CDGM-PDF-2026-09), reverse | 408 | 408 (100.0%) | 408 (100.0%) | 299 (73.3%) | 393 (96.3%) | 406 (99.5%) | 408 (100.0%) | 1 |
| similar glass (HIKARI-XLSX-2025-06-01), as stated | 358 | 357 (99.7%) | 357 (99.7%) | 282 (78.8%) | 350 (97.8%) | 357 (99.7%) | 357 (99.7%) | 1 |
| similar glass (HIKARI-XLSX-2025-06-01), reverse | 362 | 361 (99.7%) | 361 (99.7%) | 319 (88.1%) | 361 (99.7%) | 361 (99.7%) | 361 (99.7%) | 1 |
| in comparative table (OHARA-XREF-WEB-2026-12-24), as stated | 243 | 243 (100.0%) | 243 (100.0%) | 195 (80.2%) | 235 (96.7%) | 241 (99.2%) | 243 (100.0%) | 1 |
| in comparative table (OHARA-XREF-WEB-2026-12-24), reverse | 249 | 249 (100.0%) | 249 (100.0%) | 197 (79.1%) | 247 (99.2%) | 249 (100.0%) | 249 (100.0%) | 1 |
| similar glass (OHARA-XREF-SHEET-2026-01), as stated | 74 | 74 (100.0%) | 74 (100.0%) | 60 (81.1%) | 70 (94.6%) | 74 (100.0%) | 74 (100.0%) | 1 |
| similar glass (OHARA-XREF-SHEET-2026-01), reverse | 87 | 87 (100.0%) | 87 (100.0%) | 75 (86.2%) | 87 (100.0%) | 87 (100.0%) | 87 (100.0%) | 1 |
| in comparative table, in brackets (OHARA-XREF-WEB-2026-12-24), as stated | 51 | 46 (90.2%) | 46 (90.2%) | 25 (49.0%) | 43 (84.3%) | 46 (90.2%) | 46 (90.2%) | 2 |
| in comparative table, in brackets (OHARA-XREF-WEB-2026-12-24), reverse | 53 | 48 (90.6%) | 48 (90.6%) | 34 (64.2%) | 48 (90.6%) | 48 (90.6%) | 48 (90.6%) | 1 |
| glass code match only, in brackets (CDGM-PDF-2026-09), as stated | 19 | 18 (94.7%) | 18 (94.7%) | 12 (63.2%) | 16 (84.2%) | 18 (94.7%) | 18 (94.7%) | 1 |
| glass code match only, in brackets (CDGM-PDF-2026-09), reverse | 19 | 19 (100.0%) | 18 (94.7%) | 7 (36.8%) | 17 (89.5%) | 17 (89.5%) | 19 (100.0%) | 2 |
| near-equivalent, reviewed, as stated | 3 | 3 (100.0%) | 3 (100.0%) | 1 (33.3%) | 2 (66.7%) | 3 (100.0%) | 3 (100.0%) | 2 |
| near-equivalent, reviewed, reverse | 3 | 3 (100.0%) | 3 (100.0%) | 1 (33.3%) | 3 (100.0%) | 3 (100.0%) | 3 (100.0%) | 2 |
| similar glass (LIGHTPATH-BD-2-DATASHEET), as stated | 1 | 1 (100.0%) | 1 (100.0%) | 1 (100.0%) | 1 (100.0%) | 1 (100.0%) | 1 (100.0%) | 1 |
| similar glass (LIGHTPATH-BD-2-DATASHEET), reverse | 0 | - | - | - | - | - | - | - |
| total, both ways | 2057 | 2044 (99.4%) | 2043 (99.3%) | 1601 (77.8%) | 1995 (97.0%) | 2038 (99.1%) | 2044 (99.4%) | 1 |

At most 1900 (92.4%) of the total could be first here: where one glass has several stated partners from a maker, only one can be. Of the 443 listed that are not first, 243 are behind only glasses of the same six-digit code as the partner (variants of one glass, such as H-K9L and H-K9LGT).

**Rank among all alternatives listed**

| Searches | Pairs | Listed | Inside limits | Top 1 | Top 3 | Top 5 | Top 10 | Median rank |
|---|---|---|---|---|---|---|---|---|
| glass code match only (CDGM-PDF-2026-09), as stated | 371 | 371 (100.0%) | 371 (100.0%) | 73 (19.7%) | 210 (56.6%) | 299 (80.6%) | 355 (95.7%) | 3 |
| glass code match only (CDGM-PDF-2026-09), reverse | 408 | 408 (100.0%) | 408 (100.0%) | 106 (26.0%) | 259 (63.5%) | 333 (81.6%) | 391 (95.8%) | 3 |
| similar glass (HIKARI-XLSX-2025-06-01), as stated | 358 | 357 (99.7%) | 357 (99.7%) | 73 (20.4%) | 211 (58.9%) | 287 (80.2%) | 344 (96.1%) | 3 |
| similar glass (HIKARI-XLSX-2025-06-01), reverse | 362 | 361 (99.7%) | 361 (99.7%) | 78 (21.5%) | 233 (64.4%) | 296 (81.8%) | 351 (97.0%) | 3 |
| in comparative table (OHARA-XREF-WEB-2026-12-24), as stated | 243 | 243 (100.0%) | 243 (100.0%) | 42 (17.3%) | 127 (52.3%) | 174 (71.6%) | 226 (93.0%) | 3 |
| in comparative table (OHARA-XREF-WEB-2026-12-24), reverse | 249 | 249 (100.0%) | 249 (100.0%) | 40 (16.1%) | 115 (46.2%) | 174 (69.9%) | 233 (93.6%) | 4 |
| similar glass (OHARA-XREF-SHEET-2026-01), as stated | 74 | 74 (100.0%) | 74 (100.0%) | 8 (10.8%) | 29 (39.2%) | 48 (64.9%) | 69 (93.2%) | 4 |
| similar glass (OHARA-XREF-SHEET-2026-01), reverse | 87 | 87 (100.0%) | 87 (100.0%) | 18 (20.7%) | 44 (50.6%) | 62 (71.3%) | 85 (97.7%) | 3 |
| in comparative table, in brackets (OHARA-XREF-WEB-2026-12-24), as stated | 51 | 46 (90.2%) | 46 (90.2%) | 2 (3.9%) | 13 (25.5%) | 24 (47.1%) | 40 (78.4%) | 6 |
| in comparative table, in brackets (OHARA-XREF-WEB-2026-12-24), reverse | 53 | 48 (90.6%) | 48 (90.6%) | 2 (3.8%) | 7 (13.2%) | 20 (37.7%) | 41 (77.4%) | 6 |
| glass code match only, in brackets (CDGM-PDF-2026-09), as stated | 19 | 18 (94.7%) | 18 (94.7%) | 3 (15.8%) | 9 (47.4%) | 13 (68.4%) | 16 (84.2%) | 4 |
| glass code match only, in brackets (CDGM-PDF-2026-09), reverse | 19 | 19 (100.0%) | 18 (94.7%) | 2 (10.5%) | 8 (42.1%) | 14 (73.7%) | 16 (84.2%) | 4 |
| near-equivalent, reviewed, as stated | 3 | 3 (100.0%) | 3 (100.0%) | 0 (0.0%) | 0 (0.0%) | 1 (33.3%) | 2 (66.7%) | 9 |
| near-equivalent, reviewed, reverse | 3 | 3 (100.0%) | 3 (100.0%) | 0 (0.0%) | 0 (0.0%) | 1 (33.3%) | 3 (100.0%) | 6 |
| similar glass (LIGHTPATH-BD-2-DATASHEET), as stated | 1 | 1 (100.0%) | 1 (100.0%) | 0 (0.0%) | 1 (100.0%) | 1 (100.0%) | 1 (100.0%) | 2 |
| similar glass (LIGHTPATH-BD-2-DATASHEET), reverse | 0 | - | - | - | - | - | - | - |
| total, both ways | 2057 | 2044 (99.4%) | 2043 (99.3%) | 408 (19.8%) | 1141 (55.5%) | 1571 (76.4%) | 1937 (94.2%) | 3 |

**Not inside the limits** (n and V distances in multiples of the limit)

glass code match only (CDGM-PDF-2026-09), 479 pairs:

| Why not inside the limits | As stated | Reverse | Listed anyway (top-up) | Median n | Largest n | Median V | Largest V |
|---|---|---|---|---|---|---|---|
| obsolete | 108 | 71 | 0 | 0.00 | 0.34 | 0.01 | 0.14 |

similar glass (HIKARI-XLSX-2025-06-01), 362 pairs:

| Why not inside the limits | As stated | Reverse | Listed anyway (top-up) | Median n | Largest n | Median V | Largest V |
|---|---|---|---|---|---|---|---|
| obsolete | 4 | 0 | 0 | 0.00 | 0.00 | 0.05 | 0.06 |
| outside the index limit | 1 | 1 | 0 | 1.83 | 1.83 | 0.44 | 0.44 |

in comparative table (OHARA-XREF-WEB-2026-12-24), 249 pairs:

| Why not inside the limits | As stated | Reverse | Listed anyway (top-up) | Median n | Largest n | Median V | Largest V |
|---|---|---|---|---|---|---|---|
| obsolete | 6 | 0 | 0 | 0.00 | 0.02 | 0.03 | 0.06 |

similar glass (OHARA-XREF-SHEET-2026-01), 87 pairs:

| Why not inside the limits | As stated | Reverse | Listed anyway (top-up) | Median n | Largest n | Median V | Largest V |
|---|---|---|---|---|---|---|---|
| obsolete | 13 | 0 | 0 | 0.00 | 0.09 | 0.02 | 0.10 |

in comparative table, in brackets (OHARA-XREF-WEB-2026-12-24), 53 pairs:

| Why not inside the limits | As stated | Reverse | Listed anyway (top-up) | Median n | Largest n | Median V | Largest V |
|---|---|---|---|---|---|---|---|
| obsolete | 2 | 0 | 0 | 0.32 | 0.37 | 0.13 | 0.23 |
| outside the index limit | 3 | 3 | 0 | 2.02 | 2.10 | 0.02 | 0.04 |
| outside the V limit | 2 | 2 | 0 | 0.35 | 0.44 | 4.54 | 5.65 |

glass code match only, in brackets (CDGM-PDF-2026-09), 19 pairs:

| Why not inside the limits | As stated | Reverse | Listed anyway (top-up) | Median n | Largest n | Median V | Largest V |
|---|---|---|---|---|---|---|---|
| outside the index limit | 1 | 1 | 1 | 1.25 | 1.25 | 0.17 | 0.17 |

similar glass (LIGHTPATH-BD-2-DATASHEET), 1 pairs:

| Why not inside the limits | As stated | Reverse | Listed anyway (top-up) | Median n | Largest n | Median V | Largest V |
|---|---|---|---|---|---|---|---|
| no index data | 0 | 1 | 0 | - | - | - | - |

**The two parts** (rank among the partner's maker)

| Searches | Pairs | Listed | Inside limits | Top 1 | Top 3 | Top 5 | Top 10 | Median rank |
|---|---|---|---|---|---|---|---|---|
| tuning, glass code match only (CDGM-PDF-2026-09) | 582 | 582 (100.0%) | 582 (100.0%) | 440 (75.6%) | 564 (96.9%) | 582 (100.0%) | 582 (100.0%) | 1 |
| tuning, similar glass (HIKARI-XLSX-2025-06-01) | 548 | 548 (100.0%) | 548 (100.0%) | 441 (80.5%) | 541 (98.7%) | 548 (100.0%) | 548 (100.0%) | 1 |
| tuning, in comparative table (OHARA-XREF-WEB-2026-12-24) | 382 | 382 (100.0%) | 382 (100.0%) | 298 (78.0%) | 376 (98.4%) | 381 (99.7%) | 382 (100.0%) | 1 |
| tuning, similar glass (OHARA-XREF-SHEET-2026-01) | 129 | 129 (100.0%) | 129 (100.0%) | 105 (81.4%) | 125 (96.9%) | 129 (100.0%) | 129 (100.0%) | 1 |
| tuning, in comparative table, in brackets (OHARA-XREF-WEB-2026-12-24) | 79 | 69 (87.3%) | 69 (87.3%) | 40 (50.6%) | 67 (84.8%) | 69 (87.3%) | 69 (87.3%) | 1 |
| tuning, glass code match only, in brackets (CDGM-PDF-2026-09) | 26 | 26 (100.0%) | 26 (100.0%) | 13 (50.0%) | 23 (88.5%) | 24 (92.3%) | 26 (100.0%) | 1 |
| tuning, near-equivalent, reviewed | 6 | 6 (100.0%) | 6 (100.0%) | 2 (33.3%) | 5 (83.3%) | 6 (100.0%) | 6 (100.0%) | 2 |
| tuning, similar glass (LIGHTPATH-BD-2-DATASHEET) | 1 | 1 (100.0%) | 1 (100.0%) | 1 (100.0%) | 1 (100.0%) | 1 (100.0%) | 1 (100.0%) | 1 |
| held back, glass code match only (CDGM-PDF-2026-09) | 197 | 197 (100.0%) | 197 (100.0%) | 161 (81.7%) | 192 (97.5%) | 195 (99.0%) | 197 (100.0%) | 1 |
| held back, similar glass (HIKARI-XLSX-2025-06-01) | 172 | 170 (98.8%) | 170 (98.8%) | 160 (93.0%) | 170 (98.8%) | 170 (98.8%) | 170 (98.8%) | 1 |
| held back, in comparative table (OHARA-XREF-WEB-2026-12-24) | 110 | 110 (100.0%) | 110 (100.0%) | 94 (85.5%) | 106 (96.4%) | 109 (99.1%) | 110 (100.0%) | 1 |
| held back, similar glass (OHARA-XREF-SHEET-2026-01) | 32 | 32 (100.0%) | 32 (100.0%) | 30 (93.8%) | 32 (100.0%) | 32 (100.0%) | 32 (100.0%) | 1 |
| held back, in comparative table, in brackets (OHARA-XREF-WEB-2026-12-24) | 25 | 25 (100.0%) | 25 (100.0%) | 19 (76.0%) | 24 (96.0%) | 25 (100.0%) | 25 (100.0%) | 1 |
| held back, glass code match only, in brackets (CDGM-PDF-2026-09) | 12 | 11 (91.7%) | 10 (83.3%) | 6 (50.0%) | 10 (83.3%) | 11 (91.7%) | 11 (91.7%) | 1 |
| held back, near-equivalent, reviewed | 0 | - | - | - | - | - | - | - |
| held back, similar glass (LIGHTPATH-BD-2-DATASHEET) | 0 | - | - | - | - | - | - | - |

<!-- crossref:end -->

### Would other limits or weights do better?

**Decision: the default limits and weights stay.** Settings were compared on
the tuning part, each pair once, both directions together. The best was chosen
by a rule fixed beforehand (most partners first among their maker's glasses,
then most in the top 3, then the shorter lists), and only that one was looked
at on the held-back part.

- The best by the rule, doubling the weights of index and V, puts 20 more of
  1,570 partners first among their maker's (75.7 % to 76.9 %). On the held-back
  part it is 3 of 486 (84.8 % to 85.4 %), with one fewer in the overall top 3:
  no clear gain. On HIKARI's pairs alone the best was another setting, leaving
  transmission out.
- Wider limits find two more searches of 1,570 and lengthen the lists: 18
  materials on average becomes 24 at n_d 0.015 and 30 at 0.02.

**A V limit of 2 instead of 3** was the open question from HIKARI's pairs. It
holds on held-back pairs from every maker: none is lost in 548 searches, and
the lists are 14-20 % shorter. On the tuning part one pair is lost
(S-BAM12 / N-KZFS11, 2.5 apart). It is still not adopted:

- Hardly any partner moves up (one or none per source on the held-back part).
  The lists are sorted, so what goes is the tail.
- These pairs are near twins and cannot show the cost, which falls on glasses
  without one. Over all 2,405 catalog glasses with n_d and V_d, those with
  nothing inside the limits rise from 30 to 62, and those with fewer than five
  materials inside from 306 to 480 (obsolete originals: 170 to 263).

<!-- crossref-settings:begin -->

**Tuning part**

| Setting | Pairs | Inside limits | Top 1 | Top 3 | Top 1 in maker | Top 3 in maker | List: median | mean | longest |
|---|---|---|---|---|---|---|---|---|---|
| default | 1571 | 1561 (99.4%) | 306 (19.5%) | 834 (53.1%) | 1189 (75.7%) | 1524 (97.0%) | 15 | 18.3 | 56 |
| index limit 0.005 | 1571 | 1545 (98.3%) | 309 (19.7%) | 834 (53.1%) | 1191 (75.8%) | 1514 (96.4%) | 10 | 13 | 52 |
| index limit 0.015 | 1571 | 1563 (99.5%) | 303 (19.3%) | 822 (52.3%) | 1184 (75.4%) | 1518 (96.6%) | 21 | 23.6 | 61 |
| index limit 0.02 | 1571 | 1563 (99.5%) | 302 (19.2%) | 812 (51.7%) | 1174 (74.7%) | 1512 (96.2%) | 27 | 29.9 | 98 |
| V limit 2 | 1571 | 1559 (99.2%) | 305 (19.4%) | 838 (53.3%) | 1197 (76.2%) | 1521 (96.8%) | 12 | 15.3 | 54 |
| V limit 4 | 1571 | 1561 (99.4%) | 304 (19.4%) | 826 (52.6%) | 1185 (75.4%) | 1524 (97.0%) | 18 | 20.9 | 59 |
| V limit 5 | 1571 | 1561 (99.4%) | 305 (19.4%) | 822 (52.3%) | 1178 (75.0%) | 1523 (96.9%) | 19 | 23.3 | 65 |
| index weight 6 | 1571 | 1561 (99.4%) | 312 (19.9%) | 841 (53.5%) | 1203 (76.6%) | 1529 (97.3%) | 15 | 18.3 | 56 |
| V weight 4 | 1571 | 1561 (99.4%) | 309 (19.7%) | 842 (53.6%) | 1204 (76.6%) | 1525 (97.1%) | 15 | 18.3 | 56 |
| index and V weights doubled | 1571 | 1561 (99.4%) | 310 (19.7%) | 850 (54.1%) | 1209 (77.0%) | 1527 (97.2%) | 15 | 18.3 | 56 |
| partial dispersion weight 3 | 1571 | 1561 (99.4%) | 309 (19.7%) | 837 (53.3%) | 1193 (75.9%) | 1518 (96.6%) | 15 | 18.3 | 56 |
| without partial dispersion | 1571 | 1561 (99.4%) | 301 (19.2%) | 822 (52.3%) | 1173 (74.7%) | 1524 (97.0%) | 15 | 18.3 | 56 |
| without transmission | 1571 | 1561 (99.4%) | 299 (19.0%) | 814 (51.8%) | 1197 (76.2%) | 1531 (97.5%) | 15 | 18.3 | 56 |
| without density | 1571 | 1561 (99.4%) | 294 (18.7%) | 801 (51.0%) | 1174 (74.7%) | 1520 (96.8%) | 15 | 18.3 | 56 |
| without CTE | 1571 | 1561 (99.4%) | 309 (19.7%) | 846 (53.9%) | 1202 (76.5%) | 1522 (96.9%) | 15 | 18.3 | 56 |
| without dn/dT | 1571 | 1561 (99.4%) | 312 (19.9%) | 858 (54.6%) | 1201 (76.4%) | 1529 (97.3%) | 15 | 18.3 | 56 |
| without T_g | 1571 | 1561 (99.4%) | 316 (20.1%) | 850 (54.1%) | 1189 (75.7%) | 1521 (96.8%) | 15 | 18.3 | 56 |
| index and V only | 1571 | 1561 (99.4%) | 296 (18.8%) | 782 (49.8%) | 1154 (73.5%) | 1505 (95.8%) | 15 | 18.3 | 56 |

Best on the tuning part: index and V weights doubled.

**Held-back part**

| Setting | Pairs | Inside limits | Top 1 | Top 3 | Top 1 in maker | Top 3 in maker | List: median | mean | longest |
|---|---|---|---|---|---|---|---|---|---|
| default | 486 | 482 (99.2%) | 99 (20.4%) | 296 (60.9%) | 412 (84.8%) | 472 (97.1%) | 12 | 16.8 | 43 |
| index and V weights doubled | 486 | 482 (99.2%) | 105 (21.6%) | 295 (60.7%) | 415 (85.4%) | 474 (97.5%) | 12 | 16.8 | 43 |

**V limit 2 against the default**

| Part | Stated by | Searches | No longer inside | First in maker, before | after | Mean list, before | after |
|---|---|---|---|---|---|---|---|
| held back | glass code match only (CDGM-PDF-2026-09) | 197 | 0 (0.0%) | 161 (81.7%) | 162 (82.2%) | 15.8 | 12.6 |
| held back | glass code match only, in brackets (CDGM-PDF-2026-09) | 12 | 0 (0.0%) | 5 (41.7%) | 5 (41.7%) | 20.3 | 16.9 |
| held back | in comparative table (OHARA-XREF-WEB-2026-12-24) | 110 | 0 (0.0%) | 94 (85.5%) | 94 (85.5%) | 17.4 | 14.5 |
| held back | in comparative table, in brackets (OHARA-XREF-WEB-2026-12-24) | 25 | 0 (0.0%) | 20 (80.0%) | 20 (80.0%) | 21.6 | 17.8 |
| held back | similar glass (HIKARI-XLSX-2025-06-01) | 172 | 0 (0.0%) | 160 (93.0%) | 160 (93.0%) | 13.3 | 10.9 |
| held back | similar glass (OHARA-XREF-SHEET-2026-01) | 32 | 0 (0.0%) | 30 (93.8%) | 31 (96.9%) | 14 | 11.9 |
| tuning | glass code match only (CDGM-PDF-2026-09) | 582 | 0 (0.0%) | 440 (75.6%) | 445 (76.5%) | 18.6 | 15.5 |
| tuning | glass code match only, in brackets (CDGM-PDF-2026-09) | 26 | 0 (0.0%) | 13 (50.0%) | 13 (50.0%) | 21.5 | 17.3 |
| tuning | in comparative table (OHARA-XREF-WEB-2026-12-24) | 382 | 0 (0.0%) | 298 (78.0%) | 300 (78.5%) | 19.4 | 16.3 |
| tuning | in comparative table, in brackets (OHARA-XREF-WEB-2026-12-24) | 79 | 0 (0.0%) | 40 (50.6%) | 40 (50.6%) | 20.6 | 18.7 |
| tuning | near-equivalent, reviewed | 6 | 0 (0.0%) | 2 (33.3%) | 2 (33.3%) | 23.4 | 22.4 |
| tuning | similar glass (HIKARI-XLSX-2025-06-01) | 548 | 0 (0.0%) | 441 (80.5%) | 446 (81.4%) | 18 | 14.7 |
| tuning | similar glass (LIGHTPATH-BD-2-DATASHEET) | 1 | 0 (0.0%) | 1 (100.0%) | 1 (100.0%) | 7 | 4 |
| tuning | similar glass (OHARA-XREF-SHEET-2026-01) | 129 | 2 (1.6%) | 105 (81.4%) | 102 (79.1%) | 18 | 15.3 |

<!-- crossref-settings:end -->

Lists count the materials inside the limits. Per pair and direction:
[`docs/validation/crossref_eval.csv`](validation/crossref_eval.csv); the
settings: [`crossref_settings.csv`](validation/crossref_settings.csv).
*Regenerate with* `python scripts/evaluate_cross_references.py --settings`
(repository data only; about a minute, less without `--settings`). Settings
are compared by scoring one wide search again, and the script stops if that
does not reproduce the search at the defaults. The text around the tables is
not regenerated. *Pinned by* `tests/test_crossref_eval.py`.

## 15. Durability and supply: what is compared

The goals `acid-resistant`, `alkali-resistant`, `climate-resistant`,
`stain-resistant` and `easier-supply` compare grades, not measurements. Two
glasses are compared only on a scale both are graded on. The one table of which
maker's property comes from which test, with the evidence for each, is `USES` in
`glassmatch/durability.py`; whatever is not in it is unknown.

| goal | test | current glasses with a class |
|---|---|---|
| acid | SR, ISO 8424 | 340: OHARA 184, SCHOTT 156 |
| acid | powder, JOGIS 06 | 794: HOYA 239, SUMITA 207, OHARA 161, HIKARI 155, SCHOTT 32 |
| acid | powder, GB/T 17129 | 314: CDGM |
| acid | HIKARI's surface test AR(S) | 155: HIKARI |
| alkali | PR (detergent), ISO 9689 | 490: OHARA 181, HIKARI 155, SCHOTT 154 |
| alkali | AR, ISO 10629 | 156: SCHOTT |
| climate/water | CR, ISO/WD 13384 | 150: SCHOTT |
| climate/water | CDGM's CR | 288: CDGM |
| climate/water | OHARA's surface test W(S) | 181: OHARA |
| climate/water | surface, JOGIS 07 | 359: SUMITA 204, HIKARI 155 |
| climate/water | powder in water, JOGIS 06 | 588: HOYA 239, OHARA 161, HIKARI 155, SCHOTT 33 |
| climate/water | powder in water, GB/T 17129 | 314: CDGM |
| stain | SCHOTT's FR | 156: SCHOTT |
| stain | HOYA's T_blue | 224: HOYA |

Of 1,757 current materials (1,267 from a maker's own catalog), 1,257 have an
acid class that can be compared with another glass's, 1,246 a climate or water
class, 492 an alkali class and 380 a stain class.

**The property name does not give the test.** Each column was matched to a test
by comparing the stored values with the maker's own named column. HOYA's `.agf`
"climate" field is its powder water class DW in all 238 glasses, not its climate
class; SUMITA's is its surface class in all 121 of its data book; OHARA's is the
better end of W(S) in all 95; SCHOTT's five fields are CR, FR, SR, AR and PR.

**The makers' descriptions** (read 2026-12-25):
[SCHOTT TIE-30](https://media.schott.com/api/public/content/58dbffc483684606911cbe9c34eab9c5)
and the Description sheet of its workbook;
[OHARA](https://oharacorp.com/optical-glass/chemical-properties/);
[HIKARI](https://www.nikon.com/business/components/lineup/materials/optical-glass/assets/pdf/hikari_catalog2023.pdf)
sections 4.1-4.5;
[SUMITA](https://www.sumita-opt.co.jp/download_files/ja/data/glassdatabook_ver14.01.00.pdf)
sections 5.1-5.3; CDGM202609.pdf sections 3.3-3.5; and HOYA's catalog, sections
3.1-3.2, in [a university's copy](https://wp.optics.arizona.edu/optomech/wp-content/uploads/sites/53/2016/10/Hoya-OpticalGlass.pdf),
as HOYA's site could not be reached.

What was decided, the cautious way each time:

* OHARA and SUMITA describe the JOGIS 06 powder tests without giving the number;
  HOYA and SCHOTT name JOGIS without it. The procedures and limits OHARA, SUMITA
  and HOYA print are those HIKARI prints for JOGIS 06-1999, so they are taken as
  one test. HOYA's copy states a sieve of 420-590 µm, the others 425-600 µm.
* CDGM's powder tests are not joined to them: it cites GB/T 17129, and its water
  class 1 ends at 0.04 %, not 0.05 %.
* CDGM's CR is not joined to SCHOTT's. The cycle, the duration and the limits
  read alike, but CDGM gives 90 % humidity where SCHOTT has saturated vapour, and
  names no standard.
* In ISO 8424 class 51 follows 5. The second digit of the ISO tests (.0 to .4,
  the look of the surface) decides within a class and counts as less than one.
  HIKARI prints none for ISO 9689: unknown, not .0.
* Two tests in common: better in one and a class worse in the other is not an
  improvement. OHARA gives 37 glasses a range of W(S): better only when all of
  the range is.
* Mirrors of unknown date (ARCHER, RPO, LIGHTPATH and older CDGM and HOYA files)
  and the 2019 NIKON file do not say which test their classes come from.

**Supply.** *Still made* against *no longer made* is comparable at all makers.
Finer statements are compared within one maker: melt frequency at CDGM (306
current glasses), HIKARI (155) and SUMITA (43; it gives most glasses no letter
and asks to be contacted, so those are unknown); preferred against on request at SCHOTT (158)
and OHARA (151). Two glasses that are both still made are otherwise unknown to
each other, not equal. Price, "special" and "standard" are not used.

*Pinned by* `tests/test_durability_supply.py`.

## 16. One material under several entries

A material can be in the database from several sources. Find Alternatives never
offers a material as an alternative to itself, and lists it once. Which entries
are one material is decided in `glassmatch/same_material.py`, on what the
entries state and never on a close index:

1. literature pages of one compound (as before), except that crystalline quartz
   is now apart from fused silica;
2. one maker's entries under exactly one glass name (four obsolete HIKARI
   glasses are listed twice in the 2019 file);
3. 30 third-party mirror entries linked by hand, each with its evidence: 21 to
   a crystal's literature pages, 2 to OHARA's and SUMITA's own glass (same name,
   same dispersion coefficients), 1 to CDGM's by name, 4 to another mirror entry, and
   AMTIR1 and BD2 to their makers' own entries (§17), and E48R to its measured
   page (§18); the last three came later than the
   figures below.

Originals that were offered their own material, of 273 with another entry of it:

| Search | Before: crystals | Before: glasses | After |
|---|---|---|---|
| default | 18 | 1 | 0 |
| with obsolete | 18 | 11 | 0 |
| with mirrors | 113 | 4 | 0 |
| with mirrors and obsolete | 113 | 17 | 0 |

No chalcogenide glass was affected: none was in the database twice then. With mirrors,
284 of the 2,959 lists showed one material twice; now none does. No other list
changed, except those for the four quartz pages: the same materials, but
transmission is no longer compared, as it had been fused silica's.

Linking shares no values. Only literature pages answer for each other's missing
transmission; a mirror entry neither gives nor takes one. Where a material has a
verified entry in the list, that entry stands for it, with its own figures, and
the mirror's is left out - unless only the mirror's are known to meet the goals.

**Not linked**, because the data does not say it: zinc sulfide in the INFRARED
mirror (`ZNS_BROAD`, `ZNS_IR`, `ZNS_VIS`, `CLEARTRAN`) and in the literature,
whose forms differ and are mostly not stated, so ZnS can still be offered for
ZnS; and moulded glasses (`..._MOLD`), a different index and so another form.

*Pinned by* `tests/test_same_material.py`. The figures of §14 did not change.

## 17. Chalcogenide glasses from the makers' data sheets

`scripts/merge_chalcogenides.py` reads the sheets with
`glassmatch/importers/chalcogenides.py`; nothing is typed in by hand.

| Maker | Glasses | Index | dn/dT as stated |
|---|---|---|---|
| SCHOTT sheets, 2018 | IRG 22, 24, 25, 26, 27 | formula; IRG 26 table | absolute, at 22 °C, 0.6/1-12 µm |
| Vitron sheets, 2020-10 | IG2, 3, 4, 5, 6, 9 | formula; IG3 table | absolute, at 20 °C, 3.4 / 7.0 / 10.6 µm |
| NHG workbook, 2026-08 | IRG201-209 | formula | relative, mean −40…80 °C, 3-14 µm |
| Amorphous Materials, 2024 | AMTIR-1, AMTIR-8 | formula, at 22 and 20 °C | basis not stated: shown, not used |
| LightPath | BD-2, BD6 | table | BD-2: no wavelength or basis; BD6: not parsable |

**Index.** A formula is stored only over the wavelengths where it gives the
maker's own table within 2×10⁻⁴. Vitron's for IG3 misses by up to 1.4×10⁻³ at
12 µm, so the table is used; NHG's for IRG208 holds from 1.53 µm. Tables are read
linearly, and only from the wavelength where that errs by less than 10⁻³. BD6 is
printed to three decimals, too coarse for a band V, so Find Alternatives cannot
offer it; BD-2, IRG 26 and IG3 have four, enough for V where the index changes by
0.01 over the band (BD-2: LWIR only).

**dn/dT at one temperature** (`dn_dt_points.csv`) stands for a span only inside
−30…+70 °C, at its wavelength or between two, and the method says "value at
22 C, not a mean". The d-line column stays empty for these glasses.
NHG heads one column "3 µm/3.39 µm" without saying which; it is stored at 3 µm.

**CTE** is stated over 20…100 °C (SCHOTT, Vitron), −60…120 °C (NHG), 20…120 °C
(CDGM HWS8, 9, 27), 25…100/150 °C (AMTIR) or no range (BD-2), not −30/+70 °C.
Each row names its range and the lens thermal model repeats it. SCHOTT's `.agf`
puts the 20…100 °C figure in its −30/+70 field. Two makers' files disagree with
themselves: IRG 27 is 22.5 on the sheet and 21.0 in the `.agf` (the sheet is used);
CDGM's 20/120 column differs from the `.agf` by up to 3.6×10⁻⁶/K (HWS2: 14.0 against
17.6), and there the `.agf` value stays.

**T_g** is stored under each maker's own term; only AMTIR names a method (dilatometer).

**Coverage** of the 38 current chalcogenide entries (19 before): dn/dT at the
middle of a band 29 (LWIR 29, MWIR 21; before 9 and 1), T_g 34 (11), density 35
(17), CTE 35 (14), Knoop hardness 31 (11). HWS1-7 have none at 4 µm because CDGM's
table starts at 5 µm. LightPath and Amorphous Materials glasses have none that can
be used; HWS27 has none in CDGM's workbook.

**Second pass.** 101 stored values were compared by eye with images of the printed pages
(IRG 22, IRG 27, IG3, AMTIR-8, BD-2, BD6), units included, and 202 NHG values with the
workbook's cells by position. No stored value differed. The pass found two things
the import had wrong, now fixed: IRG 27's T_g (197 °C) was missed, and its printed
index at 10 µm contradicts its own formula (§11).

**Not used**: Umicore (GASIR; copying and storing need written consent), HOYA
(written permission), AMTIR-2 (its sheet is marked confidential), the
hardness and Poisson's ratio of AMTIR-1 and AMTIR-8 (not tied to their labels in the
PDF's text) and BD6's density, T_g, CTE and dn/dT (garbled in the text): read off the
page image they would be typed in from one source, which CONTRIBUTING.md forbids. Vitron, NHG, Amorphous
Materials and LightPath state no terms of reuse; SCHOTT's disclaimer forbids
copying for commercial purposes without permission. Each is quoted in
`sources.csv`. The mirror entries of these makers are unchanged and stay hidden. Two of them,
`INFRARED-AMTIR1` and `LIGHTPATH-BD2`, repeat a maker's entry and are linked to it in
`same_material.py` (§16), so neither is offered as an alternative to the other.

## 18. Optical polymers

Until now every plastic came from a third-party mirror of unknown date and was
hidden by default. `scripts/merge_polymers.py` adds five entries that are not:
measured pages of refractiveindex.info (CC0) for PMMA (two samples),
polystyrene, polycarbonate and Zeonex E48R (Sultanova et al. 2009, 0.44-1.05 µm;
Beadie et al. 2015, 0.42-1.62 µm). They are the properties of a compound or a
measured sample, not of a maker's current grade.

**What they cannot do.** None has density, CTE, T_g, dn/dT or a transmission
spectrum. Like other literature pages they store n at set wavelengths rather
than n_d and V_d, so Find Alternatives compares them at 0.7-1 µm unless a band
is given (`--band 486:588:656` for the visible lines).

**The pages disagree.** V_d worked out from their coefficients is 53.2 and 59.3
for the two PMMA samples (n_d 1.4906 and 1.4925), and 51.8 for E48R, against 56
in the mirror's catalog entry (n_d agrees to 0.001). One-term fits are a likely
part of this. Each page is stored as published.

**No maker's polymer data is added** (terms read 2026-12-25):

| Maker | Reason |
|---|---|
| Zeon Corporation (ZEONEX, ZEONOR) | reuse needs permission: the company's Japanese site (zeon.co.jp) forbids secondary use, such as reproduction or diversion, without it. The US subsidiary's site (zeonsmi.com), which carries the grade sheets, states no terms of reuse either way (its "Terms of Sale" are for customers); that silence is too unclear to set against the parent's prohibition. Adding the grades is easy if Zeon agrees |
| TOPAS, JSR (ARTON), Mitsui Chemicals (APEL), Osaka Gas Chemicals (OKP), Mitsubishi Chemical, Röhm (PLEXIGLAS) | reuse needs written permission |
| Mitsubishi Gas Chemical (Iupizeta), Teijin, Covestro | personal or non-commercial use only |
| Kuraray, Asahi Kasei, Sumitomo Chemical, Denka, Trinseo, SABIC, INEOS Styrolution | no terms of reuse found or readable; nothing was taken |

The mirror's polymer entries are unchanged and stay hidden. Its `E48R` is linked
to the measured E48R page in `same_material.py` (§16).
*Pinned by* `tests/test_polymer_pages.py`.

## 19. T_g and relative cost of the optical glasses

**One quantity.** Each maker's own document describes T_g as read from the
thermal expansion curve, so the values may be compared. Rates and samples differ
or are not stated: a few °C between makers mean nothing (the score counts 25 °C
as one step).

| Maker | What its T_g is | Read in |
|---|---|---|
| SCHOTT | ISO 7884-8 (dilatometer) | workbook, sheet "Description"; TIE-31 |
| OHARA | from the expansion curve; viscosity about 10¹³ dPa·s | Technical Information 06/2017, 3.4 |
| HOYA | crossing of the two tangents of the expansion curve; about 10¹³·³ dPa·s | catalogue copy hosted by a university, 4.1 |
| HIKARI | crossing of the two straight parts, 4 °C/min, JOGIS 08 | catalogue 2023, 5(1) |
| CDGM | crossing of the two straight parts, GB/T 7962.16 | CDGM202609.pdf, 4.2 |
| SUMITA | crossing of the two straight parts | data book Ver. 14.01, 3.2 |

The yielding or sag point (At, Ts) is another quantity: it is stored under its
own name for the makers whose workbooks give it, and SUMITA's is not read.

**SUMITA** is new: T_g of 124 glasses and the production frequency (A very high,
B high, C low) of 43, from its workbook Ver. 14.02.01 (2026-11-26), by
`scripts/merge_agf.py --only SUMITA-XLSX-2026-11-26`. The other 83 current
entries, mostly the moulded "(M)" and "(S)" ones, are not in the workbook and
stay without T_g; nothing is copied from the base glass.
*Second pass:* a separate reader of the file's XML gives the same 124 T_g and 43
letters, and n_d and V_d agree with the `.agf` for all 124. The workbook prints
no unit; SUMITA's printed data sheets of six glasses (K-CaFK95, K-PFK80,
K-PFK85, K-GFK68, K-GFK70, K-PBK40) show the same T_g and letter, in °C.

**Effect on Find Alternatives.** 545 of 2,983 lists change order, 18 of them the
first entry; no list gains or loses a material. Against the makers' own
cross-references (§14, 2,057 searches) the stated partner is first among its
maker's glasses 1601 times (before 1602), in the first three 1995 (1997); among
all alternatives, first 408 (405), in the first three 1141 (1130), in the first
ten 1937 (1932). A little better overall and slightly worse within a maker. The
settings tables of §14 were not run again.

| Current glasses with a value | T_g before | now | Relative cost (unchanged) |
|---|---|---|---|
| SCHOTT | 161 of 167 | 161 | 109 |
| OHARA | 161 of 184 | 161 | 151 |
| HOYA | 238 of 239 | 238 | 0 |
| HIKARI | 155 of 155 | 155 | 0 |
| SUMITA | 0 of 207 | 124 | 0 |
| CDGM | 314 of 315 | 314 | 315 |

**Published but not stored** (terms read 2026-12-25):

* OHARA: its GmbH's legal notes require the owner's prior consent for
  reproduction; its other sites say "All rights reserved". Its pocket catalogue
  of May 2023 prints T_g for 18 of the 23 glasses without one (not for PBM2R,
  S-BAL35R, S-BSL7R, SK-1300, SK-1310). Its Melt Frequency & Pricing Guide 2026
  prints a price for 24 of the 33 without a relative cost, but it is another
  edition: S-BSL7 is 1.0 in both, and 130 of the 131 glasses in both differ
  (S-LAH79: 46.5 there, 100.2 stored). The two cannot be mixed.
* SCHOTT: its disclaimer forbids copying for commercial purposes. The six
  without T_g (AF32ECO, B270, D263TECO, IRG23, REALVIEW 1.9 and 2.0) are not in
  its workbook; data sheets of AF 32 eco, D 263 T eco and B 270 list one. The
  workbook prices preferred glasses only, relative to N-BK7, and has none that is
  missing here. It also gives a melting frequency (5 lowest to 1 highest).
* HOYA, HIKARI and SUMITA: no relative cost found for a current glass. HOYA's
  `.agf` has one for 12 discontinued glasses.

**SUMITA's terms.** Neither its site nor the workbook states any terms of reuse
(only a copyright line). Its data book and HIKARI's catalogue, both PDFs, are
locked against copying text: the definitions above were read on screen and no
value is taken from them.
*Pinned by* `tests/test_maker_xlsx.py`, `tests/test_durability_supply.py`.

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
  and not for a particular vendor's grade, or orientation where none is stated.
* Abrasion, grindability and chemical-resistance classes are each maker's own
  scale; GlassMatch shows them per glass and does not compare them across
  makers, except resistance classes from one and the same test (§15).
