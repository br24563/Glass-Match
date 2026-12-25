"""Validation: flags impossible/questionable records, never silently fixes."""
from __future__ import annotations
import pandas as pd

# Linear thermal expansion in 1e-6/K. Glasses stay below 30, but halide
# crystals reach about 50 and polymers go higher. Shared with the importer.
CTE_RANGE = (0.0, 100.0)

RULES = {
    "refractive_index_nd": (1.3, 2.5),
    "abbe_number_vd": (10.0, 120.0),
    # Coarse "physically possible" bound across every optical material we hold
    # (polymer 0.95 - dense chalcogenide ~5.6). The class-aware *acceptance*
    # gate lives in DENSITY_RANGES_BY_CLASS and is applied by the importer,
    # which knows material_class; the validator only catches impossible values.
    "density": (0.8, 9.0),
    "cte": CTE_RANGE,
    "cte_20_300": CTE_RANGE,
    "transmission": (0.0, 100.0),
    "wl_min_um": (0.05, 50.0),
    "wl_max_um": (0.05, 50.0),
    "dPgF": (-0.1, 0.1),
    "glass_code": (20000.0, 999999.999),
    # Thermal / mechanical / chemical (2026-10 import). Bounds are "physically
    # possible", not "typical": germanium's dn/dT is ~400e-6/K, polymers'
    # about -120e-6/K.
    "dn_dt_abs_d_20_40": (-1000.0, 1000.0),
    "dn_dt_rel_d_20_40": (-1000.0, 1000.0),
    "cte_100_300": (0.0, 30.0),
    "tg": (100.0, 1500.0),
    "yield_point": (100.0, 1500.0),
    "thermal_conductivity": (0.01, 500.0),
    "specific_heat": (0.05, 5.0),
    "youngs_modulus": (1.0, 600.0),
    "shear_modulus": (0.5, 300.0),
    "poisson_ratio": (0.0, 0.5),
    "stress_optic_coefficient": (-10.0, 20.0),
    "knoop_hardness": (10.0, 3000.0),
    "relative_cost": (0.0, 1000.0),
    # 2026-11 import: colour codes, molding temperatures, abrasion, n2-free
    # thermal coefficients.
    "uv_edge_80_nm": (150.0, 3000.0), "uv_edge_70_nm": (150.0, 3000.0),
    "uv_edge_5_nm": (150.0, 3000.0), "uv_edge_internal_80_nm": (150.0, 3000.0),
    "uv_edge_internal_5_nm": (150.0, 3000.0),
    "strain_point": (100.0, 1500.0), "annealing_point": (100.0, 1500.0),
    "softening_point": (100.0, 1800.0),
    "grindability_class_iso": (0.0, 10.0),
    "abrasion": (0.0, 5000.0),
    "flexural_strength": (1.0, 2000.0),
    "dn_dt_abs_e_20_40": (-1000.0, 1000.0), "dn_dt_abs_g_20_40": (-1000.0, 1000.0),
    "dn_dt_abs_1060_20_40": (-1000.0, 1000.0),
    "dn_dt_rel_1550_20_40": (-1000.0, 1000.0),
}
# Resistance classes are each maker's own scale (SCHOTT writes codes such as
# 52.3); only a negative value is impossible.
for _p in ("climate_resistance", "stain_resistance", "acid_resistance",
           "alkali_resistance", "phosphate_resistance",
           "acid_resistance_surface", "acid_resistance_powder",
           "water_resistance_powder", "weathering_resistance_surface_max",
           "weathering_resistance_surface_min"):
    RULES[_p] = (0.0, 100.0)

# Plausible density window in g/cm^3 per material class. A single global range
# is wrong in both directions: it rejects real polymer densities (TOPAS 1.02,
# ZEON 0.95) as "not glass", while a widened global range would let nonsense
# through for dense classes. Shared with the importer so the two can never drift.
DENSITY_RANGES_BY_CLASS = {
    "oxide_glass": (1.5, 9.0),
    "chalcogenide": (2.5, 6.5),
    "moldable": (1.5, 9.0),
    "crystal": (1.5, 9.0),
    "polymer": (0.8, 2.0),
}
DEFAULT_DENSITY_RANGE = (0.8, 9.0)


