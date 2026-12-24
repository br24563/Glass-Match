"""Bulk properties of crystals, transcribed from cited vendor datasheets.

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

`attach` adds the rows to a loaded database's `properties` table, so every
consumer - search, filters, Glass Detail, the lens thermal model - sees them
with their data type and source like any other property.
"""
from __future__ import annotations

import pandas as pd

FILE_NAME = "material_properties.csv"
DATA_TYPE = "datasheet (transcribed)"

# Largest relative difference between the two datasheets for a value to be
# entered. Density is a property of the compound; expansion and hardness
# depend on temperature, indenter load and orientation, so they agree less.
AGREEMENT = {"density": 0.01, "cte": 0.05, "knoop_hardness": 0.05}
DEFAULT_AGREEMENT = 0.05

# The catalog CTE range a point value must lie in to be used as `cte`.
CTE_RANGE_C = (-30.0, 70.0)

COLUMNS = ["material", "property", "value", "unit", "conditions", "data_type",
           "source_id", "confirmed_by", "confirmed_value", "notes"]


def read(data_dir) -> pd.DataFrame:
    from pathlib import Path
    path = Path(data_dir) / FILE_NAME
    if not path.exists():
        return pd.DataFrame(columns=COLUMNS)
    return pd.read_csv(path, encoding="utf-8", keep_default_na=False,
                       dtype={"value": float, "confirmed_value": float})


def stated_temperature_c(conditions: str):
    """The temperature (C) a conditions string states ('300 K', '25 C'), or
    None when it states none."""
    import re
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*(K|C)\b", str(conditions))
    if not m:
        return None
    v = float(m.group(1))
    return v - 273.15 if m.group(2) == "K" else v


def problems(table: pd.DataFrame, sources: pd.DataFrame | None = None) -> list:
    """Why rows of the table break its own rules (see the module docstring);
    empty when it is sound. Checked by the test suite on the shipped file."""
    out = []
    known = (set(sources["source_id"].astype(str))
             if sources is not None and not sources.empty else None)
    for i, r in table.iterrows():
        tag = f"row {i + 2} ({r['material']}, {r['property']})"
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
        tol = AGREEMENT.get(r["property"], DEFAULT_AGREEMENT)
        if not (a == a and b == b) or abs(a - b) > tol * abs(a):
            out.append(f"{tag}: the two datasheets differ by more than "
                       f"{tol:.0%} ({a:g} vs {b:g})")
        if r["property"] == "cte":
            t = stated_temperature_c(r["conditions"])
            if t is None or not (CTE_RANGE_C[0] <= t <= CTE_RANGE_C[1]):
                out.append(f"{tag}: a CTE needs a stated temperature inside "
                           f"{CTE_RANGE_C[0]:g} ... {CTE_RANGE_C[1]:g} C")
    dup = table.duplicated(["material", "property"])
    for i in table.index[dup]:
        out.append(f"row {i + 2}: {table.at[i, 'material']} has "
                   f"{table.at[i, 'property']} twice")
    return out


def _applies(name: str) -> bool:
    """A literature page that describes the bulk material near room
    temperature: not a thin film, not measured far from room temperature."""
    from glassmatch.band import at_room_temperature
    low = str(name).lower()
    return "film" not in low and at_room_temperature(name)


def rows_for(glasses: pd.DataFrame, table: pd.DataFrame) -> pd.DataFrame:
    """properties.csv-shaped rows: each material row, once per literature
    page it applies to. A direction-dependent property (cte) is left off
    the single-ray pages of a birefringent crystal."""
    cols = ["glass_id", "property", "value", "unit", "reference_wavelength_nm",
            "data_type", "source_id", "notes"]
    if table.empty or glasses.empty:
        return pd.DataFrame(columns=cols)
    g = glasses[glasses["manufacturer_id"].astype(str) == "RII"]
    axis = (g["optic_axis"].fillna("").astype(str) if "optic_axis" in g.columns
            else pd.Series("", index=g.index))
    out = []
    for r in table.itertuples(index=False):
        pages = g[(g["glass_family"].astype(str) == r.material)
                  & g["glass_name"].map(_applies)]
        if r.property == "cte":
            pages = pages[axis.loc[pages.index] == ""]
        note = "; ".join(p for p in (
            f"conditions: {r.conditions}" if r.conditions else
            "conditions not stated by the vendor",
            f"confirmed by {r.confirmed_by} ({r.confirmed_value:g})",
            "transcribed from the vendor's datasheet; a property of the "
            "material, not of this measurement", r.notes) if p)
        for gid in pages["glass_id"].astype(str):
            out.append({"glass_id": gid, "property": r.property,
                        "value": float(r.value), "unit": r.unit,
                        "reference_wavelength_nm": float("nan"),
                        "data_type": r.data_type, "source_id": r.source_id,
                        "notes": note})
    return pd.DataFrame(out, columns=cols)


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
