"""Generic CSV -> normalized GlassMatch frames (no app logic changes needed)."""
from __future__ import annotations
from pathlib import Path
import pandas as pd


COLUMN_MAP = {
    "glass": "glass_name", "name": "glass_name", "glass_name": "glass_name",
    "manufacturer": "manufacturer_id", "mfr": "manufacturer_id",
    "nd": "refractive_index_nd", "n_d": "refractive_index_nd",
    "vd": "abbe_number_vd", "v_d": "abbe_number_vd",
    "density": "density", "rho": "density",
    "cte": "cte", "alpha": "cte",
    "tg": "tg", "thermal_conductivity": "thermal_conductivity",
    "youngs_modulus": "youngs_modulus",
}


def _text(v) -> str:
    """A cell as stripped text; an empty cell (NaN / None) is ''."""
    return "" if pd.isna(v) else str(v).strip()


def normalize_frame(raw: pd.DataFrame, manufacturer: str,
                    source_id: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(glasses, properties). What could not be used - a row with no glass
    name, a value that is not a number - is listed in
    ``glasses.attrs["issues"]``, never dropped silently."""
    rename = {c: COLUMN_MAP.get(str(c).strip().lower(), c) for c in raw.columns}
    df = raw.rename(columns=rename)
    grows, prows, issues = [], [], []
    for i, r in df.iterrows():
        name = _text(r.get("glass_name"))
        if not name:
            issues.append({"row": i, "issue": "no glass name - row skipped"})
            continue
        mfr = _text(r.get("manufacturer_id")) or manufacturer
        gid = f"{mfr}-{name}".upper().replace(" ", "_")
        grows.append({"glass_id": gid, "manufacturer_id": mfr, "glass_name": name,
                      "manufacturer_code": name, "glass_family": _text(r.get("glass_family")) or "Imported",
                      "description": "Imported via generic_csv importer."})
        for prop in ("refractive_index_nd", "abbe_number_vd", "density", "cte",
                     "tg", "thermal_conductivity", "youngs_modulus"):
            if prop in df.columns and pd.notna(r.get(prop)):
                try:
                    prows.append({"glass_id": gid, "property": prop, "value": float(r[prop]),
                                  "unit": "", "reference_wavelength_nm": 587.6 if prop == "refractive_index_nd" else "",
                                  "data_type": "user_imported", "source_id": source_id,
                                  "notes": _text(r.get("source"))})
                except (TypeError, ValueError):
                    issues.append({"row": i, "issue": f"{prop} is not a number: "
                                                      f"{r[prop]!r}"})
    glasses = pd.DataFrame(grows)
    glasses.attrs["issues"] = issues
    return glasses, pd.DataFrame(prows)


def import_csv(path: Path | str, manufacturer: str = "USER",
               source_id: str = "USER-IMPORT") -> tuple[pd.DataFrame, pd.DataFrame]:
    return normalize_frame(pd.read_csv(path), manufacturer, source_id)
