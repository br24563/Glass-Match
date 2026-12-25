"""Properties of crystals, transcribed from cited datasheets and papers.

The literature pages that give a crystal its refractive index
(refractiveindex.info) say nothing about its density, expansion or hardness,
and no parsable catalog does either. `material_properties.csv` holds those
figures, read from vendors' published datasheets and typed in by hand -
the one place in the database where a value is not parsed from a file. So
that it stays trustworthy:

* **Two datasheets must agree.** Vendor pages contain mistakes (one gives
  silicon a Young's modulus of 18.9 GPa, another zinc sulphide the density
  of zinc selenide). A value is entered only when a second, separately
  fetched datasheet states it too, within AGREEMENT of the first; the row
  names both sources and both values. Anything else stays missing.
* **Its own data type.** Rows carry DATA_TYPE, never "manufacturer", and
  rank below every parsed value for the same glass.
* **Conditions travel with the value.** Each row states the temperature or
  test conditions the vendor gives. A CTE is the value at that temperature,
  not the -30/+70 C mean of a glass catalog; it is entered only when that
  temperature lies inside -30 ... +70 C.
* **Material, not measurement.** A row belongs to a material (the
  `glass_family` of its literature pages; fused silica and crystalline
  quartz, which share one, are told apart page by page). It is attached to
  the pages that describe that material as a bulk solid near room
  temperature: not thin films (NOT_BULK), and not pages measured at a
  stated temperature outside 15-30 C (silicon at 10 K has another density
  and expansion).
* **An axis value is never the isotropic one.** In an anisotropic crystal,
  CTE, hardness and dn/dT state an axis. CTE and hardness rows with an axis
  are shown, never scored or filtered on. dn/dT of the ordinary (o) or
  extraordinary (e) index is used on the page of that ray only. A source
  that gives an average, or no axis, is recorded so and only shown.

Two more rules cover dn/dT and disagreement:

* **dn/dT has conditions.** A dn/dT row states its wavelength, temperature
  and basis (absolute or relative to air), or "not stated". The program uses
  it only when all three are stated and the temperature lies in the CTE
  range: at that wavelength, or linearly between two wavelengths of one
  source, never outside them and never across a disputed one. Other rows are
  shown but not used.
* **Disputed is shown, never used.** Where two good sources differ by more
  than the tolerance, the row carries both values with `disputed` = "yes".
  It does not reach `db.properties`, so nothing is scored or filtered on it.
* **A laser-line absorption coefficient is a point.** An
  `absorption_coefficient` row (1/cm) states its one wavelength, temperature
  (or "not stated"), and the sample and method. It is only shown, with them:
  never a property, never spread over a band or interpolated, and no
  transmission is calculated from it.

`attach` adds the scored rows to a loaded database's `properties` table, so every
consumer - search, filters, Glass Detail, the lens thermal model - sees them
with their data type and source like any other property.
"""
from __future__ import annotations

import pandas as pd

FILE_NAME = "material_properties.csv"
DATA_TYPE = "datasheet (transcribed)"
DNDT = "dn_dt"
ABSORPTION = "absorption_coefficient"
SUMMARY_DNDT = "dn_dt_abs_d_20_40"
D_LINE_UM = 0.5875618
BASES = ("absolute", "relative", "not stated")
NOT_STATED = "not stated"

# Largest relative difference between the two datasheets for a value to be
# entered. Density is a property of the compound; expansion and hardness
# depend on temperature, indenter load and orientation, so they agree less.
# Absorption differs between samples; calorimetry states about 10 %.
AGREEMENT = {"density": 0.01, "cte": 0.05, "knoop_hardness": 0.05,
             ABSORPTION: 0.10}
DEFAULT_AGREEMENT = 0.05
# dn/dT passes through zero, where a relative tolerance means nothing:
# agreement is 5 % or 0.5e-6/K (thermal.CHECK_TOL), whichever is larger,
# with the same sign.
DNDT_FLOOR = 0.5

# The catalog CTE range a point value must lie in to be used as `cte`.
CTE_RANGE_C = (-30.0, 70.0)

COLUMNS = ["material", "property", "value", "unit", "wavelength_um",
           "temperature", "basis", "conditions", "data_type", "source_id",
           "confirmed_by", "confirmed_value", "disputed", "notes", "axis"]