def validate_property_frame(props: pd.DataFrame) -> list:
    """Flag impossible / incomplete property rows; fixes nothing.

    Vectorised: an iterrows() pass over the ~30k-row table cost ~13 s of
    every cold start. Only flagged rows are visited, in file order.
    """
    issues = []
    if props.empty:
        return issues
    n = len(props)
    raw = props["value"] if "value" in props.columns else pd.Series([None] * n,
                                                                     index=props.index)
    num = pd.to_numeric(raw, errors="coerce")
    non_numeric = (raw.notna() & num.isna()) | raw.isna()
    prop = (props["property"].astype(str) if "property" in props.columns
            else pd.Series([""] * n, index=props.index))
    lo = prop.map(lambda p: RULES[p][0] if p in RULES else float("-inf"))
    hi = prop.map(lambda p: RULES[p][1] if p in RULES else float("inf"))
    out_of_range = prop.isin(list(RULES)) & ~non_numeric & ~((num >= lo) & (num <= hi))

    def blank(col):
        if col not in props.columns:
            return pd.Series([True] * n, index=props.index)
        c = props[col]
        return c.isna() | (c.astype(str).str.strip() == "")
    no_gid, no_src = blank("glass_id"), blank("source_id")
    gids = props["glass_id"] if "glass_id" in props.columns else pd.Series(
        [None] * n, index=props.index)
    flagged = non_numeric | out_of_range | no_gid | no_src
    for i in props.index[flagged.to_numpy()]:
        v = raw.at[i]
        if non_numeric.at[i]:
            issues.append({"row": i, "glass_id": gids.at[i],
                           "issue": "non-numeric value", "value": v})
            continue
        if out_of_range.at[i]:
            f = float(num.at[i])
            p, (a, z) = prop.at[i], RULES[prop.at[i]]
            issues.append({"row": i, "glass_id": gids.at[i],
                           "issue": f"{p}={f} outside [{a},{z}]", "value": f})
        if no_gid.at[i]:
            issues.append({"row": i, "issue": "missing glass_id", "value": v})
        if no_src.at[i]:
            issues.append({"row": i, "glass_id": gids.at[i],
                           "issue": "missing source_id", "value": v})
    # The reference wavelength is part of a record's identity: a crystal's n
    # at 0.5876 um and at 10 um are two values, not one value entered twice.
    key = [c for c in ("glass_id", "property", "source_id",
                       "reference_wavelength_nm") if c in props.columns]
    dup = props.duplicated(subset=key, keep=False)
    for i in props[dup].index.tolist():
        issues.append({"row": i, "glass_id": props.loc[i, "glass_id"],
                       "issue": "duplicate record", "value": props.loc[i, "value"]})
    return issues


def validate_glass_frame(glasses: pd.DataFrame) -> list:
    issues = []
    if glasses.empty:
        return issues
    for gid in glasses[glasses.duplicated("glass_id", keep=False)]["glass_id"].tolist():
        issues.append({"glass_id": gid, "issue": "duplicate glass_id"})
    maker = (glasses["manufacturer_id"] if "manufacturer_id" in glasses.columns
             else pd.Series("", index=glasses.index))
    missing = maker.isna() | (maker.astype(str).str.strip() == "")
    for i, gid in glasses.loc[missing, "glass_id"].items():
        issues.append({"row": i, "glass_id": gid,
                       "issue": "missing manufacturer_id"})
    return issues


TRANSMISSION_KEY = ["glass_id", "wavelength_um", "thickness_mm"]

CONFLICT_COLUMNS = ["glass_id", "wavelength_um", "thickness_mm", "n_values",
                    "values", "spread", "source_ids", "data_types",
                    "status", "reason", "action"]


