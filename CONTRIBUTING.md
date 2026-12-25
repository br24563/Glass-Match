# Contributing to GlassMatch

GlassMatch is a scientific instrument, so the contribution bar is different from a
typical app: **a number without a source is a defect.** Please read the rules below
before opening a pull request.

## The one non-negotiable rule

> Every manufacturer-derived value must be traceable to a real, citable source.

Accepted: manufacturer catalogs and `.agf` files, manufacturer datasheets, official
technical documents, or authoritative published references (with a URL or citation).

Not accepted: values copied from forums, vendor marketplace listings, AI-generated
numbers, values "typical for this glass type", or anything you cannot attribute. If
you are unsure whether a number is manufacturer-reported or derived, say so in the
notes and label it `data_type=calculated` — guessing is worse than a gap.

Values typed in by hand are accepted in one place only,
`data/normalized/material_properties.csv` (crystal bulk properties and dn/dT
that no catalog file gives), and only when **two independent sources** (a
maker's datasheet, a government report or an openly readable paper) state the
same value: put the first in `source_id`, the second in `confirmed_by` /
`confirmed_value`, copy the stated conditions (temperature, indenter load,
orientation) into `conditions` or `temperature`, and add both sources to
`sources.csv` with their URL, access date and terms. **A source whose terms
forbid reproducing its content, or require permission, is not used**, neither
as source nor as confirmation; Crystran, TYDEX and Coherent are such sources.
(The TYDEX and Edmund Optics rows entered before this rule await a decision.)
Two publications that copy one table are one source. A calculated X-ray
density may confirm a measured one, is labelled as calculated, and never
stands as the measured value. A CTE needs a stated temperature inside
-30 ... +70 °C. A CTE, hardness or dn/dT of an anisotropic crystal states its
axis in `axis` (CTE `parallel c` / `perpendicular c`; dn/dT `o` / `e`;
`average` or `not stated` otherwise): it is shown with that axis and is never
the isotropic value that is scored. Mohs is not Knoop. Fused silica and
crystal quartz are separate materials (`Fused silica`, `Crystalline quartz`),
assigned page by page in `SILICA_PAGES`; a page that states no form gets
neither, and a thin-film page is listed in `NOT_BULK`. A dn/dT row
states wavelength, temperature and basis (`not stated` if the source gives
none) and is used only when all three are stated, with the temperature inside
that range: at that wavelength, or linearly between two wavelengths of one
source, never outside them or across a disputed one. Sources agree within 1 %
for density, 5 % for CTE and hardness, and for dn/dT within 5 % or 0.5e-6/K,
whichever is larger, with the same sign. An `absorption_coefficient` row
(1/cm) is a point at one `wavelength_um`, with its temperature (or `not
stated`) and the sample and method in `conditions`; sources agree within 10 %.
It is only shown: never spread over a band or turned into a transmission. An
upper limit ("less than") is not a value and is not entered. Where good
sources differ by more,
the row carries both values with `disputed` = `yes`: it is shown in Glass
Detail and `info`, and never scored or filtered on. `pytest
tests/test_material_properties.py` refuses a row that breaks a rule. Never
enter a value from memory, a handbook you have not opened, or one source.

Missing data is fine. Fabricated data is not. A glass with three sourced properties
is useful; a glass with fifteen invented ones is actively harmful.

## Development setup

```text
git clone https://github.com/br24563/Glass-Match.git
cd Glass-Match
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m streamlit run app.py
```

Or just double-click `start.bat` on Windows (creates the venv and installs
dependencies on first run).

Run the tests before pushing:

```text
.venv\Scripts\python -m pytest tests -q
```

## Adding a manufacturer (Zemax `.agf` catalogs)

The intended path requires **no Python changes** — you add data, not code.

1. **Download the catalog** from the manufacturer. Do not commit the `.agf` file
   itself; manufacturer catalogs are redistribution-limited. Save it to
   `data/manufacturers/<MANUFACTURER>/` (gitignored) or anywhere outside the repo.
2. **Register the download** by adding an entry to `glassmatch/importers/catalogs.py`
   (`manufacturer`, `download_url`, `hint`, `license_note`). This is the only code
   change, and it is pure configuration.
3. **Import it** either way:
   - *App (recommended)*: run GlassMatch, open the **Import / Export** tab, choose the
     manufacturer, upload the `.agf`, review the flagged-issues table, and download
     the normalized JSON.
   - *Script*: register the file in `scripts/merge_agf.py` (`SOURCES` or
     `GITHUB_FILES`), then `python scripts/merge_agf.py --only <SOURCE_ID>`
     (or `--all`). Idempotent — re-running replaces only that source's rows.
     It then runs `scripts/clean_transmission.py` (duplicate/conflict ledgers)
     and `scripts/verify_ir_dispersion.py` for you.
4. **Add a `sources.csv` row** with `source_id`, `source_name`, `source_url`,
   `access_date`, and a `license` note. State plainly whether the data came from the
   manufacturer's own site or a third-party mirror.
5. **Open a PR** with the CSV diff and fill in the PR checklist.

The importer handles UTF-8 and UTF-16 files, multi-line coefficient records, and
duplicate glass names (status-flag suffixes). It cross-checks each n_d against the
Sellmeier coefficients it parsed and flags mismatches above 0.002.

## Adding individual glasses or properties

Edit `data/normalized/properties.csv` directly:

```text
glass_id,property,value,unit,reference_wavelength,data_type,source_id,notes
SCHOTT-N-BK7,density,2.51,g/cm3,,manufacturer,SCHOTT-DS-2025,June 2025 datasheet
```

- `glass_id` must already exist in `glasses.csv` (format `<MANUFACTURER>-<CODE>`).
- `data_type` is one of `manufacturer`, `calculated`, `interpolated`, `user_imported`
  (`datasheet (transcribed)` belongs to `material_properties.csv` only).
- Use `reference_wavelength` for anything wavelength-dependent (n_d = 587.6 nm).
- Units follow `glassmatch/database.py` (`PROPERTY_UNITS`); use nm internally and
  µm only where the source reports µm.

Run the app's **Data Sources → Data quality report** afterwards, or
`pytest tests -q`, to catch out-of-range values before pushing.

## Spectral data

`data/normalized/transmission.csv`:

```text
glass_id,wavelength_um,value,value_unit,thickness_mm,data_type,source_id,notes
SCHOTT-N-BK7,0.4,0.912,1,10,manufacturer,SCHOTT-AGF-2025-06,IT record
```

Transmission is stored as a **fraction (0–1)**, with the measurement thickness
recorded explicitly, because internal transmittance is meaningless without it.

If a source lists the same wavelength twice with different values, do **not**
choose one. The importer quarantines every row of that key and reports it in the
flagged-issues table; keep the displaced values in
`data/normalized/transmission_conflicts.csv` so the decision stays auditable.
To re-check the shipped data: `python scripts/clean_transmission.py --dry-run`.

**Where the catalogs come from.** Manufacturer files go in
`data/staging/official/<maker>/` (gitignored); `scripts/merge_agf.py`'s
`CATALOGS` list names each file, its download page and publication date, and
which mirror file it supersedes. To refresh a maker, download the new file
from the page in `glassmatch/importers/catalogs.py`, update its `CATALOGS`
entry (file name, source_id with the new date, `published`, `accessed`) and
re-run the merge. HIKARI ships an Excel workbook rather than an `.agf`; it is
read by `glassmatch/importers/hikari_xlsx.py`.

**Replacing the HOYA mirror.** HOYA's data workbook currently comes from a
third-party mirror (`HOYA-XLSX-2026-04-01-MIRROR`) because
hoya-opticalworld.com refused connections when last tried (2026-11-06).
With HOYA's own file: put it in `data/staging/official/hoya/`, point the HOYA
entry of `PROPERTY_SOURCES` in `scripts/merge_agf.py` at it (new `sid`
without `-MIRROR`, HOYA's URL, `published`, `accessed`, and drop the mirror
`license` note), then run `python scripts/merge_agf.py --all` and
`python scripts/merge_dndt.py`.

**After any data change**, run `python scripts/validate_against_datasheets.py`
(refreshes `docs/VALIDATION.md` and its CSV) and commit the regenerated
`data/normalized/MANIFEST.json` - the merge scripts rebuild it, CI checks it.
A release bumps `glassmatch.__version__`, moves the CHANGELOG's Unreleased
section under the new version with its data version, and is tagged
`vX.Y.Z`.

**Rebuilding the whole database** from the staged sources is two commands,
in this order: `python scripts/extract_schott_irg.py` (SCHOTT's IRG datasheet
tables, only when those PDFs change; needs `pypdf`), `python scripts/merge_agf.py --all`, then
`python scripts/merge_refractiveindex.py`, then `python scripts/merge_dndt.py`
(the makers' measured dn/dT tables; check them with
`python scripts/validate_dndt.py`), and last `python scripts/merge_chalcogenides.py`
(data sheets of infrared glasses; needs `pypdf`), then
`python scripts/merge_polymers.py` (ZEONEX sheets and measured polymer pages;
needs `pypdf`). Each re-runs
`scripts/verify_ir_dispersion.py`, which needs both the catalog rows and the
refractiveindex.info reference pages. Both merges keep the CSVs sorted, so the
diff shows only what actually changed.

**Dispersion coefficients are judged in their own formula.** Every `.agf` NM
record names its equation (field 2: 1 = Schott, 2 = Sellmeier-1, 13 =
Extended 3 ...). Never evaluate a CD row as Sellmeier unless the record says
so; the importer verifies each fit against the catalog n_d *and* V_d and
archives what fails.

## Code changes

- Matching, database, and spectra layers are importable and testable without
  Streamlit — keep it that way. UI code belongs in `app.py`.
- New properties should flow through the existing schema; do not special-case a
  manufacturer in matching or plotting.
- Add a test for anything you change. Keep `tests/` green.
- Match the existing style: module docstrings, `from __future__ import annotations`,
  type hints on public functions, comments explaining *why*.

## Licensing of contributed data

By contributing data you confirm it is legally redistributable, or that the PR only
adds a documented download procedure. Include the license or usage terms in the
`sources.csv` row. Do not scrape behind authentication, CAPTCHAs, paywalls, or robots
restrictions; do not bypass access controls.

## Reporting bugs

Use the bug report template. If the bug is about a *value* in the database, name the
glass and the property — a wrong number is the highest-priority bug this project can
have, and we will trace it back to its source.

## Code of conduct

Be precise, be fair, and assume the other person was trying to help. Disagreements
about data get settled by pointing at the source document, not by seniority.