# Axes a row may state. Hardness takes the plane or direction as the source
# words it; density has none.
NO_AXIS = ("average", "not stated")
CTE_AXES = ("parallel c", "perpendicular c") + NO_AXIS
RAYS = ("o", "e")
DNDT_AXES = RAYS + NO_AXIS
AXIS_LABELS = {"parallel c": "parallel to c",
               "perpendicular c": "perpendicular to c",
               "o": "ordinary index", "e": "extraordinary index",
               "average": "average, no axis", "not stated": "axis not stated"}

SILICA_FAMILY = "Silicon dioxide (fused silica / quartz)"
FUSED_SILICA = "Fused silica"
QUARTZ = "Crystalline quartz"
# Which form each silica page measured, from the page's own reference and
# comments. A page that does not say, or is a film, is in neither.
SILICA_PAGES = {
    "RII-SIO2-AROSA": FUSED_SILICA,       # "Fused silica"
    "RII-SIO2-FRANTA": FUSED_SILICA,      # "Fused silica SiO2 plate"
    "RII-SIO2-MALITSON": FUSED_SILICA,    # "... of fused silica"
    "RII-SIO2-POPOVA": FUSED_SILICA,      # "amorphous quartz" / silica glass
    "RII-SIO2-GHOSH-E": QUARTZ,           # "quartz crystals"
    "RII-SIO2-GHOSH-O": QUARTZ,
    "RII-SIO2-RADHAKRISHNAN-E": QUARTZ,   # "birefringence ... of quartz"
    "RII-SIO2-RADHAKRISHNAN-O": QUARTZ,
}
ANISOTROPIC = {"Aluminium oxide (sapphire)", "Magnesium fluoride (magnesite)",
               "Lanthanum fluoride", "Tellurium", QUARTZ}

# Pages whose reference describes a thin film, a 2-D layer or a mirror's
# oxide skin although the name does not say so: no bulk value applies.
NOT_BULK = {
    "RII-AL2O3-BOIDIN", "RII-AL2O3-FRANTA", "RII-AL2O3-KISCHKAT",
    "RII-AL2O3-QUERRY", "RII-AL2O3-RODRIGUEZDEMARCOS",
    "RII-AL2O3-ZHUKOVSKY", "RII-GE-AMOTCHKINA", "RII-LAF3-AMOTCHKINA",
    "RII-LAF3-RODRIGUEZ-DEMARCOS", "RII-MGF2-FRANTA",
    "RII-MGF2-RODRIGUEZ-DEMARCOS", "RII-SI-WANG-25C", "RII-TE-CIESIELSKI",
    "RII-TE-GUO-E", "RII-TE-GUO-O", "RII-ZNSE-AMOTCHKINA",
}


def material_of(glass_id: str, family: str):
    """The material name the table's rows use for a literature page, or None
    where the page does not say which form of silica it measured."""
    if family == SILICA_FAMILY:
        return SILICA_PAGES.get(str(glass_id))
    return family


def agrees(prop: str, a: float, b: float) -> bool:
    """Do two sources' values agree within the property's tolerance?"""
    if not (a == a and b == b):
        return False
    tol = AGREEMENT.get(prop, DEFAULT_AGREEMENT)
    if prop == DNDT:
        return a * b >= 0 and abs(a - b) <= max(tol * abs(a), DNDT_FLOOR) + 1e-9
    return abs(a - b) <= tol * abs(a)


def _text(row, key: str) -> str:
    return str(row.get(key, "") or "").strip()