def find_transmission_conflicts(t: pd.DataFrame,
                                value_col: str = "transmission",
                                rtol: float = 1e-9) -> pd.DataFrame:
    """Samples where one (glass, wavelength, thickness) key has >1 distinct value.

    Raw manufacturer catalogs contain these: some are data-entry artifacts (a
    stray ``1E-6`` next to a real 0.99 reading), others are genuine
    disagreements between two catalog sections. GlassMatch does not guess which
    value is right, so every row of a conflicting key is reported here and the
    caller decides what to do with it. The importer quarantines them; the
    migration script moves them to ``transmission_conflicts.csv``.

    Returns one row per conflicting key, with every distinct value preserved.
    """
    if t is None or t.empty or not set(TRANSMISSION_KEY).issubset(t.columns):
        return pd.DataFrame(columns=CONFLICT_COLUMNS)
    vals = pd.to_numeric(t[value_col], errors="coerce")
    work = t.assign(_v=vals)
    grouped = work.groupby(TRANSMISSION_KEY, dropna=False)["_v"]
    # Rename before reset_index: the count would otherwise inherit "_v" and
    # collide with the value column when the keys frame is merged back in.
    n_distinct = grouped.nunique().rename("_n_distinct").reset_index()
    keys = n_distinct[n_distinct["_n_distinct"] > 1].drop(columns="_n_distinct")
    if keys.empty:
        return pd.DataFrame(columns=CONFLICT_COLUMNS)
    hit = work.merge(keys, on=TRANSMISSION_KEY, how="inner")
    rows = []
    for key_vals, grp in hit.groupby(TRANSMISSION_KEY, dropna=False, sort=False):
        glass_id, wl, thick = key_vals
        distinct = sorted({float(v) for v in grp["_v"] if pd.notna(v)})
        spread = (max(distinct) - min(distinct)) if len(distinct) > 1 else 0.0
        rows.append({
            "glass_id": glass_id,
            "wavelength_um": wl,
            "thickness_mm": thick,
            "n_values": len(distinct),
            "values": "; ".join(f"{v:g}" for v in distinct),
            "spread": round(spread, 6),
            "source_ids": "; ".join(sorted({str(s) for s in grp["source_id"]
                                            if pd.notna(s)})),
            "data_types": "; ".join(sorted({str(s) for s in grp["data_type"]
                                            if pd.notna(s)})),
            "status": "quarantined",
            "reason": "duplicate samples disagree at the same wavelength; "
                      "GlassMatch does not choose a winner",
            "action": "excluded from band statistics; both values preserved here "
                      "for maintainer review against the source catalog",
        })
    return pd.DataFrame(rows, columns=CONFLICT_COLUMNS)


def dedupe_transmission(t: pd.DataFrame, value_col: str = "transmission"):
    """(clean, removed) - collapse byte-identical duplicate samples.

    A duplicate is only "identical" when glass, wavelength, thickness *and*
    value all match, so collapsing one loses no information. This is distinct
    from :func:`find_transmission_conflicts`, which handles the same key
    carrying *different* values - those are quarantined, never collapsed.

    The removed rows are returned so the caller can record them; nothing is
    dropped silently.
    """
    if t is None or t.empty:
        return (t, t.iloc[0:0]) if t is not None else (pd.DataFrame(), pd.DataFrame())
    key = [c for c in ("glass_id", "wavelength_um", "thickness_mm", value_col)
           if c in t.columns]
    if len(key) < 4:
        return t, t.iloc[0:0]
    keep_mask = ~t.duplicated(subset=key, keep="first")
    return t[keep_mask].copy(), t[~keep_mask].copy()


