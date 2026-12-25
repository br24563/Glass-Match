"""Transparent weighted matching. All scores in 0..1 (x100 for %)."""
from __future__ import annotations
import math
import pandas as pd

WEIGHT_KEYS = ["nd", "vd", "transmission", "density", "cte"]

DEFAULT_WEIGHTS = {"nd": 30.0, "vd": 20.0, "transmission": 30.0, "density": 10.0, "cte": 10.0}

# Materials with no meaningful Abbe number: IR/chalcogenide glasses (V_d is
# defined for the visible and says nothing about them) and crystals, which were
# never catalogued as optical glasses and have no d-line entry at all. Their
# V_d weight is redistributed to index + transmission, and the missing V_d
# never penalizes.
IR_MATERIAL_CLASSES = {"chalcogenide", "crystal_ir", "crystal"}
IR_MANUFACTURERS = {"INFRARED", "LIGHTPATH", "UMICORE", "RII"}

# Tie-break between equal scores: the catalog's own availability class,
# easiest to buy first. Never part of the score.
STATUS_RANK = {"preferred": 0, "standard": 1, "inquiry": 2, "special": 3,
               "melt": 4, "obsolete": 5}


def normalize_weights(weights: dict) -> dict:
    total = sum(max(0.0, float(weights.get(k, 0.0))) for k in WEIGHT_KEYS)
    if total <= 0:
        n = len(WEIGHT_KEYS)
        return {k: 1.0 / n for k in WEIGHT_KEYS}
    return {k: max(0.0, float(weights.get(k, 0.0))) / total for k in WEIGHT_KEYS}