def _number(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def _disputed(row) -> bool:
    return _text(row, "disputed").lower() == "yes"


def read(data_dir) -> pd.DataFrame:
    from pathlib import Path
    path = Path(data_dir) / FILE_NAME
    if not path.exists():
        return pd.DataFrame(columns=COLUMNS)
    return pd.read_csv(path, encoding="utf-8", keep_default_na=False,
                       dtype={"value": float, "confirmed_value": float,
                              "wavelength_um": str, "temperature": str})


def stated_temperature_c(conditions: str):
    """The temperature (C) a conditions string states ('300 K', '25 C'), or
    None when it states none."""
    import re
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*(K|C)\b", str(conditions))
    if not m:
        return None
    v = float(m.group(1))
    return v - 273.15 if m.group(2) == "K" else v


def stated_temperatures_c(conditions: str) -> list:
    """Every temperature (C) stated: both ends of a range ('273...373 K'),
    one for a single value, empty when none is stated."""
    import re
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*(?:\.\.\.|\bto\b)\s*"
                  r"(-?\d+(?:\.\d+)?)\s*(K|C)\b", str(conditions))
    if m:
        off = 273.15 if m.group(3) == "K" else 0.0
        return [float(m.group(1)) - off, float(m.group(2)) - off]
    t = stated_temperature_c(conditions)
    return [] if t is None else [t]


def _in_range(temps) -> bool:
    return bool(temps) and all(CTE_RANGE_C[0] <= t <= CTE_RANGE_C[1] for t in temps)


def problems(table: pd.DataFrame, sources: pd.DataFrame | None = None) -> list:
    """Why rows of the table break its own rules (see the module docstring);
    empty when it is sound. Checked by the test suite on the shipped file."""
    out = []
    known = (set(sources["source_id"].astype(str))
             if sources is not None and not sources.empty else None)
    for i, r in table.iterrows():
        tag = f"row {i + 2} ({r['material']}, {r['property']})"
        prop = r["property"]
        if r["data_type"] != DATA_TYPE:
            out.append(f"{tag}: data_type must be {DATA_TYPE!r}")
        if not r["source_id"] or not r["confirmed_by"]:
            out.append(f"{tag}: needs a source and a confirming source")
        elif r["source_id"] == r["confirmed_by"]:
            out.append(f"{tag}: the confirming source is the same datasheet")
        elif known is not None:
            for s in (r["source_id"], r["confirmed_by"]):
                if s not in known:
                    out.append(f"{tag}: source {s} is not in sources.csv")
        a, b = float(r["value"]), float(r["confirmed_value"])
        tol = AGREEMENT.get(prop, DEFAULT_AGREEMENT)
        if _disputed(r):
            if agrees(prop, a, b):
                out.append(f"{tag}: marked disputed but the two values agree")
        elif not agrees(prop, a, b):
            out.append(f"{tag}: the two datasheets differ by more than "
                       f"{tol:.0%} ({a:g} vs {b:g})")
        if _text(r, "disputed") not in ("", "yes"):
            out.append(f"{tag}: disputed must be empty or 'yes'")
        problem = _axis_problem(r)
        if problem:
            out.append(f"{tag}: {problem}")
        if prop == ABSORPTION:
            out.extend(f"{tag}: {p}" for p in _point_problems(r))
        elif prop == DNDT:
            wl = _text(r, "wavelength_um")
            if wl != NOT_STATED and not (_number(wl) or 0) > 0:
                out.append(f"{tag}: needs a wavelength in um or 'not stated'")
            temp = _text(r, "temperature")
            if temp != NOT_STATED and not stated_temperatures_c(temp):
                out.append(f"{tag}: needs a temperature or 'not stated'")
            if _text(r, "basis") not in BASES:
                out.append(f"{tag}: basis must be one of {', '.join(BASES)}")
        elif prop == "cte" and not _disputed(r):
            if not _in_range(stated_temperatures_c(r["conditions"])):
                out.append(f"{tag}: a CTE needs a stated temperature inside "
                           f"{CTE_RANGE_C[0]:g} ... {CTE_RANGE_C[1]:g} C")
    keys = [(r.get("material"), r.get("property"), _text(r, "wavelength_um"),
             _text(r, "temperature"), _text(r, "basis"), _text(r, "axis"))
            for r in table.to_dict("records")]
    seen = set()
    for i, key in zip(table.index, keys):
        if key in seen:
            out.append(f"row {i + 2}: {key[0]} has {key[1]} twice")
        seen.add(key)
    return out