def split_transmission_conflicts(t: pd.DataFrame,
                                 value_col: str = "transmission"):
    """(clean, conflicts, conflict_rows) - quarantine every row of a
    conflicting key. The clean frame keeps undisputed samples only; nothing is
    deleted silently because all displaced rows are returned and recorded."""
    conflicts = find_transmission_conflicts(t, value_col)
    if conflicts.empty:
        return t, conflicts, t.iloc[0:0]
    # Tuple-key membership is index-safe: a merge/indicator round-trip loses the
    # link back to the original rows whenever the frame has a non-unique index.
    bad = {tuple(k) for k in conflicts[TRANSMISSION_KEY].itertuples(index=False, name=None)}
    mask = pd.Series(
        [tuple(k) in bad for k in t[TRANSMISSION_KEY].itertuples(index=False, name=None)],
        index=t.index)
    return t[~mask].copy(), conflicts, t[mask].copy()


def validate_transmission_frame(t: pd.DataFrame) -> list:
    """transmission.csv stores a 0-1 fraction per wavelength sample.
    Vectorized — runs over all samples in milliseconds, not minutes."""
    issues = []
    if t.empty:
        return issues
    tv = pd.to_numeric(t["transmission"], errors="coerce")
    wv = pd.to_numeric(t["wavelength_um"], errors="coerce")
    for i in t.index[tv.isna() & t["transmission"].notna()]:
        issues.append({"row": i, "glass_id": t.at[i, "glass_id"],
                       "issue": "non-numeric transmission",
                       "value": t.at[i, "transmission"]})
    for i in t.index[wv.isna() & t["wavelength_um"].notna()]:
        issues.append({"row": i, "glass_id": t.at[i, "glass_id"],
                       "issue": "non-numeric wavelength",
                       "value": t.at[i, "wavelength_um"]})
    for i in t.index[tv.notna() & ((tv < 0.0) | (tv > 1.0))]:
        issues.append({"row": i, "glass_id": t.at[i, "glass_id"],
                       "issue": f"transmission {tv[i]} outside 0-1 fraction",
                       "value": tv[i]})
    for i in t.index[wv.notna() & ((wv < 0.05) | (wv > 50.0))]:
        issues.append({"row": i, "glass_id": t.at[i, "glass_id"],
                       "issue": f"wavelength {wv[i]} um outside 0.05-50",
                       "value": wv[i]})
    src_missing = t["source_id"].isna() | (t["source_id"].astype(str).str.strip() == "")
    for i in t.index[src_missing]:
        issues.append({"row": i, "glass_id": t.at[i, "glass_id"],
                       "issue": "missing source_id",
                       "value": t.at[i, "transmission"]})
    # Two thicknesses at one wavelength are two measurements, not a duplicate.
    key = [c for c in TRANSMISSION_KEY if c in t.columns]
    dup = t.index[t.duplicated(subset=key, keep=False)]
    for i in dup:
        issues.append({"row": i, "glass_id": t.at[i, "glass_id"],
                       "issue": "duplicate glass_id + wavelength sample",
                       "value": t.at[i, "transmission"]})
    return issues


