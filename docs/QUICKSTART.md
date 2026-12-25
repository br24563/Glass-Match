# GlassMatch quickstart

Common jobs, each in the web app and on the command line. Start the app
with `python -m streamlit run app.py` (or `start.bat` on Windows); the
command line is `glassmatch` (or `python -m glassmatch`).

Every number GlassMatch shows says where it came from: **manufacturer**
(the maker's catalog), **literature** (a published measurement) or
**calculated** (computed by GlassMatch from stored data, never outside the
range its source states). Missing data is shown as missing, not as a failure,
unless you tick *Require available data*.

## 1. Find a glass for a set of requirements

**App:** sidebar → set the n_d and V_d ranges, the wavelength band and the
minimum transmission, then read the *Search & Compare* tab (Ranked matches). The
*Compatibility Score* is a weighted match to your requirements (expand
*Score breakdown* on *Glass Detail* to see each part); the *supply* column
lists catalog facts that make a glass hard to buy (obsolete, made on request,
rarely melted, expensive).

**CLI:**

```text
glassmatch search --nd 1.5:1.55 --vd 60:70 --preferred --top 10
glassmatch info N-BK7 --maker SCHOTT          # every property with its source
```

Glasses known only from a third-party mirror of unknown date (Corning, LZOS,
RPO, several IR makers) are hidden by default: tick *Include unverified
mirrors* or pass `--include-mirrors` to see them. A material that is also there
from a better source is listed once, from that source.

## 1b. Find an alternative to a material

**App:** *Find Alternatives* tab → pick the material to replace. Every material
is in the list, obsolete ones included. **CLI:**

```text
glassmatch alternatives SCHOTT-SF6
glassmatch alternatives SCHOTT-BK7 --other-makers  # not from SCHOTT
glassmatch alternatives IRG24 --band LWIR          # n and V at 8/10/12 um
glassmatch alternatives RII-CAF2-MALITSON --csv caf2.csv
```

Index and dispersion decide what is listed. The other properties are compared
and shown as alternative minus original: *differs in* names those outside their
limit, *not compared* those one of the two has no value for. *Closeness* (0-100)
is scored only on what both have, so read it with the *compared* count. Rows
marked *outside* are the nearest materials beyond the index and V limits, added
when few are inside. For a glass in an actual lens, see section 5.

**Like this one, but better in something.** In the app, choose *But it must
be*; on the command line, `--but`:

```text
glassmatch alternatives SCHOTT-N-SF6 --but lighter
glassmatch alternatives SCHOTT-N-SF6 --but cheaper uv=5     # both; UV edge 5 nm lower
glassmatch alternatives SCHOTT-N-SF6 --but lighter=0.15 --tol-v 8 --tol-n 0.03
```

The goals are `lighter`, `cheaper`, `clearer`, `uv`, `low-cte`, `low-dndt` and
`low-tg`. *Gains* is the improvement and *trade-offs* what gets worse. A star
marks the best trade-offs: nothing else listed gains as much and stays as
close. If little is found, widen the index and V limits, as in the last line.
Relative cost is each maker's figure against its own reference glass, and only
SCHOTT, OHARA and CDGM publish one: other makers' glasses are listed as
*unknown*.

For durability there are `acid-resistant`, `alkali-resistant` (detergent too),
`climate-resistant` (humid air and water) and `stain-resistant`, and
`easier-supply`:

```text
glassmatch alternatives SCHOTT-N-SK16 --but acid-resistant climate-resistant
glassmatch alternatives SCHOTT-N-SK16 --but acid-resistant=3      # three classes
glassmatch alternatives SCHOTT-BK7 --but easier-supply
```

- A lower class resists better: *53.3 to 2.2 (ISO 8424)* is an improvement. The
  test is named because makers use different ones, and numbers from different
  tests say nothing about each other. Such glasses are listed last, as
  *unknown (tests differ)*: compare their datasheets, or ask the makers.
- Durability classes that get worse by a class or more are among the
  *trade-offs*, by kind of attack.
- *Easier supply* is what the makers state, not stock or lead time: still made
  against no longer made; CDGM's, HIKARI's or SUMITA's melt frequency, each
  within that maker; SCHOTT's or OHARA's glasses made on request against its preferred ones.
  For a glass that is still made, another maker's is therefore *unknown*.

**When nothing is found.** If no material is inside the limits and known to meet
the goals, up to four changes are suggested, the smallest first. Each is one
change that is enough by itself, with the value to set and what it adds:

```text
glassmatch alternatives CDGM-HWS9
  to find some, change ONE of these:
    --tol-v 41
        Set the V limit to 41 (now 23.7, 1.7 times as wide): adds Gallium arsenide
```

In the app, *Apply* sets it for you. A suggestion can be a wider index or V limit
(both only when neither is enough), a smaller improvement, giving up one goal, or
including materials known only from a third-party copy of unknown date or no
longer made. Read "14 times as wide" as a warning: that is the nearest there is,
not a close match. With a goal, limits more than three times as wide are not
tried, except past 2.5 µm.

**A whole list.** In the app, choose *A list* on the *Find Alternatives* tab and
paste it or upload a file. On the command line, give several names or the file:

```text
glassmatch alternatives SCHOTT-BK7 N-SF6 IRG24
glassmatch alternatives parts.csv --csv answer.csv
glassmatch alternatives lens.zmx --other-makers --top 5
```

A list is one name per line, or a table with a column headed *glass* or
*material* (and *maker*, if names are shared). A lens file (`.zmx`, `.seq`,
`.json`) gives its glasses. The settings are the same for every material, and
each answer is the one you would get by searching for it alone.

You get a summary with one row per material, then the first few alternatives to
each. The CSV has everything: one row per original and alternative, with units,
the settings and the data version. A blank is a missing value. A name that is
unknown, or shared by several makers, is reported with the choices and does not
stop the rest: put the id (`SCHOTT-BK7`) in the list, add a maker column, or use
`--maker SCHOTT` for all the shared names. The command returns 1 when something on
the list has no answer. At most 500 names are taken at once.

## 2. Two wavelength bands at once (e.g. visible and LWIR)

**App:** sidebar → *Additional wavelength bands (all must be met)* → add
9000–10000 nm next to 400–700 nm. Tick *Require available data*: most oxide
glasses have no transmission data past ~2.5 µm and would otherwise appear as
"missing". Each band gets its own column; the transmission figure is the
worst band.

**CLI:**

```text
glassmatch search --band 0.4:0.7 --band 9:10 --tmin 80 --require-data
```

A band value needs at least two samples spanning half the band, and a
reflection-only (Fresnel) estimate is never counted as transmission.
Values are internal transmittance (bulk only) unless you pick *Uncoated
blank* in the sidebar or `--basis external`, which adds the reflection at
both surfaces for every material alike.

A crystal is listed once, by its best-ranked published measurement, with
the number of measurements it stands for (`--all-pages`, or untick *One row
per crystal*, to see each). Materials with no catalog n_d are judged on n
at a reference wavelength - the band centre on the command line unless
`--n-ref` sets it - and the output says so.

Not sure of the exact name? `glassmatch find 517642`, `glassmatch find
NBK7` or `glassmatch find "fused silica"` list what a glass code, a name or
a crystal can mean.

## 3. Index at another temperature or in vacuum

**App:** *Glass Detail* → *Index at temperature n(λ, T, p)*: set the
temperature, the air pressure (0 = vacuum) and relative / absolute.

**CLI:**

```text
glassmatch n N-BK7 587.6 -T -20 --maker SCHOTT        # relative to air at -20 C
glassmatch n N-BK7 587.6 --pressure 0 --maker SCHOTT  # in vacuum
glassmatch dndt S-FPL51 1550 --t1 -20 --t2 0 --relative --maker OHARA
```

The SCHOTT dn/dT model is used inside its stated range (−100 … +140 °C,
365 … 1014 nm); elsewhere the maker's measured dn/dT table, when it covers
the span. Nothing is extrapolated, and a note appears when the maker's own
table disagrees with the model.

## 3b. Infrared: dispersion in your band

**App:** sidebar → *Dispersion band* → e.g. *LWIR (8 / 10 / 12 µm)*. The
*Glass Map* then plots n vs V_band and P_band vs V_band, and the *Pair Finder*
ranks doublets with that band's V and P. Set the sidebar wavelength band to
the same band so materials are judged by their transmission there; IR bands
are listed under *Bands that must have transmission data* by default, so
glasses with no data (most oxide glasses past 2.5 µm) are removed.

**CLI:**

```text
glassmatch band --preset LWIR
glassmatch band --triad 3000 4000 5000
glassmatch search --band 8:12 --tmin 50 --require-band-data
```

For an infrared lens, analyse and replace in its own band:

```text
glassmatch lens docs/examples/lwir_doublet.json --design-band LWIR -T 60
glassmatch replace docs/examples/lwir_doublet.json CDGM-HWS2 --design-band LWIR -T 60
```

## 4. Doublet and athermal glass pairs

**App:** *Pair Finder* → rank by low element powers, low secondary spectrum,
apochromat candidates, or *Athermal (mount CTE)* with the mount's CTE and
whether the lens works in air or vacuum. These are thin-lens, first-order
starting points for a lens-design program, not designs.

## 5. Replace an obsolete glass in an existing lens

**App:** *Lens Glass Replacement* → upload the prescription (JSON, CSV, Zemax
.zmx, CODE V .seq). Read the first-order figures (EFL, BFL, axial colour,
secondary spectrum, thermal focus shift for the mount CTE), pick the glass to
replace and how the design adapts:

* **Keep each replaced element's power** (default) - the element is
  re-shaped so its own focal length is unchanged: both curvatures scaled for
  an element in air (its shape is kept), the air-side surface re-solved for
  a cemented one. Ray heights on the elements after it barely move.
* **Keep every curvature.**
* **Re-solve one surface for the system EFL** - restores the focal length,
  but every ray after that surface can move.

The table adds the Petzval change and the largest change of the paraxial
ray height on any surface (how far the rest of the lens is disturbed). Pick a
candidate and download the modified design: the original .zmx or .seq with
only the changed surfaces' curvature and glass lines rewritten, or JSON.

**CLI:**

```text
glassmatch lens docs/examples/triplet.json -T 60 --mount-cte 23.6
glassmatch replace docs/examples/triplet.json              # its obsolete glasses
glassmatch replace docs/examples/doublet.zmx N-SF5 --maker SCHOTT -T 60
glassmatch replace docs/examples/doublet.zmx N-SF5 --maker SCHOTT --use E-FD5 --use-maker HOYA -o new.zmx
glassmatch audit path/to/designs --csv obsolete.csv        # every obsolete glass in a folder
```

This is paraxial screening: it sees focal length, colour and thermal focus,
not spherical aberration, coma or astigmatism. Check any replacement in your
optical design program. Outside −30/+70 °C (the range the catalog CTEs are
measured over) no thermal shift is given unless you pass
`--allow-cte-extrapolation`.

## 6. Check a lens with the lots you actually bought

**App:** *Lens Glass Replacement* -> *Melt data: this design with your
production lots*: upload one or more melt certificates.

**CLI:**

```text
glassmatch melt docs/examples/melt_certificates_example.csv --lens docs/examples/doublet.zmx -T 40
```

A certificate is a CSV, one row per measured line:

```text
glass,maker,lot,line,n,accuracy,temperature_c
N-BK7,SCHOTT,EXAMPLE,F,1.52258,1e-5,20
N-BK7,SCHOTT,EXAMPLE,d,1.51700,1e-5,20
N-BK7,SCHOTT,EXAMPLE,C,1.51452,1e-5,20
```

(Illustrative values. `line` is a line name - i h g F' F e d D C' C r s t - or a wavelength in
nm; a row with line `vd` gives V_d, for certificates that state only n_d
and V_d.) The values in the example file are **illustrative**, generated
from the catalog with a chosen offset - not real certificates.

You get, per lot, the fitted offset and its worst residual, the lot's n_d
and V_d against the catalog's, and for the lens the change in EFL, focus,
axial colour, secondary spectrum and thermal focus shift. A lot is only
used between the shortest and longest wavelength its certificate measured;
a certificate the offset cannot reproduce within its accuracy is refused,
with the residuals. `--agf lots.agf` / `--codev lots.seq` write the lots for
your design program.

## Exporting

CSV and JSON from the *Search & Compare* tab, a Zemax `.agf` of any selection
(`glassmatch export-agf SCHOTT-N-BK7 OHARA-S-BSL7 -o shortlist.agf`), or a
CODE V private catalog (`glassmatch export-codev N-BK7 E-FD5 -o private.seq`;
indices at the t, C, d, e, F, g, h lines, calculated inside each glass's
range). Every
export records the data version, so a design can cite exactly which numbers
it used. `glassmatch check` confirms the installed data matches its manifest.