def _point_problems(r) -> list:
    """What an absorption point lacks: one wavelength, unit, a positive value,
    the temperature (or 'not stated'), and the sample and method."""
    out = []
    if not (_number(_text(r, "wavelength_um")) or 0) > 0:
        out.append("needs one wavelength in um")
    if _text(r, "unit") != "1/cm":
        out.append("an absorption coefficient must be in 1/cm")
    if not (float(r["value"]) > 0 and float(r["confirmed_value"]) > 0):
        out.append("an absorption coefficient must be positive (an upper "
                   "limit is not a value)")
    temp = _text(r, "temperature")
    if temp != NOT_STATED and not stated_temperatures_c(temp):
        out.append("needs a temperature or 'not stated'")
    if not _text(r, "conditions"):
        out.append("needs the sample and method in conditions")
    return out


def _axis_problem(r):
    material, prop, axis = r["material"], r["property"], _text(r, "axis")
    if material == SILICA_FAMILY:
        return "name fused silica or crystalline quartz, not the family"
    if prop == "density":
        return "density has no axis" if axis else None
    if material in ANISOTROPIC:
        if not axis:
            return "needs an axis (or 'average' / 'not stated') in this crystal"
    elif axis and prop in ("cte", DNDT):
        return "this material is isotropic: no axis"
    allowed = {"cte": CTE_AXES, DNDT: DNDT_AXES}.get(prop)
    if axis and allowed and axis not in allowed:
        return f"axis must be one of {', '.join(allowed)}"
    return None


def _applies(name: str) -> bool:
    """A literature page that describes the bulk material near room
    temperature: not a thin film, not measured far from room temperature."""
    from glassmatch.band import at_room_temperature
    low = str(name).lower()
    return "film" not in low and at_room_temperature(name)


def states_bulk(glass_id: str, name: str, family: str) -> bool:
    """Is a literature page known to describe the material as a bulk solid?
    Not a thin film, nor a silica page that does not say which form it is."""
    return (str(glass_id) not in NOT_BULK and "film" not in str(name).lower()
            and material_of(glass_id, family) is not None)


def _pages(glasses: pd.DataFrame, material: str, isotropic: bool) -> pd.DataFrame:
    """The literature pages a material's row applies to."""
    g = glasses[(glasses["manufacturer_id"].astype(str) == "RII")
                & ~glasses["glass_id"].astype(str).isin(NOT_BULK)]
    mine = [material_of(i, f) == material for i, f in
            zip(g["glass_id"].astype(str), g["glass_family"].astype(str))]
    g = g[pd.Series(mine, index=g.index, dtype=bool)
          & g["glass_name"].map(_applies).astype(bool)]
    if isotropic and "optic_axis" in g.columns:
        g = g[g["optic_axis"].fillna("").astype(str) == ""]
    return g


def point_value(rows: list, wavelength_um: float):
    """The dn/dT one material's rows give at a wavelength: tabulated there
    (within 0.5 nm), or linear between two wavelengths of the same source,
    temperature and basis with no disputed wavelength between them. Returns
    (value, row, how) or (None, None, reason); `row` is one of those used."""
    from glassmatch.thermal import LINE_TOL_UM
    usable, disputed = [], []
    for r in rows:
        wl = _number(r.get("wavelength_um"))
        if wl is None or _text(r, "axis") in NO_AXIS:
            continue
        if _disputed(r):
            disputed.append(wl)
        elif (_text(r, "basis") in ("absolute", "relative")
              and _in_range(stated_temperatures_c(r.get("temperature")))):
            usable.append((wl, r))
    nm = wavelength_um * 1000
    for wl, r in usable:
        if abs(wl - wavelength_um) <= LINE_TOL_UM:
            return float(r["value"]), r, f"tabulated at {wl * 1000:g} nm"
    if any(abs(w - wavelength_um) <= LINE_TOL_UM for w in disputed):
        return None, None, f"the sources disagree at {nm:g} nm"
    groups = {}
    for wl, r in usable:
        key = (r["source_id"], _text(r, "temperature"), _text(r, "basis"))
        groups.setdefault(key, []).append((wl, r))
    best = None
    for pts in groups.values():
        below = [p for p in pts if p[0] < wavelength_um]
        above = [p for p in pts if p[0] > wavelength_um]
        if not below or not above:
            continue
        lo, hi = max(below, key=lambda p: p[0]), min(above, key=lambda p: p[0])
        if any(lo[0] <= w <= hi[0] for w in disputed):
            continue
        if best is None or hi[0] - lo[0] < best[1][0] - best[0][0]:
            best = (lo, hi)
    if best is None:
        return None, None, (f"no usable dn/dT value at {nm:g} nm, or two of one "
                            "source around it (not extrapolated)")
    (w1, r1), (w2, r2) = best
    f = (wavelength_um - w1) / (w2 - w1)
    v = float(r1["value"]) + f * (float(r2["value"]) - float(r1["value"]))
    return v, r1, (f"interpolated linearly between {w1 * 1000:g} and "
                   f"{w2 * 1000:g} nm")