def validate_spectral_nk_frame(nk: pd.DataFrame) -> list:
    """Flag questionable spectral_nk.csv samples; fixes nothing.

    One row per (glass_id, wavelength_um) is *not* the shape of this table: a
    reference page may publish n and k as two separate tables, which the
    importer stores as separate rows sharing wavelengths (RII-SI-GREEN-1995 and
    RII-AL2O3-QUERRY do), and GlassDatabase merges them into one sample.  That
    merge is legitimate.  What must not pass silently is two rows carrying
    different values for the *same* column at the same wavelength: the merge
    can only keep one of them, and picking a winner is a data decision, not an
    indexing one - so it is reported here and left alone.
    """
    issues = []
    if nk.empty or "glass_id" not in nk.columns:
        return issues
    if "wavelength_um" in nk.columns:
        wv = pd.to_numeric(nk["wavelength_um"], errors="coerce")
        for i in nk.index[wv.isna() & nk["wavelength_um"].notna()]:
            issues.append({"row": i, "glass_id": nk.at[i, "glass_id"],
                           "issue": "non-numeric wavelength",
                           "value": nk.at[i, "wavelength_um"]})
        for i in nk.index[wv.notna() & ((wv < 0.05) | (wv > 50.0))]:
            issues.append({"row": i, "glass_id": nk.at[i, "glass_id"],
                           "issue": f"wavelength {wv[i]} um outside 0.05-50",
                           "value": float(wv[i])})
    if "source_id" in nk.columns:
        missing = nk["source_id"].isna() | (nk["source_id"].astype(str).str.strip() == "")
        for i in nk.index[missing]:
            issues.append({"row": i, "glass_id": nk.at[i, "glass_id"],
                           "issue": "missing source_id"})
    for col, bounds in (("n", (0.1, 20.0)), ("k", (0.0, 100.0))):
        if col not in nk.columns:
            continue
        vals = pd.to_numeric(nk[col], errors="coerce")
        present = nk[col].notna()
        for i in nk.index[vals.isna() & present]:
            issues.append({"row": i, "glass_id": nk.at[i, "glass_id"],
                           "issue": f"non-numeric {col}",
                           "value": nk.at[i, col]})
        lo, hi = bounds
        for i in nk.index[vals.notna() & ((vals < lo) | (vals > hi))]:
            issues.append({"row": i, "glass_id": nk.at[i, "glass_id"],
                           "issue": f"{col}={float(vals[i])} outside [{lo},{hi}]",
                           "value": float(vals[i])})
        # Two samples of the same quantity at one wavelength: identical values
        # are a re-import artefact, differing ones are a real conflict. Neither
        # is merged away silently.
        keys = ["glass_id", "wavelength_um"]
        held = nk[present & vals.notna()]
        if held.empty or not all(k in held.columns for k in keys):
            continue
        # Only keys that occur more than once can be duplicates; grouping all
        # ~135k (glass, wavelength) keys took ~65 s of every cold start.
        held = held[held.duplicated(keys, keep=False)]
        groups: dict = {}
        for i, gid, wl, v in zip(held.index, held["glass_id"].tolist(),
                                 held["wavelength_um"].tolist(),
                                 vals[held.index].tolist()):
            groups.setdefault((gid, wl), []).append((i, v))
        for (gid, wl), samples in groups.items():
            distinct = len({round(v, 12) for _, v in samples})
            issue = (f"conflicting {col} at {wl} um - {distinct} values, only "
                     "the first row is served" if distinct > 1
                     else f"duplicate {col} at {wl} um")
            issues += [{"row": i, "glass_id": gid, "issue": issue, "column": col,
                        "wavelength_um": wl, "value": v} for i, v in samples]
    return issues


def orphan_source_ids(glasses: pd.DataFrame, properties: pd.DataFrame,
                      sources: pd.DataFrame) -> list:
    """source_ids referenced by data but absent from sources.csv."""
    known = set(sources.get("source_id", pd.Series(dtype=str)).astype(str)) if not sources.empty else set()
    used = set()
    for frame in (glasses, properties):
        if frame is not None and not frame.empty and "source_id" in frame.columns:
            used |= {str(s) for s in frame["source_id"].dropna().unique() if str(s)}
    return sorted(used - known)


def orphan_glass_ids(properties: pd.DataFrame, glasses: pd.DataFrame) -> list:
    """glass_ids carrying properties but absent from glasses.csv.

    The mirror image of orphan_source_ids. A property row pointing at a glass
    that does not exist is invisible in the UI (no glass page to surface it)
    and would otherwise go unnoticed indefinitely, so it is reported instead.
    """
    if properties is None or properties.empty or "glass_id" not in properties.columns:
        return []
    if glasses is None or glasses.empty or "glass_id" not in glasses.columns:
        return []
    known = {str(g) for g in glasses["glass_id"].dropna().unique() if str(g)}
    used = {str(g) for g in properties["glass_id"].dropna().unique() if str(g)}
    return sorted(used - known)
