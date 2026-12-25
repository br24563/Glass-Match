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
  temperature lies inside -30 ... +70 C, and only for cubic (isotropic)
  crystals.
* **Material, not measurement.** A row belongs to a material (the
  `glass_family` of its literature pages). It is attached to the pages
  that describe that material as a bulk solid near room temperature: not
  thin films, and not pages measured at a stated temperature outside
  15-30 C (silicon at 10 K has another density and expansion).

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

`attach` adds the scored rows to a loaded database's `properties` table, so every
consumer - search, filters, Glass Detail, the lens thermal model - sees them
with their data type and source like any other property.
"""
from __future__ import annotations

import pandas as pd

FILE_NAME = "material_properties.csv"
DATA_TYPE = "datasheet (transcribed)"
DNDT = "dn_dt"
SUMMARY_DNDT = "dn_dt_abs_d_20_40"
D_LINE_UM = 0.5875618
BASES = ("absolute", "relative", "not stated")
NOT_STATED = "not stated"

# Largest relative difference between the two datasheets for a value to be
# entered. Density is a property of the compound; expansion and hardness
# depend on temperature, indenter load and orientation, so they agree less.
AGREEMENT = {"density": 0.01, "cte": 0.05, "knoop_hardness": 0.05}
DEFAULT_AGREEMENT = 0.05
# dn/dT passes through zero, where a relative tolerance means nothing:
# agreement is 5 % or 0.5e-6/K (thermal.CHECK_TOL), whichever is larger,
# with the same sign.
DNDT_FLOOR = 0.5

# The catalog CTE range a point value must lie in to be used as `cte`.
CTE_RANGE_C = (-30.0, 70.0)

COLUMNS = ["material", "property", "value", "unit", "wavelength_um",
           "temperature", "basis", "conditions", "data_type", "source_id",
           "confirmed_by", "confirmed_value", "disputed", "notes"]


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
        if prop == DNDT:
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
             _text(r, "temperature"), _text(r, "basis"))
            for r in table.to_dict("records")]
    seen = set()
    for i, key in zip(table.index, keys):
        if key in seen:
            out.append(f"row {i + 2}: {key[0]} has {key[1]} twice")
        seen.add(key)
    return out


def _applies(name: str) -> bool:
    """A literature page that describes the bulk material near room
    temperature: not a thin film, not measured far from room temperature."""
    from glassmatch.band import at_room_temperature
    low = str(name).lower()
    return "film" not in low and at_room_temperature(name)


def _pages(glasses: pd.DataFrame, material: str, isotropic: bool) -> pd.DataFrame:
    """The literature pages a material's row applies to."""
    g = glasses[glasses["manufacturer_id"].astype(str) == "RII"]
    g = g[(g["glass_family"].astype(str) == material)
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
        if wl is None:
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
        if r["property"] == DNDT:
            dndt.setdefault(r["material"], []).append(r)
            continue
        if _disputed(r):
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
    for material, rows in dndt.items():
        absolute = [r for r in rows
                    if _disputed(r) or _text(r, "basis") == "absolute"]
        v, used, how = point_value(absolute, D_LINE_UM)
        if v is None:
            continue
        note = (f"calculated: {how}; point value at {used['temperature']}, not a "
                f"+20/+40 C mean; confirmed by {used['confirmed_by']}")
        for gid in _pages(glasses, material, True)["glass_id"]:
            out.append({"glass_id": str(gid), "property": SUMMARY_DNDT,
                        "value": round(v, 3), "unit": "1e-6/K",
                        "reference_wavelength_nm": D_LINE_UM * 1000,
                        "data_type": "interpolated",
                        "source_id": used["source_id"], "notes": note})
    return pd.DataFrame(out, columns=cols)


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
        family = str(one["glass_family"].iloc[0])
        mine = table[table["material"] == family].to_dict("records")
        iso = not _pages(one, family, True).empty
        any_page = not _pages(one, family, False).empty
        cache[gid] = [r for r in mine
                      if (iso if r["property"] in ("cte", DNDT) else any_page)]
    return [r for r in cache[gid] if prop is None or r["property"] == prop]


def describe(db, glass_id: str) -> list:
    """[(headline, detail), ...] for the values that are not ordinary
    properties: every dn/dT row, and every disputed value of any property."""
    out = []

    def source(sid):
        s = db.get_source_row(str(sid))
        if s is None:
            return str(sid)
        return f"{s['source_name']} ({sid}) | license: {s['license']} | {s['source_url']}"

    for r in material_rows(db, glass_id):
        prop = r["property"]
        if prop != DNDT and not _disputed(r):
            continue
        label = {"dn_dt": "dn/dT", "cte": "CTE", "density": "density",
                 "knoop_hardness": "Knoop hardness"}.get(prop, prop)
        value = f"{r['value']:g} {r['unit']}"
        if prop == DNDT:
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