def rows_for(glasses: pd.DataFrame, table: pd.DataFrame) -> pd.DataFrame:
    """properties.csv-shaped rows: each scored material row, once per
    literature page it applies to. A direction-dependent property (cte) is
    left off the single-ray pages of a birefringent crystal. Disputed rows
    are left out. dn/dT reaches the summary column only where the material
    has a usable absolute value at the d line."""
    cols = ["glass_id", "property", "value", "unit", "reference_wavelength_nm",
            "data_type", "source_id", "notes"]
    if table.empty or glasses.empty:
        return pd.DataFrame(columns=cols)
    out, dndt = [], {}
    for r in table.to_dict("records"):
        axis = _text(r, "axis")
        if r["property"] == DNDT:
            if axis not in NO_AXIS:
                dndt.setdefault((r["material"], axis), []).append(r)
            continue
        # A point says nothing about a band; an axis value is never the plain one.
        if r["property"] == ABSORPTION or _disputed(r) or axis:
            continue
        note = "; ".join(p for p in (
            f"conditions: {r['conditions']}" if r["conditions"] else
            "conditions not stated by the vendor",
            f"confirmed by {r['confirmed_by']} ({r['confirmed_value']:g})",
            "transcribed from the vendor's datasheet; a property of the "
            "material, not of this measurement", r["notes"]) if p)
        for gid in _pages(glasses, r["material"], r["property"] == "cte")["glass_id"]:
            out.append({"glass_id": str(gid), "property": r["property"],
                        "value": float(r["value"]), "unit": r["unit"],
                        "reference_wavelength_nm": float("nan"),
                        "data_type": r["data_type"], "source_id": r["source_id"],
                        "notes": note})
    for (material, ray), rows in dndt.items():
        absolute = [r for r in rows
                    if _disputed(r) or _text(r, "basis") == "absolute"]
        v, used, how = point_value(absolute, D_LINE_UM)
        if v is None:
            continue
        note = (f"calculated: {how}; point value at {used['temperature']}, not a "
                f"+20/+40 C mean; confirmed by {used['confirmed_by']}")
        pages = _pages(glasses, material, not ray)
        if ray:
            pages = pages[pages["optic_axis"].fillna("").astype(str) == ray]
        for gid in pages["glass_id"]:
            out.append({"glass_id": str(gid), "property": SUMMARY_DNDT,
                        "value": round(v, 3), "unit": "1e-6/K",
                        "reference_wavelength_nm": D_LINE_UM * 1000,
                        "data_type": "interpolated",
                        "source_id": used["source_id"], "notes": note})
    return pd.DataFrame(out, columns=cols)


def _shown_on(r: dict, ray: str) -> bool:
    """Does a row belong on a page of this ray ('o', 'e' or '')? dn/dT of one
    index belongs to that ray only; an isotropic CTE or dn/dT never to a ray."""
    axis = _text(r, "axis")
    if r["property"] == DNDT and axis in RAYS:
        return axis == ray
    if r["property"] in ("cte", DNDT) and not axis:
        return not ray
    return True


def material_rows(db, glass_id: str, prop: str | None = None) -> list:
    """The table rows that apply to one literature page (optionally only one
    property's), including disputed ones."""
    table = db.__dict__.get("material_properties")
    if table is None or table.empty:
        return []
    row = db.get_glass_row(str(glass_id))
    if row is None:
        return []
    cache = db.__dict__.setdefault("_material_rows", {})
    gid = str(glass_id)
    if gid not in cache:
        one = db.glasses[db.glasses["glass_id"].astype(str) == gid]
        material = material_of(gid, str(one["glass_family"].iloc[0]))
        ray = (str(one["optic_axis"].fillna("").iloc[0])
               if "optic_axis" in one.columns else "")
        if material is None or _pages(one, material, False).empty:
            cache[gid] = []
        else:
            cache[gid] = [r for r in table[table["material"] == material]
                          .to_dict("records") if _shown_on(r, ray)]
    return [r for r in cache[gid] if prop is None or r["property"] == prop]