def _band_score(value, lo, hi) -> tuple[float, str]:
    """1.0 inside band; linear falloff outside; None -> (None, 'missing')."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None, "missing"
    if lo is None and hi is None:
        return 1.0, "no-requirement"
    lo = -math.inf if lo is None else float(lo)
    hi = math.inf if hi is None else float(hi)
    v = float(value)
    if lo <= v <= hi:
        return 1.0, "met"
    width = max(hi - lo, 1e-9)
    if v < lo:
        return max(0.0, 1.0 - (lo - v) / (0.5 * width + abs(lo) * 0.05 + 1e-9)), "below"
    return max(0.0, 1.0 - (v - hi) / (0.5 * width + abs(hi) * 0.05 + 1e-9)), "above"


def constrained_keys(requirements: dict) -> set:
    """Properties the user actually put a requirement on.

    "Require available data" must mean *this* glass has the data needed to
    answer the question that was asked. A glass with a perfect n_d, V_d and
    transmission but no published density satisfies a query about n_d, V_d and
    transmission; excluding it would be a bug, and dropping it on any missing
    property is how "require data" silently became "require everything".
    """
    req = requirements or {}
    keys = set()
    for prop in ("nd", "vd", "density", "cte"):
        if req.get(f"{prop}_min") is not None or req.get(f"{prop}_max") is not None:
            keys.add(prop)
    if req.get("transmission_min") is not None:
        keys.add("transmission")
    return keys


def is_ir_glass(row) -> bool:
    """True when V_d is physically meaningless for this glass."""
    try:
        mclass = str(row.get("material_class", "") or "")
        mfr = str(row.get("manufacturer_id", "") or "")
    except AttributeError:
        return False
    return mclass in IR_MATERIAL_CLASSES or mfr in IR_MANUFACTURERS


def score_glass(props: dict, requirements: dict, weights: dict,
                transmission_fn=None, require_data: bool = False,
                ir_mode: bool = False) -> dict:
    """Score one glass. props: nd/vd/density/cte/transmission values (or None).

    ir_mode: V_d is meaningless (chalcogenide/IR) — its weight moves to
    nd + transmission and a missing vd never penalizes.
    """
    return _score(props, requirements, normalize_weights(weights),
                  constrained_keys(requirements), require_data, ir_mode)


def _score(props: dict, req: dict, w: dict, constrained: set,
           require_data: bool, ir_mode: bool) -> dict:
    """score_glass with what is the same for every glass already worked out:
    normalised weights and the constrained properties."""
    if ir_mode and w.get("vd", 0.0) > 0:
        move = w["vd"]
        w = dict(w)
        w["vd"] = 0.0
        w["nd"] = w.get("nd", 0.0) + 0.6 * move
        w["transmission"] = w.get("transmission", 0.0) + 0.4 * move
    out, flags, missing = {}, {}, []
    s, _ = _band_score(props.get("nd"), req.get("nd_min"), req.get("nd_max"))
    out["nd"], flags["nd"] = s, "missing" if s is None else ("met" if s == 1.0 else "partial")
    if ir_mode:
        out["vd"], flags["vd"] = 1.0, "n/a (IR material)"
    else:
        s, _ = _band_score(props.get("vd"), req.get("vd_min"), req.get("vd_max"))
        out["vd"], flags["vd"] = s, "missing" if s is None else ("met" if s == 1.0 else "partial")
    s, _ = _band_score(props.get("density"), req.get("density_min"), req.get("density_max"))
    out["density"], flags["density"] = s, "missing" if s is None else ("met" if s == 1.0 else "partial")
    s, _ = _band_score(props.get("cte"), req.get("cte_min"), req.get("cte_max"))
    out["cte"], flags["cte"] = s, "missing" if s is None else ("met" if s == 1.0 else "partial")
    tval = props.get("transmission")
    tmin = req.get("transmission_min")
    if tval is None or (isinstance(tval, float) and math.isnan(tval)):
        out["transmission"], flags["transmission"] = None, "missing"
    elif tmin is None:
        out["transmission"], flags["transmission"] = 1.0, "no-requirement"
    else:
        t = float(tval)
        out["transmission"] = 1.0 if t >= float(tmin) else max(0.0, t / float(tmin))
        flags["transmission"] = "met" if t >= float(tmin) else "partial"
    for k, v in out.items():
        if v is None:
            missing.append(k)
    # "Require available data" fails a glass only when a property the user
    # actually asked about has no value to judge it by.
    blocking = [k for k in missing if k in constrained]
    out["blocking_missing"] = blocking
    out["excluded"] = bool(require_data and blocking)
    num = sum(w[k] * (out[k] if out[k] is not None else 0.0) for k in WEIGHT_KEYS)
    den = sum(w[k] for k in WEIGHT_KEYS if out[k] is not None) or 1.0
    coverage = sum(w[k] for k in WEIGHT_KEYS if out[k] is not None)
    out["overall"] = (num / den) * (0.5 + 0.5 * coverage)
    if out["excluded"]:
        # Zero the headline number too, so an excluded row can never be mistaken
        # for a poor match if it is ever shown.
        out["overall"] = 0.0
    out["flags"] = flags
    out["missing"] = missing
    out["completeness"] = 1.0 - len(missing) / len(WEIGHT_KEYS)
    return out


def one_row_per_material(results: pd.DataFrame, material_of: dict) -> pd.DataFrame:
    """Ranked results with several measurements of one material folded into
    the best-ranked of them.

    A crystal is in the database once per published measurement (silicon by
    Li, by Franta, by Shkondin ...): different numbers for one material, not
    different materials to choose between. `material_of` maps glass_id ->
    material key (glassmatch.band.material_keys); `results` must already be
    in rank order. The kept row is the first of each material - the first
    that is not a third-party mirror's, if there is one - and a
    `measurements` column says how many rows it stands for - the others are
    one option away, never dropped silently. attrs are kept.
    """
    if results.empty:
        return results.assign(measurements=pd.Series(dtype=int))
    key = results["glass_id"].map(lambda g: material_of.get(str(g), str(g)))
    first = ~key.duplicated()
    if "data_tier" in results.columns:
        verified = results["data_tier"] != "unverified_mirror"
        first = (verified & ~key.where(verified).duplicated()) | (
            first & ~key.isin(key[verified]))
    out = results[first].copy()
    out["measurements"] = key.map(key.value_counts())[first].astype(int)
    out = out.reset_index(drop=True)
    out.attrs.update(results.attrs)
    return out


RESULT_COLUMNS = [
    "glass_id", "glass", "manufacturer", "manufacturer_id", "family",
    "material_class", "status", "data_tier", "ir_mode", "nd", "vd", "nd_basis",
    "density", "cte", "dn_dt", "compatibility", "completeness", "missing",
    "excluded", "blocking_missing", *(f"score_{k}" for k in WEIGHT_KEYS)]


def match_glasses(summary: pd.DataFrame, requirements: dict, weights: dict,
                  transmissions: dict | None = None,
                  require_data: bool = False,
                  nd_override: dict | None = None) -> pd.DataFrame:
    """Rank materials against a requirement set.

    `nd_override` supplies the index each material is judged on, for materials
    that have no catalog n_d. Crystals are the motivating case: CaF2 has no
    d-line catalog entry because it was never sold as an optical glass, but it
    has a perfectly well-defined index at any wavelength, so refusing to judge
    it on n at all left 195 real materials permanently outside the search. The
    caller passes n at whatever reference wavelength the user is working at and
    the UI must label the column accordingly - it is not the same quantity as a
    catalog n_d and must never be presented as one.

    `requirements["dndt_abs_max"]` (1e-6/K) is a hard filter on |absolute
    dn/dT| at the d line, +20/+40 C - the athermal-design question, which is
    pass/fail rather than "closer is better". A glass above it is removed; a
    glass with no dn/dT data is kept and flagged, unless require_data is on.
    Both counts go into the result's attrs so the UI can say what was dropped.
    """
    rows = []
    transmissions = transmissions or {}
    nd_override = nd_override or {}
    dndt_max = (requirements or {}).get("dndt_abs_max")
    over_dndt = 0
    w, constrained = normalize_weights(weights), constrained_keys(requirements)
    # Only the columns read below: the summary has ~50, and a Series per row
    # (iterrows) made this the slowest step of every app interaction.
    used = [c for c in RESULT_COLUMNS if c in summary.columns]
    for r in summary[used].to_dict("records"):
        gid = str(r["glass_id"])
        dndt = r.get("dn_dt")
        dndt = None if dndt is None or dndt != dndt else float(dndt)
        if dndt_max is not None and dndt is not None and abs(dndt) > dndt_max:
            over_dndt += 1
            continue
        nd_used = nd_override.get(gid, r.get("nd"))
        props = {"nd": nd_used, "vd": r.get("vd"), "density": r.get("density"),
                 "cte": r.get("cte"), "transmission": transmissions.get(gid)}
        ir = is_ir_glass(r)
        sc = _score(props, requirements, w, constrained, require_data, ir)
        if dndt_max is not None and dndt is None:
            sc["blocking_missing"] = sc["blocking_missing"] + ["dn/dT"]
            sc["excluded"] = bool(require_data)
        rows.append({"glass_id": gid, "glass": r.get("glass"),
                     "manufacturer": r.get("manufacturer"),
                     "manufacturer_id": r.get("manufacturer_id"),
                     "family": r.get("family"),
                     "material_class": r.get("material_class", "oxide_glass"),
                     "status": r.get("status", "standard"),
                     "data_tier": r.get("data_tier", "manufacturer"),
                     "ir_mode": bool(ir),
                     "nd": nd_used, "vd": r.get("vd"),
                     "nd_basis": ("n at reference wavelength" if gid in nd_override
                                  else "catalog n_d"),
                     "density": r.get("density"), "cte": r.get("cte"),
                     "dn_dt": dndt,
                     "compatibility": round(float(sc["overall"]) * 100, 1),
                     "completeness": round(float(sc["completeness"]) * 100, 1),
                     "missing": ", ".join(sc["missing"]) if sc["missing"] else "complete",
                     "excluded": bool(sc["excluded"]),
                     "blocking_missing": ", ".join(sc["blocking_missing"]),
                     **{f"score_{k}": (None if sc[k] is None else round(float(sc[k]) * 100, 1))
                        for k in WEIGHT_KEYS}})
    # Columns are stated so that an empty result still has them.
    out = pd.DataFrame(rows, columns=RESULT_COLUMNS)
    out["excluded"] = out["excluded"].astype(bool)
    if not out.empty:
        # Equal scores are common (every glass that meets every requirement
        # scores the same), so the order inside a tie must mean something and
        # be the same on every run: higher transmission first when a band was
        # asked for, then the easier glass to buy, then the id.
        out["_t"] = pd.to_numeric(out["glass_id"].map(transmissions),
                                  errors="coerce").fillna(-1.0)
        out["_s"] = out["status"].map(STATUS_RANK).fillna(len(STATUS_RANK))
        out = out.sort_values(["compatibility", "_t", "_s", "glass_id"],
                              ascending=[False, False, True, True],
                              kind="stable").drop(columns=["_t", "_s"])
    out = out.reset_index(drop=True)
    # Drop the rows "require data" rejected, and record how many went so the UI
    # can say so rather than silently shrinking the result set.
    excluded = out[out["excluded"]]
    kept = out[~out["excluded"]].drop(columns=["excluded", "blocking_missing"])
    kept = kept.reset_index(drop=True)
    kept.attrs["excluded_count"] = int(len(excluded))
    kept.attrs["dndt_filtered"] = over_dndt
    kept.attrs["excluded_examples"] = (
        excluded.head(5)[["glass_id", "blocking_missing"]].to_dict("records")
        if len(excluded) else [])
    return kept