def describe(db, glass_id: str) -> list:
    """[(headline, detail), ...] for the values that are not ordinary
    properties: every dn/dT row and absorption point, every value that states
    an axis, and every disputed value of any property."""
    out = []

    def source(sid):
        s = db.get_source_row(str(sid))
        if s is None:
            return str(sid)
        return f"{s['source_name']} ({sid}) | license: {s['license']} | {s['source_url']}"

    for r in material_rows(db, glass_id):
        prop, axis = r["property"], _text(r, "axis")
        if prop not in (DNDT, ABSORPTION) and not axis and not _disputed(r):
            continue
        label = {"dn_dt": "dn/dT", "cte": "CTE", "density": "density",
                 "knoop_hardness": "Knoop hardness"}.get(prop, prop)
        if axis:
            label += f" ({AXIS_LABELS.get(axis, axis)})"
        value = f"{r['value']:g} {r['unit']}"
        if prop == ABSORPTION:
            label = ("absorption coefficient at "
                     f"{_number(r['wavelength_um']):g} um")
            temp = r["temperature"]
            value += (f", {r['conditions']}, temperature {temp}")
        elif prop == DNDT:
            wl = _number(r["wavelength_um"])
            label += (f" at {wl:g} um" if wl is not None
                      else " (wavelength not stated)")
            value += (f", temperature {r['temperature']}, basis {r['basis']}")
        elif r["conditions"]:
            value += f", {r['conditions']}"
        if _disputed(r):
            status = "disputed, not used for scoring or filtering"
            value = (f"{value} ({r['source_id']}) vs {r['confirmed_value']:g} "
                     f"({r['confirmed_by']})")
            if prop == ABSORPTION:
                status += "; one wavelength, not used over a band"
        elif prop == ABSORPTION:
            status = "shown only: one wavelength, not used over a band"
            value += f"; confirmed by {r['confirmed_by']} ({r['confirmed_value']:g})"
        elif axis and (prop != DNDT or axis in NO_AXIS):
            why = ("the source states no single axis" if axis in NO_AXIS
                   else "direction-dependent")
            status = f"shown only: {why}, not used for scoring or filtering"
            value += f"; confirmed by {r['confirmed_by']} ({r['confirmed_value']:g})"
        else:
            usable = (_number(r["wavelength_um"]) is not None
                      and r["basis"] != NOT_STATED
                      and _in_range(stated_temperatures_c(r["temperature"])))
            status = ("used for dn/dT" if usable else
                      "shown only: conditions incomplete")
            value += f"; confirmed by {r['confirmed_by']} ({r['confirmed_value']:g})"
        detail = "; ".join(p for p in (r["notes"], source(r["source_id"]),
                                       "second source: " + source(r["confirmed_by"]))
                           if p)
        out.append((f"{label}: {value} [{status}]", detail))
    return out


def attach(db, table: pd.DataFrame | None = None) -> int:
    """Add the material rows to db.properties (once); returns how many
    property rows were added. A page that already has a value for a
    property from any other source keeps it and gets no datasheet row."""
    if db.__dict__.get("_material_properties_attached"):
        return 0
    table = read(db.data_dir) if table is None else table
    db.__dict__["material_properties"] = table
    db.__dict__["_material_properties_attached"] = True
    new = rows_for(db.glasses, table)
    if new.empty:
        return 0
    old = db.properties[db.properties["glass_id"].isin(new["glass_id"])]
    have = set(zip(old["glass_id"].astype(str), old["property"].astype(str)))
    new = new[[(g, p) not in have for g, p in zip(new["glass_id"], new["property"])]]
    if new.empty:
        return 0
    db.properties = pd.concat([db.properties, new], ignore_index=True)
    for k in ("_prop_idx", "_prop_cols"):
        db.__dict__.pop(k, None)
    return int(len(new))
